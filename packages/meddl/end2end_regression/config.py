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
    """Return value for key from config.yaml, falling back to default."""
    return _CFG.get(key, default)

def get_all():
    return dict(_CFG)
