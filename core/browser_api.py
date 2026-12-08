"""浏览器 API 传输层。

抖音 web 接口自 2026 年起由 ArgusSecurityPlugin 校验 `uifid` 请求头与
`x-secsdk-web-signature`（绑定浏览器 TLS 指纹），纯 HTTP 客户端无法构造。
因此这里用 Playwright 打开真实页面，截获页面自身发出的接口 JSON，
再把数据交回原有下载流程；媒体文件仍由 aiohttp 直连 CDN 下载。

人机验证策略：接口数据没截到时，窗口默认保持打开等待人工处理，
不做「超时就关窗」；只有明确判定页面正常且没有验证迹象时才提前放弃。
"""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from utils.logger import setup_logger

logger = setup_logger("BrowserAPI")

BASE_URL = "https://www.douyin.com"
DETAIL_API = "/aweme/v1/web/aweme/detail/"
POST_API = "/aweme/v1/web/aweme/post/"
DEFAULT_PROFILE_DIR = ".pw-profile"
# 优先复用系统浏览器（零额外下载），失败再落到 Playwright 自带 Chromium
DEFAULT_CHANNELS: tuple = ("chrome", "msedge", None)

# 人机验证判定信号
CHALLENGE_URL_HINTS = ("captcha", "/verify", "verify.zijieapi", "rmc.bytedance", "secsdk")
CHALLENGE_TEXT_HINTS = (
    "拖动滑块",
    "完成验证",
    "安全验证",
    "人机验证",
    "点击按钮进行验证",
    "请完成下列验证",
    "无法完成验证",
    "验证失败",
)
CHALLENGE_SELECTOR = (
    "#captcha_container, [id*='captcha'], [class*='captcha'], "
    "iframe[src*='verify'], iframe[src*='captcha'], iframe[src*='rmc']"
)
CONTENT_SELECTOR = "video, [data-e2e='video-detail'], [data-e2e='user-post-item'], [data-e2e='user-tab']"


class BrowserApiSession:
    def __init__(
        self,
        cookies: Optional[Dict[str, str]] = None,
        *,
        headless: Union[bool, str] = False,
        user_data_dir: str = DEFAULT_PROFILE_DIR,
        wait_timeout_seconds: int = 30,
        captcha_wait_seconds: int = 600,
        channels: Optional[tuple] = None,
        notify_callback=None,
    ):
        self.cookies = dict(cookies or {})
        # headless 支持三态：True=始终静默，False=始终显示窗口，"auto"=先静默、失败再弹窗让人处理
        if isinstance(headless, str):
            token = headless.strip().lower()
            auto = token in ("auto", "")
            self.headless = token in ("auto", "") or token in ("1", "true", "on", "yes")
        else:
            auto = False
            self.headless = bool(headless)
        self.auto_visible_fallback = auto
        self._visible_fallback_used = False
        self.user_data_dir = Path(user_data_dir)
        self.wait_timeout_seconds = max(10, int(wait_timeout_seconds))
        self.captcha_wait_seconds = max(30, int(captcha_wait_seconds))
        self.channels = tuple(channels) if channels is not None else DEFAULT_CHANNELS
        self.notify_callback = notify_callback
        self.active_channel: Optional[str] = None
        self._playwright = None
        self._context = None
        self._page = None
        self._lock = asyncio.Lock()
        self._started = False
        self._captcha_notice_shown = False
        self._challenge_hit = False

    # ---------- lifecycle ----------

    async def start(self) -> bool:
        if self._started:
            return True
        try:
            from playwright.async_api import async_playwright
        except Exception as exc:
            logger.warning("Playwright 不可用，浏览器传输层关闭：%s", exc)
            return False

        try:
            self._playwright = await async_playwright().start()
            self._context = await self._launch_context()
            if self._context is None:
                logger.error("没有可用的浏览器内核（系统 Chrome/Edge 与内置 Chromium 均启动失败）")
                await self.close()
                return False
            if self.cookies:
                await self._context.add_cookies(
                    [
                        {"name": k, "value": str(v), "domain": ".douyin.com", "path": "/"}
                        for k, v in self.cookies.items()
                        if k
                    ]
                )
            self._started = True
            logger.info(
                "浏览器传输层已启动（channel=%s, profile=%s）",
                self.active_channel or "bundled-chromium",
                self.user_data_dir,
            )
            return True
        except Exception as exc:
            logger.error("启动浏览器传输层失败：%s", exc)
            await self.close()
            return False

    async def _launch_context(self):
        """按 chrome → msedge → 内置 chromium 的顺序尝试启动。"""
        last_error: Optional[Exception] = None
        for channel in self.channels:
            # 不同浏览器的配置目录分开，避免档案互相污染
            profile_dir = self.user_data_dir / (channel or "chromium")
            profile_dir.mkdir(parents=True, exist_ok=True)
            try:
                context = await self._playwright.chromium.launch_persistent_context(
                    user_data_dir=str(profile_dir),
                    channel=channel,
                    headless=self.headless,
                    locale="zh-CN",
                    viewport={"width": 1440, "height": 900},
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--disable-dev-shm-usage",
                        "--start-maximized",
                    ],
                )
                self.active_channel = channel
                if channel:
                    logger.info("使用系统浏览器通道：%s", channel)
                return context
            except Exception as exc:
                last_error = exc
                logger.warning(
                    "浏览器通道 %s 不可用：%s",
                    channel or "bundled-chromium",
                    str(exc).splitlines()[0][:120],
                )
        if last_error:
            logger.error("所有浏览器通道均启动失败：%s", last_error)
        return None

    async def close(self) -> None:
        try:
            if self._context is not None:
                await self._context.close()
        except Exception:
            pass
        try:
            if self._playwright is not None:
                await self._playwright.stop()
        except Exception:
            pass
        self._context = None
        self._playwright = None
        self._page = None
        self._started = False

    async def _ensure_page(self):
        if self._context is None:
            return None
        try:
            if self._page is None or self._page.is_closed():
                pages = [p for p in self._context.pages if not p.is_closed()]
                self._page = pages[0] if pages else await self._context.new_page()
        except Exception as exc:
            logger.debug("无法复用页面：%s", exc)
            return None
        return self._page

    def _window_alive(self) -> bool:
        if self._context is None:
            return False
        try:
            return any(not p.is_closed() for p in self._context.pages)
        except Exception:
            return False

    # ---------- challenge detection ----------

    async def _page_signal(self, page) -> str:
        """返回 'challenge' / 'content' / 'unknown'。"""
        try:
            info = await page.evaluate(
                """(args) => {
                    const [hints, chalSel, contentSel] = args;
                    const body = (document.body && document.body.innerText) || '';
                    const text = body.slice(0, 8000);
                    const textHit = hints.some(h => text.includes(h));
                    const chalHit = !!document.querySelector(chalSel);
                    const contentHit = !!document.querySelector(contentSel);
                    return {textHit, chalHit, contentHit};
                }""",
                [list(CHALLENGE_TEXT_HINTS), CHALLENGE_SELECTOR, CONTENT_SELECTOR],
            )
        except Exception:
            return "unknown"

        if info.get("textHit") or info.get("chalHit"):
            return "challenge"
        if info.get("contentHit"):
            return "content"
        return "unknown"

    async def _challenge_present(self) -> bool:
        """跨页面/iframe 判断是否出现人机验证。"""
        if self._context is None:
            return False
        try:
            pages = [p for p in self._context.pages if not p.is_closed()]
        except Exception:
            return False
        for page in pages:
            try:
                url = (page.url or "").lower()
            except Exception:
                url = ""
            if any(hint in url for hint in CHALLENGE_URL_HINTS):
                return True
            try:
                for frame in page.frames:
                    if any(hint in (frame.url or "").lower() for hint in CHALLENGE_URL_HINTS):
                        return True
            except Exception:
                pass
            if await self._page_signal(page) == "challenge":
                return True
        return False

    def _notify(self, message: str, *args) -> None:
        """验证码提示必须让用户看见：日志级别可能被静默，这里同时推给界面并直接打印。"""
        text = message % args if args else message
        logger.warning(text)
        if self.notify_callback is not None:
            try:
                self.notify_callback(text)
            except Exception:
                pass
        try:
            print(f"[需要操作] {text}", flush=True)
        except Exception:
            pass

    async def _dump_debug(self, page, label: str) -> None:
        """保存失败现场，便于判断到底是验证码还是别的风控。"""
        try:
            debug_dir = self.user_data_dir / "debug"
            debug_dir.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            safe = "".join(ch for ch in label if ch.isalnum() or ch in "-_")[:40] or "page"
            shot = debug_dir / f"{stamp}-{safe}.png"
            await page.screenshot(path=str(shot), full_page=False)
            logger.warning("已保存现场截图：%s", shot)
        except Exception as exc:
            logger.debug("保存现场截图失败：%s", exc)

    # ---------- waiting ----------

    @staticmethod
    async def _wait_event(done: asyncio.Event, seconds: float) -> bool:
        try:
            await asyncio.wait_for(done.wait(), timeout=max(0.5, seconds))
            return True
        except (asyncio.TimeoutError, asyncio.CancelledError):
            return False

    async def _wait_for_payload(self, done: asyncio.Event, label: str, navigate=None) -> bool:
        """等接口 JSON；等不到时不关窗，交给人工处理验证码。

        返回 True 表示已拿到数据。
        """
        if await self._wait_event(done, self.wait_timeout_seconds):
            return True

        if not self._window_alive():
            logger.warning("浏览器窗口已被关闭，停止等待（%s）", label)
            return False

        # 无头模式没有人可操作：自动模式下直接交给上层切可见窗口重试
        if self.headless:
            self._challenge_hit = True
            if self.auto_visible_fallback:
                self._notify("静默模式未截获数据，改为打开可见窗口重试（%s）", label)
            else:
                self._notify(
                    "静默模式无法取到数据（可能被风控）。"
                    "请把界面的“浏览器窗口”改成“自动”或“始终显示”。"
                )
            return False

        total = self.captcha_wait_seconds
        started = time.monotonic()
        deadline = started + total
        challenge_seen = False
        last_notice = 0.0
        last_probe = 0.0
        shown_notice = False

        while time.monotonic() < deadline:
            if done.is_set():
                return True
            if not self._window_alive():
                logger.warning("浏览器窗口已被关闭，停止等待（%s）", label)
                return False

            now = time.monotonic()
            challenge = False
            if now - last_probe >= 1.0:
                last_probe = now
                challenge = await self._challenge_present()

            if challenge and not challenge_seen:
                challenge_seen = True
                shown_notice = True
                self._notify(
                    "检测到人机验证，浏览器窗口会一直保持打开，请在窗口里完成滑块/点选验证"
                    "（人工等待上限 %s 秒）",
                    total,
                )
            elif not challenge and challenge_seen:
                # 页面上的验证消失了，重新走一遍页面加载再取数据
                challenge_seen = False
                logger.info("验证已处理，重新加载页面继续采集（%s）", label)
                if navigate is not None:
                    try:
                        await navigate()
                    except Exception as exc:
                        logger.debug("验证后重新导航失败：%s", exc)
                if await self._wait_event(done, self.wait_timeout_seconds):
                    return True
                continue

            elapsed = now - started
            if elapsed - last_notice >= 10:
                last_notice = elapsed
                remain = int(deadline - now)
                if challenge_seen:
                    self._notify("仍在等待人工完成验证……剩余 %s 秒", remain)
                else:
                    logger.info("浏览器窗口保持打开，等待数据中……剩余 %s 秒（%s）", remain, label)

            # 页面确实加载正常、且全程没有任何验证迹象时才提前收工
            if not shown_notice and elapsed > max(60, self.wait_timeout_seconds * 2):
                page = await self._ensure_page()
                if page is not None and await self._page_signal(page) == "content":
                    logger.warning("页面正常但接口未返回数据，判定被静默风控（%s）", label)
                    await self._dump_debug(page, label)
                    return False

            await asyncio.sleep(1)

        self._notify("人工等待超时（%s 秒），本次不再等待，窗口稍后关闭（%s）", total, label)
        page = await self._ensure_page()
        if page is not None:
            await self._dump_debug(page, label)
        return False

    # ---------- public API ----------

    async def get_aweme_detail(self, aweme_id: str) -> Optional[Dict[str, Any]]:
        data = await self._capture_aweme_detail(aweme_id)
        if data is None and await self._switch_to_visible():
            data = await self._capture_aweme_detail(aweme_id)
        return data

    async def _switch_to_visible(self) -> bool:
        """auto 模式下静默失败时，重开一个可见窗口，把验证码交给人处理。"""
        if not self.auto_visible_fallback or self._visible_fallback_used or not self.headless:
            return False
        self._visible_fallback_used = True
        self._challenge_hit = False
        self._notify("静默模式没取到数据（可能命中风控），改为打开可见浏览器窗口，请按页面提示完成验证…")
        try:
            await self.close()
        except Exception:
            pass
        self.headless = False
        return await self.start()

    async def _capture_aweme_detail(self, aweme_id: str) -> Optional[Dict[str, Any]]:
        if not await self.start():
            return None

        async with self._lock:
            page = await self._ensure_page()
            if page is None:
                logger.warning("浏览器页面不可用，跳过作品 %s", aweme_id)
                return None
            captured: Dict[str, Any] = {}
            done = asyncio.Event()

            async def _on_response(response):
                if DETAIL_API not in (response.url or ""):
                    return
                try:
                    data = await response.json()
                except Exception:
                    return
                if isinstance(data, dict) and data.get("aweme_detail"):
                    captured["data"] = data["aweme_detail"]
                    done.set()

            def _handler(response):
                asyncio.ensure_future(_on_response(response))

            target = f"{BASE_URL}/video/{aweme_id}"

            async def _navigate():
                try:
                    await page.goto(
                        target,
                        wait_until="domcontentloaded",
                        timeout=self.wait_timeout_seconds * 1000,
                    )
                except Exception as exc:
                    logger.debug("详情页导航未完成：%s", exc)

            page.on("response", _handler)
            try:
                await _navigate()
                ok = await self._wait_for_payload(done, f"aweme {aweme_id}", _navigate)
                if not ok:
                    logger.warning("未能取得作品数据：%s", aweme_id)
            finally:
                try:
                    page.remove_listener("response", _handler)
                except Exception:
                    pass

            return captured.get("data")

    async def get_user_post_items(
        self,
        sec_uid: str,
        *,
        max_items: int = 0,
        max_scrolls: int = 60,
        idle_rounds: int = 4,
    ) -> List[Dict[str, Any]]:
        items = await self._capture_user_posts(
            sec_uid, max_items=max_items, max_scrolls=max_scrolls, idle_rounds=idle_rounds
        )
        # 静默模式命中验证（items 可能只拿到一部分）也要切可见窗口重来一次
        if (not items or self._challenge_hit) and await self._switch_to_visible():
            items = await self._capture_user_posts(
                sec_uid, max_items=max_items, max_scrolls=max_scrolls, idle_rounds=idle_rounds
            )
        return items

    async def _capture_user_posts(
        self,
        sec_uid: str,
        *,
        max_items: int = 0,
        max_scrolls: int = 60,
        idle_rounds: int = 4,
    ) -> List[Dict[str, Any]]:
        if not await self.start():
            return []

        async with self._lock:
            page = await self._ensure_page()
            if page is None:
                logger.warning("浏览器页面不可用，跳过作者 %s", sec_uid)
                return []
            items: Dict[str, Dict[str, Any]] = {}
            order: List[str] = []
            profile_url = f"{BASE_URL}/user/{sec_uid}"

            async def _on_response(response):
                if POST_API not in (response.url or ""):
                    return
                try:
                    data = await response.json()
                except Exception:
                    return
                aweme_list = data.get("aweme_list") if isinstance(data, dict) else None
                if not isinstance(aweme_list, list):
                    return
                for item in aweme_list:
                    if not isinstance(item, dict):
                        continue
                    aweme_id = str(item.get("aweme_id") or "")
                    if aweme_id and aweme_id not in items:
                        items[aweme_id] = item
                        order.append(aweme_id)

            def _handler(response):
                asyncio.ensure_future(_on_response(response))

            async def _navigate():
                try:
                    await page.goto(
                        profile_url,
                        wait_until="domcontentloaded",
                        timeout=self.wait_timeout_seconds * 1000,
                    )
                except Exception as exc:
                    logger.debug("用户主页导航未完成：%s", exc)

            page.on("response", _handler)
            try:
                await _navigate()
                await page.wait_for_timeout(3000)

                # 主页更容易触发风控：先处理一次验证，再开始滚动
                if not order:
                    await self._wait_for_payload_simple(f"user {sec_uid}", _navigate, page)

                stable = 0
                for _ in range(max(1, max_scrolls)):
                    if not self._window_alive():
                        break
                    before = len(order)
                    try:
                        await page.mouse.wheel(0, 3600)
                    except Exception:
                        break
                    await page.wait_for_timeout(1200)

                    # 滚动途中也可能弹验证：可见窗口里保持窗口等人工处理；静默模式直接退出让上层切可见
                    if await self._challenge_present():
                        if self.headless:
                            self._challenge_hit = True
                            break
                        self._notify("滚动过程中出现人机验证，窗口保持打开等待处理（user %s）", sec_uid)
                        await self._wait_until_challenge_cleared(f"user {sec_uid}")
                        try:
                            await page.mouse.wheel(0, 3600)
                        except Exception:
                            break

                    if len(order) == before:
                        stable += 1
                    else:
                        stable = 0
                    if max_items and len(order) >= max_items:
                        break
                    if stable >= max(1, idle_rounds):
                        break
            finally:
                try:
                    page.remove_listener("response", _handler)
                except Exception:
                    pass

            result = [items[aweme_id] for aweme_id in order]
            if max_items > 0:
                result = result[:max_items]
            logger.warning("浏览器采集作品 %s 条（sec_uid=%s）", len(result), sec_uid)
            return result

    # ---------- user-page helpers ----------

    async def _wait_for_payload_simple(self, label: str, navigate, page) -> bool:
        """主页首批数据等待：窗口保持打开，等验证通过、数据到达或判定无验证。"""
        total = self.captcha_wait_seconds
        started = time.monotonic()
        deadline = started + total
        challenge_seen = False
        last_notice = 0.0

        while time.monotonic() < deadline:
            if not self._window_alive():
                logger.warning("浏览器窗口已被关闭，停止等待（%s）", label)
                return False
            # 静默模式没人能点验证/等人工：短暂等不到数据就交给上层切可见窗口
            if self.headless and time.monotonic() - started > 12:
                self._challenge_hit = True
                if self.auto_visible_fallback:
                    self._notify("静默模式 12 秒内没拿到主页数据，改为打开可见窗口重试（%s）", label)
                return False
            challenge = await self._challenge_present()
            if challenge and self.headless:
                # 静默模式没人能点验证：标记后立刻退出，由上层切到可见窗口重试
                self._challenge_hit = True
                if self.auto_visible_fallback:
                    self._notify("静默模式命中人机验证，稍后自动切换为可见窗口重试（%s）", label)
                return False
            if challenge and not challenge_seen:
                challenge_seen = True
                self._notify(
                    "检测到人机验证，窗口保持打开，请在窗口里完成验证（上限 %s 秒，%s）",
                    total,
                    label,
                )
            elif challenge_seen and not challenge:
                challenge_seen = False
                logger.info("验证已处理，重新加载主页继续采集（%s）", label)
                await navigate()
                await page.wait_for_timeout(3000)
                return True

            now = time.monotonic()
            if not challenge_seen and now - started > 120:
                logger.info("等待 %s 秒仍无数据且未见验证，停止等待（%s）", int(now - started), label)
                return False
            if not challenge_seen and now - started > max(60, self.wait_timeout_seconds * 2):
                if await self._page_signal(page) == "content":
                    logger.info("页面已正常加载但没有接口数据，按无作品处理（%s）", label)
                    return False
            if now - last_notice >= 10:
                last_notice = now
                remain = int(deadline - now)
                self._notify("等待页面数据/人工验证中……剩余 %s 秒（%s）", remain, label)
            await asyncio.sleep(1)

        self._notify("人工等待超时（%s 秒，%s）", total, label)
        await self._dump_debug(page, label)
        return False

    async def _wait_until_challenge_cleared(self, label: str) -> None:
        if self.headless:
            self._challenge_hit = True
            if self.auto_visible_fallback:
                self._notify("静默模式下无法人工处理验证，稍后会自动切换为可见窗口重试（%s）", label)
            else:
                self._notify(
                    "命中人机验证但当前是静默模式，无法人工处理。"
                    "请把界面的“浏览器窗口”改成“自动”或“始终显示”。"
                )
            return
        deadline = time.monotonic() + self.captcha_wait_seconds
        while time.monotonic() < deadline:
            if not self._window_alive():
                return
            if not await self._challenge_present():
                logger.info("验证已处理，继续滚动（%s）", label)
                return
            await asyncio.sleep(1)
        logger.warning("等待验证超时（%s 秒，%s）", self.captcha_wait_seconds, label)