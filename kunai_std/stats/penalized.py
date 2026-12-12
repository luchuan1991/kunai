"""惩罚回归：岭回归、LASSO、弹性网（线性 / Logistic / Cox 三种损失）。

为什么需要它
------------
临床预测模型最常见的翻车方式：几十个变量、几百例样本，直接全进多因素回归，
结果 β 爆炸、OR 荒谬、外部验证一塌糊涂。惩罚回归用 ``λ`` 把系数往 0 压：

* ``alpha=0``：**岭回归**，系数收缩但不为 0，适合共线性强的变量群（如一组实验室指标）
* ``alpha=1``：**LASSO**，部分系数压到恰好 0，等价于自动变量筛选
* ``0<alpha<1``：**弹性网**，兼顾"成组入选"与"稀疏"

``λ`` 不手调：用 K 折交叉验证选 ``lambda.min``（预测最优）与 ``lambda.1se``
（一倍标准误内最简模型，外部验证更稳，常作为论文主模型）。

实现说明
--------
不依赖 glmnet/sklearn，用**近端梯度（proximal gradient）+ 回溯线搜索**求解，
三种损失共用一套优化器：

* 线性：``0.5·mean((y−Xβ)²)``
* Logistic：``mean(log(1+e^η) − yη)``
* Cox：Breslow 偏似然（与 :mod:`kunai_std.stats.survival` 同口径）

自变量统一标准化后再惩罚（否则量纲大的变量被惩罚得更轻），截距不惩罚，
输出时系数已还原到原始量纲，可直接写进论文表格。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns
from .linear import design_matrix


def _soft(x: np.ndarray, t: float) -> np.ndarray:
    """软阈值算子：LASSO 的 prox 映射。"""
    return np.sign(x) * np.maximum(np.abs(x) - t, 0.0)


def _cox_nll_grad(eta: np.ndarray, time: np.ndarray, event: np.ndarray) -> tuple[float, np.ndarray]:
    """Breslow 偏似然的负值与关于 η 的梯度（按事件数归一）。"""
    nll, grad = 0.0, np.zeros(len(eta))
    e = eta - eta.max()
    w_all = np.exp(e)
    events = np.unique(time[event == 1])
    for ut in events:
        risk = time >= ut
        w = w_all[risk]
        s0 = w.sum()
        idx = np.where((time == ut) & (event == 1))[0]
        d = len(idx)
        nll += float(d * np.log(max(s0, 1e-12)) - e[idx].sum())
        grad[idx] += 1.0
        grad[risk] -= d * w / max(s0, 1e-12)
    m = max(int(event.sum()), 1)
    return nll / m, grad / m


class _Problem:
    """把三种损失统一成 (nll, grad_beta, grad_intercept) 接口。"""

    def __init__(self, X, y, family, time=None, event=None):
        self.X = X
        self.y = y
        self.family = family
        self.time = time
        self.event = event

    def loss_grad(self, b0: float, beta: np.ndarray):
        eta = b0 + self.X @ beta
        if self.family == "gaussian":
            r = self.y - eta
            return 0.5 * float(np.mean(r ** 2)), -(self.X.T @ r) / len(r), -float(r.mean())
        if self.family == "binomial":
            nll = float(np.mean(np.logaddexp(0.0, eta) - self.y * eta))
            p = 1 / (1 + np.exp(-eta))
            g = (self.X.T @ (p - self.y)) / len(p)
            return nll, g, float((p - self.y).mean())
        nll, g_eta = _cox_nll_grad(eta, self.time, self.event)
        return nll, self.X.T @ g_eta, 0.0


def _lipschitz(X: np.ndarray, family: str) -> float:
    """平滑部分的 Lipschitz 常数上界（回溯线搜索会再修正）。"""
    lam_max = float(np.linalg.eigvalsh(X.T @ X / max(len(X), 1)).max())
    if family == "binomial":
        return 0.25 * lam_max
    return max(lam_max, 1e-6)


def _fit_one(prob: _Problem, lam: float, alpha: float, beta0, b00, L0, max_iter=400, tol=1e-7):
    """固定 λ 的近端梯度求解（弹性网）。"""
    beta = beta0.copy()
    b0 = b00
    L = max(L0, 1e-6)
    f_old = None
    for _ in range(max_iter):
        f, g, g0 = prob.loss_grad(b0, beta)
        # 回溯：确保二次上界成立
        for _back in range(30):
            z = beta - g / L
            cand = _soft(z, lam * alpha / L) / (1 + lam * (1 - alpha) / L)
            cand0 = b0 - g0 / L
            f_c = prob.loss_grad(cand0, cand)[0]
            diff = cand - beta
            if f_c <= f + g @ diff + 0.5 * L * float(diff @ diff) + 1e-12:
                break
            L *= 2
        beta, b0 = cand, cand0
        if f_old is not None and abs(f_c - f_old) < tol * max(1.0, abs(f_old)):
            break
        f_old = f_c
    return beta, b0, prob.loss_grad(b0, beta)[0], L


def _lambda_path(prob: _Problem, alpha: float, n_lambda: int, lam_min_ratio: float):
    """由 λ_max（全部系数为 0 的最小 λ）向下生成等比路径。"""
    f, g, _ = prob.loss_grad(0.0, np.zeros(prob.X.shape[1]))
    lam_max = float(np.max(np.abs(g)) / max(alpha, 1e-3))
    lam_max = max(lam_max, 1e-4)
    return np.geomspace(lam_max, max(lam_max * lam_min_ratio, 1e-6), n_lambda)


def penalized_regression(
    df: pd.DataFrame,
    y: str,
    xs: list[str],
    run: RunContext | None = None,
    family: str = "binomial",
    alpha: float = 1.0,
    time: str | None = None,
    event: str | None = None,
    categorical: list[str] | None = None,
    cv: int = 5,
    n_lambda: int = 40,
    lam_min_ratio: float = 1e-3,
    seed: int = 42,
    plot: bool = True,
    engine: str = "auto",
) -> Result:
    """惩罚回归（岭 / LASSO / 弹性网）一站式。

    参数
    ----
    family
        ``binomial``（二分类结局）、``gaussian``（连续结局）、``cox``（生存结局）。
    alpha
        0=岭回归，1=LASSO，中间为弹性网。
    time / event
        ``family="cox"`` 时必填。
    cv
        交叉验证折数；``0`` 表示不做 CV，只给路径（此时用第 1 个 λ）。
    """
    if family not in {"binomial", "gaussian", "cox"}:
        raise ValueError("family 只能是 binomial / gaussian / cox")
    need = [y, *xs] + ([time, event] if family == "cox" else [])
    cols = list(dict.fromkeys([c for c in need if c]))
    require_columns(df, cols, "惩罚回归")
    data = df[cols].dropna().copy()
    if family == "binomial":
        data[y] = coerce_binary(data[y], y).astype(float)
        if data[y].nunique() < 2:
            raise ValueError("结局只有一个水平")
    elif family == "gaussian":
        data[y] = pd.to_numeric(data[y], errors="coerce")
        data = data[np.isfinite(data[y])]
    else:
        data[event] = coerce_binary(data[event], event).astype(int)
        data[time] = pd.to_numeric(data[time], errors="coerce")
        data = data[np.isfinite(data[time]) & (data[time] >= 0)]

    X_raw, names, refs = design_matrix(data, xs, categorical)
    X_raw = X_raw[:, 1:]          # 惩罚回归自己管截距
    names = names[1:]
    if X_raw.shape[1] == 0:
        raise ValueError("没有可用自变量")

    mu = X_raw.mean(axis=0)
    sd = X_raw.std(axis=0, ddof=0)
    sd[sd == 0] = 1.0
    X = (X_raw - mu) / sd

    yv = data[y].to_numpy(dtype=float) if family != "cox" else np.zeros(len(data))
    tvec = data[time].to_numpy(dtype=float) if family == "cox" else None
    evec = data[event].to_numpy(dtype=int) if family == "cox" else None

    # ---- 引擎选择：R 的 glmnet 是书中口径，优先；无 R 回退 Python ----
    from .r_backend import resolve_engine

    need = ("glmnet", "survival") if family == "cox" else ("glmnet",)
    eng, detail = resolve_engine(engine, need)
    if eng == "r":
        from .r_backend import r_glmnet

        rr = r_glmnet(pd.DataFrame(X_raw, columns=names), yv, family, alpha, cv,
                      tvec, evec, seed)
        coef = rr["coef"]
        lam_row = rr["lambda"].iloc[0]
        nz_min = coef["系数(lambda.min)"].abs() > 1e-8
        nz_1se = coef["系数(lambda.1se)"].abs() > 1e-8
        coef["lambda.min 入选"] = np.where(nz_min, "是", "")
        coef["lambda.1se 入选"] = np.where(nz_1se, "是", "")
        selected = coef.loc[nz_min, "变量"].tolist()
        res = Result.create("惩罚回归", run, n=int(len(data)), family=family,
                            alpha=float(alpha), n_predictors=int(X.shape[1]), cv=int(cv),
                            engine="r:glmnet")
        res.add_table("coef", coef.round(5))
        res.add_table("cv", rr["cv"].round(5))
        res.add_metric("lambda_min", float(lam_row["lambda_min"]))
        res.add_metric("lambda_1se", float(lam_row["lambda_1se"]))
        res.add_metric("n_selected_lambda_min", int(nz_min.sum()))
        res.add_metric("n_selected_lambda_1se", int(nz_1se.sum()))
        res.add_metric("selected", selected[:30])
        res.add_metric("engine", "r:glmnet")
        res.add_metric("engine_detail", detail)
        name_cn = {"binomial": "Logistic", "gaussian": "线性", "cox": "Cox"}[family]
        res.add_text(
            f"glmnet（{name_cn}，alpha={alpha}）：lambda.min={lam_row['lambda_min']:.4g} "
            f"入选 {int(nz_min.sum())} 个；lambda.1se 入选 {int(nz_1se.sum())} 个。"
        )
        res.add_text("R 分支由 glmnet::cv.glmnet 计算；Python 分支为等价近端梯度实现。")
        if plot:
            plt = style()
            fig, ax = plt.subplots()
            cvdf = rr["cv"]
            ax.errorbar(np.log(cvdf["lambda"]), cvdf["cvm"], yerr=cvdf["cvsd"], fmt="o-",
                        ms=3, color="#2f54eb", ecolor="lightgrey", capsize=2)
            ax.axvline(np.log(lam_row["lambda_min"]), ls="--", color="#eb2f96",
                       label="lambda.min")
            ax.axvline(np.log(lam_row["lambda_1se"]), ls=":", color="#52c41a",
                       label="lambda.1se")
            ax.set_xlabel("log(λ)")
            ax.set_ylabel("交叉验证偏差")
            ax.set_title(f"{cv} 折交叉验证（glmnet）")
            ax.legend(frameon=False)
            res.add_figure(fig, "cv_curve")
            plt.close(fig)
        res.save()
        return res

    prob = _Problem(X, yv, family, tvec, evec)
    betas = np.zeros(X.shape[1])
    b0 = float(np.log(yv.mean() / (1 - yv.mean()))) if family == "binomial" else (
        float(yv.mean()) if family == "gaussian" else 0.0
    )
    L0 = _lipschitz(X, family)
    lambdas = _lambda_path(prob, alpha, n_lambda, lam_min_ratio)

    # ---- 路径（warm start）----
    path_beta, path_b0, path_loss = [], [], []
    for lam in lambdas:
        betas, b0, loss, L0 = _fit_one(prob, lam, alpha, betas, b0, L0)
        path_beta.append(betas.copy())
        path_b0.append(b0)
        path_loss.append(loss)
    path_beta = np.array(path_beta)
    path_b0 = np.array(path_b0)

    # ---- 交叉验证 ----
    rng = np.random.default_rng(seed)
    n = len(X)
    if cv and cv >= 2:
        fold = rng.permutation(np.arange(n) % cv)
        cv_loss = np.full((cv, len(lambdas)), np.nan)
        for f in range(cv):
            tr, te = fold != f, fold == f
            p_tr = _Problem(X[tr], yv[tr], family,
                            tvec[tr] if tvec is not None else None,
                            evec[tr] if evec is not None else None)
            b = np.zeros(X.shape[1])
            i0 = float(np.log(yv[tr].mean() / (1 - yv[tr].mean()))) if family == "binomial" else (
                float(yv[tr].mean()) if family == "gaussian" else 0.0
            )
            Lf = _lipschitz(X[tr], family)
            for k, lam in enumerate(lambdas):
                b, i0, _, Lf = _fit_one(p_tr, lam, alpha, b, i0, Lf, max_iter=250)
                p_te = _Problem(X[te], yv[te], family,
                                tvec[te] if tvec is not None else None,
                                evec[te] if evec is not None else None)
                cv_loss[f, k] = p_te.loss_grad(i0, b)[0]
        mean_loss = np.nanmean(cv_loss, axis=0)
        se_loss = np.nanstd(cv_loss, axis=0, ddof=1) / np.sqrt(cv)
        k_min = int(np.nanargmin(mean_loss))
        thresh = mean_loss[k_min] + se_loss[k_min]
        k_1se = int(np.max(np.where(mean_loss <= thresh)[0]))
    else:
        cv_loss = np.empty((0, len(lambdas)))
        mean_loss = np.array(path_loss)
        se_loss = np.zeros_like(mean_loss)
        k_min = k_1se = 0

    lam_min, lam_1se = float(lambdas[k_min]), float(lambdas[k_1se])
    coef_orig = path_beta / sd          # 还原到原始量纲
    coef_min, coef_1se = coef_orig[k_min], coef_orig[k_1se]
    # 入选判定用标准化系数（原始量纲下小系数会被 sd 放大，造成误判）
    nz_min = np.abs(path_beta[k_min]) > 1e-4
    nz_1se = np.abs(path_beta[k_1se]) > 1e-4

    coef_tbl = pd.DataFrame({
        "变量": names,
        "系数(lambda.min)": coef_min,
        "系数(lambda.1se)": coef_1se,
        "lambda.min 入选": np.where(nz_min, "是", ""),
        "lambda.1se 入选": np.where(nz_1se, "是", ""),
    })
    path_tbl = pd.DataFrame(path_beta, columns=names)
    path_tbl.insert(0, "lambda", lambdas)
    path_tbl.insert(1, "非零系数", (np.abs(path_beta) > 1e-4).sum(axis=1))
    path_tbl.insert(2, "训练损失", path_loss)
    cv_tbl = pd.DataFrame({"lambda": lambdas, "CV损失均值": mean_loss, "CV损失SE": se_loss})
    if len(cv_loss):
        cv_tbl["折数"] = cv

    selected = [nm for nm, keep in zip(names, nz_min, strict=False) if keep]
    res = Result.create("惩罚回归", run, n=int(n), family=family, alpha=float(alpha),
                        n_predictors=int(X.shape[1]), cv=int(cv))
    res.add_table("coef", coef_tbl.round(5))
    res.add_table("path", path_tbl.round(5))
    res.add_table("cv", cv_tbl.round(5))
    res.add_metric("lambda_min", lam_min)
    res.add_metric("lambda_1se", lam_1se)
    res.add_metric("n_selected_lambda_min", len(selected))
    res.add_metric("n_selected_lambda_1se", int(nz_1se.sum()))
    res.add_metric("selected", selected[:30])
    res.add_metric("cv_loss_min", float(mean_loss[k_min]))
    res.add_metric("engine", "python")
    res.add_metric("engine_detail", detail)
    if refs:
        res.add_metric("reference_levels", refs)

    if len(selected) == 0:
        res.warn("lambda.min 下没有变量入选，检查 λ 路径或结局与变量的关系")
    if family == "cox" and int(evec.sum()) < 10 * X.shape[1]:
        res.warn(f"事件数 {int(evec.sum())} 少于变量数×10，惩罚回归虽可降维，但仍建议外部验证")

    name_cn = {"binomial": "Logistic", "gaussian": "线性", "cox": "Cox"}[family]
    res.add_text(
        f"{name_cn} + {'岭' if alpha == 0 else 'LASSO' if alpha == 1 else '弹性网'}"
        f"（alpha={alpha}）：lambda.min={lam_min:.4g} 入选 {len(selected)} 个变量；"
        f"lambda.1se={lam_1se:.4g} 入选 {int(nz_1se.sum())} 个。"
    )
    res.add_text("论文报告建议：主模型用 lambda.1se（更保守），并在附录给出 lambda.min 的敏感性分析。")

    if plot:
        plt = style()
        fig, ax = plt.subplots()
        for j in range(path_beta.shape[1]):
            ax.plot(np.log(lambdas), path_beta[:, j], lw=1.1)
        ax.axvline(np.log(lam_min), ls="--", color="grey", lw=1)
        ax.set_xlabel("log(λ)")
        ax.set_ylabel("标准化系数")
        ax.set_title("系数路径")
        res.add_figure(fig, "coef_path")
        plt.close(fig)

        if len(cv_loss):
            fig, ax = plt.subplots()
            ax.errorbar(np.log(lambdas), mean_loss, yerr=se_loss, fmt="o-", ms=3,
                        color="#2f54eb", ecolor="lightgrey", capsize=2)
            ax.axvline(np.log(lam_min), ls="--", color="#eb2f96", label="lambda.min")
            ax.axvline(np.log(lam_1se), ls=":", color="#52c41a", label="lambda.1se")
            ax.set_xlabel("log(λ)")
            ax.set_ylabel("交叉验证损失")
            ax.set_title(f"{cv} 折交叉验证")
            ax.legend(frameon=False)
            res.add_figure(fig, "cv_curve")
            plt.close(fig)

    res.save()
    return res
