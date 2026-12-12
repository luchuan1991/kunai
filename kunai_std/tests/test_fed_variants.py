"""feddg / grace 两个变体是否名副其实。

三个可证伪的命题
----------------
1. **feddg 必须抹平中心间差异**。原来的实现用"全体数据的全局 z-score"，而一次仿射变换
   会原样保留各中心的均值/方差差别 —— 实测在尺度漂移数据上留一 AUC 反而从 0.757 降到 0.742。
   改成"按各中心自身统计量"后应明显优于 fedavg。
2. **feddg 的标准化的确是"按中心"**：结果应与手工实现（每中心 z-score 后合并）一致。
3. **grace 的个性化不能改动全局模型**。原实现在循环里就地 ``w = 0.5w + 0.5wl``，
   等于让每个中心依次把全局模型往自己那边拽一半：结果依赖遍历顺序（实测顺序不同，
   最终权重相对差 12.8%）。修后全局模型应与 fedavg 完全相同，个性化收益单独报。
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from kunai_std.core.config import RunContext  # noqa: E402
from kunai_std.fed.run import FedConfig, _client_fit, _sigmoid, fed_run  # noqa: E402
from kunai_std.ml.evaluate import metrics as mt  # noqa: E402

FEATS = ["x1", "x2"]


def _scale_shifted(n=200, seed=7) -> pd.DataFrame:
    """三个中心特征量纲差 10 倍，真实关系在 z 尺度 —— 不按中心标准化就会错位。"""
    rng = np.random.default_rng(seed)
    rows = []
    for c, (mu, sd) in enumerate([(0, 1), (3, 4), (-2, 0.5)]):
        x1 = rng.normal(mu, sd, n)
        x2 = rng.normal(0, 1, n)
        z1 = (x1 - mu) / sd
        y = (rng.random(n) < 1 / (1 + np.exp(-(1.5 * z1 + 0.8 * x2 - 0.3)))).astype(int)
        rows.append(pd.DataFrame({"center": c, "x1": x1, "x2": x2, "y": y}))
    return pd.concat(rows, ignore_index=True)


def _run(df: pd.DataFrame, algo: str, rounds: int = 4, le: int = 8):
    tmp = Path(tempfile.mkdtemp())
    csv = tmp / "d.csv"
    df.to_csv(csv, index=False)
    cfg = FedConfig(rounds=rounds, local_epochs=le, algo=algo, procs=0, seed=42)
    return fed_run(str(csv), cfg=cfg, run=RunContext(run_id="t", dir=tmp / "r", name="t"))


def test_feddg_beats_fedavg_under_scale_shift():
    df = _scale_shifted()
    a = _run(df, "fedavg").metrics["平均AUC_fedavg"]
    g = _run(df, "feddg").metrics["平均AUC_feddg"]
    assert g > a + 0.02, f"feddg 应明显优于 fedavg（实测 {g:.4f} vs {a:.4f}）"


def test_feddg_matches_manual_per_center_standardization():
    """与手工实现（每中心各自 z-score 后合并）一致，证明"按中心"不是口号。"""
    df = _scale_shifted()
    res = _run(df, "feddg", rounds=4, le=8)
    auc = res.metrics["平均AUC_feddg"]

    rng = np.random.default_rng(11)
    manual = []
    for hold in sorted(df["center"].unique()):
        tr = df[df["center"] != hold]
        te = df[df["center"] == hold]
        parts, ys = [], []
        for c in sorted(tr["center"].unique()):
            A = tr.loc[tr["center"] == c, FEATS].to_numpy(float)
            parts.append(pd.DataFrame((A - A.mean(0)) / (A.std(0) + 1e-8),
                                      index=tr.index[tr["center"] == c]))
            ys.append(tr.loc[tr["center"] == c, "y"])
        Xtr = pd.concat(parts).loc[tr.index].to_numpy(float)
        ytr = pd.concat(ys).loc[tr.index].to_numpy(int)
        w, b = _client_fit(Xtr, ytr, np.zeros(2), 0.0, {"epochs": 8 * 4, "lr": 0.08})
        Ate = te[FEATS].to_numpy(float)
        Xte = (Ate - Ate.mean(0)) / (Ate.std(0) + 1e-8)
        manual.append(mt(te["y"].to_numpy(int), _sigmoid(Xte @ w + b))["auc"])
    assert abs(float(np.mean(manual)) - auc) < 0.02, \
        f"与手工按中心标准化不一致：{np.mean(manual):.4f} vs {auc:.4f}"


def test_grace_does_not_modify_global_model():
    """grace 的全局模型必须与 fedavg 完全一致（个性化只发生在本地）。"""
    df = _scale_shifted()
    a = _run(df, "fedavg")
    g = _run(df, "grace")
    assert g.metrics["平均AUC_grace"] == a.metrics["平均AUC_fedavg"]
    assert g.metrics["与集中式参数距离"] == a.metrics["与集中式参数距离"]
    assert "本地个性化增益" in g.metrics


def test_grace_is_order_independent():
    """中心标签反转（0↔2）不应改变留一平均 AUC —— 旧实现顺序敏感（权重差 12.8%）。"""
    df = _scale_shifted()
    swapped = df.copy()
    swapped["center"] = swapped["center"].map({0: 2, 1: 1, 2: 0})
    a = _run(df, "grace").metrics["平均AUC_grace"]
    b = _run(swapped, "grace").metrics["平均AUC_grace"]
    assert abs(a - b) < 1e-9, f"grace 对中心顺序敏感：{a:.6f} vs {b:.6f}"
