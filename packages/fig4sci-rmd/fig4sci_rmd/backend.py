"""后端偏好：记住用户选的是 Python 还是 R 出图。

原 nature-figure 把偏好存在 ``~/.config/nature-skills/nature-figure.json``，
这里改为 fig4sci 自己的命名空间，并兼容读取旧文件（迁移时不丢偏好）。

配置文件：``FIG4SCI_BACKEND_CONFIG`` > ``~/.config/fig4sci/backend.json``
内容形如 ``{"backend": "r", "updated": "2026-11-18T16:40:00"}``。
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

VALID_BACKENDS: tuple[str, ...] = ("python", "r")

#: 旧默认值位置（nature-figure 时期），仅用于一次性迁移
LEGACY_CONFIG = Path("~/.config/nature-skills/nature-figure.json").expanduser()


def config_path() -> Path:
    """返回当前配置文件路径。"""
    override = os.getenv("FIG4SCI_BACKEND_CONFIG", "").strip()
    if override:
        return Path(override).expanduser()
    return Path("~/.config/fig4sci/backend.json").expanduser()


def read_backend() -> dict[str, str]:
    """读取偏好；文件缺失、损坏或取值非法时返回空 dict（不抛错）。"""
    for candidate in (config_path(), LEGACY_CONFIG):
        if not candidate.is_file():
            continue
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict):
            backend = str(data.get("backend", "")).strip().lower()
            if backend in VALID_BACKENDS:
                return {"backend": backend, "source": str(candidate)}
    return {}


def write_backend(backend: str) -> Path:
    """写入偏好，返回落盘路径。"""
    value = backend.strip().lower()
    if value not in VALID_BACKENDS:
        raise ValueError(f"backend 只能是 {VALID_BACKENDS}，收到 {backend!r}")
    target = config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {"backend": value, "updated": datetime.now().isoformat(timespec="seconds")}
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target
