#requires -Version 5.1
<#
.SYNOPSIS
    构建 Windows 单文件分发版 tia-review.exe。
.DESCRIPTION
    PyInstaller 只在构建阶段使用，安装在 tools/build/.venv 中；
    产物自身不依赖 Python 或任何第三方包。首次构建需要能访问 PyPI。
.PARAMETER Python
    用于创建构建虚拟环境的 Python（默认 python）。
.PARAMETER NoVenv
    不创建虚拟环境，直接使用 -Python 指定的解释器安装/运行 PyInstaller。
.PARAMETER SkipInstall
    跳过 pip 安装（虚拟环境里已有 PyInstaller 时使用）。
#>
[CmdletBinding()]
param(
    [string]$Python = "python",
    [switch]$NoVenv,
    [switch]$SkipInstall
)

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = (Resolve-Path (Join-Path $here "..\..")).Path

if ($NoVenv) {
    $py = $Python
} else {
    $venv = Join-Path $here ".venv"
    $venvPython = Join-Path $venv "Scripts\python.exe"
    if (-not (Test-Path $venvPython)) {
        & $Python -m venv $venv
        if ($LASTEXITCODE -ne 0) { throw "创建构建虚拟环境失败" }
    }
    $py = $venvPython
}

if (-not $SkipInstall) {
    & $py -m pip install --disable-pip-version-check --upgrade pip pyinstaller
    if ($LASTEXITCODE -ne 0) { throw "安装 PyInstaller 失败（构建机首次需要 PyPI 访问）" }
}

Push-Location $root
try {
    & $py -m PyInstaller --noconfirm --clean `
        --distpath (Join-Path $root "dist") `
        --workpath (Join-Path $root "build") `
        (Join-Path $here "tia-review.spec")
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller 打包失败" }
} finally {
    Pop-Location
}

$exe = Join-Path $root "dist\tia-review.exe"
if (-not (Test-Path $exe)) { throw "未生成 $exe" }
Write-Host ""
Write-Host "已生成: $exe" -ForegroundColor Green
