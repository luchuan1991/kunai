"""三项口径的回归测试：Poisson 的 offset、多分类参照、有序 Logistic。

这三项填错不会报错，只会让数字整体偏移，所以必须有数值断言盯着。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from kunai_std.stats.multinom import multinom  # noqa: E402
from kunai_std.stats.logistic_reg import logistic_regression  # noqa: E402
from kunai_std.stats.poisson import poisson_regression  # noqa: E402


def _count_df(seed=3, n=400):
    rng = np.random.default_rng(seed)
    age = np.clip(rng.normal(58, 12, n), 22, 85)
    treat = rng.choice(["新方案", "标准方案"], n)
    fu = np.clip(rng.normal(12, 2, n), 6, 18)
    lam = 0.6 * np.exp(0.02 * (age - 58) - 0.35 * (treat == "新方案")) * (fu / 12)
    return pd.DataFrame({"次数": rng.poisson(lam), "年龄": age.round(1),
                         "治疗": treat, "随访月数": fu.round(1)})


def test_poisson_offset_uses_log_exposure():
    """offset 必须按 log(暴露量) 进入线性预测子。

    判别方法：加 offset 后截距应下降约 mean(log(随访月数))，而治疗/年龄的 IRR 基本不变
    （它们与随访时间独立）。只把随访时间当普通协变量算不出这个位移。
    """
    df = _count_df()
    a = poisson_regression(df, y="次数", xs=["年龄", "治疗"], family="poisson",
                           categorical=["治疗"])
    b = poisson_regression(df, y="次数", xs=["年龄", "治疗"], offset="随访月数",
                           family="poisson", categorical=["治疗"])

    def _coef(res):
        t = res.tables["coef"]
        inter = float(t.loc[t["变量"] == "(截距)", "β"].iloc[0])
        irr = {r["变量"]: float(r["IRR"]) for _, r in t.iterrows()}
        return inter, irr

    i0, irr0 = _coef(a)
    i1, irr1 = _coef(b)
    expected = float(np.log(df["随访月数"]).mean())
    assert abs((i0 - i1) - expected) < 0.15, "截距位移应约等于 mean(log(随访月数))"
    key = [k for k in irr0 if "标准方案" in k][0]
    assert abs(np.log(irr1[key]) - np.log(irr0[key])) < 0.1, "治疗 IRR 不应因 offset 大变"


def test_multinom_reference_switch_is_consistent():
    """换参照类别后，同一对比的系数方向必须自洽（不是随便换个标签）。"""
    rng = np.random.default_rng(5)
    n = 240
    crp = np.abs(rng.normal(10, 5, n))
    # 用潜在变量 + 噪声生成等级：阈值切分会造成完全分离，β 会炸到无穷
    latent = 1.1 * (crp - 10) / 5 + rng.normal(0, 1.0, n)
    grade = np.where(latent < -0.7, "轻度", np.where(latent < 0.7, "中度", "重度"))
    df = pd.DataFrame({"分级": grade, "CRP": crp, "年龄": rng.normal(58, 10, n)})

    a = multinom(df, y="分级", xs=["CRP", "年龄"])
    b = multinom(df, y="分级", xs=["CRP", "年龄"], reference="重度")
    assert a.metrics["reference"] == "轻度"
    assert b.metrics["reference"] == "重度"

    def _crp_rrr(res, contrast, ref):
        t = res.tables["coef"]
        row = t[(t["对比类别"] == contrast) & (t["参考类别"] == ref) & (t["变量"] == "CRP")]
        return float(row["RRR"].iloc[0])

    # CRP 越高越偏向"重度"：以轻度为参照时 中度 RRR>1；以重度为参照时 中度 RRR<1
    assert _crp_rrr(a, "中度", "轻度") > 1
    assert _crp_rrr(b, "中度", "重度") < 1


def test_ordinal_detects_chinese_level_order():
    """有序 Logistic 要能识别中文等级词表的顺序，不能按字典序排（字典序会把"重度"排第一）。"""
    rng = np.random.default_rng(9)
    n = 200
    x = rng.normal(size=n)
    score = x + rng.normal(0, 0.6, n)
    grade = np.where(score < -0.4, "轻度", np.where(score < 0.4, "中度", "重度"))
    df = pd.DataFrame({"分级": grade, "x": x})
    res = logistic_regression(df, y="分级", candidates=["x"],
                              regression_type="ordinal", stepwise="none")
    assert res.metrics["n_levels"] == 3
    assert res.metrics["level_order"] == ["轻度", "中度", "重度"]
