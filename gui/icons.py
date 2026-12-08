"""界面图标：窗口按钮与步进器都用 QPainter 现画，避免字体符号粗细不一。

QIcon 同时提供 Normal / Active 两个模式：鼠标悬停时 Qt 自动切到 Active，
所以「关闭」按钮悬停能变成白色叉，而按钮底色由 QSS 负责变红。
"""

from __future__ import annotations

import os
import sys
from functools import lru_cache
from typing import Callable

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

INK = "#3b4356"
HOVER_INK = "#e02549"
LIGHT = "#ffffff"


def resource_path(*parts: str) -> str:
    """兼容冻结环境（PyInstaller 解包目录）与源码运行。"""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, *parts)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, *parts)


def _pixmap(size: int, color: str, painter_fn: Callable[[QPainter, float], None]) -> QPixmap:
    dpr = 2
    pm = QPixmap(size * dpr, size * dpr)
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter_fn(p, float(size))
    p.end()
    del color
    return pm


def _pen(color: str, width: float) -> QPen:
    pen = QPen(QColor(color))
    pen.setWidthF(width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _draw_min(p: QPainter, size: float, color: str):
    p.setPen(_pen(color, size * 0.085))
    m = size * 0.28
    p.drawLine(QPointF(m, size * 0.5), QPointF(size - m, size * 0.5))


def _draw_max(p: QPainter, size: float, color: str):
    p.setPen(_pen(color, size * 0.085))
    m = size * 0.27
    rect = QRectF(m, m, size - 2 * m, size - 2 * m)
    p.drawRoundedRect(rect, size * 0.06, size * 0.06)


def _draw_restore(p: QPainter, size: float, color: str):
    p.setPen(_pen(color, size * 0.075))
    m = size * 0.24
    p.drawRoundedRect(QRectF(m + size * 0.10, m, size - 2 * m - size * 0.10, size - 2 * m - size * 0.10),
                      size * 0.05, size * 0.05)
    p.drawRoundedRect(QRectF(m, m + size * 0.10, size - 2 * m - size * 0.10, size - 2 * m - size * 0.10),
                      size * 0.05, size * 0.05)


def _draw_close(p: QPainter, size: float, color: str):
    p.setPen(_pen(color, size * 0.10))
    m = size * 0.30
    p.drawLine(QPointF(m, m), QPointF(size - m, size - m))
    p.drawLine(QPointF(size - m, m), QPointF(m, size - m))


def _draw_plus(p: QPainter, size: float, color: str):
    p.setPen(_pen(color, size * 0.11))
    m = size * 0.26
    p.drawLine(QPointF(m, size * 0.5), QPointF(size - m, size * 0.5))
    p.drawLine(QPointF(size * 0.5, m), QPointF(size * 0.5, size - m))


def _draw_minus(p: QPainter, size: float, color: str):
    p.setPen(_pen(color, size * 0.11))
    m = size * 0.26
    p.drawLine(QPointF(m, size * 0.5), QPointF(size - m, size * 0.5))


def _draw_chevron_down(p: QPainter, size: float, color: str):
    p.setPen(_pen(color, size * 0.10))
    path = QPainterPath()
    path.moveTo(size * 0.32, size * 0.40)
    path.lineTo(size * 0.5, size * 0.60)
    path.lineTo(size * 0.68, size * 0.40)
    p.drawPath(path)


PAINTERS = {
    "min": _draw_min,
    "max": _draw_max,
    "restore": _draw_restore,
    "close": _draw_close,
    "plus": _draw_plus,
    "minus": _draw_minus,
    "chevron": _draw_chevron_down,
}


@lru_cache(maxsize=None)
def glyph_icon(kind: str, size: int = 16, color: str = INK, hover: str = HOVER_INK) -> QIcon:
    """两态图标：常态用 color，悬停用 hover。"""
    fn = PAINTERS[kind]
    icon = QIcon()
    icon.addPixmap(_pixmap(size, color, lambda p, s: fn(p, s, color)), QIcon.Mode.Normal)
    icon.addPixmap(_pixmap(size, hover, lambda p, s: fn(p, s, hover)), QIcon.Mode.Active)
    return icon


@lru_cache(maxsize=None)
def close_icon(size: int = 16) -> QIcon:
    """关闭按钮：常态深灰，悬停变白（配合 QSS 的红色底）。"""
    icon = QIcon()
    icon.addPixmap(_pixmap(size, INK, lambda p, s: _draw_close(p, s, INK)), QIcon.Mode.Normal)
    icon.addPixmap(_pixmap(size, LIGHT, lambda p, s: _draw_close(p, s, LIGHT)), QIcon.Mode.Active)
    return icon


@lru_cache(maxsize=None)
def app_icon() -> QIcon:
    path = resource_path("assets", "app_icon.png")
    if os.path.exists(path):
        return QIcon(path)
    return QIcon()


def logo_pixmap(px: int = 22) -> QPixmap:
    pm = QPixmap(resource_path("assets", "app_icon.png"))
    if pm.isNull():
        return pm
    return pm.scaled(px, px, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)


ICON_SIZE = QSize(16, 16)