# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：带界面版（PySide6），单文件、无控制台窗口。

构建：
    python -m PyInstaller build_exe/douyin_dl_gui.spec --noconfirm --clean --distpath dist --workpath build\\pyinstaller
"""

import os
import sys

from PyInstaller.utils.hooks import collect_all, collect_submodules

PROJECT_ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
sys.path.insert(0, PROJECT_ROOT)

datas = [
    (os.path.join(PROJECT_ROOT, "config.example.yml"), "."),
    (os.path.join(PROJECT_ROOT, "assets", "app_icon.png"), "assets"),
]
binaries = []
hiddenimports = [
    "aiosqlite",
    "aiofiles",
    "yaml",
    "gmssl",
    "rich",
    "playwright.async_api",
    "gui.app",
    "gui.main_window",
    "gui.glass",
    "gui.title_bar",
    "gui.worker",
    "gui.live_worker",
    "gui.cookie_worker",
    "gui.history_view",
    "gui.icons",
    "storage.history_store",
    "core.live_downloader",
]

# Playwright 需要随包携带 node 驱动
for package in ("playwright",):
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(package)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

hiddenimports += collect_submodules("aiohttp")

a = Analysis(
    [os.path.join(SPECPATH, "gui_entry.py")],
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
        "pytest",
        "playwright.sync_api",
        # 砍掉没用到的 Qt 大模块，控制体积
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebEngineQuick",
        "PySide6.QtQuick",
        "PySide6.QtQuick3D",
        "PySide6.QtQml",
        "PySide6.Qt3DCore",
        "PySide6.Qt3DRender",
        "PySide6.QtCharts",
        "PySide6.QtDataVisualization",
        "PySide6.QtMultimedia",
        "PySide6.QtMultimediaWidgets",
        "PySide6.QtBluetooth",
        "PySide6.QtPositioning",
        "PySide6.QtSql",
        "PySide6.QtTest",
        "PySide6.QtOpenGL",
        "PySide6.QtPdf",
        "PySide6.QtSerialPort",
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
    name="douyin-dl-gui",
    icon=os.path.join(PROJECT_ROOT, "assets", "app_icon.ico"),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)