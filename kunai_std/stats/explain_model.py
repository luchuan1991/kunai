"""模型解释：Cox / Logistic 的 SHAP 贡献（线性模型精确解）。

为什么不用 shap 包
------------------
``shap`` 依赖 numba/llvmlite，内网和医院服务器经常装不上。而临床预测模型绝大多数是
**线性可加**的（Cox 的线性预测值、Logistic 的 logit），这类模型的 Shapley 值有闭式解：

    φ_ij = β_j · (x_ij − E[x_j])

它满足三条性质（效率性、对称性、可加性），与 shap 包算出的数值**完全一致**，
不需要采样、没有近似误差。所以这里直接算，省掉一个重依赖。

对哑变量怎么算
--------------
设计矩阵里 "性别=男"、"分期=II" 各占一列，SHAP 本来会按列给。但临床读者要看的是
"性别"这个变量的贡献，所以本模块默认把同一原始变量的哑变量**按行求和**合并，
同时保留逐列明细（``per_dummy``）供核查。

读图要点
--------
* **base value** 是训练集平均线性预测值（Cox 的 lp，Logistic 的 logit）；
* 某个样本的 ``base + Σφ`` 正好等于该样本的 lp，可直接换算成 HR / 概率；
* 蜂群图的横轴是贡献方向与大小，颜色是特征值高低——能一眼看出"高值推高风险"；
* SHAP 是**关联**不是因果：它解释模型怎么用变量，不说明干预变量会怎样。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result


def _group_of(name: str, refs: dict) -> str:
    """把 "性别=男" 归到 "性别"；数值变量原样返回。"""
    for var in refs or {}:
        if name.startswith(f"{var}="):
            return var
    return name


def shap_linear(
    beta: np.ndarray,
    X: np.ndarray,
    names: list[str],
    refs: dict | None = None,
    base: float | None = None,
    group: bool = True,
    intercept: float = 0.0,
) -> dict:
    """线性模型的精确 SHAP 值。

    参数
    ----
    ``beta`` / ``X`` / ``names``
        系数与设计矩阵（**不含截距列**），列名与系数一一对应。
    ``refs``
        分类变量的参考水平说明（``design_matrix`` 的第三个返回值），用于把
        "性别=男" 归并到 "性别"。
    ``base``
        基线值，缺省取 ``intercept + E[X] @ beta``，即训练集平均线性预测值。
    ``intercept``
        截距。**线性 SHAP 的可加性是 base + Σφ = 线性预测子**，若这里漏了截距，
        整张表的"合计"列会整体偏移一个常量（logistic 下概率换算随之出错）。
        设计矩阵通常不含截距列，所以必须由调用方显式传进来。
    ``group``
        是否合并哑变量（默认 True）。

    返回
    ----
    ``values``：样本 × 变量的贡献表；``per_dummy``：不合并的明细；
    ``base_value``：基线；``feature_values``：用于蜂群图着色的特征值。
    """
    beta = np.asarray(beta, dtype=float).reshape(-1)
    X = np.asarray(X, dtype=float)
    if X.shape[1] != beta.size:
        raise ValueError(f"设计矩阵 {X.shape[1]} 列与系数 {beta.size} 个不一致")
    means = X.mean(axis=0)
    phi = (X - means) * beta            # φ_ij = β_j (x_ij − E[x_j])
    b = float(intercept + means @ beta) if base is None else float(base)

    per_dummy = pd.DataFrame(phi, columns=names)
    if not group:
        return {"values": per_dummy, "per_dummy": per_dummy, "base_value": b,
                "feature_values": pd.DataFrame(X, columns=names), "names": list(names)}

    groups: list[str] = []
    for nm in names:
        g = _group_of(nm, refs or {})
        if g not in groups:
            groups.append(g)
    agg = pd.DataFrame({g: phi[:, [i for i, nm in enumerate(names)
                                   if _group_of(nm, refs or {}) == g]].sum(axis=1)
                        for g in groups})
    # 特征值用于着色：分类变量取"是否非参考水平"的 0/1，数值变量直接取原值
    fv = pd.DataFrame(index=range(X.shape[0]))
    for g in groups:
        cols = [i for i, nm in enumerate(names) if _group_of(nm, refs or {}) == g]
        if g in (refs or {}):
            fv[g] = (X[:, cols] @ np.arange(1, len(cols) + 1)) if cols else 0.0
        else:
            fv[g] = X[:, cols[0]] if cols else 0.0
    return {"values": agg, "per_dummy": per_dummy, "base_value": b,
            "feature_values": fv, "names": groups}


def _direction(vals, feats) -> str:
    """变量取值越高，SHAP 贡献是同向还是反向。

    不能用「平均 SHAP 的符号」：线性模型的 SHAP 是 beta_j·(x_ij − mean(x_j))，
    按定义均值≈0，符号只是数值噪声——曾出现「年龄 β=+0.046 却标降低风险」。
    正确做法是看 SHAP 与特征值的协方差（分类哑变量即"该水平 vs 参照"的差值）。
    """
    v = pd.to_numeric(pd.Series(vals), errors="coerce").to_numpy(float)
    f = pd.to_numeric(pd.Series(feats), errors="coerce").to_numpy(float)
    ok = np.isfinite(v) & np.isfinite(f)
    if ok.sum() < 3:
        return "—"
    v, f = v[ok], f[ok]
    if np.nanstd(f) < 1e-12 or np.nanstd(v) < 1e-12:
        return "—"
    cov = float(np.mean((f - f.mean()) * (v - v.mean())))
    if abs(cov) < 1e-12:
        return "—"
    return "推高风险" if cov > 0 else "降低风险"


def shap_table(shap: dict, top: int = 12, digits: int = 3) -> tuple[pd.DataFrame, pd.DataFrame]:
    """重要性与个体贡献两张表。"""
    values: pd.DataFrame = shap["values"]
    fvals: pd.DataFrame = shap.get("feature_values", pd.DataFrame(index=values.index))
    order = values.abs().mean(axis=0).sort_values(ascending=False).index[:top]
    imp = pd.DataFrame({
        "变量": order,
        "平均|SHAP|": values[order].abs().mean().round(digits).to_numpy(),
        "方向": [_direction(values[v].to_numpy(), fvals[v].to_numpy())
                 if v in fvals.columns else "—" for v in order],
        "最大|SHAP|": values[order].abs().max().round(digits).to_numpy(),
    })
    show = values[list(order)].head(20).round(digits)
    show.insert(0, "样本", np.arange(1, len(show) + 1))
    show["合计"] = (show[list(order)].sum(axis=1) + shap["base_value"]).round(digits)
    return imp, show


def shap_summary(
    shap: dict,
    top: int = 10,
    plot: bool = True,
    run: RunContext | None = None,
    unit: str = "log HR",
) -> Result:
    """蜂群图 + 重要性排序（SHAP summary plot）。"""
    values: pd.DataFrame = shap["values"]
    fvals: pd.DataFrame = shap["feature_values"]
    imp, show = shap_table(shap, top=top)
    res = Result.create("模型解释（SHAP）", run, n=int(len(values)),
                        n_features=int(values.shape[1]), base_value=round(shap["base_value"], 4))
    res.add_table("shap_importance", imp)
    res.add_table("shap_values", show)
    res.add_metric("base_value", round(float(shap["base_value"]), 4))
    res.add_metric("top_features", imp["变量"].tolist()[:5])

    if plot and len(imp):
        plt = style()
        order = imp["变量"].tolist()[::-1]      # 重要性高的画在上面
        fig, ax = plt.subplots(figsize=(7.4, max(2.6, 0.42 * len(order) + 1.4)))
        rng = np.random.default_rng(0)
        for y, var in enumerate(order):
            v = values[var].to_numpy()
            c = fvals[var].to_numpy()
            c = (c - np.nanmin(c)) / (np.nanmax(c) - np.nanmin(c) + 1e-12)
            jitter = rng.normal(0, 0.08, len(v))
            sc = ax.scatter(v, np.full(len(v), y) + jitter, c=c, cmap="coolwarm",
                            s=9, alpha=0.75, linewidths=0)
        ax.axvline(0, color="#bfbfbf", ls="--", lw=0.9)
        ax.set_yticks(range(len(order)), order)
        ax.set_xlabel(f"SHAP 贡献（{unit}）")
        ax.set_title("SHAP 蜂群图（颜色=特征值高低）")
        cb = fig.colorbar(sc, ax=ax, fraction=0.03, pad=0.02)
        cb.set_label("特征值（归一化）", fontsize=8)
        cb.ax.tick_params(labelsize=7)
        res.add_figure(fig, "shap_summary")
        plt.close(fig)

        # 前 3 例瀑布：base → 各变量贡献 → 最终值，便于个案解释
        n_show = min(3, len(values))
        fig, axes = plt.subplots(1, n_show, figsize=(4.0 * n_show, 3.6), squeeze=False)
        for j in range(n_show):
            ax = axes[0][j]
            contrib = values.iloc[j][order].to_numpy()
            ypos = np.arange(len(order))
            ax.barh(ypos, contrib, color=np.where(contrib >= 0, "#eb2f96", "#2f54eb"))
            ax.axvline(0, color="#bfbfbf", lw=0.9)
            ax.set_yticks(ypos, order)
            final = shap["base_value"] + contrib.sum()
            ax.set_title(f"样本 {j + 1}：{shap['base_value']:.2f} → {final:.2f}", fontsize=9)
            ax.set_xlabel(f"贡献（{unit}）", fontsize=8)
            ax.tick_params(labelsize=7)
        fig.suptitle("个体解释（瀑布）")
        fig.tight_layout()
        res.add_figure(fig, "shap_waterfall")
        plt.close(fig)

    res.add_text(
        f"基线值 {shap['base_value']:.3f}（训练集平均{unit}）；"
        "某样本各变量贡献之和加基线值，等于该样本的预测线性预测值。"
    )
    res.add_text(
        "线性模型的 SHAP 有闭式解，与 shap 包数值一致；这里按原始变量合并了哑变量，"
        "明细见 per_dummy（若调用方保留）。"
    )
    res.add_text("SHAP 解释的是模型如何利用变量，不等于因果效应；干预某个变量后的变化需另做因果分析。")
    res.save()
    return res
