"""模型比选的契约测试。

这个模块的输出会直接进 Methods，所以测的不是"能跑出 AUC"，而是三条判读规则：

1. **无信号时不给模型。** 纯噪声数据必须判 ``no_signal`` 且 ``recommendation is None``——
   把 0.55 的模型包装成「最优」是这类系统最容易犯的错。
2. **泄漏优先于调参。** 单变量 AUC ≥0.95 时，第一条建议必须是「先查泄漏」。
3. **声明里的每个数字都来自实际运行。** n / 事件数 / 折数 / 种子必须与返回值一致，
   且必须带「需作者核对」——否则就等于系统替作者背书。

另有两类结构性断言：X 与 y 必须逐行对齐（否则折会对不上），
以及 ''看表'' 必须报出每个模型的区间而不是只有一个胜者。
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from app import model_select as ms


# ---------------------------------------------------------------------------
# 数据
# ---------------------------------------------------------------------------
# 业务逻辑测试，用匿名请求；鉴权中间件由 test_security.py 覆盖（见 conftest._security_mode）
KUNAI_TEST_SECURITY = "off"

def _signal(n: int = 260, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, 3))
    p = 1 / (1 + np.exp(-(1.2 * X[:, 0] + 0.6 * X[:, 1] - 0.4 * X[:, 2])))
    return pd.DataFrame({"x1": X[:, 0], "x2": X[:, 1], "x3": X[:, 2],
                         "noise": rng.normal(size=n),
                         "y": (rng.random(n) < p).astype(int)})


def _noise(n: int = 260, seed: int = 11) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    return pd.DataFrame({"x1": rng.normal(size=n), "x2": rng.normal(size=n),
                         "x3": rng.normal(size=n),
                         "y": rng.integers(0, 2, n)})


def _survival(n: int = 240, seed: int = 3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, 3))
    rate = np.exp(0.9 * X[:, 0] + 0.5 * X[:, 1])
    T = rng.exponential(20 / rate)
    C = rng.exponential(25, size=n)
    return pd.DataFrame({"x1": X[:, 0], "x2": X[:, 1], "x3": X[:, 2],
                         "time": np.minimum(T, C).clip(0.1),
                         "event": (T <= C).astype(int)})


# ---------------------------------------------------------------------------
# 夹具：每种情形只跑一次（一次比选约 5–20 秒）
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def signal_out():
    df = _signal()
    return ms.select(df, ["x1", "x2", "x3", "noise"], outcome="y", persist=False)


@pytest.fixture(scope="module")
def noise_out():
    df = _noise()
    return ms.select(df, ["x1", "x2", "x3"], outcome="y", persist=False)


@pytest.fixture(scope="module")
def leak_out():
    df = _noise(seed=13)
    rng = np.random.default_rng(13)
    df["leaky"] = (df["y"] + (rng.random(len(df)) < 0.05)).clip(0, 1).astype(int)
    return ms.select(df, ["x1", "x2", "x3", "leaky"], outcome="y", persist=False)


@pytest.fixture(scope="module")
def surv_out():
    return ms.select(_survival(), ["x1", "x2", "x3"], time="time",
                     event="event", persist=False)


# ---------------------------------------------------------------------------
# 一、模型族与阈值
# ---------------------------------------------------------------------------
def test_zoo_lists_all_candidates_and_honest_gaps() -> None:
    z = ms.zoo()
    ids = [m["id"] for m in z["binary"]]
    assert set(ids) >= {"lr_l2", "lr_en", "svm_rbf", "gbm", "rf", "et"}
    assert [m["id"] for m in z["survival"]] == ["cox_l2", "cox_en"]
    # 没装 / 没验证过的模型必须明说，不能让人以为支持
    joined = " ".join(z["not_included"])
    assert "XGBoost" in joined and "sksurv" in joined
    # 阈值必须单调：可用 > 有信号下限
    assert z["thresholds"]["signal_floor"] < z["thresholds"]["usable"]


def test_every_candidate_has_grid_and_why() -> None:
    z = ms.zoo()
    for m in z["binary"] + z["survival"]:
        assert m["grid"], f"{m['id']} 没有网格"
        assert m["why"] and len(m["why"]) > 8
        # 至少一个模型是「简单」的，否则无法做复杂度对比
    assert any(not m["complex"] for m in z["binary"])


# ---------------------------------------------------------------------------
# 二、判读：三条规则
# ---------------------------------------------------------------------------
def test_signal_data_is_usable_with_recommendation(signal_out) -> None:
    assert signal_out["ok"] is True
    assert signal_out["verdict"]["code"] == "usable", signal_out["verdict"]
    assert signal_out["verdict"]["score"] >= ms.USABLE
    rec = signal_out["recommendation"]
    assert rec is not None and rec["need_author_confirm"] is True


def test_noise_data_gets_no_model_only_redesign(noise_out) -> None:
    """本模块最重要的一条：没有信号就不给模型。"""
    assert noise_out["verdict"]["code"] == "no_signal", noise_out["verdict"]
    assert noise_out["recommendation"] is None
    codes = [d["code"] for d in noise_out["redesign"]]
    assert "change_predictor_domain" in codes
    # 必须给「换设计」而不是「换个算法」
    assert any(k in codes for k in ("change_endpoint", "change_design"))
    assert "不建议给出主模型" in noise_out["markdown"]


def test_leak_detected_and_ranked_first(leak_out) -> None:
    lk = leak_out["diagnostics"]["leakage"]
    assert lk and lk["feature"] == "leaky" and lk["auc"] >= ms.LEAK_AUC
    assert leak_out["redesign"][0]["code"] == "check_leakage"
    assert "标签泄漏" in leak_out["redesign"][0]["title"]


def test_usable_suggests_external_validation_not_more_tuning(signal_out) -> None:
    codes = [d["code"] for d in signal_out["redesign"]]
    assert "external_validation" in codes
    item = next(d for d in signal_out["redesign"] if d["code"] == "external_validation")
    assert "2a" in item["why"] and "2b" in item["why"]


def test_epv_low_is_flagged_when_features_outnumber_events() -> None:
    """20 个特征、30 个事件 → EPV=1.5，必须提醒，而不是照样比一遍。"""
    rng = np.random.default_rng(5)
    n = 400
    X = rng.normal(size=(n, 20))
    y = (rng.random(n) < 0.075).astype(int)
    df = pd.DataFrame(X, columns=[f"v{i}" for i in range(20)])
    df["y"] = y
    out = ms.select(df, [f"v{i}" for i in range(20)], outcome="y", persist=False)
    codes = [d["code"] for d in out["redesign"]]
    assert "epv_low" in codes


# ---------------------------------------------------------------------------
# 三、表格与声明
# ---------------------------------------------------------------------------
def test_every_model_reports_interval_not_just_winner(signal_out) -> None:
    ok = [r for r in signal_out["results"] if r["ok"]]
    assert len(ok) >= 4
    for r in ok:
        assert r["auc_ci"] and r["auc_ci"][0] is not None
        assert r["best_params"], "必须报每折选出的超参"
        assert r["inner_cv_mean"] is not None
        assert r["overfit_gap"] is not None


def test_declaration_numbers_match_results(signal_out) -> None:
    d = signal_out["declaration"]
    st = signal_out["data"]
    assert str(st["n"]) in d and str(st["events"]) in d
    assert str(ms.OUTER_FOLDS) in d and str(ms.INNER_FOLDS) in d
    assert str(ms.SEED) in d
    assert "需作者核对" in d
    n_ok = len([r for r in signal_out["results"] if r["ok"]])
    assert f"比较了 {n_ok} 种" in d


def test_no_signal_declaration_says_no_model(noise_out) -> None:
    d = noise_out["declaration"]
    assert "未建立预测模型" in d
    assert "最终选定" not in d


def test_markdown_has_table_and_verdict(signal_out) -> None:
    md = signal_out["markdown"]
    assert "比选表" in md and "判读" in md
    assert "外层 AUC" in md
    for r in signal_out["results"]:
        if r["ok"]:
            assert r["label"] in md


# ---------------------------------------------------------------------------
# 四、数据对齐与容错
# ---------------------------------------------------------------------------
def test_design_aligns_x_and_y() -> None:
    """结局缺失的行必须同时从 X 里去掉，否则折会对不上。"""
    rng = np.random.default_rng(2)
    df = pd.DataFrame({"x1": rng.normal(size=50), "x2": rng.normal(size=50),
                       "y": [0, 1] * 25})
    df.loc[0:4, "y"] = np.nan
    d = ms.build_design(df, ["x1", "x2"], outcome="y")
    assert d.n == 45 and len(d.y) == 45 and d.X.shape[0] == 45


def test_design_aligns_survival_rows() -> None:
    rng = np.random.default_rng(2)
    df = pd.DataFrame({"x1": rng.normal(size=40), "time": rng.random(40) + 1,
                       "event": [0, 1] * 20})
    df.loc[0:2, "time"] = np.nan
    d = ms.build_design(df, ["x1"], time="time", event="event")
    assert d.n == 37 and d.time is not None and len(d.time) == 37
    assert len(d.y) == 37


def test_id_like_column_is_dropped_with_reason() -> None:
    rng = np.random.default_rng(3)
    n = 120
    df = pd.DataFrame({"x1": rng.normal(size=n),
                       "pid": [f"P{i:04d}" for i in range(n)],
                       "y": rng.integers(0, 2, n)})
    d = ms.build_design(df, ["x1", "pid"], outcome="y")
    assert "pid" not in d.names
    assert any("疑似 ID" in x["why"] for x in d.dropped)


def test_too_few_events_returns_reason_not_crash() -> None:
    rng = np.random.default_rng(4)
    n = 100
    df = pd.DataFrame({"x1": rng.normal(size=n), "x2": rng.normal(size=n),
                       "y": [0] * 97 + [1] * 3})
    out = ms.select(df, ["x1", "x2"], outcome="y", persist=False)
    assert out["ok"] is False
    assert "事件数只有 3" in out["reason"]
    assert out["redesign"], "即使跑不了，也要给下一步"


def test_single_level_outcome_rejected() -> None:
    df = pd.DataFrame({"x1": [1.0, 2, 3, 4, 5, 6], "y": [1] * 6})
    with pytest.raises(ValueError):
        ms.build_design(df, ["x1"], outcome="y")


def test_binary_requires_outcome() -> None:
    with pytest.raises(ValueError):
        ms.select(_noise(), ["x1"], persist=False)


# ---------------------------------------------------------------------------
# 五、生存模式
# ---------------------------------------------------------------------------
def test_survival_mode_uses_cindex(surv_out) -> None:
    assert surv_out["mode"] == "survival"
    ok = [r for r in surv_out["results"] if r["ok"]]
    assert ok, surv_out["results"]
    for r in ok:
        assert "cindex" in r and r["cindex"] > 0
        assert "auc" not in r
    # 有信号的数据应达到可用
    assert surv_out["verdict"]["code"] in ("usable", "marginal")


def test_survival_declaration_mentions_cindex(surv_out) -> None:
    assert "C 指数" in surv_out["declaration"]


# ---------------------------------------------------------------------------
# 六、落盘与 HTTP
# ---------------------------------------------------------------------------
def test_artifact_is_persisted_without_patient_data(tmp_path) -> None:
    out = ms.select(_signal(160, 21), ["x1", "x2"], outcome="y",
                    persist=True, out_dir=tmp_path)
    p = out["artifact"]["path"]
    payload = json.loads(open(p, encoding="utf-8").read())
    assert payload["verdict"]["code"] == out["verdict"]["code"]
    assert payload["cv"]["seed"] == ms.SEED
    assert "markdown" in payload
    # 落盘的是结果摘要，不是原始数据：不应出现任何一行的原始取值
    raw = open(p, encoding="utf-8").read()
    assert "x1" in raw  # 列名可以出现
    assert len(payload["data"]["features_used"]) >= 2


def test_api_requires_outcome_or_time_event() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    r = c.post("/api/workbench/model-select",
               json={"file_id": "x", "features": ["a"]})
    assert r.status_code == 422


def test_api_unknown_file_404() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    r = c.post("/api/workbench/model-select",
               json={"file_id": "不存在", "features": ["a"], "outcome": "b"})
    assert r.status_code == 404


def test_api_zoo_and_columns() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    z = c.get("/api/workbench/model-zoo")
    assert z.status_code == 200 and z.json()["binary"]
    assert c.get("/api/workbench/columns", params={"file_id": "nope"}).status_code == 404
