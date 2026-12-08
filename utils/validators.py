import re
from urllib.parse import urlparse
from typing import List, Optional


def validate_url(url: str) -> bool:
    try:
        result = urlparse(url)
        return all([result.scheme, result.netloc])
    except Exception:
        return False


def sanitize_filename(filename: str, max_length: int = 80) -> str:
    # 换行符 → 空格
    filename = filename.replace('\n', ' ').replace('\r', ' ')
    # Windows 非法字符 + #，逗号 → 下划线
    filename = re.sub(r'[<>:"/\\|?*#\x00-\x1f]', '_', filename)
    # 连续空格/下划线 → 单个下划线
    filename = re.sub(r'[\s_]+', '_', filename)
    # 去首尾
    filename = filename.strip('._- ')

    if len(filename) > max_length:
        filename = filename[:max_length].rstrip('._- ')

    return filename or 'untitled'


def extract_urls(text: str) -> List[str]:
    """从任意文本里抽出抖音链接（兼容 App 分享口令、带前后缀文案的多行粘贴）。

    例如 "1.1.00 02/20 xxx 宇宙大爆炸不存在？ https://v.douyin.com/BMJlkyt0LmE/ 复制此链接…"
    返回 ['https://v.douyin.com/BMJlkyt0LmE/']。
    """
    if not text:
        return []

    # 先按空白/换行切成候选，再逐段抽取 http(s) 链接；中文标点与引号视为边界
    candidates = re.findall(r"https?://[^\s\"'<>，。；、）】》]+", text or "")
    urls: List[str] = []
    for raw in candidates:
        url = raw.strip().rstrip(".,;:!?)）]】》\"'")
        if not url:
            continue
        host = urlparse(url).netloc.lower()
        if "douyin.com" not in host and "iesdouyin.com" not in host:
            continue
        if url not in urls:
            urls.append(url)
    return urls


def parse_url_type(url: str) -> Optional[str]:
    if 'v.douyin.com' in url:
        return 'video'

    path = urlparse(url).path

    if '/video/' in path:
        return 'video'
    if '/user/' in path:
        return 'user'
    if '/note/' in path or '/gallery/' in path:
        return 'gallery'
    if '/collection/' in path or '/mix/' in path:
        return 'collection'
    if '/music/' in path:
        return 'music'
    return None
