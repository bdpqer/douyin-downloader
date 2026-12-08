"""带界面版本（PySide6）的冻结入口。

与 exe_entry.py 相同的冻结约定：
- 以 exe 所在目录为工作目录，配置/下载目录/数据库/浏览器档案都放在 exe 旁边
- 首次运行从内置模板生成 config.yml
- 使用系统 Chrome/Edge 走浏览器签名，无需下载内核
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def _bundle_dir() -> Path:
    return Path(getattr(sys, "_MEIPASS", _base_dir()))


def _configure_browser_path(base: Path) -> None:
    configured = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "").strip()
    if configured and configured != "0":
        return
    for candidate in (
        base / "ms-playwright",
        Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright",
    ):
        if candidate.exists():
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(candidate)
            return
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(base / "ms-playwright")


def _ensure_config(base: Path) -> Path:
    config_path = base / "config.yml"
    if config_path.exists():
        return config_path
    template = _bundle_dir() / "config.example.yml"
    if template.exists():
        shutil.copyfile(template, config_path)
    return config_path


def _ensure_streams() -> None:
    """窗口化 exe 没有控制台，core 里的 print 不能因此报错。"""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def _parse_args(argv):
    """支持：--links url1 url2 --start --path D:\\out --live <直播间链接> --live-seconds N"""
    links, save_path, auto_start = [], None, False
    live_url, live_seconds = None, 0
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--start":
            auto_start = True
        elif arg == "--path" and i + 1 < len(argv):
            i += 1
            save_path = argv[i]
        elif arg == "--live" and i + 1 < len(argv):
            i += 1
            live_url = argv[i]
        elif arg == "--live-seconds" and i + 1 < len(argv):
            i += 1
            try:
                live_seconds = int(argv[i])
            except ValueError:
                live_seconds = 0
        elif arg == "--links":
            i += 1
            while i < len(argv) and not argv[i].startswith("--"):
                links.append(argv[i])
                i += 1
            continue
        i += 1
    return links, auto_start, save_path, live_url, live_seconds


def main() -> int:
    _ensure_streams()
    base = _base_dir()
    os.chdir(base)
    sys.path.insert(0, str(base))
    _configure_browser_path(base)
    config_path = _ensure_config(base)

    links, auto_start, save_path, live_url, live_seconds = _parse_args(sys.argv[1:])
    if links:
        # --links 允许直接传整段分享文案（被空格切开也照样还原出链接）
        from utils.validators import extract_urls

        links = extract_urls(" ".join(links)) or links

    from gui.app import run

    return run(
        str(config_path),
        links=links,
        auto_start=auto_start,
        save_path=save_path,
        live_url=live_url,
        live_seconds=live_seconds,
    )


if __name__ == "__main__":
    raise SystemExit(main())