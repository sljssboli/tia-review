param(
    [string]$Dll = '',
    [string]$OutDir = '',
    [switch]$AllVersions,
    [ValidateSet('x64', 'x86')][string]$Platform = 'x64'
)
# 编译 C# 导出器（tools\csharp\TiaExport.cs）。
# 只用 Windows 自带的 csc.exe（.NET Framework 4.x），不装 .NET SDK、不用 NuGet。
#
# 用法：
#   # 单版本（推荐：编译时引用的版本 = 运行时 --dll 的版本）
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\csharp\build.ps1 `
#       -Dll "C:\Program Files\Siemens\Automation\Portal V19\PublicAPI\V19\Siemens.Engineering.dll"
#
#   # 一次编出 V16/V17/V19 三份（本机装了哪些就编哪些）
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\csharp\build.ps1 -AllVersions
$ErrorActionPreference = 'Stop'

$scriptDir = $PSScriptRoot
$source = Join-Path $scriptDir 'TiaExport.cs'
if (-not (Test-Path -LiteralPath $source)) { throw "源码不存在: $source" }

if ($Platform -eq 'x64') {
    $candidates = @(
        'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe',
        'C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe'
    )
} else {
    $candidates = @(
        'C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe'
    )
}
$csc = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $csc) { throw '找不到 csc.exe：需要 .NET Framework 4.x（Windows 自带）' }

function Get-TiaTag([string]$dllPath) {
    $m = [regex]::Match($dllPath, 'Portal V(?<p>\d+)\\PublicAPI\\V(?<v>[0-9.]+)\\Siemens\.Engineering\.dll', 'IgnoreCase')
    if ($m.Success) { return ('V' + $m.Groups['p'].Value) }
    $ver = [System.Reflection.AssemblyName]::GetAssemblyName($dllPath).Version
    return ('asm' + $ver.Major)
}

function Build-One([string]$dllPath) {
    if (-not (Test-Path -LiteralPath $dllPath)) { throw "Openness 程序集不存在: $dllPath" }
    $tag = Get-TiaTag $dllPath
    $target = if ($OutDir) { $OutDir } else { Join-Path $scriptDir 'bin' }
    if (-not (Test-Path -LiteralPath $target)) { $null = New-Item -ItemType Directory -Path $target -Force }
    $exe = Join-Path $target ("TiaExport-$tag.exe")

    $asmVersion = [System.Reflection.AssemblyName]::GetAssemblyName($dllPath).Version
    Write-Output ("BUILD {0}: 引用 Openness {1} ({2})" -f $tag, $asmVersion, $dllPath)

    $cscArgs = @(
        '-nologo',
        '-utf8output',
        '-codepage:65001',
        '-target:exe',
        ('-platform:' + $Platform),
        '-optimize+',
        ('-out:' + $exe),
        ('-r:' + $dllPath),
        '-r:System.Core.dll',
        $source
    )
    & $csc @cscArgs
    $code = $LASTEXITCODE
    if ($code -ne 0) { throw ("csc 编译失败（{0}）：exit {1}" -f $tag, $code) }
    $info = Get-Item -LiteralPath $exe
    $hash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash
    Write-Output ("OK   {0}  {1:N0} bytes  sha256={2}" -f $info.FullName, $info.Length, $hash)
}

if ($AllVersions) {
    $found = @()
    foreach ($major in 16, 17, 19) {
        $p = "C:\Program Files\Siemens\Automation\Portal V$major\PublicAPI\V$major\Siemens.Engineering.dll"
        if (Test-Path -LiteralPath $p) { $found += $p } else { Write-Output ("SKIP V{0}: 未安装" -f $major) }
    }
    if ($found.Count -eq 0) { throw '没有找到任何 TIA Openness 程序集（V16/V17/V19）' }
    foreach ($p in $found) { Build-One $p }
} else {
    if (-not $Dll) { throw '需要 -Dll "<Siemens.Engineering.dll>" 或 -AllVersions' }
    Build-One $Dll
}
