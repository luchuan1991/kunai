"""Logistic 回归：OR 与 95%CI，附带区分度（AUC）与拟合优度（Hosmer-Lemeshow）。

实现说明
--------
用 Newton-Raphson（IRLS）自解，不依赖 statsmodels：

* 对数似然：``Σ[y·xβ − log(1+exp(xβ))]``，用 ``logaddexp`` 防溢出
* 步长减半：防止完全分离（separation）时发散
* 完全分离检测：任一 |β| > 12 或 SE > 10 时给出明确警告，而不是静默给出荒谬的 OR

同时提供 :func:`logit_fit` 供 PSM 复用（倾向性评分本质就是一次 logistic 回归）。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns
from .linear import design_matrix, vif_table


def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 0.5 * (1 + np.tanh(z / 2))  # 数值稳定版，等价于 1/(1+exp(-z))


def logit_fit(
    X: np.ndarray, y: np.ndarray, max_iter: int = 100, tol: float = 1e-8
) -> dict:
    """Newton-Raphson 拟合 logistic 回归。返回参数、SE、协方差、收敛信息。"""
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float).reshape(-1)
    n, k = X.shape
    beta = np.zeros(k)

    for _it in range(max_iter):
        eta = X @ beta
        p = _sigmoid(eta)
        w = np.clip(p * (1 - p), 1e-10, None)
        grad = X.T @ (y - p)
        hess = (X * w[:, None]).T @ X
        try:
            step = np.linalg.solve(hess + 1e-8 * np.eye(k), grad)
        except np.linalg.LinAlgError:
            step = np.linalg.pinv(hess) @ grad
        # 步长减半：保证对数似然不下降
        ll_old = _loglik(X, y, beta)
        scale = 1.0
        for _ in range(20):
            cand = beta + scale * step
            if _loglik(X, y, cand) >= ll_old - 1e-12:
                break
            scale /= 2
        beta = beta + scale * step
        if np.max(np.abs(scale * step)) < tol:
            break

    eta = X @ beta
    p = _sigmoid(eta)
    w = np.clip(p * (1 - p), 1e-10, None)
    hess = (X * w[:, None]).T @ X
    cov = np.linalg.pinv(hess)
    se = np.sqrt(np.maximum(np.diag(cov), 0))
    return {
        "beta": beta, "se": se, "cov": cov, "p_hat": p,
        "loglik": _loglik(X, y, beta), "iter": _it + 1, "n": n, "k": k,
    }


def _loglik(X: np.ndarray, y: np.ndarray, beta: np.ndarray) -> float:
    eta = X @ beta
    return float((y * eta - np.logaddexp(0.0, eta)).sum())


def predict_proba(X: np.ndarray, beta: np.ndarray) -> np.ndarray:
    return _sigmoid(np.asarray(X, dtype=float) @ np.asarray(beta, dtype=float))


def _hosmer_lemeshow(y: np.ndarray, p: np.ndarray, g: int = 10) -> tuple[float, float]:
    q = pd.qcut(pd.Series(p), q=min(g, max(2, len(np.unique(p)))), duplicates="drop")
    df = pd.DataFrame({"y": y, "p": p, "g": q})
    agg = df.groupby("g", observed=True).agg(n=("y", "size"), obs=("y", "sum"), exp=("p", "sum"))
    hl = (((agg["obs"] - agg["exp"]) ** 2) / agg["exp"].clip(lower=1e-9)).sum() + (
        ((agg["n"] - agg["obs"] - (agg["n"] - agg["exp"])) ** 2)
        / (agg["n"] - agg["exp"]).clip(lower=1e-9)
    ).sum()
    dof = max(len(agg) - 2, 1)
    return float(hl), float(st.chi2.sf(hl, dof))


def _auc(y: np.ndarray, p: np.ndarray) -> float:
    """AUC = Mann-Whitney U / (n1·n0)，对并列取平均秩。"""
    pos, neg = p[y == 1], p[y == 0]
    if pos.size == 0 or neg.size == 0:
        return float("nan")
    ranks = st.rankdata(np.concatenate([pos, neg]))
    r_pos = ranks[: pos.size].sum()
    return float((r_pos - pos.size * (pos.size + 1) / 2) / (pos.size * neg.size))


def logit(
    df: pd.DataFrame,
    y: str,
    xs: list[str],
    run: RunContext | None = None,
    categorical: list[str] | None = None,
    plot: bool = True,
) -> Result:
    """Logistic 回归主入口。``y`` 需为二分类（0/1、是/否、阳性/阴性均可）。"""
    cols = list(dict.fromkeys([y, *xs]))
    require_columns(df, cols, "Logistic 回归")
    data = df[cols].copy()
    raw_y = data[y].copy()          # 保留原始取值，用来告诉用户哪一类算"事件"
    data[y] = coerce_binary(data[y], y)
    data = data.dropna()
    dropped = len(df) - len(data)
    if data[y].nunique() < 2:
        raise ValueError("结局变量只有一个水平，无法建模")

    X, names, refs = design_matrix(data, xs, categorical)
    yv = data[y].to_numpy(dtype=float)
    fit = logit_fit(X, yv)
    beta, se = fit["beta"], fit["se"]
    z = np.divide(beta, se, out=np.full_like(beta, np.nan), where=se > 0)
    pval = 2 * st.norm.sf(np.abs(z))
    or_ = np.exp(beta)
    lo = np.exp(beta - 1.96 * se)
    hi = np.exp(beta + 1.96 * se)

    table = pd.DataFrame({
        "变量": names,
        "β": beta,
        "SE": se,
        "OR": or_,
        "OR 95%CI下限": lo,
        "OR 95%CI上限": hi,
        "Wald Z": z,
        "P值": [fmt_p(float(p)) for p in pval],
    })

    auc = _auc(yv, fit["p_hat"])
    hl, hl_p = _hosmer_lemeshow(yv, fit["p_hat"])
    n, k = fit["n"], fit["k"]
    aic = -2 * fit["loglik"] + 2 * k
    bic = -2 * fit["loglik"] + np.log(n) * k

    # 结局编码方向必须写明：OR=0.82 到底表示"降低 TB 风险"还是"降低治愈概率"，
    # 取决于哪一类被编成 1；不写清楚，读者只能猜，OR 的解释可能整体反过来
    # data 是 dropna 之后的子集，raw_y 还是原始长度：直接布尔索引会报
    # "Unalignable boolean Series"（有缺失值时必现），先按 data.index 对齐
    aligned_y = raw_y.reindex(data.index)
    pos_levels = sorted(aligned_y[data[y] == 1].astype("string").dropna().unique().tolist())
    neg_levels = sorted(aligned_y[data[y] == 0].astype("string").dropna().unique().tolist())
    pos_label = pos_levels[0] if len(pos_levels) == 1 else "、".join(pos_levels)
    neg_label = neg_levels[0] if len(neg_levels) == 1 else "、".join(neg_levels)

    res = Result.create("Logistic 回归", run, n=int(n), n_predictors=k - 1)
    res.add_metric("event_level", pos_label)
    res.add_text(f"结局编码：{neg_label} = 0（参照），{pos_label} = 1（事件）；"
                 f"OR>1 表示该因素增加「{pos_label}」的风险。")
    res.add_table("coef", table.round(4))
    # 共线检查：完全/近完全共线时系数照算、两个变量都"显著"，是最危险的静默错误
    vif = vif_table(X, names)
    if vif:
        res.add_table("vif", pd.DataFrame(vif))
        high = [v["变量"] for v in vif if v["VIF"] > 10]
        if high:
            res.warn(f"存在共线性（VIF>10）：{high}，两个变量同时进入模型会让 OR 与 SE 变得不稳，"
                     f"建议合并或剔除后再建模")
    res.add_metric("auc", float(auc))
    res.add_metric("hosmer_lemeshow_p", fmt_p(hl_p))
    res.add_metric("aic", float(aic))
    res.add_metric("bic", float(bic))
    res.add_metric("loglik", float(fit["loglik"]))
    res.add_metric("n_dropped", int(dropped))
    if refs:
        res.add_metric("reference_levels", refs)

    if np.any(np.abs(beta) > 12) or np.any(se > 10):
        res.warn("疑似完全分离：某些自变量与结局几乎一一对应，OR 及其 CI 不可信。"
                 "建议减少自变量、改用 Firth 惩罚回归或做变量合并。")
    if hl_p < 0.05:
        res.warn("Hosmer-Lemeshow P<0.05：模型拟合欠佳，检查非线性与交互项")
    if dropped:
        res.warn(f"因缺失剔除 {dropped} 行（{dropped/len(df):.1%}）")

    res.add_text(
        f"模型区分度 AUC={auc:.3f}；Hosmer-Lemeshow P={fmt_p(hl_p)}；"
        f"AIC={aic:.1f}。OR>1 表示该因素与结局风险升高相关。"
    )

    if plot:
        # 系数表已经算了 OR 与 CI，图只是同一份数字的另一次呈现；
        # 不画图等于把最常用的投稿图留给用户手工拼。
        from .forest import forest_plot

        rows_f = []
        for i in range(len(table)):
            r = table.iloc[i]
            nm = str(r["变量"]).strip()
            # 截距不进森林图：它的 OR 只反映基线风险，还会把 x 轴拉到 0.0x，
            # 把真正的变量压成一条线（实测截图已复现）
            if nm in ("(截距)", "Intercept", "截距", "常数项"):
                continue
            try:
                lo_v, hi_v = float(r["OR 95%CI下限"]), float(r["OR 95%CI上限"])
                est_v = float(r["OR"])
            except (TypeError, ValueError):
                continue
            if not np.isfinite([est_v, lo_v, hi_v]).all():
                continue
            row_f = {"label": nm, "est": est_v, "lo": lo_v, "hi": hi_v}
            if i < len(pval) and np.isfinite(pval[i]):
                row_f["p"] = float(pval[i])   # 有 p 才能按显著与否着色、右侧 P 列才有值
            rows_f.append(row_f)
        if len(rows_f) >= 2:
            forest_plot(rows_f, unit="OR", title="Logistic 回归（OR 与 95%CI）",
                        label="forest_or", res=res, digits=2)

    res.save()
    return res
