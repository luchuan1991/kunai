"""动态预测模块：防泄漏、时间切分、多定义与联合建模。"""
from __future__ import annotations

import numpy as np
import pandas as pd

import kunai_std as ks
from kunai_std.dynamic import (
    build_patient_visit,
    dynamic_eval,
    joint_model,
    multi_definition,
    temporal_split,
    window_features,
)


def _panel_df(n_pat: int = 80, n_visit: int = 25, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n_pat):
        base = rng.normal(140, 12)
        for v in range(n_visit):
            sbp = base + rng.normal(0, 8)
            ufr = max(1.0, rng.normal(8, 2))
            p = 1 / (1 + np.exp(-(-2.2 + 0.03 * (130 - sbp) + 0.25 * (ufr - 8))))
            rows.append({"pid": f"P{i:03d}", "visit": v, "sbp": sbp, "ufr": ufr,
                         "idh": int(rng.random() < p)})
    df = pd.DataFrame(rows)
    df["idh_def2"] = (df["sbp"] < 120).astype(int)
    return df


def test_window_features_never_use_current_row():
    """第 t 行的窗口特征只能用 t 之前的值，这是动态预测的底线。"""
    df = pd.DataFrame({
        "pid": ["A", "A", "A"],
        "visit": [1, 2, 3],
        "x": [10.0, 1000.0, 20.0],
    })
    out = window_features(df, id="pid", time="visit", features=["x"], window=1,
                          stats=("mean",))
    col = "x_mean1"
    assert np.isnan(out.loc[0, col])          # 首次没有历史
    assert out.loc[1, col] == 10.0            # 第 2 次只能看到第 1 次的 10
    assert out.loc[2, col] == 1000.0          # 第 3 次看到第 2 次
    assert out.loc[1, "x"] == 1000.0          # 当次值仍保留，但不当特征


def test_temporal_split_is_ordered():
    df = _panel_df()
    tr, te = temporal_split(df, "visit", holdout_frac=0.3)
    assert tr["visit"].max() < te["visit"].min()
    assert len(tr) > len(te)


def test_dynamic_eval_runs_and_reports():
    df = _panel_df()
    p = build_patient_visit(df, id="pid", time="visit", outcome="idh",
                            features=["sbp", "ufr"], window=5)
    panel = pd.read_csv(p.metrics["panel_csv"])
    feats = [c for c in panel.columns if c.endswith(("_mean5", "_sd5"))] + ["_visit_index"]
    r = dynamic_eval(panel, y="idh", features=feats, time="visit", id="pid",
                     refit_every=5, plot=False)
    assert "overall" in r.tables
    auc = r.tables["overall"].iloc[0]["验证 AUC"]
    assert 0.4 < float(auc) < 1.0


def test_multi_definition_flags_leakage():
    df = _panel_df()
    p = build_patient_visit(df, id="pid", time="visit", outcome="idh",
                            features=["sbp", "ufr"], window=5, extra=["idh_def2"])
    panel = pd.read_csv(p.metrics["panel_csv"])
    feats = [c for c in panel.columns if c.endswith(("_mean5", "_sd5"))] + ["_visit_index"]
    r = multi_definition(panel, {"主定义": "idh", "定义2": "idh_def2"},
                         features=feats, time="visit", id="pid", primary="主定义")
    assert "definitions" in r.tables
    # 定义2 由 sbp 直接派生，而 sbp 又在特征里 → 应提示疑似泄漏
    assert any("疑似" in w or "派生" in w or "泄漏" in w for w in r.warnings)


def test_joint_model_two_stage():
    rng = np.random.default_rng(3)
    long_rows = []
    for i in range(60):
        pid = f"P{i:03d}"
        slope = rng.normal(0, 0.3)
        for m in range(5):
            long_rows.append({"pid": pid, "month": m,
                              "hb": 110 + slope * m + rng.normal(0, 3)})
    long_df = pd.DataFrame(long_rows)
    surv = pd.DataFrame({"pid": [f"P{i:03d}" for i in range(60)],
                         "time": rng.integers(6, 36, 60),
                         "event": (rng.random(60) < 0.4).astype(int)})
    r = joint_model(long_df, surv, id="pid", time_long="month", marker="hb",
                    time_surv="time", event="event")
    assert "cox" in r.tables
    assert set(r.tables["cox"]["变量"]) == {"平均测量值", "斜率"}
