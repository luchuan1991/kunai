"""跨编码的健壮文本读取。"""
from __future__ import annotations

from pathlib import Path

# utf-8 优先，gbk 兼容 Windows 中文环境，latin-1 作为最后兜底（不会抛错，可能乱码）
DEFAULT_ENCODINGS = ("utf-8", "gbk", "latin-1")


def read_text_robust(path: Path, encodings=DEFAULT_ENCODINGS) -> str | None:
    """依次尝试多种编码读取文本；全部失败（或 IO 错误）返回 None。"""
    for enc in encodings:
        try:
            return Path(path).read_text(encoding=enc)
        except (UnicodeDecodeError, UnicodeError):
            continue
        except OSError:
            return None
    return None
