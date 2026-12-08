"""直播解析与录制。

只走 web 端公开接口：`/webcast/room/web/enter/` 用 a_bogus 签名 + Cookie 取房间信息，
再从 `stream_url.flv_pull_url` 里按清晰度选流，分块写 FLV 文件。
流地址带时效签名，断流后会重新解析一次再续录。
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Callable, Dict, List, Optional

import aiohttp

from utils.logger import setup_logger

logger = setup_logger("LiveDownloader")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
ROOM_API = "https://live.douyin.com/webcast/room/web/enter/"

# 清晰度 → flv_pull_url 里的键（按优先级）
QUALITY_KEYS: Dict[str, tuple] = {
    "原画": ("FULL_HD1", "ORIGIN", "HD1", "SD1"),
    "蓝光": ("BL1", "FULL_HD1", "HD1", "SD1"),
    "超清": ("FULL_HD1", "HD1", "SD1"),
    "高清": ("HD1", "FULL_HD1", "SD1"),
    "标清": ("SD1", "SD2", "HD1"),
    "流畅": ("SD2", "SD1", "HD1"),
}
QUALITY_LABELS = tuple(QUALITY_KEYS.keys())


class LiveError(RuntimeError):
    pass


def parse_web_rid(url: str) -> Optional[str]:
    """从 live.douyin.com/123456 里取房间号。"""
    match = re.search(r"live\.douyin\.com/(\d+)", url or "")
    return match.group(1) if match else None


async def resolve_web_rid(url: str, session: Optional[aiohttp.ClientSession] = None) -> Optional[str]:
    """支持直播长链；短链走一次重定向。"""
    rid = parse_web_rid(url)
    if rid:
        return rid
    if "v.douyin.com" not in (url or ""):
        return None

    own = session is None
    session = session or aiohttp.ClientSession()
    try:
        async with session.get(url, allow_redirects=True, timeout=aiohttp.ClientTimeout(total=20)) as resp:
            final = str(resp.url)
        rid = parse_web_rid(final)
        if rid:
            return rid
        match = re.search(r"/follow/live/(\d+)", final)
        return match.group(1) if match else None
    except Exception as exc:
        logger.warning("短链解析失败：%s", exc)
        return None
    finally:
        if own:
            await session.close()


def _sign_query(query: str) -> tuple:
    """用本地 a_bogus 实现签名，返回 (query_with_sign, user_agent)。"""
    try:
        from utils.abogus import ABogus, BrowserFingerprintGenerator

        signer = ABogus(fp=BrowserFingerprintGenerator.generate_fingerprint("Edge"), user_agent=USER_AGENT)
        signed, _ab, ua, _body = signer.generate_abogus(query, "")
        return signed, ua or USER_AGENT
    except Exception as exc:
        logger.warning("a_bogus 签名不可用，尝试裸请求：%s", exc)
        return query, USER_AGENT


def cookie_header(cookies: Optional[Dict[str, str]]) -> str:
    return "; ".join(f"{k}={v}" for k, v in (cookies or {}).items() if v)


def pick_stream(room: dict, quality: str) -> Optional[dict]:
    """按清晰度从房间数据里选一条 flv 流。"""
    stream_url = room.get("stream_url") or {}
    flv_map: Dict[str, str] = stream_url.get("flv_pull_url") or {}
    hls_map: Dict[str, str] = stream_url.get("hls_pull_url_map") or {}
    if not flv_map and not hls_map:
        return None

    keys = QUALITY_KEYS.get(quality) or QUALITY_KEYS["原画"]
    for key in keys:
        if flv_map.get(key):
            return {"quality": key, "url": flv_map[key], "kind": "flv"}
    for key in keys:
        if hls_map.get(key):
            return {"quality": key, "url": hls_map[key], "kind": "hls"}
    if flv_map:
        key = next(iter(flv_map))
        return {"quality": key, "url": flv_map[key], "kind": "flv"}
    key = next(iter(hls_map))
    return {"quality": key, "url": hls_map[key], "kind": "hls"}


async def fetch_room_info(
    web_rid: str,
    cookies: Optional[Dict[str, str]] = None,
    session: Optional[aiohttp.ClientSession] = None,
    timeout: int = 25,
) -> dict:
    """取房间信息。返回 anchor/title/status/stream_streams，status=2 表示在直播。"""
    own = session is None
    session = session or aiohttp.ClientSession()
    params = {
        "aid": "6383",
        "app_name": "douyin_web",
        "live_id": "1",
        "device_platform": "web",
        "language": "zh-CN",
        "browser_language": "zh-CN",
        "browser_platform": "Win32",
        "browser_name": "Chrome",
        "browser_version": "131.0.0.0",
        "web_rid": str(web_rid),
    }
    query = urllib.parse.urlencode(params)
    signed, ua = _sign_query(query)
    headers = {
        "User-Agent": ua,
        "Accept": "application/json, text/plain, */*",
        "Referer": f"https://live.douyin.com/{web_rid}",
        "Cookie": cookie_header(cookies),
    }
    try:
        async with session.get(
            f"{ROOM_API}?{signed}",
            headers=headers,
            timeout=aiohttp.ClientTimeout(total=timeout),
        ) as resp:
            text = await resp.text()
            if resp.status != 200:
                raise LiveError(f"房间接口 HTTP {resp.status}")
    except aiohttp.ClientError as exc:
        raise LiveError(f"网络错误：{exc}") from exc
    finally:
        if own:
            await session.close()

    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise LiveError("房间接口返回的不是 JSON，可能被风控") from exc

    data = payload.get("data") or {}
    rooms = data.get("data") or []
    if not rooms:
        raise LiveError("房间不存在或该直播不支持网页端观看")
    room = rooms[0]
    status = int(room.get("status") or 4)
    stream_url = room.get("stream_url") or {}
    return {
        "web_rid": str(web_rid),
        "anchor": (data.get("user") or {}).get("nickname") or "",
        "title": room.get("title") or "",
        "status": status,
        "is_live": status == 2,
        "flv_qualities": list((stream_url.get("flv_pull_url") or {}).keys()),
        "hls_qualities": list((stream_url.get("hls_pull_url_map") or {}).keys()),
        "_room": room,
    }


def safe_filename(name: str, limit: int = 40) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", (name or "").strip())
    cleaned = re.sub(r"_{2,}", "_", cleaned).strip("_ .")
    return (cleaned or "直播")[:limit]


def build_output_path(output_dir: Path, anchor: str, quality: str) -> Path:
    folder = output_dir / safe_filename(anchor or "直播")
    folder.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    return folder / f"{stamp}_{safe_filename(anchor)}_{quality}.flv"


def find_ffmpeg() -> Optional[str]:
    """找 ffmpeg：exe 同级 → 项目 ffmpeg/bin → PATH。"""
    candidates: List[Path] = []
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
        candidates += [
            base / "ffmpeg" / "bin" / "ffmpeg.exe",
            base / "ffmpeg.exe",
            base / "bin" / "ffmpeg.exe",
        ]
    root = Path(__file__).resolve().parents[1]
    candidates.append(root / "ffmpeg" / "bin" / "ffmpeg.exe")
    for path in candidates:
        if path.is_file():
            return str(path)
    found = shutil.which("ffmpeg")
    return found


def remux_to_mp4(flv_path: Path, ffmpeg: Optional[str] = None) -> Optional[Path]:
    """FLV → MP4 转封装（不重新编码）。直播 FLV 的时间戳从流开始计，
    必须用 genpts + make_zero 归零，否则 MP4 时长会显示成几个小时。"""
    ffmpeg = ffmpeg or find_ffmpeg()
    if not ffmpeg:
        return None
    flv_path = Path(flv_path)
    target = flv_path.with_suffix(".mp4")
    cmd = [
        ffmpeg,
        "-v", "error",
        "-y",
        "-fflags", "+genpts",
        "-i", str(flv_path),
        "-c", "copy",
        "-avoid_negative_ts", "make_zero",
        str(target),
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True, timeout=1800)
    except (subprocess.SubprocessError, OSError) as exc:
        logger.warning("转封装 MP4 失败：%s", exc)
        return None
    return target if target.exists() else None


async def record_stream(
    web_rid: str,
    output_dir: Path,
    *,
    cookies: Optional[Dict[str, str]] = None,
    quality: str = "原画",
    stop_event=None,
    on_progress: Optional[Callable[[int, float], None]] = None,
    max_reconnect: int = 20,
) -> Path:
    """录制直播到 FLV 文件，返回文件路径。

    stop_event 需要提供 is_set()（threading.Event 即可）。断流后自动重新解析续录。
    """
    output_dir = Path(output_dir)
    started_at = time.monotonic()
    written = 0
    reconnects = 0
    out_path: Optional[Path] = None
    session = aiohttp.ClientSession()

    def stopped() -> bool:
        return bool(stop_event is not None and stop_event.is_set())

    try:
        while not stopped():
            try:
                info = await fetch_room_info(web_rid, cookies, session=session)
            except LiveError as exc:
                if out_path is None:
                    raise
                logger.warning("重新解析房间失败：%s", exc)
                await asyncio.sleep(3)
                continue

            if not info["is_live"]:
                if out_path is None:
                    raise LiveError("主播当前未开播")
                logger.info("直播已结束")
                break

            stream = pick_stream(info["_room"], quality)
            if not stream:
                if out_path is None:
                    raise LiveError("没有拿到可用的流地址（可能是 VR/特殊直播）")
                await asyncio.sleep(3)
                continue

            if out_path is None:
                out_path = build_output_path(output_dir, info["anchor"], quality)
                logger.info("开始录制：%s（%s）", out_path.name, stream["quality"])

            try:
                async with session.get(
                    stream["url"],
                    headers={"User-Agent": USER_AGENT, "Referer": "https://live.douyin.com/"},
                    timeout=aiohttp.ClientTimeout(total=None, sock_read=60),
                ) as resp:
                    if resp.status != 200:
                        raise LiveError(f"拉流 HTTP {resp.status}")
                    with open(out_path, "ab") as handle:
                        while not stopped():
                            chunk = await resp.content.read(65536)
                            if not chunk:
                                break
                            handle.write(chunk)
                            written += len(chunk)
                            if on_progress is not None:
                                on_progress(written, time.monotonic() - started_at)
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                logger.warning("拉流中断：%s", exc)

            if stopped():
                break
            reconnects += 1
            if reconnects > max_reconnect:
                logger.warning("重连次数超过 %s，停止录制", max_reconnect)
                break
            await asyncio.sleep(2)
    finally:
        await session.close()

    if out_path is None:
        raise LiveError("没有录到任何内容")
    return out_path