"""历史记录查询层测试（纯 sqlite3，不依赖 Qt）。"""

import sqlite3

import pytest

from storage.history_store import (
    clear_aweme,
    delete_aweme,
    format_time,
    item_folder,
    query_aweme,
    query_batches,
    resolve_db_path,
    type_label,
    url_type_label,
)


@pytest.fixture()
def db(tmp_path):
    path = tmp_path / "history.db"
    conn = sqlite3.connect(path)
    conn.execute(
        """CREATE TABLE aweme (
            id INTEGER PRIMARY KEY AUTOINCREMENT, aweme_id TEXT UNIQUE NOT NULL,
            aweme_type TEXT NOT NULL, title TEXT, author_id TEXT, author_name TEXT,
            create_time INTEGER, download_time INTEGER, file_path TEXT, metadata TEXT
        )"""
    )
    conn.execute(
        """CREATE TABLE download_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT NOT NULL, url_type TEXT NOT NULL,
            download_time INTEGER, total_count INTEGER, success_count INTEGER, config TEXT
        )"""
    )
    rows = [
        ("a1", "video", "测试视频一", "作者甲", 100),
        ("a2", "video", "测试视频二", "作者乙", 200),
        ("a3", "note", "图文作品", "作者甲", 300),
        ("a4", "video", "TikTok 测试", "作者丙", 400),
    ]
    for aweme_id, media_type, title, author, ts in rows:
        conn.execute(
            "INSERT INTO aweme (aweme_id, aweme_type, title, author_name, download_time, file_path)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (aweme_id, media_type, title, author, ts, f"Downloaded/{author}/{aweme_id}"),
        )
    conn.execute(
        "INSERT INTO download_history (url, url_type, download_time, total_count, success_count)"
        " VALUES (?, ?, ?, ?, ?)",
        ("https://www.douyin.com/user/xxx", "user", 500, 10, 9),
    )
    conn.commit()
    conn.close()
    return path


def test_query_orders_by_time_desc(db):
    items, total = query_aweme(db)
    assert total == 4
    assert [i["aweme_id"] for i in items][0] == "a4"
    assert items[0]["type_label"] == "视频"


def test_keyword_search_matches_title_and_author(db):
    _, total = query_aweme(db, keyword="测试")
    assert total == 3
    _, total = query_aweme(db, keyword="作者乙")
    assert total == 1


def test_media_type_filter_case_insensitive(db):
    items, total = query_aweme(db, media_type="note")
    assert total == 1 and items[0]["aweme_id"] == "a3"


def test_pagination(db):
    items, total = query_aweme(db, limit=2, offset=2)
    assert total == 4 and len(items) == 2


def test_time_window_filter(db):
    # 记录时间戳都极早，按“最近 1 天”筛应为空
    _, total = query_aweme(db, days=1)
    assert total == 0


def test_batch_query(db):
    batches, total = query_batches(db)
    assert total == 1
    assert batches[0]["type_label"] == "作者主页"


def test_delete_and_clear(db):
    assert delete_aweme(db, "a3") == 1
    assert query_aweme(db)[1] == 3
    clear_aweme(db)
    assert query_aweme(db)[1] == 0


def test_missing_database_returns_empty(tmp_path):
    missing = tmp_path / "nope.db"
    assert query_aweme(missing) == ([], 0)
    assert query_batches(missing) == ([], 0)


def test_helpers(db):
    assert format_time(0) == "—"
    assert format_time("bad") == "—"
    assert type_label(None) == "未知"
    assert url_type_label("user") == "作者主页"
    assert item_folder({"file_path": "nope/xx"}) is None
    assert resolve_db_path("missing.yml", str(db)) == db
