# -*- coding: utf-8 -*-
"""Manager —— Zkey 交互式引导（开源版为无副作用占位）。

原版 Onekey 中 ``zkey_algo('某任务|某步骤')`` 用于弹出交互式引导/埋点，
开源版一律退化为 no-op（可安全打印忽略），保证 sol 方案源码可原样 import。
"""


def zkey_algo(*args, **kwargs):
    """交互引导占位，直接返回 None。"""
    return None
