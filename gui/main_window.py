"""主窗口：链接输入、进度、日志、验证码提示。"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, List

import yaml
from PySide6.QtCore import QSize, Qt, QUrl, QSettings, QTimer, Slot
from PySide6.QtGui import QColor, QCursor, QDesktopServices, QFont, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from config.config_loader import ConfigLoader
from core.live_downloader import QUALITY_LABELS, find_ffmpeg
from gui.cookie_worker import CookieCaptureWorker
from gui.glass import enable_acrylic, enable_blur_behind, enable_system_backdrop
from gui.history_view import HistoryView
from gui.icons import app_icon, glyph_icon
from gui.live_worker import LiveProbeWorker, LiveRecordWorker
from gui.title_bar import TitleBar
from gui.worker import DownloadWorker
from utils.validators import extract_urls

STYLE = """
QWidget { font-family: "Microsoft YaHei UI", "Microsoft YaHei", sans-serif; font-size: 13px; color: #1b1d24; }
QMainWindow, MainWindow { background: transparent; }
QWidget#outer { background: transparent; }
QWidget#shell {
    background: qlineargradient(x1:0, y1:0, x2:0.4, y2:1,
        stop:0.00 rgba(212, 232, 255, 0.96),
        stop:0.35 rgba(178, 210, 252, 0.95),
        stop:0.72 rgba(136, 176, 242, 0.94),
        stop:1.00 rgba(104, 148, 226, 0.93));
    border: 1px solid rgba(255, 255, 255, 0.92);
    border-radius: 18px;
}
QWidget#titlebar { background: transparent; }
QScrollArea#tabScroll { background: transparent; border: none; }
QScrollArea#tabScroll > QWidget > QWidget { background: transparent; }
QScrollArea#tabScroll > QWidget > QScrollBar { background: transparent; }
QLabel#title { font-size: 15px; font-weight: 600; color: #161823; }
QLabel#subtitle { color: rgba(30, 46, 78, 0.85); font-size: 12px; }
QLabel#brandDot { background: #fe2c55; border-radius: 5px; }
QPushButton#winBtn {
    background: transparent; border: none; border-radius: 7px;
    padding: 0;
}
QPushButton#winBtn:hover { background: rgba(255, 255, 255, 0.68); }
QPushButton#winBtn:pressed { background: rgba(255, 255, 255, 0.9); }
QPushButton#winClose:hover { background: #fe2c55; }
QPushButton#winClose:pressed { background: #d81f47; }

QWidget#stepper {
    background: rgba(255, 255, 255, 0.88);
    border: 1px solid rgba(22, 24, 35, 0.10);
    border-radius: 9px;
}
QWidget#stepper:hover { border-color: rgba(254, 44, 85, 0.45); }
QToolButton#stepBtn {
    background: transparent; border: none; border-radius: 13px; padding: 0;
}
QToolButton#stepBtn:hover { background: rgba(254, 44, 85, 0.12); }
QToolButton#stepBtn:pressed { background: rgba(254, 44, 85, 0.22); }
QToolButton#stepBtn:disabled { background: transparent; }
QSpinBox#threadSpin {
    background: transparent; border: none; padding: 0;
    font-size: 13px; font-weight: 600; color: #1b1d24;
}
QSpinBox#threadSpin:focus { border: none; background: transparent; }
QSpinBox#threadSpin::up-button, QSpinBox#threadSpin::down-button { width: 0; border: none; }

QGroupBox {
    background: rgba(255, 255, 255, 0.44);
    border: 1px solid rgba(255, 255, 255, 0.80);
    border-radius: 14px;
    margin-top: 22px; padding: 10px 12px 10px 12px;
    font-weight: 600; color: #161823;
}
QGroupBox::title {
    subcontrol-origin: margin; subcontrol-position: top left;
    left: 14px; padding: 0 6px; background: transparent; color: #161823;
}
QLineEdit, QSpinBox, QPlainTextEdit {
    background: rgba(255, 255, 255, 0.88);
    border: 1px solid rgba(22, 24, 35, 0.10);
    border-radius: 9px; padding: 6px 9px;
    selection-background-color: #fe2c55; selection-color: #ffffff;
}
QLineEdit:focus, QSpinBox:focus, QPlainTextEdit:focus {
    border: 1px solid rgba(254, 44, 85, 0.65);
    background: rgba(255, 255, 255, 0.92);
}
QComboBox {
    background: rgba(255, 255, 255, 0.88);
    border: 1px solid rgba(22, 24, 35, 0.10);
    border-radius: 9px; padding: 4px 10px;
}
QComboBox:hover { border-color: rgba(254, 44, 85, 0.45); }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView {
    background: #ffffff; border: 1px solid rgba(22, 24, 35, 0.08);
    border-radius: 10px; padding: 4px;
    selection-background-color: #ffe9ef; selection-color: #b3133a;
    outline: none;
}
QPlainTextEdit#log {
    background: rgba(9, 20, 44, 0.90); color: #dfe8fb;
    border: 1px solid rgba(255, 255, 255, 0.12); border-radius: 12px;
}
QPushButton {
    background: rgba(255, 255, 255, 0.72);
    border: 1px solid rgba(22, 24, 35, 0.10);
    border-radius: 9px; padding: 7px 16px; color: #1b1d24;
}
QPushButton:hover { background: #ffffff; border-color: rgba(254, 44, 85, 0.55); color: #e02549; }
QPushButton:pressed { background: rgba(255, 255, 255, 0.95); }
QPushButton:disabled { color: rgba(27, 29, 36, 0.38); border-color: rgba(22, 24, 35, 0.06); }
QPushButton#primary {
    background: #fe2c55; border: 1px solid #fe2c55; color: #ffffff; font-weight: 600;
}
QPushButton#primary:hover { background: #ee2450; border-color: #ee2450; color: #ffffff; }
QPushButton#primary:pressed { background: #d81f47; }
QPushButton#primary:disabled { background: rgba(240, 179, 191, 0.85); border-color: transparent; color: #ffffff; }

QTabWidget::pane { border: none; background: transparent; }
QTabWidget::tab-bar { left: 2px; }
QTabBar::tab {
    background: rgba(255, 255, 255, 0.58);
    border: 1px solid rgba(255, 255, 255, 0.8);
    border-radius: 10px; padding: 7px 18px; margin-right: 8px;
    color: rgba(40, 42, 52, 0.78);
}
QTabBar::tab:hover { background: rgba(255, 255, 255, 0.72); }
QTabBar::tab:selected {
    background: rgba(255, 255, 255, 0.96);
    color: #e02549; font-weight: 600;
    border: 1px solid rgba(254, 44, 85, 0.28);
}

QProgressBar {
    background: rgba(96, 130, 190, 0.18); border: 1px solid rgba(60, 90, 150, 0.12); border-radius: 9px;
    min-height: 18px; max-height: 18px; text-align: center;
    color: #ffffff; font-size: 10px; font-weight: 600;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #fe2c55, stop:1 #ff7088);
    border-radius: 8px;
}
QTableWidget {
    background: rgba(255, 255, 255, 0.58);
    border: 1px solid rgba(255, 255, 255, 0.80);
    border-radius: 12px; gridline-color: rgba(22, 24, 35, 0.05);
    alternate-background-color: rgba(255, 255, 255, 0.34);
    selection-background-color: #ffe9ef; selection-color: #1b1d24;
}
QHeaderView::section {
    background: transparent; border: none;
    border-bottom: 1px solid rgba(22, 24, 35, 0.08);
    padding: 6px; color: rgba(58, 60, 70, 0.72); font-weight: 600;
}
QTableCornerButton::section { background: transparent; border: none; }
QTableWidget::item { padding: 2px 6px; }
QLabel#hint { color: rgba(48, 56, 74, 0.74); font-size: 12px; }

QLabel#captcha {
    background: rgba(255, 244, 229, 0.92);
    border: 1px solid rgba(255, 207, 143, 0.9);
    border-radius: 10px; color: #7a4a00; padding: 10px 12px; font-weight: 600;
}
QLabel#cookie_ok { color: #12804a; }
QLabel#cookie_bad { color: #bd2635; }

QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical {
    background: rgba(22, 24, 35, 0.18); border-radius: 5px; min-height: 30px;
}
QScrollBar::handle:vertical:hover { background: rgba(22, 24, 35, 0.30); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal {
    background: rgba(22, 24, 35, 0.18); border-radius: 5px; min-width: 30px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

QMenu {
    background: rgba(255, 255, 255, 0.97); border: 1px solid rgba(22, 24, 35, 0.08);
    border-radius: 10px; padding: 6px;
}
QMenu::item { padding: 6px 18px; border-radius: 7px; }
QMenu::item:selected { background: #ffe9ef; color: #b3133a; }
QStatusBar { background: transparent; color: rgba(58, 60, 70, 0.70); }
QToolTip {
    background: rgba(27, 29, 36, 0.94); color: #f2f3f5;
    border: none; border-radius: 8px; padding: 6px 9px;
}
"""


class MainWindow(QMainWindow):
    def __init__(
        self,
        config_path: str = "config.yml",
        *,
        links: List[str] | None = None,
        auto_start: bool = False,
        save_path: str | None = None,
        live_url: str | None = None,
        live_seconds: int = 0,
    ):
        super().__init__()
        self.config_path = config_path
        self.worker: DownloadWorker | None = None
        self.cookie_worker: CookieCaptureWorker | None = None
        self.live_probe: LiveProbeWorker | None = None
        self.live_worker: LiveRecordWorker | None = None
        self.live_room: dict | None = None
        self._rows: Dict[int, int] = {}
        self._auto_start = auto_start
        self._live_autostop = int(live_seconds or 0)

        self.setWindowTitle("抖音批量下载器")
        icon = app_icon()
        if not icon.isNull():
            self.setWindowIcon(icon)
        self.resize(1180, 940)
        self.setMinimumSize(1040, 820)
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAutoFillBackground(False)
        self.setStyleSheet(STYLE)

        outer = QWidget(objectName="outer")
        outer_layout = QVBoxLayout(outer)
        outer_layout.setContentsMargins(14, 14, 14, 14)
        outer_layout.setSpacing(0)
        self.setCentralWidget(outer)

        self.shell = QWidget(objectName="shell")
        self.shell.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer_layout.addWidget(self.shell)
        root = self.shell
        layout = QVBoxLayout(root)
        layout.setContentsMargins(18, 4, 18, 12)
        layout.setSpacing(10)

        self.title_bar = TitleBar("抖音批量下载器", "作品 / 主页 / 合集 / 音乐 · 浏览器签名兜底")
        layout.addWidget(self.title_bar)
        layout.addLayout(self._build_header())
        self.tabs = QTabWidget()
        self.tabs.addTab(self._scrollable(self._build_video_page()), "视频 / 作品下载")
        self.tabs.addTab(self._scrollable(self._build_live_page()), "直播录制")
        self.history_view = HistoryView(self.config_path)
        self.history_view.redownload.connect(self._apply_links)
        self.history_view.notify.connect(self._on_history_notice)
        self.tabs.addTab(self.history_view, "历史记录")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        layout.addWidget(self.tabs, 5)
        layout.addWidget(self._build_log(), 2)

        for box in self.findChildren(QGroupBox):
            self._add_glass_shadow(box)

        grip_row = QHBoxLayout()
        grip_row.addStretch(1)
        self._status = QLabel("就绪", objectName="subtitle")
        grip_row.addWidget(self._status)
        grip_row.addStretch(1)
        grip = QSizeGrip(self.shell)
        grip.setFixedSize(14, 14)
        grip_row.addWidget(grip, 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)
        layout.addLayout(grip_row)

        self._load_settings()
        self.tabs.setFocus()
        self._restore_geometry()

        if links:
            self.links_edit.setPlainText("\n".join(links))
        if save_path:
            self.path_edit.setText(save_path)
            self.live_dir_label.setText(save_path)
        if auto_start and self._collect_urls():
            QTimer.singleShot(400, self._on_start)
        if live_url:
            self.live_url.setText(live_url)
            self.tabs.setCurrentIndex(1)
            QTimer.singleShot(500, self._on_live_probe)

    # ---------------- 窗口外观 ----------------

    def showEvent(self, event):
        super().showEvent(event)
        if not getattr(self, "_glass_ready", False):
            self._glass_ready = True
            mode = os.environ.get("GLASS_MODE", "qt").lower()
            if mode == "blur":
                enable_blur_behind(self)
            elif mode == "dwm":
                enable_system_backdrop(self, kind=3)  # Win11 亚克力
            elif mode == "accent":
                alpha = int(os.environ.get("GLASS_ALPHA", "95"))
                if alpha > 0:
                    enable_acrylic(self, tint=(250, 251, 255), alpha=alpha)

    def _add_glass_shadow(self, widget: QWidget):
        """给卡片加一点投影，让磨砂背景上的卡片边界立起来。"""
        effect = QGraphicsDropShadowEffect(widget)
        effect.setBlurRadius(26)
        effect.setOffset(0, 6)
        effect.setColor(QColor(22, 24, 35, 38))
        widget.setGraphicsEffect(effect)

    # ---------------- 历史记录 ----------------

    def _on_tab_changed(self, index: int):
        if index == self.tabs.indexOf(self.history_view):
            self.history_view.refresh()

    def _apply_links(self, url: str):
        text = self.links_edit.toPlainText().strip()
        if text:
            self.links_edit.setPlainText(text + "\n" + url)
        else:
            self.links_edit.setPlainText(url)
        self.tabs.setCurrentIndex(0)
        self.links_edit.setFocus()
        self._show_status("已填入链接，可直接开始下载", 4000)

    def _on_history_notice(self, message: str):
        if message:
            self._show_status(message, 4000)

    def _show_status(self, message: str, timeout: int = 0):
        if not hasattr(self, "_status"):
            return
        self._status.setText(message)
        if timeout:
            QTimer.singleShot(timeout, lambda: self._status.setText("就绪"))

    # ---------------- 界面搭建 ----------------

    def _build_header(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addStretch(1)
        self.cookie_label = QLabel("Cookie：未检查")
        self.cookie_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row.addWidget(self.cookie_label)
        self.capture_btn = QPushButton("抓取 Cookie")
        self.capture_btn.setToolTip("打开浏览器，登录抖音后自动导出 Cookie 并写回 config.yml")
        self.capture_btn.setMinimumHeight(30)
        self.capture_btn.clicked.connect(self._on_capture_cookie)
        row.addWidget(self.capture_btn)
        return row

    def _scrollable(self, page: QWidget) -> QScrollArea:
        """把标签页塞进滚动区，窗口再小也不会把卡片裁掉。"""
        area = QScrollArea()
        area.setObjectName("tabScroll")
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.viewport().setAutoFillBackground(False)
        area.setWidget(page)
        return area

    def _build_video_page(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 10, 0, 0)
        box.setSpacing(8)
        box.addWidget(self._build_settings())
        box.addWidget(self._build_links())
        box.addWidget(self._build_actions())
        box.addWidget(self._build_captcha_bar())
        box.addLayout(self._build_progress())
        box.addWidget(self._build_table(), 1)
        return page

    def _build_live_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 10, 0, 0)
        outer.setSpacing(10)

        room_box = QGroupBox("直播间")
        grid = QGridLayout(room_box)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)

        grid.addWidget(QLabel("直播链接"), 0, 0)
        self.live_url = QLineEdit()
        self.live_url.setPlaceholderText("https://live.douyin.com/123456789")
        self.live_url.setMinimumHeight(32)
        self.live_url.returnPressed.connect(self._on_live_probe)
        grid.addWidget(self.live_url, 0, 1)
        self.live_probe_btn = QPushButton("解析")
        self.live_probe_btn.setMinimumHeight(32)
        self.live_probe_btn.clicked.connect(self._on_live_probe)
        grid.addWidget(self.live_probe_btn, 0, 2)

        self.live_anchor = QLabel("主播：—")
        self.live_status = QLabel("状态：—")
        row = QHBoxLayout()
        row.addWidget(self.live_anchor)
        row.addSpacing(24)
        row.addWidget(self.live_status)
        row.addStretch(1)
        grid.addLayout(row, 1, 0, 1, 3)

        self.live_title = QLabel("标题：—")
        self.live_title.setWordWrap(True)
        grid.addWidget(self.live_title, 2, 0, 1, 3)
        grid.setColumnStretch(1, 1)
        outer.addWidget(room_box)

        rec_box = QGroupBox("录制")
        grid2 = QGridLayout(rec_box)
        grid2.setHorizontalSpacing(10)
        grid2.setVerticalSpacing(10)

        grid2.addWidget(QLabel("清晰度"), 0, 0)
        self.live_quality = QComboBox()
        self.live_quality.addItems(list(QUALITY_LABELS))
        self.live_quality.setMinimumHeight(32)
        self.live_quality.setMaximumWidth(150)
        grid2.addWidget(self.live_quality, 0, 1)

        self.live_mp4_check = QCheckBox("停止后转 MP4")
        has_ffmpeg = bool(find_ffmpeg())
        self.live_mp4_check.setChecked(has_ffmpeg)
        self.live_mp4_check.setEnabled(has_ffmpeg)
        self.live_mp4_check.setToolTip("用 ffmpeg 转封装（不重新编码），未找到 ffmpeg 时不可用")
        grid2.addWidget(self.live_mp4_check, 0, 2)
        ffmpeg_hint = QLabel("ffmpeg：已找到" if has_ffmpeg else "ffmpeg：未找到（只保存 FLV）")
        ffmpeg_hint.setStyleSheet("color: #8a8b91;")
        grid2.addWidget(ffmpeg_hint, 0, 3)

        grid2.addWidget(QLabel("输出目录"), 1, 0)
        self.live_dir_label = QLabel("—")
        self.live_dir_label.setStyleSheet("color: #6b6c73;")
        grid2.addWidget(self.live_dir_label, 1, 1, 1, 2)
        open_live_dir = QPushButton("打开")
        open_live_dir.setMinimumHeight(30)
        open_live_dir.setMaximumWidth(90)
        open_live_dir.clicked.connect(self._open_dir)
        grid2.addWidget(open_live_dir, 1, 3)

        buttons = QHBoxLayout()
        self.live_start_btn = QPushButton("开始录制", objectName="primary")
        self.live_start_btn.setMinimumHeight(34)
        self.live_start_btn.setEnabled(False)
        self.live_start_btn.clicked.connect(self._on_live_start)
        self.live_stop_btn = QPushButton("停止录制")
        self.live_stop_btn.setMinimumHeight(34)
        self.live_stop_btn.setEnabled(False)
        self.live_stop_btn.clicked.connect(self._on_live_stop)
        buttons.addWidget(self.live_start_btn)
        buttons.addWidget(self.live_stop_btn)
        buttons.addStretch(1)
        grid2.addLayout(buttons, 2, 0, 1, 4)

        self.live_stat = QLabel("未开始")
        self.live_stat.setStyleSheet("color: #6b6c73;")
        grid2.addWidget(self.live_stat, 3, 0, 1, 4)
        grid2.setColumnStretch(1, 1)
        outer.addWidget(rec_box)

        hint = QLabel(
            "说明：直播走 web 公开接口解析，需要 Cookie 有效；录制中会自动重连续录。"
            "录完可直接播放，转 MP4 后时长会正常。"
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #8a8b91; font-size: 12px;")
        outer.addWidget(hint)
        outer.addStretch(1)

        self.live_dir_label.setText(self.path_edit.text() if hasattr(self, "path_edit") else "./Downloaded/")
        return page

    def _build_settings(self) -> QGroupBox:
        box = QGroupBox("下载设置")
        grid = QGridLayout(box)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)

        grid.addWidget(QLabel("保存目录"), 0, 0)
        self.path_edit = QLineEdit()
        self.path_edit.setMinimumHeight(32)
        grid.addWidget(self.path_edit, 0, 1)
        browse = QPushButton("浏览…")
        browse.setMinimumHeight(32)
        browse.clicked.connect(self._pick_dir)
        grid.addWidget(browse, 0, 2)
        open_dir = QPushButton("打开")
        open_dir.setMinimumHeight(32)
        open_dir.clicked.connect(self._open_dir)
        grid.addWidget(open_dir, 0, 3)

        grid.addWidget(QLabel("并发线程"), 1, 0)
        self.thread_spin = QSpinBox()
        self.thread_spin.setObjectName("threadSpin")
        self.thread_spin.setRange(1, 16)
        self.thread_spin.setValue(5)
        self.thread_spin.setMinimumHeight(32)
        self.thread_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thread_spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.thread_spin.setMinimumWidth(44)
        grid.addWidget(self._build_thread_stepper(), 1, 1, 1, 1)

        self.browser_mode = QComboBox()
        self.browser_mode.setMinimumHeight(32)
        self.browser_mode.setMinimumWidth(250)
        self.browser_mode.addItem("自动：默认静默，遇验证再弹窗", "auto")
        self.browser_mode.addItem("始终静默：不弹任何窗口", "headless")
        self.browser_mode.addItem("始终显示：总打开浏览器窗口", "visible")
        self.browser_mode.setToolTip(
            "抖音接口的签名只能由真实浏览器生成，Cookie 只是身份。\n"
            "自动模式先无头运行，取不到数据时自动切到可见窗口让你过验证。"
        )
        grid.addWidget(self.browser_mode, 1, 2, 1, 2)
        grid.setColumnStretch(1, 1)
        return box

    def _build_thread_stepper(self) -> QWidget:
        """并发数的自绘步进器：圆角底 + 两个圆形按钮 + 居中数值。"""
        wrap = QWidget()
        wrap.setObjectName("stepper")
        wrap.setFixedHeight(32)
        wrap.setMaximumWidth(122)
        wrap.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        row = QHBoxLayout(wrap)
        row.setContentsMargins(4, 3, 4, 3)
        row.setSpacing(0)

        self.thread_minus = self._make_step_button("minus", "减少并发")
        self.thread_minus.clicked.connect(self.thread_spin.stepDown)
        row.addWidget(self.thread_minus)

        row.addWidget(self.thread_spin, 1)

        self.thread_plus = self._make_step_button("plus", "增加并发")
        self.thread_plus.clicked.connect(self.thread_spin.stepUp)
        row.addWidget(self.thread_plus)
        return wrap

    def _make_step_button(self, kind: str, tip: str) -> QToolButton:
        btn = QToolButton()
        btn.setObjectName("stepBtn")
        btn.setIcon(glyph_icon(kind, 14))
        btn.setIconSize(QSize(14, 14))
        btn.setFixedSize(26, 26)
        btn.setToolTip(tip)
        btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setAutoRaise(True)
        return btn

    def _build_links(self) -> QGroupBox:
        box = QGroupBox("下载链接")
        layout = QVBoxLayout(box)
        self.links_edit = QPlainTextEdit()
        self.links_edit.setPlaceholderText(
            "一行一个链接，支持：\n"
            "https://v.douyin.com/xxxxxx/        短链\n"
            "https://www.douyin.com/video/74…     单个作品\n"
            "https://www.douyin.com/user/MS4w…    作者主页\n"
            "https://www.douyin.com/collection/…  合集"
        )
        self.links_edit.setFixedHeight(70)
        layout.addWidget(self.links_edit)
        return box

    def _build_actions(self) -> QWidget:
        wrap = QWidget()
        row = QHBoxLayout(wrap)
        row.setContentsMargins(0, 0, 0, 0)
        self.start_btn = QPushButton("开始下载", objectName="primary")
        self.start_btn.setMinimumWidth(120)
        self.start_btn.clicked.connect(self._on_start)
        self.stop_btn = QPushButton("停止")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._on_stop)
        save_btn = QPushButton("保存设置")
        save_btn.clicked.connect(self._save_settings)
        row.addWidget(self.start_btn)
        row.addWidget(self.stop_btn)
        row.addStretch(1)
        row.addWidget(save_btn)
        return wrap

    def _build_captcha_bar(self) -> QLabel:
        self.captcha_label = QLabel("", objectName="captcha")
        self.captcha_label.setWordWrap(True)
        self.captcha_label.hide()
        return self.captcha_label

    def _build_progress(self) -> QVBoxLayout:
        box = QVBoxLayout()
        box.setSpacing(6)
        row1 = QHBoxLayout()
        self.overall_bar = QProgressBar()
        self.overall_bar.setRange(0, 1)
        self.overall_bar.setValue(0)
        self.overall_bar.setTextVisible(False)
        self.overall_text = QLabel("等待开始")
        self.overall_text.setMinimumWidth(220)
        row1.addWidget(self.overall_bar, 1)
        row1.addWidget(self.overall_text)

        row2 = QHBoxLayout()
        self.item_bar = QProgressBar()
        self.item_bar.setRange(0, 1)
        self.item_bar.setValue(0)
        self.item_bar.setTextVisible(False)
        self.item_bar.setFixedHeight(16)
        self.overall_bar.setFixedHeight(16)
        self.item_text = QLabel("作品进度：—")
        self.item_text.setMinimumWidth(220)
        row2.addWidget(self.item_bar, 1)
        row2.addWidget(self.item_text)

        box.addLayout(row1)
        box.addLayout(row2)
        return box

    def _build_table(self) -> QTableWidget:
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["链接", "状态", "成功 / 失败 / 跳过", "说明"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(True)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.setColumnWidth(1, 88)
        self.table.setMinimumHeight(96)
        return self.table

    def _build_log(self) -> QGroupBox:
        box = QGroupBox("运行日志")
        layout = QVBoxLayout(box)
        self.log_view = QPlainTextEdit(objectName="log")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(2000)
        self.log_view.setMinimumHeight(76)
        self.log_view.setFont(QFont("Consolas", 9))
        layout.addWidget(self.log_view)
        return box

    # ---------------- 配置读写 ----------------

    def _load_settings(self):
        try:
            config = ConfigLoader(self.config_path)
            self.path_edit.setText(str(config.get("path") or "./Downloaded/"))
            self.thread_spin.setValue(int(config.get("thread", 5) or 5))
            headless = (config.get("browser_fallback", {}) or {}).get("headless", "auto")
            mode = "auto"
            if isinstance(headless, str):
                mode = headless.strip().lower() if headless.strip().lower() in ("auto", "headless", "visible") else "auto"
            else:
                mode = "headless" if headless else "visible"
            self.browser_mode.setCurrentIndex(max(0, self.browser_mode.findData(mode)))
            links = config.get_links() or []
            if links:
                self.links_edit.setPlainText("\n".join(links))
            cookies = config.get_cookies() or {}
            self._set_cookie_status(cookies)
            if hasattr(self, "live_dir_label"):
                self.live_dir_label.setText(str(self.path_edit.text() or "./Downloaded/"))
        except Exception as exc:
            self.append_log("ERROR", f"读取配置失败：{exc}")

    def _set_cookie_status(self, cookies: Dict[str, str]):
        required = ("sessionid", "ttwid", "UIFID")
        missing = [k for k in required if not cookies.get(k)]
        if not cookies:
            self.cookie_label.setText("Cookie：未配置")
            self.cookie_label.setObjectName("cookie_bad")
        elif missing:
            self.cookie_label.setText(f"Cookie：{len(cookies)} 项，缺少 {'/'.join(missing)}")
            self.cookie_label.setObjectName("cookie_bad")
        else:
            self.cookie_label.setText(f"Cookie：{len(cookies)} 项，状态正常")
            self.cookie_label.setObjectName("cookie_ok")
        self.cookie_label.style().unpolish(self.cookie_label)
        self.cookie_label.style().polish(self.cookie_label)

    def _save_settings(self):
        try:
            data = {}
            path = Path(self.config_path)
            if path.exists():
                with open(path, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f) or {}
            data["path"] = self.path_edit.text().strip() or "./Downloaded/"
            data["thread"] = int(self.thread_spin.value())
            browser = data.get("browser_fallback")
            if not isinstance(browser, dict):
                browser = {}
            mode = self.browser_mode.currentData()
            browser["headless"] = "auto" if mode == "auto" else (mode == "headless")
            data["browser_fallback"] = browser
            with open(path, "w", encoding="utf-8") as f:
                yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)
            self.append_log("SUCCESS", "设置已保存到 config.yml")
            self._show_status("设置已保存", 4000)
        except Exception as exc:
            QMessageBox.warning(self, "保存失败", str(exc))

    def _pick_dir(self):
        directory = QFileDialog.getExistingDirectory(self, "选择保存目录", self.path_edit.text() or ".")
        if directory:
            self.path_edit.setText(directory)

    def _open_dir(self):
        target = Path(self.path_edit.text().strip() or "./Downloaded/")
        target.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target.resolve())))

    # ---------------- 运行控制 ----------------

    def _collect_urls(self) -> List[str]:
        """支持直接粘贴 App 分享文案：从任意文字里抽出抖音链接。"""
        raw = self.links_edit.toPlainText()
        urls: List[str] = []
        for line in raw.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            found = extract_urls(line)
            if not found and line.startswith("http"):
                found = [line]
            for url in found:
                if url not in urls:
                    urls.append(url)
        return urls

    def _on_start(self):
        if self.worker is not None and self.worker.isRunning():
            return
        urls = self._collect_urls()
        if not urls:
            QMessageBox.information(self, "没有链接", "请先在“下载链接”里粘贴至少一个链接。")
            return

        self.table.setRowCount(0)
        self._rows.clear()
        self.item_bar.setRange(0, 1)
        self.item_bar.setValue(0)
        self.item_text.setText("作品进度：—")
        self.overall_bar.setRange(0, max(len(urls), 1))
        self.overall_bar.setValue(0)
        self.overall_text.setText(f"0 / {len(urls)} 条链接")
        self.captcha_label.hide()

        self.worker = DownloadWorker(
            self.config_path,
            urls,
            save_path=self.path_edit.text().strip() or None,
            threads=int(self.thread_spin.value()),
            headless=str(self.browser_mode.currentData()),
        )
        self.worker.log.connect(self.append_log)
        self.worker.session_started.connect(self._on_session_started)
        self.worker.url_started.connect(self._on_url_started)
        self.worker.url_done.connect(self._on_url_done)
        self.worker.step.connect(self._on_step)
        self.worker.item.connect(self._on_item)
        self.worker.captcha.connect(self._on_captcha)
        self.worker.summary.connect(self._on_summary)
        self.worker.error.connect(self._on_error)
        self.worker.finished.connect(self._on_finished)
        self.worker.start()

        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.append_log("INFO", f"开始处理 {len(urls)} 条链接（并发 {self.thread_spin.value()}）")
        self._show_status("下载中…")

    def _on_stop(self):
        if self.worker is not None and self.worker.isRunning():
            self.worker.cancel()
            self.append_log("WARNING", "已请求停止，正在收尾…")
            self.stop_btn.setEnabled(False)

    # ---------------- Cookie 抓取 ----------------

    def _on_capture_cookie(self):
        if self.worker is not None and self.worker.isRunning():
            QMessageBox.information(self, "正在下载", "请等当前下载任务结束，再抓取 Cookie。")
            return
        if self.cookie_worker is not None and self.cookie_worker.isRunning():
            return

        answer = QMessageBox.question(
            self,
            "抓取 Cookie",
            "会打开一个 Chrome 窗口，请在其中扫码或登录抖音。\n"
            "检测到登录后自动导出 Cookie 并写回 config.yml。\n\n继续吗？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if answer != QMessageBox.Yes:
            return

        try:
            config = ConfigLoader(self.config_path)
            profile = str(config.get("browser_profile") or ".pw-profile")
        except Exception:
            profile = ".pw-profile"

        self.cookie_worker = CookieCaptureWorker(
            self.config_path, profile=profile, timeout=600, headless=False
        )
        self.cookie_worker.log.connect(self.append_log)
        self.cookie_worker.status.connect(self._on_cookie_status)
        self.cookie_worker.succeeded.connect(self._on_cookie_ok)
        self.cookie_worker.failed.connect(self._on_cookie_fail)
        self.cookie_worker.finished.connect(self._on_cookie_finished)
        self.cookie_worker.start()

        self.capture_btn.setEnabled(False)
        self.start_btn.setEnabled(False)
        self.captcha_label.setText(
            "正在等待你登录抖音 —— 请在弹出的 Chrome 窗口扫码/登录，登录成功后 Cookie 会自动写回配置。"
        )
        self.captcha_label.show()
        self.append_log("INFO", "开始抓取 Cookie，最长等待 600 秒…")
        self._show_status("等待登录抖音…")

    @Slot(str)
    def _on_cookie_status(self, text: str):
        self._show_status(text)
        self.captcha_label.setText(
            "正在等待你登录抖音 —— 请在弹出的 Chrome 窗口扫码/登录，登录成功后 Cookie 会自动写回配置。"
        )

    @Slot(dict)
    def _on_cookie_ok(self, cookies: dict):
        self.captcha_label.hide()
        self._set_cookie_status(cookies or {})
        self.append_log("SUCCESS", f"Cookie 已更新：{len(cookies)} 项")
        self._show_status(f"Cookie 已更新（{len(cookies)} 项）", 6000)
        QMessageBox.information(
            self, "抓取完成", f"已捕获 {len(cookies)} 个 Cookie，并写回 config.yml。"
        )

    @Slot(str)
    def _on_cookie_fail(self, message: str):
        self.captcha_label.hide()
        self.append_log("ERROR", f"抓取 Cookie 失败：{message}")
        self._show_status("抓取 Cookie 失败", 6000)
        QMessageBox.warning(self, "抓取失败", message)

    @Slot()
    def _on_cookie_finished(self):
        self.capture_btn.setEnabled(True)
        self.start_btn.setEnabled(True)
        self.captcha_label.hide()
        if self.cookie_worker is not None:
            self.cookie_worker.deleteLater()
            self.cookie_worker = None

    # ---------------- 信号处理 ----------------

    @Slot(str, str)
    def append_log(self, level: str, text: str):
        color = {
            "ERROR": "#ff6b6b",
            "WARNING": "#ffb454",
            "SUCCESS": "#5dd39e",
            "INFO": "#a0a6b0",
            "DEBUG": "#6b7280",
        }.get(level, "#d7dae0")
        safe = (
            text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        )
        self.log_view.appendHtml(f'<span style="color:{color}">{safe}</span>')
        self.log_view.verticalScrollBar().setValue(self.log_view.verticalScrollBar().maximum())

    @Slot(int)
    def _on_session_started(self, total: int):
        self.overall_bar.setRange(0, max(total, 1))
        self.overall_bar.setValue(0)

    @Slot(int, int, str)
    def _on_url_started(self, index: int, total: int, url: str):
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, QTableWidgetItem(url))
        self.table.setItem(row, 1, QTableWidgetItem("下载中"))
        self.table.setItem(row, 2, QTableWidgetItem("—"))
        self.table.setItem(row, 3, QTableWidgetItem(""))
        self._rows[index] = row
        self.item_bar.setRange(0, 1)
        self.item_bar.setValue(0)
        self.item_text.setText("作品进度：准备中")
        self.overall_text.setText(f"第 {index} / {total} 条链接")
        self._show_status(f"正在处理第 {index} 条：{url}")

    @Slot(int, bool, str)
    def _on_url_done(self, index: int, ok: bool, reason: str):
        row = self._rows.get(index)
        if row is None:
            return
        self.table.setItem(row, 1, QTableWidgetItem("完成" if ok else "失败"))
        if ok:
            self.table.item(row, 1).setForeground(Qt.darkGreen)
        else:
            self.table.item(row, 1).setForeground(Qt.darkRed)
        self.table.setItem(row, 2, QTableWidgetItem(reason if not ok else ""))
        self.table.setItem(row, 3, QTableWidgetItem(reason))
        self.overall_bar.setValue(self.overall_bar.value() + 1)

    @Slot(str, str)
    def _on_step(self, step: str, detail: str):
        self.item_text.setText(f"{step}：{detail}" if detail else step)

    @Slot(int, int, str)
    def _on_item(self, done: int, total: int, detail: str):
        if total <= 0:
            self.item_bar.setRange(0, 1)
            self.item_bar.setValue(0)
        else:
            self.item_bar.setRange(0, total)
            self.item_bar.setValue(min(done, total))
        self.item_bar.setFormat(f"{done}/{total}" if total else "")
        if detail:
            self.item_text.setText(detail)

    @Slot(int, str)
    def _on_captcha(self, active: int, message: str):
        if active:
            self.captcha_label.setText(
                "⚠ 需要你在浏览器完成人机验证 —— 请切换到刚打开的 Chrome 窗口操作，"
                "窗口会保持打开，验证通过后自动继续。"
            )
            self.captcha_label.show()
            self._show_status("等待人工完成验证…")
        else:
            self.captcha_label.hide()
            self._show_status("验证已通过，继续下载")

    @Slot(dict)
    def _on_summary(self, summary: dict):
        total = summary.get("total", 0)
        success = summary.get("success", 0)
        failed = summary.get("failed", 0)
        skipped = summary.get("skipped", 0)
        rate = f"{success / total * 100:.1f}%" if total else "—"
        self.append_log(
            "SUCCESS",
            f"全部完成：作品 {total} 个，成功 {success}，失败 {failed}，跳过 {skipped}，成功率 {rate}",
        )
        self._show_status(f"完成：成功 {success} / 失败 {failed} / 跳过 {skipped}")
        self.history_view.mark_dirty()

    @Slot(str)
    def _on_error(self, message: str):
        self.append_log("ERROR", message)
        QMessageBox.critical(self, "运行失败", message)

    @Slot()
    def _on_finished(self):
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.captcha_label.hide()
        if self.worker is not None:
            self.worker.deleteLater()
            self.worker = None
        self.history_view.mark_dirty()
        if self.tabs.currentIndex() == self.tabs.indexOf(self.history_view):
            self.history_view.refresh()

    # ---------------- 直播录制 ----------------

    def _live_cookies(self) -> Dict[str, str]:
        try:
            return ConfigLoader(self.config_path).get_cookies() or {}
        except Exception:
            return {}

    def _on_live_probe(self):
        if self.live_probe is not None and self.live_probe.isRunning():
            return
        url = self.live_url.text().strip()
        if not url:
            QMessageBox.information(self, "需要链接", "请先粘贴直播间链接，例如 https://live.douyin.com/123456789")
            return

        self.live_room = None
        self.live_start_btn.setEnabled(False)
        self.live_probe_btn.setEnabled(False)
        self.live_anchor.setText("主播：解析中…")
        self.live_status.setText("状态：—")
        self.live_title.setText("标题：—")
        self.live_stat.setText("正在解析…")
        self.append_log("INFO", f"解析直播：{url}")

        self.live_probe = LiveProbeWorker(url, self._live_cookies())
        self.live_probe.log.connect(self.append_log)
        self.live_probe.info.connect(self._on_live_info)
        self.live_probe.failed.connect(self._on_live_failed)
        self.live_probe.finished.connect(self._on_live_probe_finished)
        self.live_probe.start()

    @Slot(dict)
    def _on_live_info(self, data: dict):
        self.live_room = data
        anchor = data.get("anchor") or "未知主播"
        title = data.get("title") or ""
        is_live = bool(data.get("is_live"))
        qualities = data.get("flv_qualities") or []

        self.live_anchor.setText(f"主播：{anchor}")
        self.live_status.setText("状态：直播中" if is_live else "状态：未开播")
        self.live_status.setStyleSheet("color: #128a4b;" if is_live else "color: #c02a2a;")
        self.live_title.setText(f"标题：{title or '—'}")
        self.live_start_btn.setEnabled(is_live)

        if is_live:
            self.live_stat.setText(f"可录制，流清晰度：{', '.join(qualities) or '未知'}")
            self.append_log("SUCCESS", f"解析成功：{anchor}｜{title[:30]}｜清晰度 {', '.join(qualities) or '未知'}")
            if self._live_autostop:
                seconds = max(3, self._live_autostop)
                QTimer.singleShot(300, self._on_live_start)
                QTimer.singleShot(300 + seconds * 1000, self._on_live_stop)
        else:
            self.live_stat.setText("主播当前未开播，开播后再点解析")
            self.append_log("WARNING", f"{anchor} 当前未开播")

    @Slot(str)
    def _on_live_failed(self, message: str):
        self.live_start_btn.setEnabled(False)
        self.live_stat.setText("解析失败")
        self.append_log("ERROR", f"直播解析失败：{message}")
        QMessageBox.warning(self, "解析失败", message)

    @Slot()
    def _on_live_probe_finished(self):
        self.live_probe_btn.setEnabled(True)
        if self.live_probe is not None:
            self.live_probe.deleteLater()
            self.live_probe = None

    def _on_live_start(self):
        if self.live_worker is not None and self.live_worker.isRunning():
            return
        if not self.live_room or not self.live_room.get("is_live"):
            QMessageBox.information(self, "还没解析", "请先点“解析”，确认主播正在直播。")
            return

        output_dir = self.path_edit.text().strip() or "./Downloaded/"
        quality = self.live_quality.currentText()
        self.live_dir_label.setText(output_dir)

        self.live_worker = LiveRecordWorker(
            self.live_room.get("web_rid") or "",
            output_dir,
            self._live_cookies(),
            quality=quality,
            convert_mp4=self.live_mp4_check.isChecked(),
        )
        self.live_worker.log.connect(self.append_log)
        self.live_worker.progress.connect(self._on_live_progress)
        self.live_worker.done.connect(self._on_live_done)
        self.live_worker.failed.connect(self._on_live_failed_record)
        self.live_worker.finished.connect(self._on_live_record_finished)
        self.live_worker.start()

        self.live_start_btn.setEnabled(False)
        self.live_stop_btn.setEnabled(True)
        self.live_stat.setText("正在连接直播流…")
        self.append_log("INFO", f"开始录制：{self.live_room.get('anchor')}（{quality}）")
        self._show_status("直播录制中…")

    def _on_live_stop(self):
        if self.live_worker is not None and self.live_worker.isRunning():
            self.live_worker.cancel()
            self.live_stat.setText("正在停止并保存…")
            self.append_log("WARNING", "已请求停止录制，正在收尾…")
            self.live_stop_btn.setEnabled(False)

    @Slot(int, float)
    def _on_live_progress(self, written: int, seconds: float):
        mb = written / 1024 / 1024
        total = int(seconds)
        hh, rem = divmod(total, 3600)
        mm, ss = divmod(rem, 60)
        clock = f"{hh:02d}:{mm:02d}:{ss:02d}" if hh else f"{mm:02d}:{ss:02d}"
        rate = (written / 1024 / 1024) / seconds * 8 if seconds > 0 else 0
        self.live_stat.setText(f"录制中：{mb:.1f} MB · {clock} · 约 {rate:.1f} Mbps")

    @Slot(str, str)
    def _on_live_done(self, flv_path: str, mp4_path: str):
        self.live_stat.setText(f"已完成：{Path(flv_path).name}")
        self._show_status("直播录制完成", 8000)
        detail = f"FLV：{flv_path}"
        if mp4_path:
            detail += f"\nMP4：{mp4_path}"
        QMessageBox.information(self, "录制完成", detail)

    @Slot(str)
    def _on_live_failed_record(self, message: str):
        self.live_stat.setText(f"失败：{message}")
        self.append_log("ERROR", f"直播录制失败：{message}")
        QMessageBox.warning(self, "录制失败", message)

    @Slot()
    def _on_live_record_finished(self):
        self.live_stop_btn.setEnabled(False)
        self.live_start_btn.setEnabled(bool(self.live_room and self.live_room.get("is_live")))
        if self.live_worker is not None:
            self.live_worker.deleteLater()
            self.live_worker = None

    # ---------------- 窗口状态 ----------------

    def _restore_geometry(self):
        settings = QSettings("douyin-dl", "gui")
        geometry = settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)
        # 旧版本可能存过小于最小尺寸的几何，这里强制兜底，避免控件被压扁重叠
        size = self.size()
        min_w = max(self.minimumSize().width(), 1120)
        min_h = max(self.minimumSize().height(), 900)
        if size.width() < min_w or size.height() < min_h:
            self.resize(max(size.width(), min_w), max(size.height(), min_h))

    def closeEvent(self, event):
        if self.worker is not None and self.worker.isRunning():
            answer = QMessageBox.question(
                self,
                "任务进行中",
                "当前还在下载，确定要退出吗？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                event.ignore()
                return
            self.worker.cancel()
            self.worker.wait(5000)
        if self.cookie_worker is not None and self.cookie_worker.isRunning():
            self.cookie_worker.cancel()
            self.cookie_worker.wait(3000)
        if self.live_worker is not None and self.live_worker.isRunning():
            self.live_worker.cancel()
            self.live_worker.wait(4000)
        if self.live_probe is not None and self.live_probe.isRunning():
            self.live_probe.wait(3000)
        QSettings("douyin-dl", "gui").setValue("geometry", self.saveGeometry())
        super().closeEvent(event)