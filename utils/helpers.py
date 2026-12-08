from datetime import datetime
from pathlib import Path
from typing import Union
import shutil


def parse_timestamp(timestamp: Union[int, str], fmt: str = '%Y-%m-%d %H:%M:%S') -> str:
    if isinstance(timestamp, str):
        timestamp = int(timestamp)
    return datetime.fromtimestamp(timestamp).strftime(fmt)


def format_size(bytes_size: int) -> str:
    for unit in ['B', 'KB', 'MB', 'GB']:
        if bytes_size < 1024.0:
            return f"{bytes_size:.2f} {unit}"
        bytes_size /= 1024.0
    return f"{bytes_size:.2f} TB"


def format_duration(seconds: int) -> str:
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def free_space_mb(path: Union[str, Path]) -> float:
    """目标磁盘剩余空间（MB）。路径不存在时向上找最近的已存在目录。"""
    p = Path(path).expanduser()
    while True:
        try:
            usage = shutil.disk_usage(str(p))
            return usage.free / (1024 * 1024)
        except FileNotFoundError:
            if p.parent == p:
                return float("inf")
            p = p.parent
        except OSError:
            return float("inf")
