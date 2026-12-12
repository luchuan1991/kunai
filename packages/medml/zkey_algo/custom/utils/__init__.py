# -*- coding: utf-8 -*-
"""
zkey_algo.custom.utils —— 公共工具（开源实现）。

作为包存在，同时提供模块级函数 print_join_info / map2numerical / key2，
以及子模块 hooks / key2。
"""
import numpy as np
import pandas as pd

from .key2 import key2histogram, key2tfidf


def print_join_info(left, right, key='ID', name_left='left', name_right='right'):
    """打印两个 DataFrame 按 key 内连接前后的样本数（用于核对 join 损失）。"""
    if key not in left.columns or key not in right.columns:
        print(f"[print_join_info] key '{key}' 不存在，跳过统计")
        return
    n_left = left.shape[0]
    n_right = right.shape[0]
    n_inner = len(set(left[key]).intersection(set(right[key])))
    print(f"[join] {name_left}={n_left}, {name_right}={n_right}, "
          f"inner(按 {key})={n_inner}")
    return n_inner


def map2numerical(data, mapping_columns=None):
    """把类别型列映射为数值列，返回 (data, mapping)。"""
    data = data.copy()
    mapping = {}
    if mapping_columns is None:
        mapping_columns = [c for c in data.columns if data[c].dtype == object]
    for col in mapping_columns:
        if col not in data.columns:
            continue
        uniq = sorted(pd.unique(data[col].dropna()))
        m = {v: i for i, v in enumerate(uniq)}
        data[col] = data[col].map(m)
        mapping[col] = m
    return data, mapping


def key2(text):
    """文本关键词占位实现（原库为中医关键词抽取）。"""
    if text is None:
        return []
    if isinstance(text, str):
        return [text]
    return list(text)
