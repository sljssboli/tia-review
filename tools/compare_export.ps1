param(
    [string]$A = '',
    [string]$B = '',
    [string]$Project = '',
    [string]$Dll = '',
    [string]$Exe = '',
    [string]$WorkRoot = '',
    [switch]$Compile,
    [switch]$Snapshot,
    [switch]$Aml,
    [string]$ReportOut = ''
)
# 导出结果 A/B 对比：PS 版（tools\export_all.ps1）vs C# 版（tools\csharp\TiaExport.exe）
#
# 两种用法：
#   1) 只比较两个已有导出目录
#      powershell -File tools\compare_export.ps1 -A C:\tx\ps -B C:\tx\cs
#   2) 现场跑完再比（需要工程文件 + 编译好的 exe）
#      powershell -File tools\compare_export.ps1 -Project D:\x.ap19 `
#          -Dll "C:\Program Files\Siemens\Automation\Portal V19\PublicAPI\V19\Siemens.Engineering.dll" `
#          -Exe tools\csharp\bin\TiaExport-V19.exe -WorkRoot C:\tx\ab
#
# 判定口径：XML/AML 文件清单与每个文件 SHA256 全等 + index.csv 行数/失败数一致 = 通过。
# 元数据文件（index.csv/manifest.json/export-log.txt/compile-report.json）不参与哈希比较。
$ErrorActionPreference = 'Stop'

$scriptDir = $PSScriptRoot
$metadataNames = @('index.csv', 'manifest.json', 'export-log.txt', 'compile-report.json')
$ps51 = 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe'

function Get-FileHashes([string]$path) {
    $bytes = [System.IO.File]::ReadAllBytes($path)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try { $raw = ([BitConverter]::ToString($sha.ComputeHash($bytes))).Replace('-', '') } finally { $sha.Dispose() }
    $norm = $raw
    if ([System.IO.Path]::GetExtension($path).ToLowerInvariant() -eq '.xml') {
        # TIA 会把导出时刻写进 <DocumentInfo><Created>，同一工程两次导出必然不同；比对时归一化
        $text = [System.Text.Encoding]::UTF8.GetString($bytes)
        $text = [regex]::Replace($text, '<Created>[^<]*</Created>', '<Created/>')
        $sha2 = [System.Security.Cryptography.SHA256]::Create()
        try {
            $norm = ([BitConverter]::ToString($sha2.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($text)))).Replace('-', '')
        } finally { $sha2.Dispose() }
    }
    return [pscustomobject]@{ Length = $bytes.Length; Raw = $raw; Norm = $norm }
}

function Get-Inventory([string]$root) {
    $inv = @{}
    if (-not (Test-Path -LiteralPath $root)) { return $inv }
    $rootFull = (Resolve-Path -LiteralPath $root).Path.TrimEnd([char[]]@('\', '/'))
    foreach ($f in Get-ChildItem -LiteralPath $rootFull -Recurse -File) {
        if ($metadataNames -contains $f.Name.ToLowerInvariant()) { continue }
        $rel = $f.FullName.Substring($rootFull.Length).TrimStart([char[]]@('\', '/')).Replace('\', '/')
        $inv[$rel] = Get-FileHashes $f.FullName
    }
    return $inv
}

function Get-IndexStats([string]$root) {
    $csv = Join-Path $root 'index.csv'
    if (-not (Test-Path -LiteralPath $csv)) { return $null }
    $rows = @(Import-Csv -LiteralPath $csv -Encoding UTF8)
    $failed = @($rows | Where-Object { $_.Error -ne '' }).Count
    $byKind = @($rows | Group-Object Kind | Sort-Object Name | ForEach-Object {
        [pscustomobject]@{
            Kind   = $_.Name
            Total  = $_.Count
            Failed = @($_.Group | Where-Object { $_.Error -ne '' }).Count
        }
    })
    return [pscustomobject]@{ Total = $rows.Count; Failed = $failed; ByKind = $byKind }
}

function Get-ManifestSeconds([string]$root) {
    $manifest = Join-Path $root 'manifest.json'
    if (-not (Test-Path -LiteralPath $manifest)) { return $null }
    try {
        $json = Get-Content -LiteralPath $manifest -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($null -ne $json.elapsed_seconds) { return [double]$json.elapsed_seconds }
    } catch { }
    return $null
}

if ($Project -and $Dll -and $Exe) {
    if (-not (Test-Path -LiteralPath $Project)) { throw "工程文件不存在: $Project" }
    if (-not (Test-Path -LiteralPath $Dll)) { throw "Openness 程序集不存在: $Dll" }
    $exePath = if (Test-Path -LiteralPath $Exe) { (Resolve-Path -LiteralPath $Exe).Path } else { throw "exe 不存在: $Exe" }
    if (-not $WorkRoot) { $WorkRoot = Join-Path $env:TEMP ('tia-export-ab-' + (Get-Date -Format 'yyyyMMdd-HHmmss')) }
    $psOut = Join-Path $WorkRoot 'ps'
    $csOut = Join-Path $WorkRoot 'cs'

    Write-Output ("A/B 工作目录: " + $WorkRoot)
    Write-Output '--- 1/2 PS 版导出 ---'
    $psArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $scriptDir 'export_all.ps1'),
                '-Out', $psOut, '-Project', $Project, '-Dll', $Dll)
    if ($Compile) { $psArgs += '-Compile' }
    if ($Snapshot) { $psArgs += '-WithDbSnapshot' }
    if ($Aml) { $psArgs += '-WithAml' }
    $sw = [Diagnostics.Stopwatch]::StartNew()
    & $ps51 @psArgs
    $psExit = $LASTEXITCODE
    $psSeconds = $sw.Elapsed.TotalSeconds

    Write-Output '--- 2/2 C# 版导出 ---'
    $csArgs = @('--dll', $Dll, '--out', $csOut, '--project', $Project)
    if ($Compile) { $csArgs += '--compile' }
    if ($Snapshot) { $csArgs += '--snapshot' }
    if ($Aml) { $csArgs += '--aml' }
    $sw.Restart()
    & $exePath @csArgs
    $csExit = $LASTEXITCODE
    $csSeconds = $sw.Elapsed.TotalSeconds

    $A = $psOut
    $B = $csOut
    Write-Output ("PS exit={0}  {1:N1}s   C# exit={2}  {3:N1}s" -f $psExit, $psSeconds, $csExit, $csSeconds)
}

if (-not $A -or -not $B) { throw '需要 -A/-B（两个导出目录），或同时提供 -Project/-Dll/-Exe 跑 A/B' }
if (-not (Test-Path -LiteralPath $A)) { throw "A 目录不存在: $A" }
if (-not (Test-Path -LiteralPath $B)) { throw "B 目录不存在: $B" }

$invA = Get-Inventory $A
$invB = Get-Inventory $B
$onlyA = @($invA.Keys | Where-Object { -not $invB.ContainsKey($_) } | Sort-Object)
$onlyB = @($invB.Keys | Where-Object { -not $invA.ContainsKey($_) } | Sort-Object)
$changed = @($invA.Keys | Where-Object { $invB.ContainsKey($_) -and $invA[$_].Norm -ne $invB[$_].Norm } | Sort-Object)
$timestampOnly = @($invA.Keys | Where-Object {
    $invB.ContainsKey($_) -and $invA[$_].Norm -eq $invB[$_].Norm -and $invA[$_].Raw -ne $invB[$_].Raw
} | Sort-Object)

$stA = Get-IndexStats $A
$stB = Get-IndexStats $B

$md = New-Object System.Text.StringBuilder
function W([string]$s) { $null = $md.AppendLine($s) }

W('# 导出 A/B 对比')
W ''
W ('- A（PS 版）：`' + $A + '`')
W ('- B（C# 版）：`' + $B + '`')
W ('- 时间：' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
W ''
W '## 计数'
W ''
W '| 项 | A | B |'
W '|---|---|---|'
$ta = if ($stA) { $stA.Total } else { '-' }
$tb = if ($stB) { $stB.Total } else { '-' }
$fa = if ($stA) { $stA.Failed } else { '-' }
$fb = if ($stB) { $stB.Failed } else { '-' }
W ('| index 行数 | ' + $ta + ' | ' + $tb + ' |')
W ('| 失败行数 | ' + $fa + ' | ' + $fb + ' |')
W ('| 参与哈希的文件数 | ' + $invA.Count + ' | ' + $invB.Count + ' |')
$secA = Get-ManifestSeconds $A
$secB = Get-ManifestSeconds $B
if ($null -ne $secA -or $null -ne $secB) {
    $pa = if ($null -ne $secA) { ('{0:N1}s' -f $secA) } else { '-' }
    $pb = if ($null -ne $secB) { ('{0:N1}s' -f $secB) } else { '-' }
    W ('| manifest 记录耗时 | ' + $pa + ' | ' + $pb + ' |')
}
W ''

if ($stA -and $stB) {
    $kinds = @(@($stA.ByKind | ForEach-Object { $_.Kind }) + @($stB.ByKind | ForEach-Object { $_.Kind }) | Sort-Object -Unique)
    W '## 按 Kind'
    W ''
    W '| Kind | A total/failed | B total/failed |'
    W '|---|---|---|'
    foreach ($k in $kinds) {
        $ka = $stA.ByKind | Where-Object { $_.Kind -eq $k }
        $kb = $stB.ByKind | Where-Object { $_.Kind -eq $k }
        $cellA = if ($ka) { "$($ka.Total)/$($ka.Failed)" } else { '-' }
        $cellB = if ($kb) { "$($kb.Total)/$($kb.Failed)" } else { '-' }
        W ('| ' + $k + ' | ' + $cellA + ' | ' + $cellB + ' |')
    }
    W ''
}

function Add-DiffSection([string]$title, $items) {
    W ('## ' + $title + '（' + $items.Count + '）')
    W ''
    if ($items.Count -eq 0) { W '无'; W ''; return }
    $limit = 20
    foreach ($i in @($items | Select-Object -First $limit)) { W ('- `' + $i + '`') }
    if ($items.Count -gt $limit) { W ('- ... 另有 ' + ($items.Count - $limit) + ' 项') }
    W ''
}

Add-DiffSection '仅 A 有' $onlyA
Add-DiffSection '仅 B 有' $onlyB
Add-DiffSection '内容不同（已归一化 <Created>）' $changed
Add-DiffSection '仅 <Created> 时间戳不同（不影响结论）' $timestampOnly

$countsMatch = ($null -eq $stA -and $null -eq $stB) -or ($stA -and $stB -and $stA.Total -eq $stB.Total -and $stA.Failed -eq $stB.Failed)
$identical = ($onlyA.Count -eq 0 -and $onlyB.Count -eq 0 -and $changed.Count -eq 0 -and $countsMatch)

W '## 结论'
W ''
if ($identical) {
    W '**通过**：文件清单与每个文件 SHA256 全等，index.csv 行数/失败数一致。'
} else {
    W '**未通过**：存在差异，见上表。'
}
W ''
W '> 说明：`index.csv`/`manifest.json`/`export-log.txt`/`compile-report.json` 是元数据，不参与哈希比较；'
W '> 每个 XML 的 `<DocumentInfo><Created>` 是 TIA 写入的导出时刻，比较前已归一化。'

$report = $md.ToString()
Write-Output $report
if ($ReportOut) {
    $dir = Split-Path -Parent $ReportOut
    if ($dir -and -not (Test-Path -LiteralPath $dir)) { $null = New-Item -ItemType Directory -Path $dir -Force }
    [System.IO.File]::WriteAllText($ReportOut, $report, (New-Object System.Text.UTF8Encoding($true)))
    Write-Output ('报告已写入: ' + $ReportOut)
}

if ($identical) { exit 0 } else { exit 1 }
