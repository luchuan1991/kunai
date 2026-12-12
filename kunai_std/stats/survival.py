"""生存分析：KM 曲线 + Log-rank + Cox 回归（HR）。

实现说明（为什么要自己写）
------------------------
``lifelines`` 在医院内网经常装不上（依赖 autograd 等），而 KM/Log-rank/Cox 的
公式是教科书级别的确定算法。这里用 numpy 实现，并在文档里写明：

* KM：Kaplan-Meier 乘积估计 + Greenwood 方差
* Log-rank：k 组 score 检验（``U'V⁻¹U ~ χ²(k-1)``）
* Cox：Breslow 处理结点（tie），Newton-Raphson 求解，SE 取观测信息阵逆

**结点处理用 Breslow 近似**：结点很多时（如按天记录的住院日）HR 会略偏保守，
论文方法学需注明。与 R ``survival::coxph(ties="breslow")`` 结果一致。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars, style
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns


# ---------------------------------------------------------------------------
# KM
# ---------------------------------------------------------------------------
def km_curve(time: np.ndarray, event: np.ndarray) -> pd.DataFrame:
    """单组 KM 曲线：返回 time / n_risk / n_event / surv / ci_low / ci_high。"""
    t = np.asarray(time, dtype=float)
    e = np.asarray(event, dtype=int)
    order = np.argsort(t)
    t, e = t[order], e[order]

    rows = [{"time": 0.0, "n_risk": int(len(t)), "n_event": 0, "surv": 1.0,
             "se": 0.0, "ci_low": 1.0, "ci_high": 1.0}]
    surv, greenwood = 1.0, 0.0
    for ut in np.unique(t[e == 1]):
        at_risk = int((t >= ut).sum())
        d = int(((t == ut) & (e == 1)).sum())
        if at_risk <= 0:
            continue
        surv *= 1 - d / at_risk
        if at_risk - d > 0:
            greenwood += d / (at_risk * (at_risk - d))
        se = surv * np.sqrt(greenwood)
        # 生存概率的 CI 用 log-log 变换：线性 ±1.96SE 在 S 接近 1 或 0 时会越界，
        # 截断到 [0,1] 后区间形状失真，中位生存的 CI 也跟着偏宽
        if 0 < surv < 1 and greenwood > 0:
            sig = np.sqrt(greenwood) / abs(np.log(surv))
            lo_ = float(surv ** np.exp(1.96 * sig))
            hi_ = float(surv ** np.exp(-1.96 * sig))
        else:
            lo_, hi_ = float(surv), float(surv)
        rows.append({
            "time": float(ut), "n_risk": at_risk, "n_event": d,
            "surv": float(surv), "se": float(se),
            "ci_low": max(0.0, lo_), "ci_high": min(1.0, hi_),
        })
    # KM 曲线要一直画到末次随访（含删失）。只在事件时刻取点的话，曲线会在最后一个
    # 事件处停住，后面那些删失点就成了悬在空中的十字；R survfit 会把曲线水平延长
    # 到最大观察时间，此处照做：不改变任何事件时刻的 S(t)，只补一个平的尾点。
    tmax = float(t.max())
    if tmax > rows[-1]["time"]:
        tail = dict(rows[-1])
        tail.update({"time": tmax, "n_risk": int((t >= tmax).sum()), "n_event": 0})
        rows.append(tail)
    return pd.DataFrame(rows)


def median_survival(curve: pd.DataFrame) -> float:
    below = curve[curve["surv"] <= 0.5]
    return float(below["time"].iloc[0]) if not below.empty else float("nan")


def median_with_ci(curve: pd.DataFrame) -> tuple[float, float, float]:
    """中位生存时间与它的 95%CI（置信带与 0.5 的交点，与 R survfit 一致）。"""
    med = median_survival(curve)
    starts = curve[curve["ci_low"] <= 0.5]
    ends = curve[curve["ci_high"] <= 0.5]
    lo = float(starts["time"].iloc[0]) if not starts.empty else float("nan")
    hi = float(ends["time"].iloc[0]) if not ends.empty else float("nan")
    if lo == lo and hi == hi and hi < lo:
        lo, hi = hi, lo
    return med, lo, hi


def logrank(time: np.ndarray, event: np.ndarray, group: np.ndarray) -> tuple[float, float, int]:
    """k 组 Log-rank 检验，返回 (chi2, p, df)。"""
    t = np.asarray(time, dtype=float)
    e = np.asarray(event, dtype=int)
    g = np.asarray(group)
    levels = [lv for lv in pd.unique(g) if pd.notna(lv)]
    k = len(levels)
    if k < 2:
        return float("nan"), float("nan"), 0

    U = np.zeros(k)
    V = np.zeros((k, k))
    for ut in np.unique(t[e == 1]):
        at_risk = t >= ut
        n_i = int(at_risk.sum())
        d_i = int(((t == ut) & (e == 1)).sum())
        if n_i <= 1:
            continue
        n_ig = np.array([int((at_risk & (g == lv)).sum()) for lv in levels], dtype=float)
        d_ig = np.array([int(((t == ut) & (e == 1) & (g == lv)).sum()) for lv in levels], float)
        p_ig = n_ig / n_i
        U += d_ig - d_i * p_ig
        factor = d_i * (n_i - d_i) / (n_i - 1) if n_i > 1 else 0.0
        V += factor * (np.diag(p_ig) - np.outer(p_ig, p_ig))

    # 去掉最后一组（冗余），做 score 检验
    U_ = U[:-1]
    V_ = V[:-1, :-1]
    try:
        chi2 = float(U_ @ np.linalg.pinv(V_) @ U_)
    except np.linalg.LinAlgError:
        return float("nan"), float("nan"), k - 1
    p = float(st.chi2.sf(chi2, k - 1))
    return chi2, p, k - 1


# ---------------------------------------------------------------------------
# Cox
# ---------------------------------------------------------------------------
def cox_fit(
    X: np.ndarray, time: np.ndarray, event: np.ndarray, max_iter: int = 50
) -> dict:
    """Cox 比例风险模型（Breslow ties）。返回 beta / se / loglik / 迭代信息。"""
    X = np.asarray(X, dtype=float)
    t = np.asarray(time, dtype=float)
    e = np.asarray(event, dtype=int)
    n, p = X.shape
    beta = np.zeros(p)

    def neg_ll_and_grad(b: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
        eta = X @ b
        eta -= eta.max()  # 数值稳定：整体平移不改变偏似然
        w_all = np.exp(eta)
        ll, grad = 0.0, np.zeros(p)
        info = np.zeros((p, p))
        for ut in np.unique(t[e == 1]):
            risk = t >= ut
            w = w_all[risk]
            xr = X[risk]
            s0 = w.sum()
            if s0 <= 0:
                continue
            s1 = (w[:, None] * xr).sum(axis=0)
            s2 = (w[:, None, None] * (xr[:, :, None] * xr[:, None, :])).sum(axis=0)
            idx = np.where((t == ut) & (e == 1))[0]
            d = len(idx)
            ll += float(eta[idx].sum() - d * np.log(s0))
            mean = s1 / s0
            grad += X[idx].sum(axis=0) - d * mean
            info += d * (s2 / s0 - np.outer(mean, mean))
        return -ll, -grad, info  # 返回"负"对数似然与"负"梯度，便于统一步长

    ll_old = None
    for _it in range(max_iter):
        nll, ngrad, info = neg_ll_and_grad(beta)
        try:
            step = np.linalg.solve(info + 1e-9 * np.eye(p), -ngrad)
        except np.linalg.LinAlgError:
            step = np.linalg.pinv(info) @ (-ngrad)
        scale = 1.0
        for _ in range(25):
            cand = beta + scale * step
            nll_c = neg_ll_and_grad(cand)[0]
            if nll_c <= nll + 1e-12:
                break
            scale /= 2
        beta = beta + scale * step
        if np.max(np.abs(scale * step)) < 1e-7:
            break
        ll_old = -nll

    nll, ngrad, info = neg_ll_and_grad(beta)
    cov = np.linalg.pinv(info)
    se = np.sqrt(np.maximum(np.diag(cov), 0))
    return {"beta": beta, "se": se, "cov": cov, "loglik": -nll,
            "iter": _it + 1, "n": n, "events": int(e.sum()), "k": p,
            "converged": ll_old is not None}


# ---------------------------------------------------------------------------
# 对外主函数
# ---------------------------------------------------------------------------
def survival_analysis(
    df: pd.DataFrame,
    time: str,
    event: str,
    group: str | None = None,
    covariates: list[str] | None = None,
    run: RunContext | None = None,
    plot: bool = True,
) -> Result:
    """生存分析一站式：KM（可分组）+ Log-rank + Cox（可选多因素）。

    参数
    ----
    time
        随访时间列（月/天均可，单位需在论文中注明）。
    event
        事件指示（1=事件，0=删失）；支持"死亡/存活"等文字，自动转 0/1。
    group
        分组变量，给出则画多条 KM 并做 Log-rank。
    covariates
        Cox 自变量，可直接含分类变量（内部自动哑变量化，参考水平取排序第一个）；
        表里会以 ``变量=水平`` 的形式出现。
    """
    require_columns(df, [time, event] + ([group] if group else []), "生存分析")
    data = df.copy()
    data[event] = coerce_binary(data[event], event)
    cols = list(dict.fromkeys([time, event] + ([group] if group else []) + (covariates or [])))
    data = data[cols].dropna()
    data[time] = pd.to_numeric(data[time], errors="coerce")
    data = data[data[time] >= 0]
    if len(data) < 10:
        raise ValueError(f"有效样本仅 {len(data)} 例，不足以做生存分析")

    t = data[time].to_numpy(dtype=float)
    e = data[event].to_numpy(dtype=int)
    res = Result.create("生存分析", run, n=int(len(data)), events=int(e.sum()),
                        median_followup=float(np.median(t)))

    # ---- KM ----
    plt = style() if plot else None
    fig = None
    km_tables = {}
    if group:
        levels = sorted(data[group].dropna().unique().tolist())
        chi2, p, dof = logrank(t, e, data[group].to_numpy())
        res.add_metric("logrank_chi2", float(chi2))
        res.add_metric("logrank_p", fmt_p(p))
        res.add_metric("logrank_df", int(dof))
        if plot:
            fig, ax = plt.subplots()
        med_rows = []
        for lv in levels:
            m = data[group] == lv
            curve = km_curve(t[m], e[m])
            km_tables[str(lv)] = curve
            med, m_lo, m_hi = median_with_ci(curve)
            res.add_metric(f"median_{lv}", med if med == med else "未达到")
            # 中位生存只报点估计不够：审稿人会问区间，而未达到中位的组必须写"未达到"
            med_txt = (f"{med:.1f}（{m_lo:.1f}–{m_hi:.1f}）" if med == med
                       else "未达到")
            med_rows.append({"组别": str(lv), "n": int(m.sum()),
                             "事件数": int(e[m].sum()), "中位生存时间(95%CI)": med_txt})
            if plot:
                ax.step(curve["time"], curve["surv"], where="post",
                        label=f"{lv} (n={int(m.sum())})")
        res.add_table("median_survival", pd.DataFrame(med_rows))

        # 三组以上：整体 Log-rank 只说明"至少有一组不同"，必须补两两比较
        if len(levels) >= 3:
            from .common import adjust_pvalues

            gv = data[group].to_numpy()
            pairs, pv = [], []
            for i in range(len(levels)):
                for j in range(i + 1, len(levels)):
                    a, b = levels[i], levels[j]
                    sel = (gv == a) | (gv == b)
                    c2, p2, _ = logrank(t[sel], e[sel], gv[sel])
                    pairs.append({"比较": f"{a} vs {b}", "χ²": round(float(c2), 3),
                                  "P(原始)": fmt_p(p2)})
                    pv.append(float(p2))
            try:
                adj = adjust_pvalues(pv, method="holm")
            except Exception:                       # noqa: BLE001
                adj = pv
            for row, q in zip(pairs, adj, strict=False):
                row["P(Holm)"] = fmt_p(float(q)) + p_stars(float(q))
            res.add_table("logrank_pairwise", pd.DataFrame(pairs))
            res.add_text(
                f"{len(levels)} 组整体 Log-rank P={fmt_p(p)} 只说明至少有一组不同；"
                "具体哪两组不同见「两两 Log-rank」表（Holm 校正）。")
        if plot:
            ax.set_ylabel("生存概率")
            ax.set_ylim(0, 1.02)
            _pt = fmt_p(p)
            _pt = f"P{_pt}" if _pt[:1] in "<>" else f"P={_pt}"
            ax.set_title(f"Kaplan-Meier（Log-rank {_pt}）")
            ax.legend(frameon=False)
            _add_risk_table(fig, ax, t, data[group].to_numpy(), levels,
                            xlabel=f"时间（{time}）")
            res.add_figure(fig, "km_curve")
            plt.close(fig)
        res.add_table("km_by_group", pd.concat(
            [c.assign(group=k) for k, c in km_tables.items()], ignore_index=True
        ))
    else:
        curve = km_curve(t, e)
        res.add_metric("median_survival", median_survival(curve))
        res.add_table("km", curve)
        if plot:
            fig, ax = plt.subplots()
            ax.step(curve["time"], curve["surv"], where="post", color="#2f54eb")
            ax.fill_between(curve["time"], curve["ci_low"], curve["ci_high"], step="post", alpha=0.2)
            ax.set_xlabel(f"时间（{time}）")
            ax.set_ylabel("生存概率")
            ax.set_ylim(0, 1.02)
            res.add_figure(fig, "km_curve")
            plt.close(fig)

    # ---- Cox ----
    if covariates:
        from .linear import design_matrix

        X, names, refs = design_matrix(data, covariates)
        # design_matrix 带截距；Cox 不需要截距列
        X = X[:, 1:]
        names = names[1:]
        fit = cox_fit(X, t, e)
        beta, se = fit["beta"], fit["se"]
        z = np.divide(beta, se, out=np.full_like(beta, np.nan), where=se > 0)
        pval = 2 * st.norm.sf(np.abs(z))
        table = pd.DataFrame({
            "变量": names, "β": beta, "SE": se,
            "HR": np.exp(beta),
            "HR 95%CI下限": np.exp(beta - 1.96 * se),
            "HR 95%CI上限": np.exp(beta + 1.96 * se),
            "Z": z, "P值": [fmt_p(float(p)) + p_stars(float(p)) for p in pval],
        })
        res.add_table("cox", table.round(4))
        res.add_metric("cox_events", int(fit["events"]))
        if refs:
            res.add_metric("reference_levels", refs)
        if np.any(se > 5):
            res.warn("某些系数 SE 过大（可能事件数不足或存在分离），HR 需谨慎解读")
        res.add_text(
            f"Cox 模型纳入 {len(names)} 个自变量，事件数 {int(fit['events'])}；"
            "按经验每个自变量至少需要 10 个事件。"
        )

    res.add_text("KM 置信区间用 Greenwood 方差；Cox 结点用 Breslow 近似。")
    res.save()
    return res


def nelson_aalen(time, event) -> pd.DataFrame:
    """Nelson-Aalen 累积风险估计（与 KM 互补：看累积事件强度而非生存概率）。

    临床用途：KM 在事件稀疏的早/晚期会呈阶梯状平台，累积风险曲线能更直观地看
    "风险累积速度"；多状态/复发事件模型也以它为基线。
    """
    t = np.asarray(time, float)
    e = np.asarray(event, int)
    rows = [{"time": 0.0, "n_risk": int(len(t)), "d": 0, "cumhaz": 0.0, "se": 0.0,
             "ci_low": 0.0, "ci_high": 0.0}]
    H, var = 0.0, 0.0
    for ut in np.unique(t[e == 1]):
        at_risk = int((t >= ut).sum())
        d = int(((t == ut) & (e == 1)).sum())
        if at_risk <= 0:
            continue
        H += d / at_risk
        var += d / at_risk ** 2
        se = float(np.sqrt(var))
        rows.append({"time": float(ut), "n_risk": at_risk, "d": d, "cumhaz": float(H),
                     "se": se, "ci_low": float(max(0.0, H - 1.96 * se)),
                     "ci_high": float(H + 1.96 * se)})
    return pd.DataFrame(rows)


def life_table(time, event, bins: int = 10) -> pd.DataFrame:
    """寿命表：按等距时间区间汇总期初人数、事件、删失与区间生存率。"""
    t = np.asarray(time, float)
    e = np.asarray(event, int)
    if not np.isfinite(t).all():
        raise ValueError("随访时间含缺失/非数值")
    edges = np.unique(np.quantile(t, np.linspace(0, 1, bins + 1)))
    rows = []
    surv = 1.0
    for i in range(len(edges) - 1):
        lo, hi = edges[i], edges[i + 1]
        n_risk = int((t >= lo).sum())
        d = int(((t > lo) & (t <= hi) & (e == 1)).sum())
        cens = int(((t > lo) & (t <= hi) & (e == 0)).sum())
        if n_risk > 0:
            q = d / n_risk
            surv *= 1 - q
        else:
            q = float("nan")
        se = surv * np.sqrt(q / max(n_risk - d, 1)) if n_risk > d else float("nan")
        rows.append({"区间": f"[{lo:.1f}, {hi:.1f}]", "期初人数": n_risk, "事件数": d,
                     "删失数": cens, "区间事件率": round(float(q), 4),
                     "累积生存率": round(float(surv), 4), "SE": round(float(se), 4)})
    return pd.DataFrame(rows)


def life_table_report(time, event, bins: int = 10,
                      df: "pd.DataFrame | None" = None,
                      run: RunContext | None = None) -> Result:
    """寿命表 + 累积生存/累积风险图（:func:`life_table` 的可出图版本）。

    纯函数 ``life_table`` 只回 DataFrame，命令行直接打印；但临床报告要的是
    「一张表 + 一张图」，所以 registry 指向这个包装，两者一次出齐。
    曲线用 KM 的逐事件估计，寿命表按分位数等距分箱——两者口径不同，
    表用于报告、图用于展示趋势，方法学里要写清楚按哪个分箱。
    """
    # 网页端传的是列名，不是数组：不解析就会报 "could not convert string to float"
    from .common import resolve_column

    t = pd.to_numeric(resolve_column(time, df, "随访时间列"), errors="coerce").to_numpy(float)
    e = pd.to_numeric(resolve_column(event, df, "事件指示列"), errors="coerce").to_numpy(float)
    e = np.nan_to_num(e, nan=0.0).astype(int)
    if not np.isfinite(t).all():
        raise ValueError("随访时间含缺失/非数值")
    tab = life_table(t, e, bins)
    res = Result.create("寿命表与累积风险", run, bins=bins,
                        n=int(len(t)), events=int(e.sum()))
    res.add_table("寿命表", tab)

    curve = km_curve(t, e)
    plt = style()
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.6))
    ax = axes[0]
    ax.step(curve["time"], curve["surv"], where="post", color="#2f54eb", lw=1.8)
    if {"ci_low", "ci_high"} <= set(curve.columns):
        ax.fill_between(curve["time"], curve["ci_low"], curve["ci_high"],
                        step="post", alpha=0.18, color="#2f54eb", linewidth=0)
    ax.set_xlabel("随访时间")
    ax.set_ylabel("累积生存率")
    ax.set_ylim(0, 1.02)
    ax.set_title("累积生存（KM）")
    ax2 = axes[1]
    ax2.step(curve["time"], 1 - curve["surv"], where="post", color="#eb2f96", lw=1.8)
    ax2.set_xlabel("随访时间")
    ax2.set_ylabel("累积风险")
    ax2.set_title("累积风险（1 − S）")
    fig.tight_layout()
    res.add_figure(fig, "life_table")
    plt.close(fig)

    med = median_survival(curve)
    res.add_metric("中位生存时间", med if med == med else "未达到")
    res.add_text(f"寿命表按随访时间的分位数等距分 {bins} 个区间；"
                 "累积风险 = 1 − 累积生存率，可与 Nelson-Aalen 对照。")
    return res


def dummy_encode(df: pd.DataFrame, cols: list[str]) -> tuple[pd.DataFrame, list[str]]:
    """把分类变量转哑变量（drop_first），返回 (新数据, 新增的哑变量列名)。"""
    out = df.copy()
    created: list[str] = []
    for c in cols:
        if c in out.columns and not pd.api.types.is_numeric_dtype(out[c]):
            dummies = pd.get_dummies(out[c].astype("string"), prefix=c, drop_first=True)
            created += [str(x) for x in dummies.columns]
            out = pd.concat([out.drop(columns=[c]), dummies.astype(float)], axis=1)
    return out, created


def cox_regression(
    df: pd.DataFrame,
    time: str,
    event: str,
    candidates: list[str],
    run: RunContext | None = None,
    p_enter: float | None = None,
    stepwise: str = "none",
    p_step: float = 0.05,
    categorical: list[str] | None = None,
    digits: int = 3,
    plot: bool = True,
    export: str | tuple[str, ...] | None = None,
    r_code: bool = True,
) -> Result:
    """Cox 比例风险模型基本方法（界面「cox比例风险模型基本方法」）。

    与 :func:`survival_analysis` 的分工
    ----------------------------------
    * ``survival_analysis``：KM + Log-rank + 一个 Cox 模型（探索/描述用）；
    * 本函数：**批量单因素 COV + 多因素 COV**，支持纳入标准、逐步回归、
      小数位、森林图、R 复现——与二元 logistic 的界面对齐，只是结局换成"时间+事件"。

    实现上直接复用 :func:`kunai_std.stats.uni.uni_multivar`（family="cox"），
    因此"同一完整样本""整体 LRT 判断分类变量""EPV 提示"等规则与前面完全一致。
    """
    from .uni import uni_multivar

    return uni_multivar(
        df, None, candidates, run=run, family="cox", time=time, event=event,
        p_enter=p_enter, categorical=categorical, stepwise=stepwise,
        p_step=p_step, digits=digits, plot=plot, export=export, r_code=r_code,
        name="Cox 回归（基本方法）",
    )


def cox_strata_fit(X: np.ndarray, time: np.ndarray, event: np.ndarray,
                   strata: np.ndarray, max_iter: int = 100, tol: float = 1e-8) -> dict:
    """分层 Cox（Breslow）：各层有自己的基线风险，β 全层共享。"""
    X = np.asarray(X, float)
    t = np.asarray(time, float)
    e = np.asarray(event, int)
    s = np.asarray(strata)
    layers = [np.where(s == k)[0] for k in pd.unique(s)]
    beta = np.zeros(X.shape[1])

    def parts(b):
        ll = 0.0
        g = np.zeros_like(b)
        H = np.zeros((len(b), len(b)))
        for idx in layers:
            ti, ei, xi = t[idx], e[idx], X[idx]
            for ut in np.unique(ti[ei == 1]):
                risk = ti >= ut
                if risk.sum() == 0:
                    continue
                eta = xi[risk] @ b
                mx = eta.max()
                w = np.exp(eta - mx)
                sw = w.sum()
                xr = xi[risk]
                xbar = (w @ xr) / sw
                em = (ti[risk] == ut) & (ei[risk] == 1)   # 只算该时点的事件
                d = int(em.sum())
                ll += float((xr[em] @ b).sum()) - d * (mx + np.log(sw))
                g += xr[em].sum(axis=0) - d * xbar
                xc = xr - xbar
                H -= (xc * w[:, None]).T @ xc / sw
        return ll, g, H

    ll, g, H = parts(beta)
    for _it in range(max_iter):
        try:
            step = np.linalg.solve(H, -g)
        except np.linalg.LinAlgError:
            step = np.linalg.pinv(H) @ (-g)
        scale = 1.0
        ok = False
        for _ in range(30):
            cand = beta + scale * step
            ll_new = parts(cand)[0]
            if np.isfinite(ll_new) and ll_new >= ll - 1e-10:
                beta, ok = cand, True
                break
            scale /= 2
        if not ok:
            break
        ll, g, H = parts(beta)
        if np.max(np.abs(scale * step)) < tol:
            break
    cov = np.linalg.pinv(-H)
    se = np.sqrt(np.maximum(np.diag(cov), 0))
    return {"beta": beta, "se": se, "cov": cov, "loglik": float(ll),
            "n": len(t), "events": int(e.sum()), "n_strata": len(layers),
            "iter": _it + 1}


def _add_risk_table(fig, ax, t: np.ndarray, g: np.ndarray, levels: list[str],
                    xlabel: str = "时间") -> None:
    """在 KM 图下方加 number-at-risk 表（投稿 KM 图的必备元素）。"""
    try:
        gs = fig.add_gridspec(2, 1, height_ratios=[3.4, max(0.9, 0.34 * len(levels))],
                              hspace=0.12)
        ax.set_position(gs[0].get_position(fig))
        axr = fig.add_subplot(gs[1], sharex=ax)
        ax.tick_params(labelbottom=False)
        xmax = float(np.nanmax(t))
        brk = np.arange(0, xmax + 1e-9, max(5.0, np.round(xmax / 5 / 5) * 5))[:6]
        axr.set_ylim(-0.6, len(levels) - 0.4)
        axr.invert_yaxis()
        axr.set_yticks(range(len(levels)), levels, fontsize=8)
        axr.set_xlabel(xlabel)
        for i, lv in enumerate(levels):
            m = (g == lv)
            for b in brk:
                axr.text(float(b), i, str(int((t[m] >= b).sum())),
                         ha="center", va="center", fontsize=8)
        for sp in ("top", "right", "left"):
            axr.spines[sp].set_visible(False)
        axr.tick_params(axis="y", length=0)
        axr.set_title("Number at risk", fontsize=8, loc="left", pad=2)
    except Exception:                              # noqa: BLE001
        pass
