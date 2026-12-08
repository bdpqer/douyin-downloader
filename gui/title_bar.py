"""无边框窗口的自绘标题栏：拖动、双击最大化、最小化/最大化/关闭。"""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from gui.icons import ICON_SIZE, close_icon, glyph_icon, logo_pixmap


class TitleBar(QWidget):
    HEIGHT = 46

    def __init__(self, title: str, subtitle: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("titlebar")
        self.setFixedHeight(self.HEIGHT)
        self._drag_pos: QPoint | None = None

        row = QHBoxLayout(self)
        row.setContentsMargins(18, 6, 10, 4)
        row.setSpacing(10)

        self.logo = QLabel()
        self.logo.setObjectName("brandLogo")
        pix = logo_pixmap(22)
        if not pix.isNull():
            self.logo.setPixmap(pix)
            self.logo.setFixedSize(22, 22)
            self.logo.setScaledContents(True)
            row.addWidget(self.logo, 0, Qt.AlignmentFlag.AlignVCenter)

        text = QWidget()
        text.setObjectName("brandText")
        col = QHBoxLayout(text)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(8)
        name = QLabel(title, objectName="title")
        col.addWidget(name, 0, Qt.AlignmentFlag.AlignVCenter)
        if subtitle:
            col.addWidget(QLabel(subtitle, objectName="subtitle"), 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(text, 1)

        self.btn_min = self._make_button(glyph_icon("min"), "最小化")
        self.btn_max = self._make_button(glyph_icon("max"), "最大化")
        self.btn_close = self._make_button(close_icon(), "关闭")
        self.btn_close.setObjectName("winClose")
        row.addSpacing(4)
        for btn in (self.btn_min, self.btn_max, self.btn_close):
            row.addWidget(btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self.btn_min.clicked.connect(lambda: self.window().showMinimized())
        self.btn_max.clicked.connect(self._toggle_max)
        self.btn_close.clicked.connect(lambda: self.window().close())

    def _make_button(self, icon, tip: str) -> QPushButton:
        btn = QPushButton()
        btn.setObjectName("winBtn")
        btn.setIcon(icon)
        btn.setIconSize(ICON_SIZE)
        btn.setToolTip(tip)
        btn.setFixedSize(34, 26)
        btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return btn

    def _set_restore_glyph(self, restored: bool):
        self.btn_max.setIcon(glyph_icon("restore") if restored else glyph_icon("max"))
        self.btn_max.setToolTip("还原" if restored else "最大化")

    def _toggle_max(self):
        win = self.window()
        if win.isMaximized():
            win.showNormal()
            self._set_restore_glyph(False)
        else:
            win.showMaximized()
            self._set_restore_glyph(True)

    # ---------- 拖动 ----------
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.window().frameGeometry().topLeft()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            win = self.window()
            if win.isMaximized():
                win.showNormal()
                self._set_restore_glyph(False)
            win.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._toggle_max()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)