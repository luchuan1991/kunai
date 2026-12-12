# -*- coding: utf-8 -*-
"""
ugly —— 杂项工具。
"""
import numpy as np
import pandas as pd


def drop_error(df, **kwargs):
    """丢弃包含 error 信息的行/列（占位实现，直接返回副本）。"""
    return pd.DataFrame(df).copy()
