"""Windows 毛玻璃（Acrylic）与圆角支持。

Win10 1803+ 用 SetWindowCompositionAttribute 叠加亚克力模糊；
Win11 22000+ 再补一个 DWM 圆角偏好，避免无边框窗口直角突兀。
非 Windows 或调用失败时静默降级为半透明纯色（QSS 里已有兜底）。
"""

from __future__ import annotations

import ctypes
import sys

ACCENT_DISABLED = 0
ACCENT_ENABLE_BLURBEHIND = 3
ACCENT_ENABLE_ACRYLICBLURBEHIND = 4
WCA_ACCENT_POLICY = 19
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND = 2


class _AccentPolicy(ctypes.Structure):
    _fields_ = [
        ("AccentState", ctypes.c_int),
        ("AccentFlags", ctypes.c_int),
        ("GradientColor", ctypes.c_uint),
        ("AnimationId", ctypes.c_int),
    ]


class _WindowCompositionAttribData(ctypes.Structure):
    _fields_ = [
        ("Attribute", ctypes.c_int),
        ("Data", ctypes.c_void_p),
        ("SizeOfData", ctypes.c_size_t),
    ]


def _hwnd_of(widget) -> int:
    try:
        return int(widget.winId())
    except Exception:
        return 0


def enable_acrylic(widget, tint=(252, 253, 255), alpha: int = 168, dark: bool = False) -> bool:
    """给窗口开启亚克力磨砂。tint 为 RGB，alpha 0-255（越大越实、越不透明）。"""
    if sys.platform != "win32":
        return False
    hwnd = _hwnd_of(widget)
    if not hwnd:
        return False

    if dark:
        tint = (28, 30, 36)
    r, g, b = tint
    # GradientColor 的字节序是 AABBGGRR
    gradient = (alpha & 0xFF) << 24 | (b & 0xFF) << 16 | (g & 0xFF) << 8 | (r & 0xFF)

    policy = _AccentPolicy()
    policy.AccentState = ACCENT_ENABLE_ACRYLICBLURBEHIND
    policy.AccentFlags = 2
    policy.GradientColor = gradient

    data = _WindowCompositionAttribData(
        WCA_ACCENT_POLICY,
        ctypes.cast(ctypes.pointer(policy), ctypes.c_void_p),
        ctypes.sizeof(policy),
    )
    try:
        ok = ctypes.windll.user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(data))
    except Exception:
        ok = 0

    if not ok:
        # 老系统退一步用普通模糊
        policy.AccentState = ACCENT_ENABLE_BLURBEHIND
        try:
            ok = ctypes.windll.user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(data))
        except Exception:
            ok = 0

    _set_round_corners(hwnd)
    return bool(ok)


def disable_acrylic(widget) -> None:
    if sys.platform != "win32":
        return
    hwnd = _hwnd_of(widget)
    if not hwnd:
        return
    policy = _AccentPolicy()
    policy.AccentState = ACCENT_DISABLED
    data = _WindowCompositionAttribData(
        WCA_ACCENT_POLICY,
        ctypes.cast(ctypes.pointer(policy), ctypes.c_void_p),
        ctypes.sizeof(policy),
    )
    try:
        ctypes.windll.user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(data))
    except Exception:
        pass


def _set_round_corners(hwnd: int) -> None:
    try:
        pref = ctypes.c_int(DWMWCP_ROUND)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(pref), ctypes.sizeof(pref)
        )
    except Exception:
        pass


DWMWA_SYSTEMBACKDROP_TYPE = 38
DWMSBT_MAINWINDOW = 2  # Mica
DWMSBT_TRANSIENTWINDOW = 3  # Acrylic
DWMSBT_TABBEDWINDOW = 4  # Mica Alt


class _Margins(ctypes.Structure):
    _fields_ = [
        ("cxLeftWidth", ctypes.c_int),
        ("cxRightWidth", ctypes.c_int),
        ("cyTopHeight", ctypes.c_int),
        ("cyBottomHeight", ctypes.c_int),
    ]


def enable_blur_behind(widget) -> bool:
    """老式 BlurBehind（不带着色），保留 Qt 自己的半透明绘制。"""
    if sys.platform != "win32":
        return False
    hwnd = _hwnd_of(widget)
    if not hwnd:
        return False
    policy = _AccentPolicy()
    policy.AccentState = ACCENT_ENABLE_BLURBEHIND
    policy.AccentFlags = 0
    policy.GradientColor = 0
    data = _WindowCompositionAttribData(
        WCA_ACCENT_POLICY,
        ctypes.cast(ctypes.pointer(policy), ctypes.c_void_p),
        ctypes.sizeof(policy),
    )
    try:
        ok = ctypes.windll.user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(data))
    except Exception:
        ok = 0
    _set_round_corners(hwnd)
    return bool(ok)


def enable_system_backdrop(widget, kind: int = DWMSBT_TRANSIENTWINDOW) -> bool:
    """Win11 原生 Mica/Acrylic 背景（比 SetWindowCompositionAttribute 更稳，不破坏 Qt 透明）。"""
    if sys.platform != "win32":
        return False
    hwnd = _hwnd_of(widget)
    if not hwnd:
        return False
    try:
        margins = _Margins(-1, -1, -1, -1)
        ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
        value = ctypes.c_int(kind)
        ok = ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd, DWMWA_SYSTEMBACKDROP_TYPE, ctypes.byref(value), ctypes.sizeof(value)
        )
        _set_round_corners(hwnd)
        return ok == 0
    except Exception:
        return False