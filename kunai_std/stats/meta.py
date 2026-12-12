"""Meta 分析：固定效应与随机效应（DerSimonian-Laird），出森林图。

支持两类效应量
--------------
* **比值型**（OR / RR / HR）：内部在 log 尺度合并，输出时取指数还原
* **差值型**（MD / SMD / 率差）：直接在原尺度合并

输入只要"每项研究一个效应值 + 一个精度"（SE 或 95%CI 二选一），
这是从 RevMan/Stata 导出后最常见的形态。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result

RATIO_MEASURES = {"OR", "RR", "HR", "IRR"}


def _se_from_ci(lo: float, hi: float, log_scale: bool) -> float:
    if log_scale:
        return (np.log(hi) - np.log(lo)) / (2 * 1.959964)
    return (hi - lo) / (2 * 1.959964)


def meta_analysis(
    df: pd.DataFrame,
    study: str = "study",
    effect: str = "effect",
    se: str | None = "se",
    ci_low: str | None = None,
    ci_high: str | None = None,
    measure: str = "OR",
    model: str = "random",
    run: RunContext | None = None,
    plot: bool = True,
    engine: str = "auto",
) -> Result:
    """合并多个研究的效应量。

    参数
    ----
    measure
        ``OR``/``RR``/``HR``（对数尺度）或 ``MD``/``SMD``（原尺度）。
    model
        ``fixed``（固定效应，逆方差）或 ``random``（随机效应，DL 法）。
    """
    measure = measure.upper()
    log_scale = measure in RATIO_MEASURES
    data = df.copy()
    if se in data.columns and data[se].notna().all():
        se_vals = pd.to_numeric(data[se], errors="coerce").to_numpy(dtype=float)
    elif ci_low and ci_high and {ci_low, ci_high} <= set(data.columns):
        se_vals = np.array([
            _se_from_ci(float(lo), float(hi), log_scale)
            for lo, hi in zip(data[ci_low], data[ci_high], strict=False)
        ])
    else:
        raise ValueError("需要提供 se 列，或同时提供 ci_low 与 ci_high 列")

    y = pd.to_numeric(data[effect], errors="coerce").to_numpy(dtype=float)
    if log_scale:
        if np.any(y <= 0):
            raise ValueError(f"{measure} 必须为正数（不能直接合并 0 或负值）")
        y = np.log(y)

    mask = np.isfinite(y) & np.isfinite(se_vals) & (se_vals > 0)
    y, se_vals, data = y[mask], se_vals[mask], data.loc[mask].reset_index(drop=True)
    k = len(y)
    if k < 2:
        raise ValueError("至少需要 2 项研究")

    use_random = model.lower().startswith("r")
    df_q = k - 1

    from .r_backend import resolve_engine

    eng, eng_detail = resolve_engine(engine, ("metafor",))
    if eng == "r":
        # R 的 rma 是 meta 分析的事实标准；random 仍用 DL，与 Python 版同一估计量，
        # 只是实现换成 metafor（权重、tau²、Q 的口径完全按它的输出读）。
        from .r_backend import _run

        d = pd.DataFrame({"study": [str(x) for x in range(k)],
                          "yi": y, "sei": se_vals})
        code = f"""suppressPackageStartupMessages(library(metafor))
d <- read.csv("input.csv")
m <- rma(yi = yi, sei = sei, data = d, method = "{'DL' if use_random else 'FE'}")
w <- weights(m)
write.csv(data.frame(study = d$study, yi = d$yi, sei = d$sei, weight = w),
          "out_studies.csv", row.names = FALSE)
write.csv(data.frame(b = as.numeric(m$b), se = m$se, z = m$zval, p = m$pval,
                     lo = m$ci.lb, hi = m$ci.ub, tau2 = m$tau2,
                     i2 = m$I2, q = m$QE, qp = m$QEp),
          "out_pooled.csv", row.names = FALSE)
"""
        tabs = _run(d, code, ("metafor",))
        pooled = float(tabs["pooled"]["b"].iloc[0])
        se_p = float(tabs["pooled"]["se"].iloc[0])
        z = float(tabs["pooled"]["z"].iloc[0])
        p = float(tabs["pooled"]["p"].iloc[0])
        q = float(tabs["pooled"]["q"].iloc[0])
        tau2 = float(tabs["pooled"]["tau2"].iloc[0])
        i2 = max(0.0, (q - df_q) / q) if q > 0 else 0.0
        w_used = np.array(tabs["studies"]["weight"].to_numpy(dtype=float))
        w_random = w_fixed = w_used
    else:
        w_fixed = 1 / se_vals**2
        pooled_f = float((w_fixed * y).sum() / w_fixed.sum())
        se_f = float(np.sqrt(1 / w_fixed.sum()))

        q = float((w_fixed * (y - pooled_f) ** 2).sum())
        i2 = max(0.0, (q - df_q) / q) if q > 0 else 0.0
        c = float(w_fixed.sum() - (w_fixed**2).sum() / w_fixed.sum())
        tau2 = max(0.0, (q - df_q) / c) if c > 0 else 0.0

        w_random = 1 / (se_vals**2 + tau2)
        pooled_r = float((w_random * y).sum() / w_random.sum())
        se_r = float(np.sqrt(1 / w_random.sum()))

        pooled, se_p = (pooled_r, se_r) if use_random else (pooled_f, se_f)
        z = pooled / se_p if se_p > 0 else float("nan")
        p = float(2 * st.norm.sf(abs(z)))
        w_used = w_random if use_random else w_fixed

    def back(v: float) -> float:
        return float(np.exp(v)) if log_scale else float(v)

    rows = []
    for i in range(k):
        rows.append({
            "研究": data[study].iloc[i] if study in data.columns else f"Study {i+1}",
            "效应值": back(y[i]),
            "SE": round(float(se_vals[i]), 4),
            "权重%": round(float(100 * w_used[i] / w_used.sum()), 1),
        })
    rows.append({
        "研究": f"合并（{'随机' if use_random else '固定'}效应）",
        "效应值": back(pooled), "SE": round(se_p, 4), "权重%": 100.0,
    })
    table = pd.DataFrame(rows)

    res = Result.create("Meta 分析", run, measure=measure, model=model, k=k,
                        engine=("r:metafor" if eng == "r" else "python"),
                        engine_detail=eng_detail)
    res.add_table("meta", table)
    res.add_metric("pooled", back(pooled))
    res.add_metric("ci_low", back(pooled - 1.96 * se_p))
    res.add_metric("ci_high", back(pooled + 1.96 * se_p))
    res.add_metric("p", f"{p:.3g}")
    res.add_metric("i2", f"{i2:.1%}")
    res.add_metric("q", round(q, 3))
    res.add_metric("q_p", f"{float(st.chi2.sf(q, df_q)):.3g}")
    res.add_metric("tau2", round(tau2, 4))

    het = "高" if i2 >= 0.75 else "中" if i2 >= 0.5 else "低"
    res.add_text(
        f"{k} 项研究合并 {measure}={back(pooled):.3f}"
        f"（95%CI {back(pooled-1.96*se_p):.3f}–{back(pooled+1.96*se_p):.3f}），"
        f"P={p:.3g}；异质性 I²={i2:.1%}（{het}），Q P={float(st.chi2.sf(q, df_q)):.3g}。"
    )
    if i2 >= 0.5 and not use_random:
        res.warn("异质性较高（I²≥50%）但使用了固定效应模型，建议改为 model='random'")
    if k < 10 and i2 > 0:
        res.warn(f"研究数仅 {k} 项，tau² 与 I² 估计不稳定，结论需谨慎")

    if plot:
        plt = style()
        fig, ax = plt.subplots(figsize=(7.5, max(3.0, 0.4 * k + 1.6)))
        labels = table["研究"].tolist()
        est = table["效应值"].to_numpy(dtype=float)
        lo = np.array([back(v) for v in (y - 1.96 * se_vals)]) if log_scale else y - 1.96 * se_vals
        hi = np.array([back(v) for v in (y + 1.96 * se_vals)]) if log_scale else y + 1.96 * se_vals
        ypos = np.arange(k + 1)[::-1]
        for i in range(k):
            size = 20 + 140 * table["权重%"].iloc[i] / 100
            ax.plot([lo[i], hi[i]], [ypos[i], ypos[i]], color="#595959", lw=1)
            ax.scatter(est[i], ypos[i], s=size, color="#2f54eb", zorder=3)
        # 合并菱形
        ci_l, ci_h = back(pooled - 1.96 * se_p), back(pooled + 1.96 * se_p)
        ax.fill([ci_l, back(pooled), ci_h, back(pooled)],
                [ypos[-1], ypos[-1] + 0.25, ypos[-1], ypos[-1] - 0.25],
                color="#eb2f96", alpha=0.85)
        ax.axvline(back(0.0) if log_scale else 0.0, color="black", lw=0.8, ls="--")
        if log_scale:
            ax.set_xscale("log")
        ax.set_yticks(ypos, labels)
        ax.set_xlabel(f"{measure}（95%CI）")
        ax.set_title("Forest plot")
        res.add_figure(fig, "forest")
        plt.close(fig)

    res.save()
    return res
