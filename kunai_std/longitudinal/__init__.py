"""纵向数据：线性混合模型、聚类稳健 GEE、轨迹分组、中断时间序列。

临床场景
--------
同一个病人测 5 次，5 个点不是独立样本。直接做 t 检验会**低估标准误、放大假阳性**——
这是回顾性研究里最常见的统计错误之一。本模块给四种正确做法：

| 方法 | 适用 | 输出 |
|------|------|------|
| 线性混合模型（LMM） | 连续结局、重复测量、个体随机截距/斜率 | 固定效应 β + 随机效应方差 |
| GEE（聚类稳健） | 只关心总体平均效应，不想指定随机结构 | β + 稳健 SE（按个体聚类） |
| 轨迹分组 | 找" responders / non-responders" 亚组 | 每例截距+斜率 → k 类轨迹 |
| 中断时间序列（ITS） | 政策/流程干预前后，单组 | 水平变化 + 斜率变化 |

只依赖 numpy/scipy；不引入 statsmodels。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.result import Result


def _design(df: pd.DataFrame, cols: list[str]) -> np.ndarray:
    """构造带截距的数值设计矩阵（分类列自动哑变量，参考水平取排序首个）。"""
    parts = [np.ones((len(df), 1))]
    for c in cols:
        s = df[c]
        if pd.api.types.is_numeric_dtype(s):
            parts.append(pd.to_numeric(s, errors="coerce").to_numpy(float).reshape(-1, 1))
        else:
            levels = sorted(s.astype("string").dropna().unique().tolist())
            for lv in levels[1:]:
                parts.append((s.astype("string") == lv).to_numpy(float).reshape(-1, 1))
    return np.hstack(parts)


def gee_robust(
    df: pd.DataFrame, y: str, subject: str, covariates: list[str],
    cluster: bool = True,
) -> dict:
    """总体平均模型 + 聚类稳健标准误（working independence GEE 的等价实现）。

    与 ``statsmodels GEE(cov_struct=Independence())`` 的 point estimate 相同，
    SE 用夹心估计；小样本用 G/(G−1) 修正。
    """
    data = df[[y, subject, *covariates]].dropna()
    Y = pd.to_numeric(data[y], errors="coerce").to_numpy(float)
    X = _design(data, covariates)
    beta = np.linalg.pinv(X.T @ X) @ X.T @ Y
    resid = Y - X @ beta

    if cluster:
        groups = data[subject].to_numpy()
        meat = np.zeros((X.shape[1], X.shape[1]))
        uniq = np.unique(groups)
        for g in uniq:
            m = groups == g
            s = X[m].T @ resid[m]
            meat += np.outer(s, s)
        G = len(uniq)
        bread = np.linalg.pinv(X.T @ X)
        cov = bread @ meat @ bread * (G / max(G - 1, 1))
    else:
        sigma2 = float(resid @ resid) / max(len(Y) - X.shape[1], 1)
        cov = np.linalg.pinv(X.T @ X) * sigma2

    se = np.sqrt(np.maximum(np.diag(cov), 0))
    return {"beta": beta, "se": se, "cov": cov,
            "names": ["(截距)", *covariates], "n": len(Y),
            "n_clusters": int(data[subject].nunique()), "cluster_robust": cluster}


def lmm(
    df: pd.DataFrame, y: str, time: str, subject: str,
    covariates: list[str] | None = None, random_slope: bool = True,
    max_iter: int = 200, tol: float = 1e-6,
) -> dict:
    """线性混合模型（EM 估计随机截距/斜率）。

    模型：``y_ij = X_ij β + Z_ij u_i + e_ij``，``u_i ~ N(0, G)``，``e ~ N(0, σ²I)``。
    ``Z`` 为 ``[1, t]``（``random_slope=True``）或 ``[1]``。

    说明：EM 收敛稳定但比 Newton 慢；纵向数据常见规模（数百人 × 数次）足够。
    """
    cols = [y, time, subject, *(covariates or [])]
    data = df[cols].dropna()
    Y = pd.to_numeric(data[y], errors="coerce").to_numpy(float)
    t = pd.to_numeric(data[time], errors="coerce").to_numpy(float)
    X = _design(data, [time, *(covariates or [])])
    groups = data[subject].to_numpy()
    uniq = np.unique(groups)
    idx = [np.where(groups == g)[0] for g in uniq]

    q = 2 if random_slope else 1
    G = np.eye(q) * float(np.var(Y)) * 0.5
    sigma2 = float(np.var(Y)) * 0.5
    beta = np.linalg.pinv(X.T @ X) @ X.T @ Y

    def zmat(rows: np.ndarray) -> np.ndarray:
        if random_slope:
            return np.column_stack([np.ones(len(rows)), t[rows] - t.mean()])
        return np.ones((len(rows), 1))

    for _ in range(max_iter):
        # E 步：逐个体 GLS 估 BLUP
        A = np.zeros((X.shape[1], X.shape[1]))
        b = np.zeros(X.shape[1])
        guu = np.zeros((q, q))
        ssr = 0.0
        for rows in idx:
            Z = zmat(rows)
            V = sigma2 * np.eye(len(rows)) + Z @ G @ Z.T
            Vinv = np.linalg.pinv(V)
            Xi, Yi = X[rows], Y[rows]
            A += Xi.T @ Vinv @ Xi
            b += Xi.T @ Vinv @ Yi
            r = Yi - Xi @ beta
            u = G @ (Z.T @ Vinv @ r)
            guu += np.outer(u, u) + (G - G @ Z.T @ Vinv @ Z @ G)
            resid = r - Z @ u
            ssr += float(resid @ resid)
        beta_new = np.linalg.pinv(A) @ b

        # M 步：更新方差成分
        G = guu / len(idx)
        G = (G + G.T) / 2
        df_resid = max(len(Y) - len(idx) * q, 1)
        sigma2 = max(ssr / df_resid, 1e-9)

        delta = np.max(np.abs(beta_new - beta))
        beta = beta_new
        if delta < tol:
            break

    se = np.sqrt(np.maximum(np.diag(np.linalg.pinv(A)), 0))
    return {
        "beta": beta, "se": se, "names": ["(截距)", time, *(covariates or [])],
        "G": G, "sigma2": float(sigma2), "n": len(Y), "n_subjects": len(idx),
        "iterations": _ + 1,
    }


def trajectory_kmeans(
    df: pd.DataFrame, y: str, time: str, subject: str, k: int = 2, seed: int = 42
) -> dict:
    """按个体的（截距, 斜率）做 k-means，得到轨迹亚组。"""
    data = df[[y, time, subject]].dropna()
    feats, ids = [], []
    for sid, sub in data.groupby(subject):
        if len(sub) < 2:
            continue
        tt = pd.to_numeric(sub[time], errors="coerce").to_numpy(float)
        yy = pd.to_numeric(sub[y], errors="coerce").to_numpy(float)
        A = np.column_stack([np.ones(len(tt)), tt])
        coef = np.linalg.pinv(A.T @ A) @ A.T @ yy
        feats.append(coef)
        ids.append(sid)
    F = np.asarray(feats, dtype=float)
    if len(F) < k:
        raise ValueError(f"有效个体仅 {len(F)} 个，不足以分 {k} 类")
    Z = (F - F.mean(axis=0)) / np.where(F.std(axis=0) == 0, 1, F.std(axis=0))

    rng = np.random.default_rng(seed)
    centers = Z[rng.choice(len(Z), k, replace=False)]
    labels = np.zeros(len(Z), dtype=int)
    for _ in range(100):
        new = np.argmin(((Z[:, None, :] - centers[None]) ** 2).sum(axis=2), axis=1)
        if np.array_equal(new, labels):
            break
        labels = new
        for j in range(k):
            if (labels == j).any():
                centers[j] = Z[labels == j].mean(axis=0)

    out = pd.DataFrame({"subject": ids, "intercept": F[:, 0], "slope": F[:, 1],
                        "group": [f"轨迹{j+1}" for j in labels]})
    summary = out.groupby("group").agg(n=("subject", "size"),
                                       intercept=("intercept", "mean"),
                                       slope=("slope", "mean")).reset_index()
    return {"assignments": out, "summary": summary, "k": k}


def its(df: pd.DataFrame, y: str, time: str, intervention_time: float,
        covariates: list[str] | None = None) -> dict:
    """中断时间序列（分段回归）：``y = b0 + b1·t + b2·post + b3·t_after``。

    ``b2`` = 干预后水平变化，``b3`` = 斜率变化（两者相加才是干预后的总趋势）。
    """
    data = df[[y, time, *(covariates or [])]].dropna()
    tt = pd.to_numeric(data[time], errors="coerce").to_numpy(float)
    Y = pd.to_numeric(data[y], errors="coerce").to_numpy(float)
    post = (tt >= intervention_time).astype(float)
    t_after = np.where(post > 0, tt - intervention_time, 0.0)
    X = np.column_stack([np.ones(len(tt)), tt, post, t_after,
                         *[pd.to_numeric(data[c], errors="coerce").to_numpy(float)
                           for c in (covariates or [])]])
    beta = np.linalg.pinv(X.T @ X) @ X.T @ Y
    resid = Y - X @ beta
    sigma2 = float(resid @ resid) / max(len(Y) - X.shape[1], 1)
    cov = np.linalg.pinv(X.T @ X) * sigma2
    se = np.sqrt(np.maximum(np.diag(cov), 0))
    return {"level_change": float(beta[2]), "level_se": float(se[2]),
            "slope_change": float(beta[3]), "slope_se": float(se[3]),
            "pre_slope": float(beta[1]), "post_slope": float(beta[1] + beta[3]),
            "n": len(Y)}


def longitudinal_report(
    kind: str, df: pd.DataFrame, run: RunContext | None = None, **kwargs
) -> Result:
    """统一入口：``kind`` ∈ {lmm, gee, trajectory, its}。"""
    if kind == "lmm":
        out = lmm(df, **kwargs)
        table = pd.DataFrame({"变量": out["names"], "β": out["beta"], "SE": out["se"]})
        table["z"] = table["β"] / table["SE"].replace(0, np.nan)
        table["P"] = [f"{2*st.norm.sf(abs(z)):.3g}" if z == z else "-" for z in table["z"]]
        res = Result.create("线性混合模型", run, n=out["n"], subjects=out["n_subjects"])
        res.add_table("fixed_effects", table.round(4))
        res.add_metric("random_var", np.round(out["G"], 4).tolist())
        res.add_metric("residual_var", round(out["sigma2"], 4))
        res.add_text(
            f"{out['n_subjects']} 例、{out['n']} 次观测；随机效应方差 {np.round(out['G'],3).tolist()}，"
            f"残差方差 {out['sigma2']:.3f}。"
        )
    elif kind == "gee":
        out = gee_robust(df, **kwargs)
        table = pd.DataFrame({"变量": out["names"], "β": out["beta"], "稳健SE": out["se"]})
        table["P"] = [f"{2*st.norm.sf(abs(b/s)):.3g}" if s > 0 else "-"
                      for b, s in zip(out["beta"], out["se"])]
        res = Result.create("GEE 总体平均模型", run, n=out["n"], clusters=out["n_clusters"])
        res.add_table("coefficients", table.round(4))
        res.add_text(f"按个体聚类（{out['n_clusters']} 簇）的稳健标准误，"
                     "适用于重复测量/中心内相关的数据。")
    elif kind == "trajectory":
        out = trajectory_kmeans(df, **kwargs)
        res = Result.create("轨迹分组", run, k=out["k"], n=len(out["assignments"]))
        res.add_table("summary", out["summary"].round(3))
        res.add_table("assignments", out["assignments"].round(3))
        res.add_text("按个体截距与斜率聚类；分组数 k 需结合临床可解释性确定，"
                     "不要只看 BIC。")
    elif kind == "its":
        out = its(df, **kwargs)
        res = Result.create("中断时间序列", run, n=out["n"])
        res.add_table("its", pd.DataFrame([{
            "指标": "水平变化", "估计": round(out["level_change"], 4), "SE": round(out["level_se"], 4),
        }, {
            "指标": "斜率变化", "估计": round(out["slope_change"], 4), "SE": round(out["slope_se"], 4),
        }, {
            "指标": "干预前斜率", "估计": round(out["pre_slope"], 4), "SE": None,
        }, {
            "指标": "干预后斜率", "估计": round(out["post_slope"], 4), "SE": None,
        }]))
        res.add_text(f"干预后水平变化 {out['level_change']:.3f}，斜率变化 {out['slope_change']:.3f}。")
    else:
        raise ValueError(f"未知纵向方法 {kind}（lmm/gee/trajectory/its）")
    res.save()
    return res
