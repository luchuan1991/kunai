"""联邦学习的一致性验证：FedAvg 到底学没学到"集中式那个解"。

三个实验
--------
1. **严格等价**：``local_epochs=1`` 时，按样本量加权的全批量梯度平均，一轮就是
   合并数据上的一步梯度下降，所以 FedAvg 与集中式必须**逐位一致**（参数距离≈1e-16）。
   这条是聚合逻辑（加权、偏置平均）的硬证据；不成立就是实现有 bug。
2. **客户端漂移**：``local_epochs`` 越大，各客户端跑得越远再平均，参数距离与掉点
   应随之变大。这是 FedAvg 的固有代价，不是 bug。
3. **分布漂移**：中心间同分布时（shift=0），无论局部轮数多少，掉点都应≈0；
   有漂移时才会出现掉点。用来说明"掉点"确实反映漂移，而不是随机波动。
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kunai_std.core.config import RunContext          # noqa: E402
from kunai_std.fed.run import FedConfig, fed_run     # noqa: E402


def make_data(n_per_center: int = 300, shift: float = 0.8, seed: int = 42) -> pd.DataFrame:
    """与 synth.federated_table 同构，但可控制中心间漂移幅度。"""
    rng = np.random.default_rng(seed)
    rows = []
    for c in range(3):
        x1 = rng.normal(0, 1, n_per_center)
        x2 = rng.normal(0, 1, n_per_center)
        sh = c * shift
        logit = 1.2 * x1 + 0.9 * x2 + sh - 0.5
        y = (rng.random(n_per_center) < 1 / (1 + np.exp(-logit))).astype(int)
        rows.append(pd.DataFrame({"center": c, "x1": x1 + sh, "x2": x2, "y": y}))
    return pd.concat(rows, ignore_index=True)


def run_one(df: pd.DataFrame, local_epochs: int, rounds: int = 8, lr: float = 0.08) -> dict:
    tmp = Path(tempfile.mkdtemp())
    csv = tmp / "fed.csv"
    df.to_csv(csv, index=False)
    cfg = FedConfig(clients=3, rounds=rounds, local_epochs=local_epochs, lr=lr,
                    algo="fedavg", procs=0, seed=42)
    run = RunContext(run_id="fed-check", dir=tmp / "run", name="fed-check")
    res = fed_run(str(csv), cfg=cfg, run=run)
    tbl = res.tables["留一中心对照"]
    return {
        "局部轮数": local_epochs,
        "集中式AUC": float(res.metrics["平均AUC_集中式"]),
        "联邦AUC": float(res.metrics["平均AUC_fedavg"]),
        "掉点": float(res.metrics["掉点"]),
        "参数距离": float(res.metrics["与集中式参数距离"]),
    }


print("=" * 78)
print("实验 1：local_epochs=1 时 FedAvg 与集中式必须等价")
print("=" * 78)
rows1 = []
for rounds in (4, 8):
    r = run_one(make_data(), local_epochs=1, rounds=rounds)
    r["聚合轮数"] = rounds
    rows1.append(r)
    print(f"rounds={rounds:2d}  参数距离={r['参数距离']:.2e}  掉点={r['掉点']:+.4f}  "
          f"AUC 集中式 {r['集中式AUC']:.4f} / 联邦 {r['联邦AUC']:.4f}")

print()
print("=" * 78)
print("实验 2：局部轮数 ↑ → 客户端漂移 ↑（有中心漂移的数据）")
print("=" * 78)
rows2 = []
for le in (1, 5, 15, 60):
    r = run_one(make_data(), local_epochs=le)
    rows2.append(r)
    print(f"local_epochs={le:2d}  参数距离={r['参数距离']:.3e}  掉点={r['掉点']:+.4f}  "
          f"联邦AUC={r['联邦AUC']:.4f}")

print()
print("=" * 78)
print("实验 3：中心间同分布（shift=0）时，掉点应≈0")
print("=" * 78)
rows3 = []
for le in (1, 60):
    r = run_one(make_data(shift=0.0), local_epochs=le)
    rows3.append(r)
    print(f"local_epochs={le:2d}  参数距离={r['参数距离']:.3e}  掉点={r['掉点']:+.4f}  "
          f"联邦AUC={r['联邦AUC']:.4f}")

print()
print("=" * 78)
print("实验 4：掉点指标对这个模型族敏感吗（更小样本 + 更大漂移）")
print("=" * 78)
rows4 = []
for n_per, shift in ((80, 1.5), (60, 2.5)):
    for le in (1, 60):
        r = run_one(make_data(n_per, shift), local_epochs=le)
        r.update({"每中心例数": n_per, "中心漂移": shift})
        rows4.append(r)
        print(f"n/中心={n_per:3d} 漂移={shift} le={le:2d}  参数距离={r['参数距离']:.3e}  "
              f"掉点={r['掉点']:+.4f}  AUC {r['集中式AUC']:.4f}/{r['联邦AUC']:.4f}")

out = Path("_outputs/联邦一致性")
out.mkdir(parents=True, exist_ok=True)
pd.DataFrame(rows1).assign(实验="等价性_局部1轮").to_csv(
    out / "等价性.csv", index=False, encoding="utf-8-sig")
pd.DataFrame(rows2).assign(实验="客户端漂移_有漂移数据").to_csv(
    out / "客户端漂移.csv", index=False, encoding="utf-8-sig")
pd.DataFrame(rows3).assign(实验="同分布_无漂移").to_csv(
    out / "同分布对照.csv", index=False, encoding="utf-8-sig")
pd.DataFrame(rows4).assign(实验="掉点敏感性").to_csv(
    out / "掉点敏感性.csv", index=False, encoding="utf-8-sig")
print(f"\n结果已写入 {out}")
