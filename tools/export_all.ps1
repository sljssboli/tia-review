param(
    [Parameter(Mandatory = $true)][string]$Out,
    [string]$Dll = 'C:\Program Files\Siemens\Automation\Portal V17\PublicAPI\V17\Siemens.Engineering.dll',
    [string]$ProjectNameLike = '',
    [string]$Plc = '',
    [string]$Project = '',
    [switch]$WithAml,
    [switch]$WithDbSnapshot,
    [switch]$Compile,
    [switch]$NoBlocks
)
# 只读全量导出：程序块 / UDT / 全部变量表（默认）+ AML / DB 快照（可选）
#
# 顺序很重要（实测教训，2026-11-27）：
#   1) 先导块/UDT/变量表（最稳、最关键）
#   2) 再导 DB 快照（-WithDbSnapshot）
#   3) 最后导 AML（-WithAml）—— CAx 导出会遍历全部设备，遇到 HMI 会失败，
#      实测在本工程上直接把 TIA 实例带崩（aml-log 停在 Profile rail_0）。
#      因此默认关闭；开启时按"设备级"逐个导，失败只记录不抛。
#
# 约束（AGENTS.md §1、§8）：
#   * 附着已打开的 TIA 实例，绝不 Save / Compile / Close；结束只 Dispose
#   * LoadFrom 加载程序集（Add-Type -Path 会抛 ReflectionTypeLoadException）
#   * 泛型服务一律反射 MakeGenericMethod
#   * 变量表递归 TagGroups.Groups
#   * 每个对象一条 index.csv 记录（Bytes / Error），失败不静默
#
# 用法：
#   C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe -ExecutionPolicy Bypass `
#     -File tools\export_all.ps1 -Out C:\tx\run1 -ProjectNameLike "*PLC19*"
$ErrorActionPreference = 'Stop'

# 宿主自检：Openness 是 .NET Framework 程序集，只有 PowerShell 5.1 x64 能 LoadFrom
# （pwsh 7 或 32 位进程会在加载时抛 ReflectionTypeLoadException，提前给出可执行的命令行）
if (($PSVersionTable.PSVersion.Major -ne 5) -or -not [Environment]::Is64BitProcess) {
    $curArch = if ([Environment]::Is64BitProcess) { 'x64' } else { 'x86' }
    $selfPath = $PSCommandPath
    if (-not $selfPath) { $selfPath = $MyInvocation.MyCommand.Path }
    $msg = '需要 PowerShell 5.1 x64（当前 ' + $PSVersionTable.PSVersion + ' / ' + $curArch + '）：pwsh 7 与 32 位进程无法加载 Openness 程序集。'
    $msg += "`n请改用：C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$selfPath`" ..."
    throw $msg
}

$rows = New-Object System.Collections.Generic.List[object]
$log = New-Object System.Collections.Generic.List[string]
$compileStates = New-Object System.Collections.Generic.List[object]
$compileMessages = New-Object System.Collections.Generic.List[object]
$script:compileMessageCount = 0
$startedAt = Get-Date
$script:progressPath = Join-Path $Out '.export-progress.json'
$script:progressDone = 0
$script:progressTotal = 0
$script:progressPhase = 'init'
$script:progressLastWrite = Get-Date '2000-01-01'
function L([string]$s) { $log.Add([string]$s); Write-Output ([string]$s) }

# 前端进度条：把 done/total 周期性写入 $Out\.export-progress.json（最多每 250ms 一次）
function Write-ProgressFile([string]$phase, [string]$current, [switch]$Force) {
    $now = Get-Date
    if (-not $Force -and (($now - $script:progressLastWrite).TotalMilliseconds -lt 250)) { return }
    $script:progressLastWrite = $now
    $total = [int]$script:progressTotal
    $done = [int]$script:progressDone
    if ($total -gt 0 -and $done -gt $total) { $done = $total }
    $percent = 0.0
    if ($phase -eq 'finished') { $percent = 100.0 }
    elseif ($total -gt 0) { $percent = [math]::Round(100.0 * $done / $total, 1) }
    $obj = [ordered]@{
        phase = $phase; done = $done; total = $total; percent = $percent
        current = $current
        elapsed_seconds = [math]::Round(((Get-Date) - $startedAt).TotalSeconds, 1)
        updated = (Get-Date).ToString('s')
    }
    try { $obj | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath $script:progressPath -Encoding UTF8 } catch { }
}

function SafeName([string]$n) {
    if ([string]::IsNullOrWhiteSpace($n)) { return '_' }
    return ($n -replace '[\\/:*?"<>|]', '_').Trim()
}
function Get-GenericService($item, [Type]$type) {
    if ($null -eq $item) { return $null }
    try {
        foreach ($mi in $item.GetType().GetMethods()) {
            if ($mi.Name -eq 'GetService' -and $mi.IsGenericMethodDefinition -and $mi.GetParameters().Count -eq 0) {
                return $mi.MakeGenericMethod($type).Invoke($item, @())
            }
        }
    } catch { return $null }
    return $null
}
function Get-SoftwareList($item) {
    $found = New-Object System.Collections.Generic.List[object]
    try {
        $c = Get-GenericService $item ([Siemens.Engineering.HW.Features.SoftwareContainer])
        if ($null -ne $c -and $null -ne $c.Software) { $found.Add($c.Software) }
    } catch { }
    try { foreach ($child in @($item.Items)) { foreach ($s in (Get-SoftwareList $child)) { $found.Add($s) } } } catch { }
    return $found
}
function Add-Row($kind, $plc, $group, $name, $lang, $file, $bytes, $err) {
    $rows.Add([pscustomobject]@{
        Kind = $kind; Plc = $plc; Group = $group; Name = $name; Language = $lang
        File = $file; Bytes = $bytes; Error = $err
    })
    $script:progressDone++
    Write-ProgressFile $script:progressPhase ([string]$kind + ': ' + [string]$name)
}

# 按全名在已加载程序集里找 Type（不用 [Type] 字面量：部分类型加载失败时字面量会抛错）
function Get-TypeByName([string]$fullName) {
    foreach ($a in [AppDomain]::CurrentDomain.GetAssemblies()) {
        try {
            $t = $a.GetType($fullName)
            if ($null -ne $t) { return $t }
        } catch { }
    }
    return $null
}

# 跨版本安全取属性：V16/V17/V19 的 CompilerResultMessage 字段名不完全一致
function Get-Field($obj, [string[]]$names) {
    if ($null -eq $obj) { return $null }
    foreach ($n in $names) {
        try {
            $v = $obj.$n
            if ($null -ne $v) { return $v }
        } catch { }
    }
    return $null
}

# 读 CompilerResult.Messages（"为什么不一致"的唯一可靠来源）：
# 打印前 limit 条，全量留存到 compile-report.json；条数写进 $script:compileMessageCount
function Read-CompilerMessages($res, [string]$label, [int]$limit = 20) {
    $items = @()
    try { $items = @($res.Messages | Where-Object { $null -ne $_ }) } catch { $items = @() }
    $script:compileMessageCount = $items.Count
    if ($items.Count -eq 0) { return }
    $shown = 0
    foreach ($m in $items) {
        $sev = Get-Field $m @('State', 'MessageType', 'Severity')
        $path = Get-Field $m @('Path', 'ObjectPath', 'Object')
        $text = Get-Field $m @('Description', 'Text', 'Message')
        if ($compileMessages.Count -lt 5000) {
            $compileMessages.Add([pscustomobject]@{
                Object = $label; Severity = [string]$sev; Path = [string]$path; Message = [string]$text
            })
        }
        if ($shown -lt $limit) {
            L ('    MSG ' + [string]$sev + ' ' + [string]$path + ' :: ' + [string]$text)
            $shown++
        }
    }
    if ($items.Count -gt $limit) {
        L ('    ... 另有 ' + ($items.Count - $limit) + ' 条消息，完整清单见 compile-report.json')
    }
}

function Add-CompileState($label, $state, [int]$messages, [int]$seconds) {
    $compileStates.Add([pscustomobject]@{
        Object = $label; State = $state; Messages = $messages; Seconds = $seconds
    })
}

# 是否数据块：GlobalDB/InstanceDB 的 FullName 以 GlobalDB/InstanceDB 结尾，
# 用 'DataBlock$' 匹配永远落空（曾导致 -WithDbSnapshot 静默导出 0 个快照）
function Test-IsDataBlock($block) {
    $t = $block.GetType()
    for ($cur = $t; $null -ne $cur; $cur = $cur.BaseType) {
        if ($cur.Name -eq 'DataBlock') { return $true }
    }
    return $false
}

# ---- 计数（只枚举，用于进度条；不导出）----
function Count-Blocks($group) {
    $n = @($group.Blocks).Count
    foreach ($g in @($group.Groups)) { $n += [int](Count-Blocks $g) }
    return $n
}
function Count-Types($group) {
    $n = @($group.Types).Count
    foreach ($g in @($group.Groups)) { $n += [int](Count-Types $g) }
    return $n
}
function Count-TagTables($group) {
    $n = @($group.TagTables).Count
    foreach ($g in @($group.Groups)) { $n += [int](Count-TagTables $g) }
    return $n
}
function Count-DataBlocks($group) {
    $n = 0
    foreach ($b in @($group.Blocks)) { if (Test-IsDataBlock $b) { $n++ } }
    foreach ($g in @($group.Groups)) { $n += [int](Count-DataBlocks $g) }
    return $n
}

# 编译单个对象（PLC 或块组）：只记日志，不返回值（避免 PowerShell 返回数组的歧义）
function Compile-One($obj, [string]$label) {
    $ifType = Get-TypeByName 'Siemens.Engineering.Compiler.ICompilable'
    if ($null -eq $ifType) { L ('  COMPILE ' + $label + ' → SKIP（无 ICompilable 类型）'); return }
    $cp = Get-GenericService $obj $ifType
    if ($null -eq $cp) { L ('  COMPILE ' + $label + ' → SKIP（该对象无编译服务）'); return }
    $t0 = Get-Date
    try {
        $res = $cp.Compile()
        $state = ''
        try { $state = [string]$res.State } catch { }
        $secs = [int]((Get-Date) - $t0).TotalSeconds
        L ('  COMPILE ' + $label + ' → ' + $state + '  ' + $secs + 's')
        Read-CompilerMessages $res $label
        if ($script:compileMessageCount -eq 0 -and $state -ne 'Success') {
            L '    （该版本未提供 CompilerResult.Messages，或消息集合为空）'
        }
        Add-CompileState $label $state $script:compileMessageCount $secs
    } catch {
        $m = $_.Exception.Message
        if ($null -ne $_.Exception.InnerException) { $m = $_.Exception.InnerException.Message }
        L ('  COMPILE ' + $label + ' → FAIL: ' + $m)
        Add-CompileState $label 'FAIL' 0 ([int]((Get-Date) - $t0).TotalSeconds)
        $compileMessages.Add([pscustomobject]@{
            Object = $label; Severity = 'FATAL'; Path = ''; Message = $m
        })
    }
}

# 编译（仅 -Compile + 自建实例；只改内存，绝不 Save）
# 已知：含安全程序(F)的工程，整体编译要求 F-CPU/项目级的安全修改权限；
#       拿不到时退化为"按块组编译、跳过安全组"，可恢复 GRAPH / 诊断等非安全块。
function Compile-Plc($sw, [string]$plcName) {
    L ('COMPILE: 开始（内存态，不保存）' + $plcName)
    L 'COMPILE: 直接按块组编译（跳过安全组，避免整体编译被 F 权限拒绝）'
    $n = 0
    foreach ($g in @($sw.BlockGroup.Groups)) {
        $gn = ''
        try { $gn = $g.Name } catch { }
        if ($gn -match 'Safe') { L ('  SKIP 安全组: ' + $gn); Add-CompileState ('SKIP:' + $gn) 'SKIPPED' 0 0; continue }
        Compile-One $g $gn
        $n++
    }
    L ('COMPILE: 已尝试 ' + $n + ' 个块组')
}

function Parse-Blocks($group, [string]$relPath, [string]$plcRoot, [string]$plcName) {
    foreach ($b in @($group.Blocks)) {
        $dir = Join-Path $plcRoot (Join-Path 'Program blocks' $relPath)
        $null = New-Item -ItemType Directory -Path $dir -Force
        $file = Join-Path $dir ((SafeName $b.Name) + '.xml')
        $lang = ''
        try { $lang = $b.ProgrammingLanguage.ToString() } catch { }
        try {
            $b.Export($file, [Siemens.Engineering.ExportOptions]::None)
            Add-Row 'Block' $plcName $relPath $b.Name $lang $file (Get-Item -LiteralPath $file).Length ''
            if ($WithDbSnapshot -and (Test-IsDataBlock $b)) {
                $snap = Get-GenericService $b ([Siemens.Engineering.SW.Blocks.InterfaceSnapshot])
                if ($null -ne $snap) {
                    $sdir = Join-Path $plcRoot (Join-Path 'DB snapshot' $relPath)
                    $null = New-Item -ItemType Directory -Path $sdir -Force
                    $sfile = Join-Path $sdir ((SafeName $b.Name) + '.snapshot.xml')
                    try {
                        $snap.Export((New-Object System.IO.FileInfo $sfile), [Siemens.Engineering.ExportOptions]::WithReadOnly)
                        Add-Row 'DbSnapshot' $plcName $relPath $b.Name $lang $sfile (Get-Item -LiteralPath $sfile).Length ''
                    } catch {
                        Add-Row 'DbSnapshot' $plcName $relPath $b.Name $lang '' 0 $_.Exception.Message
                    }
                }
            }
        } catch {
            Add-Row 'Block' $plcName $relPath $b.Name $lang '' 0 $_.Exception.Message
        }
    }
    foreach ($g in @($group.Groups)) {
        $sub = if ($relPath) { Join-Path $relPath (SafeName $g.Name) } else { SafeName $g.Name }
        Parse-Blocks $g $sub $plcRoot $plcName
    }
}
function Parse-Types($group, [string]$relPath, [string]$plcRoot, [string]$plcName) {
    foreach ($t in @($group.Types)) {
        $dir = Join-Path $plcRoot (Join-Path 'PLC data types' $relPath)
        $null = New-Item -ItemType Directory -Path $dir -Force
        $file = Join-Path $dir ((SafeName $t.Name) + '.xml')
        try {
            $t.Export($file, [Siemens.Engineering.ExportOptions]::None)
            Add-Row 'Type' $plcName $relPath $t.Name '' $file (Get-Item -LiteralPath $file).Length ''
        } catch {
            Add-Row 'Type' $plcName $relPath $t.Name '' '' 0 $_.Exception.Message
        }
    }
    foreach ($g in @($group.Groups)) {
        $sub = if ($relPath) { Join-Path $relPath (SafeName $g.Name) } else { SafeName $g.Name }
        Parse-Types $g $sub $plcRoot $plcName
    }
}
function Parse-TagTables($group, [string]$relPath, [string]$plcRoot, [string]$plcName) {
    foreach ($tt in @($group.TagTables)) {
        $dir = Join-Path $plcRoot (Join-Path 'PLC tags' $relPath)
        $null = New-Item -ItemType Directory -Path $dir -Force
        $file = Join-Path $dir ((SafeName $tt.Name) + '.xml')
        try {
            $tt.Export($file, [Siemens.Engineering.ExportOptions]::None)
            Add-Row 'TagTable' $plcName $relPath $tt.Name '' $file (Get-Item -LiteralPath $file).Length ''
        } catch {
            Add-Row 'TagTable' $plcName $relPath $tt.Name '' '' 0 $_.Exception.Message
        }
    }
    foreach ($g in @($group.Groups)) {
        $sub = if ($relPath) { Join-Path $relPath (SafeName $g.Name) } else { SafeName $g.Name }
        Parse-TagTables $g $sub $plcRoot $plcName
    }
}

# 设备级 AML：逐个设备试，跳过已知不支持的类型（HMI / 驱动 / SCALANCE）
function Export-AmlPerDevice($proj, [string]$outDir, [string]$plcName) {
    $cax = Get-GenericService $proj ([Siemens.Engineering.Cax.CaxProvider])
    if ($null -eq $cax) { L 'AML: SKIP（无 CaxProvider）'; return }
    $done = 0; $skip = 0
    foreach ($dev in @($proj.Devices)) {
        $name = ''
        try { $name = $dev.Name } catch { }
        $tid = ''
        try { $tid = $dev.TypeIdentifier } catch { }
        if ($tid -match 'Hmi|HMI|Scalance|Drive|S120|G120') {
            $skip++; Add-Row 'Aml' $plcName '' $name '' '' 0 "SKIP unsupported type: $tid"; continue
        }
        $f = Join-Path $outDir ((SafeName $name) + '.aml')
        try {
            $cax.Export($dev, (New-Object System.IO.FileInfo $f),
                             (New-Object System.IO.FileInfo (Join-Path $outDir ((SafeName $name) + '.log'))))
            if (Test-Path -LiteralPath $f) {
                $done++; Add-Row 'Aml' $plcName '' $name '' $f (Get-Item -LiteralPath $f).Length ''
            } else {
                Add-Row 'Aml' $plcName '' $name '' '' 0 'export returned but file missing'
            }
        } catch {
            Add-Row 'Aml' $plcName '' $name '' '' 0 $_.Exception.Message
        }
    }
    L ("AML: 成功 $done 个设备，跳过 $skip 个不支持类型")
}

# --------------------------------------------------------------------------
if (-not (Test-Path -LiteralPath $Out)) { $null = New-Item -ItemType Directory -Path $Out -Force }

try {
    $asm = [System.Reflection.Assembly]::LoadFrom($Dll)
    $null = [Siemens.Engineering.TiaPortal]
    L ('Openness: ' + $asm.GetName().Version + '  ' + $Dll)
} catch {
    L ('LOAD_FAIL: ' + $_.Exception.Message)
    $log -join "`r`n" | Set-Content -LiteralPath (Join-Path $Out 'export-log.txt') -Encoding UTF8
    exit 2
}

$tia = $null
$proj = $null
$ownTia = $false
$summary = [ordered]@{ mode = ''; tia_version = ''; dll = $Dll; project = ''; project_path = ''; plcs = @(); aml = 'off' }
try {
    if ($Project) {
        # 模式 A：无界面实例直接打开工程文件（不需要用户先开博途）
        if (-not (Test-Path -LiteralPath $Project)) { throw ('工程文件不存在: ' + $Project) }
        $sw = [Diagnostics.Stopwatch]::StartNew()
        $tia = New-Object Siemens.Engineering.TiaPortal -ArgumentList ([Siemens.Engineering.TiaPortalMode]::WithoutUserInterface)
        $ownTia = $true
        L 'Mode: headless open（自建实例，只读，结束 Dispose）'
        $proj = $tia.Projects.Open((New-Object System.IO.FileInfo $Project))
        $summary.mode = 'headless'
        L ('Opened in {0:N1}s' -f $sw.Elapsed.TotalSeconds)
    } else {
        # 模式 B：附着用户已打开的实例
        $procs = [Siemens.Engineering.TiaPortal]::GetProcesses()
        L ('TIA processes: ' + $procs.Count)
        if ($procs.Count -lt 1) { throw 'NO_INSTANCE：没有可附着的 TIA 实例（改用 -Project <工程文件> 可直接打开）' }
        $tia = $procs[0].Attach()
        $summary.mode = 'attach'
        L 'Mode: attach (read-only, no save, no close)'
        L ('Open projects: ' + $tia.Projects.Count)

        if ($ProjectNameLike) {
            foreach ($p in $tia.Projects) { if ($p.Name -like $ProjectNameLike) { $proj = $p; break } }
        }
        if ($null -eq $proj -and $tia.Projects.Count -ge 1) { $proj = $tia.Projects[0] }
    }
    if ($null -eq $proj) { throw 'No open project found.' }

    $summary.project = $proj.Name
    $summary.project_path = $proj.Path.FullName
    L ('Project: ' + $proj.Name)
    L ('Path   : ' + $proj.Path.FullName)

    # ---- 1) 块 / UDT / 变量表（先做，最关键）----
    $plcTargets = New-Object System.Collections.Generic.List[object]
    foreach ($dev in @($proj.Devices)) {
        $softwares = New-Object System.Collections.Generic.List[object]
        $seen = @{}
        foreach ($item in $dev.DeviceItems) { foreach ($s in (Get-SoftwareList $item)) {
            $key = $s.GetType().FullName + '|' + $s.Name
            if (-not $seen.ContainsKey($key)) { $seen[$key] = 1; $softwares.Add($s) }
        } }
        foreach ($sw in $softwares) {
            if ($sw.GetType().FullName -ne 'Siemens.Engineering.SW.PlcSoftware') { continue }
            if ($Plc -and $sw.Name -notlike $Plc) { L ('skip PLC: ' + $sw.Name); continue }
            $plcTargets.Add($sw)
        }
    }

    # 先统计将导出的对象数，供前端百分比进度使用（只枚举，不导出）
    $script:progressTotal = 0
    foreach ($sw in $plcTargets) {
        if (-not $NoBlocks) {
            $script:progressTotal += [int](Count-Blocks $sw.BlockGroup)
            $script:progressTotal += [int](Count-Types $sw.TypeGroup)
            $script:progressTotal += [int](Count-TagTables $sw.TagTableGroup)
            if ($WithDbSnapshot) {
                $script:progressTotal += [int](Count-DataBlocks $sw.BlockGroup)
            }
        }
    }
    if ($WithAml) { $script:progressTotal += @($proj.Devices).Count }
    $script:progressPhase = 'export'
    Write-ProgressFile 'export' '准备导出' -Force
    L ('进度: 预计对象 ' + $script:progressTotal + ' 个')

    foreach ($sw in $plcTargets) {
        $summary.plcs += $sw.Name
        if ($Compile) {
            if ($ownTia) {
                L ('COMPILE: 开始（内存态，不保存） ' + $sw.Name)
                $script:progressPhase = 'compile'
                Write-ProgressFile 'compile' ('编译 ' + $sw.Name) -Force
                Compile-Plc $sw $sw.Name
                $script:progressPhase = 'export'
            } else {
                L 'WARN: -Compile 只在 -Project 自建实例下生效，已忽略（附着模式不改工程）'
            }
        }
        if ($NoBlocks) { continue }
        $plcRoot = Join-Path $Out (SafeName $sw.Name)
        $null = New-Item -ItemType Directory -Path $plcRoot -Force
        L ('PLC: ' + $sw.Name)
        Parse-Blocks    $sw.BlockGroup     '' $plcRoot $sw.Name
        Parse-Types     $sw.TypeGroup      '' $plcRoot $sw.Name
        Parse-TagTables $sw.TagTableGroup  '' $plcRoot $sw.Name
    }

    # ---- 2) AML（最后做，且默认关闭：会遍历全部设备，遇 HMI 失败并可能拖崩实例）----
    if ($WithAml) {
        $amlDir = Join-Path $Out 'AML'
        $null = New-Item -ItemType Directory -Path $amlDir -Force
        L 'AML: 开始（设备级，跳过 HMI/驱动/交换机）'
        $script:progressPhase = 'aml'
        Write-ProgressFile 'aml' 'AML 设备导出' -Force
        Export-AmlPerDevice $proj $amlDir ''
        $summary.aml = 'attempted'
    }
} catch {
    L ('FATAL: ' + $_.Exception.Message)
    if ($_.Exception.InnerException) { L ('  inner: ' + $_.Exception.InnerException.Message) }
} finally {
    try { if ($null -ne $tia) { $tia.Dispose() } } catch { }
}

$script:progressPhase = 'finished'
Write-ProgressFile 'finished' '导出结束' -Force

# --------------------------------------------------------------------------
$rows | Sort-Object Kind, Plc, Group, Name | Export-Csv -LiteralPath (Join-Path $Out 'index.csv') -NoTypeInformation -Encoding UTF8

$ok = @($rows | Where-Object { $_.Error -eq '' }).Count
$bad = @($rows | Where-Object { $_.Error -ne '' }).Count
$byKind = @($rows | Group-Object Kind | Sort-Object Name | ForEach-Object {
    [pscustomobject]@{ kind = $_.Name; total = $_.Count; failed = @($_.Group | Where-Object { $_.Error -ne '' }).Count }
})
$summary['counts'] = $byKind
$summary['total'] = $rows.Count
$summary['failed'] = $bad
$summary['elapsed_seconds'] = [math]::Round(((Get-Date) - $startedAt).TotalSeconds, 1)

if ($compileStates.Count -gt 0) {
    # 注意：PS 5.1 下 @($list[object]) 会抛“参数类型不匹配”，必须用 ToArray()
    $compileReport = [ordered]@{
        generated = (Get-Date).ToString('s')
        mode      = $summary.mode
        objects   = $compileStates.ToArray()
        messages  = $compileMessages.ToArray()
    }
    $compileReport | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $Out 'compile-report.json') -Encoding UTF8
    $summary['compile_report'] = 'compile-report.json'
    L ('COMPILE: 明细 → compile-report.json（对象 ' + $compileStates.Count + '，消息 ' + $compileMessages.Count + '）')
}

$summary | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $Out 'manifest.json') -Encoding UTF8

L ('Exported OK = ' + $ok + '   Failed = ' + $bad)
foreach ($b in @($rows | Where-Object { $_.Error -ne '' })) { L ('  FAIL ' + $b.Kind + ' ' + $b.Name + ' : ' + $b.Error) }
L 'DONE'
$log -join "`r`n" | Set-Content -LiteralPath (Join-Path $Out 'export-log.txt') -Encoding UTF8
exit 0
