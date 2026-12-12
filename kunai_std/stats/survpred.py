"""生存模型评价：C-index、时间依赖 ROC/AUC 与生存决策曲线（DCA）。

三个问题，三种答案
------------------
1. "模型排序能力如何？" → **Harrell C-index**（0.5=瞎猜，0.7=临床可用，>0.8=优秀）
2. "5 年 AUC 是多少？" → **时间依赖 ROC**，病例定义为 t 前发生事件，对照为 t 时仍无事件
3. "按这个阈值干预，净获益比全干预/不干预高吗？" → **生存 DCA**

为什么不能直接用二分类指标
--------------------------
随访时间不同、删失混杂。t 时刻的"对照"必须权重 ``1/Ĝ(t)``、病例权重 ``1/Ĝ(Tᵢ)``
（Ĝ 为删失 KM），否则早删失者被当成"健康人"，AUC 与净获益都会偏。

``risk`` 约定：**数值越大 = 风险越高**。若你的模型输出的是生存概率，请先取负或
用 ``1 − S(t)`` 转换。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from .nri_idi import _km_censoring


def c_index(time, event, risk, n_boot: int = 0, seed: int = 42) -> dict:
    """Harrell 一致性指数及其 Bootstrap 置信区间。"""
    t = np.asarray(time, float)
    e = np.asarray(event, int)
    r = np.asarray(risk, float)
    ok = np.isfinite(t) & np.isfinite(r) & np.isfinite(e)
    t, e, r = t[ok], e[ok], r[ok]

    num = den = 0.0
    for i in np.where(e == 1)[0]:
        later = (t > t[i]) | ((t == t[i]) & (e == 0))
        if not later.any():
            continue
        d = r[i] - r[later]
        num += float((d > 0).sum() + 0.5 * (d == 0).sum())
        den += float(later.sum())
    c = num / den if den > 0 else float("nan")

    out = {"c_index": c, "n_pairs": int(den), "n": len(t), "events": int(e.sum())}
    if n_boot:
        rng = np.random.default_rng(seed)
        vals = []
        for _ in range(n_boot):
            idx = rng.integers(0, len(t), len(t))
            if np.unique(e[idx]).size < 2:
                continue
            vals.append(c_index(t[idx], e[idx], r[idx])["c_index"])
        vals = np.asarray([v for v in vals if np.isfinite(v)])
        if len(vals) > 20:
            out["ci_low"] = float(np.percentile(vals, 2.5))
            out["ci_high"] = float(np.percentile(vals, 97.5))
            out["se"] = float(vals.std(ddof=1))
    return out


def _breslow(time, event, lp):
    """给定线性预测值，Breslow 基线累积风险 H0(t)（以 lp 均值中心化）。"""
    t = np.asarray(time, float)
    e = np.asarray(event, int)
    lp = np.asarray(lp, float)
    lp_c = lp - lp.mean()
    ev_times = np.unique(t[e == 1])
    h0 = []
    for ut in ev_times:
        risk = t >= ut
        d = int(((t == ut) & (e == 1)).sum())
        h0.append(d / max(float(np.exp(lp_c[risk]).sum()), 1e-12))
    return ev_times, np.cumsum(h0)


def _h0_at(ev_times, H, tt) -> float:
    k = int(np.searchsorted(ev_times, tt, side="right"))
    return float(H[k - 1]) if k > 0 else 0.0


def risk_to_prob(time, event, risk, times) -> np.ndarray:
    """把风险评分转成各时点的事件概率 (n, len(times))，供校准与 DCA 使用。

    用 Breslow 基线：``S_i(t)=exp(−H₀(t)·exp(lp_i−mean(lp)))``。
    """
    t = np.asarray(time, float)
    e = np.asarray(event, int)
    r = np.asarray(risk, float)
    ev_times, H = _breslow(t, e, r)
    lp_c = r - r.mean()
    out = np.zeros((len(r), len(times)))
    for j, tt in enumerate(np.asarray(times, float)):
        out[:, j] = 1 - np.exp(-_h0_at(ev_times, H, tt) * np.exp(lp_c))
    return np.clip(out, 0, 1)


def _weighted_auc(case_r, case_w, ctrl_r, ctrl_w) -> float:
    """加权 Mann-Whitney AUC（并列计 0.5）。"""
    if len(case_r) == 0 or len(ctrl_r) == 0:
        return float("nan")
    num = 0.0
    for r, w in zip(case_r, case_w, strict=False):
        d = r - ctrl_r
        num += w * float((ctrl_w * ((d > 0) + 0.5 * (d == 0))).sum())
    return float(num / (case_w.sum() * ctrl_w.sum()))


def time_auc(time, event, risk, times) -> pd.DataFrame:
    """时间依赖 AUC（cumulative/dynamic，IPW）。"""
    t = np.asarray(time, float)
    e = np.asarray(event, int)
    r = np.asarray(risk, float)
    G = _km_censoring(t, e)
    rows = []
    for tt in np.atleast_1d(times):
        case = (t <= tt) & (e == 1)
        ctrl = t > tt
        wc = 1 / G(t[case])
        wn = np.full(ctrl.sum(), 1 / G(tt))
        auc = _weighted_auc(r[case], wc, r[ctrl], wn)
        prev = float((wc.sum()) / max(len(t), 1))   # 近似 t 时点累积发生率
        rows.append({"time": float(tt), "auc": auc, "n_case": int(case.sum()),
                     "n_control": int(ctrl.sum()), "cum_incidence": prev})
    return pd.DataFrame(rows)


def time_roc(time, event, risk, t0: float, n_points: int = 100) -> pd.DataFrame:
    """t0 时刻的 ROC 曲线点（IPW 加权 TPR/FPR）。"""
    t = np.asarray(time, float)
    e = np.asarray(event, int)
    r = np.asarray(risk, float)
    G = _km_censoring(t, e)
    case, ctrl = (t <= t0) & (e == 1), t > t0
    wc, wn = 1 / G(t[case]), np.full(ctrl.sum(), 1 / G(t0))
    ths = np.unique(np.quantile(r, np.linspace(0, 1, n_points)))
    rows = []
    for th in ths:
        tpr = float((wc * (r[case] >= th)).sum() / wc.sum())
        fpr = float((wn * (r[ctrl] >= th)).sum() / wn.sum())
        rows.append({"threshold": float(th), "tpr": tpr, "fpr": fpr,
                     "sensitivity": tpr, "specificity": 1 - fpr})
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    # 同一 FPR 上可能有多个 TPR（IPW 权重不同），直接连线会来回折。
    # 按 FPR 取最大 TPR 并做单调化，得到正常的 ROC 包络。
    df = (df.sort_values(["fpr", "tpr"])
            .groupby("fpr", as_index=False)
            .agg(tpr=("tpr", "max"), threshold=("threshold", "min")))
    df["tpr"] = np.maximum.accumulate(df["tpr"].to_numpy())
    df["sensitivity"] = df["tpr"]
    df["specificity"] = 1 - df["fpr"]
    return df


def survival_dca(time, event, risk, times, thresholds=None) -> pd.DataFrame:
    """时间依赖决策曲线净获益。"""
    t = np.asarray(time, float)
    e = np.asarray(event, int)
    r = np.asarray(risk, float)
    times = np.atleast_1d(np.asarray(times, float))
    thresholds = np.linspace(0.01, 0.6, 60) if thresholds is None else np.asarray(thresholds)
    G = _km_censoring(t, e)
    P = risk_to_prob(t, e, r, times)

    rows = []
    for j, tt in enumerate(times):
        case = (t <= tt) & (e == 1)
        ctrl = t > tt
        w_case = 1 / G(t[case])
        w_ctrl = np.full(ctrl.sum(), 1 / G(tt))
        prev = _breslow_event_prob(t, e, r, tt)
        for pt in thresholds:
            treat = P[:, j] >= pt
            tp = float(w_case[(treat[case])].sum())
            fp = float(w_ctrl[(treat[ctrl])].sum())
            nb = tp / len(t) - fp / len(t) * pt / (1 - pt)
            nb_all = prev - (1 - prev) * pt / (1 - pt)
            rows.append({"time": float(tt), "threshold": float(pt), "net_benefit": nb,
                         "net_benefit_all": nb_all, "net_benefit_none": 0.0})
    return pd.DataFrame(rows)


def _breslow_event_prob(t, e, r, tt) -> float:
    """全队列 t 时点事件概率（基于风险评分的平均预测）。"""
    ev_times, H = _breslow(t, e, r)
    lp_c = r - r.mean()
    return float(np.mean(1 - np.exp(-_h0_at(ev_times, H, tt) * np.exp(lp_c))))


def survival_prediction(
    time,
    event,
    risk,
    df: pd.DataFrame | None = None,
    run: RunContext | None = None,
    horizon: float | None = None,
    n_boot: int = 200,
    title: str | None = None,
    dpi: int = 300,
    fmt: str = "png",
    export=None,
    plot: bool = True,
) -> Result:
    """生存模型评价一站式：C-index + 时间 AUC + 校准 + DCA。

    参数
    ----
    risk
        风险评分（越大越危险），可为 Cox 线性预测值、影像组学评分等。
        网页端传列名，脚本可直接传数列（给了 ``df`` 就能按列名解析）。
    horizon
        主评价时点（如 36 月）；缺省取随访时间中位数。
    """
    from .common import resolve_column

    t = pd.to_numeric(resolve_column(time, df, "随访时间列"), errors="coerce").to_numpy(float)
    e = pd.to_numeric(resolve_column(event, df, "事件指示列"), errors="coerce").to_numpy(float)
    r = pd.to_numeric(resolve_column(risk, df, "风险评分列"), errors="coerce").to_numpy(float)
    ok = np.isfinite(t) & np.isfinite(r) & np.isfinite(e)
    t, e, r = t[ok], e[ok], r[ok]
    e = e.astype(int)
    if len(t) < 30:
        raise ValueError("有效样本不足 30 例")
    hz = float(horizon) if horizon is not None else float(np.median(t))

    ci = c_index(t, e, r, n_boot=n_boot)
    auc_tab = time_auc(t, e, r, [hz])
    P = risk_to_prob(t, e, r, [hz])
    dca = survival_dca(t, e, r, [hz])

    from .calibration import calibration_survival

    cal = calibration_survival(t, e, 1 - P, [hz], plot=False)

    res = Result.create("生存模型评价", run, n=int(len(t)), events=int(e.sum()), horizon=hz)
    res.add_metric("c_index", ci["c_index"])
    if "ci_low" in ci:
        res.add_metric("c_index_ci", [round(ci["ci_low"], 4), round(ci["ci_high"], 4)])
    res.add_metric(f"auc_at_{hz:g}", float(auc_tab["auc"].iloc[0]))
    res.add_metric("brier", float(cal.metrics["brier_mean"]))
    res.add_metric("ipa", float(cal.metrics["ipa"]))
    res.add_metric("calibration_error", float(cal.metrics["mean_abs_calibration_error"]))
    res.add_table("time_auc", auc_tab.round(4))
    res.add_table("calibration", cal.tables["calibration"])
    res.add_table("dca", dca.round(4))
    res.add_table("c_index", pd.DataFrame([{
        "C-index": round(ci["c_index"], 4),
        "95%CI下限": round(ci.get("ci_low", float("nan")), 4),
        "95%CI上限": round(ci.get("ci_high", float("nan")), 4),
        "可比对子数": ci["n_pairs"], "事件数": ci["events"],
    }]))

    if ci["c_index"] < 0.5:
        res.warn("C-index<0.5：风险方向可能相反（数值越大应越危险），请检查符号")
    if ci["c_index"] < 0.6:
        res.warn(f"C-index={ci['c_index']:.3f}，区分度接近随机，模型不宜直接临床使用")

    nb_max = float(dca.loc[dca["threshold"].between(0.1, 0.4), "net_benefit"].max())
    res.add_metric("max_net_benefit_0.1_0.4", nb_max)
    res.add_text(
        f"C-index={ci['c_index']:.3f}"
        + (f"（95%CI {ci['ci_low']:.3f}–{ci['ci_high']:.3f}）" if "ci_low" in ci else "")
        + f"；{hz:g} 时点时间 AUC={auc_tab['auc'].iloc[0]:.3f}，"
        f"Brier={cal.metrics['brier_mean']:.3f}，校准误差 {cal.metrics['mean_abs_calibration_error']:.3f}。"
    )

    if plot:
        plt = style()
        fig, ax = plt.subplots()
        times = np.linspace(np.quantile(t, 0.1), np.quantile(t, 0.9), 30)
        at = time_auc(t, e, r, times)
        ax.plot(at["time"], at["auc"], color="#2f54eb", lw=1.8)
        ax.axhline(0.5, ls="--", color="grey", lw=1)
        ax.axvline(hz, ls=":", color="#eb2f96", lw=1)
        ax.set_ylim(0.4, 1.0)
        ax.set_xlabel("时间")
        ax.set_ylabel("时间依赖 AUC")
        ax.set_title(title or f"时间依赖 AUC（{hz:g} 时点 AUC={auc_tab['auc'].iloc[0]:.3f}）")
        key = "time_auc" if fmt == "png" else f"time_auc.{fmt}"
        res.add_figure(fig, key, dpi=dpi)
        plt.close(fig)

        roc = time_roc(t, e, r, hz)
        fig, ax = plt.subplots()
        ax.plot(roc["fpr"], roc["tpr"], color="#2f54eb",
                label=f"AUC={auc_tab['auc'].iloc[0]:.3f}")
        ax.plot([0, 1], [0, 1], "--", color="grey", lw=1)
        ax.set_xlabel("1 - 特异度")
        ax.set_ylabel("敏感度")
        ax.set_title(f"{hz:g} 时点 ROC")
        ax.set_aspect("equal")
        ax.legend(frameon=False, loc="lower right")
        key = "roc_at_horizon" if fmt == "png" else f"roc_at_horizon.{fmt}"
        res.add_figure(fig, key, dpi=dpi)
        plt.close(fig)

        dd = survival_dca(t, e, r, [hz], thresholds=np.linspace(0.05, 0.6, 60))
        fig, ax = plt.subplots()
        ax.plot(dd["threshold"], dd["net_benefit"], color="#2f54eb", label="模型")
        ax.plot(dd["threshold"], dd["net_benefit_all"], "--", color="grey", label="全部干预")
        ax.axhline(0, color="black", lw=0.8, label="不干预")
        ax.set_xlabel("阈值概率")
        ax.set_ylabel("净收益")
        ax.set_title(f"生存决策曲线分析（{hz:g} 时点）")
        ax.legend(frameon=False)
        key = "dca_survival" if fmt == "png" else f"dca_survival.{fmt}"
        res.add_figure(fig, key, dpi=dpi)
        plt.close(fig)

    if plot:
        plt = style()
        caltab = cal.tables["calibration"]
        sub = caltab[caltab["time"] == hz]
        if not sub.empty:
            fig, ax = plt.subplots(figsize=(4.6, 4.6))
            ax.plot([0, 1], [0, 1], "--", color="#bfbfbf", lw=1, label="理想校准")
            ax.scatter(sub["预测生存率"], sub["KM实际生存率"],
                       s=np.clip(sub["n"].to_numpy(float) * 2.5, 20, 220),
                       color="#2f54eb", alpha=0.85, label="分组（点大小∝n）")
            ax.set_xlim(0, 1)
            ax.set_ylim(0, 1)
            ax.set_aspect("equal")
            ax.set_xlabel("预测生存率")
            ax.set_ylabel("KM 实际生存率")
            ax.set_title(f"{hz:g} 时点校准", fontsize=10.5)
            ax.grid(ls=":", color="#ededed")
            ax.set_axisbelow(True)
            ax.legend(frameon=False, fontsize=8.5, loc="lower right")
            key = "calibration_survival" if fmt == "png" else f"calibration_survival.{fmt}"
            res.add_figure(fig, key, dpi=dpi)
            plt.close(fig)

    _export_surveval(res, export)
    res.add_text("生存 AUC 与净获益均用删失 KM 做 IPW 加权；C-index 为 Harrell 版本。")
    res.save()
    return res


def _export_surveval(res: Result, export) -> None:
    from .common import parse_exports

    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    plans = [("c_index", "表 生存模型区分度（C-index）"),
             ("time_auc", "表 时间依赖 AUC"),
             ("calibration", "表 生存校准（预测 vs KM 实际）"),
             ("dca", "表 生存决策曲线净获益")]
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
