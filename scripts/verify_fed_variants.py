"""feddg / grace 两个变体的对照实验：它们宣称的能力是否成立。

数据集
------
* **尺度漂移**：三中心特征量纲差 10 倍（N(0,1) / N(3,4) / N(-2,0.5)），真实关系在 z 尺度。
  这是 feddg 唯一能体现价值的场景 —— 不按中心标准化，学到的系数搬到别的中心就错位。
* **演示数据**：仅位置漂移、量纲一致（g5 默认 demo 的形态）。

三个变体
--------
* fedavg：纯加权平均；
* feddg：按各中心自身统计量标准化（修前是"全局 z-score"，抹不平中心间差异）；
* grace：聚合后再本地个性化（修前在循环里就地混合全局权重，结果依赖遍历顺序）。
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kunai_std.core.config import RunContext        # noqa: E402
from kunai_std.fed.run import FedConfig, fed_run   # noqa: E402


def scale_shifted(n: int = 300, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for c, (mu, sd) in enumerate([(0, 1), (3, 4), (-2, 0.5)]):
        x1 = rng.normal(mu, sd, n)
        x2 = rng.normal(0, 1, n)
        z1 = (x1 - mu) / sd
        y = (rng.random(n) < 1 / (1 + np.exp(-(1.5 * z1 + 0.8 * x2 - 0.3)))).astype(int)
        rows.append(pd.DataFrame({"center": c, "x1": x1, "x2": x2, "y": y}))
    return pd.concat(rows, ignore_index=True)


def location_shift(n: int = 300, shift: float = 0.8, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for c in range(3):
        x1 = rng.normal(0, 1, n)
        x2 = rng.normal(0, 1, n)
        logit = 1.2 * x1 + 0.9 * x2 + c * shift - 0.5
        y = (rng.random(n) < 1 / (1 + np.exp(-logit))).astype(int)
        rows.append(pd.DataFrame({"center": c, "x1": x1 + c * shift, "x2": x2, "y": y}))
    return pd.concat(rows, ignore_index=True)


def run(df: pd.DataFrame, algo: str, rounds: int = 6, le: int = 10) -> dict:
    tmp = Path(tempfile.mkdtemp())
    csv = tmp / "d.csv"
    df.to_csv(csv, index=False)
    cfg = FedConfig(rounds=rounds, local_epochs=le, algo=algo, procs=0, seed=42)
    res = fed_run(str(csv), cfg=cfg, run=RunContext(run_id="x", dir=tmp / "r", name="x"))
    m = res.metrics
    return {
        "算法": algo,
        "集中式AUC": m["平均AUC_集中式"],
        "联邦AUC": m[f"平均AUC_{algo}"],
        "掉点": m["掉点"],
        "与集中式参数距离": m["与集中式参数距离"],
        "本地个性化增益": m.get("本地个性化增益"),
    }


rows = []
for name, df in (("尺度漂移", scale_shifted()), ("位置漂移", location_shift())):
    for algo in ("fedavg", "feddg", "grace"):
        r = run(df, algo)
        r["数据集"] = name
        rows.append(r)
        gain = "" if r["本地个性化增益"] is None else f" | 个性化增益 {r['本地个性化增益']:+.4f}"
        print(f"{name} {algo:7s} 集中式 {r['集中式AUC']:.4f} | 联邦 {r['联邦AUC']:.4f} "
              f"| 掉点 {r['掉点']:+.4f} | 参数距离 {r['与集中式参数距离']:.2e}{gain}")

out = Path("_outputs/联邦变体对照")
out.mkdir(parents=True, exist_ok=True)
df_out = pd.DataFrame(rows)[["数据集", "算法", "集中式AUC", "联邦AUC", "掉点",
                             "与集中式参数距离", "本地个性化增益"]]
df_out.to_csv(out / "三变体对照.csv", index=False, encoding="utf-8-sig")
print(f"\n已写入 {out / '三变体对照.csv'}")
