"""直播解析 / 录制的 Qt 工作线程。"""

from __future__ import annotations

import asyncio
import threading
from pathlib import Path
from typing import Dict, Optional

from PySide6.QtCore import QThread, Signal

from core.live_downloader import (
    LiveError,
    fetch_room_info,
    find_ffmpeg,
    record_stream,
    remux_to_mp4,
    resolve_web_rid,
)


class LiveProbeWorker(QThread):
    """解析直播间：链接 → 房间号 → 主播/标题/开播状态/可用清晰度。"""

    log = Signal(str, str)
    info = Signal(dict)
    failed = Signal(str)

    def __init__(self, url: str, cookies: Dict[str, str], parent=None):
        super().__init__(parent)
        self.url = (url or "").strip()
        self.cookies = dict(cookies or {})

    def run(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            web_rid = loop.run_until_complete(resolve_web_rid(self.url))
            if not web_rid:
                self.failed.emit("没从链接里识别出直播间号，请用 https://live.douyin.com/<房间号> 这种链接")
                return
            self.log.emit("INFO", f"直播间号：{web_rid}，正在读取房间信息…")
            data = loop.run_until_complete(fetch_room_info(web_rid, self.cookies))
            data.pop("_room", None)
            self.info.emit(data)
        except LiveError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"解析失败：{exc}")
        finally:
            try:
                loop.close()
            finally:
                asyncio.set_event_loop(None)


class LiveRecordWorker(QThread):
    """录制直播：分块写 FLV，停止后可选择转封装 MP4。"""

    log = Signal(str, str)
    progress = Signal(int, float)       # 已写字节数, 已录秒数
    done = Signal(str, str)             # flv 路径, mp4 路径（无则空串）
    failed = Signal(str)

    def __init__(
        self,
        web_rid: str,
        output_dir: str,
        cookies: Dict[str, str],
        *,
        quality: str = "原画",
        convert_mp4: bool = True,
        parent=None,
    ):
        super().__init__(parent)
        self.web_rid = str(web_rid)
        self.output_dir = Path(output_dir)
        self.cookies = dict(cookies or {})
        self.quality = quality
        self.convert_mp4 = convert_mp4
        self._stop = threading.Event()
        self._last_emit = 0.0

    def cancel(self):
        self._stop.set()

    def _on_progress(self, written: int, seconds: float) -> None:
        import time as _time

        now = _time.monotonic()
        if now - self._last_emit < 0.5:
            return
        self._last_emit = now
        self.progress.emit(int(written), float(seconds))

    def run(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        path: Optional[Path] = None
        try:
            path = loop.run_until_complete(
                record_stream(
                    self.web_rid,
                    self.output_dir,
                    cookies=self.cookies,
                    quality=self.quality,
                    stop_event=self._stop,
                    on_progress=self._on_progress,
                )
            )
        except LiveError as exc:
            self.failed.emit(str(exc))
            return
        except Exception as exc:
            self.failed.emit(f"录制失败：{exc}")
            return
        finally:
            try:
                loop.close()
            finally:
                asyncio.set_event_loop(None)

        if path is None:
            self.failed.emit("没有录到内容")
            return

        size_mb = path.stat().st_size / 1024 / 1024
        self.log.emit("SUCCESS", f"录制结束：{path.name}（{size_mb:.1f} MB）")

        mp4 = ""
        if self.convert_mp4:
            ffmpeg = find_ffmpeg()
            if ffmpeg:
                self.log.emit("INFO", "正在转封装 MP4（不重新编码，几秒到几十秒）…")
                converted = remux_to_mp4(path, ffmpeg)
                if converted is not None:
                    mp4 = str(converted)
                    self.log.emit("SUCCESS", f"已生成 MP4：{converted.name}")
                else:
                    self.log.emit("WARNING", "转封装失败，保留 FLV 原文件")
            else:
                self.log.emit("WARNING", "未找到 ffmpeg，跳过 MP4 转封装（FLV 可直接播放）")

        self.done.emit(str(path), mp4)