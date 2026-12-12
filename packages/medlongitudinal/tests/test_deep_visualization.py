"""R9（多期时序 DL）/ R10（可视化）/ R12（多任务头）单测（CPU 冒烟）。"""

from __future__ import annotations

import subprocess
import sys

import numpy as np
import pytest

import medlongitudinal as ml

from _simdata import make_delta_data, make_longitudinal_cohort

torch = pytest.importorskip("torch")


# ============================================================================
# R9 多期时序 DL（CPU 冒烟）
# ============================================================================


@pytest.mark.parametrize("arch", ["lstm", "gru", "tcn", "transformer"])
def test_build_temporal_model_forward_backward(arch):
    model = ml.build_temporal_model(arch=arch, input_dim=10, task="regression")
    assert isinstance(model, torch.nn.Module)
    x = torch.randn(4, 8, 10)
    out = model(x)
    assert out.shape == (4, 1)
    out.sum().backward()


def test_build_temporal_model_tasks():
    cls_model = ml.build_temporal_model(arch="lstm", input_dim=10, num_classes=2,
                                        task="classification")
    assert cls_model(torch.randn(4, 8, 10)).shape == (4, 2)

    surv_model = ml.build_temporal_model(arch="lstm", input_dim=10, task="survival")
    assert surv_model(torch.randn(4, 8, 10)).shape == (4, 1)


def test_build_temporal_model_invalid():
    with pytest.raises(ValueError):
        ml.build_temporal_model(arch="bad", input_dim=10)
    with pytest.raises(ValueError):
        ml.build_temporal_model(arch="lstm", input_dim=None)
    with pytest.raises(ValueError):
        ml.build_temporal_model(arch="lstm", input_dim=10, task="bad")


def test_train_and_predict_temporal():
    model = ml.build_temporal_model(arch="gru", input_dim=4, hidden_dim=16, task="regression")
    x = np.random.default_rng(0).normal(0, 1, size=(8, 5, 4)).astype(np.float32)
    y = np.random.default_rng(1).normal(0, 1, size=(8, 1)).astype(np.float32)
    loader = [(torch.tensor(x), torch.tensor(y))]
    hist = ml.train_temporal_model(model, loader, epochs=2, lr=1e-3)
    assert "history" in hist and "best_loss" in hist
    assert len(hist["history"]["train_loss"]) == 2
    pred = ml.predict_temporal(hist["model"], x)
    assert pred.shape == (8, 1)


def test_torch_missing_friendly_error():
    """模拟 torch 缺失：_get_torch 抛友好错误「medlongitudinal[torch]」。"""
    code = (
        "import builtins\n"
        "_orig = builtins.__import__\n"
        "def _fake(name, *a, **k):\n"
        "    if name == 'torch':\n"
        "        raise ImportError('blocked')\n"
        "    return _orig(name, *a, **k)\n"
        "builtins.__import__ = _fake\n"
        "import medlongitudinal.deep_temporal as dt\n"
        "try:\n"
        "    dt._get_torch()\n"
        "    print('NO_ERROR')\n"
        "except ImportError as e:\n"
        "    print('OK' if 'medlongitudinal[torch]' in str(e) else 'FAIL')\n"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert "OK" in out.stdout


# ============================================================================
# R12 多任务头
# ============================================================================


def test_build_multitask_model():
    model = ml.build_multitask_model(arch="lstm", input_dim=10, num_classes=2)
    assert isinstance(model, torch.nn.Module)
    cls_logits, surv, traj = model(torch.randn(4, 8, 10))
    assert cls_logits.shape == (4, 2)
    assert surv.shape == (4, 1)
    assert traj.shape == (4, 1)
    (cls_logits.sum() + surv.sum() + traj.sum()).backward()


# ============================================================================
# R10 可视化
# ============================================================================


@pytest.fixture(scope="module")
def _agg_backend():
    import matplotlib

    matplotlib.use("Agg")


def test_plot_functions_return_axes(_agg_backend):
    from matplotlib.axes import Axes

    ax1 = ml.plot_trajectories(make_delta_data())
    assert isinstance(ax1, Axes)
    ax2 = ml.plot_mean_trend(make_longitudinal_cohort(n_patients=20), group="group", ci=True)
    assert isinstance(ax2, Axes)
    ax3 = ml.plot_delta_distribution(make_delta_data())
    assert isinstance(ax3, Axes)
