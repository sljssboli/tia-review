param(
    [Parameter(Mandatory = $true)][string]$Project,
    [string]$Dll = 'C:\Program Files\Siemens\Automation\Portal V19\PublicAPI\V19\Siemens.Engineering.dll'
)
# 只读探测：用无界面 TIA 实例直接打开工程文件（不依赖已打开的博途）。
# 不做任何修改；结束 Dispose（我们自己打开的实例，关闭即释放）。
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

Write-Output ("Project: " + $Project)
Write-Output ("Exists : " + (Test-Path -LiteralPath $Project))

$null = [System.Reflection.Assembly]::LoadFrom($Dll)
$null = [Siemens.Engineering.TiaPortal]

function Count-Blocks($group) {
    $n = @($group.Blocks).Count
    foreach ($g in @($group.Groups)) { $n += (Count-Blocks $g) }
    return $n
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

$tia = $null
try {
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $tia = New-Object Siemens.Engineering.TiaPortal -ArgumentList ([Siemens.Engineering.TiaPortalMode]::WithoutUserInterface)
    Write-Output ("Headless TIA started in {0:N1}s" -f $sw.Elapsed.TotalSeconds)
    $sw.Restart()
    $proj = $tia.Projects.Open((New-Object System.IO.FileInfo $Project))
    Write-Output ("Project opened in {0:N1}s" -f $sw.Elapsed.TotalSeconds)
    Write-Output ("Name: " + $proj.Name)
    foreach ($dev in @($proj.Devices)) {
        Write-Output ("  DEVICE: " + $dev.Name + "  type=" + $dev.TypeIdentifier)
        $softwares = New-Object System.Collections.Generic.List[object]
        $seen = @{}
        foreach ($item in $dev.DeviceItems) { foreach ($s in (Get-SoftwareList $item)) {
            $key = $s.GetType().FullName + '|' + $s.Name
            if (-not $seen.ContainsKey($key)) { $seen[$key] = 1; $softwares.Add($s) }
        } }
        foreach ($sw2 in $softwares) {
            $kind = $sw2.GetType().FullName
            if ($kind -eq 'Siemens.Engineering.SW.PlcSoftware') {
                Write-Output ("    PLC: " + $sw2.Name + "  blocks=" + (Count-Blocks $sw2.BlockGroup))
            } else {
                Write-Output ("    SW : " + $sw2.Name + "  (" + $kind + ")")
            }
        }
    }
} catch {
    Write-Output ("FAIL: " + $_.Exception.Message)
    if ($_.Exception.InnerException) { Write-Output ("  inner: " + $_.Exception.InnerException.Message) }
} finally {
    try { if ($tia -ne $null) { $tia.Dispose() } } catch { }
    Write-Output 'DONE'
}
exit 0
