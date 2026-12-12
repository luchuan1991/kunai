"""因果效应估计引擎的口径测试（不经过 HTTP）。

盯四件事：
1) 示例数据里真实 ATE=2.0，调整后的估计要回到 2 附近（未调整的应当明显偏高）；
2) 加权后平衡要达标（|SMD| < 0.1）——这是 IPW 有没有真的在起作用的最直接证据；
3) 输入校验要挡住「只有一个取值」「样本太少」「列不存在」；
4) 二分类结局走 risk difference 口径，不能悄悄算成 log-odds。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import causal_effect as ce  # noqa: E402


def _run_demo(**kw):
    body = {"demo": True, "treat": "treat", "outcome": "y",
            "covars": ["age", "egfr", "bmi"], "boot": 60, "seed": 42}
    body.update(kw)
    return ce.run(body)


def test_adjusted_estimates_recover_truth():
    r = _run_demo()
    est = {x["key"]: x["est"] for x in r["rows"] if x["est"] is not None}
    assert r["truth"] == 2.0
    for k in ("reg", "ipw", "aipw", "psm"):
        assert abs(est[k] - 2.0) < 0.45, (k, est[k])
    # 未调整的必须明显偏高，否则演示不到混杂
    assert est["naive"] - 2.0 > 0.6


def test_balance_after_weighting():
    r = _run_demo()
    worst = max(abs(b["smd_after"]) for b in r["balance"])
    assert worst < 0.1, worst
    # 加权前至少有一个协变量是明显不平衡的（否则数据本身就没混杂）
    assert max(abs(b["smd_before"]) for b in r["balance"]) > 0.2


def test_ci_brackets_estimate():
    r = _run_demo(boot=80)
    for x in r["rows"]:
        if x["est"] is None or x["lo"] is None:
            continue
        assert x["lo"] <= x["est"] + 1e-6, x
        assert x["hi"] >= x["est"] - 1e-6, x


def test_evalue_positive_and_monotone():
    lo = ce.evalue(0.5, 3.0)["evalue"]
    hi = ce.evalue(2.0, 3.0)["evalue"]
    assert 1.0 <= lo < hi


def test_binary_outcome_uses_risk_difference():
    d = ce.demo(n=800, seed=3)
    rows = [ln.split(",") for ln in d["csv"].splitlines()]
    head = rows[0] + ["ybin"]
    out = [head]
    for r in rows[1:]:
        yv = float(r[5])
        out.append(r + [str(int(yv > 2.0))])
    csv = "\n".join(",".join(x) for x in out)
    res = ce.run({"csv": csv, "treat": "treat", "outcome": "ybin",
                  "covars": ["age", "egfr", "bmi"], "boot": 40})
    assert res["outcome_binary"] is True
    aipw = next(x for x in res["rows"] if x["key"] == "aipw")
    assert -1.0 < aipw["est"] < 1.0, aipw["est"]     # 风险差，不是 log-odds


def test_rejects_degenerate_inputs():
    d = ce.demo(n=200)
    rows = [ln.split(",") for ln in d["csv"].splitlines()]
    one_group = "\n".join(",".join([r[0], r[1], r[2], r[3], "0", r[5]]) for r in [rows[0]] + rows[1:])
    with pytest.raises(ValueError):
        ce.run({"csv": one_group, "treat": "treat", "outcome": "y", "covars": ["age"]})
    with pytest.raises(ValueError):
        ce.run({"csv": d["csv"], "treat": "nope", "outcome": "y", "covars": []})
    with pytest.raises(ValueError):
        ce.run({"csv": "a,b\n1,2\n", "treat": "a", "outcome": "b", "covars": []})


def test_parse_table_drops_constant_and_text_columns():
    csv = "id,age,const,txt,y\n" + "\n".join(
        f"S{i},{60 + i % 5},1,abc,{i % 3}" for i in range(20))
    t = ce.parse_table(csv)
    assert "const" not in t["names"] and "txt" not in t["names"]
    assert "age" in t["names"] and t["n"] == 20
