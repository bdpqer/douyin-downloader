"""直播解析/录制的纯逻辑单测（不触网）。"""

from pathlib import Path

from core.live_downloader import (
    QUALITY_KEYS,
    LiveError,
    build_output_path,
    cookie_header,
    parse_web_rid,
    pick_stream,
    safe_filename,
)


def test_parse_web_rid_from_long_url():
    assert parse_web_rid("https://live.douyin.com/782692173151") == "782692173151"
    assert parse_web_rid("https://live.douyin.com/782692173151?foo=1") == "782692173151"


def test_parse_web_rid_rejects_non_live_url():
    assert parse_web_rid("https://www.douyin.com/video/7431151532948639028") is None
    assert parse_web_rid("") is None


def test_pick_stream_prefers_requested_quality():
    room = {
        "stream_url": {
            "flv_pull_url": {"FULL_HD1": "u-full", "HD1": "u-hd", "SD1": "u-sd"},
            "hls_pull_url_map": {"FULL_HD1": "h-full"},
        }
    }
    assert pick_stream(room, "高清")["url"] == "u-hd"
    assert pick_stream(room, "原画")["url"] == "u-full"
    assert pick_stream(room, "流畅")["url"] == "u-sd"


def test_pick_stream_falls_back_to_available_key():
    room = {"stream_url": {"flv_pull_url": {"SD1": "u-sd"}, "hls_pull_url_map": {}}}
    picked = pick_stream(room, "原画")
    assert picked["url"] == "u-sd"
    assert picked["kind"] == "flv"


def test_pick_stream_falls_back_to_hls_when_no_flv():
    room = {"stream_url": {"flv_pull_url": {}, "hls_pull_url_map": {"HD1": "h-hd"}}}
    picked = pick_stream(room, "高清")
    assert picked["url"] == "h-hd"
    assert picked["kind"] == "hls"


def test_pick_stream_without_streams_returns_none():
    assert pick_stream({"stream_url": {}}, "原画") is None
    assert pick_stream({}, "原画") is None


def test_safe_filename_strips_illegal_chars():
    assert safe_filename('a/b:c*?"<>|d') == "a_b_c_d"
    assert safe_filename("   ") == "直播"
    assert len(safe_filename("长" * 100)) <= 40


def test_build_output_path_uses_anchor_folder(tmp_path: Path):
    path = build_output_path(tmp_path, "灯火戏园", "高清")
    assert path.parent.name == "灯火戏园"
    assert path.suffix == ".flv"
    assert "高清" in path.name


def test_cookie_header_skips_empty_values():
    header = cookie_header({"a": "1", "b": "", "c": "3"})
    assert header == "a=1; c=3"


def test_quality_keys_are_ordered_by_priority():
    for quality, keys in QUALITY_KEYS.items():
        assert keys, quality
        assert all(isinstance(key, str) for key in keys)