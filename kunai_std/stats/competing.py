"""竞争风险：累积发生率（CIF）、Fine-Gray 回归与竞争风险列线图。

为什么不能直接做 1−KM
--------------------
老年队列里，"因心血管事件死亡"与"因其他原因死亡"互相竞争。把竞争事件当删失
做 1−KM，会**系统性高估**目标事件发生率（把不可能再发生目标事件的人继续留在
风险集里）。正确做法是累积发生率函数（CIF，Aalen–Johansen 估计），
回归用 **Fine-Gray 亚分布风险模型**，效应量是 sHR（亚分布风险比）。

实现说明
--------
* CIF：``F₁(t)=Σ S(tₖ₋₁)·d₁ₖ/nₖ``，置信区间用 Bootstrap（竞争事件多时
  近似方差不可靠）
* Fine-Gray：按 Fine & Gray (1999) 的加权偏似然直接实现——在每个目标事件时刻，
  仍在随访者权重 1，已发生竞争事件/删失者权重 ``Ĝ(Tᵢ)/Ĝ(t)``（Ĝ 为删失 KM）。
  与 ``cmprsk::crr``、``survival::finegray`` 同一估计方程
* 组间比较：Fine-Gray 模型的 score 检验（CIF 齐性），另给 CIF 最大差异的
  置换检验作为稳健性对照

状态编码约定：``0=删失``，``cause=1``（默认）是目标事件，其余非 0 值均视为竞争事件。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars, style
from ..core.result import Result
from ..core import theme
from ..core.validate import require_columns
from .linear import design_matrix
from .common import (avoid_legend_clash, fdr_bh, nice_breaks, p_label, parse_exports)
from .nri_idi import _km_censoring

_PALETTE = theme.palette()


# ---------------------------------------------------------------------------
# CIF
# ---------------------------------------------------------------------------
def cif_estimate(
    time, status, cause: int = 1, n_boot: int = 0, seed: int = 42
) -> pd.DataFrame:
    """Aalen–Johansen 累积发生率估计（单组）。

    返回列：time / n_risk / d_cause / d_other / cif，``n_boot>0`` 时追加 se 与 95%CI。
    """
    t = np.asarray(time, float)
    s = np.asarray(status, int)
    order = np.argsort(t)
    t, s = t[order], s[order]

    def _cif_at(tt, ss, grid):
        surv, cif, rows = 1.0, 0.0, []
        # 逐时刻推进：at_risk = 该时刻仍在随访的人数，d1 = 目标事件数，
        # dall = 任何事件数（目标+竞争）。随访时间含 0 且 0 点有事件时也要计，
        # 否则这类"入组即事件"的病例被整条丢掉，CIF 会略微低估。
        for ut in np.unique(np.r_[0.0, tt[ss != 0]]):
            at_risk = int((tt >= ut).sum())
            d1 = int(((tt == ut) & (ss == cause)).sum())
            dall = int(((tt == ut) & (ss != 0)).sum())
            if at_risk > 0 and dall > 0:
                cif += surv * d1 / at_risk
                surv *= 1 - dall / at_risk
            rows.append((ut, cif))
        rows = np.asarray(rows)
        out = np.interp(grid, rows[:, 0], rows[:, 1], left=0.0)
        return out

    events = np.unique(t[s != 0])
    # 0 点已经在 grid 里；若随访时间含 0 且有事件恰好落在 0，np.r_ 会出现两个 0，
    # 表里就多一行完全重复的记录（图上看不出来，导出成 Excel 才发现）
    grid = np.unique(np.r_[0.0, events])
    point = _cif_at(t, s, grid)
    df = pd.DataFrame({"time": grid, "cif": point})
    df["n_risk"] = [int((t >= x).sum()) for x in grid]
    df["d_cause"] = [int(((t == x) & (s == cause)).sum()) for x in grid]
    df["d_other"] = [int(((t == x) & (s != 0) & (s != cause)).sum()) for x in grid]

    if n_boot and n_boot > 0:
        rng = np.random.default_rng(seed)
        vals = []
        for _ in range(n_boot):
            idx = rng.integers(0, len(t), len(t))
            vals.append(_cif_at(t[idx], s[idx], grid))
        arr = np.asarray(vals)
        df["se"] = arr.std(axis=0, ddof=1)
        df["ci_low"] = np.clip(np.percentile(arr, 2.5, axis=0), 0, 1)
        df["ci_high"] = np.clip(np.percentile(arr, 97.5, axis=0), 0, 1)
    return df


def cif_at(df: pd.DataFrame, t: float) -> float:
    """从 CIF 表取某时点的累积发生率（阶跃，左连续）。"""
    sub = df[df["time"] <= t]
    return float(sub["cif"].iloc[-1]) if not sub.empty else 0.0


# ---------------------------------------------------------------------------
# Fine-Gray
# ---------------------------------------------------------------------------
def _fg_terms(X, eta, time, status, cause, G):
    """一次加权偏似然评估：返回 (loglik, grad, info, 事件时刻, 基线增量)。"""
    n, p = X.shape
    events = np.unique(time[(status == cause)])
    ll, grad, info = 0.0, np.zeros(p), np.zeros((p, p))
    h0 = []
    mx = float(eta.max())
    for ut in events:
        idx = np.where((time == ut) & (status == cause))[0]
        d = len(idx)
        # 仍在随访：权重 1；已竞争/删失：权重 G(T_i)/G(t)
        w = np.ones(n)
        early = time < ut
        w[early] = G(time[early]) / G(ut)
        w[early & (status == cause)] = 0.0   # 已发生目标事件者退出亚分布风险集
        ww = w * np.exp(eta - mx)
        s0 = ww.sum()
        if s0 <= 0:
            continue
        s0_raw = s0 * np.exp(mx)             # 还原未平移的 Σw·exp(η)
        s1 = (ww[:, None] * X).sum(axis=0)
        s2 = (ww[:, None, None] * (X[:, :, None] * X[:, None, :])).sum(axis=0)
        mean = s1 / s0
        ll += float(eta[idx].sum() - d * (np.log(s0) + mx))
        grad += X[idx].sum(axis=0) - d * mean
        info += d * (s2 / s0 - np.outer(mean, mean))
        h0.append((ut, d / s0_raw))
    return ll, grad, info, np.asarray([x[0] for x in h0]), np.asarray([x[1] for x in h0])


def finegray_fit(
    X: np.ndarray, time, status, cause: int = 1, max_iter: int = 50, tol: float = 1e-7
) -> dict:
    """Fine-Gray 亚分布风险回归（加权 Breslow 偏似然，Newton-Raphson）。"""
    X = np.asarray(X, float)
    t = np.asarray(time, float)
    s = np.asarray(status, int)
    n, p = X.shape
    # Fine & Gray 的 Ĝ 是「删失分布」，竞争事件必须一并当作删失：
    # 目标事件标 1、其余（真删失 + 竞争事件）标 0，否则竞争事件者会被永远留在
    # 风险集里，Ĝ 偏大、权重失真，sHR 与 cmprsk::crr 对不上。
    G = _km_censoring(t, (s == cause).astype(int))
    beta = np.zeros(p)
    eta = X @ beta
    for _it in range(max_iter):
        ll, grad, info, _, _ = _fg_terms(X, eta, t, s, cause, G)
        try:
            step = np.linalg.solve(info + 1e-9 * np.eye(p), grad)
        except np.linalg.LinAlgError:
            step = np.linalg.pinv(info) @ grad
        scale = 1.0
        for _ in range(25):
            cand = beta + scale * step
            ll_c = _fg_terms(X, X @ cand, t, s, cause, G)[0]
            if ll_c >= ll - 1e-10:
                break
            scale /= 2
        beta = beta + scale * step
        eta = X @ beta
        if np.max(np.abs(scale * step)) < tol:
            break
    ll, grad, info, ev_times, h0 = _fg_terms(X, eta, t, s, cause, G)
    cov = np.linalg.pinv(info)
    se = np.sqrt(np.maximum(np.diag(cov), 0))
    return {
        "beta": beta, "se": se, "cov": cov, "loglik": ll, "iter": _it + 1,
        "n": n, "events": int((s == cause).sum()),
        "competing": int(((s != 0) & (s != cause)).sum()),
        "event_times": ev_times, "baseline_hazard": h0,
        "G": G,
    }


def cif_predict(fit: dict, X: np.ndarray, times) -> np.ndarray:
    """由 Fine-Gray 模型预测给定协变量在各时点的 CIF，返回 (n, len(times))。"""
    X = np.asarray(X, float)
    eta = X @ fit["beta"]
    ev_t, h0 = fit["event_times"], fit["baseline_hazard"]
    H = np.cumsum(h0)
    out = np.zeros((X.shape[0], len(times)))
    for j, tt in enumerate(np.asarray(times, float)):
        k = np.searchsorted(ev_t, tt, side="right")
        Ht = H[k - 1] if k > 0 else 0.0
        out[:, j] = 1 - np.exp(-Ht * np.exp(eta))
    return out


def _fg_score_test(Xg: np.ndarray, time, status, cause: int = 1) -> tuple[float, float, int]:
    """Fine-Gray 模型在 β=0 处的 score 检验（检验 CIF 齐性）。"""
    t = np.asarray(time, float)
    s = np.asarray(status, int)
    G = _km_censoring(t, (s == cause).astype(int))
    _, grad, info, _, _ = _fg_terms(Xg, np.zeros(len(t)), t, s, cause, G)
    k = Xg.shape[1]
    if k == 0:
        return float("nan"), float("nan"), 0
    try:
        chi2 = float(grad @ np.linalg.pinv(info) @ grad)
    except np.linalg.LinAlgError:
        return float("nan"), float("nan"), k
    return chi2, float(st.chi2.sf(chi2, k)), k


def _permutation_cif_test(time, status, group, cause=1, n_perm=300, seed=42) -> float:
    """CIF 组间最大差异的置换检验 P 值（不依赖模型假设）。"""
    t, s, g = np.asarray(time, float), np.asarray(status, int), np.asarray(group)
    levels = [lv for lv in pd.unique(g) if pd.notna(lv)]
    if len(levels) < 2:
        return float("nan")
    grid = np.unique(t[s != 0])

    def stat(gg):
        curves = [np.interp(grid, cif_estimate(t[gg == lv], s[gg == lv], cause)["time"],
                            cif_estimate(t[gg == lv], s[gg == lv], cause)["cif"]) for lv in levels]
        return float(np.max(np.ptp(np.vstack(curves), axis=0)))

    obs = stat(g)
    rng = np.random.default_rng(seed)
    cnt = 0
    for _ in range(n_perm):
        if stat(rng.permutation(g)) >= obs - 1e-12:
            cnt += 1
    return float((cnt + 1) / (n_perm + 1))


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------
def _plot_cif(curves, curves_cmp, levels, group, gstr, data, time, hz, p_text,
              risk_table, risk_breaks, xlabel, ylabel, title, lw, p_xy, cause,
              show_competing):
    """CIF 图：曲线 + 95%CI 带 + 目标时点竖线 + 组间 P + Number at risk。

    版式与 KM 图保持一致（刻度对齐、两侧留白、P 值与图例互让），一组图放在
    同一篇论文里才不会一个样子一个样。
    """
    plt = style()
    labels = levels or ["全部"]
    # 各组最后一次事件的时刻不同，直接画会有一条先断、另一条还在走。统一拉到
    # 全局最大随访时间（值保持不变），与 KM 图的做法一致。
    tmax_all = max(float(c["time"].max())
                   for c in list(curves.values()) + list(curves_cmp.values()))
    for d in (curves, curves_cmp):
        for k, c in list(d.items()):
            if float(c["time"].iloc[-1]) < tmax_all:
                tail = c.iloc[[-1]].copy()
                tail.loc[tail.index[0], "time"] = tmax_all
                d[k] = pd.concat([c, tail], ignore_index=True)
    n_rows = 2 if risk_table else 1
    wide = bool(group and len(labels) >= 2)     # 图例在框外，要多留一列宽
    fig, axes = plt.subplots(
        n_rows, 1, figsize=(7.4 if wide else 6.6, 4.6),
        gridspec_kw={"height_ratios": [3.6, 1.0] if risk_table else [1.0]},
        sharex=True)
    ax = axes[0] if risk_table else axes

    top, tmax = 0.0, 0.0
    for i, lv in enumerate(labels):
        c = curves[lv]
        col = _PALETTE[i % len(_PALETTE)]
        n_lv = int((gstr == lv).sum()) if group else int(len(data))
        ax.step(c["time"], c["cif"], where="post", color=col, lw=lw,
                label=f"{lv}（n={n_lv}）" if group else f"全部（n={n_lv}）")
        if "ci_low" in c.columns:
            ax.fill_between(c["time"], c["ci_low"], c["ci_high"], step="post",
                            color=col, alpha=0.16, lw=0)
            top = max(top, float(c["ci_high"].max()))
        else:
            top = max(top, float(c["cif"].max()))
        tmax = max(tmax, float(c["time"].max()))
        if show_competing and lv in curves_cmp:
            d = curves_cmp[lv]
            # 不逐组进图例：三组叠加时图例会有 6 项，压住虚线本身
            ax.step(d["time"], d["cif"], where="post", color=col, lw=lw * 0.8, ls="--")

    ax.set_ylim(0, min(1.0, max(top, 0.05) * 1.06))
    ax.set_xlim(0, tmax)
    lo, hi = ax.get_xlim()
    pad = 0.03 * (hi - lo)
    ax.set_xlim(lo - pad, hi + pad)
    if lo <= hz <= hi:
        ax.axvline(hz, ls=":", color="#8a8a8a", lw=1)
        ax.annotate(f"{hz:g}", xy=(hz, ax.get_ylim()[1]), xytext=(3, -11),
                    textcoords="offset points", fontsize=8, color="#6b6b6b")

    p_txt = None
    if p_text:
        p_txt = ax.text(p_xy[0], p_xy[1], p_text, transform=ax.transAxes, fontsize=9,
                        ha="left", va="top" if p_xy[1] > 0.5 else "bottom")
    ax.set_ylabel(ylabel or f"累积发生率（事件 {cause}）")
    ax.set_title(title or "竞争风险累积发生率曲线（Aalen–Johansen）",
                 loc="left" if wide else "center")
    ax.grid(ls=":", color="#ededed")
    ax.set_axisbelow(True)
    if show_competing:
        ax.plot([], [], ls="--", color="#8a8a8a", lw=max(lw * 0.8, 1.0),
                label="竞争事件（虚线）")
    # CIF 曲线从 0 一路爬升，右上角被曲线和置信带占满、左下角又被起步段占住，
    # 图例放哪儿都会压住一条线（白底遮挡只是把"字叠线"换成"线断了"）。
    # 多组时把图例挪到坐标区右侧外面；只有一组且没叠竞争事件时，图例是多余的
    # （标题和纵轴已经说明画的是什么），直接不要。
    leg = None
    if group and len(labels) >= 2:
        leg = ax.legend(frameon=False, fontsize=9, loc="upper left",
                        bbox_to_anchor=(1.01, 1.0), borderaxespad=0)
    elif show_competing:
        leg = ax.legend(frameon=False, fontsize=9, loc="upper left")
    # 风险表与横轴用同一组刻度，数字必然落在刻度正下方
    ax.set_xticks(risk_breaks)

    if risk_table:
        ax2 = axes[1]
        k = len(labels)
        ypos = np.arange(k)[::-1]
        ax2.set_ylim(-0.6, k - 0.4)
        ax2.set_xlim(*ax.get_xlim())
        ax2.set_yticks(ypos, labels, fontsize=8.5)
        ax2.tick_params(axis="y", length=0)
        for i, lv in enumerate(labels):
            c = curves[lv]
            for b in risk_breaks:
                sub = c[c["time"] <= b]
                n = int(sub["n_risk"].iloc[-1]) if not sub.empty else int(c["n_risk"].iloc[0])
                ax2.text(b, ypos[i], str(n), ha="center", va="center", fontsize=8.5)
        ax2.set_xlabel(xlabel or f"时间（{time}）")
        ax2.set_ylabel("风险人数", fontsize=8.5, rotation=0, labelpad=26, va="center")
        for spine in ("top", "right", "left"):
            ax2.spines[spine].set_visible(False)
    else:
        ax.set_xlabel(xlabel or f"时间（{time}）")

    if p_txt is not None and leg is not None:
        avoid_legend_clash(fig, ax, p_txt, leg)
    fig.tight_layout()
    return fig


def competing_risk(
    df: pd.DataFrame,
    time: str,
    status: str,
    run: RunContext | None = None,
    group: str | None = None,
    covariates: list[str] | None = None,
    categorical: list[str] | None = None,
    cause: int = 1,
    horizon: float | None = None,
    n_boot: int = 200,
    n_perm: int = 300,
    risk_table: bool = True,
    risk_breaks: list[float] | None = None,
    show_competing: bool = False,
    p_xy: tuple[float, float] = (0.02, 0.94),
    xlabel: str | None = None,
    ylabel: str | None = None,
    title: str | None = None,
    lw: float = 1.8,
    dpi: int = 300,
    fmt: str = "png",
    export: str | tuple[str, ...] | None = None,
    plot: bool = True,
    engine: str = "auto",
) -> Result:
    """竞争风险一站式：CIF（分组）+ 组间检验 + Fine-Gray 回归 + 列线图。

    参数
    ----
    status
        0=删失，``cause``（默认 1）=目标事件，其余非 0 值=竞争事件。
    horizon
        关心的时点（如 36 月）；缺省取随访时间的 75% 分位。该时点的 CIF 与 95%CI
        单独出一张表（``cif_at_horizon``），论文里报的就是这张。
    show_competing
        同图叠加竞争事件的累积发生率（虚线）。只在需要说明"竞争事件确实不少、
        所以不能按删失处理"时开。它不能和 1−KM 混为一谈。
    """
    require_columns(df, [time, status] + ([group] if group else []) + (covariates or []),
                    "竞争风险")
    cols = list(dict.fromkeys([time, status] + ([group] if group else []) + (covariates or [])))
    data = df[cols].dropna().copy()
    data[time] = pd.to_numeric(data[time], errors="coerce")
    data[status] = pd.to_numeric(data[status], errors="coerce")
    data = data[np.isfinite(data[time]) & np.isfinite(data[status]) & (data[time] >= 0)]
    if len(data) < 30:
        raise ValueError(f"有效样本仅 {len(data)} 例，竞争风险模型不稳定")

    t = data[time].to_numpy(float)
    s = data[status].to_numpy(int)
    if not np.any(s == cause):
        raise ValueError(f"没有目标事件（status={cause}）；请确认状态编码")
    hz = float(horizon) if horizon is not None else float(np.quantile(t, 0.75))

    res = Result.create("竞争风险分析", run, n=int(len(data)),
                        events=int((s == cause).sum()),
                        competing=int(((s != 0) & (s != cause)).sum()),
                        censored=int((s == 0).sum()), cause=int(cause), horizon=hz)

    # ---- CIF ----
    plt = style() if plot else None
    risk_breaks = list(risk_breaks) if risk_breaks else nice_breaks(float(t.max()))
    levels = sorted(data[group].dropna().astype("string").unique().tolist()) if group else []
    gstr = data[group].astype("string").to_numpy() if group else None
    curves: dict[str, pd.DataFrame] = {}
    curves_cmp: dict[str, pd.DataFrame] = {}
    # 竞争事件的 CIF：把所有"非删失且非目标事件"的编码统一映射成 2 再估一次，
    # 这样状态里写 2/3/4 都认，不要求竞争事件只有一种编码
    s_cmp = np.where((s != 0) & (s != cause), 2, s) if show_competing else None

    if group:
        frames = []
        for lv in levels:
            m = gstr == lv
            c = cif_estimate(t[m], s[m], cause, n_boot=n_boot)
            curves[lv] = c
            frames.append(c.assign(group=lv))
            if show_competing:
                curves_cmp[lv] = cif_estimate(t[m], s_cmp[m], 2, n_boot=n_boot)
            res.add_metric(f"cif_{lv}_at_{hz:g}", round(cif_at(c, hz), 4))
        cif_all = pd.concat(frames, ignore_index=True).round(5)
        res.add_table("cif_by_group", cif_all)
    else:
        c = cif_estimate(t, s, cause, n_boot=n_boot)
        curves["全部"] = c
        cif_all = c.round(5)
        res.add_table("cif", cif_all)
        res.add_metric(f"cif_at_{hz:g}", round(cif_at(c, hz), 4))
        if show_competing:
            curves_cmp["全部"] = cif_estimate(t, s_cmp, 2, n_boot=n_boot)

    # 关心时点的 CIF + 95%CI：正文和表格要的就是这一行，不给人再自己插值
    hz_rows = []
    for lv, c in curves.items():
        sub = c[c["time"] <= hz]
        row = sub.iloc[-1] if not sub.empty else c.iloc[0]
        has_ci = "ci_low" in c.columns and n_boot and n_boot > 0
        hz_rows.append({
            "组别": lv,
            "n": int((gstr == lv).sum()) if group else int(len(data)),
            f"{hz:g} 时累积发生率": round(float(row["cif"]), 4),
            "95%CI下限": round(float(row["ci_low"]), 4) if has_ci else "-",
            "95%CI上限": round(float(row["ci_high"]), 4) if has_ci else "-",
            "该时点风险人数": int(row["n_risk"]),
        })
    res.add_table("cif_at_horizon", pd.DataFrame(hz_rows))

    p_main = None
    if group and len(levels) >= 2:
        Xg = pd.get_dummies(data[group].astype("string"), drop_first=True).to_numpy(float)
        chi2, p, dof = _fg_score_test(Xg, t, s, cause)
        p_perm = _permutation_cif_test(t, s, data[group].to_numpy(), cause, n_perm=n_perm)
        res.add_metric("fg_score_chi2", chi2)
        res.add_metric("fg_score_p", fmt_p(p))
        res.add_metric("permutation_p", fmt_p(p_perm))
        p_main = f"Fine-Gray score {p_label(p)}；置换 {p_label(p_perm)}"
        res.add_text(
            f"{group} 各组目标事件累积发生率的组间比较：Fine-Gray score 检验 "
            f"χ²={chi2:.2f}，df={dof}，{p_label(p)}；CIF 最大差异置换检验 "
            f"{p_label(p_perm)}（{n_perm} 次置换，作稳健性对照）。"
        )
    elif group:
        res.warn("分组只有一个水平，跳过组间比较")

    if plot:
        fig = _plot_cif(curves, curves_cmp, levels, group, gstr, data, time, hz, p_main,
                        risk_table, risk_breaks, xlabel, ylabel, title, lw, p_xy,
                        cause, show_competing)
        key = f"cif_by_group" if group else "cif"
        if fmt != "png":
            key = f"{key}.{fmt}"
        res.add_figure(fig, key, dpi=dpi)
        plt.close(fig)

    # ---- Fine-Gray 回归 ----
    if covariates:
        X, names, refs = design_matrix(data, covariates, categorical)
        X = X[:, 1:]
        names = names[1:]
        from .r_backend import resolve_engine

        eng, detail = resolve_engine(engine, ("cmprsk",))
        if eng == "r":
            from .r_backend import r_crr

            rr = r_crr(t, s, pd.DataFrame(X, columns=names), cause)
            _, _, _, ev_t, h0 = _fg_terms(X, X @ rr["beta"], t, s, cause, _km_censoring(t, s))
            fit = {"beta": rr["beta"], "se": rr["se"], "loglik": rr["loglik"],
                   "event_times": ev_t, "baseline_hazard": h0,
                   "events": int((s == cause).sum()),
                   "competing": int(((s != 0) & (s != cause)).sum())}
            engine_used = "r:cmprsk"
        else:
            fit = finegray_fit(X, t, s, cause)
            engine_used = "python"
        beta, se = fit["beta"], fit["se"]
        z = np.divide(beta, se, out=np.full_like(beta, np.nan), where=se > 0)
        pv = 2 * st.norm.sf(np.abs(z))
        tab = pd.DataFrame({
            "变量": names, "β": beta, "SE": se,
            "sHR": np.exp(beta),
            "sHR 95%CI下限": np.exp(beta - 1.96 * se),
            "sHR 95%CI上限": np.exp(beta + 1.96 * se),
            "Z": z, "P值": [fmt_p(float(x)) for x in pv],
        })
        res.add_table("finegray", tab.round(4))
        res.add_metric("fg_loglik", float(fit["loglik"]))
        res.add_metric("engine", engine_used)
        res.add_metric("engine_detail", detail)
        res.add_metric("fg_aic", float(-2 * fit["loglik"] + 2 * len(beta)))
        if refs:
            res.add_metric("reference_levels", refs)

        pred = cif_predict(fit, X, [hz])[:, 0]
        res.add_metric(f"predicted_cif_median_at_{hz:g}", round(float(np.median(pred)), 4))
        res.add_table("predicted_cif", pd.DataFrame({
            "观测": np.arange(1, len(pred) + 1), f"预测CIF@{hz:g}": np.round(pred, 4),
        }))
        if np.any(se > 5):
            res.warn("部分 sHR 的 SE 过大，可能事件数不足或存在强共线性")

        # 列线图
        terms = []
        for j, nm in enumerate(names):
            contrib = beta[j] * X[:, j]
            terms.append({"name": nm, "beta": float(beta[j]), "min": float(contrib.min()),
                          "max": float(contrib.max()), "range": float(contrib.max() - contrib.min()),
                          "x_min": float(X[:, j].min()), "x_med": float(np.median(X[:, j])),
                          "x_max": float(X[:, j].max())})
        R = max(x["range"] for x in terms) or 1.0
        lp_min = float(sum(x["min"] for x in terms))
        total_max = 100 * sum(x["range"] for x in terms) / R
        H0 = float(np.cumsum(fit["baseline_hazard"])[np.searchsorted(
            fit["event_times"], hz, side="right") - 1]) if np.any(fit["event_times"] <= hz) else 0.0

        def cif_of(total: float) -> float:
            return float(1 - np.exp(-H0 * np.exp(lp_min + R / 100 * total)))

        grid = np.linspace(0, total_max, 21)
        res.add_table("nomogram_mapping", pd.DataFrame({
            "总分": np.round(grid, 1), f"预测CIF@{hz:g}": [round(cif_of(x), 4) for x in grid],
        }))
        rows = []
        for x in terms:
            for tag, xv in (("最小", x["x_min"]), ("中位", x["x_med"]), ("最大", x["x_max"])):
                rows.append({"变量": x["name"], "取值": round(xv, 3), "位置": tag,
                             "得分": round(100 * (x["beta"] * xv - x["min"]) / R, 1)})
        res.add_table("nomogram_points", pd.DataFrame(rows))
        res.add_metric("total_points_max", round(total_max, 1))
        res.add_metric("cif_at_total0", round(cif_of(0), 4))
        res.add_metric("cif_at_total_max", round(cif_of(total_max), 4))

        if plot:
            # 画布 x 轴要同时容下两把尺子：上方得分 0~100，下方总分 0~total_max。
            # total_max 超过 100 时（本例 218 分）只按 108 给画布，右侧的概率刻度
            # 会画到坐标区外面，图上只剩几个飘着的数字
            fig, ax = plt.subplots(figsize=(max(7.6, 0.055 * total_max + 2.4),
                                            0.62 * len(terms) + 2.4))
            ax.set_xlim(-8, max(108.0, total_max * 1.04))
            ax.set_ylim(-2.4, len(terms) + 0.8)
            ax.axis("off")
            ax.plot([0, 100], [len(terms), len(terms)], color="black", lw=1.2)
            for q in range(0, 101, 20):
                ax.plot([q, q], [len(terms), len(terms) - 0.12], color="black", lw=0.9)
                ax.text(q, len(terms) + 0.12, str(q), ha="center", va="bottom", fontsize=9)
            ax.text(-6, len(terms), "得分", ha="right", va="center", fontsize=10, fontweight="bold")
            for k, x in enumerate(terms):
                yv = len(terms) - 1 - k
                span = 100 * x["range"] / R
                ax.plot([0, span], [yv, yv], color="#722ed1", lw=1.6)
                for xv, lab in ((x["x_min"], f"{x['x_min']:g}"), (x["x_max"], f"{x['x_max']:g}")):
                    pt = 100 * (x["beta"] * xv - x["min"]) / R
                    ax.plot([pt, pt], [yv, yv + 0.1], color="#722ed1", lw=1)
                    ax.text(pt, yv - 0.16, lab, ha="center", va="top", fontsize=8.5)
                ax.text(-6, yv, x["name"], ha="right", va="center", fontsize=9.5)
            ax.plot([0, total_max], [-1.1, -1.1], color="black", lw=1.2)
            for q in np.linspace(0, total_max, 6):
                ax.plot([q, q], [-1.1, -0.96], color="black", lw=0.9)
                # 同一根轴上是两把尺子：上排灰字是总分，下排黑字是对应的 CIF。
                # 只标 CIF 的话，"总分 150 分对应多少风险"就得自己去查表
                ax.text(q, -0.9, f"{q:.0f}", ha="center", va="bottom", fontsize=7.5,
                        color="#8a8a8a")
                ax.text(q, -1.3, f"{cif_of(q):.2f}", ha="center", va="top", fontsize=8.5)
            ax.text(-6, -0.9, "总分", ha="right", va="bottom", fontsize=8, color="#8a8a8a")
            ax.text(-6, -1.3, f"{hz:g} 时 CIF", ha="right", va="top", fontsize=9.5,
                    fontweight="bold")
            ax.set_title("竞争风险列线图（Fine-Gray）")
            res.add_figure(fig, "nomogram_competing")
            plt.close(fig)

        res.add_text(
            f"Fine-Gray 模型纳入 {len(names)} 个自变量，目标事件 {fit['events']} 例、"
            f"竞争事件 {fit['competing']} 例；sHR>1 表示亚分布风险升高。"
        )
    else:
        res.add_text(
            f"共 {len(data)} 例：目标事件 {int((s == cause).sum())} 例、"
            f"竞争事件 {int(((s != 0) & (s != cause)).sum())} 例、删失 {int((s == 0).sum())} 例；"
            # 正文这句话要的是**总体** CIF。分组时表名是 cif_by_group，
            # 早先按 "cif" 取不到就回落到一张 time=0/cif=0 的假表，
            # 于是无论数据如何都打印 0.0% —— 看着像"零发生"，其实是取错了表。
            f"{hz:g} 时点总体 CIF="
            f"{cif_at(cif_estimate(t, s, cause, n_boot=0), hz):.1%}。"
        )

    res.add_text("竞争事件不能按删失处理；本分析的 CIF 与 sHR 均按竞争风险框架估计。")
    _export_competing(res, export)
    res.save()
    return res


def _export_competing(res: Result, export) -> None:
    """导出目标时点 CIF 表与 Fine-Gray 表（论文里直接用的两张）。"""
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    plans = [("cif_at_horizon", "表 目标时点的累积发生率（含 95%CI）"),
             ("finegray", "表 Fine-Gray 亚分布风险模型")]
    files: list[str] = []
    for key, caption in plans:
        if key not in res.tables:
            continue
        t = res.tables[key]
        if "excel" in exports:
            files.append(str(write_xlsx_table(res.run.tables_dir / f"{key}.xlsx",
                                              t.astype(str).values.tolist(),
                                              sheet_name=key[:28])))
        if "word" in exports:
            files.append(str(write_docx_table(res.run.tables_dir / f"{key}.docx",
                                              [list(t.columns)] + t.astype(str).values.tolist(),
                                              title=caption)))
    if files:
        res.add_metric("files", files)


# ---------------------------------------------------------------------------
# 比例子分布风险检验（Fine-Gray 版的 cox.zph）
# ---------------------------------------------------------------------------
def _fg_schoenfeld(X: np.ndarray, eta: np.ndarray, t: np.ndarray, s: np.ndarray,
                   cause: int, G) -> tuple[np.ndarray, np.ndarray]:
    """Fine-Gray 的 Schoenfeld 残差：每个目标事件一行 ``x_i − 加权风险集均值``。

    权重与 :func:`_fg_terms` 完全一致（Ĝ 比 × exp(η)），所以残差检验的是
    「亚分布风险比是否随时间恒定」，而不是 cause-specific 的 PH。
    """
    n = len(t)
    rows, times = [], []
    for ut in np.unique(t[s == cause]):
        idx = np.where((t == ut) & (s == cause))[0]
        w = np.ones(n)
        early = t < ut
        w[early] = G(t[early]) / G(ut)
        w[early & (s == cause)] = 0.0
        ww = w * np.exp(eta - eta.max())
        s0 = ww.sum()
        if s0 <= 0:
            continue
        mean = (ww[:, None] * X).sum(axis=0) / s0
        for i in idx:
            rows.append(X[i] - mean)
        times.append(np.full(len(idx), float(ut)))
    if not rows:
        return np.zeros((0, X.shape[1])), np.zeros(0)
    return np.asarray(rows), np.concatenate(times)


def _fg_tt_fit(X: np.ndarray, t: np.ndarray, s: np.ndarray, cause: int, G,
               gfun, gidx: list[int], max_iter: int = 50, tol: float = 1e-7) -> dict:
    """时依 Fine-Gray：``η_i(t)=βx_i + Σ_k γ_k·x_ik·g(t)``。

    关键点：``g(t)`` 取**风险集时刻**（当前事件时刻），不是受试者自己的随访时间。
    用后者等于把结局时间塞进协变量，零效应也会做出极强的"时依"假象。
    """
    X = np.asarray(X, float)
    n, p = X.shape
    q = len(gidx)
    events = np.unique(t[s == cause])

    def terms(bq: np.ndarray):
        ll, grad = 0.0, np.zeros(p + q)
        info = np.zeros((p + q, p + q))
        for ut in events:
            idx = np.where((t == ut) & (s == cause))[0]
            d = len(idx)
            gt = float(gfun(np.array([ut]))[0])
            Z = np.column_stack([X, X[:, gidx] * gt])
            w = np.ones(n)
            early = t < ut
            w[early] = G(t[early]) / G(ut)
            w[early & (s == cause)] = 0.0
            eta = Z @ bq
            mx = float(eta.max())
            ww = w * np.exp(eta - mx)
            s0 = ww.sum()
            if s0 <= 0:
                continue
            s1 = (ww[:, None] * Z).sum(axis=0)
            s2 = (ww[:, None, None] * (Z[:, :, None] * Z[:, None, :])).sum(axis=0)
            mean = s1 / s0
            ll += float(eta[idx].sum() - d * (np.log(s0) + mx))
            grad += Z[idx].sum(axis=0) - d * mean
            info += d * (s2 / s0 - np.outer(mean, mean))
        return ll, grad, info

    bq = np.zeros(p + q)
    ll, grad, info = terms(bq)
    for _it in range(max_iter):
        try:
            step = np.linalg.solve(info + 1e-9 * np.eye(p + q), grad)
        except np.linalg.LinAlgError:
            step = np.linalg.pinv(info) @ grad
        scale = 1.0
        for _ in range(25):
            cand = bq + scale * step
            ll_c = terms(cand)[0]
            if ll_c >= ll - 1e-10:
                break
            scale /= 2
        bq = bq + scale * step
        ll, grad, info = terms(bq)
        if np.max(np.abs(scale * step)) < tol:
            break
    cov = np.linalg.pinv(info)
    return {"beta": bq[:p], "gamma": bq[p:], "cov": cov, "loglik": ll, "iter": _it + 1}


def competing_ph(
    df: pd.DataFrame,
    time: str,
    event: str,
    xs: list[str],
    cause: int = 1,
    transform: str = "km",
    categorical: list[str] | None = None,
    digits: int = 3,
    alpha: float = 0.05,
    plot: bool = True,
    run: RunContext | None = None,
) -> Result:
    """竞争风险下两条路线的比例风险检验。

    为什么不能只用 ``cox.zph``
    ------------------------
    竞争风险有两个模型，PH 的含义不同，必须**分别检验**：

    * **cause-specific Cox**：把竞争事件当删失，估计病因别 HR。它的 PH 检验就是
      普通的 ``cox.zph``（本函数第一张表）。
    * **Fine-Gray 亚分布风险**：估计 sHR。它的"比例性"指亚分布风险比随时间恒定，
      要用 Fine-Gray 权重下的 Schoenfeld 残差检验（第二张表）。两者可以一个成立、
      另一个不成立，投稿时按你报告的是 HR 还是 sHR 选对应的表。

    输出
    ----
    ``cause_specific_ph`` / ``cause_specific_global``：病因别 Cox 的逐变量与全局检验；
    ``finegray_ph`` / ``finegray_global``：Fine-Gray 的逐变量（加 x·g(t) 后 LRT）与全局；
    ``ph_residuals_finegray``：Fine-Gray 残差图（有斜率即提示比例性不成立）。
    """
    from .ph import _plot_residuals, _time_transform, cox_zph

    if transform not in ("km", "rank", "identity", "log"):
        raise ValueError("transform 只能是 km / rank / identity / log")
    cols = list(dict.fromkeys([time, event, *xs]))
    require_columns(df, cols, "竞争风险 PH 检验")
    data = df[cols].copy()
    data[time] = pd.to_numeric(data[time], errors="coerce")
    data = data[np.isfinite(data[time])]
    data[event] = pd.to_numeric(data[event], errors="coerce").fillna(0).astype(int)
    t = data[time].to_numpy(dtype=float)
    s = data[event].to_numpy(dtype=int)
    n_target = int((s == cause).sum())
    n_comp = int(((s != 0) & (s != cause)).sum())
    if n_target < 10:
        raise ValueError(f"目标事件仅 {n_target} 例，PH 检验功效不足（建议 ≥10）")

    res = Result.create(
        "竞争风险比例风险检验", run, n=int(len(data)), n_target=n_target,
        n_competing=n_comp, cause=cause, transform=transform,
    )
    res.add_text(
        f"目标事件（cause={cause}）{n_target} 例，竞争事件 {n_comp} 例。"
        "下面两张表分别对应 cause-specific Cox（HR）与 Fine-Gray（sHR），按你报告哪个效应选哪张。"
    )

    # ---- 1. cause-specific Cox：直接复用 cox.zph ----
    sub = data.assign(_cs_event=(s == cause).astype(int))
    cs = cox_zph(sub, time=time, event="_cs_event", xs=xs, transform=transform,
                 categorical=categorical, digits=digits, alpha=alpha, plot=False,
                 run=res.run)
    res.add_table("cause_specific_ph", cs.tables["ph_test"])
    res.add_table("cause_specific_global", cs.tables["ph_global"])
    n_cs_bad = int(cs.metrics.get("n_violate", 0))
    res.add_metric("cause_specific_violate", n_cs_bad)
    res.add_text(
        f"cause-specific Cox：全局 χ²={cs.tables['ph_global'].iloc[0]['χ²']}，"
        f"P={cs.tables['ph_global'].iloc[0]['P值']}；{n_cs_bad} 个变量提示违反。"
    )

    # ---- 2. Fine-Gray：加 x·g(t) 做 LRT ----
    X, names, refs = design_matrix(data, xs, categorical)
    Xc = X[:, 1:]
    fit0 = finegray_fit(Xc, t, s, cause)
    G = fit0["G"]
    ev_times = np.unique(t[s == cause])
    g_ev = _time_transform(ev_times, transform)
    if transform == "rank":
        g_ev = st.rankdata(ev_times)

    def gfun(x):
        return np.interp(np.asarray(x, float), ev_times, g_ev)

    rows, pvals, chis = [], [], []
    p_terms = Xc.shape[1]
    for k, nmv in enumerate(names[1:]):
        try:
            f1 = _fg_tt_fit(Xc, t, s, cause, G, gfun, [k])
            chi2 = max(2.0 * (float(f1["loglik"]) - float(fit0["loglik"])), 0.0)
            pv = float(st.chi2.sf(chi2, 1))
        except Exception:
            chi2, pv = float("nan"), float("nan")
        chis.append(chi2)
        pvals.append(pv)
    q = fdr_bh(pvals)
    for k, nmv in enumerate(names[1:]):
        rows.append({
            "变量": nmv, "χ²": round(chis[k], 3) if np.isfinite(chis[k]) else None,
            "df": 1,
            "P值": fmt_p(pvals[k]) + p_stars(pvals[k]) if np.isfinite(pvals[k]) else "-",
            "P(FDR)": fmt_p(q[k]) + p_stars(q[k]) if np.isfinite(q[k]) else "-",
            "结论": "违反比例性" if np.isfinite(pvals[k]) and pvals[k] < alpha else "未见违反",
        })
    fg_tbl = pd.DataFrame(rows)

    fg_all = None
    try:
        fg_all = _fg_tt_fit(Xc, t, s, cause, G, gfun, list(range(p_terms)))
        chi2_g = max(2.0 * (float(fg_all["loglik"]) - float(fit0["loglik"])), 0.0)
        p_g = float(st.chi2.sf(chi2_g, p_terms)) if p_terms else float("nan")
    except Exception:
        chi2_g, p_g = float("nan"), float("nan")

    res.add_table("finegray_ph", fg_tbl)
    res.add_table("finegray_global", pd.DataFrame([{
        "检验": f"全局（{p_terms} 个系数）",
        "χ²": round(chi2_g, 3) if np.isfinite(chi2_g) else None,
        "df": p_terms,
        "P值": fmt_p(p_g) + p_stars(p_g) if np.isfinite(p_g) else "-",
        "结论": "违反比例性" if np.isfinite(p_g) and p_g < alpha else "未见违反",
    }]))
    bad_fg = fg_tbl.loc[fg_tbl["结论"] == "违反比例性", "变量"].tolist()
    res.add_metric("finegray_violate", len(bad_fg))
    res.add_metric("finegray_global_p", fmt_p(p_g) if np.isfinite(p_g) else "-")

    # 亚分布风险比随时间的实际形状：比 P 值更能说明"要不要紧"
    if fg_all is not None and np.isfinite(chi2_g):
        try:
            cov_g = np.asarray(fg_all["cov"], float)
            b_all = np.asarray(fg_all["beta"], float)
            gm_all = np.asarray(fg_all["gamma"], float)
            p_terms_n = len(b_all)
            tq = np.quantile(t[s == cause], [0.25, 0.5, 0.75])
            gq = gfun(tq)
            shr_rows = []
            for k, nmv in enumerate(names[1:]):
                for j, tval in enumerate(tq):
                    b = b_all[k]
                    gm = gm_all[k]
                    var = (cov_g[k, k] + gq[j] ** 2 * cov_g[p_terms_n + k, p_terms_n + k]
                           + 2 * gq[j] * cov_g[k, p_terms_n + k])
                    se = float(np.sqrt(max(var, 1e-12)))
                    lp = b + gm * gq[j]
                    shr_rows.append({
                        "变量": nmv, "时间点": f"P{[25, 50, 75][j]}",
                        "t": round(float(tval), 2),
                        "sHR": round(float(np.exp(lp)), digits),
                        "sHR 95%CI": (f"{np.exp(lp - 1.96 * se):.{digits}f}–"
                                      f"{np.exp(lp + 1.96 * se):.{digits}f}"),
                    })
            res.add_table("shr_over_time", pd.DataFrame(shr_rows))
            res.add_text(
                "shr_over_time：亚分布风险比在随访早/中/晚期的取值。"
                "若跨度很大（如 3.0 → 1.1），说明用一个 sHR 描述整个随访期会误导。"
            )
        except Exception as exc:      # pragma: no cover
            res.warn(f"SHR(t) 估计失败：{type(exc).__name__}")

    cs_bad = n_cs_bad > 0
    if bad_fg and cs_bad:
        res.add_text(
            f"两条路线都提示时依：Fine-Gray 侧 {bad_fg}。"
            "sHR 只是随访期内的平均值，建议报告 shr_over_time 的分时段 sHR，"
            "或改用时依 Fine-Gray 模型。"
        )
        res.warn(f"Fine-Gray 比例性不成立：{bad_fg}")
    elif bad_fg and not cs_bad:
        res.add_text(
            f"病因别 Cox 的 PH 成立，但 Fine-Gray 侧 {bad_fg} 提示 sHR 随时间变化。"
            "这在竞争风险里很常见：竞争事件会「消耗」风险集，使亚分布风险比即使病因别 HR "
            "恒定时也随时间衰减。判断是否影响结论，看 shr_over_time 的跨度是否在临床上有意义；"
            "跨度小（如 1.2→1.0）可直接报告平均 sHR 并在局限性中说明。"
        )
        res.warn("Fine-Gray 侧 sHR 随时间变化（病因别 PH 成立，多为竞争事件的结构性效应）")
    else:
        res.add_text(
            "Fine-Gray 侧未发现违反比例性的证据；样本量小时功效有限，"
            "必须结合下面的残差图看，不要只报 P 值。"
        )

    # ---- 3. 残差图 ----
    if plot:
        eta = Xc @ fit0["beta"]
        resid, rtimes = _fg_schoenfeld(Xc, eta, t, s, cause, G)
        if len(resid) >= 5:
            sd = np.maximum(resid.std(axis=0), 1e-12)
            rstar = resid / sd
            g = _time_transform(rtimes, transform)
            _plot_residuals(rstar, rtimes, names[1:], g, transform, res,
                            key="ph_residuals_finegray")
            res.add_text("残差图为 Fine-Gray 加权 Schoenfeld 残差；有斜率即提示比例性不成立。")
        else:
            res.warn("目标事件过少，无法绘制稳定的残差图")

    if refs:
        res.add_text("分类变量参考水平：" + "；".join(f"{k0}={v0}" for k0, v0 in refs.items()))
    res.save()
    return res
