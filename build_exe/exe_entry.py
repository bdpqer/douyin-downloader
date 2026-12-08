"""单文件 exe 的冻结入口。

与 run.py 的区别：
- 以 exe 所在目录为工作目录（配置、下载目录、数据库、浏览器档案都放在 exe 旁边）
- 首次运行自动从内置模板生成 config.yml
- 直播录制依赖独立的 DouyinLiveRecorder 项目与 Python 运行时，单文件版不支持，给出明确提示
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def _bundle_dir() -> Path:
    return Path(getattr(sys, "_MEIPASS", _base_dir()))


def _configure_browser_path(base: Path) -> Path:
    """让 Playwright 找到浏览器内核。

    打包后 Playwright 默认去 _MEIPASS 里找浏览器，必须显式指定：
    优先环境变量 → exe 同级 ms-playwright → 系统默认 %LOCALAPPDATA%\\ms-playwright。
    """
    configured = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "").strip()
    if configured and configured != "0":
        return Path(configured)

    for candidate in (
        base / "ms-playwright",
        Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright",
    ):
        if candidate.exists():
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(candidate)
            return candidate

    target = base / "ms-playwright"
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(target)
    return target


def _install_browser(base: Path) -> int:
    """下载 Chromium 内核到 exe 同级目录（首次使用浏览器兜底时执行一次）。"""
    target = base / "ms-playwright"
    target.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PLAYWRIGHT_BROWSERS_PATH": str(target)}
    try:
        from playwright._impl._driver import compute_driver_executable

        node, cli = compute_driver_executable()
    except Exception as exc:
        print(f"[ERROR] 无法定位 Playwright 驱动：{exc}", file=sys.stderr)
        return 1

    print(f"[init] 正在下载 Chromium 到 {target} …")
    result = subprocess.run([str(node), str(cli), "install", "chromium"], env=env)
    if result.returncode == 0:
        print(f"[init] Chromium 安装完成：{target}")
    else:
        print("[ERROR] Chromium 安装失败，请检查网络后重试", file=sys.stderr)
    return result.returncode


def _ensure_config(base: Path) -> None:
    config_path = base / "config.yml"
    if config_path.exists():
        return
    template = _bundle_dir() / "config.example.yml"
    if template.exists():
        shutil.copyfile(template, config_path)
        print(f"[init] 未找到配置，已从模板生成：{config_path}")
        print("[init] 请填入 cookies 后重新运行（可用 python -m tools.auto_cookie_capture 抓取）")


def _is_live_request(argv) -> bool:
    if "--live" in argv:
        return True
    return any("live.douyin.com" in item for item in argv)


def main() -> int:
    base = _base_dir()
    os.chdir(base)

    argv = sys.argv[1:]
    if _is_live_request(argv):
        print(
            "[ERROR] 单文件版只包含视频/图文下载功能。\n"
            "        直播录制需要 DouyinLiveRecorder 目录与独立 Python 环境，请使用源码版：\n"
            "        python run.py --live https://live.douyin.com/xxx",
            file=sys.stderr,
        )
        return 2

    _ensure_config(base)
    _configure_browser_path(base)

    if argv and argv[0] == "--install-browser":
        return _install_browser(base)

    # 正常情况使用系统 Chrome/Edge，无需内置内核；仅在两者都不可用时才需要 --install-browser
    from cli.main import main as download_main

    download_main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())