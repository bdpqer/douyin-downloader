"""分享文案链接抽取 + 浏览器三态配置的单测（不触网）。"""

from core.browser_api import BrowserApiSession
from utils.validators import extract_urls


SHARE_TEXT = (
    "1.1.00 02/20 L@J.iC CUl:/ :2pm 宇宙大爆炸不存在？不起眼的数据差异可能说明黑洞和宇宙的关系！ "
    "https://v.douyin.com/BMJlkyt0LmE/ 复制此链接，打开Dou音搜索，直接观看视频！"
)


def test_extract_urls_from_share_text():
    assert extract_urls(SHARE_TEXT) == ["https://v.douyin.com/BMJlkyt0LmE/"]


def test_extract_urls_multiple_lines_and_punctuation():
    text = "看这个 https://www.douyin.com/video/7708667207399607593，还有 https://v.douyin.com/eJ17zhw7hi4/"
    assert extract_urls(text) == [
        "https://www.douyin.com/video/7708667207399607593",
        "https://v.douyin.com/eJ17zhw7hi4/",
    ]


def test_extract_urls_ignores_non_douyin_links():
    assert extract_urls("https://example.com/a") == []


def test_extract_urls_empty_input():
    assert extract_urls("") == []
    assert extract_urls("   ") == []


def test_headless_auto_starts_silent_with_fallback():
    session = BrowserApiSession(headless="auto")
    assert session.headless is True
    assert session.auto_visible_fallback is True


def test_headless_true_and_false_keep_strict_semantics():
    strict = BrowserApiSession(headless=True)
    assert strict.headless is True
    assert strict.auto_visible_fallback is False

    visible = BrowserApiSession(headless=False)
    assert visible.headless is False
    assert visible.auto_visible_fallback is False

    visible_str = BrowserApiSession(headless="visible")
    assert visible_str.headless is False