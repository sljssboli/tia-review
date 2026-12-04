param(
    [string]$Dll = 'C:\Program Files\Siemens\Automation\Portal V19\PublicAPI\V19\Siemens.Engineering.dll'
)
# 只读探测：列出 Openness 能看到的所有 TIA 实例（按版本），尝试逐个附着。输出全 ASCII。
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

Write-Output ("DLL: " + $Dll)
Write-Output ("DLL exists: " + (Test-Path -LiteralPath $Dll))
if (-not (Test-Path -LiteralPath $Dll)) { Write-Output 'NO_DLL'; exit 2 }

try {
    $asm = [System.Reflection.Assembly]::LoadFrom($Dll)
    Write-Output ("Loaded assembly: " + $asm.GetName().Version + "  " + $asm.Location)
} catch {
    Write-Output ("LOAD_FAIL: " + $_.Exception.Message)
    if ($_.Exception.InnerException) { Write-Output ("  inner: " + $_.Exception.InnerException.Message) }
    exit 3
}

try { $null = [Siemens.Engineering.TiaPortal] } catch { Write-Output ("TYPE_FAIL: " + $_.Exception.Message); exit 4 }

try {
    $procs = [Siemens.Engineering.TiaPortal]::GetProcesses()
} catch {
    Write-Output ("GETPROC_FAIL: " + $_.Exception.Message)
    exit 5
}

Write-Output ("PROCESS_COUNT: " + $procs.Count)
$i = 0
foreach ($p in $procs) {
    $i++
    $path = ''
    $ver = ''
    try { $path = $p.Path } catch { }
    try { $ver = $p.Version } catch { }
    Write-Output ("  [$i] id=" + $p.Id + " version=" + $ver + " path=" + $path + " mode=" + $p.Mode)
}

$i = 0
foreach ($p in $procs) {
    $i++
    Write-Output ("--- attach attempt [$i] id=" + $p.Id)
    $tia = $null
    try {
        $tia = $p.Attach()
        Write-Output ("    ATTACH OK. projects=" + $tia.Projects.Count)
        foreach ($pr in $tia.Projects) {
            Write-Output ("      PROJECT: " + $pr.Name + " | " + $pr.Path.FullName)
        }
    } catch {
        Write-Output ("    ATTACH FAIL: " + $_.Exception.Message)
        if ($_.Exception.InnerException) { Write-Output ("      inner: " + $_.Exception.InnerException.Message) }
    } finally {
        try { if ($null -ne $tia) { $tia.Dispose() } } catch { }
    }
}
Write-Output 'DONE'
exit 0
