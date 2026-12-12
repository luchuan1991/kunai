"""主成分分析（PCA）：降维、方差解释、载荷与得分。

和因子分析的分工
----------------
* **PCA（本模块）**：纯数学变换，把相关指标压成少数正交成分，用于降维、
  可视化与构造综合评分（如"代谢紊乱评分"）。不假设潜变量。
* **EFA/CFA（``kunai_std.stats.scale``）**：假设观测指标由潜变量驱动，用于
  量表/证候维度探索与验证。两处共用同一套 KMO 与 Bartlett 检验。

前提：KMO<0.6 或 Bartlett P>0.05 时变量间共同性不足，做降维没有意义。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, style
from ..core.result import Result
from ..core.validate import require_columns


def _prep(df: pd.DataFrame, vars: list[str], standardize: bool):
    X = df[vars].apply(pd.to_numeric, errors="coerce").dropna().to_numpy(float)
    if standardize:
        mu, sd = X.mean(axis=0), X.std(axis=0, ddof=1)
        sd[sd == 0] = 1.0
        X = (X - mu) / sd
    return X


def kmo_bartlett(X: np.ndarray) -> dict:
    """KMO 取样适切性与 Bartlett 球形检验。"""
    R = np.corrcoef(X, rowvar=False)
    p = R.shape[0]
    inv = np.linalg.pinv(R)
    d = np.sqrt(np.diag(inv))
    partial = -inv / np.outer(d, d)
    np.fill_diagonal(partial, 0)
    R0 = R.copy()
    np.fill_diagonal(R0, 0)
    kmo = float((R0 ** 2).sum() / ((R0 ** 2).sum() + (partial ** 2).sum()))
    n = len(X)
    sign, logdet = np.linalg.slogdet(R)
    chi2 = float(-(n - 1 - (2 * p + 5) / 6) * logdet) if sign > 0 else float("nan")
    dof = p * (p - 1) // 2
    return {"kmo": kmo, "bartlett_chi2": chi2, "bartlett_p": float(st.chi2.sf(chi2, dof)),
            "df": dof}


def pca_analysis(
    df: pd.DataFrame, vars: list[str], run: RunContext | None = None,
    n_components: int | None = None, standardize: bool = True, plot: bool = True,
) -> Result:
    """主成分分析：方差解释、载荷、得分与碎石图。"""
    require_columns(df, vars, "主成分分析")
    if len(vars) < 2:
        raise ValueError("至少需要 2 个变量")
    X = _prep(df, vars, standardize)
    if len(X) < 20:
        raise ValueError("有效样本不足 20 例")
    Xc = X - X.mean(axis=0)
    U, S, Vt = np.linalg.svd(Xc, full_matrices=False)
    eig = S ** 2 / max(len(X) - 1, 1)
    ratio = eig / eig.sum()
    cum = np.cumsum(ratio)
    kaiser = int((eig > 1).sum())

    rows = []
    for i in range(len(eig)):
        rows.append({"主成分": f"PC{i + 1}", "特征值": round(float(eig[i]), 4),
                     "方差解释率": round(float(ratio[i]), 4),
                     "累计解释率": round(float(cum[i]), 4),
                     "Kaiser保留": "是" if eig[i] > 1 else ""})
    var_tbl = pd.DataFrame(rows)

    k = int(n_components or max(kaiser, 2))
    k = min(k, len(vars))
    loadings = Vt[:k].T * np.sqrt(eig[:k])
    load_tbl = pd.DataFrame(loadings, index=vars,
                            columns=[f"PC{i + 1}" for i in range(k)])
    scores = Xc @ Vt[:k].T

    kb = kmo_bartlett(X)
    res = Result.create("主成分分析", run, n=int(len(X)), n_vars=len(vars),
                        n_components=k, kmo=round(kb["kmo"], 3))
    res.add_table("variance", var_tbl)
    res.add_table("loadings", load_tbl.round(3).reset_index(names="变量"))
    res.add_table("scores", pd.DataFrame(scores, columns=[f"PC{i + 1}" for i in range(k)]).round(3))
    res.add_metric("kmo", kb["kmo"])
    res.add_metric("bartlett_p", fmt_p(kb["bartlett_p"]))
    res.add_metric("variance_explained", float(cum[k - 1]))
    res.add_metric("kaiser_components", kaiser)
    if kb["kmo"] < 0.6:
        res.warn(f"KMO={kb['kmo']:.2f}<0.6，变量间共同性不足，PCA 结果不稳定")
    res.add_text(
        f"前 {k} 个主成分累计解释 {cum[k - 1]:.1%} 方差；"
        f"Kaiser 准则（特征值>1）保留 {kaiser} 个；KMO={kb['kmo']:.2f}。"
    )
    res.add_text("PCA 成分是线性组合，命名需结合载荷最大的变量，不能直接当作疾病机制。")

    if plot:
        plt = style()
        fig, ax = plt.subplots()
        ax.bar(range(1, len(eig) + 1), eig, color="#bfbfbf")
        ax.plot(range(1, len(eig) + 1), eig, "o-", color="#2f54eb")
        ax.axhline(1, ls="--", color="#eb2f96", lw=1, label="特征值=1")
        ax.set_xlabel("主成分")
        ax.set_ylabel("特征值")
        ax.set_title("碎石图")
        ax.legend(frameon=False)
        res.add_figure(fig, "scree")
        plt.close(fig)

        fig, ax = plt.subplots(figsize=(1.4 * k + 3, 0.4 * len(vars) + 2))
        im = ax.imshow(loadings, cmap="RdBu_r", aspect="auto", vmin=-1, vmax=1)
        ax.set_xticks(range(k), [f"PC{i + 1}" for i in range(k)])
        ax.set_yticks(range(len(vars)), vars, fontsize=9)
        for i in range(len(vars)):
            for j in range(k):
                ax.text(j, i, f"{loadings[i, j]:.2f}", ha="center", va="center", fontsize=7)
        ax.set_title("载荷矩阵")
        fig.colorbar(im, ax=ax, fraction=0.03)
        res.add_figure(fig, "loadings")
        plt.close(fig)

        if k >= 2:
            fig, ax = plt.subplots()
            ax.scatter(scores[:, 0], scores[:, 1], s=14, alpha=0.6, color="#2f54eb")
            ax.axhline(0, color="grey", lw=0.7)
            ax.axvline(0, color="grey", lw=0.7)
            ax.set_xlabel(f"PC1（{ratio[0]:.1%}）")
            ax.set_ylabel(f"PC2（{ratio[1]:.1%}）")
            ax.set_title("主成分得分图")
            res.add_figure(fig, "pca_scores")
            plt.close(fig)

    res.save()
    return res


def factor_analysis(
    df: pd.DataFrame, vars: list[str], run: RunContext | None = None,
    n_factors: int | None = None, method: str = "paf", rotate: str = "varimax",
    standardize: bool = True, plot: bool = True,
) -> Result:
    """探索性因子分析入口：委托 :func:`kunai_std.stats.scale.efa`，补 KMO 与得分。

    与量表模块共用同一实现，避免同一批条目在两处算出不同的载荷。
    """
    from .scale import efa as _efa

    require_columns(df, vars, "因子分析")
    X = _prep(df, vars, standardize)
    kb = kmo_bartlett(X)
    out = _efa(X, n_factors=n_factors, rotation=rotate)
    L = out["loadings"]
    k = out["n_factors"]
    comm = out["communalities"]
    var_pct = out["variance_pct"]

    load_tbl = pd.DataFrame(L, index=vars,
                            columns=[f"因子{i + 1}" for i in range(k)]).reset_index(names="变量")
    R = np.corrcoef(X, rowvar=False)
    W = np.linalg.pinv(R) @ L
    scores = (X - X.mean(axis=0)) @ W

    res = Result.create("因子分析", run, n=int(len(X)), n_vars=len(vars), n_factors=k,
                        method=method, rotation=rotate)
    res.add_table("loadings", load_tbl.round(3))
    res.add_table("communality", pd.DataFrame({
        "变量": vars, "共同度": np.round(comm, 3), "特殊方差": np.round(1 - comm, 3)}))
    res.add_table("variance", pd.DataFrame({
        "因子": [f"因子{i + 1}" for i in range(k)],
        "方差解释率": np.round(var_pct / 100, 4),
        "累计解释率": np.round(out["cumulative_pct"] / 100, 4),
    }))
    res.add_table("scores", pd.DataFrame(
        scores, columns=[f"因子{i + 1}" for i in range(k)]).round(3))
    res.add_metric("kmo", kb["kmo"])
    res.add_metric("bartlett_p", fmt_p(kb["bartlett_p"]))
    res.add_metric("variance_explained", float(out["cumulative_pct"][-1] / 100))
    res.add_metric("min_communality", float(np.min(comm)))
    if kb["kmo"] < 0.6:
        res.warn(f"KMO={kb['kmo']:.2f}<0.6，不适合做因子分析")
    if float(np.min(comm)) < 0.3:
        res.warn("有变量共同度<0.3，说明该变量与其它变量共同性低，考虑剔除")
    res.add_text(
        f"{k} 个因子累计解释 {out['cumulative_pct'][-1]:.1f}% 方差；"
        f"KMO={kb['kmo']:.2f}，Bartlett P={fmt_p(kb['bartlett_p'])}。"
    )
    res.add_text("因子命名看载荷≥0.4 的变量组合；交叉载荷变量需结合专业判断归属。")

    if plot:
        plt = style()
        fig, ax = plt.subplots()
        ev = out["eigenvalues"]
        ax.plot(range(1, len(ev) + 1), ev, "o-", color="#2f54eb")
        ax.axhline(1, ls="--", color="#eb2f96", lw=1)
        ax.set_xlabel("因子/成分序号")
        ax.set_ylabel("特征值")
        ax.set_title("碎石图")
        res.add_figure(fig, "scree")
        plt.close(fig)

        fig, ax = plt.subplots(figsize=(1.4 * k + 3, 0.4 * len(vars) + 2))
        im = ax.imshow(L, cmap="RdBu_r", aspect="auto", vmin=-1, vmax=1)
        ax.set_xticks(range(k), [f"F{i + 1}" for i in range(k)])
        ax.set_yticks(range(len(vars)), vars, fontsize=9)
        for i in range(len(vars)):
            for j in range(k):
                ax.text(j, i, f"{L[i, j]:.2f}", ha="center", va="center", fontsize=7)
        ax.set_title(f"旋转后因子载荷（{rotate}）")
        fig.colorbar(im, ax=ax, fraction=0.03)
        res.add_figure(fig, "loadings")
        plt.close(fig)

    res.save()
    return res
