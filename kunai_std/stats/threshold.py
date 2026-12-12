"""阈值效应分析：暴露超过某个切点后风险才明显变化（分段线性 / 拐点回归）。

临床问题长这样
--------------
"血压控制在什么水平以下才不增加死亡风险？""CRP 超过多少才算危险？"
这类问题不能靠"分成两组比一比"，正确做法是**分段线性回归**：

``Y ~ X + (X − θ)₊``

* θ 之前斜率为 β₁，θ 之后斜率为 β₁+β₂
* 在 θ 处连续（避免人为断层），θ 由**网格搜索 + 最大似然**确定
* 斜率差异用似然比检验（H₀：β₂=0，即一条直线足够）

为什么要 Bootstrap 给 θ 的置信区间
--------------------------------
θ 是估计出来的，不是事先设定的。只报一个点值（如"切点=3.2"）会让审稿人质疑稳定性；
给出 Bootstrap 95%CI（如 2.6–4.1）才能说明这个切点是否可靠。

**注意**：θ 由数据搜索得到时，LRT 的 P 值偏乐观（未计入搜索自由度），
本模块在解读文字里明确标注"探索性"，不能当作确证性结论。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from .common import p_label, parse_exports
from ..core.config import RunContext
from ..core.io import fmt_p, p_stars, style
from ..core.result import Result
from .adjust import _fit_matrix_names
from .linear import design_matrix
from .trend import _prepare


def _fit_segment(X: np.ndarray, data: pd.DataFrame, outcome: str, family: str,
                 time: str | None, event: str | None) -> dict:
    return _fit_matrix_names(X, [f"x{i}" for i in range(X.shape[1])],
                             data, outcome, family, time, event)


def _loess(x: np.ndarray, y: np.ndarray, span: float = 0.6, degree: int = 1,
           grid: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """局部线性回归（LOESS）：给平滑曲线，不假设函数形式。

    临床 RCS 之外，审稿人也常要求"平滑曲线（剂量-反应关系）"——它的作用是
    **先看形状再决定建模**，不提供 P 值。span=0.6 表示每次用 60% 的点做局部拟合，
    越小越灵活、越容易过拟合。
    """
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    if len(x) < 10:
        raise ValueError("平滑曲线至少需要 10 个有效点")
    grid = np.linspace(np.percentile(x, 1), np.percentile(x, 99), 200) if grid is None else grid
    k = max(3, int(np.ceil(span * len(x))))
    out = np.zeros(len(grid))
    for i, g in enumerate(grid):
        d = np.abs(x - g)
        h = np.partition(d, k - 1)[k - 1] + 1e-12
        w = np.clip(1 - (d / h) ** 3, 0, 1) ** 3          # tricube
        X = np.column_stack([np.ones_like(x), x - g]) if degree == 1 else \
            np.column_stack([np.ones_like(x), x - g, (x - g) ** 2])
        try:
            beta = np.linalg.solve((X * w[:, None]).T @ X + 1e-9 * np.eye(X.shape[1]),
                                   (X * w[:, None]).T @ y)
            out[i] = beta[0]
        except np.linalg.LinAlgError:
            out[i] = np.average(y, weights=w)
    return grid, out


def threshold_analysis(
    df: pd.DataFrame,
    outcome: str,
    exposure: str,
    run: RunContext | None = None,
    family: str = "linear",
    covariates: list[str] | None = None,
    time: str | None = None,
    event: str | None = None,
    breakpoints: list[float] | None = None,
    n_grid: int = 50,
    n_boot: int = 200,
    smooth: bool = True,
    smooth_span: float = 0.6,
    categorical: list[str] | None = None,
    xlabel: str | None = None,
    ylabel: str | None = None,
    title: str | None = None,
    threshold_color: str = "#eb2f96",
    band_color: str = "#2f54eb",
    ref_color: str = "#8c8c8c",
    digits: int = 3,
    dpi: int = 300,
    fmt: str = "png",
    export: str | tuple[str, ...] | None = None,
    plot: bool = True,
) -> Result:
    """分段线性（阈值效应）分析。

    参数
    ----
    breakpoints
        候选切点；不给则在暴露的 10%–90% 分位之间等距搜索。
    n_grid
        搜索网格点数（越大越精细，也越慢；50 足够）。
    n_boot
        Bootstrap 次数，用于 θ 的 95%CI；0 表示不跑（速度快）。
    """
    # glm 的 gaussian/binomial 与这里的 linear/logistic 是同一件事；
    # 前端若继承了全局枚举（gaussian/binomial/poisson/cox），不做归一化就会
    # 在取效应类型时 KeyError
    family = {"gaussian": "linear", "binomial": "logistic", "poisson": "poisson"}.get(
        str(family).lower(), str(family).lower())
    if family not in ("linear", "logistic", "cox"):
        raise ValueError("family 只能是 linear / logistic / cox（或 glm 名 gaussian/binomial/cox）")
    data = _prepare(df, outcome, exposure, covariates, time, event, family)
    data = data.dropna(subset=[exposure])
    if len(data) < 30:
        raise ValueError(f"有效样本仅 {len(data)} 例，无法估计切点")
    x = data[exposure].to_numpy(dtype=float)
    if np.unique(x).size < 5:
        raise ValueError("暴露变量取值过少，无法做阈值分析")
    cov = covariates or []
    Xcov = []
    if cov:
        Xc, _, _ = design_matrix(data, cov)
        Xcov = [Xc[:, j] for j in range(1, Xc.shape[1])]

    lo_q, hi_q = np.percentile(x, [10, 90])
    cand = (np.linspace(lo_q, hi_q, n_grid) if breakpoints is None
            else np.asarray(breakpoints, dtype=float))

    def fit_at(theta: float, idx: np.ndarray | None = None) -> dict:
        xx = x if idx is None else x[idx]
        piece = np.maximum(xx - theta, 0.0)
        X = np.column_stack([np.ones_like(xx), xx, piece]
                            + ([c[idx] for c in Xcov] if idx is not None else Xcov))
        d = data if idx is None else data.iloc[idx]
        out = _fit_segment(X, d, outcome, family, time, event)
        out["theta"] = theta
        out["X"] = X
        return out

    # ---- 网格搜索 ----
    prof = []
    for th in cand:
        try:
            o = fit_at(float(th))
            prof.append({"切点": float(th), "对数似然": o["loglik"]})
        except Exception:  # pragma: no cover
            continue
    if not prof:
        raise ValueError("所有候选切点均拟合失败，请检查数据分布或减少协变量")
    prof_df = pd.DataFrame(prof)
    theta_hat = float(prof_df.loc[prof_df["对数似然"].idxmax(), "切点"])

    best = fit_at(theta_hat)
    beta, covm = best["beta"], best["cov"]
    # 画曲线时协变量取样本均值（"平均个体"的曲线），而不是全取 0：
    # 全取 0 等于把年龄当成 0 岁，截距整体偏移，曲线高矮全错
    cov_means = [float(np.mean(c)) for c in Xcov]
    b1, b2 = float(beta[1]), float(beta[2])
    se1, se2 = float(np.sqrt(max(covm[1, 1], 0))), float(np.sqrt(max(covm[2, 2], 0)))
    z_diff = b2 / se2 if se2 > 0 else float("nan")
    p_diff_wald = float(2 * st.norm.sf(abs(z_diff)))

    # LRT：分段 vs 单直线
    X_lin = np.column_stack([np.ones_like(x), x]
                            + ([c for c in Xcov] if Xcov else []))
    lin = _fit_segment(X_lin, data, outcome, family, time, event)
    lr = 2 * (best["loglik"] - lin["loglik"])
    p_diff = float(st.chi2.sf(max(lr, 0), 1))

    def effect(b: float, se: float) -> tuple[float, float, float]:
        if family == "linear":
            return b, b - 1.96 * se, b + 1.96 * se
        return float(np.exp(b)), float(np.exp(b - 1.96 * se)), float(np.exp(b + 1.96 * se))

    e1, l1, h1 = effect(b1, se1)
    e2, l2, h2 = effect(b1 + b2, np.sqrt(max(covm[1, 1] + covm[2, 2] + 2 * covm[1, 2], 0)))

    # ---- Bootstrap CI for θ ----
    theta_ci = (float("nan"), float("nan"))
    if n_boot and n_boot > 0:
        rng = np.random.default_rng(42)
        coarse = np.linspace(lo_q, hi_q, max(12, n_grid // 3))
        vals = []
        for _ in range(int(n_boot)):
            idx = rng.integers(0, len(x), len(x))
            if np.unique(x[idx]).size < 5:
                continue
            best_ll, best_th = -np.inf, float("nan")
            for th in coarse:
                try:
                    ll = fit_at(float(th), idx)["loglik"]
                except Exception:  # pragma: no cover
                    continue
                if ll > best_ll:
                    best_ll, best_th = ll, float(th)
            if np.isfinite(best_th):
                vals.append(best_th)
        if len(vals) >= 20:
            theta_ci = (float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5)))

    left_n = int((x <= theta_hat).sum())
    right_n = int((x > theta_hat).sum())
    res = Result.create("阈值效应分析", run, family=family, n=int(len(x)))
    res.add_table("threshold", pd.DataFrame([{
        "暴露": exposure, "切点θ": round(theta_hat, 3),
        "θ 95%CI": ("-" if not np.isfinite(theta_ci[0])
                    else f"{theta_ci[0]:.2f}–{theta_ci[1]:.2f}"),
        "左段效应(每单位)": round(e1, 4), "左段95%CI": f"{l1:.3f}–{h1:.3f}",
        "右段效应(每单位)": round(e2, 4), "右段95%CI": f"{l2:.3f}–{h2:.3f}",
        "斜率差异P(LRT)": fmt_p(p_diff) + p_stars(p_diff),
        "斜率差异P(Wald)": fmt_p(p_diff_wald),
        "拐点两侧n": f"{left_n} / {right_n}",
        "效应类型": {"linear": "β", "logistic": "OR", "cox": "HR"}[family],
    }]))
    res.add_table("profile", prof_df.round(4))
    res.add_metric("threshold", round(theta_hat, 3))
    res.add_metric("p_slope_diff", fmt_p(p_diff))
    if np.isfinite(theta_ci[0]):
        res.add_metric("threshold_ci", f"{theta_ci[0]:.2f}–{theta_ci[1]:.2f}")

    res.add_text(
        f"切点 θ={theta_hat:.3f}（Bootstrap 95%CI "
        + ("无法估计" if not np.isfinite(theta_ci[0]) else f"{theta_ci[0]:.2f}–{theta_ci[1]:.2f}")
        + f"）；左侧每单位 {e1:.3f}，右侧每单位 {e2:.3f}，斜率差异 {p_label(p_diff)}。"
    )
    res.add_text(
        "切点由数据搜索得到，P 值为探索性（未校正搜索自由度），需在独立样本中验证后再作临床推荐。"
    )
    # 界面「方法和结果描述」页签：一段可直接放进 Methods 的文字
    res.add_text(
        f"方法：采用分段线性回归（piecewise linear）拟合 {exposure} 与{outcome}的剂量-反应关系，"
        f"以网格搜索确定切点 θ，Bootstrap（{n_boot} 次）估计其 95%CI；"
        "斜率差异用似然比检验。效应量为"
        f"{ {'linear': 'β', 'logistic': 'OR', 'cox': 'HR'}[family]}，"
        "两侧分别给出每单位变化。"
    )
    if smooth:
        try:
            xs = data[exposure].to_numpy(dtype=float)
            res_y = _outcome_vector(data, outcome, family)
            gx, gy = _loess(xs, res_y, span=smooth_span)
            if family != "linear":
                gy = np.clip(gy, 0, 1)   # 事件率不能为负，边界外推要收回 [0,1]
            res.add_table("smooth_curve", pd.DataFrame({
                "暴露值": np.round(gx, 3),
                "平滑值": np.round(gy, digits),
            }))
            if plot:
                _plot_smooth(gx, gy, xs, theta_hat, family, res,
                             xlabel=xlabel or exposure, ylabel=ylabel, title=title,
                             threshold_color=threshold_color, band_color=band_color,
                             ref_color=ref_color, dpi=dpi, fmt=fmt)
        except Exception as exc:      # pragma: no cover
            res.warn(f"平滑曲线拟合失败：{type(exc).__name__}")
    if p_diff >= 0.05:
        res.warn("未检出显著阈值效应（斜率差异 P≥0.05），建议按线性关系报告")
    if left_n < 10 or right_n < 10:
        res.warn(f"切点一侧样本过少（{left_n}/{right_n}），估计不稳定")
    if np.isclose(theta_hat, lo_q) or np.isclose(theta_hat, hi_q):
        res.warn(f"切点落在搜索区间端点（10%/90% 分位 = {lo_q:.3g}–{hi_q:.3g}）："
                 f"真实切点可能在这个范围之外，建议扩大搜索范围或先用 RCS 看整体形状")

    if plot:
        _plot(x, best, theta_hat, theta_ci, cov_means, family, p_diff, res,
              exposure=exposure, xlabel=xlabel, ylabel=ylabel, title=title,
              dpi=dpi, fmt=fmt, color=band_color, thr_color=threshold_color,
              digits=digits)
    if export:
        _export(res, export, ["threshold", "profile", "smooth_curve"])
    res.save()
    return res


def _plot(x: np.ndarray, best: dict, theta: float, theta_ci: tuple[float, float],
          cov_means: list[float], family: str, p_diff: float, res: Result,
          exposure: str, xlabel: str | None, ylabel: str | None, title: str | None,
          dpi: int, fmt: str, color: str, thr_color: str, digits: int) -> None:
    """分段线性拟合图：曲线 + 95%CI 带 + 切点竖线（含 Bootstrap CI 阴影）+ 统计量。

    只画一条没有 CI 的折线，读者无法判断"拐点"是真拐还是抽样波动；
    左侧斜率、右侧斜率、斜率差异 P 三样一起给，才算完整。
    """
    plt = style()
    fig, ax = plt.subplots(figsize=(6.6, 4.8))
    grid = np.linspace(np.percentile(x, 1), np.percentile(x, 99), 300)
    beta, covm = best["beta"], best["cov"]
    Xg = np.column_stack([np.ones_like(grid), grid, np.maximum(grid - theta, 0.0)]
                         + [np.full_like(grid, m) for m in cov_means])
    lp = Xg @ beta
    se = np.sqrt(np.maximum(np.einsum("ij,jk,ik->i", Xg, covm, Xg), 0))
    if family == "linear":
        y, lo, hi = lp, lp - 1.96 * se, lp + 1.96 * se
        ylab = "预测值（95%CI）"
    elif family == "logistic":
        # logistic 的线性预测值是**对数优势**：直接 exp 得到的是优势（可以 >1），
        # 不是概率。早期这里画的就是优势却把纵轴标成"预测概率"，曲线冲到 1 以上
        # 被 ylim 截断，看起来像"概率超过 100%"。
        y = 1 / (1 + np.exp(-lp))
        lo = 1 / (1 + np.exp(-(lp - 1.96 * se)))
        hi = 1 / (1 + np.exp(-(lp + 1.96 * se)))
        ylab = "预测概率（95%CI）"
    else:
        # 以网格最低暴露为参照：否则纵轴是"相对协变量全 0 个体"的风险，
        # 曲线左端凭空就是 HR≈2，读者会误以为低暴露也有风险
        lp0 = float(lp[0])
        y, lo, hi = (np.exp(lp - lp0), np.exp(lp - 1.96 * se - lp0),
                     np.exp(lp + 1.96 * se - lp0))
        ylab = "相对风险（95%CI，以最低暴露为参照）"

    ax.plot(grid, y, color=color, lw=2.2, label="分段线性拟合")
    ax.fill_between(grid, lo, hi, color=color, alpha=0.15, lw=0)
    ax.axvline(theta, color=thr_color, ls="--", lw=1.3, label=f"切点 {theta:.{digits}g}")
    if np.isfinite(theta_ci[0]):
        ax.axvspan(theta_ci[0], theta_ci[1], color=thr_color, alpha=0.07, lw=0,
                   label=f"切点 95%CI {theta_ci[0]:.2f}–{theta_ci[1]:.2f}")

    b1, b2 = float(beta[1]), float(beta[2])
    unit = {"linear": "β", "logistic": "OR", "cox": "HR"}[family]
    ax.text(0.03, 0.97,
            f"左段每单位 {unit}={np.exp(b1) if family != 'linear' else b1:.{digits}g}\n"
            f"右段每单位 {unit}={np.exp(b1 + b2) if family != 'linear' else b1 + b2:.{digits}g}\n"
            f"斜率差异 {p_label(p_diff)}",
            transform=ax.transAxes, va="top", fontsize=8.5,
            bbox=dict(facecolor="white", edgecolor="none", alpha=0.8, pad=2))
    if family == "logistic":
        ax.set_ylim(0, 1)
    elif family == "cox":
        # 相对风险常跨 1–30，线性轴会把切点前的部分压成一条贴底的直线；
        # 对数轴才能同时看清"切点前几乎平"和"切点后陡升"
        ax.set_yscale("log")
        ax.axhline(1.0, color="#8c8c8c", ls=":", lw=0.9)
        from matplotlib.ticker import (FixedLocator, FuncFormatter, NullFormatter,
                                       NullLocator)

        lo_y, hi_y = ax.get_ylim()
        cand = [0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 50.0, 100.0]
        ticks = [t for t in cand if lo_y <= t <= hi_y]
        if len(ticks) >= 2:
            ax.yaxis.set_major_locator(FixedLocator(ticks))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
        ax.yaxis.set_minor_formatter(NullFormatter())
        ax.yaxis.set_minor_locator(NullLocator())
    ax.plot(x, np.full_like(x, ax.get_ylim()[0]), "|", color="#bfbfbf", alpha=0.5, ms=5)
    ax.set_xlabel(xlabel or exposure)
    ax.set_ylabel(ylabel or ylab)
    ax.set_title(title or "阈值效应（分段线性拟合）", fontsize=10.5)
    ax.grid(ls=":", color="#ededed")
    ax.set_axisbelow(True)
    # 图例放到坐标区下方：曲线右端升到 1（或很高）会占满右上，右下又压着 rug，
    # 放图内必然遮住点什么。bbox_inches="tight" 会把框外的图例一起算进画布
    ax.legend(frameon=False, fontsize=8, loc="upper center",
              bbox_to_anchor=(0.5, -0.13), ncol=3, columnspacing=1.4)
    fig.tight_layout()
    key = "threshold" if fmt == "png" else f"threshold.{fmt}"
    res.add_figure(fig, key, dpi=dpi)
    plt.close(fig)


def _outcome_vector(data: pd.DataFrame, outcome: str, family: str) -> np.ndarray:
    """平滑曲线用的纵轴：定量结局直接取；二分类/生存取事件指示（0/1）。

    平滑 0/1 数据得到的是"局部事件率"，正好对应剂量-反应曲线。
    """
    y = data[outcome]
    if family == "linear":
        return pd.to_numeric(y, errors="coerce").to_numpy(dtype=float)
    from ..core.validate import coerce_binary

    return coerce_binary(y, outcome).astype(float).to_numpy()


def _plot_smooth(gx: np.ndarray, gy: np.ndarray, xs: np.ndarray, theta: float,
                 family: str, res: Result, xlabel: str | None = None,
                 ylabel: str | None = None, title: str | None = None,
                 threshold_color: str = "#eb2f96", band_color: str = "#2f54eb",
                 ref_color: str = "#8c8c8c", dpi: int = 300, fmt: str = "png") -> None:
    """平滑曲线（剂量-反应关系图）：散点 + LOESS 平滑 + 切点线。"""
    plt = style()
    fig, ax = plt.subplots(figsize=(6.6, 4.6))
    ax.plot(gx, gy, color=band_color, lw=2.2, label="平滑曲线（LOESS）")
    ax.axvline(theta, color=threshold_color, ls="--", lw=1.2, label=f"切点 {theta:.2f}")
    ax.axhline(gy.mean(), color=ref_color, ls=":", lw=0.9, label="均值参考线")
    ax.set_xlabel(xlabel or "暴露值")
    ax.set_ylabel(ylabel or ("局部均值" if family == "linear" else "局部事件率"))
    ax.set_title(title or "平滑曲线（剂量-反应关系）")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    key = "smooth_curve" if fmt == "png" else f"smooth_curve.{fmt}"
    res.add_figure(fig, key, dpi=dpi)
    plt.close(fig)


def _export(res: Result, export, keys: list[str]) -> None:
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    files: list[str] = []
    for key in keys:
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
                title=f"表 {key}")))
    if files:
        res.add_metric("files", files)
