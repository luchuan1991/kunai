"""kunai 路径事实源。

仓库内所有新增代码的路径解析都应经过本模块，不要在业务代码里写绝对路径。

优先级：显式环境变量 > 仓库根反推。
仓库根反推：本文件所在目录即仓库根，整个目录移动后自动生效，无需改代码。
"""
from __future__ import annotations

import os
from pathlib import Path

#: 本文件所在目录，约定为仓库根
REPO_ROOT = Path(__file__).resolve().parent

#: 历史遗留的硬编码前缀，出现在旧代码与旧配置中
_LEGACY_MARKERS = ("e:/kunai", "d:/kunai", "c:/kunai")


def repo_root() -> Path:
    """返回仓库根目录。可用 KUNAI_HOME 覆盖，默认取本文件所在目录。"""
    env = os.getenv("KUNAI_HOME", "").strip()
    return Path(env).resolve() if env else REPO_ROOT


def data_dir() -> Path:
    """返回数据根目录。可用 KUNAI_DATA_DIR 覆盖，默认 <root>/data。"""
    env = os.getenv("KUNAI_DATA_DIR", "").strip()
    return Path(env).resolve() if env else repo_root() / "data"


def outputs_dir() -> Path:
    """返回分析产物根目录，默认 <data>/_outputs，与用户原始数据分开存放。"""
    return data_dir() / "_outputs"


def local_root() -> Path:
    """返回不参与网盘同步的大文件根目录。

    可用 KUNAI_LOCAL_DIR 覆盖，默认取仓库根的同级目录 ``_local``
    （仓库在 D:/kunai/BaiduSyncdisk 时即 D:/kunai/_local）。
    影像数据集、预训练权重这类可重新下载的大文件放这里，不进网盘。
    """
    env = os.getenv("KUNAI_LOCAL_DIR", "").strip()
    return Path(env).resolve() if env else repo_root().parent / "_local"


def _first_existing(*candidates: Path) -> Path:
    """返回第一个存在的目录；都不存在时返回第一个，便于报错信息指向默认位置。"""
    for c in candidates:
        if c.is_dir():
            return c
    return candidates[0]


def imaging_dir() -> Path:
    """返回影像数据集目录。

    优先级：KUNAI_IMAGING_DIR > <data>/imaging（存在时）> <local_root>/data/imaging。
    """
    env = os.getenv("KUNAI_IMAGING_DIR", "").strip()
    if env:
        return Path(env).resolve()
    return _first_existing(data_dir() / "imaging", local_root() / "data" / "imaging")


def pretrain_dir() -> Path:
    """返回预训练权重目录（含 MANIFEST.json 与 load_pretrained.py）。

    优先级：KUNAI_PRETRAIN_DIR > <root>/pretrain（存在时）> <local_root>/pretrain。
    """
    env = os.getenv("KUNAI_PRETRAIN_DIR", "").strip()
    if env:
        return Path(env).resolve()
    return _first_existing(repo_root() / "pretrain", local_root() / "pretrain")


def _map_repo_tail(tail: str) -> Path:
    """把仓库相对路径映射到实际位置：data/imaging 与 pretrain 可能已移出仓库。"""
    parts = [p for p in tail.split("/") if p]
    if parts[:2] == ["data", "imaging"]:
        return imaging_dir().joinpath(*parts[2:])
    if parts[:1] == ["pretrain"]:
        return pretrain_dir().joinpath(*parts[1:])
    return repo_root().joinpath(*parts)


def legacy_to_current(value):
    """把历史硬编码的 kunai 绝对路径重写到当前仓库根。

    用于兼容 solutions 中 get_param 的默认值写法，以及包内遗留的
    ``E:/kunai/...`` 字面量。非字符串或非 kunai 路径原样返回。

    例：``E:/kunai/data/clinical/clinical.csv`` -> ``D:\\kunai\\data\\clinical\\clinical.csv``
    """
    if not isinstance(value, str):
        return value
    lowered = value.replace("\\", "/").lower()
    for marker in _LEGACY_MARKERS:
        idx = lowered.find(marker)
        if idx >= 0:
            tail = value.replace("\\", "/")[idx + len(marker):].lstrip("/")
            return str(_map_repo_tail(tail)) if tail else str(repo_root())
    return value


def find_repo_root(start: str | Path | None = None) -> Path | None:
    """从任意位置向上查找仓库根（含 kunai_paths.py 的目录）。

    供深层嵌套的脚本使用，避免依赖固定的 parents[n] 层数。
    """
    cursor = Path(start).resolve() if start else Path(__file__).resolve()
    for parent in [cursor, *cursor.parents]:
        if (parent / "kunai_paths.py").is_file():
            return parent
    return None
