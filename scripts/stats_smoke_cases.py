"""临床统计 84 个命令的验收矩阵。

每条给出：编号、能力入口、用哪个数据集、参数怎么填。
这里只放「配置」，执行逻辑在 ``scripts/stats_smoke.py``。

设计原则
--------
* **用 kunai 自带数据**：``kunai_std/examples/`` 下的 9 个示例表，不另外造主数据；
* **专有结构现场构造**：Meta / 网状 Meta / GBD / 预测概率数组这类命令，输入不是
  「一张临床表」，必须有对应结构（研究级效应量、多臂对照、事件-时间），
  由 ``prepare_*`` 现场生成，并在报告里注明「构造数据」；
* **不改原始数据**：需要额外列的（权重、start-stop、竞争状态）一律 ``.copy()``。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

EX = Path(__file__).resolve().parents[1] / "kunai_std" / "examples"


# ---------------------------------------------------------------------------
# 数据加载（只读一次，全部 .copy() 保护原表）
# ---------------------------------------------------------------------------
def _load(name: str) -> pd.DataFrame:
    return pd.read_csv(EX / name)


def datasets() -> dict[str, pd.DataFrame]:
    return {
        "CLIN": _load("clinical_demo.csv"),      # 180 例，分组/年龄/性别/BMI/CRP/结局/随访
        "TRIAL": _load("trial_demo.csv"),        # 200 例 RCT，基线-终点成对
        "LONG": _load("longitudinal_demo.csv"),  # 360 行 = 90 人 × 4 次访视
        "PRE": _load("prepost_demo.csv"),        # 180 例前后对照，3 方案
        "RATES": _load("rates_demo.csv"),        # 2 地区 × 4 年龄组 死亡数/人口数
        "RATING": _load("ratings_demo.csv"),     # 60 受试者 × 2 评价者
        "SCALE": _load("scale_demo.csv"),        # 400 × 8 量表条目
        "ITEMS": _load("items_demo.csv"),        # 120 × 8 量表条目
        "TRIPLES": _load("triples_demo.csv"),
    }


def build_meta_table() -> pd.DataFrame:
    """研究级效应量（8 项，log OR 与标准误）——Meta 三类命令的输入。"""
    return pd.DataFrame({
        "study": [f"Study{i}" for i in range(1, 9)],
        # effect 是 OR 本身：内部取 log 合并，所以必须为正；se 为 log 尺度标准误
        "effect": [1.52, 1.20, 1.92, 0.95, 1.36, 1.68, 1.09, 1.46],
        "se": [0.18, 0.22, 0.15, 0.28, 0.20, 0.17, 0.25, 0.19],
        "year": [2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023],
        "region": ["Asia", "Europe", "Asia", "America", "Europe", "Asia",
                   "America", "Europe"],
    })


def build_nma_table() -> pd.DataFrame:
    """网状 Meta 的闭环对照（A-B-C-A），6 项研究。"""
    return pd.DataFrame({
        "study": ["N1", "N2", "N3", "N4", "N5", "N6"],
        "treat1": ["A", "A", "B", "B", "C", "A"],
        "treat2": ["B", "C", "C", "A", "A", "B"],
        "effect": [1.35, 1.73, 1.25, 0.76, 0.61, 1.39],   # OR（正数）
        "se": [0.15, 0.19, 0.17, 0.16, 0.20, 0.14],
    })


def build_gbd_table() -> pd.DataFrame:
    """GBD Results Tool 导出的最小结构：location / year / val。"""
    rows = []
    for loc in ("China", "India"):
        for year in (2019, 2021):
            for cause in ("CKD", "DM"):
                rows.append({"location": loc, "year": year, "cause": cause,
                             "sex": "Both", "age": "All ages",
                             "measure": "Deaths", "metric": "Number",
                             "val": 1200 if cause == "CKD" else 800,
                             "lower": 1000, "upper": 1400})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 需要前置产物的命令（概率、匹配数据、拆分、数组类）
# ---------------------------------------------------------------------------
_CACHE: dict[str, object] = {}


def _fit_probs() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """两个 logistic 模型的预测概率：p_old（仅年龄）、p_new（年龄+CRP+高血压）。"""
    if "probs" in _CACHE:
        return _CACHE["probs"]  # type: ignore[return-value]
    from sklearn.linear_model import LogisticRegression

    df = datasets()["CLIN"]
    y = df["结局"].to_numpy()
    p_old = LogisticRegression(max_iter=2000).fit(
        df[["年龄"]], y).predict_proba(df[["年龄"]])[:, 1]
    p_new = LogisticRegression(max_iter=2000).fit(
        df[["年龄", "CRP", "高血压"]], y).predict_proba(
        df[["年龄", "CRP", "高血压"]])[:, 1]
    _CACHE["probs"] = (y, p_old, p_new)
    return y, p_old, p_new


def _split_clin() -> tuple[pd.DataFrame, pd.DataFrame]:
    """按 7:3 分层拆训练/验证，返回两份带 split_value 的表。"""
    if "split" in _CACHE:
        return _CACHE["split"]  # type: ignore[return-value]
    from kunai_std.stats.predflow import split_dataset

    df = datasets()["CLIN"].copy()
    res = split_dataset(df, ratio=0.7, seed=1234, strata="结局", save_files=False)
    out = df.copy()
    # split_dataset 支持写回 split_value；这里直接从返回的 metrics/表取不到时按种子复现
    if "split_value" not in out.columns:
        rng = np.random.default_rng(1234)
        out["split_value"] = np.where(rng.random(len(out)) < 0.7, "训练集", "验证集")
    tr = out[out["split_value"] == "训练集"].copy()
    va = out[out["split_value"] == "验证集"].copy()
    _CACHE["split"] = (tr, va)
    return tr, va


def _matched() -> pd.DataFrame:
    """PSM 匹配后的数据（带 _pair）——psm_reg / psm_surv 的输入。"""
    if "matched" in _CACHE:
        return _CACHE["matched"]  # type: ignore[return-value]
    from kunai_std.stats.psm_flow import psm_analysis

    res = psm_analysis(datasets()["CLIN"].copy(), treat="分组",
                       covariates=["年龄", "性别", "BMI", "CRP"], seed=42)
    path = res.metrics.get("matched_file")
    if path and Path(path).exists():
        m = pd.read_csv(path)
    else:  # 兜底：从结果表里还原不了就报错，不伪造
        raise RuntimeError("psm_flow 未导出 matched_data.csv，无法给 psm_reg/psm_surv 供数")
    _CACHE["matched"] = m
    return m


def _cox_count_df() -> pd.DataFrame:
    """计数过程格式：start-stop 区间（0→随访月）。"""
    df = datasets()["CLIN"].copy()
    df["start"] = 0.0
    df["stop"] = df["随访月"].astype(float)
    return df


def _competing_df() -> pd.DataFrame:
    """竞争风险：status 0=删失 / 1=主事件 / 2=竞争事件。"""
    df = datasets()["CLIN"].copy()
    rng = np.random.default_rng(7)
    status = df["结局"].astype(int).to_numpy()
    comp = (rng.random(len(df)) < 0.15) & (status == 0)
    status = np.where(comp, 2, status)
    df["status"] = status
    return df


def _survey_df() -> pd.DataFrame:
    """复杂抽样：加抽样权重与 PSU（中心即 PSU）。"""
    df = datasets()["CLIN"].copy()
    rng = np.random.default_rng(11)
    df["权重"] = np.round(rng.uniform(0.6, 2.2, len(df)), 3)
    return df


def _risk_score() -> np.ndarray:
    """生存评价用的风险评分：用 Cox 线性预测子。"""
    if "risk" in _CACHE:
        return _CACHE["risk"]  # type: ignore[noqa]
    import warnings

    from lifelines import CoxPHFitter

    df = datasets()["CLIN"].copy()
    cols = ["年龄", "CRP", "高血压", "评分"]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        cph = CoxPHFitter().fit(df[cols + ["随访月", "结局"]],
                                duration_col="随访月", event_col="结局")
        risk = cph.predict_partial_hazard(df[cols]).to_numpy()
    _CACHE["risk"] = risk
    return risk


def _three_line_input():
    """three_line 的 data 参数：优先吃 Result（能带标题/注释）。"""
    if "t1" in _CACHE:
        return _CACHE["t1"]
    from kunai_std.stats.table1 import table1

    res = table1(datasets()["CLIN"].copy(), by="分组", digits=2)
    _CACHE["t1"] = res
    return res


# ---------------------------------------------------------------------------
# 84 条配置
# ---------------------------------------------------------------------------
def cases() -> list[dict]:
    CL, TR, LG, PR = "CLIN", "TRIAL", "LONG", "PRE"
    RA, RT, SC = "RATES", "RATING", "SCALE"
    TIME, EVENT, GRP = "随访月", "结局", "分组"
    Y_BIN, Y_CONT, X = "结局", "住院天数", "CRP"
    COV = ["年龄", "性别", "BMI"]
    ITEMS8 = [f"Q{i}" for i in range(1, 9)]

    def c(cid, path, data=None, prep=None, **kw):
        entry = path if path.startswith("kunai_std") else f"kunai_std.stats.{path}"
        return {"id": cid, "entry": entry, "data": data,
                "prep": prep, "kw": kw, "note": ""}

    return [
        # ---- 基础描述（5）----
        c("table1", "table1:table1", CL, by=GRP, digits=2),
        c("batch", "compare:batch_compare", CL, by=GRP,
          vars=["年龄", "BMI", "CRP", "评分"]),
        c("quant", "compare:quant_compare", CL,
          vars=["年龄", "BMI", "CRP"], group=GRP),
        c("describe", "describe:describe_data", CL,
          vars=["年龄", "BMI", "CRP", "评分"], plot=True),
        c("three_line", "three_line:three_line_table", None, prep="three_line",
          title="表1 基线特征"),
        # ---- 数据操作（2）----
        c("merge", "merge:merge_datasets", None, prep="merge"),
        c("dataops", "dataops:dataops", CL, action="aggregate",
          by=GRP, vars=["年龄", "CRP"], funcs=("mean", "std", "count")),
        # ---- 假设检验 / 试验（5）----
        c("test", "hypothesis:hypothesis_test", CL, kind="t2", y="年龄", group=GRP),
        c("change", "trial:change_analysis", TR, group=GRP,
          baseline="基线收缩压", endpoint="终点收缩压"),
        c("prepost", "trial:prepost_analysis", PR,
          baseline="基线收缩压", followup="随访收缩压", group="干预方案"),
        c("rank", "ranks:multi_rank_test", CL,
          vars=["年龄", "BMI", "CRP"], group="分期"),
        c("rates", "rates:one_proportion_ci", None, prep="rates"),
        # ---- 纵向 / 轨迹（2）----
        c("mixed", "mixed:mixed_model", LG, y="评分", fixed=["随访月", GRP],
          group="患者编号"),
        c("trajectory", "trajectory:trajectory_lcga", LG, y="评分",
          time="随访月", subject="患者编号", k_range=(2, 3)),
        # ---- 相关 / 回归（10）----
        c("correlate", "correlation:corr_matrix", CL,
          cols=["年龄", "BMI", "CRP", "评分", "住院天数"]),
        c("scatter", "correlation:scatter_correlation", CL, x=X, y="评分"),
        c("linear", "linear:ols", CL, y=Y_CONT, xs=["年龄", X]),
        c("linear_adjust", "adjust:linear_adjusted", CL, y=Y_CONT, exposure=X,
          confounders=COV),
        c("logistic", "logistic:logit", CL, y=Y_BIN, xs=["年龄", X, "高血压"]),
        c("logistic_adjust", "adjust:logistic_adjusted", CL, y=Y_BIN, exposure=X,
          confounders=COV),
        c("uni_multivar", "uni:uni_multivar", CL, y=Y_BIN,
          candidates=["年龄", "性别", "BMI", X, "高血压"], family="logistic"),
        c("multimodel", "multimodel:multi_model_strategy", CL, y=Y_CONT, exposure=X,
          models=[["年龄"], ["年龄", "性别", "BMI"]]),
        c("adjust_cov", "adjust:adjust_covariates", CL, y=Y_BIN, exposure=X,
          covariates=COV),
        c("logistic_reg", "logistic_reg:logistic_regression", CL, y=Y_BIN,
          candidates=["年龄", X, "高血压"]),
        # ---- 生存（12）----
        c("survival", "survival:survival_analysis", CL, time=TIME, event=EVENT,
          group=GRP),
        c("km", "km:km_analysis", CL, time=TIME, event=EVENT, group=GRP),
        c("cox_reg", "survival:cox_regression", CL, time=TIME, event=EVENT,
          candidates=["年龄", X, "高血压"]),
        c("cox_adjust", "adjust:cox_adjusted", CL, time=TIME, event=EVENT,
          exposure=X, confounders=COV),
        c("cox_strata", "ph:cox_stratified", CL, time=TIME, event=EVENT,
          xs=["年龄", X], strata="中心"),
        c("cox_tv", "ph:cox_timevarying", CL, time=TIME, event=EVENT,
          xs=["年龄", X]),
        c("cox_count", "ph:cox_counting", None, prep="cox_count",
          start="start", stop="stop", event=EVENT, xs=["年龄", X]),
        c("zph", "ph:cox_zph", CL, time=TIME, event=EVENT, xs=["年龄", X]),
        c("lifetable", "survival:life_table_report", None, prep="lifetable"),
        c("cg_ph", "competing:competing_ph", None, prep="competing",
          time=TIME, event="status", xs=["年龄", X]),
        c("competing", "competing:competing_risk", None, prep="competing",
          time=TIME, status="status"),
        c("surveval", "survpred:survival_prediction", None, prep="surveval"),
        # ---- 倾向性评分（5）----
        c("psm", "psm:psm", CL, treat=GRP, covariates=COV + [X]),
        c("psm_flow", "psm_flow:psm_analysis", CL, treat=GRP,
          covariates=COV + [X], export=("csv",)),
        c("psm_reg", "psm_flow:psm_regression", None, prep="matched",
          y=Y_CONT, xs=["年龄", X], kind="linear"),
        c("psm_surv", "psm_flow:psm_survival", None, prep="matched",
          time=TIME, event=EVENT, xs=["年龄", X], kind="cox"),
        c("psm_km", "psm_flow:psm_km", CL, time=TIME, event=EVENT, treat=GRP,
          covariates=COV + [X]),
        # ---- 预测模型（12）----
        c("prediction", "prediction:prediction_model", None, prep="prediction"),
        c("calibration", "calibration:calibration_binary", None, prep="calibration"),
        c("nri", "nri_idi:nri_idi", None, prep="nri"),
        c("nomogram", "prediction:nomogram", CL, y=Y_BIN, xs=["年龄", X, "高血压"]),
        c("nomogram_ex", "nomogram_plus:nomogram_ex", CL, y=Y_BIN,
          xs=["年龄", X, "高血压"]),
        c("pred_split", "predflow:split_dataset", CL, ratio=0.7, seed=1234,
          strata=Y_BIN, save_files=False),
        c("sets_cmp", "predflow:compare_sets", None, prep="with_split"),
        c("screen", "predflow:train_screen", CL, y=Y_BIN,
          xs=["年龄", "性别", "BMI", X, "高血压"]),
        c("pred_fit", "predflow:fit_logistic_prediction", CL, y=Y_BIN,
          xs=["年龄", X, "高血压"]),
        c("pred_val", "predflow:validate_prediction", None, prep="pred_val",
          y=Y_BIN, xs=["年龄", X, "高血压"]),
        c("pred_flow", "predflow:prediction_flow", CL, y=Y_BIN,
          xs=["年龄", "性别", "BMI", X, "高血压"], ratio=0.7),
        c("penalized", "penalized:penalized_regression", CL, y=Y_BIN,
          xs=["年龄", "性别", "BMI", X], family="binomial"),
        c("vselect", "variable_selection:variable_selection", CL, y=Y_BIN,
          xs=["年龄", "性别", "BMI", X, "高血压"], family="logistic"),
        # ---- Cox 预测（3）----
        c("cox_pred_fit", "predflow:fit_cox_prediction", CL, time=TIME, event=EVENT,
          xs=["年龄", X, "高血压"], times=(12.0, 24.0, 36.0)),
        c("cox_pred_val", "predflow:validate_cox_prediction", None, prep="cox_pred_val",
          time=TIME, event=EVENT, xs=["年龄", X, "高血压"], times=(12.0, 24.0, 36.0)),
        c("cox_pred_flow", "predflow:cox_prediction_flow", CL, time=TIME, event=EVENT,
          xs=["年龄", "性别", X], ratio=0.7, times=(12.0, 24.0, 36.0)),
        c("nomogram_cox", "nomogram_plus:nomogram_cox", CL, time=TIME, event=EVENT,
          xs=["年龄", X], times=(12.0, 24.0, 36.0)),
        # ---- 效应修饰 / 非线性（4）----
        c("subgroup", "subgroup:subgroup_analysis", CL, outcome=Y_BIN, exposure=GRP,
          subgroups=["性别", "分期", "高血压"]),
        c("trend", "trend:rcs_analysis", CL, outcome=Y_CONT, exposure=X),
        c("threshold", "threshold:threshold_analysis", CL, outcome=Y_CONT,
          exposure=X, n_boot=100),
        c("forest", "forest:forest_plot_report", None, prep="forest"),
        # ---- 中介（1）----
        c("mediation", "mediation:mediation_analysis", CL, exposure=X,
          mediator="评分", outcome=Y_BIN, n_boot=200),
        # ---- 计数 / 聚类 / 降维（5）----
        c("poisson", "poisson:poisson_regression", CL, y=Y_CONT, xs=["年龄", X]),
        c("cluster", "cluster:cluster_analysis", CL,
          vars=["年龄", "BMI", X, "评分"]),
        c("discriminant", "discriminant:discriminant_analysis", CL, y=Y_BIN,
          xs=["年龄", X, "高血压"]),
        c("pca", "dimreduce:pca_analysis", CL,
          vars=["年龄", "BMI", X, "评分", "住院天数"]),
        c("multinom", "kunai_std.stats:multinom", CL, y="分期", xs=["年龄", X, "高血压"]),
        # ---- 量表（4）----
        c("scale", "kunai_std.stats:scale_analysis", SC, items=ITEMS8),
        c("reliability", "reliability:reliability", SC, items=ITEMS8),
        c("radv", "r_advanced:r_cfa_ordinal", "ITEMS",
          items=ITEMS8,
          structure={"F1": ITEMS8[:4], "F2": ITEMS8[4:]}),
        c("agreement", "diagnostic:agreement", None, prep="agreement"),
        # ---- 诊断 / 缺失 / 异常（4）----
        c("diagnostic", "diagnostic:diagnostic_test", CL, gold=Y_BIN, test=X),
        c("missing", "missing:missing_report", CL),
        c("outlier", "missing:detect_outliers", CL,
          cols=["年龄", "BMI", X], method="boxplot"),
        c("viz", "viz:viz", CL, kind="box", y="评分", by=GRP),
        # ---- 抽样 / 标准化（2）----
        c("survey", "survey:survey_regression", None, prep="survey",
          y="评分", xs=["年龄", X], weight="权重", strata="中心"),
        c("standardize", "standardize:rate_standardization", RA,
          cases="死亡数", population="人口数", strata="年龄组"),
        # ---- 样本量（1）----
        c("samplesize", "samplesize:sample_size", None, prep="samplesize",
          kind="proportions", p1=0.30, p2=0.15, power=0.8),
        # ---- Meta 四件套（4）----
        c("meta", "meta:meta_analysis", "META"),
        c("meta_bias", "meta_bias:meta_bias", "META"),
        c("meta_sens", "meta_bias:meta_sensitivity", "META", subgroup="region"),
        c("nma", "nma:network_meta", "NMA"),
        # ---- 公共数据库（1）----
        c("gbd", "kunai_std.datasets.public:gbd_read", "GBD_PATH"),
    ]


# ---------------------------------------------------------------------------
# 前置产物构造（key → callable(kwargs)）
# ---------------------------------------------------------------------------
def _with_split() -> dict:
    tr, va = _split_clin()
    df = pd.concat([tr, va], ignore_index=True)
    return {"df": df}


def _pred_val_kw() -> dict:
    tr, va = _split_clin()
    return {"train": tr, "valid": va, "test": None}


def _cox_pred_val_kw() -> dict:
    tr, va = _split_clin()
    return {"train": tr, "valid": va, "test": None}


def _prediction_kw() -> dict:
    y, _, p_new = _fit_probs()
    return {"y": y, "prob": p_new}


def _calibration_kw() -> dict:
    y, _, p_new = _fit_probs()
    return {"y": y, "p": p_new}


def _nri_kw() -> dict:
    y, p_old, p_new = _fit_probs()
    return {"y": y, "p_old": p_old, "p_new": p_new}


def _surveval_kw() -> dict:
    df = datasets()["CLIN"]
    return {"time": df["随访月"].to_numpy(), "event": df["结局"].to_numpy(),
            "risk": _risk_score()}


def _agreement_kw() -> dict:
    """两名评价者的分类一致性：把连续评分按中位数二分为「异常/正常」。

    原表是连续评分（ICC 场景），而 agreement 做的是 Kappa——必须分类输入。
    这里按同一阈值二分，模拟「两位医师各自判断是否异常」，阈值写进注释以免误读。
    """
    r = datasets()["RATING"]
    cut = float(r["评价者A"].median())
    return {"test1": (r["评价者A"] > cut).astype(int).to_numpy(),
            "test2": (r["评价者B"] > cut).astype(int).to_numpy()}


def _lifetable_kw() -> dict:
    df = datasets()["CLIN"]
    return {"time": df["随访月"].to_numpy(), "event": df["结局"].to_numpy()}


def _rates_kw() -> dict:
    return {"successes": 48, "n": 180, "method": "wilson"}


def _samplesize_kw() -> dict:
    # kind 与设计参数都写在 case 的 kw 里（不同设计需要的参数不同），prep 只作占位
    return {}


def _forest_kw() -> dict:
    # 带 p 才能画出「显著/不显著」两种点的配色，也让右侧 P 列有内容
    return {"rows": [
        {"label": "年龄（每 10 岁）", "est": 0.62, "lo": 0.21, "hi": 1.03, "p": 0.003},
        {"label": "男性", "est": 0.28, "lo": -0.15, "hi": 0.71, "p": 0.210},
        {"label": "CRP（每 1 mg/L）", "est": 0.15, "lo": 0.06, "hi": 0.24, "p": 0.001},
        {"label": "高血压", "est": 0.44, "lo": 0.05, "hi": 0.83, "p": 0.028},
    ], "unit": "β"}


def _merge_kw() -> dict:
    cl = datasets()["CLIN"]
    extra = cl[["患者编号", "住院天数"]].copy()
    return {"frames": [cl.drop(columns=["住院天数"]), extra], "on": "患者编号"}


def _three_line_kw() -> dict:
    return {"data": _three_line_input(), "title": "表1 基线特征"}


PREPS = {
    "three_line": _three_line_kw,
    "merge": _merge_kw,
    "with_split": _with_split,
    "pred_val": _pred_val_kw,
    "cox_pred_val": _cox_pred_val_kw,
    "matched": lambda: {"matched": _matched()},
    "cox_count": lambda: {"df": _cox_count_df()},
    "competing": lambda: {"df": _competing_df()},
    "survey": lambda: {"df": _survey_df()},
    "surveval": _surveval_kw,
    "prediction": _prediction_kw,
    "calibration": _calibration_kw,
    "nri": _nri_kw,
    "agreement": _agreement_kw,
    "rates": _rates_kw,
    "lifetable": _lifetable_kw,
    "samplesize": _samplesize_kw,
    "forest": _forest_kw,
}
