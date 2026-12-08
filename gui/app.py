"""GUI 启动入口。"""

from __future__ import annotations

import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from gui.main_window import MainWindow


def run(
    config_path: str = "config.yml",
    links=None,
    auto_start: bool = False,
    save_path=None,
    live_url=None,
    live_seconds: int = 0,
) -> int:
    if os.name == "nt":
        # 高分屏按系统缩放，避免 1440x900 下字体糊
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )

    app = QApplication(sys.argv)
    app.setApplicationName("抖音批量下载器")
    app.setApplicationDisplayName("抖音批量下载器")

    from gui.icons import app_icon

    icon = app_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)

    font = QFont("Microsoft YaHei UI", 10)
    app.setFont(font)

    window = MainWindow(
        config_path,
        links=links,
        auto_start=auto_start,
        save_path=save_path,
        live_url=live_url,
        live_seconds=live_seconds,
    )
    window.show()
    return app.exec()