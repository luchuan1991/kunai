"""证候「无金标测量」的契约测试。

这一层的价值全在数值正确：一致性指标算错、潜类别参数识别不出来、错分校正方向反了，
都会让后面每一篇基于证候分组的组学论文站不住。而这些问题**不会报错**，
只会安静地给出一个看起来合理的数字。

所以测试分三类：
1. **已知答案**：完美一致 → 1.0；独立随机 → 0 附近；构造的 Kappa 悖论 → κ << AC1。
2. **参数回收**：按已知 Se/Sp 生成数据，模型必须把 Se/Sp 与真实患病率估回来。
3. **边界与拒答**：2 名判读者不可识别、Se+Sp≤1 拒绝校正、列不存在返回 400。
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app import syndrome_latent as sl


def _simulate(n=1500, pi=0.35, se=(0.88, 0.75, 0.92), sp=(0.82, 0.90, 0.70), seed=7):
    """按已知参数生成「患者 × 判读者」标签。真值单独返回，供回收检验。"""
    rng = np.random.default_rng(seed)
    true = (rng.random(n) < pi).astype(int)
    data = {}
    for i, (a, b) in enumerate(zip(se, sp)):
        p = np.where(true == 1, a, 1 - b)
        said = (rng.random(n) < p).astype(int)
        data[f"医师{chr(65 + i)}"] = np.where(said == 1, "有证", "无证")
    return pd.DataFrame(data), true


# ---------------------------------------------------------------------------
# 一、一致性：已知答案与悖论
# ---------------------------------------------------------------------------
def test_perfect_agreement_is_one() -> None:
    df = pd.DataFrame({"A": ["有", "无", "有", "无"] * 10,
                       "B": ["有", "无", "有", "无"] * 10,
                       "C": ["有", "无", "有", "无"] * 10})
    r = sl.agreement(df)
    assert r["observed_agreement"] == 1.0
    assert r["fleiss_kappa"] == 1.0
    assert r["gwet_ac1"] == 1.0
    assert abs(r["krippendorff_alpha"] - 1.0) < 1e-9


def test_independent_labels_are_near_zero() -> None:
    rng = np.random.default_rng(1)
    n = 800
    df = pd.DataFrame({c: rng.choice(["有", "无"], n) for c in ("A", "B", "C")})
    r = sl.agreement(df)
    assert r["fleiss_kappa"] < 0.1, r["fleiss_kappa"]


def test_kappa_paradox_is_detected_and_explained() -> None:
    """九成无证 + 高度一致：κ 被流行度压低，AC1 不会。只报 κ 会得出相反结论。"""
    n = 500
    base = ["无证"] * 475 + ["有证"] * 25      # 优势类别占 95%：悖论出现的典型场景
    rng = np.random.default_rng(2)
    data = {}
    for c in ("A", "B", "C"):
        col = list(base)
        for i in range(n):                      # 8% 随机翻转
            if rng.random() < 0.08:
                col[i] = "有证" if col[i] == "无证" else "无证"
        data[c] = col
    r = sl.agreement(pd.DataFrame(data))
    assert r["observed_agreement"] > 0.78
    assert r["gwet_ac1"] - r["fleiss_kappa"] > 0.30, (r["fleiss_kappa"], r["gwet_ac1"])
    assert any("Kappa 悖论" in x for x in r["notes"])


def test_missing_values_are_allowed() -> None:
    df = pd.DataFrame({"A": ["有", "无", None, "有", "无", "有", "无", "有"],
                       "B": ["有", None, "有", "有", "无", "无", "无", "有"],
                       "C": ["有", "无", "有", None, "无", "有", "无", None]})
    r = sl.agreement(df)
    assert r["n_items"] == 8
    assert 0 <= r["krippendorff_alpha"] <= 1


# ---------------------------------------------------------------------------
# 二、潜类别：无金标下把 Se/Sp 估回来
# ---------------------------------------------------------------------------
def test_latent_recovers_parameters_without_gold_standard() -> None:
    """核心断言：不知道谁对谁错，也能同时估出患病率与每人的 Se/Sp。"""
    df, true = _simulate(n=1500, pi=0.35)
    fit = sl.fit_latent_class(df, 2, positive_class="有证")
    assert abs(fit["positive_share"] - 0.35) < 0.08, fit["positive_share"]
    want_se, want_sp = (0.88, 0.75, 0.92), (0.82, 0.90, 0.70)
    for r, se_t, sp_t in zip(fit["raters"], want_se, want_sp, strict=True):
        assert abs(r["sensitivity"] - se_t) < 0.10, (r["rater"], r["sensitivity"], se_t)
        assert abs(r["specificity"] - sp_t) < 0.10, (r["rater"], r["specificity"], sp_t)
    # 后验应与真值基本一致（不是随机分类）
    posteriors = np.array([p for p in fit["posteriors"]])
    k_pos = fit["class_label"].index("有证")
    pred = posteriors[:, k_pos] > 0.5
    assert (pred == (true == 1)).mean() > 0.80


def test_latent_needs_three_raters() -> None:
    df, _ = _simulate(n=200)
    with pytest.raises(ValueError) as exc:
        sl.fit_latent_class(df[["医师A", "医师B"]], 2)
    assert "3 名判读者" in str(exc.value)


def test_latent_handles_missing_labels() -> None:
    df, _ = _simulate(n=1200, seed=13)
    rng = np.random.default_rng(5)
    df = df.mask(rng.random(df.shape) < 0.10)
    fit = sl.fit_latent_class(df, 2, positive_class="有证")
    assert abs(fit["positive_share"] - 0.35) < 0.10


def test_local_dependence_is_flagged() -> None:
    """两名医师互相抄（或同院同流派）时，条件独立不成立，必须报出来。"""
    df, _ = _simulate(n=1200, seed=21)
    df["医师B"] = df["医师A"]                    # 完全复制 → 极强局部依赖
    fit = sl.fit_latent_class(df, 2, positive_class="有证")
    # 残差检验对「完全复制」有盲区（模型会把 Se/Sp 推到≈1 把依赖解释掉），
    # 所以要靠「几乎完全一致」这条直接判据兜住
    assert any("几乎完全一致" in w for w in fit["warnings"]), fit["warnings"]
    assert any("接近 100%" in w for w in fit["warnings"]), fit["warnings"]


def test_class_labels_come_from_raters_not_from_guessing() -> None:
    """潜类别必须映射回判读者真实使用的词，不能凭空叫「class 1」。"""
    df, _ = _simulate(n=800)
    fit = sl.fit_latent_class(df, 2, positive_class="有证")
    assert set(fit["class_label"]) == {"有证", "无证"}


def test_bic_prefers_fewer_classes_on_two_class_data() -> None:
    df, _ = _simulate(n=800)
    sel = sl.select_n_classes(df, ks=(2, 3))
    assert sel["best_by_bic"] == 2, sel["table"]


# ---------------------------------------------------------------------------
# 三、误分类校正
# ---------------------------------------------------------------------------
def test_attenuation_and_inflation() -> None:
    assert abs(sl.attenuation_factor(0.8, 0.85) - 0.65) < 1e-9
    assert abs(sl.n_inflation(0.8, 0.85) - 1 / 0.65 ** 2) < 1e-6
    with pytest.raises(ValueError):
        sl.attenuation_factor(0.45, 0.50)


def test_correction_moves_estimate_toward_truth() -> None:
    rng = np.random.default_rng(11)
    n, pi, mu1, mu0, se, sp = 4000, 0.35, 3.5, 2.5, 0.80, 0.85
    true = (rng.random(n) < pi).astype(int)
    y = np.where(true == 1, rng.normal(mu1, 1.0, n), rng.normal(mu0, 1.0, n))
    obs = np.where(true == 1, rng.random(n) < se, rng.random(n) >= sp).astype(int)
    r = sl.correct_mean_difference(y, obs, se=se, sp=sp)
    assert r["identified"] is True
    naive, corrected, target = r["naive_diff"], r["corrected_diff"], mu1 - mu0
    assert abs(corrected - target) < abs(naive - target), (naive, corrected, target)
    assert r["attenuation"] < 0.8, r["attenuation"]
    assert r["n_inflation"] > 1.5


def test_correction_refuses_when_label_is_useless() -> None:
    y = list(np.random.default_rng(0).normal(0, 1, 100))
    g = [0] * 50 + [1] * 50
    r = sl.correct_mean_difference(y, g, se=0.5, sp=0.45)
    assert r["identified"] is False
    assert "不可用" in r["reason"]


def test_sensitivity_grid_detects_sign_flip() -> None:
    """若结论方向随 Se/Sp 变化，就不该给出方向性结论——网格负责发现这件事。"""
    rng = np.random.default_rng(4)
    n = 600
    g = rng.integers(0, 2, n)
    y = np.where(g == 1, 1.05, 1.0) + rng.normal(0, 1.0, n)   # 极小真实差异
    grid = sl.sensitivity_grid(y, g, steps=3)
    assert grid["min"] is not None and grid["max"] is not None
    assert grid["sign_stable"] in (True, False)
    if not grid["sign_stable"]:
        assert "方向" in grid["note"]


def test_label_strategies_three_paths() -> None:
    """三种分组策略都要吐出来，并且各自标注偏倚方向。"""
    rng = np.random.default_rng(1)
    p = rng.dirichlet([1, 1], size=300)
    r = sl.label_strategies(p, threshold=0.8, m=4)
    assert r["n"] == 300
    assert sum(r["hard"]["counts"]) == 300
    assert 0 <= r["confident"]["share"] <= 1
    assert len(r["imputations"]["draws"]) == 4
    assert "不能外推" in r["summary"]


def test_label_strategies_validate_input() -> None:
    with pytest.raises(ValueError):
        sl.label_strategies(np.ones((10, 2)))        # 每行和为 2，不是概率
    with pytest.raises(ValueError):
        sl.label_strategies(np.ones((10, 1)))


# ---------------------------------------------------------------------------
# 四、HTTP 层
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def uploaded():
    import csv
    import io

    import app.analysis_service as svc

    df, _ = _simulate(n=600, seed=31)
    rng = np.random.default_rng(9)
    df.insert(0, "pid", [f"P{i:03d}" for i in range(len(df))])
    df["shannon"] = np.where(df["医师A"] == "有证",
                             rng.normal(3.5, 1, len(df)), rng.normal(2.7, 1, len(df)))
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    up = svc.save_upload("syndrome_measure.csv", buf.getvalue().encode())
    return up["file_id"], df


def test_api_latent_endpoint(uploaded) -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    fid, _ = uploaded
    c = TestClient(app)
    r = c.post("/api/syndrome/latent", json={"file_id": fid,
                                            "raters": ["医师A", "医师B", "医师C"],
                                            "positive_class": "有证"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["agreement"]["fleiss_kappa"] is not None
    assert d["latent"]["ok"] is True
    assert d["latent"]["positive_share"] is not None
    assert len(d["posteriors"]) == 600
    assert "Hui" in d["methods_sentence"] or "潜类别" in d["methods_sentence"]
    assert "一致率" in d["methods_sentence"]


def test_api_two_raters_reports_agreement_only(uploaded) -> None:
    """2 名判读者不是错误，是「这一步做不了」——必须 200 且说清原因。"""
    from fastapi.testclient import TestClient

    from app.main import app

    fid, _ = uploaded
    c = TestClient(app)
    r = c.post("/api/syndrome/latent", json={"file_id": fid, "raters": ["医师A", "医师B"]})
    assert r.status_code == 200
    d = r.json()
    assert d["latent"]["ok"] is False
    assert "不可识别" in d["latent"]["reason"]
    assert d["agreement"]["fleiss_kappa"] is not None


def test_api_correct_endpoint(uploaded) -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    fid, _ = uploaded
    c = TestClient(app)
    r = c.post("/api/syndrome/correct", json={"file_id": fid, "y_col": "shannon",
                                             "group_col": "医师A", "se": 0.88, "sp": 0.82,
                                             "positive": "有证", "grid_steps": 2})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["correction"]["identified"] is True
    assert d["correction"]["corrected_diff"] > d["correction"]["naive_diff"]
    assert "样本量" in d["sample_size_note"]
    assert d["sensitivity"]["grid"]


def test_api_validation_errors(uploaded) -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    fid, _ = uploaded
    c = TestClient(app)
    assert c.post("/api/syndrome/latent", json={"file_id": fid,
                                               "raters": ["甲", "乙", "丙"]}).status_code == 400
    assert c.post("/api/syndrome/latent", json={"file_id": fid,
                                               "raters": ["医师A", "医师B", "医师C"],
                                               "positive_class": "不存在"}).status_code == 400
    r = c.post("/api/syndrome/correct", json={"file_id": fid, "y_col": "pid",
                                             "group_col": "医师A", "se": 0.8, "sp": 0.8})
    assert r.status_code == 400 and "数值" in r.json()["detail"]
    assert c.post("/api/syndrome/correct", json={"file_id": fid, "y_col": "shannon",
                                                "group_col": "pid", "se": 0.8,
                                                "sp": 0.8}).status_code == 400  # 分组不唯一


def test_measurement_meta_lists_checklist() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    d = TestClient(app).get("/api/syndrome/measurement-meta").json()
    assert d["ok"] is True
    assert len(d["agreement_metrics"]) >= 3
    assert any("Kappa" in m["caveat"] for m in d["agreement_metrics"])
    assert any("无金标准" in x for x in d["reporting_checklist"])


# ---------------------------------------------------------------------------
# 五、跨中心测量不变性
# ---------------------------------------------------------------------------
def _sim_groups(n_per=400, pi=(0.35, 0.55), se=(0.88, 0.75, 0.92),
                sp=(0.82, 0.90, 0.70), seed=7):
    rng = np.random.default_rng(seed)
    frames, groups = [], []
    for g, p in enumerate(pi):
        t = (rng.random(n_per) < p).astype(int)
        cols = {}
        for i, (a, b) in enumerate(zip(se, sp)):
            pr = np.where(t == 1, a, 1 - b)
            cols[f"医师{chr(65 + i)}"] = np.where((rng.random(n_per) < pr).astype(int) == 1,
                                                 "有证", "无证")
        frames.append(pd.DataFrame(cols))
        groups += [f"中心{g + 1}"] * n_per
    return pd.concat(frames, ignore_index=True), groups


def test_multigroup_requires_two_centers() -> None:
    df, _ = _sim_groups()
    with pytest.raises(ValueError):
        sl.fit_multigroup(df, ["只有一个中心"] * len(df))


def test_multigroup_rejects_tiny_center() -> None:
    df, g = _sim_groups(n_per=10)
    with pytest.raises(ValueError) as exc:
        sl.fit_multigroup(df, g)
    assert "20" in str(exc.value)


def test_invariance_holds_when_only_prevalence_differs() -> None:
    """两中心判读标准相同、患病率不同 → 应判为 metric（可合并，分层报患病率）。"""
    df, g = _sim_groups(pi=(0.35, 0.55))
    r = sl.compare_invariance(df, g, positive_class="有证")
    assert r["report_as"] == "metric", (r["verdict"], r["table"])
    assert "患病率不同" in r["verdict"]
    # 两中心各自患病率应被分别估出来（0.35 / 0.55 附近）——
    # class_share 是按占比降序给的，所以要用 class_label 找到「有证」再取占比
    for pg, want in zip(r["fits"]["metric"]["per_group"], (0.35, 0.55)):
        idx = pg["class_label"].index("有证")
        assert abs(pg["class_share"][idx] - want) < 0.08, (pg["group"], pg["class_share"], pg["class_label"])


def test_invariance_fails_when_one_center_reads_worse() -> None:
    """中心二判读明显更差 → 必须判 configural，并指出差在谁身上。"""
    df, g = _sim_groups(pi=(0.35, 0.35))
    sel = [i for i, x in enumerate(g) if x == "中心2"]
    rng = np.random.default_rng(99)
    for col in ["医师A", "医师B", "医师C"]:
        flip = rng.random(len(sel)) < 0.25
        df.loc[sel, col] = np.where(flip,
                                    np.where(df.loc[sel, col] == "有证", "无证", "有证"),
                                    df.loc[sel, col])
    r = sl.compare_invariance(df, g, positive_class="有证")
    assert r["report_as"] == "configural", (r["verdict"], r["table"])
    assert any("分开报告" in a or "统一 SOP" in a for a in r["advice"])
    assert r["rater_spread"], "应给出跨中心差异最大的判读者"
    assert max(r["rater_spread"][0]["se_spread"], r["rater_spread"][0]["sp_spread"]) > 0.15


def test_invariance_table_shape() -> None:
    df, g = _sim_groups(n_per=250, pi=(0.4, 0.45))
    r = sl.compare_invariance(df, g)
    rows = {x["invariance"]: x for x in r["table"]}
    assert set(rows) == {"configural", "metric", "scalar"}
    assert rows["configural"]["delta_bic_vs_configural"] == 0.0
    # 参数个数：configural 最多，scalar 最少
    assert rows["configural"]["n_params"] > rows["metric"]["n_params"] > rows["scalar"]["n_params"]


# ---------------------------------------------------------------------------
# 六、不指定阳性类的路径（页面上「只看一致性」就是这个分支）
# ---------------------------------------------------------------------------
def test_api_latent_without_positive_class_does_not_crash(uploaded) -> None:
    """不指定阳性类时必须正常返回，且**不报**敏感度/特异度。

    这里曾有一个 500：`_methods_sentence` 对 ``positive_share=None`` 做 ``:.1%``
    格式化直接抛 TypeError。因为当时没有调用方走这条路径（前端还没做），
    直到接页面才暴露——所以这条测试的要害是**把「可选参数」的每个取值都走一遍**。
    """
    from fastapi.testclient import TestClient

    from app.main import app

    fid, _ = uploaded
    c = TestClient(app)
    r = c.post("/api/syndrome/latent", json={
        "file_id": fid, "raters": ["医师A", "医师B", "医师C"], "n_classes": 2})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ok"] is True
    assert d["positive_class"] in (None, "")
    assert d["latent"]["positive_share"] is None
    # 未指定阳性类 → 不报 Se/Sp
    for row in d["latent"]["raters"]:
        assert row.get("sensitivity") is None
    s = d["methods_sentence"]
    assert "未指定阳性类" in s
    assert "一致率" in s and "潜类别" in s
    # 不能出现 0.00% 这种「假装算过」的阳性率
    assert "真实阳性率为" not in s


def test_api_latent_with_positive_class_reports_se_sp(uploaded) -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    fid, _ = uploaded
    c = TestClient(app)
    r = c.post("/api/syndrome/latent", json={
        "file_id": fid, "raters": ["医师A", "医师B", "医师C"],
        "positive_class": "有证", "n_classes": 2})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["latent"]["positive_share"] is not None
    ses = [x["sensitivity"] for x in d["latent"]["raters"]]
    assert all(isinstance(v, float) for v in ses)
    assert "真实阳性率为" in d["methods_sentence"]
    assert "敏感度" in d["methods_sentence"]
