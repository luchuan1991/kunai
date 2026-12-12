"""
config.py — reads config.yaml from the same directory and exposes get_param().
"""
import os

import yaml

_HERE = os.path.dirname(os.path.abspath(__file__))
_YAML = os.path.join(_HERE, "config.yaml")

def _load():
    if not os.path.exists(_YAML):
        return {}
    with open(_YAML, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}

_CFG = _load()

def get_param(key, default=None):
    """Return value for key from config.yaml, falling back to default.

    返回前统一做历史路径重写：config.yaml 或代码里残留的 E:/kunai 绝对路径
    会被映射到当前仓库根，使整个仓库移动位置后无需逐个改配置。
    """
    value = _CFG.get(key, default)
    return _rewrite_legacy_path(value)


def _rewrite_legacy_path(value):
    """将历史 kunai 绝对路径重写到当前仓库根。找不到路径模块时原样返回。"""
    import sys as _sys
    from pathlib import Path as _Path
    try:
        _root = _Path(__file__).resolve()
        for _p in [_root, *_root.parents]:
            if (_p / "kunai_paths.py").is_file():
                if str(_p) not in _sys.path:
                    _sys.path.insert(0, str(_p))
                break
        from kunai_paths import legacy_to_current
        return legacy_to_current(value)
    except Exception:
        return value

def get_all():
    return dict(_CFG)
