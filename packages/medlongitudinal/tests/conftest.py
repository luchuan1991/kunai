"""pytest 共享 fixture（固定 seed=42、共享 DGP）。

用法：测试文件直接 ``from conftest import ...`` 或通过 fixture 注入。
"""

from __future__ import annotations

import os
import sys

import numpy as np
import pytest

# 确保 tests/ 目录在 sys.path 上，便于 ``import _simdata``。
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _simdata  # noqa: E402


@pytest.fixture(scope="session")
def rng():
    """全局随机数发生器（seed=42）。"""
    return np.random.default_rng(42)


@pytest.fixture(scope="session")
def delta_data():
    return _simdata.make_delta_data()


@pytest.fixture(scope="session")
def trajectory_linear():
    return _simdata.make_trajectory_linear()


@pytest.fixture(scope="session")
def trajectory_quad():
    return _simdata.make_trajectory_quad()


@pytest.fixture(scope="session")
def trajectory_noisy():
    return _simdata.make_trajectory_noisy()


@pytest.fixture(scope="session")
def cohort():
    return _simdata.make_longitudinal_cohort()


@pytest.fixture(scope="session")
def tvc_data():
    return _simdata.make_tvc_data()


@pytest.fixture(scope="session")
def fixed_tp_data():
    return _simdata.make_fixed_tp_data()


@pytest.fixture(scope="session")
def joint_data():
    return _simdata.make_joint_data()


@pytest.fixture(scope="session")
def seq_data():
    return _simdata.make_seq_data()
