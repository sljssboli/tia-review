param(
    [Parameter(Mandatory = $true)][string]$Out,
    [Parameter(Mandatory = $true)][string]$Group,
    [string]$Dll = 'C:\Program Files\Siemens\Automation\Portal V19\PublicAPI\V19\Siemens.Engineering.dll',
    [string]$ProjectNameLike = '',
    [string]$Plc = ''
)
# 只读：把指定块组（递归子组）导出为 SimaticML。附着已打开的 TIA 实例，不保存、不关闭。
# 用法（V17/V18/V19/V20 只需换 -Dll）：
#   powershell.exe -File export_group.ps1 -Out C:\tx\v19 -Group "_SICAR_Types_PLC" -Dll "...\Portal V19\PublicAPI\V19\Siemens.Engineering.dll"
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

$log = New-Object System.Collections.Generic.List[string]
function L([string]$s) { $log.Add([string]$s); Write-Output ([string]$s) }

function SafeName([string]$n) {
    if ([string]::IsNullOrWhiteSpace($n)) { return '_' }
    return ($n -replace '[\\/:*?"<>|]', '_').Trim()
}
function Get-GenericService($item, [Type]$type) {
    foreach ($mi in $item.GetType().GetMethods()) {
        if ($mi.Name -eq 'GetService' -and $mi.IsGenericMethodDefinition -and $mi.GetParameters().Count -eq 0) {
            return $mi.MakeGenericMethod($type).Invoke($item, @())
        }
    }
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
function Get-GroupByPath($root, [string]$name) {
    foreach ($g in @($root.Groups)) { if ($g.Name -eq $name) { return $g } }
    foreach ($g in @($root.Groups)) { $r = Get-GroupByPath $g $name; if ($null -ne $r) { return $r } }
    return $null
}
function Export-Group($group, [string]$dir) {
    $null = New-Item -ItemType Directory -Path $dir -Force
    $n = 0
    foreach ($b in @($group.Blocks)) {
        $f = Join-Path $dir ((SafeName $b.Name) + '.xml')
        try { $b.Export($f, [Siemens.Engineering.ExportOptions]::None); $n++ }
        catch { L ('  FAIL ' + $b.Name + ' : ' + $_.Exception.Message) }
    }
    foreach ($g in @($group.Groups)) {
        $n += (Export-Group $g (Join-Path $dir (SafeName $g.Name)))
    }
    return $n
}

$null = [System.Reflection.Assembly]::LoadFrom($Dll)
$null = [Siemens.Engineering.TiaPortal]
$procs = [Siemens.Engineering.TiaPortal]::GetProcesses()
L ('TIA processes: ' + $procs.Count)
if ($procs.Count -lt 1) { L 'NO_INSTANCE'; exit 1 }
$tia = $procs[0].Attach()
try {
    if ($ProjectNameLike) {
        foreach ($p in $tia.Projects) { if ($p.Name -like $ProjectNameLike) { $proj = $p; break } }
    }
    if ($null -eq $proj) { $proj = $tia.Projects[0] }
    L ('Project: ' + $proj.Name)

    foreach ($dev in $proj.Devices) {
        $softwares = New-Object System.Collections.Generic.List[object]
        $seen = @{}
        foreach ($item in $dev.DeviceItems) { foreach ($s in (Get-SoftwareList $item)) {
            $key = $s.GetType().FullName + '|' + $s.Name
            if (-not $seen.ContainsKey($key)) { $seen[$key] = 1; $softwares.Add($s) }
        } }
        foreach ($sw in $softwares) {
            if ($sw.GetType().FullName -ne 'Siemens.Engineering.SW.PlcSoftware') { continue }
            if ($Plc -and $sw.Name -notlike $Plc) { continue }
            L ('PLC: ' + $sw.Name)
            $grp = Get-GroupByPath $sw.BlockGroup $Group
            if ($null -eq $grp) { L ('  GROUP NOT FOUND: ' + $Group); continue }
            $dest = Join-Path (Join-Path $Out (SafeName $sw.Name)) (SafeName $Group)
            $cnt = Export-Group $grp $dest
            L ('  exported blocks: ' + $cnt + ' -> ' + $dest)
        }
    }
} catch {
    L ('FATAL: ' + $_.Exception.Message)
    if ($_.Exception.InnerException) { L ('  inner: ' + $_.Exception.InnerException.Message) }
} finally {
    try { $tia.Dispose() } catch { }
}
L 'DONE'
exit 0

