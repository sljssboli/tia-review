# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：单文件 exe，内置前端与标准参数。"""

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
IMPL_DIR = SRC / "tia_review" / "rules" / "impl"

# 规则是运行时按目录自动发现的，PyInstaller 静态分析看不到，需显式收集。
hiddenimports = collect_submodules("tia_review.rules.impl") + [
    f"tia_review.rules.{name}"
    for name in ("base", "categories", "consts", "naming", "projectinfo", "registry", "safety_util")
]

# 规则源码同时作为数据文件保留：registry 用 pkgutil 按目录枚举规则，
# 仅放进 PYZ 时目录里看不到 .py，会导致 exe 里规则数变成 0。
impl_datas = [
    (str(path), "tia_review/rules/impl")
    for path in sorted(IMPL_DIR.glob("*.py"))
]

datas = impl_datas + [
    (str(SRC / "tia_review" / "web_ui"), "tia_review/web_ui"),
    (str(ROOT / "standards"), "standards"),
    (str(ROOT / "goldens"), "goldens"),
    (str(ROOT / "tools" / "export_all.ps1"), "tools"),
]

a = Analysis(
    [str(ROOT / "tools" / "build" / "entry.py")],
    pathex=[str(SRC)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "tkinter"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="tia-review",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
