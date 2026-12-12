"""联邦/多卡的一致性：验证"学到的解"而不只是"指标差不多"。

两条硬性质
----------
1. **FedAvg 在 local_epochs=1 时与集中式逐位等价**。客户端用全批量梯度、按样本量
   加权平均，一轮就是合并数据上的一步梯度下降 —— 所以参数必须完全相同。
   这条不成立，说明聚合（加权/偏置平均）写错了。
2. **DDP 与单进程在"同一批样本按 rank 切分 + 梯度求平均"下 MSE 必须相同**。
   差异出现就说明 shard 重叠、种子不一致或没按 world 求平均。

另一个容易误判的点：低维逻辑回归的 **AUC 对参数不敏感**。实测参数偏离集中式解
6.6%（客户端漂移明显）时 AUC 几乎不动，甚至略高 —— 不能用"掉点≈0"宣称联邦无损，
要看参数距离。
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
from kunai_std.fed.run import FedConfig, fed_run  # noqa: E402


def _data(n_per_center: int = 120, shift: float = 0.8, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for c in range(3):
        x1 = rng.normal(0, 1, n_per_center)
        x2 = rng.normal(0, 1, n_per_center)
        logit = 1.2 * x1 + 0.9 * x2 + c * shift - 0.5
        y = (rng.random(n_per_center) < 1 / (1 + np.exp(-logit))).astype(int)
        rows.append(pd.DataFrame({"center": c, "x1": x1 + c * shift, "x2": x2, "y": y}))
    return pd.concat(rows, ignore_index=True)


def _run(df: pd.DataFrame, local_epochs: int, rounds: int = 2):
    tmp = Path(tempfile.mkdtemp())
    csv = tmp / "d.csv"
    df.to_csv(csv, index=False)
    cfg = FedConfig(rounds=rounds, local_epochs=local_epochs, lr=0.08, procs=0, seed=42)
    res = fed_run(str(csv), cfg=cfg, run=RunContext(run_id="t", dir=tmp / "r", name="t"))
    return res


def test_fedavg_equals_centralized_when_one_local_epoch():
    """聚合逻辑的硬证据：参数距离必须是 0（机器精度），不是"差不多"。"""
    res = _run(_data(), local_epochs=1, rounds=4)
    assert res.metrics["与集中式参数距离"] < 1e-12
    assert abs(res.metrics["掉点"]) < 1e-9
    tbl = res.tables["留一中心对照"]
    assert "与集中式参数距离" in tbl.columns
    assert (tbl["与集中式参数距离"] < 1e-12).all()


def test_client_drift_grows_with_local_epochs():
    """局部轮数越多，各客户端跑得越远再平均 —— 参数距离应单调上升。"""
    d1 = _run(_data(), local_epochs=1).metrics["与集中式参数距离"]
    d30 = _run(_data(), local_epochs=30).metrics["与集中式参数距离"]
    assert d1 < 1e-12
    assert d30 > 1e-3, f"local_epochs=30 应出现明显漂移，实测 {d30:.2e}"


def test_auc_is_insensitive_but_warning_fires():
    """AUC 不掉而参数已偏离时，必须告警，避免被解读成"联邦无损"。"""
    res = _run(_data(), local_epochs=30, rounds=8)
    if res.metrics["与集中式参数距离"] > 0.02 and abs(res.metrics["掉点"]) < 0.01:
        assert any("参数已偏离集中式解" in (w or "") for w in res.warnings), res.warnings
    # 无论是否触发，口径说明都必须出现
    assert any("local_epochs=1" in t for t in res.text)


def test_single_process_is_deterministic():
    """计时改造加了预热步，不能因此破坏可复现性。"""
    pytest.importorskip("torch", reason="未安装 torch（dl 组），跳过")
    from kunai_std.dl.distributed import _single

    cfg = {"n": 256, "dim": 8, "seed": 7, "steps": 10, "batch": 32, "lr": 3e-3,
           "device": "cpu"}
    a, b = _single(dict(cfg)), _single(dict(cfg))
    assert a["mse"] == b["mse"]
    assert a["timed_steps"] == 10 - min(3, max(10 // 4, 0))


def test_ddp_matches_single_process():
    """多进程与单进程 MSE 必须一致；只有环境起不来时才跳过。"""
    from kunai_std.dl.distributed import DDPConfig, ddp_check

    cfg = DDPConfig(steps=12, procs=2, batch=16, dim=8, n=192, seed=42, device="cpu")
    try:
        res = ddp_check(cfg=cfg)
    except Exception as exc:                     # 受限环境没有 gloo
        pytest.skip(f"DDP 环境不可用：{type(exc).__name__}: {exc}")
    if "MSE差" not in res.metrics:
        pytest.skip("DDP 未启动（环境限制），已由结果里的 warning 说明")
    assert res.metrics["MSE差"] == 0.0
    assert "单进程每步(ms)" in res.metrics and "2进程每步(ms)" in res.metrics
