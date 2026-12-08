"""自动抓取抖音 Cookie（无需终端回车，靠 Cookie 变化自动判定登录完成）。

用法：
    python -m tools.auto_cookie_capture --config config.yml
    python -m tools.auto_cookie_capture --config config.yml --timeout 600 --keep-open

流程：弹出 Chromium → 你手动扫码/登录 → 检测到 sessionid 后自动导出 Cookie → 写回 config.yml。
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from tools.cookie_fetcher import filter_cookies, update_config
from utils.cookie_utils import sanitize_cookies

DOUYIN_URL = "https://www.douyin.com/"
LOGIN_COOKIE_KEYS = ("sessionid", "sid_guard", "sid_tt")
POLL_INTERVAL_SECONDS = 2.0


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Auto capture Douyin cookies after manual login")
    parser.add_argument("--url", default=DOUYIN_URL, help=f"Login page (default: {DOUYIN_URL})")
    parser.add_argument("--config", type=Path, help="config.yml to update with captured cookies")
    parser.add_argument("--output", type=Path, help="Optional JSON file to dump cookies")
    parser.add_argument("--timeout", type=int, default=600, help="Max seconds to wait for login")
    parser.add_argument(
        "--profile",
        default=".pw-profile",
        help="Chromium 持久化档案目录（与下载器共用，可免重复登录）",
    )
    parser.add_argument("--headless", action="store_true", help="Run headless (login unlikely)")
    parser.add_argument(
        "--channel",
        choices=("chrome", "msedge", "chromium"),
        help="浏览器通道（默认依次尝试系统 Chrome / Edge / 内置 Chromium）",
    )
    parser.add_argument("--keep-open", action="store_true", help="（保留参数，已由界面接管）")
    parser.add_argument("--keep-open", action="store_true", help="Keep browser open after capture")
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--include-all",
        action="store_true",
        help="保留全部 douyin.com Cookie（默认行为，风控需要）",
    )
    group.add_argument(
        "--only-suggested",
        action="store_true",
        help="仅保留推荐字段（旧行为，可能因缺少 UIFID 触发 403）",
    )
    return parser.parse_args(argv)


def _log(message: str) -> None:
    print(f"[cookie] {message}", flush=True)


async def _douyin_cookies(context) -> Dict[str, str]:
    cookies: Dict[str, str] = {}
    for cookie in await context.cookies():
        domain = str(cookie.get("domain") or "")
        name = str(cookie.get("name") or "").strip()
        value = str(cookie.get("value") or "").strip()
        if not name or not value:
            continue
        if "douyin.com" not in domain:
            continue
        cookies[name] = value
    return sanitize_cookies(cookies)


async def _wait_for_login(context, timeout_seconds: int, page, log=None, cancel_event=None) -> Optional[Dict[str, str]]:
    log = log or _log
    deadline = time.monotonic() + max(10, timeout_seconds)
    last_log = 0.0
    while time.monotonic() < deadline:
        if cancel_event is not None and cancel_event.is_set():
            log("已取消抓取")
            return None
        if page.is_closed():
            log("浏览器窗口被关闭，中止捕获")
            return None
        cookies = await _douyin_cookies(context)
        if any(cookies.get(key) for key in LOGIN_COOKIE_KEYS):
            log("检测到登录态 Cookie，开始导出")
            return cookies
        elapsed = int(time.monotonic() - (deadline - timeout_seconds))
        if elapsed - last_log >= 10:
            last_log = elapsed
            log(f"等待登录中… 已等待 {elapsed}s（请在浏览器窗口完成扫码/登录）")
        await asyncio.sleep(POLL_INTERVAL_SECONDS)
    log(f"等待超时（{timeout_seconds}s），未检测到登录态")
    return None


async def _harvest_security_cookies(context, page, log=None) -> Dict[str, str]:
    """访问内容页，让风控 SDK 生成 UIFID 等必需 Cookie。"""
    log = log or _log
    for path in ("/discover", "/?recommend=1"):
        try:
            await page.goto(DOUYIN_URL.rstrip("/") + path, wait_until="domcontentloaded", timeout=45000)
        except Exception as exc:
            log(f"访问 {path} 未完成（{exc.__class__.__name__}），继续")
        await page.wait_for_timeout(6000)
        cookies = await _douyin_cookies(context)
        if cookies.get("UIFID"):
            log("已获取 UIFID 等风控 Cookie")
            return cookies
    log("未能获取 UIFID，下载时可能仍被接口拦截（会用浏览器兜底取数据）")
    return await _douyin_cookies(context)


DEFAULT_CHANNELS = ("chrome", "msedge", None)


async def run_capture(
    *,
    profile: str = ".pw-profile",
    url: str = DOUYIN_URL,
    timeout: int = 600,
    headless: bool = False,
    channels: Sequence = DEFAULT_CHANNELS,
    log=None,
    cancel_event=None,
) -> Optional[Dict[str, str]]:
    """打开系统浏览器→人工登录→导出 Cookie。

    与下载器共用同一个 profile 根目录（按通道分子目录），登录态可复用。
    返回 Cookie 字典；失败或被取消返回 None。
    """
    log = log or _log
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        log("Playwright 未安装：pip install playwright")
        return None

    cookies: Optional[Dict[str, str]] = None
    async with async_playwright() as playwright:
        base = Path(profile).resolve()
        base.mkdir(parents=True, exist_ok=True)
        context = None
        for channel in channels:
            sub = base / (channel or "chromium")
            sub.mkdir(parents=True, exist_ok=True)
            try:
                context = await playwright.chromium.launch_persistent_context(
                    user_data_dir=str(sub),
                    channel=channel,
                    headless=headless,
                    locale="zh-CN",
                    viewport={"width": 1440, "height": 900},
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--disable-dev-shm-usage",
                    ],
                )
                log(f"浏览器已打开（通道 {channel or 'bundled-chromium'}），档案 {sub}")
                break
            except Exception as exc:
                log(f"通道 {channel or 'bundled-chromium'} 不可用：{str(exc).splitlines()[0][:100]}")
                context = None

        if context is None:
            log("没有可用的浏览器通道，抓取中止")
            return None

        page = context.pages[0] if context.pages else await context.new_page()
        try:
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=60000)
            except Exception as exc:
                log(f"首次导航未完成（{exc.__class__.__name__}），继续等待页面加载")

            cookies = await _wait_for_login(context, timeout, page, log=log, cancel_event=cancel_event)
            if cookies and not (cancel_event is not None and cancel_event.is_set()):
                try:
                    cookies = await _harvest_security_cookies(context, page, log=log) or cookies
                except Exception as exc:
                    log(f"获取风控 Cookie 时出错（{exc.__class__.__name__}），使用已捕获的部分")
        finally:
            try:
                await context.close()
            except Exception:
                pass

    return cookies


async def capture(args: argparse.Namespace) -> int:
    def log(message: str) -> None:
        _log(message)

    channel = getattr(args, "channel", None)
    if channel == "chromium":
        channels = (None,)
    elif channel:
        channels = (channel,)
    else:
        channels = DEFAULT_CHANNELS

    cookies = await run_capture(
        profile=args.profile,
        url=args.url,
        timeout=args.timeout,
        headless=args.headless,
        channels=channels,
        log=log,
    )
    if not cookies:
        return 2

    picked = filter_cookies(cookies) if args.only_suggested else cookies
    picked = sanitize_cookies(picked)

    if args.output:
        import json

        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(picked, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        log(f"已写入 {args.output.resolve()}")

    if args.config:
        # 合并写回：抓取拿不到的持久字段（如 sessionid）保留原值，避免抹掉登录态
        merged: Dict[str, str] = {}
        try:
            from config.config_loader import ConfigLoader

            merged.update(ConfigLoader(str(args.config)).get_cookies() or {})
        except Exception:
            pass
        merged.update({k: v for k, v in picked.items() if v})
        update_config(args.config, merged)
        log(f"已更新 {args.config.resolve()}（共 {len(merged)} 项）")

    log(f"捕获 {len(picked)} 个 Cookie：{', '.join(sorted(picked))}")
    missing = [k for k in ("msToken", "ttwid", "odin_tt", "passport_csrf_token") if not picked.get(k)]
    if missing:
        log(f"提示：以下推荐字段缺失（不一定影响下载）：{', '.join(missing)}")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    return asyncio.run(capture(args))


if __name__ == "__main__":
    raise SystemExit(main())