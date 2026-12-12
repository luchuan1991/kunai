"""Cox 模型的比例风险（PH）假设检验与时依协变量。

为什么必须做 PH 检验
------------------
Cox 模型的 HR 是**常数**，前提是"两组的风险比不随时间变化"（比例风险）。
若实际效应随时间衰减（早期有效、后期无效），HR 只是一个被平均过的数，
写"HR=0.72，P<0.001"会让读者以为疗效一直存在。R 里用 ``cox.zph``，
Stata 用 ``estat phtest``，本模块给出等价实现。

三种补救手段
-----------
1. **时依系数**：``h(t|x)=h₀(t)exp(βx+γ·x·g(t))``，把不满足 PH 的变量加时间交互，
   直接得到 HR(t)。:func:`cox_timevarying`
2. **分层**：让不满足 PH 的**分类**变量各自有基线风险，不再估计它的 HR。
   :func:`cox_stratified`（对应 R ``strata()``）
3. **时依协变量**（协变量本身随时间变化，如用药剂量、是否发生并发症）：
   需要"计数过程"数据（start, stop, event），用 (start, stop] 风险集拟合。
   :func:`cox_counting`

方法学要点
---------
* PH 检验用 **Schoenfeld 残差**（每个事件时刻的"观测协变量 − 风险集加权均值"）。
  检验统计量是残差对时间的相关（Grambsch–Therneau 的 score 检验），
  时间尺度可选 ``km``（默认，1−S(t)）/ ``rank`` / ``identity`` / ``log``。
* 检验**不显著不等于 PH 成立**，只能说"没有足够证据反对"；样本量小时功效低。
* 变量多时逐个检验会有多重比较问题，本模块另给全局检验，并对逐变量 P 给 FDR。
* 连续变量违反 PH 很常见（效应随随访时间衰减），分类变量违反时可改分层。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars, style
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns
from .common import fdr_bh, parse_exports
from .linear import design_matrix
from .survival import cox_fit, cox_strata_fit, km_curve

_TRANSFORMS = {"km": "KM（1−S(t)）", "rank": "秩", "identity": "原时间", "log": "对数时间"}


def _time_transform(t: np.ndarray, transform: str) -> np.ndarray:
    if transform == "identity":
        return t.copy()
    if transform == "log":
        return np.log(np.clip(t, 1e-9, None))
    if transform == "rank":
        return st.rankdata(t)
    # km：1 − S(t)，用全体样本的 KM 曲线
    curve = km_curve(t, np.ones(len(t), dtype=int))
    surv = np.interp(t, curve["time"], curve["surv"], left=1.0)
    return 1.0 - surv


def schoenfeld_residuals(
    X: np.ndarray, t: np.ndarray, e: np.ndarray, beta: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Schoenfeld 残差：每个事件时刻返回一行 (x_i − 风险集加权均值)。

    返回 ``(resid, event_times)``；``resid`` 的形状是 (事件数, p)。
    """
    X = np.asarray(X, float)
    t = np.asarray(t, float)
    e = np.asarray(e, int)
    resid, times = [], []
    for ut in np.unique(t[e == 1]):
        risk = t >= ut
        eta = X[risk] @ beta
        w = np.exp(eta - eta.max())
        sw = w.sum()
        xbar = (w @ X[risk]) / sw
        idx = np.where(risk)[0]
        event_idx = idx[(t[risk] == ut) & (e[risk] == 1)]
        for j in event_idx:
            resid.append(X[j] - xbar)
            times.append(ut)
    return np.asarray(resid), np.asarray(times)


def _tt_fit(
    X: np.ndarray,
    t: np.ndarray,
    e: np.ndarray,
    gfun,
    idx: list[int] | None = None,
    max_iter: int = 100,
    tol: float = 1e-8,
) -> dict:
    """时依系数（``tt()``）Cox：``η_j(t)=βx_j + γ·x_j·g(t)``。

    关键点：交互项必须用**当前风险集所在时刻 t**的 g(t)，而不是受试者自己的
    事件时间——后者把结局信息泄露进协变量，会让似然虚高（曾因此把 PH 检验
    的 χ² 放大到几百）。对应 R ``coxph(..., tt=function(x,t,...) x*log(t))``。

    ``idx`` 指定哪些列带时间交互（None = 全部），返回 β、γ 与联合协方差。
    """
    X = np.asarray(X, float)
    t = np.asarray(t, float)
    e = np.asarray(e, int)
    p = X.shape[1]
    idx = list(range(p)) if idx is None else list(idx)
    q = len(idx)
    theta = np.zeros(p + q)

    def pack(th):
        return th[:p], th[p:]

    def parts(th):
        beta, gamma = pack(th)
        ll = 0.0
        g_vec = np.zeros(p + q)
        info = np.zeros((p + q, p + q))
        for ut in np.unique(t[e == 1]):
            risk = t >= ut
            xr = X[risk]
            gu = gfun(ut)
            zr = np.column_stack([xr, xr[:, idx] * gu])
            eta = zr @ th
            mx = eta.max()
            w = np.exp(eta - mx)
            sw = w.sum()
            em = (t[risk] == ut) & (e[risk] == 1)
            d = int(em.sum())
            ll += float((zr[em] @ th).sum()) - d * (mx + np.log(sw))
            mean = (w @ zr) / sw
            g_vec += zr[em].sum(axis=0) - d * mean
            zc = zr - mean
            info -= (zc * w[:, None]).T @ zc / sw
        return ll, g_vec, info

    ll, g_vec, info = parts(theta)
    for _it in range(max_iter):
        try:
            step = np.linalg.solve(info, -g_vec)
        except np.linalg.LinAlgError:
            step = np.linalg.pinv(info) @ (-g_vec)
        scale = 1.0
        ok = False
        for _ in range(30):
            cand = theta + scale * step
            ll_new = parts(cand)[0]
            if np.isfinite(ll_new) and ll_new >= ll - 1e-10:
                theta, ok = cand, True
                break
            scale /= 2
        if not ok:
            break
        ll, g_vec, info = parts(theta)
        if np.max(np.abs(scale * step)) < tol:
            break
    cov = np.linalg.pinv(-info)
    beta, gamma = pack(theta)
    return {"beta": beta, "gamma": gamma, "idx": idx, "cov": cov,
            "loglik": float(ll), "n": len(t), "events": int(e.sum()),
            "se_beta": np.sqrt(np.maximum(np.diag(cov)[:p], 0)),
            "se_gamma": np.sqrt(np.maximum(np.diag(cov)[p:], 0)), "iter": _it + 1}


def cox_zph(
    df: pd.DataFrame,
    time: str,
    event: str,
    xs: list[str],
    run: RunContext | None = None,
    transform: str = "km",
    categorical: list[str] | None = None,
    digits: int = 3,
    alpha: float = 0.05,
    plot: bool = True,
    export: str | tuple[str, ...] | None = None,
) -> Result:
    """比例风险假设检验（等价 R ``cox.zph``）。

    参数
    ----
    ``transform``
        时间的变换尺度：``km``（默认）/ ``rank`` / ``identity`` / ``log``。
        ``km`` 是 R 的默认，单调变换不改变检验的渐近结论，但小样本下略有差异。

    输出
    ----
    ``ph_test``：逐变量 rho、χ²、df、P、FDR 校正 P、结论；
    ``ph_global``：全局检验（所有变量联合）。
    图 ``ph_residuals``：每个变量的标度化残差对时间散点（带平滑线），
    明显有斜率就是 PH 可疑。
    """
    if transform not in _TRANSFORMS:
        raise ValueError(f"transform 只能是 {list(_TRANSFORMS)}")
    require_columns(df, [time, event, *xs], "PH 假设检验")
    data = df[[c for c in dict.fromkeys([time, event, *xs])]].dropna().copy()
    data[event] = coerce_binary(data[event], event).astype(int)
    data[time] = pd.to_numeric(data[time], errors="coerce")
    data = data[np.isfinite(data[time]) & (data[time] >= 0)]
    if len(data) < 20:
        raise ValueError(f"有效样本仅 {len(data)} 例，PH 检验功效不足")

    X, names, refs = design_matrix(data, xs, categorical)
    Xc, nm = X[:, 1:], names[1:]
    t = data[time].to_numpy(dtype=float)
    e = data[event].to_numpy(dtype=int)
    fit = cox_fit(Xc, t, e)
    beta, V = np.asarray(fit["beta"]), np.asarray(fit["cov"])
    resid, etimes = schoenfeld_residuals(Xc, t, e, beta)
    d = int(e.sum())
    if d < 5 or resid.size == 0:
        raise ValueError("事件数过少（<5），无法做 PH 检验")

    g = _time_transform(etimes, transform)
    gc = g - g.mean()

    # ---- 检验：时依系数模型的似然比检验 ----
    # 基准：h(t|x)=h₀(t)exp(βx)；备择：再加 x·g(t)。
    # 逐变量各加一个交互项（df=1），全局一次加全部（df=p）。
    # 这与 R cox.zph 的 score 检验渐近等价，但不需要任何方差近似，
    # 且与时依系数模型的结论天然一致（同一组模型）。
    ll_base = float(fit["loglik"])
    # 时依系数模型的 g(t) 要"按当前事件时刻"取值，因此先做成插值函数
    g_all = _time_transform(t, transform)
    mu, sdv = float(g_all.mean()), float(g_all.std(ddof=0) or 1.0)
    order = np.argsort(t)
    uniq_t, first = np.unique(t[order], return_index=True)
    uniq_g = g_all[order][first]

    def gfun(u: float) -> float:
        return float((np.interp(u, uniq_t, uniq_g) - mu) / sdv)

    # 逐变量各加一个 x·g(t)（df=1），全局一次加全部（df=p）
    chi2, pvals = [], []
    for k in range(len(nm)):
        try:
            fa = _tt_fit(Xc, t, e, gfun, idx=[k])
            stat = max(2 * (float(fa["loglik"]) - ll_base), 0.0)
            chi2.append(stat)
            pvals.append(float(st.chi2.sf(stat, 1)))
        except Exception:
            chi2.append(float("nan"))
            pvals.append(float("nan"))
    try:
        fg = _tt_fit(Xc, t, e, gfun, idx=None)
        chi2_g = max(2 * (float(fg["loglik"]) - ll_base), 0.0)
    except Exception:
        chi2_g = float("nan")
    df_g = len(nm)
    p_g = float(st.chi2.sf(chi2_g, df_g)) if np.isfinite(chi2_g) else float("nan")

    # rho：标度化残差与变换时间的相关（解释用）
    # 按「残差自身的标准差」缩放，而不是除以系数的 SE：后者在变量量纲很小时
    # （如 HR 用「每岁」表示）会把残差放大成几千，多个变量的子图无法并排判读。
    sd_r = np.maximum(resid.std(axis=0), 1e-12)
    rstar = resid / sd_r                     # 以 1 SD 为单位的残差，仅用于画图与 rho
    rho = []
    for k in range(len(nm)):
        if np.std(rstar[:, k]) > 0 and np.std(gc) > 0:
            rho.append(float(np.corrcoef(rstar[:, k], gc)[0, 1]))
        else:
            rho.append(float("nan"))
    q = fdr_bh(pvals)

    rows = []
    for k, name in enumerate(nm):
        rows.append({
            "变量": name, "rho": round(rho[k], 3) if np.isfinite(rho[k]) else None,
            "χ²": round(float(chi2[k]), 3), "df": 1,
            "P值": fmt_p(float(pvals[k])) + p_stars(float(pvals[k])),
            "P(FDR)": fmt_p(float(q[k])) + p_stars(float(q[k])),
            "结论": "违反PH" if pvals[k] < alpha else "未见违反",
        })
    table = pd.DataFrame(rows)
    res = Result.create("Cox 比例风险假设检验", run, n=int(len(data)), events=d,
                        transform=transform, alpha=alpha)
    res.add_table("ph_test", table)
    res.add_table("ph_global", pd.DataFrame([{
        "检验": f"全局（{df_g} 个变量）", "χ²": round(chi2_g, 3), "df": df_g,
        "P值": fmt_p(p_g) + p_stars(p_g),
        "结论": "违反PH" if p_g < alpha else "未见违反",
    }]))
    res.add_metric("global_chi2", round(chi2_g, 3))
    res.add_metric("global_p", fmt_p(p_g))
    res.add_metric("n_violate", int(sum(1 for v in pvals if v == v and v < alpha)))

    bad = table.loc[table["结论"] == "违反PH", "变量"].tolist()
    res.add_text(
        f"时间变换：{_TRANSFORMS[transform]}；共 {d} 个事件、{len(nm)} 个系数。"
        f"全局检验 χ²={chi2_g:.2f}（df={df_g}），P={fmt_p(p_g)}。"
    )
    if bad:
        res.add_text(
            f"以下变量违反比例风险：{bad}。HR 不能当作「整个随访期恒定」的效应来解释；"
            "可选补救：① 加时间交互（cox_timevarying）看 HR 随时间怎么变；"
            "② 分类变量改分层 Cox（cox_stratified）；③ 报告分时段 HR（如 0–6 月、>6 月）。"
        )
        res.warn(f"PH 假设不成立：{bad}")
    else:
        res.add_text("未发现违反比例风险的证据；但样本量小时检验功效有限，"
                     "建议同时看下面的残差图，不要只看 P。")
    if refs:
        res.add_text("分类变量参考水平：" + "；".join(f"{k}={v}" for k, v in refs.items()))

    if plot:
        _plot_residuals(rstar, etimes, nm, g, transform, res)
    if export:
        _export(res, export, ["ph_test", "ph_global"])
    res.save()
    return res


def _plot_residuals(rstar: np.ndarray, etimes: np.ndarray, names: list[str],
                    g: np.ndarray, transform: str, res: Result,
                    key: str = "ph_residuals") -> None:
    """标度化 Schoenfeld 残差对时间；明显斜率 = PH 可疑。"""
    plt = style()
    p = len(names)
    ncol = 2
    nrow = int(np.ceil(p / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(9.0, 2.6 * nrow), squeeze=False)
    for k, name in enumerate(names):
        ax = axes[k // ncol][k % ncol]
        y = np.asarray(rstar[:, k], dtype=float)
        ax.axhline(0, color="#bfbfbf", ls="--", lw=0.9)
        # 哑变量（分类自变量）的残差只有两三个取值，画成散点会呈现"两团点 + 一条随机游走线"，
        # 读者很容易误认为存在强时依效应。这类变量改画按时间分箱的均值 ± 95%CI。
        # design_matrix 给哑变量命名成 "变量=水平"，直接据此识别；
        # Fine-Gray 残差是加权的连续值，按唯一值个数判断会漏掉这类变量
        binary = ("=" in str(name)) or len(np.unique(np.round(y[np.isfinite(y)], 6))) <= 3
        if binary:
            qs = np.quantile(g, np.linspace(0, 1, 9))
            idx = np.clip(np.digitize(g, qs[1:-1]), 0, len(qs) - 2)
            xs_, mu_, se_ = [], [], []
            for b in range(len(qs) - 1):
                m = idx == b
                if m.sum() < 3:
                    continue
                xs_.append(float(np.mean(g[m])))
                mu_.append(float(np.nanmean(y[m])))
                se_.append(float(np.nanstd(y[m], ddof=1) / np.sqrt(m.sum())))
            if xs_:
                ax.errorbar(xs_, np.array(mu_), yerr=1.96 * np.array(se_),
                            fmt="o-", color="#2b4acb", lw=1.5, ms=4, capsize=2)
            ax.set_title(f"{name}（哑变量：组均值随时间）", fontsize=9)
        else:
            ax.scatter(g, y, s=14, color="#2f54eb", alpha=0.75)
            if len(g) >= 5:
                # 简单滑动平均当平滑线，便于肉眼判断趋势
                order = np.argsort(g)
                xs, ys = g[order], y[order]
                win = max(3, len(xs) // 12)
                sm = pd.Series(ys).rolling(win, center=True, min_periods=1).mean().to_numpy()
                ax.plot(xs, sm, color="#eb2f96", lw=1.5)
            ax.set_title(name, fontsize=10)
        ax.set_xlabel(f"时间变换（{transform}）", fontsize=8.5)
        ax.set_ylabel("标度化残差", fontsize=8.5)
    for k in range(p, nrow * ncol):
        axes[k // ncol][k % ncol].set_visible(False)
    fig.suptitle("Schoenfeld 残差（有斜率即提示 PH 不成立）", fontsize=12)
    fig.text(0.01, 0.005, "平滑线与分箱均值仅作目视参考，结论以检验表的 P 值为准",
             fontsize=8, color="#666666")
    fig.tight_layout()
    res.add_figure(fig, key, save=True)
    plt.close(fig)


def cox_timevarying(
    df: pd.DataFrame,
    time: str,
    event: str,
    xs: list[str],
    run: RunContext | None = None,
    tt: str = "log",
    categorical: list[str] | None = None,
    digits: int = 3,
    plot: bool = True,
    export: str | tuple[str, ...] | None = None,
) -> Result:
    """时依系数 Cox：``η(t)=βx+γ·x·g(t)``，用来看 HR 随时间怎么变。

    ``tt``：``log``（默认）/ ``identity`` / ``sqrt``。
    交互项显著（P<0.05）说明该变量效应随时间变化，此时应报告 HR(t)
    而不是单一 HR；不显著则可回到普通 Cox。

    注意：交互项按**当前风险集时刻**取值（``tt()`` 写法），不是用受试者自己的
    事件时间——后者会把结局信息泄露进协变量，似然虚高、结论不可信。
    """
    if tt not in {"log", "identity", "sqrt"}:
        raise ValueError("tt 只能是 log / identity / sqrt")
    require_columns(df, [time, event, *xs], "时依协变量 Cox")
    data = df[[c for c in dict.fromkeys([time, event, *xs])]].dropna().copy()
    data[event] = coerce_binary(data[event], event).astype(int)
    data[time] = pd.to_numeric(data[time], errors="coerce")
    data = data[np.isfinite(data[time]) & (data[time] > 0)]
    if len(data) < 30:
        raise ValueError(f"有效样本仅 {len(data)} 例")

    X, names, refs = design_matrix(data, xs, categorical)
    Xc, nm = X[:, 1:], names[1:]
    p = len(nm)
    t = data[time].to_numpy(dtype=float)
    e = data[event].to_numpy(dtype=int)
    raw = {"log": np.log(t), "identity": t, "sqrt": np.sqrt(t)}[tt]
    mu, sdv = float(raw.mean()), float(raw.std(ddof=0) or 1.0)
    order = np.argsort(t)
    uniq_t, first = np.unique(t[order], return_index=True)
    uniq_g = raw[order][first]

    def gfun(u: float) -> float:
        return float((np.interp(u, uniq_t, uniq_g) - mu) / sdv)

    fit = _tt_fit(Xc, t, e, gfun, idx=None)
    beta, gamma, V = np.asarray(fit["beta"]), np.asarray(fit["gamma"]), np.asarray(fit["cov"])

    rows = []
    for k, name in enumerate(nm):
        for lab, b, var in (("主效应（均值时刻）", beta[k], V[k, k]),
                            (f"时间交互（×{tt}(t)）", gamma[k], V[p + k, p + k])):
            se = float(np.sqrt(max(var, 0)))
            z = b / se if se > 0 else float("nan")
            pv = float(2 * st.norm.sf(abs(z))) if np.isfinite(z) else float("nan")
            rows.append({
                "变量": name, "项": lab,
                "HR": round(float(np.exp(b)), digits),
                "95%CI": f"{np.exp(b - 1.96 * se):.{digits}f}–{np.exp(b + 1.96 * se):.{digits}f}",
                "P值": fmt_p(pv) + p_stars(pv),
            })
    table = pd.DataFrame(rows)
    res = Result.create("时依系数 Cox", run, n=int(len(data)), events=int(e.sum()),
                        tt=tt, n_terms=p)
    res.add_table("timevarying", table)
    res.add_text(
        f"时间函数 g(t)={tt}（按样本时间标准化）；模型 h(t)=h₀(t)·exp(βx+γ·x·g(t))，"
        "HR(t)=exp(β+γ·g(t))；g(t)=0（约平均随访时间）处的 HR 即「主效应」行。"
    )
    inter = table[table["项"].str.startswith("时间交互")]
    sig = inter[inter["P值"].str.contains(r"\*", regex=True)]["变量"].tolist() if not inter.empty else []
    if sig:
        res.add_text(f"以下变量的时间交互显著：{sig}，说明其 HR 随随访时间变化，"
                     "应报告 HR(t) 或分时段 HR，不能只给单一 HR。")
    else:
        res.add_text("所有时间交互均不显著：未检出时依效应。注意这**不等于** PH 假设成立，"
                     "只是本模型没发现；仍建议用 Schoenfeld 残差（比例风险检验）确认。")

    if plot:
        plt = style()
        t_lo, t_hi = np.percentile(t, 5), np.percentile(t, 95)
        tt_vals = np.linspace(max(t_lo, 1e-6), t_hi, 80)
        gg = np.array([gfun(u) for u in tt_vals])
        fig, ax = plt.subplots(figsize=(6.2, 4.2))
        colors = ["#2f54eb", "#eb2f96", "#13c2c2", "#fa8c16"]
        for k, name in enumerate(nm):
            hr = np.exp(beta[k] + gamma[k] * gg)
            var = V[k, k] + 2 * gg * V[k, p + k] + gg ** 2 * V[p + k, p + k]
            se = np.sqrt(np.maximum(var, 0))
            lo = np.exp(beta[k] + gamma[k] * gg - 1.96 * se)
            hi = np.exp(beta[k] + gamma[k] * gg + 1.96 * se)
            c = colors[k % len(colors)]
            ax.plot(tt_vals, hr, color=c, lw=1.8, label=name)
            ax.fill_between(tt_vals, lo, hi, color=c, alpha=0.13, lw=0)
        ax.axhline(1.0, color="#bfbfbf", ls="--", lw=0.9)
        # 纵轴用对数刻度：HR 是比值型效应，1.05 与 0.95 对 1 的偏离应当等距；
        # 线性轴会把"风险升高"画得比"风险降低"更陡，视觉上偏向一侧
        ax.set_yscale("log")
        from matplotlib.ticker import FixedLocator, NullFormatter

        lo_all = float(np.nanmin([np.exp(beta[k] - 1.96 * np.sqrt(max(V[k, k], 0)))
                                  for k in range(len(nm))]))
        hi_all = float(np.nanmax([np.exp(beta[k] + 1.96 * np.sqrt(max(V[k, k], 0)))
                                  for k in range(len(nm))]))
        cand = [0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.4, 1.6, 2.0]
        ticks = [v for v in cand if lo_all * 0.9 <= v <= hi_all * 1.1] or [1.0]
        ax.yaxis.set_major_locator(FixedLocator(ticks))
        ax.set_yticklabels([f"{v:g}" for v in ticks])
        ax.yaxis.set_minor_formatter(NullFormatter())
        ax.set_xlabel(f"时间（{time}）")
        ax.set_ylabel("HR(t)")
        ax.set_title("效应随时间变化（时依系数模型）")
        ax.legend(frameon=False, fontsize=9)
        ax.grid(ls=":", color="#ededed")
        ax.set_axisbelow(True)
        fig.tight_layout()
        res.add_figure(fig, "hr_over_time")
        plt.close(fig)
    if export:
        _export(res, export, ["timevarying"])
    res.save()
    return res


def cox_counting(
    df: pd.DataFrame,
    start: str,
    stop: str,
    event: str,
    xs: list[str],
    run: RunContext | None = None,
    categorical: list[str] | None = None,
    id_col: str | None = None,
    digits: int = 3,
    export: str | tuple[str, ...] | None = None,
) -> Result:
    """计数过程（start, stop] 的 Cox：协变量随时间变化时用这个。

    典型场景：同一患者多段随访、每次随访用药剂量不同、住院期间是否发生并发症。
    数据每行是"一段时间内协变量保持不变"的记录，事件只在该段结束时刻发生。
    """
    require_columns(df, [start, stop, event, *xs], "时依协变量 Cox")
    # id_col 必须一起取出来：否则后面 `id_col in data.columns` 恒为假，
    # 用户填了受试者 ID 也报不出人数（n_subjects=None）
    want = list(dict.fromkeys([start, stop, event, *xs] + ([id_col] if id_col else [])))
    data = df[want].dropna().copy()
    data[event] = coerce_binary(data[event], event).astype(int)
    for c in (start, stop):
        data[c] = pd.to_numeric(data[c], errors="coerce")
    data = data[(data[stop] > data[start]) & (data[start] >= 0)]
    if len(data) < 20:
        raise ValueError(f"有效记录仅 {len(data)} 行")

    X, names, refs = design_matrix(data, xs, categorical)
    Xc, nm = X[:, 1:], names[1:]
    s0 = data[start].to_numpy(dtype=float)
    s1 = data[stop].to_numpy(dtype=float)
    e = data[event].to_numpy(dtype=int)

    # (start, stop] 风险集：start < t ≤ stop
    Xc = np.asarray(Xc, dtype=float)
    # 标准化只为数值稳定：age 的量纲是 60、crp 是 5、哑变量是 1，
    # 不标准化时 Hessian 条件数极差，牛顿法整步会把 beta 打成 inf（HR 变成 None 或 0）
    mu_x = Xc.mean(axis=0)
    sd_x = Xc.std(axis=0)
    sd_x[sd_x == 0] = 1.0
    Z = (Xc - mu_x) / sd_x

    def _gh(beta_: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
        """返回 (梯度, Hessian, 对数偏似然)。"""
        g_ = np.zeros_like(beta_)
        H_ = np.zeros((len(beta_), len(beta_)))
        ll_ = 0.0
        for ut in np.unique(s1[e == 1]):
            risk = (s0 < ut) & (s1 >= ut)
            if not risk.any():
                continue
            eta = Z[risk] @ beta_
            mx = float(eta.max())
            w = np.exp(eta - mx)
            sw = float(w.sum())
            zr = Z[risk]
            ev = (s1[risk] == ut) & (e[risk] == 1)
            dd = int(ev.sum())
            if dd == 0:
                continue
            ll_ += float((zr[ev] @ beta_).sum()) - dd * (mx + np.log(sw))
            zbar = (w @ zr) / sw
            g_ += zr[ev].sum(axis=0) - dd * zbar
            zc = zr - zbar
            # 必须乘事件数 dd：同一时点有多个事件时，Hessian 是 dd 份信息之和。
            # 漏掉这一项会把 H 低估数倍，牛顿步被放大十几倍，β 一步冲到 inf
            # （实测 HR 变成 None / 0.000，且不报错）
            H_ -= dd * (zc * w[:, None]).T @ zc / sw
        return g_, H_, ll_

    beta = np.zeros(Z.shape[1])
    _, H, ll_cur = _gh(beta)
    converged = False
    for _it in range(200):
        g, H, ll_cur = _gh(beta)
        try:
            step = np.linalg.solve(H, -g)
        except np.linalg.LinAlgError:
            step = np.linalg.pinv(H) @ (-g)
        if not np.all(np.isfinite(step)):
            step = np.linalg.pinv(H) @ (-g)
        # 步长回溯：整步走会把 beta 推到偏似然更差的位置（甚至发散），
        # 每次减半直到对数偏似然不下降
        alpha = 1.0
        for _ in range(40):
            trial = beta + alpha * step
            _, _, ll_t = _gh(trial)
            if np.isfinite(ll_t) and ll_t >= ll_cur - 1e-9:
                break
            alpha *= 0.5
        delta = alpha * step
        beta = beta + delta
        if np.max(np.abs(delta)) < 1e-8:
            converged = True
            break

    # 换回原尺度：Z 是 (X-μ)/σ，故 β_x = β_z / σ，协方差同理按 1/(σiσj) 缩放
    beta = beta / sd_x
    cov = np.linalg.pinv(-H) / np.outer(sd_x, sd_x)
    se = np.sqrt(np.maximum(np.diag(cov), 0))
    if not converged or not np.all(np.isfinite(beta)):
        # 不静默输出 inf/0：没收敛的系数在论文里毫无意义
        raise ValueError("计数过程 Cox 未收敛（可能存在完全分离或共线），"
                         "请减少自变量、合并稀有水平或检查 start/stop 是否重叠")

    rows = []
    for k, name in enumerate(nm):
        b, s = float(beta[k]), float(se[k])
        pv = float(2 * st.norm.sf(abs(b / s))) if s > 0 else float("nan")
        rows.append({
            "变量": name, "HR": round(float(np.exp(b)), digits),
            "95%CI": f"{np.exp(b - 1.96 * s):.{digits}f}–{np.exp(b + 1.96 * s):.{digits}f}",
            "P值": fmt_p(pv) + p_stars(pv),
        })
    res = Result.create("时依协变量 Cox（计数过程）", run, n_records=int(len(data)),
                        events=int(e.sum()), n_subjects=int(data[id_col].nunique())
                        if id_col and id_col in data.columns else None)
    res.add_table("counting_cox", pd.DataFrame(rows))
    res.add_text(
        f"共 {len(data)} 条记录、{int(e.sum())} 个事件；风险集按 (start, stop] 定义，"
        "同一受试者的多段记录允许协变量随时间变化。"
    )
    res.add_text("这类模型不能把「同一人的多段记录」当独立样本做普通 Cox，SE 会错。")
    res.add_metric("converged", bool(converged))
    res.add_metric("loglik", round(float(ll_cur), 3))
    try:
        from .forest import forest_plot

        rows_f = [{"label": str(r["变量"]), "est": float(np.exp(beta[k])),
                   "lo": float(np.exp(beta[k] - 1.96 * se[k])),
                   "hi": float(np.exp(beta[k] + 1.96 * se[k])),
                   "p": float(2 * st.norm.sf(abs(beta[k] / se[k]))) if se[k] > 0 else float("nan")}
                  for k, r in enumerate(rows)]
        if rows_f:
            forest_plot(rows_f, unit="HR", title="时依协变量 Cox：HR",
                        label="forest_hr", res=res, digits=digits)
    except Exception as exc:                       # noqa: BLE001
        res.warn(f"森林图未生成：{type(exc).__name__}")

    if export:
        _export(res, export, ["counting_cox"])
    res.save()
    return res


def cox_stratified(
    df: pd.DataFrame,
    time: str,
    event: str,
    xs: list[str],
    strata: str,
    run: RunContext | None = None,
    categorical: list[str] | None = None,
    digits: int = 3,
    export: str | tuple[str, ...] | None = None,
    plot: bool = True,
) -> Result:
    """分层 Cox：``h(t|x)=h₀ₖ(t)exp(βx)``，各层基线风险独立（对应 R ``strata()``）。"""
    require_columns(df, [time, event, strata, *xs], "分层 Cox")
    data = df[[c for c in dict.fromkeys([time, event, strata, *xs])]].dropna().copy()
    data[event] = coerce_binary(data[event], event).astype(int)
    data[time] = pd.to_numeric(data[time], errors="coerce")
    data = data[np.isfinite(data[time]) & (data[time] >= 0)]
    X, names, refs = design_matrix(data, xs, categorical)
    t_arr = data[time].to_numpy(dtype=float)
    e_arr = data[event].to_numpy(dtype=int)
    fit = cox_strata_fit(X[:, 1:], t_arr, e_arr,
                         data[strata].astype("string").to_numpy())

    # 并列一个未分层的普通 Cox：审稿人一定会问"分层前后结论变了吗"
    plain = None
    try:
        from .survival import cox_fit as _plain_cox

        plain = _plain_cox(X[:, 1:], t_arr, e_arr)
    except Exception:                       # noqa: BLE001
        plain = None

    rows = []
    for k, name in enumerate(names[1:]):
        b, s = float(fit["beta"][k]), float(fit["se"][k])
        pv = float(2 * st.norm.sf(abs(b / s))) if s > 0 else float("nan")
        row = {"变量": name, "HR": round(float(np.exp(b)), digits),
               "95%CI": f"{np.exp(b - 1.96 * s):.{digits}f}–{np.exp(b + 1.96 * s):.{digits}f}",
               "P值": fmt_p(pv) + p_stars(pv)}
        if plain is not None:
            b0 = float(plain["beta"][k])
            row["未分层HR"] = round(float(np.exp(b0)), digits)
            row["分层后变化"] = f"{(np.exp(b) / np.exp(b0) - 1) * 100:+.1f}%"
        rows.append(row)
    res = Result.create("分层 Cox", run, n=int(len(data)), events=int(data[event].sum()),
                        strata=strata, n_strata=int(data[strata].nunique()))
    if plain is not None:
        res.add_text("「未分层HR」为同一组变量的普通 Cox，用来核对分层是否改变了结论；"
                     "某变量分层后变化 >10%，说明它与分层变量相关或存在层间效应差异，讨论中要交代。")
    res.add_table("stratified_cox", pd.DataFrame(rows))

    # 分层分布：只报"分了 3 层"不够，读者要判断每层是否撑得住（事件太少则 β 不稳）
    srows = []
    for lv, g in data.groupby(data[strata].astype("string"), observed=True):
        srows.append({"层": str(lv), "n": int(len(g)),
                      "事件数": int(g[event].sum()),
                      "中位随访": round(float(g[time].median()), 1)})
    strata_df = pd.DataFrame(srows)
    res.add_table("strata_detail", strata_df)
    thin = strata_df.loc[strata_df["事件数"] < 10, "层"].astype(str).tolist()
    if thin:
        res.warn(f"以下层的事件数 <10，该层对 β 的信息贡献很小：{thin}（可合并层或改用协变量校正）")

    if plot and len(rows) >= 1:
        # HR 表已算好，森林图只是同一份数字的呈现；不画等于让用户手工拼图
        from .forest import forest_plot

        rows_f = []
        for k, name in enumerate(names[1:]):
            b, s_ = float(fit["beta"][k]), float(fit["se"][k])
            if not np.isfinite([b, s_]).all():
                continue
            rows_f.append({"label": str(name), "est": float(np.exp(b)),
                           "lo": float(np.exp(b - 1.96 * s_)),
                           "hi": float(np.exp(b + 1.96 * s_)),
                           "p": float(2 * st.norm.sf(abs(b / s_))) if s_ > 0 else None})
        if rows_f:
            forest_plot(rows_f, unit="HR",
                        title=f"分层 Cox（按 {strata} 分层）", label="forest_strata",
                        res=res, digits=digits)
    res.add_text(
        f"按 {strata} 分 {int(data[strata].nunique())} 层，各层基线风险独立、β 共享；"
        "分层变量本身不再估计 HR（这正是它解决 PH 违反的方式）。"
    )
    if export:
        _export(res, export, ["stratified_cox"])
    res.save()
    return res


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
            files.append(str(write_xlsx_table(res.run.tables_dir / f"{key}.xlsx",
                                              t.astype(str).values.tolist(),
                                              sheet_name=key[:28])))
        if "word" in exports:
            files.append(str(write_docx_table(res.run.tables_dir / f"{key}.docx",
                                              [list(t.columns)] + t.astype(str).values.tolist(),
                                              title="表 Cox 模型诊断")))
    if files:
        res.add_metric("files", files)
