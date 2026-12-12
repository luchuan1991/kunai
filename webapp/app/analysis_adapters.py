"""分析工作台适配器：把 medstat/medml 真实函数统一封装为
``adapter(df, params, out_dir) -> list[Artifact]``。

约定：
- 每个适配器只做「选列 → 调真实函数 → 落盘表格/图」三步，不重写统计算法；
- 落盘用 pandas ``to_excel``（openpyxl 引擎）与 matplotlib ``savefig``；
- 缺图（假设检验 P 值图、PSM Love 图、Cox HR 森林图）由本模块补画，属可视化补全；
- 所有绘图强制 ``Agg`` 后端，适配器可安全在子进程 worker 中运行。
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path
from typing import Any, Optional

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

# 中医任务图表含中文标签，配置 CJK 字体（Windows 常见中文字体，缺失则回退默认）。
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "SimSun", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

from .analysis_artifacts import Artifact  # noqa: E402
from .config import package_paths  # noqa: E402


# ---------------------------------------------------------------------------
# 通用落盘工具
# ---------------------------------------------------------------------------
def _out_dir(out_dir: str | Path) -> Path:
    p = Path(out_dir)
    p.mkdir(parents=True, exist_ok=True)
    return p


def _table_artifact(out_dir: Path, name: str) -> Artifact:
    p = out_dir / name
    return Artifact(name=name, kind="table", path=str(p), size=p.stat().st_size)


def _image_artifact(out_dir: Path, name: str) -> Artifact:
    p = out_dir / name
    return Artifact(name=name, kind="image", path=str(p), size=p.stat().st_size)


def _save_table(df: pd.DataFrame, out_dir: Path, name: str, sheet: str = "Sheet1") -> Artifact:
    path = out_dir / name
    df.to_excel(path, index=False, engine="openpyxl", sheet_name=sheet[:31])
    return _table_artifact(out_dir, name)


def _save_sheets(sheets: dict[str, pd.DataFrame], out_dir: Path, name: str) -> Artifact:
    path = out_dir / name
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for sheet_name, data in sheets.items():
            data.to_excel(writer, index=False, sheet_name=sheet_name[:31])
    return _table_artifact(out_dir, name)


def _save_current_fig(out_dir: Path, name: str) -> Artifact:
    """保存 matplotlib 当前图并关闭，返回 image Artifact。"""
    fig = plt.gcf()
    fig.savefig(out_dir / name, dpi=300, bbox_inches="tight")
    plt.close("all")
    return _image_artifact(out_dir, name)


def _existing_image(out_dir: Path, name: str) -> Optional[Artifact]:
    """真实函数已落盘的图片（若存在则登记为产物）。"""
    p = out_dir / name
    if p.exists():
        return _image_artifact(out_dir, name)
    return None


def _auto_numeric(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]


def _auto_categorical(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if not pd.api.types.is_numeric_dtype(df[c])]


def _sanitize(name: str) -> str:
    """清洗列名以兼容 lifelines（仅保留字母数字下划线）。"""
    return "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in str(name)) or "x"


_NOMOGRAM_MOD: Any = None


def _load_nomogram_module() -> Any:
    """按**文件路径**加载 medml 的 ``models/nomogram.py``，绕开 ``models`` 顶层名冲突。

    踩坑记录：``models`` 是多个分析包共用的顶层包名（medradiomics/models、
    medml/structured/multicenter_survival/src/models），谁先进 ``sys.path`` /
    谁先进 ``sys.modules`` 谁占位。一旦别的包先被 import，``from models.nomogram
    import ...`` 就 ModuleNotFoundError —— 外层 except 又会把它吞掉，表现成
    「HR 表和森林图都在，就少一张列线图」，非常难查（同一份代码，单独跑通过、
    整套测试跑失败，就是这么来的）。

    按路径直取的代价是要自己管模块缓存（见 ``_NOMOGRAM_MOD``），好处是与
    ``sys.path`` 顺序彻底解耦。
    """
    global _NOMOGRAM_MOD
    if _NOMOGRAM_MOD is not None:
        return _NOMOGRAM_MOD
    for root in package_paths():
        candidate = Path(root) / "models" / "nomogram.py"
        if candidate.is_file():
            spec = importlib.util.spec_from_file_location("kunai_models_nomogram", candidate)
            if spec is None or spec.loader is None:      # pragma: no cover - 防御式
                continue
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            _NOMOGRAM_MOD = module
            return module
    raise ImportError("未找到 models/nomogram.py（检查 packages/medml 是否完整）")


# ---------------------------------------------------------------------------
# 1. 描述统计 + 正态性
# ---------------------------------------------------------------------------
def run_descriptive(df: pd.DataFrame, params: dict[str, Any], out_dir: str) -> list[Artifact]:
    from descriptive_normality.describe import (
        categorical_summary,
        continuous_summary,
        plot_continuous_distributions,
    )
    from descriptive_normality.normality import qq_plot, shapiro_test

    o = _out_dir(out_dir)
    cont = params.get("continuous_cols") or _auto_numeric(df)
    cat = params.get("categorical_cols") or _auto_categorical(df)
    if not cont:
        raise ValueError("未提供连续变量，且数据中没有可自动识别的数值列。")

    cont_summary = continuous_summary(df, cont)
    cat_summary = categorical_summary(df, cat) if cat else pd.DataFrame()
    norm = shapiro_test(df, cont)

    tables = {"continuous_summary": cont_summary, "normality": norm}
    if not cat_summary.empty:
        tables["categorical_summary"] = cat_summary
    artifacts = [_save_sheets(tables, o, "descriptive_summary.xlsx")]

    plot_continuous_distributions(df, cont, save_path=str(o / "continuous_distributions.png"))
    plt.close("all")
    artifacts.append(_existing_image(o, "continuous_distributions.png"))
    qq_plot(df, cont, save_path=str(o / "qq_plot.png"))
    plt.close("all")
    artifacts.append(_existing_image(o, "qq_plot.png"))
    return [a for a in artifacts if a]


# ---------------------------------------------------------------------------
# 2. 三线表 Table1
# ---------------------------------------------------------------------------
def run_table1(df: pd.DataFrame, params: dict[str, Any], out_dir: str) -> list[Artifact]:
    from three_line_table_generator import ThreeLineTableGenerator

    o = _out_dir(out_dir)
    group = params.get("group_col")
    if not group or group not in df.columns:
        raise ValueError("三线表需要指定一个存在于数据中的分组变量。")
    gen = ThreeLineTableGenerator(
        df, group,
        continuous=params.get("continuous_cols") or None,
        categorical=params.get("categorical_cols") or None,
    )
    table = gen.generate_table(show_pvalues=True)
    artifacts = [_save_table(table, o, "table1.xlsx", sheet="Table1")]
    gen.visualize_distribution(output_dir=str(o))
    for img in ("continuous_distributions.png", "categorical_distributions.png"):
        a = _existing_image(o, img)
        if a:
            artifacts.append(a)
    return artifacts


# ---------------------------------------------------------------------------
# 3. 假设检验 + P 值条形图（补画）
# ---------------------------------------------------------------------------
def run_hypothesis(df: pd.DataFrame, params: dict[str, Any], out_dir: str) -> list[Artifact]:
    from hypothesis_testing.hypothesis import run_all

    o = _out_dir(out_dir)
    group = params.get("group_col")
    if not group or group not in df.columns:
        raise ValueError("假设检验需要指定分组变量。")
    result = run_all(df, group,
                     continuous_cols=params.get("continuous_cols"),
                     categorical_cols=params.get("categorical_cols"))
    if result.empty:
        raise ValueError("没有可检验的变量，请确认连续/分类变量选择。")
    artifacts = [_save_table(result, o, "hypothesis_tests.xlsx")]

    # 补画 P 值条形图（-log10(p)）
    plot_df = result[result["p_value"].notna()].copy()
    if not plot_df.empty:
        plot_df["neg_log10p"] = -np.log10(np.clip(plot_df["p_value"].astype(float), 1e-300, None))
        order = plot_df.sort_values("neg_log10p", ascending=True)
        fig, ax = plt.subplots(figsize=(9, max(3.5, 0.35 * len(order) + 1.2)))
        ax.barh(order["variable"].astype(str), order["neg_log10p"], color="#4C72B0")
        ax.axvline(-np.log10(0.05), color="#C44E52", ls="--", lw=1.2, label="p=0.05")
        ax.set_xlabel("-log10(p)")
        ax.set_title("Hypothesis Test P-values")
        ax.legend()
        fig.tight_layout()
        artifacts.append(_save_current_fig(o, "pvalue_bar.png"))
    return artifacts


# ---------------------------------------------------------------------------
# 4. 逻辑回归（单 + 多因素） + 森林图
# ---------------------------------------------------------------------------
def run_logistic(df: pd.DataFrame, params: dict[str, Any], out_dir: str) -> list[Artifact]:
    from logistic_regression.forest_plot import plot as forest_plot
    from logistic_regression.multivariate import fit as multi_fit
    from logistic_regression.univariate import fit as uni_fit

    o = _out_dir(out_dir)
    outcome = params.get("outcome")
    features = list(params.get("features") or [])
    if not outcome or outcome not in df.columns:
        raise ValueError("逻辑回归需要指定结局变量。")
    if not features:
        raise ValueError("逻辑回归需要至少一个自变量。")

    uni = uni_fit(df, outcome, features)
    multi = multi_fit(df, outcome, features)
    if uni.empty and multi.empty:
        raise ValueError("逻辑回归拟合失败，请确认结局变量为二分类。")
    uni = uni.assign(model="univariate")
    multi = multi.assign(model="multivariate")
    artifacts = [_save_sheets({"univariate": uni, "multivariate": multi}, o, "logistic_or.xlsx")]

    forest_df = multi if not multi.empty else uni
    if not forest_df.empty and {"OR", "CI_lower", "CI_upper"} <= set(forest_df.columns):
        forest_plot(forest_df, title="Logistic Regression Forest Plot",
                    save_path=str(o / "forest_plot.png"))
        plt.close("all")
        artifacts.append(_existing_image(o, "forest_plot.png"))
    return [a for a in artifacts if a]


# ---------------------------------------------------------------------------
# 5. Cox 回归（本期仅 HR 对比表；Nomogram 属 P1，见 docs/analysis-workbench-ARCH.md §8）
# ---------------------------------------------------------------------------
def run_cox(df: pd.DataFrame, params: dict[str, Any], out_dir: str) -> list[Artifact]:
    from lifelines import CoxPHFitter

    from cox_confounding.stepwise_models import fit_all

    o = _out_dir(out_dir)
    duration = params.get("duration")
    event = params.get("event")
    exposure = params.get("exposure")
    covariates = list(params.get("covariates") or [])
    for col in (duration, event, exposure):
        if not col or col not in df.columns:
            raise ValueError("Cox 回归需要 duration/event/exposure 三个有效列。")

    hr = fit_all(df, duration, event, exposure, covariates)
    if hr.empty:
        raise ValueError("Cox 回归拟合失败，请确认生存时间/事件/暴露列取值有效。")
    artifacts = [_save_table(hr, o, "cox_hr.xlsx")]

    # HR 森林图（补画）
    fig, ax = plt.subplots(figsize=(8.5, max(3.0, 0.55 * len(hr) + 1.2)))
    y = np.arange(len(hr))[::-1]
    hrs = hr["HR"].astype(float).values
    low = hr["ci_lower"].astype(float).values
    high = hr["ci_upper"].astype(float).values
    ax.errorbar(hrs, y, xerr=np.vstack([hrs - low, high - hrs]),
                fmt="o", ms=7, color="#4C72B0", ecolor="#4C72B0",
                elinewidth=1.5, capsize=4, zorder=3)
    ax.axvline(1.0, color="#C44E52", ls="--", lw=1.2)
    ax.set_yticks(y)
    ax.set_yticklabels(hr["model"].astype(str))
    ax.set_xscale("log")
    ax.set_xlabel("Hazard Ratio (95% CI)")
    ax.set_title("Cox Regression HR Forest Plot")
    ax.grid(axis="x", ls=":", alpha=0.5)
    fig.tight_layout()
    artifacts.append(_save_current_fig(o, "cox_forest.png"))

    # Nomogram（medml survival：lifelines 拟合 -> create_cox_nomogram -> plot_nomogram）
    try:
        mod = _load_nomogram_module()
        create_cox_nomogram, plot_nomogram = mod.create_cox_nomogram, mod.plot_nomogram

        cols = [duration, event, exposure] + covariates
        sub = df[cols].dropna()
        rename = {}
        for c in cols:
            clean = _sanitize(c)
            if clean != str(c):
                rename[str(c)] = clean
        if rename:
            sub = sub.rename(columns=rename)
        dur_s, evt_s, exp_s = _sanitize(duration), _sanitize(event), _sanitize(exposure)
        cov_s = [_sanitize(c) for c in covariates]
        if len(sub) >= 10 and sub[exp_s].nunique() >= 2:
            cph = CoxPHFitter()
            cph.fit(sub[[dur_s, evt_s, exp_s] + cov_s], duration_col=dur_s, event_col=evt_s)
            feature_names = [exp_s] + cov_s
            nomogram_data = create_cox_nomogram(cph, feature_names)
            if nomogram_data:
                try:
                    fig = plot_nomogram(nomogram_data)
                    fig.savefig(o / "nomogram.png", dpi=300, bbox_inches="tight")
                    plt.close("all")
                except Exception:  # noqa: BLE001 —— medml 对数轴绘制缺陷，回退补画
                    plt.close("all")
                    _draw_nomogram_fallback(nomogram_data, o)
                artifacts.append(_existing_image(o, "nomogram.png"))
    except Exception as exc:  # noqa: BLE001 —— Nomogram 失败不影响 HR 表
        # 不静默：列线图缺失属于「结果看着正常、少了一张图」，worker 日志里必须留痕，
        # 否则只能靠对照教程截图才发现。
        print(f"[warn] Cox 列线图未生成：{type(exc).__name__}: {exc}", file=sys.stderr)

    return [a for a in artifacts if a]


def _draw_nomogram_fallback(nomogram_data: dict, out_dir: Path) -> None:
    """medml plot_nomogram 的对数轴在混合符号系数下会崩，这里补画一个等效条形列线图。"""
    features = list(nomogram_data.keys())
    points = [nomogram_data[f]["points"] for f in features]
    hrs = [nomogram_data[f]["hazard_ratio"] for f in features]
    y = np.arange(len(features))[::-1]
    fig, ax = plt.subplots(figsize=(10, max(3.5, 0.6 * len(features) + 2)))
    ax.barh(y, points, color="lightblue", edgecolor="black")
    ax.set_yticks(y)
    ax.set_yticklabels(features)
    ax.set_xlabel("Points")
    ax.set_title("Cox Regression Nomogram (Points per factor)")
    for i, (pt, hr) in enumerate(zip(points, hrs)):
        ax.text(pt + max(points) * 0.02, y[i], f"  {pt:.1f} pts · HR={float(hr):.2f}",
                va="center", ha="left", fontsize=8)
    fig.tight_layout()
    fig.savefig(out_dir / "nomogram.png", dpi=300, bbox_inches="tight")
    plt.close("all")


# ---------------------------------------------------------------------------
# 6. KM 生存曲线 + Log-rank + 中位生存
# ---------------------------------------------------------------------------
def run_km(df: pd.DataFrame, params: dict[str, Any], out_dir: str) -> list[Artifact]:
    from survival_analysis.km import fit_and_plot, median_survival
    from survival_analysis.logrank import test as logrank_test

    o = _out_dir(out_dir)
    duration = params.get("duration")
    event = params.get("event")
    group = params.get("group") or None

    fig = fit_and_plot(df, duration=duration, event=event, group=group,
                       filename=str(o / "km_curve.png"))
    plt.close("all")
    artifacts = [_existing_image(o, "km_curve.png")]

    median = median_survival(df, duration=duration, event=event, group=group)
    sheets: dict[str, pd.DataFrame] = {"median_survival": median}
    if group:
        logrank = logrank_test(df, duration=duration, event=event, group=group)
        sheets["logrank"] = logrank
    artifacts.append(_save_sheets(sheets, o, "km_results.xlsx"))
    return [a for a in artifacts if a]


# ---------------------------------------------------------------------------
# 7. PSM 倾向匹配 + Love 图（补画）
# ---------------------------------------------------------------------------
def run_psm(df: pd.DataFrame, params: dict[str, Any], out_dir: str) -> list[Artifact]:
    from propensity_score_matching.balance import run_psm

    o = _out_dir(out_dir)
    treatment = params.get("treatment")
    covariates = list(params.get("covariates") or [])
    if not treatment or treatment not in df.columns:
        raise ValueError("PSM 需要处理变量（0/1）。")
    if not covariates:
        raise ValueError("PSM 需要至少一个协变量。")
    caliper = params.get("caliper") if params.get("caliper") not in (None, "") else None
    ratio = int(params.get("ratio") or 1)

    res = run_psm(df, treatment, covariates, caliper=caliper, ratio=ratio)
    balance = res["balance"]
    artifacts = [_save_table(balance, o, "psm_balance.xlsx")]

    # Love 图（补画）
    if not balance.empty:
        fig, ax = plt.subplots(figsize=(8.5, max(3.5, 0.45 * len(balance) + 1.5)))
        y = np.arange(len(balance))[::-1]
        ax.scatter(balance["SMD_before"], y, marker="o", s=60, label="Before matching", color="#C44E52")
        ax.scatter(balance["SMD_after"], y, marker="o", s=60, label="After matching", color="#4C72B0")
        for i, (b, a) in enumerate(zip(balance["SMD_before"], balance["SMD_after"])):
            ax.plot([b, a], [y[i], y[i]], color="#66728c", lw=0.8)
        ax.axvline(0.1, color="gray", ls="--", lw=1.2, label="SMD=0.1")
        ax.set_yticks(y)
        ax.set_yticklabels(balance["covariate"].astype(str))
        ax.set_xlabel("Standardized Mean Difference")
        ax.set_title("Covariate Balance (Love Plot)")
        ax.legend()
        fig.tight_layout()
        artifacts.append(_save_current_fig(o, "love_plot.png"))
    return artifacts


# ---------------------------------------------------------------------------
# 8. 亚组森林图
# ---------------------------------------------------------------------------
def run_subgroup(df: pd.DataFrame, params: dict[str, Any], out_dir: str) -> list[Artifact]:
    from subgroup_forest_plot.forest_plot import forest_plot
    from subgroup_forest_plot.subgroup import subgroup_analysis

    o = _out_dir(out_dir)
    outcome = params.get("outcome")
    treatment = params.get("treatment")
    subgroup_var = params.get("subgroup_var")
    covariates = list(params.get("covariates") or [])
    for col in (outcome, treatment, subgroup_var):
        if not col or col not in df.columns:
            raise ValueError("亚组分析需要 outcome/treatment/subgroup_var 三个有效列。")
    if treatment == outcome:
        raise ValueError("处理变量不能与结局变量相同，请选择不同的二分类暴露变量。")

    results = subgroup_analysis(df, outcome, treatment, subgroup_var, covariates)
    inter = pd.DataFrame([{
        "p_interaction": results.attrs.get("p_interaction"),
        "lr_stat": results.attrs.get("lr_stat"),
        "df_interaction": results.attrs.get("df_interaction"),
    }])
    artifacts = [_save_sheets({"subgroup_or": results, "interaction": inter}, o, "subgroup.xlsx")]

    fig = forest_plot(results, save_path=str(o / "subgroup_forest.png"),
                      title="Subgroup Forest Plot")
    plt.close("all")
    artifacts.append(_existing_image(o, "subgroup_forest.png"))
    return [a for a in artifacts if a]


# ---------------------------------------------------------------------------
# ML 公共预处理
# ---------------------------------------------------------------------------
def _ml_prepare(df: pd.DataFrame, label: str, features: list[str], model_names: list[str]):
    from custom.components.comp1 import create_clf_model, fillna, normalize_df, split_dataset

    if label not in df.columns:
        raise ValueError(f"标签列 '{label}' 不存在。")
    missing = [f for f in features if f not in df.columns]
    if missing:
        raise ValueError(f"特征列不存在: {missing}")
    X = fillna(df[features])
    X = normalize_df(X)
    y = df[label].values.ravel()
    if len(np.unique(y)) < 2:
        raise ValueError("标签列必须为二分类（至少两个水平）。")
    models = create_clf_model(model_names)
    X_tr, X_te, y_tr, y_te = split_dataset(X, y, test_size=0.2, random_state=0)
    return X, y, models, X_tr, X_te, y_tr, y_te


def _importance_artifact(model, features: list[str], out_dir: Path, topn: Optional[int], name: str) -> tuple[Artifact, pd.DataFrame]:
    """复用 plot_feature_importance 出图（svg）并另存 png，返回 (png Artifact, 排序表)。"""
    from custom.components.comp1 import plot_feature_importance

    if hasattr(model, "feature_importances_"):
        imp = np.asarray(model.feature_importances_).ravel()
    elif hasattr(model, "coef_"):
        coef = np.asarray(model.coef_)
        imp = np.abs(coef).mean(axis=0) if (coef.ndim == 2 and coef.shape[0] > 1) else np.abs(coef).ravel()
    else:
        imp = np.full(len(features), np.nan)
    if len(imp) != len(features):
        imp = imp[: len(features)]
    rank = pd.DataFrame({"feature": features, "importance": imp}).sort_values(
        "importance", ascending=False).reset_index(drop=True)

    plot_feature_importance(model, features, save_dir=str(out_dir), topn=topn, prefix="")
    plt.gcf().savefig(out_dir / name, dpi=300, bbox_inches="tight")
    plt.close("all")
    svg = out_dir / "feature_importance.svg"
    if svg.exists():
        try:
            svg.unlink(missing_ok=True)
        except OSError:
            # 沙箱 safe-delete 在真实运行路径（var/analysis）下可能 fail-closed 抛 OSError，
            # 临时 svg 清理失败绝不能让任务失败。
            pass
    return _existing_image(out_dir, name), rank


# ---------------------------------------------------------------------------
# 9. 特征筛选
# ---------------------------------------------------------------------------
def run_ml_feature_select(df: pd.DataFrame, params: dict[str, Any], out_dir: str) -> list[Artifact]:
    from sklearn.ensemble import RandomForestClassifier

    from custom.components.comp1 import analysis_features, lasso_cv_coefs, select_feature

    o = _out_dir(out_dir)
    label = params.get("label")
    features = list(params.get("features") or [])
    topn = int(params.get("topn") or 10)
    threshold = float(params.get("threshold") if params.get("threshold") not in (None, "") else 0.9)

    X, y, _, _, _, _, _ = _ml_prepare(df, label, features, ["RandomForest"])

    pvalues = analysis_features(pd.DataFrame(X, columns=features), y)
    corr = pd.DataFrame(X, columns=features).corr()
    selected = select_feature(corr, threshold=threshold, topn=topn)
    try:
        best_alpha = lasso_cv_coefs(X, y)
    except Exception:  # noqa: BLE001
        best_alpha = float("nan")

    summary = pd.DataFrame({
        "feature": features,
        "selected": [f in selected for f in features],
        "univariate_pvalue": pvalues.set_index("feature_name")["pvalue"].reindex(features).values,
    })
    summary = pd.concat([summary, pd.DataFrame([{
        "feature": "__LASSO_best_alpha__", "selected": None,
        "univariate_pvalue": best_alpha}])], ignore_index=True)

    artifacts = [_save_table(summary, o, "feature_selection.xlsx")]

    rf = RandomForestClassifier(n_estimators=100, random_state=0)
    rf.fit(X, y)
    img, rank = _importance_artifact(rf, features, o, topn, "feature_importance.png")
    if img:
        artifacts.append(img)
    if not rank.empty:
        artifacts.append(_save_table(rank, o, "feature_importance_rank.xlsx"))
    return artifacts


# ---------------------------------------------------------------------------
# 10. 结构化建模（多模型 ROC）
# ---------------------------------------------------------------------------
def run_ml_model(df: pd.DataFrame, params: dict[str, Any], out_dir: str) -> list[Artifact]:
    from sklearn.metrics import roc_auc_score

    from custom.components.comp1 import draw_roc

    o = _out_dir(out_dir)
    label = params.get("label")
    features = list(params.get("features") or [])
    model_names = list(params.get("models") or ["LR", "RandomForest"])
    test_size = float(params.get("test_size") if params.get("test_size") not in (None, "") else 0.2)
    random_state = int(params.get("random_state") if params.get("random_state") not in (None, "") else 0)

    if not features:
        raise ValueError("建模需要至少一个特征列。")

    from custom.components.comp1 import create_clf_model, fillna, normalize_df, split_dataset

    X = normalize_df(fillna(df[features]))
    y = df[label].values.ravel()
    if len(np.unique(y)) < 2:
        raise ValueError("标签列必须为二分类。")
    models = create_clf_model(model_names)
    X_tr, X_te, y_tr, y_te = split_dataset(X, y, test_size=test_size, random_state=random_state)

    perf_rows = []
    scores: list[np.ndarray] = []
    pred_table = pd.DataFrame({"true_label": y_te})
    for name, model in models.items():
        model.fit(X_tr, y_tr)
        score = model.predict_proba(X_te)[:, 1]
        scores.append(score)
        pred_table[f"{name}_prob"] = score
        pred_table[f"{name}_pred"] = (score >= 0.5).astype(int)
        perf_rows.append({
            "model": name,
            "auc": round(float(roc_auc_score(y_te, score)), 4),
            "accuracy": round(float((pred_table[f"{name}_pred"] == y_te).mean()), 4),
        })

    artifacts = [
        _save_table(pd.DataFrame(perf_rows), o, "model_performance.xlsx"),
        _save_table(pred_table, o, "predictions.xlsx"),
    ]

    draw_roc([y_te] * len(scores), scores, labels=model_names, title="Model ROC Comparison")
    artifacts.append(_save_current_fig(o, "roc_curve.png"))
    return artifacts


# ---------------------------------------------------------------------------
# 11. 模型评估（AUC/ROC/灵敏度特异度/校准）
# ---------------------------------------------------------------------------
def run_ml_evaluate(df: pd.DataFrame, params: dict[str, Any], out_dir: str) -> list[Artifact]:
    from custom.components.comp1 import draw_calibration, draw_roc
    from custom.components.metrics import analysis_pred_binary

    o = _out_dir(out_dir)
    label = params.get("label")
    features = list(params.get("features") or [])
    model_name = params.get("model") or "RandomForest"

    _, _, _, X_tr, X_te, y_tr, y_te = _ml_prepare(df, label, features, [model_name])
    from custom.components.comp1 import create_clf_model

    model = create_clf_model([model_name])[model_name]
    model.fit(X_tr, y_tr)
    score = model.predict_proba(X_te)[:, 1]

    acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(y_te, score)
    metrics = pd.DataFrame([{
        "model": model_name, "accuracy": acc, "auc": auc,
        "auc_ci_low": ci[0], "auc_ci_high": ci[1],
        "sensitivity": tpr, "specificity": tnr, "ppv": ppv, "npv": npv,
        "precision": precision, "recall": recall, "f1": f1, "threshold": thres,
    }])
    artifacts = [_save_table(metrics, o, "evaluation_metrics.xlsx")]

    draw_roc([y_te], [score], labels=[model_name], title="ROC Curve")
    artifacts.append(_save_current_fig(o, "roc_curve.png"))

    draw_calibration([score], y_test=[y_te], model_names=[model_name])
    artifacts.append(_save_current_fig(o, "calibration_curve.png"))
    return artifacts


# ---------------------------------------------------------------------------
# 12. 模型可解释性（特征重要性，SHAP 已降级）
# ---------------------------------------------------------------------------
def run_ml_interpretability(df: pd.DataFrame, params: dict[str, Any], out_dir: str) -> list[Artifact]:
    o = _out_dir(out_dir)
    label = params.get("label")
    features = list(params.get("features") or [])
    model_name = params.get("model") or "RandomForest"
    topn = int(params.get("topn") or 20) if params.get("topn") not in (None, "") else None

    from custom.components.comp1 import create_clf_model

    X, y, _, X_tr, _, y_tr, _ = _ml_prepare(df, label, features, [model_name])
    model = create_clf_model([model_name])[model_name]
    model.fit(X_tr, y_tr)

    img, rank = _importance_artifact(model, features, o, topn, "feature_importance.png")
    artifacts = []
    if img:
        artifacts.append(img)
    if not rank.empty:
        artifacts.append(_save_table(rank, o, "feature_importance_rank.xlsx"))
    if not artifacts:
        raise ValueError("所选模型不支持特征重要性（需树模型或线性模型）。")
    return artifacts


# ---------------------------------------------------------------------------
# 中医统计（tcm track）：选列 -> 调 medtcm -> matplotlib 落盘 PNG + xlsx
# ---------------------------------------------------------------------------
def _tcm_herb_col(df: pd.DataFrame, params: dict[str, Any]) -> str:
    col = params.get("herb_col")
    if not col or col not in df.columns:
        raise ValueError("中医统计需要指定一个存在于数据中的「中药列」。")
    return col


def _tcm_bar(labels: list[str], values: list[int], title: str, out_dir: Path, name: str,
             horizontal: bool = False) -> Artifact:
    """通用柱状图（空数据时画占位说明）。"""
    fig, ax = plt.subplots(figsize=(9, max(3.2, 0.4 * len(labels) + 1.6)))
    if not labels:
        ax.text(0.5, 0.5, "无数据（所选中药未命中属性库）", ha="center", va="center",
                transform=ax.transAxes, color="#66728c")
        ax.axis("off")
    elif horizontal:
        order = np.argsort(values)
        ax.barh([labels[i] for i in order], [values[i] for i in order], color="#4C72B0")
        ax.set_xlabel("count")
    else:
        ax.bar(labels, values, color="#4C72B0")
        ax.set_ylabel("count")
        ax.set_xticks(range(len(labels)))
        ax.set_xticklabels(labels, rotation=45, ha="right", fontsize=8)
    ax.set_title(title)
    fig.tight_layout()
    return _save_current_fig(out_dir, name)


def _tcm_pie(labels: list[str], values: list[int], title: str, out_dir: Path, name: str) -> Artifact:
    fig, ax = plt.subplots(figsize=(7, 6))
    if not labels:
        ax.text(0.5, 0.5, "无数据（所选中药未命中属性库）", ha="center", va="center",
                transform=ax.transAxes, color="#66728c")
        ax.axis("off")
    else:
        ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90,
               colors=plt.cm.Set3.colors[: len(labels)])
        ax.axis("equal")
    ax.set_title(title)
    fig.tight_layout()
    return _save_current_fig(out_dir, name)


def _tcm_radar(categories: list[str], values: list[int], title: str, out_dir: Path, name: str) -> Artifact:
    """雷达图（四气/五味/归经多值展开计数）。"""
    fig = plt.figure(figsize=(6.5, 6.5))
    ax = fig.add_subplot(111, polar=True)
    if not categories:
        ax.text(0.5, 0.5, "无数据（所选中药未命中属性库）", ha="center", va="center",
                transform=ax.transAxes, color="#66728c")
        ax.set_axis_off()
    else:
        n = len(categories)
        angles = np.linspace(0, 2 * np.pi, n, endpoint=False).tolist()
        vals = values + values[:1]
        angles_closed = angles + angles[:1]
        ax.plot(angles_closed, vals, color="#4C72B0", linewidth=1.6)
        ax.fill(angles_closed, vals, color="#4C72B0", alpha=0.25)
        ax.set_xticks(angles)
        ax.set_xticklabels(categories, fontsize=9)
        ax.set_yticklabels([])
    ax.set_title(title, pad=18)
    fig.tight_layout()
    return _save_current_fig(out_dir, name)


def _tcm_freq_chart(freq: pd.DataFrame, out_dir: Path) -> Artifact:
    labels = [str(x) for x in freq["herb"].head(30)]
    values = [int(x) for x in freq["count"].head(30)]
    return _tcm_bar(labels, values, "中药频次 Top30", out_dir, "frequency_bar.png", horizontal=True)


def run_tcm_freq(df: pd.DataFrame, params: dict[str, Any], out_dir: str) -> list[Artifact]:
    from medtcm import herb_frequency

    o = _out_dir(out_dir)
    herb_col = _tcm_herb_col(df, params)
    freq = herb_frequency(df, herb_col)
    artifacts = [_save_table(freq, o, "herb_frequency.xlsx")]
    artifacts.append(_tcm_freq_chart(freq, o))
    return artifacts


def run_tcm_property(df: pd.DataFrame, params: dict[str, Any], out_dir: str) -> list[Artifact]:
    from medtcm import load_herb, property_distribution

    o = _out_dir(out_dir)
    herb_col = _tcm_herb_col(df, params)
    herb_df = load_herb()
    dist = property_distribution(df, herb_col, herb_df)

    sheets: dict[str, pd.DataFrame] = {}
    for key, frame in dist.items():
        frame = frame.rename(columns={"item": key, "count": "count"})
        sheets[key] = frame
    artifacts = [_save_sheets(sheets, o, "herb_property.xlsx")]

    qi = dist["four_qi"]
    fl = dist["five_flavor"]
    me = dist["meridian"]
    artifacts.append(_tcm_pie(qi["item"].tolist(), qi["count"].tolist(), "四气分布", o, "four_qi_pie.png"))
    artifacts.append(_tcm_radar(qi["item"].tolist(), qi["count"].tolist(), "四气雷达", o, "four_qi_radar.png"))
    artifacts.append(_tcm_pie(fl["item"].tolist(), fl["count"].tolist(), "五味分布", o, "five_flavor_pie.png"))
    artifacts.append(_tcm_radar(fl["item"].tolist(), fl["count"].tolist(), "五味雷达", o, "five_flavor_radar.png"))
    artifacts.append(_tcm_radar(me["item"].tolist(), me["count"].tolist(), "归经雷达", o, "meridian_radar.png"))
    artifacts.append(_tcm_bar(me["item"].tolist(), me["count"].tolist(), "归经分布", o, "meridian_bar.png"))
    return artifacts


def run_tcm_effect(df: pd.DataFrame, params: dict[str, Any], out_dir: str) -> list[Artifact]:
    from medtcm import effect_distribution, load_herb

    o = _out_dir(out_dir)
    herb_col = _tcm_herb_col(df, params)
    herb_df = load_herb()
    eff = effect_distribution(df, herb_col, herb_df)
    artifacts = [_save_table(eff, o, "effect_distribution.xlsx")]
    artifacts.append(_tcm_bar(eff["effect_class"].tolist(), eff["count"].tolist(),
                              "功效分类统计", o, "effect_bar.png"))
    artifacts.append(_tcm_pie(eff["effect_class"].tolist(), eff["count"].tolist(),
                              "功效分类占比", o, "effect_pie.png"))
    return artifacts


def run_tcm_assoc(df: pd.DataFrame, params: dict[str, Any], out_dir: str) -> list[Artifact]:
    from medtcm import apriori_rules, cooccurrence_network, plot_network

    o = _out_dir(out_dir)
    formula_col = params.get("formula_col")
    herb_col = _tcm_herb_col(df, params)
    if not formula_col or formula_col not in df.columns:
        raise ValueError("关联规则需要指定「方剂/处方列」。")
    min_support = float(params.get("min_support") if params.get("min_support") not in (None, "") else 0.1)
    min_confidence = float(params.get("min_confidence") if params.get("min_confidence") not in (None, "") else 0.5)

    freq, rules = apriori_rules(df, formula_col, herb_col, min_support=min_support,
                                min_confidence=min_confidence)

    # 简化 itemsets 列（frozenset -> 顿号连接），便于落盘
    def _join_itemsets(itemsets):
        return "、".join(sorted(itemsets)) if hasattr(itemsets, "__iter__") else str(itemsets)

    freq_out = freq.copy()
    freq_out["itemsets"] = freq_out["itemsets"].map(_join_itemsets)
    rules_out = rules.copy()
    for col in ("antecedents", "consequents"):
        if col in rules_out.columns:
            rules_out[col] = rules_out[col].map(_join_itemsets)

    sheets: dict[str, pd.DataFrame] = {"frequent_itemsets": freq_out, "rules": rules_out}
    artifacts = [_save_sheets(sheets, o, "apriori_rules.xlsx")]

    edges = cooccurrence_network(df, formula_col, herb_col, min_count=2, top_n=100)
    plot_network(edges, o / "herb_network.png")
    artifacts.append(_existing_image(o, "herb_network.png"))
    return [a for a in artifacts if a]


def run_tcm_cluster(df: pd.DataFrame, params: dict[str, Any], out_dir: str) -> list[Artifact]:
    from medtcm import (
        cooccurrence_cluster,
        cooccurrence_distance,
        cooccurrence_matrix,
        hierarchical_cluster,
        plot_dendrogram,
    )

    o = _out_dir(out_dir)
    formula_col = params.get("formula_col")
    herb_col = _tcm_herb_col(df, params)
    if not formula_col or formula_col not in df.columns:
        raise ValueError("聚类需要指定「方剂/处方列」。")
    method = params.get("method") or "average"
    top_n = int(params.get("top_n") if params.get("top_n") not in (None, "") else 30)

    clusters = cooccurrence_cluster(df, formula_col, herb_col, min_count=2)
    artifacts = [_save_table(clusters, o, "cooccurrence_clusters.xlsx")]

    # 树状图：取出现频次最高的 top_n 味药做层次聚类
    matrix = cooccurrence_matrix(df, formula_col, herb_col)
    counts = matrix.sum(axis=0).sort_values(ascending=False)
    keep = [c for c in counts.head(top_n).index]
    if len(keep) >= 2:
        sub = matrix[keep]
        dist = cooccurrence_distance(sub)
        try:
            Z = hierarchical_cluster(dist, method=method)
            plot_dendrogram(Z, keep, o / "herb_dendrogram.png")
            artifacts.append(_existing_image(o, "herb_dendrogram.png"))
        except Exception:  # noqa: BLE001 - 距离矩阵退化时聚类失败，仍保留共现组合表
            pass
    return [a for a in artifacts if a]
