"""历史记录读取层。

界面里的"历史记录"页直接用 sqlite3 只读连接查库，不走异步的 Database 类，
避免在 GUI 线程里启动事件循环。所有函数都不依赖 Qt，方便单独测试。
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

TYPE_LABELS = {
    "video": "视频",
    "note": "图文",
    "image": "图文",
    "mix": "合集",
    "music": "音乐",
    "live": "直播",
}

URL_TYPE_LABELS = {
    "video": "单个作品",
    "note": "单个图文",
    "mix": "合集",
    "music": "音乐",
    "user": "作者主页",
    "collect": "收藏夹",
    "live": "直播间",
}


def type_label(value: Optional[str]) -> str:
    if not value:
        return "未知"
    return TYPE_LABELS.get(str(value).lower(), str(value))


def url_type_label(value: Optional[str]) -> str:
    if not value:
        return "未知"
    return URL_TYPE_LABELS.get(str(value).lower(), str(value))


def resolve_db_path(config_path: str = "config.yml", db_path: Optional[str] = None) -> Path:
    """把配置里的 database_path 解析成绝对路径。

    相对路径以配置文件所在目录为基准，这样双击 exe 从别的目录启动也能找到库。
    """
    raw = db_path
    if not raw:
        try:
            import yaml

            cfg_file = Path(config_path)
            if cfg_file.exists():
                data = yaml.safe_load(cfg_file.read_text(encoding="utf-8")) or {}
                raw = data.get("database_path")
        except Exception:
            raw = None
    if not raw:
        raw = "dy_downloader.db"

    candidate = Path(str(raw)).expanduser()
    if candidate.is_absolute():
        return candidate

    base = Path(config_path).expanduser().parent
    if not str(base) or str(base) == ".":
        base = Path.cwd()
    resolved = (base / candidate).resolve()
    if resolved.exists():
        return resolved
    # 配置文件不在库旁边时，退回当前工作目录
    cwd_candidate = (Path.cwd() / candidate).resolve()
    if cwd_candidate.exists():
        return cwd_candidate
    return resolved


def _connect(path: Path, readonly: bool) -> sqlite3.Connection:
    if readonly:
        uri = f"file:{path.as_posix()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=5)
    else:
        conn = sqlite3.connect(str(path), timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone()
    return row is not None


def _days_filter(days: int) -> Optional[int]:
    if not days or days <= 0:
        return None
    return int((datetime.now() - timedelta(days=days)).timestamp())


def query_aweme(
    db_path: Path,
    keyword: str = "",
    media_type: str = "",
    days: int = 0,
    limit: int = 200,
    offset: int = 0,
) -> Tuple[List[Dict[str, Any]], int]:
    """返回 (记录列表, 符合条件的总数)。"""
    if not db_path.exists():
        return [], 0

    where: List[str] = []
    params: List[Any] = []
    kw = (keyword or "").strip()
    if kw:
        where.append("(title LIKE ? OR author_name LIKE ? OR aweme_id LIKE ?)")
        like = f"%{kw}%"
        params.extend([like, like, like])
    if media_type:
        where.append("LOWER(aweme_type) = ?")
        params.append(media_type.lower())
    since = _days_filter(days)
    if since is not None:
        where.append("COALESCE(download_time, 0) >= ?")
        params.append(since)

    sql_where = (" WHERE " + " AND ".join(where)) if where else ""
    try:
        conn = _connect(db_path, readonly=True)
    except sqlite3.Error:
        return [], 0
    try:
        if not _has_table(conn, "aweme"):
            return [], 0
        total = conn.execute(f"SELECT COUNT(*) FROM aweme{sql_where}", params).fetchone()[0]
        rows = conn.execute(
            f"""SELECT aweme_id, aweme_type, title, author_id, author_name,
                       create_time, download_time, file_path
                FROM aweme{sql_where}
                ORDER BY COALESCE(download_time, 0) DESC, id DESC
                LIMIT ? OFFSET ?""",
            params + [int(limit), int(offset)],
        ).fetchall()
    except sqlite3.Error:
        return [], 0
    finally:
        conn.close()

    items: List[Dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["type_label"] = type_label(item.get("aweme_type"))
        items.append(item)
    return items, int(total)


def query_batches(db_path: Path, limit: int = 200, offset: int = 0) -> Tuple[List[Dict[str, Any]], int]:
    if not db_path.exists():
        return [], 0
    try:
        conn = _connect(db_path, readonly=True)
    except sqlite3.Error:
        return [], 0
    try:
        if not _has_table(conn, "download_history"):
            return [], 0
        total = conn.execute("SELECT COUNT(*) FROM download_history").fetchone()[0]
        rows = conn.execute(
            """SELECT id, url, url_type, download_time, total_count, success_count
               FROM download_history
               ORDER BY COALESCE(download_time, 0) DESC, id DESC
               LIMIT ? OFFSET ?""",
            (int(limit), int(offset)),
        ).fetchall()
    except sqlite3.Error:
        return [], 0
    finally:
        conn.close()

    items: List[Dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["type_label"] = url_type_label(item.get("url_type"))
        items.append(item)
    return items, int(total)


def _write(sql: str, params: Tuple[Any, ...], db_path: Path) -> int:
    if not db_path.exists():
        return 0
    try:
        conn = sqlite3.connect(str(db_path), timeout=10)
    except sqlite3.Error:
        return 0
    try:
        cursor = conn.execute(sql, params)
        conn.commit()
        return cursor.rowcount
    except sqlite3.Error:
        return 0
    finally:
        conn.close()


def delete_aweme(db_path: Path, aweme_id: str) -> int:
    return _write("DELETE FROM aweme WHERE aweme_id = ?", (str(aweme_id),), db_path)


def clear_aweme(db_path: Path) -> int:
    return _write("DELETE FROM aweme", (), db_path)


def clear_batches(db_path: Path) -> int:
    return _write("DELETE FROM download_history", (), db_path)


def format_time(ts: Any, fallback: str = "—") -> str:
    try:
        value = int(ts)
    except (TypeError, ValueError):
        return fallback
    if value <= 0:
        return fallback
    return datetime.fromtimestamp(value).strftime("%Y-%m-%d %H:%M")


def item_folder(item: Dict[str, Any], bases: Optional[List[Path]] = None) -> Optional[Path]:
    """把库里的 file_path 解析成真实存在的目录。"""
    raw = (item or {}).get("file_path")
    if not raw:
        return None
    candidate = Path(str(raw)).expanduser()
    if candidate.is_absolute():
        return candidate if candidate.exists() else None

    roots: List[Path] = []
    for base in bases or []:
        if base is None:
            continue
        root = Path(base)
        roots.extend([root, root.parent])
    for root in roots:
        try:
            path = (root / candidate).resolve()
        except OSError:
            continue
        if path.exists():
            return path
    relocated = Path(os.getcwd()) / candidate
    if relocated.exists():
        return relocated
    return None
