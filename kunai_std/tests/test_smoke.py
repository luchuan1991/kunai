"""冒烟与数值正确性测试（无需 pytest，也能 ``python tests/run_all.py`` 跑）。

分两类
------
* **管线测试**：能不能跑通、产物是否落盘
* **数值测试**：用已知参数的模拟数据，验证估计量是否能还原真值
  （这比"跑通"重要得多——跑通但算错，是最坏的科研 bug）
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

import kunai_std as ks  # noqa: E402

DEMO = ROOT / "kunai_std" / "examples" / "clinical_demo.csv"


def _use_tmp_out() -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="kunai_std_test_"))
    cfg = ks.KuaiConfig(out_dir=tmp)
    ks.reset(cfg)
    return tmp


# ---------------------------------------------------------------------------
# core
# ---------------------------------------------------------------------------
def test_config_and_run():
    _use_tmp_out()
    cfg = ks.load()
    run = cfg.new_run("测试")
    assert run.dir.is_dir()
    assert run.table_path("t1").parent.name == "tables"


def test_read_table_and_phi():
    df = ks.read_table(DEMO)
    assert df.shape[0] == 180 and "分组" in df.columns
    hits = ks.scan_phi(pd.DataFrame({
        "姓名": ["张三"], "手机": ["13812345678"], "备注": ["无"],
    }))
    assert "姓名" in hits and "手机" in hits


# ---------------------------------------------------------------------------
# stats：管线
# ---------------------------------------------------------------------------
def test_table1_shape():
    _use_tmp_out()
    df = ks.read_table(DEMO)
    r = ks.stats.table1(df, by="分组", vars=["年龄", "性别", "CRP"])
    assert r.metrics["n_total"] == 180
    assert "table1" in r.tables and "normality" in r.tables
    assert (r.run.dir / "metrics.json").is_file()


def test_compare_and_corr():
    _use_tmp_out()
    df = ks.read_table(DEMO)
    r1 = ks.stats.compare_groups(df, by="分组", vars=["年龄", "性别", "CRP"])
    assert r1.metrics["n_tested"] == 3
    r2 = ks.stats.corr_matrix(df, cols=["年龄", "CRP", "评分"], heatmap=True)
    assert r2.metrics["n_pairs"] == 3
    assert len(r2.figures) == 1


def test_prediction_metrics():
    _use_tmp_out()
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 300)
    p = np.clip(0.3 + 0.4 * y + rng.normal(0, 0.15, 300), 0.01, 0.99)
    r = ks.stats.prediction_model(y, p, plot=True)
    assert 0.7 < r.metrics["auc"] <= 1.0
    assert len(r.figures) == 3


# ---------------------------------------------------------------------------
# stats：数值正确性（模拟真值能否还原）
# ---------------------------------------------------------------------------
def test_logit_recovers_coefficient():
    rng = np.random.default_rng(7)
    n = 4000
    x1 = rng.normal(0, 1, n)
    x2 = rng.integers(0, 2, n)
    lp = -0.5 + 0.8 * x1 + 0.6 * x2
    y = (rng.random(n) < 1 / (1 + np.exp(-lp))).astype(int)
    df = pd.DataFrame({"x1": x1, "x2": x2, "y": y})
    r = ks.stats.logit(df, y="y", xs=["x1", "x2"])
    coef = dict(zip(r.tables["coef"]["变量"], r.tables["coef"]["β"]))
    assert abs(coef["x1"] - 0.8) < 0.15, coef
    assert abs(coef["x2"] - 0.6) < 0.2, coef


def test_cox_recovers_hazard_ratio():
    rng = np.random.default_rng(11)
    n = 2000
    x = rng.integers(0, 2, n).astype(float)
    beta_true = 1.0  # HR = e^1 ≈ 2.72
    u = rng.random(n)
    t = -np.log(u) / (0.05 * np.exp(beta_true * x))  # 指数生存，风险比已知
    censor = rng.random(n) < 0.15
    t_obs = np.where(censor, rng.random(n) * t, t)
    e = (~censor).astype(int)
    r = ks.stats.survival_analysis(
        pd.DataFrame({"x": x, "t": t_obs, "e": e}), time="t", event="e",
        covariates=["x"], plot=False,
    )
    hr = float(r.tables["cox"]["HR"].iloc[0])
    assert 2.0 < hr < 3.8, hr  # 允许 Breslow 近似与删失带来的偏差


def test_sample_size_known_value():
    _use_tmp_out()
    r = ks.stats.sample_size("proportions", p1=0.30, p2=0.15, power=0.8)
    n = r.metrics["主要结果"]["每组样本量"]
    assert 100 <= n <= 150, n
    r2 = ks.stats.sample_size("survival", hr=0.7)
    assert 200 <= r2.metrics["主要结果"]["所需事件数"] <= 400


def test_reliability_and_meta():
    _use_tmp_out()
    items = pd.read_csv(ROOT / "kunai_std" / "examples" / "items_demo.csv")
    r = ks.stats.reliability(items, items=[c for c in items.columns])
    assert r.metrics["cronbach_alpha"] > 0.7
    df = pd.DataFrame({"study": list("ABCD"), "effect": [1.2, 0.8, 1.5, 0.9],
                       "se": [0.2, 0.25, 0.3, 0.15]})
    r2 = ks.stats.meta_analysis(df, measure="OR")
    assert 0.5 < r2.metrics["pooled"] < 2.0


# ---------------------------------------------------------------------------
# ml
# ---------------------------------------------------------------------------
def test_split_no_leakage():
    _use_tmp_out()
    df = ks.read_table(DEMO)
    parts = ks.ml.split_cohort(df, outcome="结局", test_size=0.3, seed=1)
    total = len(parts["train"]) + len(parts["test"])
    assert total == len(df)
    assert set(parts["train"].index).isdisjoint(set(parts["test"].index))


def test_train_logit_np():
    _use_tmp_out()
    df = ks.read_table(DEMO)
    r = ks.ml.train_classifier(df, outcome="结局",
                               features=["年龄", "性别", "CRP", "评分", "糖尿病"],
                               model="logit_np", cv=3)
    assert r.metrics["test_auc"] > 0.6, r.metrics
    assert "importance" in r.tables


def test_evaluate_binary_keys():
    rng = np.random.default_rng(3)
    y = rng.integers(0, 2, 200)
    p = np.clip(0.4 + 0.3 * y + rng.normal(0, 0.2, 200), 0.01, 0.99)
    m = ks.ml.metrics(y, p)
    for k in ("auc", "sensitivity", "specificity", "ppv", "npv", "brier"):
        assert k in m


# ---------------------------------------------------------------------------
# kg / llm / agent
# ---------------------------------------------------------------------------
def test_kg_build_and_query():
    _use_tmp_out()
    r = ks.kg.build_graph(ROOT / "kunai_std" / "examples" / "triples_demo.csv")
    assert r.metrics["triples"] > 30
    g = ks.kg.Graph.load(r.metrics["graph_path"])
    assert "四君子汤" in g.entities()
    nb = ks.kg.neighbors(g, "四君子汤")
    assert nb.metrics["n"] >= 5
    p = ks.kg.paths(g, "四君子汤", "脾胃气虚证")
    assert p.metrics["n_paths"] >= 1
    cypher = g.to_cypher()
    assert cypher[0].startswith("MERGE")


def test_llm_guard_blocks_public_and_phi():
    v = ks.llm.check_outbound("患者张三 13812345678", "https://api.example.com/v1")
    assert v["ok"] is False
    assert "手机号" in v["phi_types"]
    ok = ks.llm.check_outbound("普通文本", "http://127.0.0.1:8100/v1")
    assert ok["ok"] is True
    assert "***" in ks.llm.redact("13812345678")


def test_rag_keyword_mode():
    _use_tmp_out()
    pipe = ks.llm.RagPipeline(client=None)
    pipe.add_text("四君子汤由人参、白术、茯苓、甘草组成，主治脾胃气虚证。", "demo.md")
    assert pipe.build(use_embeddings=False) == "keyword"
    r = pipe.ask("四君子汤的组成是什么")
    assert r.metrics["mode"] == "keyword"
    assert "人参" in "".join(r.text)


def test_agent_offline_and_tools():
    _use_tmp_out()
    r = ks.agent.run_agent("比较两组差异", dry_run=True)
    assert r.metrics["mode"] == "offline"
    reg = ks.agent.builtin_registry()
    out = reg.call("data_profile", {"data": str(DEMO)})
    assert out["ok"] and "分组" in out["summary"]
    assert "stats_compare" in ks.agent.plan("两组术后并发症有差异吗")["suggested_tools"]


def test_cli_list():
    from kunai_std import cli as cli_mod

    assert cli_mod.main(["list"]) == 0


# ---------------------------------------------------------------------------
# 新增：Zstats 22 项功能（数据准备 / 假设检验 / 因果 / 剂量反应）
# ---------------------------------------------------------------------------
DEMO_TRIAL = ROOT / "kunai_std" / "examples" / "trial_demo.csv"
DEMO_RATES = ROOT / "kunai_std" / "examples" / "rates_demo.csv"


def test_describe_normality_and_three_line():
    _use_tmp_out()
    df = ks.read_table(DEMO)
    r = ks.stats.describe_data(df, vars=["年龄", "CRP", "住院天数"], plot=True,
                               by="分组", n_sim=200)
    assert r.metrics["n_continuous"] == 3
    assert {"normality", "by_group"} <= set(r.tables)
    assert len(r.figures) == 3          # 直方图 / 箱式图 / QQ 各一张
    assert "Lilliefors P" in r.tables["normality"].columns
    judge = dict(zip(r.tables["normality"]["变量"], r.tables["normality"]["判定"]))
    assert judge["年龄"] == "近似正态"
    assert "偏态" in judge["CRP"]

    t = ks.stats.three_line_table(r, table_key="describe", title="表1 数据体检",
                                 note="注：CRP 用中位数（P25–P75）。")
    assert len(t.metrics["files"]) == 3
    assert any(str(p).endswith(".docx") for p in t.metrics["files"])


def test_merge_concat_and_join():
    _use_tmp_out()
    df = ks.read_table(DEMO)
    a, b = df.iloc[:100].copy(), df.iloc[100:].copy()
    b["新增列"] = 1
    r = ks.stats.merge_datasets({"A": a, "B": b})
    assert r.metrics["n_rows_output"] == 180
    assert "新增列" in r.tables["merged"].columns

    r2 = ks.stats.merge_datasets(
        {"基线": df[["患者编号", "年龄"]], "随访": df[["患者编号", "结局"]]},
        on="患者编号", how="left", dedup_on="患者编号",
    )
    assert r2.metrics["n_rows_output"] == 180
    assert r2.metrics["n_duplicates_removed"] == 0


def test_hypothesis_tests_known_difference():
    _use_tmp_out()
    rng = np.random.default_rng(21)
    a = rng.normal(100, 8, 120)
    b = rng.normal(96, 8, 120)
    df = pd.DataFrame({"值": np.r_[a, b], "组": ["A"] * 120 + ["B"] * 120})
    r = ks.stats.hypothesis_test(df, "t2", y="值", group="组")
    row = r.tables["result"].iloc[0]
    assert float(row["均数差"]) > 2.5
    assert float(row["Cohen d"]) > 0.3

    d = pd.DataFrame({"前": a, "后": a + rng.normal(2, 3, 120)})
    r2 = ks.stats.hypothesis_test(d, "paired", before="前", after="后")
    assert float(r2.tables["result"]["差值(前-后)"].iloc[0]) < -1.0

    ct = pd.DataFrame({"暴露": ["有"] * 60 + ["无"] * 60,
                       "结局": ["是"] * 42 + ["否"] * 18 + ["是"] * 18 + ["否"] * 42})
    r3 = ks.stats.hypothesis_test(ct, "chi2", x="暴露", group="结局")
    assert r3.tables["result"]["P值"].iloc[0] != "-"


def test_change_analysis_ancova_direction():
    _use_tmp_out()
    tr = ks.read_table(DEMO_TRIAL)
    r = ks.stats.change_analysis(tr, group="分组", baseline="基线收缩压",
                                 endpoint="终点收缩压", responder=10, better="lower")
    row = r.tables["change"].iloc[0]
    assert float(row["校正后组间差"]) < -5      # 干预组降得更多
    assert float(row["ANCOVA P"].replace("*", "").replace("<", "")) < 0.01
    assert len(r.figures) == 1


def test_adjust_models_and_subgroup():
    _use_tmp_out()
    df = ks.read_table(DEMO)
    r = ks.stats.logistic_adjusted(df, y="结局", exposure="糖尿病",
                                   confounders=["年龄", "性别", "CRP"])
    assert len(r.tables["models"]) == 3
    assert all(abs(v - 1) < 3 for v in r.tables["models"]["效应值"])

    r2 = ks.stats.subgroup_analysis(df, outcome="结局", exposure="糖尿病",
                                    subgroups=["性别", "分期"], family="logistic",
                                    adjust=["年龄"])
    assert len(r2.tables["subgroup"]) >= 4
    assert "交互P" in r2.tables["subgroup"].columns
    # 给了 adjust 时同时输出未校正与校正两套（表 + 森林图）
    assert "subgroup_uni" in r2.tables
    assert len(r2.figures) == 2


def test_rcs_trend_and_threshold_recovery():
    _use_tmp_out()
    rng = np.random.default_rng(33)
    n = 500
    x = rng.uniform(0, 10, n)
    y = 2.0 * np.maximum(x - 5, 0) + rng.normal(0, 1.0, n)
    df = pd.DataFrame({"x": x, "y": y, "组": pd.cut(x, 4, labels=["Q1", "Q2", "Q3", "Q4"]).astype(str)})

    t = ks.stats.threshold_analysis(df, outcome="y", exposure="x", n_boot=0)
    assert 4.0 <= t.metrics["threshold"] <= 6.0, t.metrics

    r = ks.stats.rcs_analysis(df, outcome="y", exposure="x", knots=4, family="linear")
    assert "rcs_curve" in r.tables
    tre = ks.stats.linear_trend(df, outcome="y", exposure="组", family="linear")
    assert float(tre.metrics["p_trend"].replace("<", "")) < 0.01


def test_mediation_recovers_indirect_effect():
    _use_tmp_out()
    rng = np.random.default_rng(44)
    n = 800
    x = rng.normal(0, 1, n)
    m = 0.9 * x + rng.normal(0, 0.6, n)
    y = 0.8 * m + 0.2 * x + rng.normal(0, 0.8, n)
    df = pd.DataFrame({"x": x, "m": m, "y": y})
    r = ks.stats.mediation_analysis(df, exposure="x", mediator="m", outcome="y", n_boot=200)
    acme = r.metrics["acme"]
    assert 0.5 < acme < 0.9, acme                     # 真值 0.72
    assert 0.6 < r.metrics["proportion_mediated"] < 0.9


def test_rate_standardization_equalizes():
    _use_tmp_out()
    rt = ks.read_table(DEMO_RATES)
    r = ks.stats.rate_standardization(rt, cases="死亡数", population="人口数",
                                      strata="年龄组", group="地区")
    t = r.tables["standardized"]
    crude_a, crude_b = float(t.iloc[0]["粗率(/1000)"]), float(t.iloc[1]["粗率(/1000)"])
    std_a, std_b = float(t.iloc[0]["标化率(/1000)"]), float(t.iloc[1]["标化率(/1000)"])
    assert crude_a > crude_b * 1.3            # 粗率差异明显（年龄结构不同）
    assert abs(std_a - std_b) / std_b < 0.10  # 标化后基本一致
    assert "SMR" in t.columns


def test_samplesize_extensions():
    r = ks.stats.sample_size("correlation", r=0.3)
    assert 80 <= r.metrics["主要结果"]["样本量"] <= 100
    r2 = ks.stats.sample_size("case_control", p0=0.2, odds_ratio=2.0)
    assert r2.metrics["主要结果"]["病例组样本量"] > 100
    r3 = ks.stats.sample_size("one_proportion", p=0.2, precision=0.03)
    assert 600 <= r3.metrics["主要结果"]["样本量"] <= 800


def test_batch_compare_ui_options_and_export():
    """对齐 Zstats 界面：正态/偏态/分类显式指定、百分比类型、缺失、位数、P、导出。"""
    import zipfile
    from xml.etree import ElementTree as ET

    _use_tmp_out()
    df = ks.read_table(DEMO)
    df.loc[:8, "CRP"] = np.nan
    df.loc[:3, "分期"] = None

    r = ks.stats.batch_compare(
        df, by="分组", vars=["年龄", "CRP", "住院天数", "性别", "分期"],
        normal=["年龄"], skewed=["CRP", "住院天数"], categorical=["性别", "分期"],
        percent="row", missing="report", digits=2, export=("excel", "word"),
    )
    t = r.tables["batch_compare"]
    assert "缺失" in t.columns
    assert t.loc[t["变量"] == "CRP", "缺失"].iloc[0] == 9
    # 行百分比：同一水平各组之和应为 100%
    female = t[t["变量"].astype(str).str.strip() == "女"].iloc[0]
    row_pct = sum(float(female[c].split("(")[1].split("%")[0]) for c in ("对照", "干预"))
    assert abs(row_pct - 100) < 0.5, row_pct
    assert len(r.metrics["files"]) == 2
    for f in r.metrics["files"]:
        z = zipfile.ZipFile(f)
        inner = "xl/worksheets/sheet1.xml" if f.endswith(".xlsx") else "word/document.xml"
        ET.fromstring(z.read(inner))

    r2 = ks.stats.batch_compare(df, by="分组", vars=["年龄", "性别"], p_value=False)
    assert "P值" not in r2.tables["batch_compare"].columns

    r3 = ks.stats.batch_compare(df, by="分组", vars=["分期"], categorical=["分期"],
                                missing="as_level", percent="total")
    assert any("缺失" in str(v) for v in r3.tables["batch_compare"]["变量"])


def test_scale_efa_cfa_two_factor_recovery():
    """量表分析：反向计分、平行分析定因子数、EFA 简单结构、CFA 拟合与 CR/AVE。"""
    from pathlib import Path

    _use_tmp_out()
    rng = np.random.default_rng(7)
    n = 400
    F = rng.multivariate_normal([0, 0], [[1, .3], [.3, 1]], n)
    L = np.array([[.8, 0], [.75, 0], [.7, 0], [.65, 0],
                  [0, .8], [0, .75], [0, .7], [0, .65]])
    X = F @ L.T + rng.normal(0, np.sqrt(1 - (L**2).sum(1)), (n, 8))
    items = [f"Q{i + 1}" for i in range(8)]
    df = pd.DataFrame(np.clip(np.round(X * 1.2 + 3.5), 1, 5).astype(int), columns=items)
    structure = {"认知": items[:4], "情绪": items[4:]}

    r = ks.stats.scale_analysis(df, items=items, cfa_structure=structure)
    assert r.metrics["n_factors_efa"] == 2
    assert r.metrics["cronbach_alpha"] > 0.7

    load = r.tables["efa_loadings"].set_index("条目")
    fcols = [c for c in load.columns if c.startswith("F")]
    top = {q: load.loc[q, fcols].abs().idxmax() for q in items}
    assert len({top[q] for q in items[:4]}) == 1
    assert len({top[q] for q in items[4:]}) == 1
    assert top[items[0]] != top[items[4]]

    fit = r.tables["cfa_fit"].iloc[0]
    assert float(fit["CFI"]) > 0.95
    assert float(fit["RMSEA"]) < 0.08
    assert (r.tables["cfa_reliability"]["CR"] > 0.7).all()
    assert r.tables["fornell_larcker"]["区分效度"].eq("通过").all()
    assert Path(r.metrics["analysis_code"]).is_file()

    # 反向计分：把 Q4 人为反向后再转回来，α 应回到原水平附近
    flipped = df.copy()
    flipped["Q4"] = 6 - flipped["Q4"]
    r2 = ks.stats.scale_analysis(flipped, items=items, reverse=["Q4"],
                                 cfa_structure=structure)
    assert abs(r2.metrics["cronbach_alpha"] - r.metrics["cronbach_alpha"]) < 0.02
    assert "reverse_scoring" in r2.tables

    # 正交旋转分支
    r3 = ks.stats.scale_analysis(df, items=items, rotation="varimax", plot=False,
                                 export_code=False)
    assert r3.metrics["n_factors_efa"] >= 1


def test_quant_compare_normality_modes_and_report():
    _use_tmp_out()
    df = ks.read_table(DEMO)
    r = ks.stats.quant_compare(df, ["年龄", "CRP", "住院天数"], group="分组",
                               normality="test", export=("excel", "word"))
    dec = dict(zip(r.tables["normality_decision"]["变量"],
                   r.tables["normality_decision"]["判定"]))
    assert dec["年龄"] == "近似正态" and dec["CRP"] == "偏态"
    assert "P(FDR)" in r.tables["batch_compare"].columns
    # 除主表外还会导出方法表、正态性判定与英文描述（界面「4 描述示例」）
    assert "report_en" in r.tables
    assert len(r.metrics["files"]) >= 2

    r2 = ks.stats.quant_compare(df, ["年龄", "评分"], normality="normal",
                                group="分期", report="simple", p_value=False)
    t2 = r2.tables["batch_compare"]
    assert "检验方法" not in t2.columns and "P值" not in t2.columns
    assert (r2.tables["normality_decision"]["判定"] == "按正态处理").all()

    r3 = ks.stats.quant_compare(df, ["CRP"], normality="skewed", missing=False)
    assert "缺失" not in r3.tables["batch_compare"].columns


def test_uni_multivar_selects_true_predictors():
    _use_tmp_out()
    rng = np.random.default_rng(3)
    n = 800
    x1, x2, x3 = (rng.normal(0, 1, n) for _ in range(3))
    y = (rng.random(n) < 1 / (1 + np.exp(-(-1 + 0.9 * x1 + 0.5 * x2)))).astype(int)
    df = pd.DataFrame({"x1": x1, "x2": x2, "x3": x3, "y": y})
    r = ks.stats.uni_multivar(df, "y", ["x1", "x2", "x3"], family="logistic", p_enter=0.1)
    assert set(r.metrics["entered"]) == {"x1", "x2"}
    tbl = r.tables["uni_multivar"].set_index("变量")
    or1 = float(tbl.loc["x1", "多因素OR(95%CI)"].split()[0])
    assert 2.0 < or1 < 3.0, or1          # 真值 e^0.9≈2.46
    assert tbl.loc["x3", "多因素OR(95%CI)"] == "-"


def test_mixed_model_recovers_variance_components():
    _use_tmp_out()
    rng = np.random.default_rng(11)
    g, m = 60, 10
    labels = np.repeat(np.arange(g), m)
    x = rng.normal(0, 1, g * m)
    u = rng.normal(0, 1, g)[labels]
    y = 1.0 + 2.0 * x + u + rng.normal(0, 1, g * m)
    df = pd.DataFrame({"患者": labels, "x": x, "y": y})
    r = ks.stats.mixed_model(df, "y", ["x"], group="患者")
    beta = dict(zip(r.tables["fixed_effects"]["变量"], r.tables["fixed_effects"]["β"]))
    assert abs(float(beta["x"]) - 2.0) < 0.15
    assert 0.35 < r.metrics["icc"] < 0.75
    assert 0.6 < r.metrics["sigma2"] < 1.5
    assert r.metrics["converged"] is True


def test_survey_weighting_recovers_population_mean():
    """加权应纠正面抽样偏倚；设计 SE 应为正、设计效应可计算。"""
    _use_tmp_out()
    rng = np.random.default_rng(5)
    pop = rng.normal(10, 2, 20000)
    prob = np.exp(0.35 * (pop - 10))
    prob = prob / prob.max()
    take = rng.random(pop.size) < prob * 0.25
    y = pop[take][:600]
    w = 1.0 / (prob[take][:600] * 0.25)
    n = len(y)
    df = pd.DataFrame({
        "y": y, "w": w,
        "psu": (np.arange(n) % 20).astype(str),
        "strata": np.where(np.arange(n) % 2 == 0, "A", "B"),
    })
    r = ks.stats.survey_describe(df, ["y"], weight="w", strata="strata", psu="psu")
    row = r.tables["weighted_describe"].iloc[0]
    assert abs(float(row["加权均值"]) - 10) < 0.6
    assert abs(float(row["未加权均值"]) - 10) > abs(float(row["加权均值"]) - 10)
    assert float(row["SE"]) > 0

    x = rng.normal(size=n)
    df2 = df.assign(x=x, y2=1 + 2 * x + rng.normal(0, 1, n))
    r2 = ks.stats.survey_regression(df2, "y2", ["x"], weight="w",
                                    strata="strata", psu="psu", family="linear")
    beta = dict(zip(r2.tables["weighted_model"]["变量"],
                    r2.tables["weighted_model"]["β"]))
    assert abs(float(beta["x"]) - 2) < 0.2


def test_r_bridge_status_and_script_helpers():
    from kunai_std.rbridge import REngineError, r_status
    from kunai_std.stats.r_advanced import _lavaan_model, _prep

    st = r_status()
    assert isinstance(st.available, bool)
    if not st.available:
        try:
            st.require(["lavaan"])
        except REngineError as exc:
            assert "Rscript" in str(exc)
        else:  # pragma: no cover
            raise AssertionError("无 R 时应抛 REngineError")

    df = pd.DataFrame({"年龄": [1, 2], "结局": [0, 1]})
    data, fwd, rev = _prep(df, ["年龄", "结局"])
    assert list(data.columns) == ["V1", "V2"]
    assert fwd["年龄"] == "V1" and rev["V1"] == "年龄"
    model = _lavaan_model({"F1": ["年龄"]}, fwd)
    assert model.strip() == "F1 =~ V1"


def test_citation_texts_and_bibtex():
    import re

    zh = ks.cite_text("zh", "short")
    en = ks.cite_text("en", "short")
    full = ks.cite_text("en", "full", run_id="20260101-test")
    assert "kunai_std v" in zh and "kunai_std v" in en
    assert "20260101-test" in full
    assert re.search(r"kunai_std v\d+\.\d+\.\d+", en)
    bib = ks.bibtex()
    assert bib.startswith("@software{kunai_std")
    assert "version" in bib


def test_result_writes_citation_md():
    import tempfile
    from pathlib import Path

    tmp = Path(tempfile.mkdtemp(prefix="kunai_cite_"))
    ks.reset(ks.KuaiConfig(out_dir=tmp))
    df = ks.read_table(DEMO)
    r = ks.stats.table1(df, by="分组", vars=["年龄", "性别"])
    cite = r.run.dir / "citation.md"
    assert cite.is_file()
    text = cite.read_text(encoding="utf-8")
    assert r.run.run_id in text and "kunai_std" in text
    import json

    payload = json.loads((r.run.dir / "metrics.json").read_text(encoding="utf-8"))
    assert payload["citation"].startswith("Data processing")


def test_one_sided_and_alpha_options():
    _use_tmp_out()
    rng = np.random.default_rng(8)
    x = rng.normal(2, 1, 120)
    two = ks.stats.hypothesis_test(pd.DataFrame({"x": x}), "t1", y="x", mu=0)
    one = ks.stats.hypothesis_test(pd.DataFrame({"x": x}), "t1", y="x", mu=0,
                                   alternative="greater")
    p2 = float(two.tables["result"]["P值"].iloc[0].replace("*", "").replace("<", ""))
    p1 = float(one.tables["result"]["P值"].iloc[0].replace("*", "").replace("<", ""))
    assert abs(p1 - p2 / 2) < 0.01
    assert one.tables["result"]["95%CI上限"].iloc[0] == "∞"

    # 小数位数
    r3 = ks.stats.hypothesis_test(pd.DataFrame({"x": x}), "t1", y="x", mu=0, digits=1)
    assert r3.tables["result"]["均值"].iloc[0] == round(float(np.mean(x)), 1)


def test_noninferiority_margin_and_strata():
    _use_tmp_out()
    rng = np.random.default_rng(9)
    a = rng.normal(104, 8, 120)
    b = rng.normal(100, 8, 120)
    df = pd.DataFrame({"y": np.r_[a, b], "g": ["A"] * 120 + ["B"] * 120,
                       "s": np.tile(["S1", "S2"], 120)})
    r = ks.stats.hypothesis_test(df, "t2", y="y", group="g", margin=6, strata="s")
    row = r.tables["result"].iloc[0]
    assert float(row["非劣效P(单侧)"].replace("*", "").replace("<", "")) < 0.05
    assert "by_stratum" in r.tables
    assert r.metrics["pooled_diff"] > 2


def test_anova_adjust_and_welch():
    _use_tmp_out()
    rng = np.random.default_rng(10)
    df = pd.DataFrame({
        "y": np.r_[rng.normal(10, 1, 60), rng.normal(11, 2, 60), rng.normal(12, 3, 60)],
        "g": ["A"] * 60 + ["B"] * 60 + ["C"] * 60,
    })
    r = ks.stats.hypothesis_test(df, "anova", y="y", group="g", p_adjust="bonferroni")
    post = r.tables["posthoc"]
    assert "校正P" in post.columns
    raw = float(post["P值"].iloc[0].replace("*", "").replace("<", ""))
    adj = float(post["校正P"].iloc[0].replace("*", "").replace("<", ""))
    assert adj >= raw - 1e-9
    rw = ks.stats.hypothesis_test(df, "anova", y="y", group="g", equal_var=False)
    assert "Welch" in rw.tables["result"]["检验"].iloc[0]


def test_rates_ci_and_proportion_tests():
    _use_tmp_out()
    r = ks.stats.one_proportion_ci(successes=15, n=50, method="wilson")
    row = r.tables["proportion_ci"].iloc[0]
    assert abs(float(row["率"]) - 0.3) < 1e-9
    assert 0.18 < float(row["95%CI下限"]) < 0.21
    assert 0.42 < float(row["95%CI上限"]) < 0.45

    df = pd.DataFrame({"g": ["A"] * 100 + ["B"] * 100,
                       "e": [1] * 40 + [0] * 60 + [1] * 20 + [0] * 80})
    t2 = ks.stats.two_proportion_test(df, "g", "e", positive=1)
    row2 = t2.tables["two_proportion"].iloc[0]
    assert abs(float(row2["率差RD"]) - 0.2) < 1e-9
    assert abs(float(row2["RR"]) - 2.0) < 1e-9
    assert abs(float(row2["OR"]) - (40 * 80) / (60 * 20)) < 0.01

    df3 = pd.DataFrame({"g": ["A"] * 60 + ["B"] * 60 + ["C"] * 60,
                        "e": [1, 2, 3] * 60})
    m = ks.stats.multi_proportion_test(df3, "g", "e")
    assert int(m.tables["result"]["自由度"].iloc[0]) == 4


def test_multi_rank_test_kw_and_posthoc():
    """多样本秩和：整体 H 检验 + 两种事后方法 + P 调整只增不减。"""
    _use_tmp_out()
    rng = np.random.default_rng(4)
    n = 60
    df = pd.DataFrame({
        "y": np.r_[rng.normal(10, 1, n), rng.normal(10, 1, n),
                   rng.normal(13, 1, n), rng.normal(16, 1, n)],
        "z": rng.normal(5, 1, n * 4),
        "g": np.repeat(["A", "B", "C", "D"], n),
    })
    r = ks.stats.multi_rank_test(df, ["y", "z"], "g", posthoc_method="dunn",
                                 p_adjust="holm", plots=True)
    res = r.tables["result"].set_index("变量")
    assert float(res.loc["y", "P值"].replace("*", "").replace("<", "")) <= 0.001
    assert res.loc["z", "P值(FDR)"] is not None

    post = r.tables["posthoc"]
    y_post = post[post["变量"] == "y"].set_index(["组1", "组2"])
    assert float(y_post.loc[("A", "B"), "P值"].replace("*", "")) > 0.05
    assert float(y_post.loc[("A", "D"), "P值"].replace("*", "").replace("<", "")) <= 0.001
    # Holm 调整后 P 不小于原始 P
    for _, row in post[post["变量"] == "y"].iterrows():
        raw = float(row["P值"].replace("*", "").replace("<", ""))
        adj = float(row["校正P(Holm)"].replace("*", "").replace("<", ""))
        assert adj >= raw - 1e-9

    r2 = ks.stats.multi_rank_test(df, ["y"], "g", posthoc_method="wilcoxon",
                                  p_adjust="bonferroni", explore=False, plots=False)
    p2 = r2.tables["posthoc"]
    assert "U" in p2.columns and "校正P(Bonferroni)" in p2.columns
    assert "explore_desc" not in r2.tables


def test_rate_ci_methods_and_multilevel():
    """单率：多水平输出、方法差异、计数入口。"""
    _use_tmp_out()
    rng = np.random.default_rng(6)
    df = pd.DataFrame({"stage": rng.choice(["I", "II", "III"], 150, p=[.35, .45, .2]),
                       "sex": rng.choice(["男", "女"], 150)})
    r = ks.stats.one_proportion_ci(df, vars=["stage", "sex"], method="wilson", digits=3)
    t = r.tables["proportion_ci"]
    assert len(t) == 5                      # 3 + 2 个水平
    assert (t.loc[t["变量"] == "stage", "总数"] == 150).all()
    assert abs(t.loc[t["指标"] == "stage=I", "率"].iloc[0] - (df["stage"] == "I").mean()) < 1e-9

    wald = ks.stats.one_proportion_ci(successes=15, n=50, method="wald").tables["proportion_ci"]
    exact = ks.stats.one_proportion_ci(successes=15, n=50, method="exact").tables["proportion_ci"]
    w_low, w_high = float(wald["95%CI下限"].iloc[0]), float(wald["95%CI上限"].iloc[0])
    e_low, e_high = float(exact["95%CI下限"].iloc[0]), float(exact["95%CI上限"].iloc[0])
    assert (e_high - e_low) > (w_high - w_low)   # 精确法区间更宽
    assert 0.17 < e_low < 0.19 and 0.43 < e_high < 0.45


def test_two_proportion_rd_ci_methods():
    """两率：三种率差 CI 方法都应把真实差 0.2 包住，且互不相同。"""
    _use_tmp_out()
    df = pd.DataFrame({"g": ["A"] * 100 + ["B"] * 100,
                       "e": [1] * 40 + [0] * 60 + [1] * 20 + [0] * 80})
    cis = {}
    for m in ("newcombe", "agresti", "wald"):
        r = ks.stats.two_proportion_test(df, "g", "e", positive=1, rd_method=m,
                                        ci_method="wilson")
        row = r.tables["two_proportion"].iloc[0]
        assert abs(float(row["率差RD"]) - 0.2) < 1e-9
        lo, hi = [float(x) for x in row["RD 95%CI"].split("–")]
        assert lo < 0.2 < hi
        cis[m] = (lo, hi)
        assert "expected" in r.tables and "group_rates" in r.tables
    assert len({v for v in cis.values()}) == 3

    r = ks.stats.two_proportion_test(df, "g", "e", positive=1, analysis="fisher")
    assert r.tables["two_proportion"]["检验"].iloc[0] == "Fisher 精确"


def test_multi_proportion_posthoc_and_expected():
    _use_tmp_out()
    df = pd.DataFrame({
        "g": ["A"] * 120 + ["B"] * 120 + ["C"] * 120,
        "e": np.r_[[1] * 60 + [0] * 60, [1] * 40 + [0] * 80, [1] * 25 + [0] * 95],
    })
    r = ks.stats.multi_proportion_test(df, "g", "e", posthoc_method="holm",
                                       ci_method="wilson", export="word")
    assert int(r.tables["result"]["自由度"].iloc[0]) == 2
    assert float(r.tables["result"]["P值"].iloc[0].replace("*", "").replace("<", "")) <= 0.001
    assert r.tables["expected"].shape == (3, 3)
    post = r.tables["posthoc"]
    assert len(post) == 3                    # 3 组 → 3 对
    assert "校正P(holm)" in post.columns
    for _, row in post.iterrows():
        raw = float(row["P值(原始)"].replace("*", "").replace("<", ""))
        adj = float(row["校正P(holm)"].replace("*", "").replace("<", ""))
        assert adj >= raw - 1e-9
    assert r.metrics["n_posthoc_significant"] >= 2


def test_prepost_analysis_multi_group():
    """前后差值：多组时出两两比较；Tukey CI 比 LSD 宽；行列转换生效。"""
    _use_tmp_out()
    rng = np.random.default_rng(7)
    n = 60
    g = np.repeat(["A", "B", "C"], n)
    base = rng.normal(140, 12, n * 3)
    drop = np.where(g == "A", -14, np.where(g == "B", -9, -4))
    df = pd.DataFrame({"组": g, "基线": base, "随访": base + drop + rng.normal(0, 6, n * 3)})

    r = ks.stats.prepost_analysis(df, "基线", "随访", group="组", normality="normal",
                                  posthoc="tukey", digits=2)
    desc = r.tables["desc"]
    assert len(desc) == 3
    assert "组内P" in desc.columns
    post = r.tables["post_delta"]
    assert len(post) == 3                                    # 3 组 3 对
    a_vs_c = post[(post["组1"] == "A") & (post["组2"] == "C")].iloc[0]
    assert float(a_vs_c["P值"].replace("*", "").replace("<", "")) <= 0.001
    assert float(a_vs_c["均数差(95%CI)"].split("（")[0]) < -6   # A 降得更多

    lsd = ks.stats.prepost_analysis(df, "基线", "随访", group="组", normality="normal",
                                    posthoc="lsd", digits=2, plot=False).tables["post_delta"]
    lo_t = a_vs_c["均数差(95%CI)"]
    lo_l = lsd[(lsd["组1"] == "A") & (lsd["组2"] == "C")].iloc[0]["均数差(95%CI)"]
    width = lambda s: abs(float(s.split("（")[1].split("–")[1].rstrip("）")) -
                          float(s.split("（")[1].split("–")[0]))
    assert width(lo_t) > width(lo_l)                         # Tukey 比 LSD 宽

    wide = ks.stats.prepost_analysis(df, "基线", "随访", group="组", transpose="col",
                                     plot=False)
    assert "组别" in wide.tables["desc"].columns
    assert any("基线" in c for c in wide.tables["desc"].columns)
    assert len(wide.figures) == 0


def test_uni_stepwise_and_r_code():
    """逐步回归只留真变量；R 复现代码与数据落盘。"""
    _use_tmp_out()
    rng = np.random.default_rng(12)
    n = 300
    x1, x2, x3 = (rng.normal(0, 1, n) for _ in range(3))
    y = 2.0 * x1 + rng.normal(0, 1.0, n)
    df = pd.DataFrame({"x1": x1, "x2": x2, "x3": x3, "y": y})
    r = ks.stats.uni_multivar(df, "y", ["x1", "x2", "x3"], family="linear",
                              p_enter=None, stepwise="both", digits=2, plot=False)
    tbl = r.tables["uni_multivar"].set_index("变量")
    assert tbl.loc["x1", "纳入多因素"] == "是"
    assert tbl.loc["x2", "纳入多因素"] == ""
    assert abs(float(tbl.loc["x1", "多因素β(95%CI)"].split()[0]) - 2.0) < 0.15
    assert "逐步回归过程" in " ".join(r.text)
    assert r.metrics["r_code"].endswith("analysis.R")
    from pathlib import Path

    code = Path(r.metrics["r_code"]).read_text(encoding="utf-8")
    assert "lm(" in code and "`y`" in code
    assert (Path(r.metrics["r_code"]).parent / f"{r.run.run_id}_data.csv").is_file()

    r2 = ks.stats.uni_multivar(df, "y", ["x1", "x2", "x3"], family="linear",
                              p_enter=None, plot=True, r_code=False)
    assert len(r2.figures) == 2                              # 单因素 + 多因素森林图
    assert "forest_uni_data" in r2.tables


def test_forest_plot_layout_and_sort():
    _use_tmp_out()
    import tempfile
    from pathlib import Path

    tmp = Path(tempfile.mkdtemp(prefix="kunai_forest_"))
    ks.reset(ks.KuaiConfig(out_dir=tmp))
    rows = [{"label": "年龄", "est": 0.31, "lo": 0.12, "hi": 0.50, "p": 0.002},
            {"label": "性别", "est": -0.40, "lo": -1.20, "hi": 0.40, "p": 0.32}]
    fig = ks.stats.forest_plot(rows, unit="β", title="多因素线性回归",
                               sort="asc", fmt="svg", digits=2)
    assert fig is not None
    fig_path = tmp / "f.svg"
    fig.savefig(fig_path, bbox_inches="tight")
    assert fig_path.stat().st_size > 1000

    df = pd.DataFrame({"变量": ["年龄", "性别"], "β(95%CI)": ["0.31 (0.12–0.50)",
                                                          "-0.40 (-1.20–0.40)"],
                       "P": [0.002, 0.32]})
    parsed = ks.stats.forest_from_table(df, "变量")
    assert len(parsed) == 2
    assert abs(parsed.iloc[0]["est"] - 0.31) < 1e-9
    assert abs(parsed.iloc[1]["lo"] + 1.20) < 1e-9


def test_scatter_correlation_options():
    _use_tmp_out()
    df = ks.read_table(DEMO)
    r = ks.stats.scatter_correlation(df, "年龄", "评分", method="pearson")
    row = r.tables["corr_result"].iloc[0]
    from scipy import stats as st

    pair = df[["年龄", "评分"]].dropna()
    expect = st.pearsonr(pair["年龄"], pair["评分"]).statistic
    assert abs(float(row["r/τ"]) - expect) < 0.005
    lo, hi = [float(v) for v in row["95%CI"].split("–")]
    assert lo < expect < hi
    assert len(r.figures) == 1

    r2 = ks.stats.scatter_correlation(df, "CRP", "评分", method="spearman",
                                      compute_r=False, trend=False,
                                      point_color="#123456")
    assert "r/τ" not in r2.tables["corr_result"].columns
    assert r2.metrics == {} or "r" not in r2.metrics

    r3 = ks.stats.scatter_correlation(df, "BMI", "评分", method="kendall")
    assert r3.tables["corr_result"]["95%CI"].iloc[0] == "-"


def test_multi_model_strategy_same_sample_and_stability():
    """多模型策略：所有模型同一完整样本；效应随校正变化；单因素=Model 1。"""
    _use_tmp_out()
    rng = np.random.default_rng(11)
    n = 400
    age = rng.normal(60, 10, n)
    sex = rng.choice(["男", "女"], n)
    bmi = rng.normal(24, 4, n)
    crp = np.exp(rng.normal(1, 0.6, n))
    y = 40 + 0.8 * bmi + 0.3 * (age - 60) + rng.normal(0, 4, n)
    df = pd.DataFrame({"BMI": bmi, "年龄": age, "性别": sex, "CRP": crp, "评分": y})

    r = ks.stats.multi_model_strategy(df, "评分", "BMI",
                                      models=[["年龄", "性别"], ["年龄", "性别", "CRP"]],
                                      digits=3)
    spec = r.tables["model_spec"]
    assert len(spec) == 3
    assert spec["n"].nunique() == 1                       # 同一完整样本
    assert spec["协变量"].iloc[0] == "未校正"

    models = r.tables["models"]
    assert len(models) == 3
    b1 = float(models.iloc[0]["β(95%CI)"].split()[0])
    b3 = float(models.iloc[2]["β(95%CI)"].split()[0])
    assert abs(b1 - 0.8) < 0.15 and abs(b3 - 0.8) < 0.15
    assert models.iloc[0]["相对Model1变化%"] == "-"
    assert "ΔR²" in spec.columns and spec["ΔR²"].iloc[0] == "-"

    assert "final_model" in r.tables and "uni_model" in r.tables
    assert abs(float(r.tables["uni_model"].iloc[0]["β(95%CI)"].split()[0]) - b1) < 1e-9
    assert len(r.figures) == 1
    from pathlib import Path

    assert Path(r.metrics["r_code"]).is_file()
    exported = ks.stats.multi_model_strategy(df, "评分", "BMI",
                                             models=[["年龄", "性别"]], export="word",
                                             plot=False, r_code=False)
    assert len(exported.metrics["files"]) == 3            # models/model_spec/final_model


def test_logistic_regression_ordinal_recovers_slopes():
    """有序 logistic：比例优势模型应还原 β（真值 0.8 / −0.5），OR=exp(β)。"""
    _use_tmp_out()
    rng = np.random.default_rng(3)
    n = 800
    x1, x2 = rng.normal(0, 1, n), rng.normal(0, 1, n)
    eta = 0.8 * x1 - 0.5 * x2
    S = 1 / (1 + np.exp(-(np.array([-1.0, 0.5])[None, :] - eta[:, None])))
    u = rng.random(n)
    y = np.where(u < S[:, 0], 0, np.where(u < S[:, 1], 1, 2))
    df = pd.DataFrame({"x1": x1, "x2": x2, "y": y})

    fit = ks.stats.ordinal_fit(np.column_stack([x1, x2]), y, 3)
    assert abs(fit["beta"][0] - 0.8) < 0.15
    assert abs(fit["beta"][1] + 0.5) < 0.15
    assert np.all(np.diff(fit["theta"]) > 0)              # 切点必须升序

    r = ks.stats.logistic_regression(df, "y", ["x1", "x2"], regression_type="ordinal",
                                     p_enter=None, digits=3, plot=False, r_code=True)
    tbl = r.tables["uni_multivar"].set_index("变量")
    or1 = float(tbl.loc["x1", "多因素OR(95%CI)"].split()[0])
    assert abs(or1 - np.exp(0.8)) < 0.3
    assert r.tables["uni_multivar"]["纳入多因素"].eq("是").all()
    from pathlib import Path

    code = Path(r.metrics["r_code"]).read_text(encoding="utf-8")
    assert "polr" in code


def test_logistic_regression_multinomial_rrr_and_forest():
    _use_tmp_out()
    rng = np.random.default_rng(5)
    n = 600
    x = rng.normal(0, 1, n)
    g = rng.normal(0, 1, n)
    def draw(p):
        u = rng.random(n)
        return np.where(u < p[:, 0], 0, np.where(u < p[:, 0] + p[:, 1], 1, 2))
    e1 = np.exp(0.9 * x)
    e2 = np.exp(-0.6 * x)
    denom = 1 + e1 + e2
    y = draw(np.column_stack([1 / denom, e1 / denom]))
    df = pd.DataFrame({"x": x, "g": g, "y": y})
    r = ks.stats.logistic_regression(df, "y", ["x", "g"], regression_type="multinomial",
                                     p_enter=0.2, digits=3, plot=True, r_code=False)
    tbl = r.tables["uni_multivar"].set_index("变量")
    # 多分类的汇总表只给整体似然比 P（df=k-1），具体对比的 RRR 在「各对比」表里：
    # 把第一个对比的 CI 塞进汇总表会造出「P<0.001 但 CI 跨 1」的外观矛盾
    assert "单因素P（整体，df=2）" in tbl.columns
    con = r.tables["contrasts"].set_index(["变量", "对比"])
    rrr = float(con.loc[("x", "1 vs 0"), "单因素RRR(95%CI)"].split()[0])
    assert rrr > 1.8                                    # e^0.9≈2.46，参考类为 y=0
    assert tbl.loc["x", "纳入多因素"] == "是"
    # 入选集合必须与"单因素 P<0.2"完全一致
    pcol = "单因素P（整体，df=2）"
    sig = {v for v in tbl.index
           if float(tbl.loc[v, pcol].replace("*", "").replace("<", "")) < 0.2}
    assert set(r.metrics["entered"]) == sig
    assert len(r.figures) >= 1
    assert "multi_model_levels" in r.tables


def test_logistic_regression_binary_delegates():
    _use_tmp_out()
    df = ks.read_table(DEMO)
    r = ks.stats.logistic_regression(df, "结局", ["年龄", "性别", "CRP"],
                                     regression_type="binary", p_enter=0.1,
                                     digits=2, plot=False, r_code=False)
    assert r.name == "Logistic 回归（二元）"
    assert "uni_multivar" in r.tables
    assert "多因素OR(95%CI)" in r.tables["uni_multivar"].columns


def test_batch_compare_has_methods_table():
    _use_tmp_out()
    df = ks.read_table(DEMO)
    r = ks.stats.batch_compare(df, by="分组", vars=["年龄", "CRP", "性别"],
                               normal=["年龄"], skewed=["CRP"], categorical=["性别"])
    m = r.tables["methods"]
    assert len(m) == 3
    assert m.set_index("变量").loc["CRP", "组间检验"] == "Mann-Whitney U"
    assert m["多重比较校正"].eq("FDR（BH）").all()


def test_adjust_covariates_logistic_change_and_tables():
    """调整协变量：单因素与多因素同一样本，变化% 可复核，三张表齐全。"""
    _use_tmp_out()
    df = ks.read_table(DEMO)
    r = ks.stats.adjust_covariates(df, "结局", "糖尿病", ["年龄", "性别", "BMI", "CRP"],
                                   family="logistic", digits=3, plot=True, r_code=True)
    cmp_tbl = r.tables["uni_multivar"].iloc[0]
    crude = float(cmp_tbl["单因素OR(95%CI)"].split()[0])
    adj = float(cmp_tbl["多因素OR(95%CI)"].split()[0])
    # 变化% 必须与两列数值一致（±0.2% 舍入）
    assert abs(float(cmp_tbl["变化%"].rstrip("%")) - (adj - crude) / crude * 100) < 0.2
    assert {"uni", "multi"} <= set(r.tables)
    assert len(r.tables["multi"]) == 5                     # 暴露 + 4 协变量（性别 1 哑变量）
    assert len(r.figures) == 1
    from pathlib import Path

    code = Path(r.metrics["r_code"]).read_text(encoding="utf-8")
    assert "glm(" in code and "binomial()" in code

    lin = ks.stats.adjust_covariates(df, "评分", "BMI", ["年龄", "性别"],
                                     family="linear", plot=False, r_code=False)
    assert "单因素β(95%CI)" in lin.tables["uni_multivar"].columns


def test_multi_model_logistic_pseudo_r2_and_cox():
    _use_tmp_out()
    df = ks.read_table(DEMO)
    r = ks.stats.multi_model_strategy(df, "结局", "糖尿病",
                                      models=[["年龄", "性别"], ["年龄", "性别", "BMI", "CRP"]],
                                      family="logistic", digits=3, plot=False, r_code=False)
    spec = r.tables["model_spec"]
    assert "伪R²(McFadden)" in spec.columns
    r2 = [float(v) for v in spec["伪R²(McFadden)"]]
    assert r2[0] < r2[1] <= 1                            # 加协变量伪 R² 不降
    assert "Δ伪R²(McFadden)" in spec.columns
    assert r.name == "Logistic 回归多模型策略"
    assert "OR(95%CI)" in r.tables["models"].columns

    cox = ks.stats.multi_model_strategy(df, None, "糖尿病", models=[["年龄"]],
                                        family="cox", time="随访月", event="结局",
                                        plot=False, r_code=False)
    assert cox.name == "Cox 回归多模型策略"
    assert "HR(95%CI)" in cox.tables["models"].columns
    assert len(cox.tables["model_spec"]) == 2


def test_km_median_ci_five_methods():
    """KM：中位数 CI = 置信带与 0.5 的交点，五种变换都给出 lo<med<hi 的合法区间。"""
    _use_tmp_out()
    rng = np.random.default_rng(2)
    n = 200
    df = pd.DataFrame({"t": rng.exponential(20, n), "e": np.ones(n, dtype=int)})
    meds = {}
    for m in ("log", "log-log", "plain", "logit", "arcsin"):
        r = ks.stats.km_analysis(df, "t", "e", median_method=m, plot=False,
                                 risk_table=False)
        row = r.tables["median_survival"].iloc[0]
        med = float(row["中位生存时间"])
        lo = float(row["95%CI下限"])
        hi = float(row["95%CI上限"])
        assert 11 < med < 17                       # 理论中位数 20·ln2≈13.9
        assert lo < med < hi
        assert 0 <= lo and hi <= 1e3
        meds[m] = (lo, hi)
    assert len(set(meds.values())) >= 3            # 不同变换结果不全相同


def test_km_grouped_risk_table_and_logrank():
    _use_tmp_out()
    df = ks.read_table(DEMO)
    r = ks.stats.km_analysis(df, "随访月", "结局", group="分组", median_method="log-log",
                             plot=True, risk_table=True)
    med = r.tables["median_survival"]
    assert set(med["组别"]) == {"对照", "干预"}
    assert med["n"].sum() == 180
    assert "risk_table" in r.tables and len(r.tables["risk_table"]) == 2
    assert r.metrics["logrank_p"] != "-"
    assert len(r.figures) == 1
    # 风险人数必须单调不增
    rt = r.tables["risk_table"]
    for _, row in rt.iterrows():
        vals = [int(v) for k, v in row.items() if k != "组别"]
        assert vals == sorted(vals, reverse=True)


def test_cox_regression_single_multivar_and_categorical():
    _use_tmp_out()
    rng = np.random.default_rng(4)
    n = 300
    stage = rng.choice([0, 1, 2], n)
    x = rng.normal(0, 1, n)
    t = rng.exponential(20 / np.exp(0.5 * stage + 0.4 * x), n)
    e = (rng.random(n) < 0.8).astype(int)
    df = pd.DataFrame({"x": x, "stage": stage, "t": t, "e": e})

    r = ks.stats.cox_regression(df, "t", "e", ["x", "stage"], categorical=["stage"],
                                p_enter=None, digits=2)
    assert r.name == "Cox 回归（基本方法）"
    tbl = r.tables["uni_multivar"]
    assert "多因素HR(95%CI)" in tbl.columns
    hr_x = float(tbl.set_index("变量").loc["x", "多因素HR(95%CI)"].split()[0])
    assert 1.1 < hr_x < 2.5                        # 真值 e^0.4≈1.49
    # stage 必须被当成分类型（出现"多水平"或多水平分层表）
    assert "multi_level" in r.tables
    assert len(r.figures) == 2                     # 单因素 + 多因素森林图


def test_adjust_covariates_cox_without_y():
    """Cox 调整协变量：结局只给 time/event（y 可省），输出 HR 与变化%。"""
    _use_tmp_out()
    df = ks.read_table(DEMO)
    r = ks.stats.adjust_covariates(df, None, "糖尿病", ["年龄", "性别"],
                                   family="cox", time="随访月", event="结局",
                                   digits=3, plot=False, r_code=True)
    assert r.name == "Cox 回归调整协变量"
    row = r.tables["uni_multivar"].iloc[0]
    crude = float(row["单因素HR(95%CI)"].split()[0])
    adj = float(row["多因素HR(95%CI)"].split()[0])
    assert abs(float(row["变化%"].rstrip("%")) - (adj - crude) / crude * 100) < 0.2
    assert "年龄" in " ".join(r.tables["multi"]["变量"])
    from pathlib import Path

    code = Path(r.metrics["r_code"]).read_text(encoding="utf-8")
    assert "coxph(" in code and "Surv(" in code


def test_multimodel_cox_r_code_uses_pseudo_r2():
    _use_tmp_out()
    from pathlib import Path

    df = ks.read_table(DEMO)
    r = ks.stats.multi_model_strategy(df, None, "糖尿病", models=[["年龄"], ["年龄", "性别"]],
                                      family="cox", time="随访月", event="结局",
                                      plot=False, r_code=True)
    code = Path(r.metrics["r_code"]).read_text(encoding="utf-8")
    assert "Cox 回归多模型策略" in code
    assert "summary(m)$r.squared" not in code   # coxph 没有 r.squared
    assert "loglik[2] / m$loglik[1]" in code
    assert code.count("library(survival)") == 1   # 只加载一次


def _piecewise_surv(n: int, seed: int = 11, beta_early: float = 2.0, cut: float = 10.0):
    """分段常数风险：t≤cut 时有效应，t>cut 时无效 → 构造 PH 违反。"""
    rng = np.random.default_rng(seed)
    x = rng.normal(0, 1, n)
    dt, tmax = 0.5, 90.0
    grid = np.arange(dt, tmax + dt, dt)
    tt = np.full(n, tmax)
    ev = np.zeros(n, dtype=int)
    alive = np.ones(n, dtype=bool)
    for t in grid:
        lam = 0.02 * np.exp(np.where(t <= cut, beta_early, 0.0) * x)
        hit = alive & (rng.random(n) < lam * dt)
        tt[hit] = t
        ev[hit] = 1
        alive &= ~hit
        if not alive.any():
            break
    return pd.DataFrame({"x": x, "t": tt, "e": ev})


def test_cox_zph_detects_violation_and_passes_ph():
    """PH 检验：恒定效应不显著、分段风险显著；全局与逐变量一致。"""
    _use_tmp_out()
    rng = np.random.default_rng(5)
    n = 400
    x = rng.normal(0, 1, n)
    t = rng.exponential(40 / np.exp(0.5 * x))
    e = (rng.random(n) < 0.8).astype(int)
    ok = ks.stats.cox_zph(pd.DataFrame({"x": x, "t": t, "e": e}), "t", "e", ["x"],
                          plot=False)
    p_ok = float(ok.tables["ph_test"]["P值"].iloc[0].replace("*", "").replace("<", ""))
    assert p_ok > 0.05
    assert ok.tables["ph_global"]["结论"].iloc[0] == "未见违反"

    bad = ks.stats.cox_zph(_piecewise_surv(400), "t", "e", ["x"], plot=True)
    row = bad.tables["ph_test"].iloc[0]
    assert float(row["P值"].replace("*", "").replace("<", "")) <= 0.001
    assert row["结论"] == "违反PH"
    assert abs(float(row["rho"])) > 0.2                    # 残差与时间明显相关
    assert len(bad.figures) == 1


def test_cox_timevarying_detects_decaying_effect():
    _use_tmp_out()
    r = ks.stats.cox_timevarying(_piecewise_surv(350), "t", "e", ["x"])
    tbl = r.tables["timevarying"].set_index("项")
    inter = tbl.iloc[1]
    assert float(inter["P值"].replace("*", "").replace("<", "")) <= 0.001
    assert float(inter["HR"]) < 1.0                        # 效应随时间衰减
    assert len(r.figures) == 1

    # 恒定效应时交互项不应显著
    rng = np.random.default_rng(9)
    x = rng.normal(0, 1, 350)
    t = rng.exponential(40 / np.exp(0.6 * x))
    e = (rng.random(350) < 0.8).astype(int)
    r2 = ks.stats.cox_timevarying(pd.DataFrame({"x": x, "t": t, "e": e}), "t", "e",
                                  ["x"], plot=False)
    p2 = float(r2.tables["timevarying"].iloc[1]["P值"].replace("*", "").replace("<", ""))
    assert p2 > 0.05


def test_cox_stratified_and_counting_recover_effect():
    _use_tmp_out()
    rng = np.random.default_rng(3)
    n = 500
    x = rng.normal(0, 1, n)
    s = rng.choice(["甲", "乙"], n)
    t = rng.exponential(np.where(s == "甲", 40, 20) / np.exp(0.7 * x))
    e = (rng.random(n) < 0.85).astype(int)
    df = pd.DataFrame({"x": x, "t": t, "e": e, "中心": s})
    r = ks.stats.cox_stratified(df, "t", "e", ["x"], "中心")
    hr = float(r.tables["stratified_cox"]["HR"].iloc[0])
    assert 1.6 < hr < 2.5                                  # 真值 e^0.7≈2.01
    assert r.metrics["n_strata"] == 2

    # 计数过程：x 真值 0.3，两段记录（第二段 dose=1）
    rows = []
    for i in range(200):
        xb = rng.normal()
        base = rng.exponential(30 / np.exp(0.3 * xb))
        switch = rng.uniform(3, 15)
        if base <= switch:
            rows.append({"id": i, "start": 0, "stop": base, "event": 1, "dose": 0, "x": xb})
        else:
            rows.append({"id": i, "start": 0, "stop": switch, "event": 0, "dose": 0, "x": xb})
            rows.append({"id": i, "start": switch, "stop": base, "event": 1, "dose": 1, "x": xb})
    dc = pd.DataFrame(rows)
    dc = dc[dc["stop"] > dc["start"]]
    r2 = ks.stats.cox_counting(dc, "start", "stop", "event", ["dose", "x"], id_col="id")
    hr_x = float(r2.tables["counting_cox"].set_index("变量").loc["x", "HR"])
    assert 1.1 < hr_x < 1.7                                # 真值 e^0.3≈1.35


def _psm_demo(n: int = 400, seed: int = 3):
    rng = np.random.default_rng(seed)
    age = rng.normal(60, 10, n)
    sex = rng.choice(["男", "女"], n)
    bmi = rng.normal(24, 4, n)
    ps = 1 / (1 + np.exp(-(-2 + 0.05 * (age - 60) + 0.3 * (sex == "男") + 0.1 * (bmi - 24))))
    treat = (rng.random(n) < ps).astype(int)
    y = 2 + 1.5 * treat + 0.05 * (age - 60) + rng.normal(0, 2, n)
    t = rng.exponential(30 / np.exp(0.8 * treat))
    ev = (rng.random(n) < 0.85).astype(int)
    return pd.DataFrame({"treat": treat, "age": age, "sex": sex, "bmi": bmi,
                         "y": y, "time": t, "event": ev})


def test_psm_analysis_balance_and_export():
    """PSM 全流程：匹配后 SMD 明显下降、合并表/密度图/Love 图齐全、数据可下载。"""
    _use_tmp_out()
    df = _psm_demo()
    r = ks.stats.psm_analysis(df, "treat", ["age", "sex", "bmi"], digits=2,
                              export=("excel", "word"))
    bal = r.tables["balance"].set_index("变量")
    assert bal.loc["bmi", "SMD_匹配前"] > bal.loc["bmi", "SMD_匹配后"]
    assert r.metrics["max_smd_after"] <= r.metrics["max_smd_before"]
    assert (r.tables["balance"]["均衡(SMD<0.1)"] == "是").all()
    assert {"table1_before", "table1_after", "ps_summary", "merged_table"} <= set(r.tables)
    assert len(r.figures) == 2
    from pathlib import Path
    assert Path(r.metrics["matched_file"]).is_file()
    matched = r.tables["matched_data"]
    assert "_pair" in matched.columns
    assert matched["_pair"].nunique() * 2 == len(matched)      # 1:1 配对
    assert any("merged_table" in f for f in r.metrics["files"])


def test_psm_regression_linear_and_clogit():
    _use_tmp_out()
    df = _psm_demo()
    matched = ks.stats.psm_analysis(df, "treat", ["age", "sex", "bmi"]).tables["matched_data"]
    lin = ks.stats.psm_regression(matched, "y", ["treat", "age"], kind="linear", digits=2)
    beta = float(lin.tables["uni_multivar"].set_index("变量").loc["treat", "单因素β(95%CI)"].split()[0])
    assert 0.5 < beta < 1.8

    # 条件 logistic：人工构造 1:1 配对、每对恰好 1 例事件
    rng = np.random.default_rng(8)
    rows = []
    for k in range(80):
        x = rng.normal()
        base = np.array([0.0, 0.0])
        rows.append({"pair": k, "x": x + 0.1, "treat": 1, "case": 1})
        rows.append({"pair": k, "x": x - 0.1, "treat": 0, "case": 0})
    d = pd.DataFrame(rows)
    r = ks.stats.psm_regression(d, "case", ["x"], kind="clogit", pair="pair",
                                digits=2, plot=False)
    assert r.metrics["n_strata"] == 80
    row = r.tables["uni_multivar"].set_index("变量").loc["x"]
    assert row["OR(95%CI)"] != "-" and float(row["OR(95%CI)"].split()[0]) > 0
    # 配对变量（treat 在每对里恒定）必须被条件掉：塞进模型也估不出
    r2 = ks.stats.psm_regression(d, "case", ["x", "treat"], kind="clogit",
                                 pair="pair", plot=False)
    treat_row = r2.tables["uni_multivar"].set_index("变量").loc["treat"]
    assert treat_row["OR(95%CI)"].endswith("(-)")


def test_psm_survival_variants_and_km():
    _use_tmp_out()
    df = _psm_demo(seed=5)
    matched = ks.stats.psm_analysis(df, "treat", ["age", "sex", "bmi"]).tables["matched_data"]
    for kind in ("cox", "strata", "robust", "frailty"):
        r = ks.stats.psm_survival(matched, "time", "event", ["treat", "age"],
                                  kind=kind, digits=2, plot=False)
        hr = r.tables["uni_multivar"].set_index("变量").loc["treat", "HR(95%CI)"]
        assert hr != "-"
        assert r.metrics["n_strata"] == int(matched["_pair"].nunique())
    rob = ks.stats.psm_survival(matched, "time", "event", ["treat"], kind="robust",
                                plot=False)
    cox = ks.stats.psm_survival(matched, "time", "event", ["treat"], kind="cox",
                                plot=False)
    assert rob.name.startswith("PSM 后生存")

    km = ks.stats.psm_km(df, "time", "event", "treat", ["age", "sex", "bmi"],
                         dataset="both")
    med = km.tables["median_survival"]
    assert set(med["数据集"]) == {"PSM前", "PSM后"}
    assert len(med) == 4
    assert len(km.figures) == 1


# ---------------------------------------------------------------------------
# 诊断试验：ROC / DeLong / 切点
# ---------------------------------------------------------------------------
def _diag_demo(seed: int = 7, n: int = 240) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    y = rng.binomial(1, 0.4, n)
    z = rng.normal(0, 1, n)
    marker = np.exp(0.30 * z + 0.70 * y + 0.35 * rng.normal(0, 1, n))
    return pd.DataFrame({"gold": y, "marker": marker,
                         "flag": (marker > 1.2).astype(int),
                         # 与 marker 完全反向：用来验证 direction="less"
                         "inv": -marker})


def test_roc_auc_delong_and_table_consistency():
    """AUC 要等于秩统计量（Mann-Whitney），且切点处的 Se/Sp 与 2×2 表一致。

    并列值上最容易错：同一数值有多例时必须整块判阳，否则表里的切点敏感度偏低、
    图上的切点会偏离曲线拐角。
    """
    _use_tmp_out()
    df = _diag_demo()
    r = ks.stats.diagnostic_test(df, "gold", "marker", plot=True)
    auc = r.metrics["auc"]
    y = df["gold"].to_numpy()
    x = df["marker"].to_numpy(float)
    # AUC = P(X_pos > X_neg) + 0.5·P(相等)
    pos, neg = x[y == 1], x[y == 0]
    mw = (np.sum(pos[:, None] > neg[None, :]) + 0.5 * np.sum(pos[:, None] == neg[None, :])) \
        / (len(pos) * len(neg))
    assert abs(auc - mw) < 1e-9
    lo, hi = r.metrics["auc_ci"]
    assert 0 <= lo < auc < hi <= 1

    mt = r.tables["metrics"].set_index("指标")
    se, sp = float(mt.loc["敏感度", "值"]), float(mt.loc["特异度", "值"])
    cm = r.tables["confusion"]
    tp = int(cm.iloc[0]["检验阳性"]); fn = int(cm.iloc[1]["检验阳性"])
    tn = int(cm.iloc[1]["检验阴性"])
    # 表里是 4 位小数的展示值，按 1e-4 比；未舍入的值看 metrics
    assert abs(se - tp / (tp + fn)) < 1e-4
    assert abs(sp - tn / (tn + cm.iloc[0]["检验阴性"])) < 1e-4

    # 每个切点的 Se/Sp 也要与"≥cut 判阳"重算的一致（含并列值）
    cut = r.metrics["cutoff"]
    pred = (x >= cut).astype(int)
    assert abs(se - pred[y == 1].mean()) < 1e-4
    assert abs(sp - (1 - pred[y == 0].mean())) < 1e-4
    assert abs(r.metrics["sensitivity"] - pred[y == 1].mean()) < 1e-9
    assert len(r.figures) == 1


def test_roc_direction_less_keeps_original_units():
    """direction=less 时切点必须还原到原始单位，Se/Sp 与 greater 完全对称。"""
    _use_tmp_out()
    df = _diag_demo()
    a = ks.stats.diagnostic_test(df, "gold", "marker", plot=False)
    b = ks.stats.diagnostic_test(df, "gold", "inv", direction="less", plot=False)
    assert abs(a.metrics["auc"] - b.metrics["auc"]) < 1e-9
    # b 的切点是 inv（=−marker）的原始单位，与 a 的切点符号相反、绝对值相同
    assert abs(a.metrics["cutoff"] + b.metrics["cutoff"]) < 1e-9
    assert abs(a.metrics["sensitivity"] - b.metrics["sensitivity"]) < 1e-9
    assert abs(a.metrics["specificity"] - b.metrics["specificity"]) < 1e-9


def test_roc_binary_marker_and_fixed_cutoff():
    """二分类指标：AUC = (Se+Sp)/2；预设切点要按原样使用。"""
    _use_tmp_out()
    df = _diag_demo()
    r = ks.stats.diagnostic_test(df, "gold", "flag", plot=True)
    se, sp = r.metrics["sensitivity"], r.metrics["specificity"]
    assert abs(r.metrics["auc"] - (se + sp) / 2) < 1e-9
    assert "roc_points" not in r.tables          # 一个点，没有曲线表

    r2 = ks.stats.diagnostic_test(df, "gold", "marker", cutoff=1.5, rule="fixed",
                                  plot=False, export="word,excel")
    assert abs(r2.metrics["cutoff"] - 1.5) < 1e-9
    assert r2.metrics["cutoff"] in (1.5,)
    files = r2.metrics["files"]
    assert any(f.endswith(".docx") for f in files) and any(f.endswith(".xlsx") for f in files)


def test_binary_diagnostic_fixed_cutoff_is_applied_and_validated():
    """固定阈值对二分类指标也应生效，规则配置错误时应明确报错。"""
    _use_tmp_out()
    df = _diag_demo()
    r = ks.stats.diagnostic_test(df, "gold", "flag", cutoff=2, rule="fixed", plot=False)
    assert r.metrics["sensitivity"] == 0
    assert r.metrics["specificity"] == 1
    supplied_with_auto_rule = ks.stats.diagnostic_test(
        df, "gold", "flag", cutoff=2, rule="youden", plot=False)
    assert supplied_with_auto_rule.metrics["cutoff"] == 2
    assert supplied_with_auto_rule.metrics["sensitivity"] == 0

    with pytest.raises(ValueError, match="需要提供 cutoff"):
        ks.stats.diagnostic_test(df, "gold", "flag", rule="fixed", plot=False)
    with pytest.raises(ValueError, match="切点规则"):
        ks.stats.diagnostic_test(df, "gold", "flag", rule="optimal", plot=False)
    with pytest.raises(ValueError, match="指标方向"):
        ks.stats.diagnostic_test(df, "gold", "flag", direction="up", plot=False)


def _auc_demo(seed: int = 11, n: int = 300) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    y = rng.binomial(1, 0.4, n)
    sig = lambda v: 1 / (1 + np.exp(-v))
    lp1 = -0.8 + 1.0 * y + rng.normal(0, 1.1, n)
    lp2 = lp1 + 0.8 * y + rng.normal(0, 0.35, n)
    return pd.DataFrame({"y": y, "p1": sig(lp1).round(4), "p2": sig(lp2).round(4),
                         "raw": np.exp(1.2 * y + rng.normal(0, 1.0, n)) * 50})


def test_auc_compare_pairwise_correction_and_flip():
    """配对 DeLong：不校正时 q 必须等于 P（曾经这一步直接 KeyError），
    方向反的指标要自动翻向并在表里标明。"""
    _use_tmp_out()
    df = _auc_demo()
    r = ks.stats.auc_compare(df, "y", ["p1", "p2"], correct="none", plot=False)
    pw = r.tables["pairwise"]
    assert list(pw.columns)[-3:] == ["P", "q", "显著"]
    assert pw.iloc[0]["P"] == pw.iloc[0]["q"]          # none 时两者相同
    assert pw.iloc[0]["AUC_B"] > pw.iloc[0]["AUC_A"]

    r2 = ks.stats.auc_compare(df.assign(inv=-df["p2"]), "y", ["p1", "inv"], plot=False)
    s = r2.tables["auc_summary"].set_index("指标/模型")
    assert s.loc["inv", "方向已翻转"] == "是"
    assert s.loc["inv", "AUC"] > 0.5                   # 翻向后 AUC 与 p2 一致
    assert any("自动翻转" in w for w in r2.warnings)


def test_auc_compare_nri_requires_probabilities():
    """NRI 只对 0–1 的概率有意义：塞原始指标值时应跳过并告警，不能算出一个假 NRI。"""
    _use_tmp_out()
    df = _auc_demo()
    bad = ks.stats.auc_compare(df, "y", ["p1", "raw"], reference="p1", plot=False)
    assert "nri_idi" not in bad.tables
    assert any("原始指标值" in w for w in bad.warnings)

    ok = ks.stats.auc_compare(df, "y", ["p1", "p2"], reference="p1", n_boot=120, plot=False)
    nri = ok.tables["nri_idi"]
    assert len(nri) == 1 and nri.iloc[0]["模型"] == "p2"
    assert nri.iloc[0]["IDI"] > 0                       # 新模型判别斜率更大
    assert "–" in nri.iloc[0]["NRI 95%CI"]


def _calib_demo(seed: int = 3, n: int = 500) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    x = rng.normal(0, 1, n)
    p = 1 / (1 + np.exp(-(-0.3 + 0.9 * x)))
    y = (rng.random(n) < p).astype(int)
    return pd.DataFrame({"y": y, "p": p, "pbad": np.clip(p ** 1.9, 1e-4, 1 - 1e-4)})


def test_calibration_accepts_column_names_and_gives_ci():
    """前端传的是列名：必须能按 df 解析，否则网页上永远报"无法识别为二分类"。

    另外斜率/Brier 的 95%CI 必须包住点估计。
    """
    _use_tmp_out()
    df = _calib_demo()
    by_name = ks.stats.calibration_binary("y", "p", df=df, n_boot=80, plot=False)
    by_series = ks.stats.calibration_binary(df["y"], df["p"], n_boot=80, plot=False)
    assert abs(by_name.metrics["calibration_slope"] - by_series.metrics["calibration_slope"]) < 1e-9
    assert abs(by_name.metrics["brier"] - by_series.metrics["brier"]) < 1e-9

    m = by_name.metrics
    lo, hi = m["calibration_slope_ci"]
    assert lo < m["calibration_slope"] < hi
    blo, bhi = m["brier_ci"]
    assert blo < m["brier"] < bhi
    assert 0.6 < m["calibration_slope"] < 1.4            # 数据本身校准良好
    assert m["observed_expected_ratio"] > 0.8


def test_calibration_flags_overdispersion_and_exports():
    """概率被推向两端（p**1.9 → logit 放大 1.9 倍）即过度自信，斜率应明显<1，
    且导出的分箱表要带每箱 Wilson 区间。"""
    _use_tmp_out()
    df = _calib_demo()
    r = ks.stats.calibration_binary("y", "pbad", df=df, n_boot=60, plot=False,
                                    export="word,excel")
    assert r.metrics["calibration_slope"] < 0.85
    lo, hi = r.metrics["calibration_slope_ci"]
    assert hi < 1.0                                      # 不能用抽样波动解释
    tb = r.tables["calibration_bins"]
    assert {"实际95%CI下限", "实际95%CI上限", "卡方贡献"} <= set(tb.columns)
    files = r.metrics["files"]
    assert any(f.endswith(".xlsx") for f in files) and any(f.endswith(".docx") for f in files)

    bad = df.assign(p2=df["p"] * 100)
    try:
        ks.stats.calibration_binary("y", "p2", df=bad, plot=False)
        raise AssertionError("超出 0–1 的概率应当报错")
    except ValueError as exc:
        assert "0–1" in str(exc) or "概率" in str(exc)


def _dca_demo(seed: int = 9, n: int = 400) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    x = rng.normal(0, 1, n)
    p = 1 / (1 + np.exp(-(-0.4 + 1.4 * x)))
    y = (rng.random(n) < p).astype(int)
    return pd.DataFrame({"y": y, "good": p, "noise": rng.random(n)})


def test_dca_net_benefit_formula_and_curves():
    """净收益必须等于 Vickers 手算式；全干预线等于 prev−(1−prev)·pₜ/(1−pₜ)。"""
    _use_tmp_out()
    df = _dca_demo()
    r = ks.stats.dca(df, "y", ["good"], n_boot=0, plot=False)
    tab = r.tables["dca"]
    n = len(df)
    prev = df["y"].mean()
    for _, row in tab.sample(8, random_state=1).iterrows():
        pt = float(row["阈值概率"])
        pred = df["good"] >= pt
        tp = int((pred & (df["y"] == 1)).sum())
        fp = int((pred & (df["y"] == 0)).sum())
        nb = tp / n - fp / n * (pt / (1 - pt))
        assert abs(float(row["good 净收益"]) - nb) < 1e-4
        assert abs(float(row["全干预净收益"]) - (prev - (1 - prev) * pt / (1 - pt))) < 1e-4
        assert float(row["不干预净收益"]) == 0.0


def test_dca_model_beats_treat_all_and_guards():
    """好模型应在相当宽的阈值区间优于全干预；噪声模型优势区间应很短或没有。

    另外：把概率×100 传进来必须报错，否则"阈值概率"没有任何含义。
    """
    _use_tmp_out()
    df = _dca_demo()
    good = ks.stats.dca(df, "y", ["good"], n_boot=40, plot=False)
    span = good.metrics["dca_better_span_good"]
    assert span != "无"
    a, b = [float(v) for v in span.split("–")]
    assert b - a > 0.3

    bang = df.assign(bad=df["good"] * 100)
    try:
        ks.stats.dca(bang, "y", ["bad"], plot=False)
        raise AssertionError("概率超出 0–1 应当报错")
    except ValueError as exc:
        assert "0–1" in str(exc)


def test_dca_exports_and_threshold_table():
    _use_tmp_out()
    df = _dca_demo()
    r = ks.stats.dca(df, "y", ["good"], n_boot=20, plot=False, export="word,excel")
    assert "dca_at_thresholds" in r.tables
    marks = set(r.tables["dca_at_thresholds"]["阈值概率"].round(2))
    assert {0.2, 0.3} <= marks
    files = r.metrics["files"]
    assert any(f.endswith(".xlsx") for f in files) and any(f.endswith(".docx") for f in files)


def _nomo_demo(seed: int = 21, n: int = 400) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    x1 = rng.normal(50, 10, n)
    x2 = rng.normal(0, 1, n)
    sex = rng.choice(["男", "女"], n)
    lp = -3 + 0.06 * x1 - 0.5 * x2 + np.where(sex == "男", 0.7, 0.0)
    y = (rng.random(n) < 1 / (1 + np.exp(-lp))).astype(int)
    return pd.DataFrame({"y": y, "x1": x1.round(1), "x2": x2.round(2), "sex": sex})


def test_nomogram_points_and_mapping():
    """跨度最大的变量必须拿到 0–100 分；总分→风险表要单调递增。"""
    _use_tmp_out()
    df = _nomo_demo()
    r = ks.stats.nomogram(df, "y", ["x1", "x2"], plot=False)
    pts = r.tables["nomogram_points"]
    top = pts.groupby("变量")["得分"].max()
    assert abs(top.max() - 100) < 0.11                  # 至少一个变量满分
    assert {"x1", "x2"} == set(pts["变量"])

    mp = r.tables["nomogram_mapping"]
    assert mp["预测风险"].is_monotonic_increasing
    assert 0 < mp["预测风险"].iloc[0] < mp["预测风险"].iloc[-1] < 1
    assert abs(r.metrics["risk_at_total0"] - mp["预测风险"].iloc[0]) < 1e-6

    r2 = ks.stats.nomogram(df, "y", ["x1", "x2"], plot=True)
    assert len(r2.figures) == 1


def test_nomogram_categorical_only_in_categorical_still_enters():
    """分类变量只填在「分类变量」栏、没写进自变量时也要进模型。

    否则医生照着直觉填完，图上却没有"性别"这一行，而且不留任何提示。
    """
    _use_tmp_out()
    df = _nomo_demo()
    r = ks.stats.nomogram(df, "y", ["x1", "x2"], categorical=["sex"],
                          plot=False, export="word,excel")
    names = set(r.tables["nomogram_points"]["变量"])
    assert any(n.startswith("sex=") for n in names)
    assert r.metrics["reference_levels"]
    # 哑变量只出两行（0/1），不出重复的"中位"
    sub = r.tables["nomogram_points"]
    sub = sub[sub["变量"].str.startswith("sex=")]
    assert len(sub) == 2
    assert set(sub["含义"]) <= {"男", "女", "非男", "非女", "无"}
    files = r.metrics["files"]
    assert any(f.endswith(".xlsx") for f in files)


def _psm2_demo(seed: int = 13, n: int = 500) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    age = rng.normal(62, 11, n)
    alb = rng.normal(37, 4, n)
    stage = rng.choice(["轻度", "中度", "重度"], n, p=[0.5, 0.3, 0.2])
    lp = -1.2 + 0.045 * (age - 62) - 0.09 * (alb - 37) + np.where(stage == "重度", 1.1, 0.0)
    treat = (rng.random(n) < 1 / (1 + np.exp(-lp))).astype(int)
    return pd.DataFrame({"treat": treat, "age": age.round(1), "alb": alb.round(2),
                         "stage": stage})


def test_psm_balance_per_level_and_figures():
    """二分类协变量只出一行 SMD（两水平绝对值相同，重复列没意义）；
    三水平协变量要逐水平全报，否则会漏掉分布差异。
    """
    _use_tmp_out()
    df = _psm2_demo()
    r = ks.stats.psm(df, "treat", ["age", "alb", "stage"], export="word,excel")
    bal = r.tables["balance"]
    stage_rows = bal[bal["变量"].str.startswith("stage=")]
    assert len(stage_rows) == 3                       # 三水平全报
    assert (bal["变量"].isin(["age", "alb"])).sum() == 2
    assert set(bal["类型"]) == {"连续", "分类"}

    m = r.metrics
    assert m["n_treated_matched"] + m["n_control_matched"] == m["n_matched"]
    assert m["n_treated_dropped"] + m["n_control_dropped"] == m["n_dropped"]
    assert m["max_smd_after"] <= m["max_smd_before"]
    assert m["ratio_actual"] == 1.0

    figs = {Path(f).stem for f in r.figures}
    assert {"love_plot", "ps_distribution"} <= figs
    files = r.metrics["files"]
    assert any(f.endswith(".xlsx") for f in files)


def test_psm_binary_covariate_single_row_and_label():
    """二分类协变量不该出现两行；暴露变量的中文标签要还原到报告里。"""
    _use_tmp_out()
    df = _psm2_demo().assign(sex=np.where(np.arange(500) % 2 == 0, "男", "女"))
    r = ks.stats.psm(df, "treat", ["age", "sex"], plot=False)
    bal = r.tables["balance"]
    assert len(bal[bal["变量"].str.startswith("sex=")]) == 1
    assert r.metrics["treat_positive_label"] in ("0", "1")


def _iptw_demo(seed: int = 17, n: int = 1200) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    x = rng.normal(0, 1, n)
    sex = np.where(rng.random(n) < 0.5, "男", "女")
    lp = -0.9 + 1.1 * x + np.where(sex == "男", 0.4, 0.0)
    t = (rng.random(n) < 1 / (1 + np.exp(-lp))).astype(int)
    y = 1.5 * t + 2.0 * x + rng.normal(0, 1, n)      # 真值 1.5
    return pd.DataFrame({"t": t, "y": y, "x": x, "sex": sex})


def test_iptw_result_recovers_effect_and_balance():
    """加权后应更接近真值，且逐变量 SMD 下降；ESS 必须落在 (0, n) 内。"""
    from kunai_std.causal import iptw_result

    _use_tmp_out()
    df = _iptw_demo()
    r = iptw_result(df, "t", "y", ["x", "sex"], export="word,excel")
    eff = r.metrics["effect"]
    naive = r.metrics["effect_naive"]
    assert abs(eff - 1.5) < 0.25
    assert abs(eff - 1.5) < abs(naive - 1.5)
    assert r.metrics["max_smd_after"] < r.metrics["max_smd_before"]
    assert 0 < r.metrics["ess"] < len(df)

    bal = r.tables["balance"]
    assert {"变量", "SMD_加权前", "SMD_加权后", "均衡"} <= set(bal.columns)
    assert len(bal[bal["变量"].str.startswith("sex=")]) == 1     # 二分类只一行

    figs = {Path(f).stem for f in r.figures}
    assert {"love_plot", "weight_distribution"} <= figs
    files = r.metrics["files"]
    assert any(f.endswith(".xlsx") for f in files)


def test_iptw_estimands_and_trimming():
    """ATO 用重叠权重，均值天然平衡（SMD≈0）；截尾要能压小最大权重。"""
    from kunai_std.causal import iptw_result

    _use_tmp_out()
    df = _iptw_demo()
    a = iptw_result(df, "t", "y", ["x", "sex"], estimand="ATO", plot=False)
    assert a.metrics["max_smd_after"] < 0.02
    b = iptw_result(df, "t", "y", ["x", "sex"], estimand="ATT", plot=False)
    assert b.tables["effect"].iloc[0]["估计目标"] == "ATT"

    raw = iptw_result(df, "t", "y", ["x", "sex"], trim=0, plot=False)
    cut = iptw_result(df, "t", "y", ["x", "sex"], trim=0.95, plot=False)
    assert cut.metrics["n_trimmed"] >= 0
    if raw.metrics["max_weight_before_trim"] > 3:
        assert cut.metrics["n_trimmed"] > 0


def test_evalue_matches_vanderweele_formula():
    """OR=2.1 → RR≈√2.1=1.449，E-value = RR+√(RR(RR−1)) ≈ 2.256（原文示例）。"""
    from kunai_std.causal import evalue_result

    _use_tmp_out()
    r = evalue_result(2.1, 1.5, 2.9, measure="OR")
    rr = np.sqrt(2.1)
    assert abs(r.metrics["e_value"] - (rr + np.sqrt(rr * (rr - 1)))) < 1e-3
    rrl = np.sqrt(1.5)
    assert abs(r.metrics["e_value_ci"] - (rrl + np.sqrt(rrl * (rrl - 1)))) < 1e-3
    assert "近似 RR" in set(r.tables["evalue"]["指标"])

    # 保护性关联按倒数处理：HR=0.52 与 HR=1/0.52 必须得到同一个 E-value
    # （注意不能拿 RR 去比 —— HR→RR 是近似转换，两者本来就不相等）
    a = evalue_result(0.52, 0.31, 0.87, measure="HR", plot=False)
    b = evalue_result(1 / 0.52, measure="HR", plot=False)
    assert abs(a.metrics["e_value"] - b.metrics["e_value"]) < 0.02

    figs = {Path(f).stem for f in r.figures}
    assert "evalue_contour" in figs


def test_evalue_ci_crossing_null_and_guards():
    from kunai_std.causal import evalue_result

    _use_tmp_out()
    r = evalue_result(1.2, 0.9, 1.6, measure="RR", plot=False)
    assert r.metrics["e_value_ci"] == 1.0          # CI 跨 1 → 无需讨论 E-value

    for bad in (0, -1.5):
        try:
            evalue_result(bad, plot=False)
            raise AssertionError("非正效应值应报错")
        except ValueError as exc:
            assert "正" in str(exc)
    try:
        evalue_result(2.0, measure="XYZ", plot=False)
    except ValueError as exc:
        assert "RR" in str(exc)


def _iv_demo(seed: int = 5, n: int = 4000) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    u = rng.normal(0, 1, n)
    z1 = rng.binomial(1, 0.5, n)
    z2 = np.clip(rng.gamma(2.0, 6.0, n), 1, 80)
    age = np.clip(rng.normal(60, 12, n), 20, 90).round(0)
    sex = np.where(rng.random(n) < 0.5, "男", "女")
    d = 1.4 * z1 - 0.05 * z2 + 0.9 * u + rng.normal(0, 0.6, n)
    y = 3.0 * d + 2.0 * u + 0.05 * (age - 60) + rng.normal(0, 1.5, n)
    return pd.DataFrame({"y": y, "d": d, "z1": z1, "z2": z2, "age": age, "sex": sex})


def test_iv_result_recovers_effect_and_reports_diagnostics():
    """2SLS 应回到真值 3.0，OLS 因未测混杂偏高；三项诊断都要有数。"""
    from kunai_std.causal import iv_result

    _use_tmp_out()
    df = _iv_demo()
    r = iv_result(df, "y", "d", ["z1", "z2"], covariates=["age"], export="word,excel")
    iv, ols = r.metrics["beta_iv"], r.metrics["beta_ols"]
    assert abs(iv - 3.0) < 0.2
    assert ols > iv + 0.5                     # OLS 被 u 顶高
    assert r.metrics["first_stage_F"] > 10
    assert r.metrics["sargan_p"] != "-"
    assert r.metrics["dwh_p"] != "-"

    diag = r.tables["iv_diagnostics"].set_index("诊断")
    assert any("Sargan" in k for k in diag.index)
    est = r.tables["iv_estimate"]
    assert set(est["方法"]) == {"2SLS（工具变量）", "OLS（未校正内生性）"}
    assert len(r.figures) == 1
    assert any(f.endswith(".xlsx") for f in r.metrics["files"])


def test_iv_single_instrument_flags_no_overid():
    """只有 1 个工具时 Sargan 做不了，必须显式说"无法检验排他性"。"""
    from kunai_std.causal import iv_result

    _use_tmp_out()
    df = _iv_demo()
    r = iv_result(df, "y", "d", ["z1"], plot=False)
    assert r.metrics["sargan_p"] == "-"
    diag = r.tables["iv_diagnostics"].set_index("诊断")
    assert "无法检验" in diag.loc["过度识别检验", "结论"]

    # 分类协变量要能进模型（走 design_matrix 的哑变量路径）
    r2 = iv_result(df, "y", "d", ["z1"], covariates=["age", "sex"], plot=False)
    assert abs(r2.metrics["beta_iv"] - 3.0) < 0.25


def _surv_demo(seed: int = 31, n: int = 600) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    x = rng.normal(0, 1, n)
    lam = 0.05 * np.exp(1.0 * x)
    t_event = rng.exponential(1 / lam)
    censor = rng.exponential(30, n)
    time = np.minimum(t_event, censor)
    event = (t_event <= censor).astype(int)
    return pd.DataFrame({"time": time.round(2), "event": event, "x": x,
                         "risk": x})          # 风险评分越大越危险


def test_survival_prediction_accepts_column_names():
    """网页传列名、脚本传数列，两条路径必须给出同样的 C-index 与 4 张图。"""
    _use_tmp_out()
    df = _surv_demo()
    by_name = ks.stats.survival_prediction("time", "event", "risk", df=df,
                                           horizon=20, n_boot=60, export="word,excel")
    by_array = ks.stats.survival_prediction(df["time"], df["event"], df["risk"],
                                            horizon=20, n_boot=60)
    assert abs(by_name.metrics["c_index"] - by_array.metrics["c_index"]) < 1e-12
    assert by_name.metrics["c_index"] > 0.6
    lo, hi = by_name.metrics["c_index_ci"]
    assert lo < by_name.metrics["c_index"] < hi

    figs = {Path(f).stem for f in by_name.figures}
    assert {"time_auc", "roc_at_horizon", "dca_survival", "calibration_survival"} <= figs
    assert "calibration" in by_name.tables
    cal = by_name.tables["calibration"]
    assert (cal["time"] == 20).all()
    files = by_name.metrics["files"]
    assert len(files) >= 2


def test_survival_prediction_flags_reversed_risk():
    """风险方向反了（越大越安全）时 C-index 应 <0.5 并告警。"""
    _use_tmp_out()
    df = _surv_demo()
    bad = ks.stats.survival_prediction("time", "event", "rev",
                                       df=df.assign(rev=-df["risk"]), horizon=20,
                                       plot=False)
    assert bad.metrics["c_index"] < 0.5
    assert any("方向" in w or "符号" in w for w in bad.warnings)


def _med_demo(seed: int = 41, n: int = 3000) -> pd.DataFrame:
    """总效应 = 直接 0.6 + 间接 0.5×0.8 = 1.0，避免总效应接近 0 让中介比例失去意义。"""
    rng = np.random.default_rng(seed)
    x = rng.normal(0, 1, n)
    m = 0.5 * x + rng.normal(0, 1.2, n)           # a = 0.5
    y = 0.6 * x + 0.8 * m + rng.normal(0, 1.0, n)  # c′ = 0.6，b = 0.8
    return pd.DataFrame({"x": x, "m": m, "y": y,
                         "bin": (y > np.median(y)).astype(int)})


def test_mediation_paths_and_effects():
    """a、b、c′ 应回到设定值；ACME=a×b、比例=ACME/c；Bootstrap CI 包住点估计。"""
    from kunai_std.stats.mediation import mediation_analysis

    _use_tmp_out()
    df = _med_demo()
    r = mediation_analysis(df, "x", "m", "y", n_boot=200, export="word,excel")
    p = r.tables["paths"].set_index("路径")
    a = float(p.loc["a：暴露→中介", "系数"])
    b = float(p.loc["b：中介→结局（控制暴露）", "系数"])
    cp = float(p.loc["c′：直接效应（控制中介）", "系数"])
    c = float(p.loc["c：总效应（不控制中介）", "系数"])
    assert abs(a - 0.5) < 0.08 and abs(b - 0.8) < 0.08 and abs(cp - 0.6) < 0.08
    assert abs(c - 1.0) < 0.1                       # 总 = 直接 0.6 + 间接 0.4
    # 表里是 4 位小数的展示值，按 1e-3 比；未舍入的一致性看 metrics 自身
    assert abs(r.metrics["acme"] - a * b) < 1e-3
    assert abs(r.metrics["proportion_mediated"] - a * b / c) < 1e-3

    eff = r.tables["effects"].set_index("效应")
    lo, hi = eff.loc["ACME（间接效应 a×b）", "Bootstrap 95%CI"].split("–")
    assert float(lo) < r.metrics["acme"] < float(hi)

    figs = {Path(f).stem for f in r.figures}
    assert {"path_diagram", "mediation"} <= figs
    assert any(f.endswith(".xlsx") for f in r.metrics["files"])


def test_mediation_logistic_warns_about_scale():
    """二分类结局：ACME 在对数优势尺度，必须给出"比例只能参考"的告警。"""
    from kunai_std.stats.mediation import mediation_analysis

    _use_tmp_out()
    df = _med_demo()
    r = mediation_analysis(df, "x", "m", "bin", family="logistic", n_boot=100, plot=False)
    assert r.metrics["acme"] != 0
    assert any("对数优势" in w for w in r.warnings)


def _sg_demo(seed: int = 61, n: int = 1500, interaction: bool = True) -> pd.DataFrame:
    """二分类暴露 + 三水平/二水平亚组；interaction=True 时只在 stage3 里有害。"""
    rng = np.random.default_rng(seed)
    treat = rng.binomial(1, 0.5, n)
    stage = rng.choice(["早期", "中期", "晚期"], n, p=[0.45, 0.33, 0.22])
    sex = np.where(rng.random(n) < 0.55, "男", "女")
    eff = (np.where(stage == "晚期", -0.9, 0.8) if interaction else np.full(n, 0.7))
    lp = -0.4 + eff * treat + np.where(stage == "晚期", -1.0, 0.0) + 0.3 * (sex == "男")
    y = rng.binomial(1, 1 / (1 + np.exp(-lp)))
    return pd.DataFrame({"y": y, "treat": treat, "stage": stage, "sex": sex,
                         "age": rng.normal(60, 10, n).round(1)})


def test_subgroup_interaction_dof_for_multilevel_exposure():
    """三水平暴露×二水平亚组的交互项自由度应为 (3−1)×(2−1)=2。

    早期实现只拿第一个暴露哑变量去乘，自由度恒为 1，P 值系统性偏大 ——
    本该显著的效应修饰会被判成"无交互"。
    """
    _use_tmp_out()
    df = _sg_demo()
    df["exp3"] = pd.cut(df["age"], [0, 55, 65, 200], labels=["低", "中", "高"])
    r = ks.stats.subgroup_analysis(df, outcome="y", exposure="exp3",
                                   subgroups=["sex"], family="logistic", plot=False)
    it = r.tables["interaction"].set_index("亚组")
    assert int(it.loc["sex", "自由度"]) == 2
    # 二分类暴露时退化为 1
    r2 = ks.stats.subgroup_analysis(df, outcome="y", exposure="treat",
                                    subgroups=["sex"], family="logistic", plot=False)
    assert int(r2.tables["interaction"].set_index("亚组").loc["sex", "自由度"]) == 1


def test_subgroup_detects_effect_modification_and_reports_figures():
    """有交互的构造里 stage 的交互 P 应显著；无交互的构造里不应显著。"""
    _use_tmp_out()
    df = _sg_demo(interaction=True)
    r = ks.stats.subgroup_analysis(df, outcome="y", exposure="treat",
                                   subgroups=["stage", "sex"], family="logistic",
                                   adjust=["age"], export="word,excel")
    it = r.tables["interaction"].set_index("亚组")
    assert ks.stats.subgroup_analysis(df, "y", "treat", ["stage"],
                                      family="logistic", plot=False
                                      ).tables["interaction"]["交互P"].iloc[0] == "<0.001"
    assert it.loc["sex", "结论"] == "未见效应修饰"
    assert r.metrics["n_sig_interaction"] == 1

    tb = r.tables["subgroup"]
    assert {"亚组", "水平", "n", "事件数", "效应值", "95%CI", "P值", "交互P"} <= set(tb.columns)
    # 两个亚组的效应方向必须相反（构造里晚期是 −0.9、早期是 +0.8）
    late = tb[(tb["亚组"] == "stage") & (tb["水平"] == "晚期")].iloc[0]
    early = tb[(tb["亚组"] == "stage") & (tb["水平"] == "早期")].iloc[0]
    assert early["效应值"] > 1 > late["效应值"]
    assert tb["事件数"].notna().all()

    figs = {Path(f).stem for f in r.figures}
    assert {"subgroup_forest", "subgroup_forest_uni"} <= figs   # 给了 adjust → 两套
    assert "subgroup_uni" in r.tables
    assert any(f.endswith(".xlsx") for f in r.metrics["files"])

    flat = _sg_demo(seed=77, interaction=False)
    p_flat = ks.stats.subgroup_analysis(flat, "y", "treat", ["stage"],
                                        family="logistic", plot=False
                                        ).tables["interaction"]["交互P"].iloc[0]
    assert float(str(p_flat).replace("<", "").replace("*", "")) > 0.05


def test_subgroup_suppresses_sparse_cells_and_rejects_self_stratification():
    """事件数不足的格子只报 n、不估计；把暴露本身当亚组要直接报错。"""
    _use_tmp_out()
    df = _sg_demo(n=600)
    rare = df.copy()
    rare.loc[rare["stage"] == "晚期", "y"] = 0        # 晚期 0 事件
    r = ks.stats.subgroup_analysis(rare, "y", "treat", ["stage"], family="logistic",
                                   plot=True, min_events=10)
    tb = r.tables["subgroup"]
    late = tb[tb["水平"] == "晚期"].iloc[0]
    assert late["效应值"] is None or (isinstance(late["效应值"], float) and np.isnan(late["效应值"]))
    assert "事件数" in str(late["备注"])
    assert any("事件数不足" in w for w in r.warnings)
    # 有估计的行仍应正常
    assert tb[tb["水平"] == "早期"].iloc[0]["效应值"] > 1

    try:
        ks.stats.subgroup_analysis(df, "y", "treat", ["treat"], family="logistic", plot=False)
        raise AssertionError("把暴露当亚组应当报错")
    except ValueError as exc:
        assert "亚组变量不能是暴露本身" in str(exc)


def _dose_demo(seed: int = 71, n: int = 1200, curve: str = "linear") -> pd.DataFrame:
    """连续暴露 x 与二分类结局。curve="linear" 单调；curve="u" 为 U 型（非单调）。"""
    rng = np.random.default_rng(seed)
    x = rng.uniform(10, 80, n)
    if curve == "linear":
        lp = -1.2 + 0.045 * (x - 45)
    else:
        lp = -1.2 + 0.0016 * (x - 45) ** 2        # 两端都高，中间低
    y = rng.binomial(1, 1 / (1 + np.exp(-lp)))
    grp = pd.cut(x, [0, 25, 45, 60, 100], labels=["Q1", "Q2", "Q3", "Q4"])
    return pd.DataFrame({"y": y, "x": x.round(2), "grp": grp})


def test_rcs_auto_knots_works_for_linear_and_logistic():
    """knots="auto" 曾经恒失败：打分函数把结局列名写死成 "outcome"，linear/logistic
    下 KeyError 被吞掉，所有候选返回 None，用户只看到"无法在 3–5 节点间比较"。"""
    _use_tmp_out()
    df = _dose_demo()
    for fam, ycol in (("linear", "y"), ("logistic", "y")):
        r = ks.stats.rcs_analysis(df, outcome=ycol, exposure="x", family=fam,
                                  knots="auto", plot=False)
        assert "knot_selection" in r.tables
        ks_tbl = r.tables["knot_selection"]
        assert len(ks_tbl) >= 2 and set(ks_tbl["节点数"]) <= {3, 4, 5}
        assert r.metrics["p_overall"] != "-"

    r2 = ks.stats.rcs_analysis(df, "y", "x", family="logistic", knots="4",
                               ref=45, plot=False, export="word,excel")
    assert float(r2.metrics["reference"]) == 45.0
    assert any(f.endswith(".xlsx") for f in r2.metrics["files"])


def test_rcs_detects_nonlinearity_only_when_present():
    """U 型数据的非线性 P 应显著，单调数据的非线性 P 应不显著。"""
    _use_tmp_out()
    u = _dose_demo(curve="u")
    r_u = ks.stats.rcs_analysis(u, "y", "x", family="logistic", knots=4, plot=True)
    p_u = float(str(r_u.metrics["p_nonlinear"]).replace("<", "").replace("*", ""))
    assert p_u < 0.01
    assert len(r_u.figures) == 1

    lin = _dose_demo(curve="linear")
    r_l = ks.stats.rcs_analysis(lin, "y", "x", family="logistic", knots=4, plot=False)
    p_l = float(str(r_l.metrics["p_nonlinear"]).replace("<", "").replace("*", ""))
    assert p_l > 0.05
    assert r_l.metrics["p_overall"] == "<0.001"      # 线性关联本身显著


def test_p_trend_matches_dose_response_and_keeps_reference_row():
    """等级暴露：P for trend 应显著、每级 OR 与构造一致，且表里保留参考水平行。"""
    _use_tmp_out()
    df = _dose_demo()
    r = ks.stats.linear_trend(df, "y", "grp", family="logistic",
                              scores=[1, 2, 3, 4], export="word,excel")
    assert r.metrics["p_trend"] == "<0.001"
    per = r.metrics["effect_per_level"]
    # 各组跨度约 17 个单位（Q1≤25、Q2 25–45、Q3 45–60、Q4>60），x 每单位 0.045
    # → 每升一级 OR ≈ exp(0.045×17)≈2.1
    assert 1.8 < per < 3.4
    assert r.metrics["n_levels"] == 4

    ce = r.tables["category_effect"]
    assert len(ce) == 4                              # 参考水平也在表里
    assert (ce["是否参考"] == "是").sum() == 1
    assert ce.loc[ce["是否参考"] == "是", "效应值"].iloc[0] == 1.0
    assert len(r.figures) == 1
    assert any(f.endswith(".xlsx") for f in r.metrics["files"])

    # 连续暴露：不画图，但要有解释文本
    r2 = ks.stats.linear_trend(df, "y", "x", family="logistic", plot=True)
    assert len(r2.figures) == 0                       # 连续暴露不出等级-效应图


def _hinge_demo(seed: int = 91, n: int = 1500, theta_true: float = 5.0) -> pd.DataFrame:
    """已知拐点的构造：x<5 平（每单位 +0.03），x≥5 陡（每单位 +0.9）。"""
    rng = np.random.default_rng(seed)
    x = np.round(np.clip(rng.gamma(5.0, 0.95, n), 0.6, 14), 2)
    lp = (-2.6 + 0.03 * np.minimum(x, theta_true)
          + 0.90 * np.maximum(x - theta_true, 0))
    y = rng.binomial(1, 1 / (1 + np.exp(-lp)))
    back = (-0.6 + 0.03 * np.minimum(x, theta_true)
            + 0.90 * np.maximum(x - theta_true, 0)) * 10 + rng.normal(0, 1.0, n)
    return pd.DataFrame({"y": y, "back": back, "x": x})


def test_threshold_recovers_hinge_and_reports_ci():
    """已知拐点 5.0：估计值应接近，且 Bootstrap CI 应盖住真值、两侧斜率方向相反。"""
    _use_tmp_out()
    df = _hinge_demo()
    r = ks.stats.threshold_analysis(df, "y", "x", family="logistic", n_boot=60,
                                    export="word,excel")
    t = r.tables["threshold"].iloc[0]
    assert abs(float(t["切点θ"]) - 5.0) < 0.9
    assert float(t["左段效应(每单位)"]) < float(t["右段效应(每单位)"])
    assert float(t["右段效应(每单位)"]) > 1.5          # exp(0.9)≈2.46
    lo, hi = [float(v) for v in t["θ 95%CI"].split("–")]
    assert lo <= 5.0 <= hi
    assert r.metrics["p_slope_diff"].startswith("<")
    figs = {Path(f).stem for f in r.figures}
    assert {"threshold", "smooth_curve"} <= figs
    assert any(f.endswith(".xlsx") for f in r.metrics["files"])


def test_threshold_accepts_glm_family_names_and_manual_breakpoints():
    """前端若把 gaussian/binomial 传进来不能 KeyError；给了候选切点就只能在候选里选。"""
    _use_tmp_out()
    df = _hinge_demo(seed=13)
    a = ks.stats.threshold_analysis(df, "back", "x", family="gaussian", n_boot=0, plot=False)
    b = ks.stats.threshold_analysis(df, "back", "x", family="linear", n_boot=0, plot=False)
    assert abs(float(a.tables["threshold"].iloc[0]["切点θ"])
               - float(b.tables["threshold"].iloc[0]["切点θ"])) < 1e-9
    c = ks.stats.threshold_analysis(df, "y", "x", family="binomial", n_boot=0, plot=False)
    assert c.metrics["p_slope_diff"] != "-"

    d = ks.stats.threshold_analysis(df, "y", "x", family="logistic", n_boot=0,
                                    breakpoints=[3.0, 5.0, 7.0], plot=False)
    assert float(d.tables["threshold"].iloc[0]["切点θ"]) in (3.0, 5.0, 7.0)


def _nri_demo(seed: int = 111, n: int = 600) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    x = rng.normal(0, 1, n)
    sig = lambda v: 1 / (1 + np.exp(-v))
    lp_old = -0.7 + 1.0 * x + rng.normal(0, 0.9, n)
    lp_new = lp_old + 0.9 * x + rng.normal(0, 0.3, n)
    y = (rng.random(n) < sig(lp_new)).astype(int)
    return pd.DataFrame({"y": y, "p_old": sig(lp_old).round(4),
                         "p_new": sig(lp_new).round(4)})


def test_nri_binary_matches_hand_computation_and_column_names():
    """NRI 必须等于手算的"病例上调−下调"与"对照下调−上调"；列名与数列两条路径一致。"""
    _use_tmp_out()
    df = _nri_demo()
    r = ks.stats.nri_idi(y="y", p_old="p_old", p_new="p_new", df=df, n_boot=200,
                         export="word,excel")
    cuts = [0.2, 0.4]

    def cat(p):
        return np.digitize(p, cuts, right=False)

    co, cn = cat(df["p_old"].to_numpy()), cat(df["p_new"].to_numpy())
    case = df["y"].to_numpy() == 1
    up, down = cn > co, cn < co
    nri_e = (up[case].mean() - down[case].mean())
    nri_ne = (down[~case].mean() - up[~case].mean())
    assert abs(r.metrics["nri"] - (nri_e + nri_ne)) < 1e-9
    lo, hi = r.metrics["nri_ci"]
    assert lo < r.metrics["nri"] < hi
    assert 0 < lo                                    # 新模型明显更好，CI 不含 0
    assert r.metrics["idi"] > 0

    arr = ks.stats.nri_idi(y=df["y"].to_numpy(), p_old=df["p_old"].to_numpy(),
                           p_new=df["p_new"].to_numpy(), n_boot=200)
    assert abs(arr.metrics["nri"] - r.metrics["nri"]) < 1e-12
    assert abs(arr.metrics["idi"] - r.metrics["idi"]) < 1e-12

    sm = r.tables["reclass_summary"].set_index("人群")
    assert int(sm.loc["病例（发生事件）", "风险上调"]) == int(up[case].sum())
    assert int(sm.loc["对照（未发生）", "风险下调"]) == int(down[~case].sum())
    assert {"reclass_all", "reclass_case", "reclass_control"} <= set(r.tables)
    assert len(r.figures) == 1
    assert any(f.endswith(".xlsx") for f in r.metrics["files"])


def test_nri_guards_bad_cuts_and_bad_probabilities():
    _use_tmp_out()
    df = _nri_demo(seed=7, n=200)
    for bad in ("0.4,0.2", "0.2,1.5"):
        try:
            ks.stats.nri_idi(y="y", p_old="p_old", p_new="p_new", df=df, cuts=bad, plot=True)
            raise AssertionError("非法切点应当报错")
        except ValueError as exc:
            assert "切点" in str(exc)
    bad = df.assign(p_new=df["p_new"] * 100)
    try:
        ks.stats.nri_idi(y="y", p_old="p_old", p_new="p_new", df=bad, plot=False)
        raise AssertionError("概率超出 0–1 应当报错")
    except ValueError as exc:
        assert "0–1" in str(exc)


def test_nri_survival_keeps_mask_consistent():
    """生存 NRI：t0 前被删失的人不能混进对照，重分类表与 n_control 必须对得上。"""
    _use_tmp_out()
    rng = np.random.default_rng(5)
    n = 500
    t = rng.uniform(1, 36, n).round(1)
    e = rng.binomial(1, 0.55, n)
    p_old = np.clip(rng.beta(5, 3, n), 0.01, 0.99).round(4)
    p_new = np.clip(p_old + rng.normal(0, 0.06, n), 0.01, 0.99).round(4)
    df = pd.DataFrame({"t": t, "e": e, "p_old": p_old, "p_new": p_new})

    r = ks.stats.nri_idi(time="t", event="e", p_old="p_old", p_new="p_new", df=df,
                         t0=24, cuts=[0.4, 0.6], n_boot=150)
    assert r.metrics["n_case"] + r.metrics["n_control"] <= len(df)
    ctrl = r.tables["reclass_control"]
    body = ctrl.drop(columns=["旧模型分层"]).to_numpy().sum()
    assert body == r.metrics["n_control"]
    case_tbl = r.tables["reclass_case"]
    assert case_tbl.drop(columns=["旧模型分层"]).to_numpy().sum() == r.metrics["n_case"]
    assert r.metrics["t0"] == 24.0


def _mi_demo(seed: int = 121, n: int = 400) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    age = rng.normal(60, 10, n).round(1)
    sex = np.where(rng.random(n) < 0.5, "男", "女")
    alb = np.clip(rng.normal(37, 4, n), 20, 50).round(1)
    crp = np.round(np.clip(rng.lognormal(1.0, 0.6, n), 0.2, 30), 2)
    lp = -1.5 + 0.03 * (age - 60) - 0.08 * (alb - 37) + 0.10 * (crp - 2.7) \
        + 0.3 * (sex == "男")
    y = rng.binomial(1, 1 / (1 + np.exp(-lp)))
    df = pd.DataFrame({"y": y, "age": age, "sex": sex, "alb": alb, "crp": crp})
    # 故意让"性别"这种字符串二分类也带缺失：早期会被当成数值做 logistic 插补而崩
    df.loc[df.sample(30, random_state=1).index, "sex"] = np.nan
    df.loc[df.sample(40, random_state=2).index, "alb"] = np.nan
    df.loc[df.sample(35, random_state=3).index, "crp"] = np.nan
    return df


def test_mice_handles_string_binary_with_missing():
    """字符串二分类（男/女）含缺失时必须能插补，且还原成原始标签。

    早期方法判定只看 nunique==2 就选 logistic，接着 pd.to_numeric("男") 得到全 NaN，
    logit_fit 直接 "SVD did not converge" —— 只要性别有缺失整个插补就崩。
    """
    from kunai_std.stats.missing import impute_mice

    _use_tmp_out()
    df = _mi_demo()
    out = impute_mice(df, ["y", "age", "sex", "alb", "crp"], m=2, max_iter=3)
    assert out["methods"]["sex"] == "logistic"
    d = out["datasets"][0]
    assert not d.isna().any().any()                       # 插补后不该再有缺失
    assert set(d["sex"].unique()) <= {"男", "女"}          # 标签被还原，不是 0/1
    assert d["sex"].isin(["男", "女"]).all()


def test_impute_and_pool_reports_comparison_and_single_dataset_pooling():
    """给了完整病例对照时也要能跑（单份数据的 Rubin 合并曾经直接索引报错）。"""
    from kunai_std.stats.missing import impute_and_pool, pool_estimates

    _use_tmp_out()
    df = _mi_demo()
    r = impute_and_pool(df, "y", ["age", "sex", "alb", "crp"], m=3, max_iter=3,
                        family="binomial", export="word,excel")
    assert "pooled" in r.tables and "comparison" in r.tables
    assert r.metrics["n_complete_case"] < len(df)
    comp = r.tables["comparison"]
    assert {"变量", "MI β", "完整病例 β", "相对变化"} <= set(comp.columns)
    assert len(comp) == 4                                  # 4 个自变量（不含截距）

    # 单份数据（完整病例）的合并：估计值必须等于普通回归
    cc = df.dropna()
    one = pool_estimates([cc], "y", ["age", "sex"], family="binomial")
    two = pool_estimates([cc, cc], "y", ["age", "sex"], family="binomial")
    assert abs(float(one.loc[one["变量"] == "age", "合并β"].iloc[0])
               - float(two.loc[two["变量"] == "age", "合并β"].iloc[0])) < 1e-12
    assert any(f.endswith(".xlsx") for f in r.metrics["files"])


def test_impute_and_pool_no_missing_matches_complete_case():
    """无缺失时插补不改变数据，MI 与完整病例的系数必须完全一致。"""
    from kunai_std.stats.missing import impute_and_pool

    _use_tmp_out()
    df = _mi_demo().dropna()
    r = impute_and_pool(df, "y", ["age", "sex", "alb"], m=3, max_iter=2,
                        family="binomial", plot=False)
    assert r.metrics["n_missing_cells"] == 0
    comp = r.tables["comparison"]
    for _, row in comp.iterrows():
        assert abs(float(row["MI β"]) - float(row["完整病例 β"])) < 1e-9
    assert any("无缺失" in w for w in r.warnings)

    try:
        impute_and_pool(df, "y", ["age"], family="poisson", plot=False)
        raise AssertionError("poisson 结局应报错")
    except ValueError as exc:
        assert "binomial" in str(exc) or "gaussian" in str(exc)


def _out_demo(seed: int = 131, n: int = 300) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    sbp = np.round(rng.normal(128, 12, n), 0)
    glu = np.round(rng.normal(5.4, 0.8, n), 2)
    egfr = np.round(np.clip(rng.normal(72, 15, n), 8, 130), 1)
    df = pd.DataFrame({"sbp": sbp, "glu": glu, "egfr": egfr})
    df.loc[7, "sbp"] = 999          # 录入错误
    df.loc[9, "glu"] = 88.8         # 单位错误
    df.loc[11, "egfr"] = -3         # 不可能值
    return df


def test_outlier_detection_reports_bounds_and_catches_entry_errors():
    """箱线法要给出判定区间，并且必须抓到 999/-3 这类硬错误。"""
    from kunai_std.stats.missing import detect_outliers

    _use_tmp_out()
    df = _out_demo()
    r = detect_outliers(df, ["sbp", "glu", "egfr"], method="boxplot", export="word,excel")
    s = r.tables["summary"].set_index("变量")
    assert {"判定下限", "判定上限", "异常值最小", "异常值最大"} <= set(r.tables["summary"].columns)
    assert s.loc["sbp", "判定上限"] < 999
    out = r.tables["outliers"]
    assert 999 in set(out.loc[out["变量"] == "sbp", "取值"])
    assert -3 in set(out.loc[out["变量"] == "egfr", "取值"])
    assert r.metrics["n_outlier_rows"] >= 3

    # MAD 更稳健：极端值把 SD 抬高后 z 法会漏检，MAD 不该漏
    z = detect_outliers(df, ["sbp"], method="z", plot=False)
    mad = detect_outliers(df, ["sbp"], method="mad", plot=False)
    assert 999.0 in set(z.tables["outliers"]["取值"])
    assert 999.0 in set(mad.tables["outliers"]["取值"])
    assert any("遮蔽" in w for w in z.warnings)


def test_outlier_mahalanobis_and_guards():
    from kunai_std.stats.missing import detect_outliers

    _use_tmp_out()
    df = _out_demo()
    r = detect_outliers(df, ["sbp", "glu", "egfr"], method="mahalanobis")
    assert "马氏距离" in r.tables["outliers"].columns
    assert r.metrics["n_outlier_values"] >= 1
    assert len(r.figures) == 1

    small = df.head(4)
    try:
        detect_outliers(small, ["sbp", "glu", "egfr"], method="mahalanobis", plot=False)
        raise AssertionError("行数不足应报错")
    except ValueError as exc:
        assert "完整行" in str(exc)


def test_winsorize_clips_to_quantiles_and_writes_data():
    """缩尾只改极端值：最小值被抬到分位点、样本量与中位数基本不变。"""
    from kunai_std.stats.missing import winsorize_report

    _use_tmp_out()
    df = _out_demo()
    r = winsorize_report(df, ["sbp", "glu"], limits="0.01,0.99", export="word,excel")
    s = r.tables["winsor_summary"].set_index("变量")
    assert s.loc["sbp", "缩尾后最大"] == s.loc["sbp", "上限值"]
    assert s.loc["sbp", "缩尾后最大"] < 999
    assert r.metrics["n_changed_values"] > 0
    assert len(r.figures) == 1
    path = r.metrics["winsorized_data"]
    assert Path(path).exists()
    back = pd.read_csv(path)
    assert len(back) == len(df)                        # 样本量不变（缩尾不删样本）
    assert back["sbp"].max() < 999

    try:
        winsorize_report(df, ["sbp"], limits="0.9,0.1", plot=False)
        raise AssertionError("乱序分位点应报错")
    except ValueError as exc:
        assert "分位点" in str(exc)
