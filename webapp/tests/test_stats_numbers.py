"""数值守门：平台算出来的数，必须与权威实现一致。

这层守的是"改统计代码把口径改坏了"——参数绑定、权重、时间列、偏移量这类改动
不会让任务失败，只会让数字悄悄变样。``audit_stats_caps.py`` 管"能不能跑"，
本测试管"算得对不对"。

做法：跑 ``scripts/verify_stats_numbers.py``（15 个方法 / 31 项指标，与
scipy、statsmodels、scikit-learn、lifelines 独立重算比对），只要有任一项
超出容差就失败。

跳过条件
--------
* 示例数据不存在（裸仓库、只装了部分包）；
* 环境变量 ``KUNAI_SKIP_NUMBER_CHECK=1``（比如 CI 机上没有 R，且不想等 90 秒）。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

WEBAPP = Path(__file__).resolve().parents[1]
REPO = WEBAPP.parent
SCRIPT = WEBAPP / "scripts" / "verify_stats_numbers.py"
CSV = WEBAPP / "var" / "stats_numbers_check.csv"


@pytest.mark.parametrize("column", ["高血压史", "中心"])
def test_numeric_subgroup_interaction(column, monkeypatch):
    import statsmodels.formula.api as smf
    from scipy.stats import chi2

    monkeypatch.syspath_prepend(str(REPO))
    from kunai_std.stats.subgroup import _interaction_p

    df = pd.read_csv(REPO / "data/stats/临床统计示例队列.csv")
    df = df[["事件", "组别", column]].dropna()
    df.columns = ["outcome", "exposure", "subgroup"]
    base = smf.logit("outcome ~ C(exposure) + C(subgroup)", df).fit(disp=False)
    full = smf.logit("outcome ~ C(exposure) * C(subgroup)", df).fit(disp=False)
    p, dof, n = _interaction_p(df, "outcome", "exposure", "subgroup", [], "logistic", None, None)
    assert n == full.nobs
    assert dof == full.df_model - base.df_model
    assert p == pytest.approx(chi2.sf(2 * (full.llf - base.llf), dof), abs=1e-6)


def test_training_screen_uses_complete_case_event_count():
    import sys

    sys.path.insert(0, str(REPO))
    from kunai_std.stats.predflow import train_screen

    df = pd.read_csv(REPO / "data/stats/临床统计示例队列.csv")
    result = train_screen(df, "事件", ["年龄", "BMI", "C反应蛋白", "性别", "用药", "肿瘤分期"],
                          p_enter=0.1, stepwise="none", plot=False, r_code=False)
    complete = df[["事件", "年龄", "BMI", "C反应蛋白", "性别", "用药", "肿瘤分期"]].dropna()
    expected = int(pd.to_numeric(complete["事件"]).sum())
    assert result.metrics["n"] == len(complete) == 304
    assert result.metrics["events"] == expected == 113
    assert result.metrics["epv"] == round(expected / len(result.metrics["entered"]), 1)


def test_threshold_bootstrap_reuses_reported_candidate_grid():
    source = (REPO / "kunai_std/stats/threshold.py").read_text(encoding="utf-8")
    assert "for th in cand:" in source
    assert "coarse = np.linspace" not in source


def test_missing_report_does_not_claim_to_identify_mar_or_mnar(monkeypatch):
    monkeypatch.syspath_prepend(str(REPO))
    from kunai_std.stats.missing import missing_report

    frame = pd.DataFrame({
        "value": [1, 2, 3, 4, 5, 6, None, None, None, None, None, None],
        "group": [0] * 6 + [1] * 6,
    })
    result = missing_report(frame, cols=["value", "group"], plot=False)
    warning = " ".join(result.warnings)
    assert "不能区分 MAR 与 MNAR" in warning
    assert "提示非完全随机缺失（MAR/MNAR）" not in warning


def test_imputation_comparison_does_not_equate_p_value_change_with_bias():
    source = (REPO / "kunai_std/stats/missing.py").read_text(encoding="utf-8")
    assert "显著性变化本身不能证明偏倚" in source
    assert "这正是完整病例分析的偏倚" not in source


def test_platform_numbers_match_authoritative_implementations():
    if not (REPO / "data" / "stats" / "临床统计示例队列.csv").exists():
        pytest.skip("示例数据缺失，跳过数值核对")
    if os.getenv("KUNAI_SKIP_NUMBER_CHECK"):
        pytest.skip("按 KUNAI_SKIP_NUMBER_CHECK 跳过")

    proc = subprocess.run([sys.executable, str(SCRIPT)], cwd=str(WEBAPP),
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    tail = ((proc.stdout or "")[-3000:] + "\n" + (proc.stderr or "")[-1500:]).strip()
    assert proc.returncode == 0, f"数值核对未通过：\n{tail}"

    df = pd.read_csv(CSV, encoding="utf-8-sig")
    assert len(df) >= 20, f"核对项太少（{len(df)}），脚本可能没跑完：\n{tail}"
    bad = df[df["结论"].isin(["不一致", "缺值", "异常", "未达均衡"])]
    assert bad.empty, "以下指标与权威实现不一致：\n" + bad.to_string(index=False)
