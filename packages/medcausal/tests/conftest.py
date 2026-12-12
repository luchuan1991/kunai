"""pytest 全局 fixture：固定种子、共享 DGP。"""

from __future__ import annotations

import numpy as np
import pytest

from _simdata import (
    make_dgp1,
    make_dgp2,
    make_dgp3,
    make_dgp4,
    make_dgp5,
    make_dgp6,
    make_dgp7,
)


@pytest.fixture(scope="session")
def rng():
    """会话级随机数生成器（固定种子 42）。"""
    return np.random.default_rng(42)


@pytest.fixture(scope="session")
def dgp1():
    """DGP-1：线性同方差，ATE 真值 2.0。"""
    return make_dgp1()


@pytest.fixture(scope="session")
def dgp2():
    """DGP-2：PSM/IPTW 混杂，ATE 真值 1.0。"""
    return make_dgp2()


@pytest.fixture(scope="session")
def dgp3():
    """DGP-3：因果中介。"""
    return make_dgp3()


@pytest.fixture(scope="session")
def dgp4():
    """DGP-4：孟德尔随机化。"""
    return make_dgp4()


@pytest.fixture(scope="session")
def dgp5():
    """DGP-5：时变混杂 MSM。"""
    return make_dgp5()


@pytest.fixture(scope="session")
def dgp6():
    """DGP-6：交错 DiD。"""
    return make_dgp6()


@pytest.fixture(scope="session")
def dgp7():
    """DGP-7：CATE 异质性。"""
    return make_dgp7()
