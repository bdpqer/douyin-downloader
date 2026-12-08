# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：单文件、含 Playwright 驱动、不含直播录制器。

构建：
    python -m PyInstaller build_exe/douyin_dl.spec --noconfirm --clean
"""

import os
import sys

from PyInstaller.utils.hooks import collect_all, collect_submodules

PROJECT_ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
sys.path.insert(0, PROJECT_ROOT)

datas = [
    (os.path.join(PROJECT_ROOT, "config.example.yml"), "."),
]
binaries = []
hiddenimports = [
    "aiosqlite",
    "aiofiles",
    "yaml",
    "gmssl",
    "rich",
    "playwright.async_api",
]

# Playwright 需要随包携带 node 驱动
for package in ("playwright",):
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(package)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

hiddenimports += collect_submodules("aiohttp")

a = Analysis(
    [os.path.join(SPECPATH, "exe_entry.py")],
    pathex=[PROJECT_ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "DouyinLiveRecorder",
        "matplotlib",
        "numpy",
        "pandas",
        "PIL",
        "tkinter",
        "pytest",
        "playwright.sync_api",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="douyin-dl",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)