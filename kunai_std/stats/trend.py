"""线性趋势分析与 RCS 曲线：连续暴露的剂量-反应关系。

两块内容
--------
1. **线性趋势检验**（P for trend）：把等级暴露（Q1–Q4、BMI 分组、分期）编码成
   等级得分后做单自由度检验。比"逐组比较挑一个显著"可靠得多，也是论文里
   "P for trend = 0.003" 的唯一正规来源。
2. **限制性立方样条（RCS）**：不预设线性，用 3–5 个节点拟合平滑曲线，
   给**总体关联 P**与**非线性 P**，并画出相对参考值的 OR/HR 曲线。
   这是"剂量-反应关系"投稿的标配图（RCS 由 Harrell 提出，``rms::rcs`` 同口径）。

实现说明
--------
* 样条基函数用 :func:`kunai_std.stats.common.rcs_basis`（Harrell 形式，纯 numpy）
* 节点取暴露分布的百分位（3 节点 10/50/90，4 节点 5/35/65/95，5 节点 5/27.5/50/72.5/95）
* 非线性 P 用**似然比检验**：全样条模型 vs 仅线性项模型
* 参考值默认取中位数（曲线上该点 OR/HR=1），也可指定临床参考点（如 BMI=24）
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars, style
from ..core.result import Result
from ..core.validate import require_columns
from .adjust import _fit, _fit_matrix_names
from .common import p_label, rcs_basis, parse_exports
from .linear import design_matrix

KNOT_PCTS = {
    3: [10, 50, 90],
    4: [5, 35, 65, 95],
    5: [5, 27.5, 50, 72.5, 95],
}


_ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}


def _level_key(v: str):
    """等级排序键：先按字符串里的第一个数字，再按罗马数字，最后按字典序。

    直接 ``sorted()`` 会把 "10" 排在 "9" 前面、把 "<21" 排到最后，临床等级表就乱了。
    """
    t = str(v).strip()
    m = re.search(r"-?\d+(?:\.\d+)?", t)
    if m:
        return (0, float(m.group()))
    if t.upper() in _ROMAN:
        return (0, float(_ROMAN[t.upper()]))
    return (1, t)


def _levels(s: pd.Series) -> list[str]:
    """保留有序分类的原始顺序，否则按数字感知排序。"""
    if isinstance(s.dtype, pd.CategoricalDtype) and s.cat.ordered:
        return [str(v) for v in s.cat.categories if v in set(s.dropna().astype(str))]
    return sorted(s.astype("string").dropna().unique().tolist(), key=_level_key)


def _prepare(df: pd.DataFrame, outcome: str, exposure: str, covariates: list[str] | None,
             time: str | None, event: str | None, family: str) -> pd.DataFrame:
    cols = list(dict.fromkeys([outcome, exposure, *(covariates or []),
                               *([time] if time else []), *([event] if event else [])]))
    require_columns(df, cols, "剂量-反应分析")
    data = df[cols].copy()
    if pd.api.types.is_numeric_dtype(df[exposure]):
        data[exposure] = pd.to_numeric(data[exposure], errors="coerce")
    if time:
        data[time] = pd.to_numeric(data[time], errors="coerce")
    if family == "linear":
        data[outcome] = pd.to_numeric(data[outcome], errors="coerce")
    return data.dropna()


def _cov_design(data: pd.DataFrame, cov: list[str],
                categorical: list[str] | None) -> tuple[list[np.ndarray], list[str]]:
    """协变量设计矩阵（去掉截距）。返回列与列名，供手动拼装设计矩阵。"""
    if not cov:
        return [], []
    Xc, names, _ = design_matrix(data, cov, categorical)
    return [Xc[:, j] for j in range(1, Xc.shape[1])], list(names[1:])


def _category_effects(data: pd.DataFrame, outcome: str, exposure: str, cov: list[str],
                      family: str, time: str | None, event: str | None,
                      categorical: list[str] | None) -> pd.DataFrame:
    """各水平 vs 参考水平的效应（含参考水平那一行，画图要对齐用）。"""
    xs = [exposure, *cov]
    X, names, refs = design_matrix(data, xs, categorical)
    out = _fit_matrix_names(X, names, data, outcome, family, time, event)
    rows = []
    ref_lv = refs.get(exposure)
    if ref_lv is not None:
        rows.append({"水平": ref_lv, "效应值": 1.0 if family != "linear" else 0.0,
                     "95%CI下限": None, "95%CI上限": None, "P值": "参考", "是否参考": "是"})
    for i, nm in enumerate(names):
        if not (nm == exposure or nm.startswith(f"{exposure}=")):
            continue
        b, se = float(out["beta"][i]), float(out["se"][i])
        z = b / se if se > 0 else float("nan")
        p = float(2 * st.norm.sf(abs(z)))
        est = b if family == "linear" else float(np.exp(b))
        lo = b - 1.96 * se if family == "linear" else float(np.exp(b - 1.96 * se))
        hi = b + 1.96 * se if family == "linear" else float(np.exp(b + 1.96 * se))
        level = nm.split("=", 1)[1] if "=" in nm else nm
        rows.append({"水平": level, "效应值": round(est, 3),
                     "95%CI下限": round(lo, 3), "95%CI上限": round(hi, 3),
                     "P值": fmt_p(p) + p_stars(p), "是否参考": "否"})
    return pd.DataFrame(rows)


def linear_trend(
    df: pd.DataFrame,
    outcome: str,
    exposure: str,
    run: RunContext | None = None,
    family: str = "linear",
    covariates: list[str] | None = None,
    scores: list[float] | None = None,
    time: str | None = None,
    event: str | None = None,
    categorical: list[str] | None = None,
    digits: int = 3,
    title: str | None = None,
    xlabel: str | None = None,
    ylabel: str | None = None,
    dpi: int = 300,
    fmt: str = "png",
    plot: bool = True,
    export: str | tuple[str, ...] | None = None,
) -> Result:
    """等级/连续暴露的线性趋势检验（P for trend）。

    ``scores`` 可给出各水平的得分（如按各组中位数赋值）；默认按排序后 1,2,3… 编码。
    连续暴露直接按其原值检验（此时"趋势"即线性关联）。

    为什么不能"逐组比较挑一个显著"
    ------------------------------
    四个剂量组两两比 6 次，α=0.05 下迟早会撞到一个 P<0.05，而且看不出方向。
    把等级编码成一个变量做单自由度检验，既省自由度又能回答"是否随剂量单调变化"。
    """
    data = _prepare(df, outcome, exposure, covariates, time, event, family)
    if len(data) < 20:
        raise ValueError(f"完整样本仅 {len(data)} 例，结果不稳定")
    cov = list(covariates or [])
    res = Result.create("线性趋势分析", run, family=family, n=int(len(data)))

    continuous = (pd.api.types.is_numeric_dtype(data[exposure])
                  and data[exposure].nunique() > 6)
    cat_tbl = None
    level_map: dict[str, float] = {}
    if continuous:
        data["_score"] = pd.to_numeric(data[exposure], errors="coerce")
        coding = "按原值（连续）"
        unit = "每增加 1 个单位"
    else:
        levels = _levels(data[exposure])
        if scores is not None and len(scores) != len(levels):
            raise ValueError(f"给了 {len(scores)} 个得分，但暴露有 {len(levels)} 个水平")
        mapping = dict(zip(levels, scores or list(range(1, len(levels) + 1)), strict=False))
        data["_score"] = data[exposure].astype("string").map(mapping).astype(float)
        level_map = {k: float(v) for k, v in mapping.items()}
        coding = "得分：" + "；".join(f"{k}={v:g}" for k, v in mapping.items())
        unit = "每增加 1 个等级"
        cat_tbl = _category_effects(data, outcome, exposure, cov, family, time, event,
                                    categorical)

    data = data.dropna(subset=["_score"])
    cov_cols, cov_names = _cov_design(data, cov, categorical)
    X = np.column_stack([np.ones(len(data)), data["_score"].to_numpy(float)] + cov_cols)
    out = _fit_matrix_names(X, ["(截距)", "_score"] + cov_names, data, outcome,
                            family, time, event)
    b, se = float(out["beta"][1]), float(out["se"][1])
    z = b / se if se > 0 else float("nan")
    p = float(2 * st.norm.sf(abs(z)))
    if family == "linear":
        per, lo, hi = b, b - 1.96 * se, b + 1.96 * se
    else:
        per, lo, hi = float(np.exp(b)), float(np.exp(b - 1.96 * se)), float(np.exp(b + 1.96 * se))

    res.add_table("trend", pd.DataFrame([{
        "暴露": exposure, "编码方式": coding, "n": out["n"],
        "每增加1个等级的效应": round(per, digits),
        "95%CI": f"{lo:.{digits}f}–{hi:.{digits}f}",
        "P for trend": fmt_p(p) + p_stars(p),
        "效应类型": {"linear": "β", "logistic": "OR", "cox": "HR"}[family],
    }]))
    if cat_tbl is not None:
        res.add_table("category_effect", cat_tbl)
    res.add_metric("p_trend", fmt_p(p))
    res.add_metric("effect_per_level", round(per, 4))
    res.add_metric("n_levels", len(level_map) if level_map else 0)
    res.add_text(
        f"以等级得分为连续变量检验：{unit}，"
        f"{'β' if family == 'linear' else 'OR' if family == 'logistic' else 'HR'}="
        f"{per:.{digits}f}（95%CI {lo:.{digits}f}–{hi:.{digits}f}），{p_label(p)}。" if not continuous
        else f"以原始连续值检验线性关联：{unit}，"
             f"{'β' if family == 'linear' else 'OR' if family == 'logistic' else 'HR'}="
             f"{per:.{digits}f}（95%CI {lo:.{digits}f}–{hi:.{digits}f}），{p_label(p)}。"
    )
    if p >= 0.05:
        res.add_text("趋势未达统计学意义：不能据此说「无剂量-反应关系」，只能说本数据"
                     "不足以支持单调趋势；可再看 RCS 是否呈非线性（如 U 型）。")
    if cat_tbl is not None and len(cat_tbl) >= 3:
        res.add_text("各水平相对参考的效应适合用图展示；但结论应以 P for trend 为准，"
                     "不要挑其中某两组的 P 值来讲故事。")

    if plot and cat_tbl is not None and len(cat_tbl) >= 2:
        _trend_plot(cat_tbl, level_map, family, p, per, title=title, xlabel=xlabel,
                    ylabel=ylabel, digits=digits, dpi=dpi, fmt=fmt, res=res,
                    exposure=exposure, continuous=continuous)
    elif plot and continuous:
        res.add_text("连续暴露未画等级-效应图：剂量-反应关系请用 RCS（另一入口）看曲线与非线性 P。")

    _export_trend(res, export)
    res.save()
    return res


def _trend_plot(cat_tbl: pd.DataFrame, level_map: dict[str, float], family: str,
                p: float, per: float, title, xlabel, ylabel, digits: int,
                dpi: int, fmt: str, res: Result, exposure: str,
                continuous: bool = False) -> None:
    """等级-效应图：各水平点估计 + 95%CI，叠加按得分拟合的趋势线。"""
    tbl = cat_tbl.copy()
    tbl["_score"] = tbl["水平"].map(level_map)
    tbl = tbl.dropna(subset=["_score"]).sort_values("_score")
    if tbl.empty:
        return
    xs = tbl["_score"].to_numpy(float)
    est = tbl["效应值"].to_numpy(float)
    ref = 1.0 if family != "linear" else 0.0
    # 参考水平没有 CI，画成空心点
    is_ref = tbl["是否参考"].eq("是").to_numpy()
    lo = pd.to_numeric(tbl["95%CI下限"], errors="coerce").to_numpy(float)
    hi = pd.to_numeric(tbl["95%CI上限"], errors="coerce").to_numpy(float)

    plt = style()
    fig, ax = plt.subplots(figsize=(5.6, 4.2))
    ok = np.isfinite(lo) & np.isfinite(hi)
    if ok.any():
        ax.errorbar(xs[ok], est[ok], yerr=[est[ok] - lo[ok], hi[ok] - est[ok]],
                    fmt="o", color="#2f54eb", ms=6, lw=1.4, capsize=3,
                    label="各水平估计（95%CI）")
    if (~ok).any():
        ax.scatter(xs[~ok], est[~ok], s=70, facecolor="white", edgecolor="#2f54eb",
                   zorder=3, label="参考水平")
    # 趋势线：按得分线性外推（相对参考水平）
    ref_score = float(xs[is_ref][0]) if is_ref.any() else float(xs.min())
    grid = np.linspace(xs.min(), xs.max(), 50)
    if family == "linear":
        line = per * (grid - ref_score)
    else:
        line = np.exp(np.log(per) * (grid - ref_score))
    ax.plot(grid, line, ls="--", color="#eb2f96", lw=1.3,
            label=f"趋势（每级 {per:.{digits}g}）")
    ax.axhline(ref, color="black", ls=":", lw=0.9)
    ax.set_xticks(xs, tbl["水平"].tolist())
    ax.set_xlabel(xlabel or exposure)
    ax.set_ylabel(ylabel or ("β（95%CI）" if family == "linear"
                             else "OR（95%CI）" if family == "logistic" else "HR（95%CI）"))
    if family != "linear":
        ax.set_yscale("log")
        # 对数轴默认给 10⁰/10⁻¹ 这种刻度，读不出"OR=1 还是 0.5"；固定成整数刻度
        from matplotlib.ticker import (FixedLocator, FuncFormatter, NullFormatter,
                                       NullLocator)

        lo_all = np.nanmin([np.nanmin(lo) if ok.any() else 1.0, np.nanmin(line), ref])
        hi_all = np.nanmax([np.nanmax(hi) if ok.any() else 1.0, np.nanmax(line), ref])
        ax.set_ylim(max(lo_all * 0.85, 1e-3), hi_all * 1.15)
        y0, y1 = ax.get_ylim()
        cand = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0]
        ticks = [t for t in cand if y0 <= t <= y1]
        if len(ticks) < 3:
            ticks = list(np.round(np.geomspace(y0, y1, 4), 3))
        ax.yaxis.set_major_locator(FixedLocator(ticks))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
        ax.yaxis.set_minor_formatter(NullFormatter())
        ax.yaxis.set_minor_locator(NullLocator())
    else:
        ax.set_ylim(min(np.nanmin(line), np.nanmin(est)) - 0.15 * abs(np.nanmax(est) or 1),
                    max(np.nanmax(lo) if ok.any() else np.nanmax(est),
                        np.nanmax(line)) + 0.15 * abs(np.nanmax(est) or 1))
    ax.set_title(title or f"剂量-反应趋势（P for trend {fmt_p(p)}）", fontsize=10.5)
    ax.grid(ls=":", color="#ededed")
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=8, loc="best")
    fig.tight_layout()
    key = "trend_plot" if fmt == "png" else f"trend_plot.{fmt}"
    res.add_figure(fig, key, dpi=dpi)
    plt.close(fig)


def _export_trend(res: Result, export) -> None:
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    files: list[str] = []
    for key, title in (("trend", "表 线性趋势检验（P for trend）"),
                       ("category_effect", "表 各水平相对参考水平的效应")):
        if key not in res.tables:
            continue
        t = res.tables[key]
        if "excel" in exports:
            files.append(str(write_xlsx_table(
                res.run.tables_dir / f"{key}.xlsx", t.astype(str).values.tolist(),
                sheet_name=key[:28])))
        if "word" in exports:
            files.append(str(write_docx_table(
                res.run.tables_dir / f"{key}.docx",
                [list(t.columns)] + [list(map(str, r)) for r in t.itertuples(index=False)],
                title=title)))
    if files:
        res.add_metric("files", files)


def _knot_score(
    data: pd.DataFrame, x: np.ndarray, k: int, covariates: list[str] | None,
    categorical: list[str] | None, family: str, time: str | None,
    event: str | None, outcome: str = "",
) -> tuple[float, float, float] | None:
    """给一个节点数打分（AIC, BIC, -2LL），供 knots="auto" 选择。

    只拟合不画图，代价是每次多拟合一遍；相比让用户手工试 3/4/5 再比较，
    这点开销可以接受。

    注意 ``_fit_matrix_names`` 的第 4 个参数是**结局列名**：早期这里写死了
    ``"outcome"``，linear/logistic 下必然 KeyError，异常被吞掉后每个候选都返回
    None，用户看到的是"无法在 3–5 节点间比较"——knots="auto" 实际从未生效。
    """
    try:
        knot_vals = np.percentile(x, KNOT_PCTS[k])
        B = rcs_basis(x, list(knot_vals))
        cols = []
        if covariates:
            Xc, _, _ = design_matrix(data, covariates, categorical)
            cols = [Xc[:, j] for j in range(1, Xc.shape[1])]
        X = np.column_stack([np.ones_like(x), x - x.mean(), B] + cols)
        fit = _fit_matrix_names(X, [f"x{i}" for i in range(X.shape[1])],
                               data, outcome, family, time, event)
        ll = float(fit["loglik"])
        npar = X.shape[1]
        n = len(data)
        aic = -2 * ll + 2 * npar
        bic = -2 * ll + npar * np.log(n)
        return aic, bic, -2 * ll
    except Exception:
        return None


def rcs_analysis(
    df: pd.DataFrame,
    outcome: str,
    exposure: str,
    run: RunContext | None = None,
    family: str = "linear",
    knots: int | str = 4,
    criterion: str = "aic",
    ref: float | None = None,
    covariates: list[str] | None = None,
    categorical: list[str] | None = None,
    time: str | None = None,
    event: str | None = None,
    xlabel: str | None = None,
    ylabel: str | None = None,
    title: str | None = None,
    color: str = "#2f54eb",
    alpha: float = 0.18,
    digits: int = 3,
    dpi: int = 300,
    fmt: str = "png",
    plot: bool = True,
    export: str | tuple[str, ...] | None = None,
    n_grid: int = 200,
) -> Result:
    """限制性立方样条：总体关联 P、非线性 P、曲线与 95%CI。

    参数
    ----
    knots
        节点数 3–5（默认 4）。节点越多越灵活，但小样本容易过拟合；
        临床上 n<200 建议 3 个节点。
    ref
        参考值（曲线在此处 OR/HR=1）。默认取暴露中位数。
    """
    if isinstance(knots, str):
        k_txt = knots.strip().lower()
        knots = "auto" if k_txt in ("auto", "") else int(k_txt) if k_txt.isdigit() else knots
    auto = isinstance(knots, str) and knots.lower() == "auto"
    if not auto and knots not in KNOT_PCTS:
        raise ValueError("knots 只能是 3、4、5 或 \"auto\"（按 AIC/BIC 在 3–5 之间选）")
    if criterion not in ("aic", "bic"):
        raise ValueError("criterion 只能是 aic 或 bic")
    data = _prepare(df, outcome, exposure, covariates, time, event, family)
    data[exposure] = pd.to_numeric(data[exposure], errors="coerce")
    data = data.dropna(subset=[exposure])
    if len(data) < 30:
        raise ValueError(f"有效样本仅 {len(data)} 例，RCS 至少需要 30 例")
    x = data[exposure].to_numpy(dtype=float)

    knot_table = None
    if auto:
        cand = []
        for k in (3, 4, 5):
            if np.unique(x).size < k:
                continue
            sc = _knot_score(data, x, k, covariates, categorical, family, time, event,
                             outcome=outcome)
            if sc is None:
                continue
            cand.append({"节点数": k, "AIC": round(sc[0], 2), "BIC": round(sc[1], 2),
                         "-2LL": round(sc[2], 2)})
        if not cand:
            raise ValueError("无法在 3–5 节点间比较（暴露取值太少或模型不收敛）")
        knot_table = pd.DataFrame(cand)
        key = "AIC" if criterion == "aic" else "BIC"
        best = knot_table.loc[knot_table[key].idxmin(), "节点数"]
        knots = int(best)
    if np.unique(x).size < knots:
        raise ValueError(f"暴露变量只有 {np.unique(x).size} 个不同取值，无法拟合 {knots} 节点样条")

    knot_vals = np.percentile(x, KNOT_PCTS[knots])
    B = rcs_basis(x, list(knot_vals))
    xc = x - x.mean()
    cov = covariates or []
    if cov:
        Xc, _, _ = design_matrix(data, cov, categorical)
        base_cols = [Xc[:, j] for j in range(1, Xc.shape[1])]
    else:
        base_cols = []
    X_full = np.column_stack([np.ones_like(x), xc, B] + base_cols)
    X_lin = np.column_stack([np.ones_like(x), xc] + base_cols)
    X_none = np.column_stack([np.ones_like(x)] + base_cols)

    names = ["(截距)", exposure] + [f"rcs{i + 1}" for i in range(B.shape[1])]
    full = _fit_matrix_names(X_full, names, data, outcome, family, time, event)
    lin = _fit_matrix_names(X_lin, names[:2], data, outcome, family, time, event)
    none = _fit_matrix_names(X_none, ["(截距)"], data, outcome, family, time, event)

    df_overall = 1 + B.shape[1]
    lr_overall = 2 * (full["loglik"] - none["loglik"])
    p_overall = float(st.chi2.sf(max(lr_overall, 0), df_overall))
    df_nonlin = B.shape[1]
    lr_nonlin = 2 * (full["loglik"] - lin["loglik"])
    p_nonlin = float(st.chi2.sf(max(lr_nonlin, 0), df_nonlin))

    ref_val = float(ref) if ref is not None else float(np.median(x))
    grid = np.linspace(np.percentile(x, 1), np.percentile(x, 99), n_grid)
    Bg = rcs_basis(grid, list(knot_vals))
    Z = np.column_stack([grid - x.mean(), Bg])
    Zref = np.r_[ref_val - x.mean(),
                 rcs_basis(np.array([ref_val]), list(knot_vals))[0]]
    D = Z - Zref
    beta = np.r_[full["beta"][1], full["beta"][2:2 + B.shape[1]]]
    n_exp = 1 + B.shape[1]
    cov_expo = full["cov"][1:1 + n_exp, 1:1 + n_exp]
    lp = D @ beta
    se = np.sqrt(np.maximum(np.einsum("ij,jk,ik->i", D, cov_expo, D), 0))
    if family == "linear":
        est, lo, hi = lp, lp - 1.96 * se, lp + 1.96 * se
        ylab = f"相对 {ref_val:g} 的变化（β）"
    else:
        est, lo, hi = np.exp(lp), np.exp(lp - 1.96 * se), np.exp(lp + 1.96 * se)
        ylab = f"{'OR' if family == 'logistic' else 'HR'}（参考 {ref_val:g}）"

    curve = pd.DataFrame({"暴露值": np.round(grid, 3), "估计值": np.round(est, 4),
                          "95%CI下限": np.round(lo, 4), "95%CI上限": np.round(hi, 4)})
    tests = pd.DataFrame([{
        "节点": knots, "节点位置": "、".join(f"{v:.1f}" for v in knot_vals),
        "参考值": ref_val, "n": int(len(data)),
        "总体关联P": fmt_p(p_overall) + p_stars(p_overall),
        "非线性P": fmt_p(p_nonlin) + p_stars(p_nonlin),
        "效应类型": {"linear": "β", "logistic": "OR", "cox": "HR"}[family],
    }])

    res = Result.create("限制性立方样条 RCS", run, family=family, knots=knots, n=int(len(data)))
    if knot_table is not None:
        res.add_table("knot_selection", knot_table)
        res.add_text(
            f"节点数由 {criterion.upper()} 在 3–5 之间自动选定：{knots} 个。"
            "节点越多曲线越灵活，但小样本容易过拟合；"
            "临床论文常用 4 节点，改变节点数后结论方向应一致。"
        )
    # 模型拟合信息：三模型的 -2LL 与自由度，解释"非线性 P 怎么来的"
    n_full = X_full.shape[1]
    n_lin = X_lin.shape[1]
    n_none = X_none.shape[1]
    res.add_table("model_fit", pd.DataFrame([
        {"模型": "仅截距（含协变量）", "参数个数": n_none,
         "-2LL": round(-2 * none["loglik"], 3),
         "AIC": round(-2 * none["loglik"] + 2 * n_none, 3)},
        {"模型": "线性项", "参数个数": n_lin,
         "-2LL": round(-2 * lin["loglik"], 3),
         "AIC": round(-2 * lin["loglik"] + 2 * n_lin, 3)},
        {"模型": "线性 + 样条", "参数个数": n_full,
         "-2LL": round(-2 * full["loglik"], 3),
         "AIC": round(-2 * full["loglik"] + 2 * n_full, 3)},
        {"模型": "总体关联检验（线性+样条 vs 仅截距）", "参数个数": df_overall,
         "-2LL 差": round(lr_overall, 3), "P值": fmt_p(p_overall) + p_stars(p_overall)},
        {"模型": "非线性检验（样条 vs 线性）", "参数个数": df_nonlin,
         "-2LL 差": round(lr_nonlin, 3), "P值": fmt_p(p_nonlin) + p_stars(p_nonlin)},
    ]).fillna("—"))
    res.add_table("rcs_curve", curve)
    res.add_table("rcs_tests", tests)
    res.add_metric("p_overall", fmt_p(p_overall))
    res.add_metric("p_nonlinear", fmt_p(p_nonlin))
    res.add_metric("reference", ref_val)
    res.add_text(
        f"总体关联 {p_label(p_overall)}，非线性 {p_label(p_nonlin)}；"
        + ("提示存在非线性剂量-反应关系，建议按分段/阈值进一步分析。"
           if p_nonlin < 0.05 else "未见明显非线性，可近似按线性关系解读。")
    )

    if plot:
        plt = style()
        fig, ax = plt.subplots(figsize=(6.4, 4.6))
        # 边界处样本极少，样条外推会让 CI 爆炸（图上出现 1e-4 这样的刻度）。
        # 显示时裁掉 CI 宽度异常的网格点，完整数值仍保留在 rcs_curve 表里。
        se_med = float(np.median(se)) if len(se) else 0.0
        show = np.isfinite(est) & (se <= max(se_med * 6, 1e-9))
        if family != "linear":
            show &= (est > 0.02) & (est < 50)
        if show.sum() >= 5:
            ax.plot(grid[show], est[show], color=color, lw=2)
            ax.fill_between(grid[show], lo[show], hi[show], color=color, alpha=alpha, lw=0)
        else:
            ax.plot(grid, est, color=color, lw=2)
            ax.fill_between(grid, lo, hi, color=color, alpha=alpha, lw=0)
        ax.axhline(1.0 if family != "linear" else 0.0, color="black", ls="--", lw=0.9)
        ax.axvline(ref_val, color="grey", ls=":", lw=0.9)
        if family != "linear":
            ax.set_yscale("log")
        ax.set_xlabel(xlabel or exposure)
        ax.set_ylabel(ylabel or ylab)
        ax.set_title(title or f"RCS（{knots} 节点，非线性 {p_label(p_nonlin)}）")
        # 统计量放进图内：审稿人看图就要能看到两个 P，而不是翻正文
        ax.text(0.03, 0.97,
                f"总体关联 {p_label(p_overall)}\n非线性 {p_label(p_nonlin)}\n"
                f"节点 {knots}，参考值 {ref_val:g}",
                transform=ax.transAxes, va="top", fontsize=8.5,
                bbox=dict(facecolor="white", edgecolor="none", alpha=0.75, pad=2))
        if family != "linear":
            # 对数轴默认给 3×10⁰ 这种刻度，临床读者读不出"OR 是 2 还是 0.6"
            from matplotlib.ticker import (FixedLocator, FuncFormatter, NullFormatter,
                                           NullLocator)

            lo_y, hi_y = ax.get_ylim()
            cand = [0.05, 0.1, 0.2, 0.25, 0.5, 1.0, 2.0, 2.5, 5.0, 10.0, 20.0]
            ticks = [t for t in cand if lo_y <= t <= hi_y]
            if len(ticks) < 3:
                ticks = list(np.round(np.geomspace(lo_y, hi_y, 4), 3))
            ax.yaxis.set_major_locator(FixedLocator(ticks))
            ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
            ax.yaxis.set_minor_formatter(NullFormatter())
            ax.yaxis.set_minor_locator(NullLocator())
        ax.text(ref_val, ax.get_ylim()[1], f" {ref_val:g}", fontsize=7.5, color="grey",
                va="top", ha="left")
        # 底部 rug，展示数据分布（取当前 y 轴下界，log 轴下界也是正数）
        ax.plot(x, np.full_like(x, ax.get_ylim()[0]), "|", color="grey", alpha=0.4, ms=6)
        ax.grid(ls=":", color="#ededed")
        ax.set_axisbelow(True)
        fig.tight_layout()
        key = "rcs_curve" if fmt == "png" else f"rcs_curve.{fmt}"
        res.add_figure(fig, key, dpi=dpi)
        plt.close(fig)
        if show.sum() < len(grid):
            res.add_text(
                "曲线两端样本稀疏，置信区间过宽的区域未画（避免 y 轴被拉到 1e-4）；"
                "完整网格与 CI 见 rcs_curve 表。"
            )

    _export_rcs(res, export)
    res.save()
    return res


def _export_rcs(res: Result, export) -> None:
    """导出 RCS 的表与图（Excel/Word 三线表）。"""
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    files: list[str] = []
    for key, title in (("rcs_tests", "表 RCS 检验"),
                       ("rcs_curve", "表 RCS 曲线坐标"),
                       ("model_fit", "表 模型拟合信息"),
                       ("knot_selection", "表 节点数选择")):
        if key not in res.tables:
            continue
        t = res.tables[key]
        if "excel" in exports:
            files.append(str(write_xlsx_table(
                res.run.tables_dir / f"{key}.xlsx", t.astype(str).values.tolist(),
                sheet_name=key[:28])))
        if "word" in exports:
            files.append(str(write_docx_table(
                res.run.tables_dir / f"{key}.docx",
                [list(t.columns)] + [list(map(str, r)) for r in t.itertuples(index=False)],
                title=title)))
    if files:
        res.add_metric("files", files)
