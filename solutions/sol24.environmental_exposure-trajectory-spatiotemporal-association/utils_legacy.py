"""通用工具：结果落盘（JSON）。"""

import json
import os


def save_json(obj, path):
    """把可序列化对象写 JSON（自动建目录）。"""
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, default=str)
    return path
