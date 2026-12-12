# -*- coding: utf-8 -*-
"""
encrypt.security —— 模型持久化（开源实现，用 joblib 替代加密存储）。
"""
import os

import joblib


def dump_zkey(obj, path=None, save_path=None, **kwargs):
    """保存模型/对象到磁盘。兼容原库的 save_path 关键字参数。"""
    target = save_path or path
    if target is None:
        raise ValueError("dump_zkey 需要 path 或 save_path 参数")
    parent = os.path.dirname(target)
    if parent:
        os.makedirs(parent, exist_ok=True)
    joblib.dump(obj, target)
    return target


def load_zkey(path, **kwargs):
    """加载模型/对象。"""
    return joblib.load(path)
