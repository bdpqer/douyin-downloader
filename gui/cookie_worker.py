"""界面里的“抓取 Cookie”：独立线程跑 Playwright，抓完写回 config.yml。"""

from __future__ import annotations

import asyncio
import threading
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QThread, Signal

from tools.auto_cookie_capture import DEFAULT_CHANNELS, run_capture
from tools.cookie_fetcher import update_config
from utils.cookie_utils import sanitize_cookies


class CookieCaptureWorker(QThread):
    log = Signal(str, str)        # level, text
    status = Signal(str)          # 状态栏文案
    succeeded = Signal(dict)      # 捕获到的 Cookie
    failed = Signal(str)

    def __init__(
        self,
        config_path: str,
        *,
        profile: str = ".pw-profile",
        timeout: int = 600,
        headless: bool = False,
        channels: Optional[tuple] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.config_path = config_path
        self.profile = profile
        self.timeout = max(30, int(timeout))
        self.headless = headless
        self.channels = tuple(channels) if channels else DEFAULT_CHANNELS
        self._cancel = threading.Event()

    def cancel(self):
        self._cancel.set()

    # 供 run_capture 回调（工作线程内）
    def _log_line(self, message: str) -> None:
        text = str(message)
        if "等待登录" in text:
            self.log.emit("WARNING", text)
            self.status.emit(text)
        elif "超时" in text or "关闭" in text or "不可用" in text or "中止" in text:
            self.log.emit("WARNING", text)
        else:
            self.log.emit("INFO", text)

    def run(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        cookies = None
        try:
            cookies = loop.run_until_complete(
                run_capture(
                    profile=self.profile,
                    timeout=self.timeout,
                    headless=self.headless,
                    channels=self.channels,
                    log=self._log_line,
                    cancel_event=self._cancel,
                )
            )
        except Exception as exc:
            self.failed.emit(f"抓取过程出错：{exc}")
            return
        finally:
            try:
                loop.close()
            finally:
                asyncio.set_event_loop(None)

        if self._cancel.is_set():
            self.failed.emit("已取消抓取")
            return
        if not cookies:
            self.failed.emit("未获取到登录态 Cookie（可能未登录或超时）")
            return

        picked = sanitize_cookies(cookies)
        # 合并而不是覆盖：抓取可能拿不到持久 sessionid，不能把已有登录态抹掉
        merged: dict = {}
        try:
            from config.config_loader import ConfigLoader

            merged.update(ConfigLoader(self.config_path).get_cookies() or {})
        except Exception:
            pass
        merged.update({k: v for k, v in picked.items() if v})
        try:
            update_config(Path(self.config_path), merged)
            self.log.emit("SUCCESS", f"已写回 {self.config_path}（共 {len(merged)} 项，本次新增/更新 {len(picked)} 项）")
        except Exception as exc:
            self.failed.emit(f"写入配置失败：{exc}")
            return
        self.succeeded.emit(dict(merged))