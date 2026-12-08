"""Qt 下载工作线程。

在一个独立线程里跑独立 asyncio 事件循环，复用 CLI 的下载流程
（download_url + core/*），把进度回调桥接成 Qt 信号发给界面。
"""

from __future__ import annotations

import asyncio
import logging
from typing import Dict, List, Optional, Union

from PySide6.QtCore import QThread, Signal

from auth.cookie_manager import CookieManager
from cli.main import download_url
from config.config_loader import ConfigLoader
from core.browser_api import BrowserApiSession
from storage.database import Database
from utils.helpers import free_space_mb


class _SignalLogHandler(logging.Handler):
    """把 core 里的日志转发到界面，避免用户看不到风控/验证码提示。"""

    def __init__(self, emit_func):
        super().__init__()
        self._emit = emit_func
        self.setFormatter(logging.Formatter("%(message)s"))

    def emit(self, record):
        try:
            self._emit(record.levelname, self.format(record))
        except Exception:
            pass


class GuiReporter:
    """实现 CLI 的 ProgressDisplay 接口，把进度转成信号。"""

    def __init__(self, worker: "DownloadWorker"):
        self.w = worker
        self._total = 0
        self._done = 0

    # 会话级
    def start_download_session(self, total_urls: int):
        self.w.session_started.emit(int(total_urls))

    def stop_download_session(self):
        pass

    def start_url(self, index: int, total: int, url: str):
        self.w.url_started.emit(int(index), int(total), url)

    def complete_url(self, result=None):
        pass

    def fail_url(self, reason: str):
        self.w.step.emit("失败", reason)

    # 步骤级
    def advance_step(self, step: str, detail: str = ""):
        self.w.step.emit(step, detail)

    def update_step(self, step: str, detail: str = ""):
        self.w.step.emit(step, detail)

    def set_item_total(self, total: int, detail: str = ""):
        self._total = max(int(total or 0), 0)
        self._done = 0
        self.w.item.emit(0, self._total, detail)

    def advance_item(self, status: str, detail: str = ""):
        self._done += 1
        label = {"success": "成功", "failed": "失败", "skipped": "跳过"}.get(status, status)
        text = f"最近 {label}"
        if detail:
            text += f"：{detail}"
        self.w.item.emit(self._done, self._total, text)

    # 打印类
    def show_result(self, result):
        pass

    def print_info(self, message: str):
        self.w.log.emit("INFO", str(message))

    def print_success(self, message: str):
        self.w.log.emit("SUCCESS", str(message))

    def print_warning(self, message: str):
        self.w.log.emit("WARNING", str(message))

    def print_error(self, message: str):
        self.w.log.emit("ERROR", str(message))


class DownloadWorker(QThread):
    log = Signal(str, str)            # level, text
    session_started = Signal(int)     # 总链接数
    url_started = Signal(int, int, str)
    url_done = Signal(int, bool, str)  # index, ok, 说明
    step = Signal(str, str)           # 步骤名, 详情
    item = Signal(int, int, str)      # 已完成, 总数, 详情
    captcha = Signal(int, str)        # 1 需要人工验证 / 0 已通过
    summary = Signal(dict)
    error = Signal(str)

    def __init__(
        self,
        config_path: str,
        urls: List[str],
        *,
        save_path: Optional[str] = None,
        threads: Optional[int] = None,
        headless: Union[bool, str] = "auto",
        parent=None,
    ):
        super().__init__(parent)
        self.config_path = config_path
        self.urls = [u for u in urls if u.strip()]
        self.save_path = save_path
        self.threads = threads
        self.headless = headless
        self._cancel = False
        self._session: Optional[BrowserApiSession] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    # ---------- 对外控制 ----------

    def cancel(self):
        """停止：置位并尽快关掉浏览器会话，打断可能正在进行的人工等待。"""
        self._cancel = True
        session, loop = self._session, self._loop
        if session is not None and loop is not None and loop.is_running():
            try:
                asyncio.run_coroutine_threadsafe(session.close(), loop)
            except Exception:
                pass

    # ---------- 线程主体 ----------

    def run(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        handler = _SignalLogHandler(self.log.emit)
        root = logging.getLogger()
        root.addHandler(handler)
        try:
            self._loop.run_until_complete(self._run())
        except Exception as exc:  # 配置错误、Cookie 失效等
            self.error.emit(str(exc))
        finally:
            root.removeHandler(handler)
            try:
                self._loop.close()
            finally:
                self._loop = None

    async def _run(self):
        config = ConfigLoader(self.config_path)
        if self.urls:
            config.update(link=self.urls)
        if self.save_path:
            config.update(path=self.save_path)
        if self.threads:
            config.update(thread=int(self.threads))
        if not config.validate():
            raise RuntimeError("配置不完整：请检查保存目录与链接列表")

        cookies = config.get_cookies()
        cookie_manager = CookieManager()
        cookie_manager.set_cookies(cookies)
        if not cookie_manager.validate_cookies():
            self.log.emit("WARNING", "Cookie 不完整或已过期，可能触发风控/验证码")

        # 先查磁盘：满了就不必白跑一轮风控，直接给明确提示
        target_dir = config.get("path") or "./Downloaded/"
        free_mb = free_space_mb(target_dir)
        if free_mb < 300:
            self.log.emit(
                "ERROR",
                f"保存目录所在磁盘只剩 {free_mb:.0f} MB，放不下视频。请清理磁盘或把保存目录换到别的盘后重试。",
            )
            self.error.emit("磁盘空间不足：请清理空间后重试")
            return

        database = None
        if config.get("database"):
            database = Database(db_path=str(config.get("database_path") or "dy_downloader.db"))
            await database.initialize()

        browser_cfg: Dict = config.get("browser_fallback", {}) or {}
        session: Optional[BrowserApiSession] = None
        if browser_cfg.get("enabled", True):
            session = BrowserApiSession(
                cookies,
                headless=self.headless,
                user_data_dir=str(config.get("browser_profile") or ".pw-profile"),
                wait_timeout_seconds=int(browser_cfg.get("api_wait_seconds", 30) or 30),
                captcha_wait_seconds=int(browser_cfg.get("captcha_wait_seconds", 600) or 600),
                notify_callback=self._on_browser_notice,
            )
        self._session = session

        reporter = GuiReporter(self)
        urls = config.get_links()
        if not urls:
            raise RuntimeError("没有可下载的链接")

        self.session_started.emit(len(urls))
        totals = {"total": 0, "success": 0, "failed": 0, "skipped": 0}
        try:
            for index, url in enumerate(urls, 1):
                if self._cancel:
                    self.log.emit("WARNING", "已停止，剩余链接未处理")
                    break
                self.url_started.emit(index, len(urls), url)
                try:
                    result = await download_url(
                        url,
                        config,
                        cookie_manager,
                        database,
                        progress_reporter=reporter,
                        browser_session=session,
                    )
                except asyncio.CancelledError:
                    break
                except Exception as exc:
                    self.log.emit("ERROR", f"链接处理异常：{exc}")
                    result = None

                if result:
                    totals["total"] += result.total
                    totals["success"] += result.success
                    totals["failed"] += result.failed
                    totals["skipped"] += result.skipped
                    self.url_done.emit(
                        index,
                        True,
                        f"成功 {result.success} / 失败 {result.failed} / 跳过 {result.skipped}",
                    )
                else:
                    self.url_done.emit(index, False, "下载失败或链接无效")
        finally:
            if session is not None:
                await session.close()
                self._session = None
            if database is not None:
                await database.close()

        if not self._cancel:
            self.summary.emit(dict(totals))

    # ---------- 浏览器回调 ----------

    def _on_browser_notice(self, text: str) -> None:
        """BrowserApiSession 的提示（工作线程内调用）。"""
        if "检测到人机验证" in text:
            self.captcha.emit(1, text)
        elif "验证已处理" in text or "验证已通过" in text:
            self.captcha.emit(0, "验证已通过")
        elif "等待人工完成验证" in text or "等待页面数据" in text:
            self.captcha.emit(1, text)
        else:
            self.log.emit("WARNING", text)