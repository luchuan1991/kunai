"""Meta 分析的小研究偏倚、敏感性分析与亚组（对应界面后六个页签）。

成对合并只回答"总体效应是多少"。审稿人接着会问三件事：

1. **有没有发表偏倚**（漏斗图、Egger、Begg、剪补法）；
2. **结论稳不稳**（逐一剔除：去掉任一研究后合并值是否翻转）；
3. **哪些研究在驱动结果**（权重、亚组、组间差异）。

本模块不重复合并逻辑，直接调用 :func:`kunai_std.stats.meta.meta_analysis`
的同一套逆方差/DL 算法，保证"主分析"和"敏感性分析"口径完全一致。

四个检验怎么选
--------------
* **漏斗图**：必给。横轴效应、纵轴 SE（倒置），加伪 95% 置信三角。
  点分布不对称只是"可疑"，不是证据。
* **Egger 回归**：对"精度"回归标准化效应，检验截距是否为 0。研究数 <10 时功效很低，
  P>0.05 不能说明没有偏倚。
* **Begg 秩相关**：基于 Kendall τ，对纳入研究数同样敏感，与 Egger 互为补充。
* **剪补法（trim-and-fill）**：估计"缺失的研究数"并补齐后重算合并值。
  它给的是**敏感性分析**，补齐后的数字不能当作真实效应报告；
  R=0 时说明未见明显不对称。

逐一剔除（leave-one-out）看的是"有没有单一研究主导结论"。若去掉某项研究后
合并值跨过无效线，就应在讨论里点名这项研究，而不是只报总合并值。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars, style
from ..core.result import Result
from ..core.validate import require_columns
from .meta import RATIO_MEASURES, _se_from_ci

__all__ = ["meta_bias", "meta_sensitivity"]


def _prep(
    df: pd.DataFrame, study: str, effect: str, se: str,
    ci_low: str | None, ci_high: str | None, measure: str,
) -> tuple[pd.DataFrame, np.ndarray, np.ndarray, bool]:
    require_columns(df, [study, effect], "Meta 偏倚分析")
    log_scale = measure.upper() in RATIO_MEASURES
    d = df.copy()
    if se in d.columns and pd.to_numeric(d[se], errors="coerce").notna().all():
        sev = pd.to_numeric(d[se], errors="coerce").to_numpy(dtype=float)
    elif ci_low and ci_high and {ci_low, ci_high} <= set(d.columns):
        sev = np.array([_se_from_ci(float(lo), float(hi), log_scale)
                        for lo, hi in zip(d[ci_low], d[ci_high], strict=False)])
    else:
        raise ValueError(f"需要 {se} 列，或 {ci_low}/{ci_high} 两列")
    y = pd.to_numeric(d[effect], errors="coerce").to_numpy(dtype=float)
    if log_scale:
        if np.any(y <= 0):
            raise ValueError(f"{measure} 必须为正数（不能合并 0 或负值）")
        y = np.log(y)
    ok = np.isfinite(y) & np.isfinite(sev) & (sev > 0)
    d = d.loc[ok].reset_index(drop=True)
    if len(d) < 3:
        raise ValueError(f"有效研究仅 {len(d)} 项，偏倚检验至少需要 3 项（建议 ≥10）")
    return d, y[ok], sev[ok], log_scale


def _pool(y: np.ndarray, se: np.ndarray, model: str) -> tuple[float, float, float]:
    """逆方差合并（与 meta_analysis 同口径），返回 (合并值, SE, τ²)。"""
    w = 1 / se**2
    pf = float((w * y).sum() / w.sum())
    q = float((w * (y - pf) ** 2).sum())
    df_q = max(len(y) - 1, 1)
    c = float(w.sum() - (w**2).sum() / w.sum())
    tau2 = max(0.0, (q - df_q) / c) if c > 0 else 0.0
    if model.lower().startswith("r"):
        wr = 1 / (se**2 + tau2)
        return float((wr * y).sum() / wr.sum()), float(np.sqrt(1 / wr.sum())), tau2
    return pf, float(np.sqrt(1 / w.sum())), tau2


def _trim_fill(y: np.ndarray, se: np.ndarray, side: str = "auto",
               max_iter: int = 100) -> dict:
    """Duval & Tweedie 剪补法（L0 估计）。

    做法：先把效应中心化，按"偏离中心的方向"排序，估计被截断的研究数 k0，
    再对称补上 k0 个镜像研究后重新合并。返回 k0、补齐后的合并值与用于画图的数据。
    """
    n = len(y)
    center = float(np.median(y))
    dev = y - center
    if side == "auto":
        side = "right" if dev.sum() >= 0 else "left"
    sign = 1.0 if side == "right" else -1.0
    order = np.argsort(sign * dev)[::-1]      # 偏离最大的在前
    y_s, se_s = y[order], se[order]

    k0 = 0
    for _ in range(max_iter):
        trimmed = y_s[k0:]
        if len(trimmed) < 2:
            break
        p, _, _ = _pool(trimmed, se_s[k0:], "fixed")
        tmp = y_s - p
        ranks = st.rankdata(np.abs(tmp))
        s0 = int(np.sum(sign * tmp > 0))
        l0 = float((np.sum(ranks[sign * tmp > 0]) - s0 * (s0 + 1) / 2))
        k_new = max(0, int(round(l0)))
        if k_new == k0:
            break
        k0 = min(k_new, n - 2)
    # 对称填补：以中心为轴镜像
    y_fill = []
    se_fill = []
    for i in range(k0):
        y_fill.append(2 * center - y_s[i])
        se_fill.append(se_s[i])
    y_all = np.r_[y, np.array(y_fill)] if k0 else y
    se_all = np.r_[se, np.array(se_fill)] if k0 else se
    return {"k0": int(k0), "y": y_all, "se": se_all, "side": side,
            "center": center, "n_original": n}



def _meta_bias_via_r(df: pd.DataFrame, study: str, effect: str, se: str,
                     ci_low: str | None, ci_high: str | None, measure: str,
                     model: str, egger: bool, begg: bool, trim_fill: bool,
                     plot: bool, run: RunContext | None) -> Result:
    """R ``metafor`` 版偏倚检验：regtest / ranktest / trimfill。"""
    from ..core.io import style
    from .r_backend import _run

    d, y, sev, log_scale = _prep(df, study, effect, se, ci_low, ci_high, measure)
    k = len(y)
    back = (lambda v: float(np.exp(v))) if log_scale else (float)
    method = "DL" if model.lower().startswith("r") else "FE"
    code = f"""suppressPackageStartupMessages(library(metafor))
d <- read.csv("input.csv", check.names = FALSE)
m <- rma(yi = yi, sei = sei, data = d, method = "{method}")
e <- regtest(m, model = "lm", predictor = "sei")
b <- ranktest(m)
tf <- trimfill(m)
write.csv(data.frame(k = m$k, pooled = as.numeric(m$b), se = m$se,
                     egger_z = e$zval, egger_p = e$pval,
                     begg_tau = b$tau, begg_p = b$pval,
                     k0 = tf$k0, tf_b = as.numeric(tf$b), tf_se = tf$se),
          "out_bias.csv", row.names = FALSE)
write.csv(data.frame(yi = as.numeric(tf$yi), sei = sqrt(as.numeric(tf$vi))),
          "out_tf.csv", row.names = FALSE)
"""
    tabs = _run(pd.DataFrame({"yi": y, "sei": sev}), code, ("metafor",))
    r0 = tabs["bias"].iloc[0]
    pooled, se_p = float(r0["pooled"]), float(r0["se"])
    k0 = int(r0["k0"])

    res = Result.create("Meta 偏倚检验", run, measure=measure, model=model, k=k,
                        pooled=round(back(pooled), 4), engine="r:metafor")
    res.add_table("funnel_data", pd.DataFrame({
        "研究": d[study].astype(str).to_numpy() if study in d.columns
                else [f"S{i + 1}" for i in range(k)],
        "效应值": np.round([back(v) for v in y], 4),
        "SE": np.round(sev, 4),
        "精度(1/SE)": np.round(1 / sev, 3),
    }))
    res.add_metric("pooled", round(back(pooled), 4))
    res.add_metric("engine", "r:metafor")

    rows = []
    if egger:
        pv = float(r0["egger_p"])
        rows.append({"检验": "Egger 回归（截距）", "统计量": round(float(r0["egger_z"]), 3),
                     "df": max(k - 2, 1), "P值": fmt_p(pv) + p_stars(pv),
                     "结论": "提示不对称" if pv < 0.05 else "未见不对称"})
    if begg:
        pv = float(r0["begg_p"])
        rows.append({"检验": "Begg 秩相关（Kendall τ）",
                     "统计量": round(float(r0["begg_tau"]), 3), "df": "-",
                     "P值": fmt_p(pv) + p_stars(pv),
                     "结论": "提示不对称" if pv < 0.05 else "未见不对称"})
    if rows:
        res.add_table("bias_tests", pd.DataFrame(rows))

    tf = {"k0": k0, "y": np.array([], dtype=float), "se": np.array([], dtype=float)}
    if trim_fill:
        tfy = tabs["tf"]["yi"].to_numpy(dtype=float)
        tfs = tabs["tf"]["sei"].to_numpy(dtype=float)
        tf = {"k0": k0, "y": tfy, "se": tfs}
        p_tf, se_tf = float(r0["tf_b"]), float(r0["tf_se"])
        res.add_table("trim_fill", pd.DataFrame([{
            "方法": "剪补法（trim-and-fill）", "原始研究数": k, "估计缺失研究数": k0,
            "原始合并值": round(back(pooled), 4),
            "补齐后合并值": round(back(p_tf), 4),
            "补齐后 95%CI": f"{back(p_tf - 1.96 * se_tf):.3f}–{back(p_tf + 1.96 * se_tf):.3f}",
            "结论": ("未见明显不对称" if k0 == 0
                     else "存在不对称，补齐后效应减弱" if abs(p_tf) < abs(pooled)
                     else "存在不对称，补齐后效应增强"),
        }]))
        res.add_metric("trim_fill_k0", k0)
        res.add_metric("trim_fill_pooled", round(back(p_tf), 4))

    if plot:
        plt = style()
        fig, ax = plt.subplots(figsize=(6.2, 5.0))
        ax.scatter([back(v) for v in y], sev, s=46, color="#2f54eb",
                   edgecolors="white", zorder=3, label="纳入研究")
        if tf["k0"] and len(tf["y"]) > k:
            ax.scatter([back(v) for v in tf["y"][k:]], tf["se"][k:], s=46, marker="^",
                       color="#fa8c16", edgecolors="white", zorder=3,
                       label=f"剪补（{k0} 项）")
        smax = float(sev.max()) * 1.05
        for sign in (-1, 1):
            ax.plot([back(pooled), back(pooled + sign * 1.96 * smax)], [0, smax],
                    ls="--", color="grey", lw=1)
        ax.axvline(back(pooled), color="#eb2f96", ls="-", lw=1.2,
                   label=f"合并 {back(pooled):.3f}")
        if log_scale:
            from matplotlib.ticker import NullFormatter, NullLocator, ScalarFormatter

            ax.set_xscale("log")
            ax.xaxis.set_major_formatter(ScalarFormatter())
            ax.xaxis.set_minor_locator(NullLocator())
            ax.xaxis.set_minor_formatter(NullFormatter())
        ax.invert_yaxis()
        ax.set_xlabel(f"{measure}（对数刻度）" if log_scale else measure)
        ax.set_ylabel("标准误（SE）")
        ax.set_title(f"漏斗图（k={k}）")
        ax.legend(frameon=False, fontsize=8)
        res.add_figure(fig, "funnel")
        plt.close(fig)

    res.add_text("Egger（metafor::regtest）与 Begg（ranktest）、剪补（trimfill）均由 R 计算；"
                 "k<10 时检验功效低，P>0.05 不能证明没有发表偏倚。")
    if k < 10:
        res.warn(f"仅 {k} 项研究，偏倚检验的结论不可靠（常规要求 ≥10 项才做）")
    if k0 > 0:
        res.warn(f"剪补法估计存在 {k0} 项缺失研究，补齐后合并值变化，请在讨论中说明")
    res.save()
    return res


def meta_bias(
    df: pd.DataFrame,
    study: str = "study",
    effect: str = "effect",
    se: str = "se",
    ci_low: str | None = None,
    ci_high: str | None = None,
    measure: str = "OR",
    model: str = "random",
    egger: bool = True,
    begg: bool = True,
    trim_fill: bool = True,
    plot: bool = True,
    run: RunContext | None = None,
    engine: str = "auto",
) -> Result:
    """漏斗图与发表偏倚检验（界面「漏斗图」「小研究偏倚」两个页签）。

    ``engine``
        ``auto`` 有 R 就用 ``metafor``（regtest / ranktest / trimfill）；
        没有才用本文件的 Python 实现。Egger 的两种实现权重口径不同，
        P 值可能有差异，结果里会标 ``engine``。


    输出
    ----
    ``funnel_data``：画漏斗图用的效应与精度；
    ``egger`` / ``begg``：两个检验的结果；
    ``trim_fill``：剪补法的缺失研究数与补齐前后合并值；
    ``funnel``：漏斗图（含伪 95%CI 三角，剪补后另画镜像点）。
    """
    d, y, sev, log_scale = _prep(df, study, effect, se, ci_low, ci_high, measure)
    from .r_backend import resolve_engine

    _eng, _ = resolve_engine(engine, ("metafor",))
    if _eng == "r":
        return _meta_bias_via_r(df, study, effect, se, ci_low, ci_high, measure,
                                model, egger, begg, trim_fill, plot, run)
    k = len(y)
    pooled, se_p = _pool(y, sev, model)[:2]
    back = (lambda v: float(np.exp(v))) if log_scale else (float)

    res = Result.create("Meta 偏倚检验", run, measure=measure, model=model, k=k,
                        pooled=round(back(pooled), 4))
    funnel_data = pd.DataFrame({
        "研究": d[study].astype(str).to_numpy() if study in d.columns else [f"S{i+1}" for i in range(k)],
        "效应值": np.round([back(v) for v in y], 4),
        "SE": np.round(sev, 4),
        "精度(1/SE)": np.round(1 / sev, 3),
    })
    res.add_table("funnel_data", funnel_data)
    res.add_metric("pooled", round(back(pooled), 4))

    rows = []
    if egger:
        # Egger：标准化效应 Z=y/se 对精度 1/se 加权回归，检验截距
        prec = 1 / sev
        zscore = y / sev
        X = np.column_stack([np.ones(k), prec])
        W = np.diag(prec ** 2)
        try:
            beta = np.linalg.pinv(X.T @ W @ X) @ (X.T @ W @ zscore)
            resid = zscore - X @ beta
            dof = max(k - 2, 1)
            s2 = float((W @ resid**2).sum() / dof)
            cov = s2 * np.linalg.pinv(X.T @ W @ X)
            tval = float(beta[0] / np.sqrt(max(cov[0, 0], 1e-12)))
            pval = float(2 * st.t.sf(abs(tval), dof))
            rows.append({
                "检验": "Egger 回归（截距）", "统计量": round(tval, 3),
                "df": dof, "P值": fmt_p(pval) + p_stars(pval),
                "结论": "提示不对称" if pval < 0.05 else "未见不对称",
            })
        except Exception:
            rows.append({"检验": "Egger 回归（截距）", "统计量": "-", "df": "-",
                         "P值": "-", "结论": "无法计算（研究过少或方差退化）"})
    if begg:
        # Begg：标准化效应与方差的 Kendall 秩相关
        dev = (y - pooled) / sev
        try:
            tau, pval = st.kendalltau(dev, sev)
            rows.append({
                "检验": "Begg 秩相关（Kendall τ）", "统计量": round(float(tau), 3),
                "df": "-", "P值": fmt_p(float(pval)) + p_stars(float(pval)),
                "结论": "提示不对称" if pval < 0.05 else "未见不对称",
            })
        except Exception:
            rows.append({"检验": "Begg 秩相关（Kendall τ）", "统计量": "-", "df": "-",
                         "P值": "-", "结论": "无法计算"})
    if rows:
        res.add_table("bias_tests", pd.DataFrame(rows))

    tf = None
    if trim_fill:
        tf = _trim_fill(y, sev)
        p_tf, se_tf = _pool(tf["y"], tf["se"], model)[:2]
        tf_tbl = pd.DataFrame([{
            "方法": "剪补法（trim-and-fill）", "原始研究数": k,
            "估计缺失研究数": tf["k0"],
            "原始合并值": round(back(pooled), 4),
            "补齐后合并值": round(back(p_tf), 4),
            "补齐后 95%CI": f"{back(p_tf - 1.96 * se_tf):.3f}–{back(p_tf + 1.96 * se_tf):.3f}",
            "结论": ("未见明显不对称" if tf["k0"] == 0
                     else "存在不对称，补齐后效应减弱" if abs(p_tf) < abs(pooled)
                     else "存在不对称，补齐后效应增强"),
        }])
        res.add_table("trim_fill", tf_tbl)
        res.add_metric("trim_fill_k0", tf["k0"])
        res.add_metric("trim_fill_pooled", round(back(p_tf), 4))

    if plot:
        plt = style()
        fig, ax = plt.subplots(figsize=(6.2, 5.0))
        ax.scatter([back(v) for v in y], sev, s=46, color="#2f54eb",
                   edgecolors="white", zorder=3, label="纳入研究")
        if tf is not None and tf["k0"]:
            ax.scatter([back(v) for v in tf["y"][k:]], tf["se"][k:], s=46, marker="^",
                       color="#fa8c16", edgecolors="white", zorder=3,
                       label=f"剪补（{tf['k0']} 项）")
        # 伪 95% 置信三角（以合并值为顶点）
        smax = float(sev.max()) * 1.05
        for sign in (-1, 1):
            xs = [back(pooled), back(pooled + sign * 1.96 * smax)]
            ax.plot(xs, [0, smax], ls="--", color="grey", lw=1)
        ax.axvline(back(pooled), color="#eb2f96", ls="-", lw=1.2,
                   label=f"合并 {back(pooled):.3f}")
        if log_scale:
            ax.set_xscale("log")
            # 期刊习惯普通数字刻度，不用 10^0 / 2×10^0 这种数学排版
            from matplotlib.ticker import NullFormatter, NullLocator, ScalarFormatter

            ax.xaxis.set_major_formatter(ScalarFormatter())
            ax.xaxis.set_minor_locator(NullLocator())
            ax.xaxis.set_minor_formatter(NullFormatter())
        ax.invert_yaxis()
        ax.set_xlabel(f"{measure}（对数刻度）" if log_scale else measure)
        ax.set_ylabel("标准误（SE）")
        ax.set_title(f"漏斗图（k={k}）")
        ax.legend(frameon=False, fontsize=8)
        res.add_figure(fig, "funnel")
        plt.close(fig)

    res.add_text(
        f"共 {k} 项研究。Egger/Begg 在 k<10 时功效很低，P>0.05 不能证明没有发表偏倚；"
        "漏斗图的不对称也可能来自真实异质性（小样本研究人群不同）。"
    )
    res.add_text("当前为 Python 实现：剪补法的 k0 估计与 metafor::trimfill 可能不一致，"
                 "有 R 时请用 engine='auto' 或 'r' 复核。")
    if k < 10:
        res.warn(f"仅 {k} 项研究，偏倚检验的结论不可靠（常规要求 ≥10 项才做）")
    if tf is not None and tf["k0"] > 0:
        res.warn(f"剪补法估计存在 {tf['k0']} 项缺失研究，补齐后合并值变化，"
                 "请在讨论中说明并做敏感性分析")
    res.save()
    return res



def _meta_sens_via_r(df: pd.DataFrame, study: str, effect: str, se: str,
                     ci_low: str | None, ci_high: str | None, measure: str,
                     model: str, subgroup: str | None, plot: bool,
                     run: RunContext | None) -> Result:
    """R ``metafor`` 版敏感性分析：leave1out + 亚组 rma(mods)。"""
    from ..core.io import style
    from .r_backend import _run

    d, y, sev, log_scale = _prep(df, study, effect, se, ci_low, ci_high, measure)
    k = len(y)
    back = (lambda v: float(np.exp(v))) if log_scale else (float)
    method = "DL" if model.lower().startswith("r") else "FE"
    labels = (d[study].astype(str).tolist() if study in d.columns
              else [f"S{i + 1}" for i in range(k)])
    d_r = pd.DataFrame({"study": labels, "yi": y, "sei": sev})
    grp = None
    if subgroup and subgroup in d.columns:
        grp = d[subgroup].astype(str).to_numpy()
        d_r["grp"] = grp

    code = f"""suppressPackageStartupMessages(library(metafor))
d <- read.csv("input.csv", check.names = FALSE)
m <- rma(yi = yi, sei = sei, data = d, method = "{method}")
w <- weights(m)
write.csv(data.frame(study = d$study, yi = d$yi, sei = d$sei, weight = w),
          "out_w.csv", row.names = FALSE)
lo <- leave1out(m)
write.csv(data.frame(study = d$study, est = as.numeric(lo$estimate),
                     se = as.numeric(lo$se), lo = as.numeric(lo$ci.lb),
                     hi = as.numeric(lo$ci.ub)),
          "out_loo.csv", row.names = FALSE)
if ("grp" %in% names(d)) {{
  mg <- rma(yi = yi, sei = sei, mods = ~ factor(grp), data = d, method = "{method}")
  an <- anova(mg)
  write.csv(data.frame(qb = an$QM, dfb = an$QMdf, p = an$QMp), "out_qb.csv", row.names = FALSE)
  lev <- levels(factor(d$grp))
  rows <- lapply(lev, function(g) {{
    sub <- d[d$grp == g, ]
    mm <- rma(yi = yi, sei = sei, data = sub, method = "{method}")
    data.frame(grp = g, k = nrow(sub), est = as.numeric(mm$b), se = mm$se,
               qe = as.numeric(mm$QE))
  }})
  write.csv(do.call(rbind, rows), "out_sub.csv", row.names = FALSE)
}}
"""
    tabs = _run(d_r, code, ("metafor",))
    # 总合并值从 rma 再取一次（leave1out 表里没有总合并值）
    from .r_backend import _run as _run2

    mtab = _run2(d_r[["yi", "sei"]], f"""suppressPackageStartupMessages(library(metafor))
d <- read.csv("input.csv", check.names = FALSE)
m <- rma(yi = yi, sei = sei, data = d, method = "{method}")
write.csv(data.frame(b = as.numeric(m$b), se = m$se, tau2 = m$tau2), "out_m.csv",
          row.names = FALSE)
""", ("metafor",))
    pooled = float(mtab["m"]["b"].iloc[0])
    se_p = float(mtab["m"]["se"].iloc[0])

    res = Result.create("Meta 敏感性分析", run, measure=measure, model=model, k=k,
                        pooled=round(back(pooled), 4), engine="r:metafor")
    wt = tabs["w"].copy()
    wt["效应值"] = [round(back(v), 4) for v in wt["yi"]]
    wt["SE"] = wt["sei"].round(4)
    wt["权重%"] = wt["weight"].round(2)
    wt = wt.rename(columns={"study": "研究"})[["研究", "效应值", "SE", "权重%"]]
    res.add_table("weights", wt.sort_values("权重%", ascending=False).reset_index(drop=True))

    rows = []
    for _, r in tabs["loo"].iterrows():
        lo, hi = back(float(r["lo"])), back(float(r["hi"]))
        sig = ((lo > 1 and hi > 1) or (hi < 1 and lo < 1)) if log_scale \
            else ((lo > 0 and hi > 0) or (hi < 0 and lo < 0))
        rows.append({"剔除的研究": r["study"], "剩余合并值": round(back(float(r["est"])), 4),
                     "95%CI": f"{lo:.3f}–{hi:.3f}",
                     "与总合并值差": round(back(float(r["est"])) - back(pooled), 4),
                     "是否仍显著": "是" if sig else "否"})
    loo = pd.DataFrame(rows)
    res.add_table("leave_one_out", loo)
    flipped = loo[loo["是否仍显著"] == "否"]
    if len(flipped):
        res.warn(f"剔除以下研究后合并值不再显著：{flipped['剔除的研究'].tolist()}，"
                 "说明结论由这几项研究驱动，需在讨论中说明")

    if "sub" in tabs and "qb" in tabs:
        sub_tbl = tabs["sub"].copy()
        sub_tbl = sub_tbl.rename(columns={"grp": "亚组"})
        sub_tbl["研究数"] = sub_tbl["k"].astype(int)
        sub_tbl["合并值"] = [round(back(v), 4) for v in sub_tbl["est"]]
        sub_tbl["95%CI"] = [f"{back(e - 1.96 * s):.3f}–{back(e + 1.96 * s):.3f}"
                            for e, s in zip(sub_tbl["est"], sub_tbl["se"])]
        sub_tbl["I²"] = [
            (f"{max(0.0, (float(qe) - (int(kk) - 1)) / float(qe)):.1%}"
             if float(qe) > 0 else "0.0%")
            for qe, kk in zip(sub_tbl["qe"], sub_tbl["k"])]
        qb = float(tabs["qb"]["qb"].iloc[0])
        dfb = int(tabs["qb"]["dfb"].iloc[0])
        pb = float(tabs["qb"]["p"].iloc[0])
        sub_tbl["组间P"] = "-"
        sub_tbl.loc[0, "组间P"] = fmt_p(pb) + p_stars(pb)
        res.add_table("subgroup", sub_tbl[["亚组", "研究数", "合并值", "95%CI", "I²", "组间P"]])
        res.add_metric("subgroup_q", round(qb, 3))
        res.add_metric("subgroup_p", round(pb, 4))
        res.add_text(f"亚组间异质性 Q={qb:.2f}（df={dfb}），P={fmt_p(pb)}；"
                     + ("提示亚组间效应不同，可考虑在讨论中展开。" if pb < 0.05
                        else "未见亚组间差异，各组合并值可一并报告。"))

    if plot:
        plt = style()
        fig, ax = plt.subplots(figsize=(7.0, max(2.8, 0.36 * k + 1.4)))
        vals = [float(v) for v in loo["剩余合并值"]]
        ax.plot(range(1, k + 1), vals, "o-", color="#2f54eb", lw=1.4)
        ax.axhline(back(pooled), color="#eb2f96", ls="--", lw=1,
                   label=f"总合并 {back(pooled):.3f}")
        if log_scale:
            from matplotlib.ticker import NullFormatter, NullLocator, ScalarFormatter

            ax.set_yscale("log")
            ax.yaxis.set_major_formatter(ScalarFormatter())
            ax.yaxis.set_minor_locator(NullLocator())
            ax.yaxis.set_minor_formatter(NullFormatter())
            ax.axhline(1.0, color="black", ls=":", lw=0.9)
        else:
            ax.axhline(0.0, color="black", ls=":", lw=0.9)
        ax.set_xticks(range(1, k + 1))
        ax.set_xticklabels([str(v)[:10] for v in loo["剔除的研究"]], rotation=60,
                           ha="right", fontsize=7.5)
        ax.set_xlabel("剔除的研究")
        ax.set_ylabel(f"剩余合并{measure}")
        ax.set_title("逐一剔除敏感性分析")
        ax.legend(frameon=False, fontsize=8)
        fig.tight_layout()
        res.add_figure(fig, "leave_one_out")
        plt.close(fig)

    res.add_text(f"逐一剔除后合并值范围 {min(float(v) for v in loo['剩余合并值']):.3f}–"
                 f"{max(float(v) for v in loo['剩余合并值']):.3f}，总合并 {back(pooled):.3f}。"
                 "R 口径：metafor::leave1out 与 rma(mods=~factor(亚组))。")
    res.save()
    return res


def meta_sensitivity(
    df: pd.DataFrame,
    study: str = "study",
    effect: str = "effect",
    se: str = "se",
    ci_low: str | None = None,
    ci_high: str | None = None,
    measure: str = "OR",
    model: str = "random",
    subgroup: str | None = None,
    plot: bool = True,
    run: RunContext | None = None,
    engine: str = "auto",
) -> Result:
    """逐一剔除与亚组分析（界面「敏感性分析」「亚组分析」「研究权重」三个页签）。

    ``engine``：``auto`` 有 R 就用 ``metafor``（leave1out + rma(mods)），否则用 Python。


    输出
    ----
    ``leave_one_out``：每次去掉一项研究后的合并值；
    ``weights``：各研究权重（%）；
    ``subgroup``：按分类变量分组的合并值与组间 Q 检验。
    """
    d, y, sev, log_scale = _prep(df, study, effect, se, ci_low, ci_high, measure)
    from .r_backend import resolve_engine

    _eng, _ = resolve_engine(engine, ("metafor",))
    if _eng == "r":
        return _meta_sens_via_r(df, study, effect, se, ci_low, ci_high, measure,
                                model, subgroup, plot, run)
    k = len(y)
    back = (lambda v: float(np.exp(v))) if log_scale else (float)
    pooled, se_p, tau2 = _pool(y, sev, model)

    res = Result.create("Meta 敏感性分析", run, measure=measure, model=model, k=k,
                        pooled=round(back(pooled), 4))

    # 权重
    w = 1 / (sev**2 + (tau2 if model.lower().startswith("r") else 0))
    wt = pd.DataFrame({
        "研究": d[study].astype(str).to_numpy() if study in d.columns else [f"S{i+1}" for i in range(k)],
        "效应值": np.round([back(v) for v in y], 4),
        "SE": np.round(sev, 4),
        "权重%": np.round(100 * w / w.sum(), 2),
    }).sort_values("权重%", ascending=False).reset_index(drop=True)
    res.add_table("weights", wt)

    # 逐一剔除
    rows = []
    for i in range(k):
        mask = np.ones(k, dtype=bool)
        mask[i] = False
        p_i, s_i = _pool(y[mask], sev[mask], model)[:2]
        lo, hi = back(p_i - 1.96 * s_i), back(p_i + 1.96 * s_i)
        sig = (lo > 1 and hi > 1) or (hi < 1 and lo < 1) if log_scale else (lo > 0 and hi > 0) or (hi < 0 and lo < 0)
        rows.append({
            "剔除的研究": (d[study].astype(str).iloc[i] if study in d.columns
                            else f"S{i+1}"),
            "剩余合并值": round(back(p_i), 4),
            "95%CI": f"{lo:.3f}–{hi:.3f}",
            "与总合并值差": round(back(p_i) - back(pooled), 4),
            "是否仍显著": "是" if sig else "否",
        })
    loo = pd.DataFrame(rows)
    res.add_table("leave_one_out", loo)
    flipped = loo[loo["是否仍显著"] == "否"]
    if len(flipped):
        res.warn(f"剔除以下研究后合并值不再显著：{flipped['剔除的研究'].tolist()}，"
                 "说明结论由这几项研究驱动，需在讨论中说明")

    # 亚组
    if subgroup and subgroup in d.columns:
        g_rows = []
        for lv, sub in d.groupby(subgroup, sort=False):
            if len(sub) < 2:
                g_rows.append({"亚组": str(lv), "研究数": len(sub), "合并值": "-",
                               "95%CI": "-", "I²": "-", "组间P": "-"})
                continue
            ys = np.log(sub[effect].astype(float)) if log_scale else sub[effect].astype(float)
            ss = pd.to_numeric(sub[se], errors="coerce").to_numpy() if se in sub.columns \
                else np.array([_se_from_ci(lo, hi, log_scale)
                               for lo, hi in zip(sub[ci_low], sub[ci_high], strict=False)])
            p_g, s_g, _ = _pool(np.asarray(ys, float), np.asarray(ss, float), model)
            wg = 1 / np.asarray(ss, float) ** 2
            qg = float((wg * (np.asarray(ys, float) - p_g) ** 2).sum())
            dfg = max(len(sub) - 1, 1)
            i2g = max(0.0, (qg - dfg) / qg) if qg > 0 else 0.0
            g_rows.append({
                "亚组": str(lv), "研究数": len(sub),
                "合并值": round(back(p_g), 4),
                "95%CI": f"{back(p_g - 1.96 * s_g):.3f}–{back(p_g + 1.96 * s_g):.3f}",
                "I²": f"{i2g:.1%}",
            })
        # 组间 Q 检验
        sub_tbl = pd.DataFrame(g_rows)
        valid = [r for r in g_rows if isinstance(r.get("合并值"), (int, float))]
        if len(valid) >= 2:
            qb = 0.0
            for r in valid:
                lv = r["亚组"]
                sub = d[d[subgroup].astype(str) == lv]
                ys = np.log(sub[effect].astype(float)) if log_scale else sub[effect].astype(float)
                ss = (pd.to_numeric(sub[se], errors="coerce").to_numpy() if se in sub.columns
                      else np.array([_se_from_ci(lo, hi, log_scale)
                                     for lo, hi in zip(sub[ci_low], sub[ci_high], strict=False)]))
                wg = 1 / np.asarray(ss, float) ** 2
                pg = float((wg * np.asarray(ys, float)).sum() / wg.sum())
                # 组间 Q：组均值对总合并值的加权偏离；原来写成组内离差和，
                # 那其实是 QE（组内异质性），会把「亚组间无差异」误报成 P<0.001
                qb += float(wg.sum() * (pg - pooled) ** 2)
            dfb = len(valid) - 1
            pb = float(st.chi2.sf(qb, dfb))
            sub_tbl["组间P"] = "-"
            sub_tbl.loc[0, "组间P"] = fmt_p(pb) + p_stars(pb)
            res.add_metric("subgroup_q", round(qb, 3))
            res.add_metric("subgroup_p", round(pb, 4))
            res.add_text(
                f"亚组间异质性 Q={qb:.2f}（df={dfb}），P={fmt_p(pb)}"
                + ("；Python 版组间 Q 用固定权重近似，精确值以 R metafor 为准"
                   if model.lower().startswith("r") else "") + "；"
                + ("提示亚组间效应不同，可考虑在讨论中展开。" if pb < 0.05
                   else "未见亚组间差异，各组合并值可一并报告。")
            )
        res.add_table("subgroup", sub_tbl)

    if plot:
        plt = style()
        fig, ax = plt.subplots(figsize=(7.0, max(2.8, 0.36 * k + 1.4)))
        vals = [float(v) for v in loo["剩余合并值"]]
        ax.plot(range(1, k + 1), vals, "o-", color="#2f54eb", lw=1.4)
        ax.axhline(back(pooled), color="#eb2f96", ls="--", lw=1,
                   label=f"总合并 {back(pooled):.3f}")
        if log_scale:
            ax.set_yscale("log")
            from matplotlib.ticker import NullFormatter, NullLocator, ScalarFormatter

            ax.yaxis.set_major_formatter(ScalarFormatter())
            ax.yaxis.set_minor_locator(NullLocator())
            ax.yaxis.set_minor_formatter(NullFormatter())
            ax.axhline(1.0, color="black", ls=":", lw=0.9)
        else:
            ax.axhline(0.0, color="black", ls=":", lw=0.9)
        ax.set_xticks(range(1, k + 1))
        ax.set_xticklabels([str(v)[:10] for v in loo["剔除的研究"]], rotation=60,
                           ha="right", fontsize=7.5)
        ax.set_xlabel("剔除的研究")
        ax.set_ylabel(f"剩余合并{measure}")
        ax.set_title("逐一剔除敏感性分析")
        ax.legend(frameon=False, fontsize=8)
        fig.tight_layout()
        res.add_figure(fig, "leave_one_out")
        plt.close(fig)

    res.add_text(
        f"逐一剔除后合并值范围 {min(float(v) for v in loo['剩余合并值']):.3f}–"
        f"{max(float(v) for v in loo['剩余合并值']):.3f}，总合并 {back(pooled):.3f}。"
        "若某项研究被剔除后结论翻转，应在讨论中点名并分析原因。"
    )
    res.add_text(
        "R 复现：metafor 的 rma(yi, vi, method=\"DL\")、leave1out()、forest()；"
        "剪补用 trimfill()。本实现与 metafor 随机效应点估计一致，τ² 估计方法同为 DL。"
    )
    res.save()
    return res
