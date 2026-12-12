"""Poisson 回归与负二项回归：发生率比（IRR）、过离散与零膨胀检查。

什么时候用
----------
结局是**计数**而非"发生/未发生"：住院次数、导管感染次数、年度急诊就诊次数、
每百人年的不良事件数。直接做 Logistic 会丢信息，做线性回归会预测出负数。

* **Poisson**：``log(E[Y]) = log(暴露) + β₀ + βx``，``exp(β)`` = 发生率比 IRR
* **负二项**：计数方差远大于均值（过离散）时用，标准误才不会被低估

过离散是临床计数数据常态（同一个病人反复入院），所以本模块默认同时给
Pearson χ²/df、Cameron–Trivedi 检验与负二项结果，让"该用哪个"有据可依。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import optimize
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars, style
from ..core.result import Result
from ..core.validate import require_columns
from .linear import design_matrix


def poisson_fit(X: np.ndarray, y: np.ndarray, offset: np.ndarray | None = None,
                max_iter: int = 100, tol: float = 1e-8) -> dict:
    """Poisson 回归 IRLS 拟合（log 链接）。"""
    X = np.asarray(X, float)
    y = np.asarray(y, float)
    off = np.zeros(len(y)) if offset is None else np.asarray(offset, float)
    n, p = X.shape
    beta = np.zeros(p)
    beta[0] = np.log(max(y.mean(), 1e-6)) if p else 0.0

    mu = np.exp(np.clip(X @ beta + off, -30, 30))
    for _it in range(max_iter):
        eta = np.clip(X @ beta + off, -30, 30)
        mu = np.exp(eta)
        w = np.clip(mu, 1e-8, None)
        grad = X.T @ (y - mu)
        hess = (X * w[:, None]).T @ X
        try:
            step = np.linalg.solve(hess + 1e-9 * np.eye(p), grad)
        except np.linalg.LinAlgError:
            step = np.linalg.pinv(hess) @ grad
        scale = 1.0
        ll0 = _pois_ll(y, mu)
        for _ in range(20):
            cand = beta + scale * step
            mu_c = np.exp(np.clip(X @ cand + off, -30, 30))
            if _pois_ll(y, mu_c) >= ll0 - 1e-10:
                break
            scale /= 2
        beta = beta + scale * step
        if np.max(np.abs(scale * step)) < tol:
            break

    eta = np.clip(X @ beta + off, -30, 30)
    mu = np.exp(eta)
    cov = np.linalg.pinv((X * mu[:, None]).T @ X)
    se = np.sqrt(np.maximum(np.diag(cov), 0))
    ll = _pois_ll(y, mu)
    pearson = float(np.sum((y - mu) ** 2 / np.clip(mu, 1e-9, None)))
    dev = float(2 * np.sum(np.where(y > 0, y * np.log(np.clip(y, 1e-9, None) / mu), 0) - (y - mu)))
    return {"beta": beta, "se": se, "cov": cov, "mu": mu, "loglik": ll,
            "deviance": dev, "pearson": pearson, "iter": _it + 1, "n": n, "k": p,
            "dispersion": pearson / max(n - p, 1)}


def _pois_ll(y, mu) -> float:
    from scipy.special import gammaln

    mu = np.clip(mu, 1e-12, None)
    return float(np.sum(y * np.log(mu) - mu - gammaln(y + 1)))


def _nb_ll(y, mu, theta) -> float:
    from scipy.special import gammaln

    mu = np.clip(mu, 1e-12, None)
    th = max(theta, 1e-6)
    return float(np.sum(gammaln(y + th) - gammaln(th) - gammaln(y + 1)
                        + th * (np.log(th) - np.log(th + mu)) + y * (np.log(mu) - np.log(th + mu))))


def nb_fit(X: np.ndarray, y: np.ndarray, offset: np.ndarray | None = None,
           max_iter: int = 50) -> dict:
    """负二项（NB2）回归：θ 由剖面似然估计。"""
    X = np.asarray(X, float)
    y = np.asarray(y, float)
    off = np.zeros(len(y)) if offset is None else np.asarray(offset, float)
    theta = 1.0
    beta = np.zeros(X.shape[1])
    for _outer in range(6):
        # 给定 θ 的加权最小二乘迭代
        beta = np.zeros(X.shape[1])
        beta[0] = np.log(max(y.mean(), 1e-6))
        for _ in range(max_iter):
            eta = np.clip(X @ beta + off, -30, 30)
            mu = np.exp(eta)
            w = mu / (1 + mu / theta)
            grad = X.T @ ((y - mu) / (1 + mu / theta))
            hess = (X * np.clip(w, 1e-8, None)[:, None]).T @ X
            step = np.linalg.pinv(hess) @ grad
            beta = beta + step
            if np.max(np.abs(step)) < 1e-8:
                break
        eta = np.clip(X @ beta + off, -30, 30)
        mu = np.exp(eta)

        def nll(th, mu=mu):
            return -_nb_ll(y, mu, np.exp(th))

        res = optimize.minimize_scalar(nll, bounds=(-8, 8), method="bounded")
        theta_new = float(np.exp(res.x))
        if abs(np.log(theta_new / theta)) < 1e-4:
            theta = theta_new
            break
        theta = theta_new

    eta = np.clip(X @ beta + off, -30, 30)
    mu = np.exp(eta)
    w = np.clip(mu / (1 + mu / theta), 1e-8, None)
    cov = np.linalg.pinv((X * w[:, None]).T @ X)
    se = np.sqrt(np.maximum(np.diag(cov), 0))
    return {"beta": beta, "se": se, "cov": cov, "mu": mu, "theta": theta,
            "loglik": _nb_ll(y, mu, theta), "n": len(y), "k": X.shape[1]}


def poisson_regression(
    df: pd.DataFrame,
    y: str,
    xs: list[str],
    run: RunContext | None = None,
    offset: str | None = None,
    family: str = "poisson",
    categorical: list[str] | None = None,
    plot: bool = True,
) -> Result:
    """Poisson / 负二项回归主入口。

    参数
    ----
    y
        计数结局（非负整数）。
    offset
        暴露量列（如随访人年、住院日）；模型自动取 log。
    family
        ``poisson`` 或 ``nb`` / ``negbin``（负二项）。
    """
    fam = str(family or "poisson").strip().lower()
    if fam in {"negbin", "negative_binomial", "nb2"}:
        fam = "nb"
    if fam not in {"poisson", "nb"}:
        # 早先直接 else 走 Poisson：界面若传进 gaussian/binomial，
        # 会静默算成 Poisson 回归，结果看着正常但模型用错了
        raise ValueError(f"family 只能是 poisson 或 nb（负二项），收到 {family}")
    cols = list(dict.fromkeys([y, *xs] + ([offset] if offset else [])))
    require_columns(df, cols, "Poisson 回归")
    data = df[cols].dropna().copy()
    data[y] = pd.to_numeric(data[y], errors="coerce")
    data = data[np.isfinite(data[y])]
    if (data[y] < 0).any():
        raise ValueError("计数结局不能为负")
    if data[y].nunique() < 3:
        raise ValueError("结局取值过少（<3 个不同计数），不适合计数模型")

    X, names, refs = design_matrix(data, xs, categorical)
    yv = data[y].to_numpy(float)
    off = np.zeros(len(data))
    if offset:
        expo = pd.to_numeric(data[offset], errors="coerce").to_numpy(float)
        if np.any(expo <= 0):
            raise ValueError(f"暴露量 {offset} 必须 >0")
        off = np.log(expo)

    fit = poisson_fit(X, yv, off)
    if fam == "nb":
        nbf = nb_fit(X, yv, off)
        beta, se, mu = nbf["beta"], nbf["se"], nbf["mu"]
        ll = nbf["loglik"]
        label = "负二项回归"
    else:
        beta, se, mu = fit["beta"], fit["se"], fit["mu"]
        ll = fit["loglik"]
        label = "Poisson 回归"

    z = np.divide(beta, se, out=np.full_like(beta, np.nan), where=se > 0)
    pv = 2 * st.norm.sf(np.abs(z))
    tab = pd.DataFrame({
        "变量": names, "β": beta, "SE": se, "IRR": np.exp(beta),
        "IRR 95%CI下限": np.exp(beta - 1.96 * se),
        "IRR 95%CI上限": np.exp(beta + 1.96 * se),
        "Z": z,
        "P值": [fmt_p(float(x)) + p_stars(float(x)) for x in pv],
    })

    # 过离散与零膨胀
    disp = fit["dispersion"]
    ybar, vbar = float(yv.mean()), float(yv.var(ddof=1))
    # Cameron–Trivedi 辅助回归
    z_ct = ((yv - fit["mu"]) ** 2 - yv) / np.clip(fit["mu"], 1e-9, None)
    Xct = np.column_stack([fit["mu"]])
    b_ct = np.linalg.pinv(Xct.T @ Xct) @ Xct.T @ z_ct
    resid = z_ct - Xct @ b_ct
    se_ct = np.sqrt(float(resid @ resid) / max(len(yv) - 1, 1)
                    * float(np.linalg.pinv(Xct.T @ Xct)[0, 0]))
    ct_p = fmt_p(float(2 * st.norm.sf(abs(b_ct[0] / (se_ct or 1e-9)))))

    bin_ = pd.DataFrame({
        "指标": ["均值", "方差", "方差/均值", "Pearson χ²/df", "Cameron–Trivedi α", "CT P值",
                "零计数比例(观察)", "零计数比例(Poisson期望)", "AIC", "对数似然"],
        "值": [round(ybar, 3), round(vbar, 3), round(vbar / max(ybar, 1e-9), 3),
               round(disp, 3), round(float(b_ct[0]), 3), ct_p,
               round(float((yv == 0).mean()), 3), round(float(np.exp(-fit["mu"]).mean()), 3),
               round(float(-2 * ll + 2 * X.shape[1]), 2), round(ll, 2)],
    })

    res = Result.create(label, run, n=int(len(yv)), family=fam,
                        mean_count=round(ybar, 3), overdispersion=round(disp, 3))
    res.add_table("coef", tab.round(4))
    res.add_table("diagnostics", bin_)
    if fam == "nb":
        res.add_metric("theta", float(nbf["theta"]))
        # Poisson 是 θ→∞ 的边界情形，检验统计量服从 0.5χ²(0)+0.5χ²(1) 的混合分布，
        # P 取 χ²(1) 的一半；直接报 χ²(1) 的 P 会偏保守，容易漏掉真实的过离散
        lr_nb = max(2.0 * (ll - fit["loglik"]), 0.0)
        p_nb = 0.5 * float(st.chi2.sf(lr_nb, 1))
        res.add_metric("lr_nb_vs_poisson", round(lr_nb, 3))
        res.add_metric("p_nb_vs_poisson", fmt_p(p_nb))
        res.add_text(
            f"Poisson vs 负二项似然比检验：LR χ²={lr_nb:.2f}，P={fmt_p(p_nb)}"
            f"（θ={float(nbf['theta']):.2f}）；P<0.05 说明过离散显著，正文应报负二项结果。")
    res.add_metric("aic", float(-2 * ll + 2 * X.shape[1]))
    res.add_metric("dispersion", float(disp))
    res.add_metric("ct_p", ct_p)
    if refs:
        res.add_metric("reference_levels", refs)

    if fam == "poisson" and disp > 1.5:
        res.warn(f"过离散明显（Pearson χ²/df={disp:.2f}），Poisson 标准误偏小；"
                 "建议改用 family=\"nb\" 或报告稳健标准误")
    if ybar > 0 and (yv == 0).mean() > np.exp(-ybar) * 2 and (yv == 0).mean() > 0.3:
        res.warn("零计数远多于 Poisson 期望，可能存在零膨胀（建议零膨胀模型或分层分析）")

    res.add_text(
        f"{label}：IRR>1 表示该因素使发生率升高。"
        f"Pearson χ²/df={disp:.2f}（>1.5 提示过离散），Cameron–Trivedi P={ct_p}。"
    )
    if offset:
        res.add_text(f"已用 {offset} 作暴露量（offset=log({offset})），IRR 解释为发生率之比。")

    if plot:
        # IRR 森林图：投稿时比"预测 vs 观察"更常用，且能一眼看出哪个暴露量最重要
        try:
            from .forest import forest_plot

            rows_f = []
            for j, nm in enumerate(names):
                if str(nm).startswith("(截距)") or j == 0:
                    continue
                rows_f.append({"label": str(nm), "est": float(np.exp(beta[j])),
                               "lo": float(np.exp(beta[j] - 1.96 * se[j])),
                               "hi": float(np.exp(beta[j] + 1.96 * se[j])),
                               "p": float(pv[j])})
            if rows_f:
                forest_plot(rows_f, unit="IRR", title=f"{label}：发生率比 IRR",
                            label="forest_irr", res=res, digits=3)
        except Exception as exc:                       # noqa: BLE001
            res.warn(f"IRR 森林图未生成：{type(exc).__name__}")

        plt = style()
        order = np.argsort(mu)
        bins = np.array_split(order, min(10, max(3, len(mu) // 30)))
        obs = [float(yv[b].mean()) for b in bins]
        exp_ = [float(mu[b].mean()) for b in bins]
        fig, ax = plt.subplots()
        lim = max(max(obs), max(exp_)) * 1.1
        ax.plot([0, lim], [0, lim], "--", color="grey", lw=1)
        ax.plot(exp_, obs, "o-", color="#2f54eb")
        ax.set_xlabel("预测均值")
        ax.set_ylabel("观察均值")
        ax.set_title("预测 vs 观察（十分位分组）")
        res.add_figure(fig, "predicted_vs_observed")
        plt.close(fig)

    res.save()
    return res
