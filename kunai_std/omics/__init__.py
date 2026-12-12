"""组学分析：差异表达、WGCNA 模块、预后签名、免疫浸润打分、ceRNA。

输入约定
--------
表达矩阵 ``expr``：**行=基因，列=样本**（与 R 的 limma/WGCNA 习惯一致），
数值为 log2 表达（TPM/FPKM 已取对数）。这不是强制，但 logFC 的解释依赖于此。

实现边界
--------
不依赖 sklearn/statsmodels：差异分析用 t/秩和，多重校正用 BH，
WGCNA 用"相关→幂邻接→TOM→层次聚类"的经典流程，预后签名用 Cox（复用 stats 的
Newton 求解器）。真正的 WGCNA 包有十余个参数与 blockwise 处理，本模块给的是
**可解释的精简版**，用于快速探索；正式发表建议与官方 WGCNA 结果互校。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from .enrich import (  # noqa: F401
    LIBRARIES, LIBRARY_LABEL, enrichment, gsea_plot, gsea_preranked, libraries,
    load_gene_sets, ora, plot_enrich_bar, plot_enrich_dot, read_gmt, write_gmt,
)


# ---------------------------------------------------------------------------
# 差异表达
# ---------------------------------------------------------------------------
def bh_fdr(pvals) -> np.ndarray:
    """Benjamini-Hochberg 校正（与 R ``p.adjust(method="BH")`` 一致）。"""
    p = np.asarray(pvals, dtype=float)
    n = p.size
    order = np.argsort(p)
    ranked = p[order] * n / (np.arange(n) + 1)
    ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty(n)
    out[order] = np.clip(ranked, 0, 1)
    return out


def deg(expr: pd.DataFrame, group, group_a: str | None = None, group_b: str | None = None,
        method: str = "t") -> pd.DataFrame:
    """差异表达。返回 gene / mean_a / mean_b / logFC / p / padj。

    ``group`` 为与 ``expr.columns`` 对齐的标签序列或 Series。

    **输入必须是已对数化的表达（log2 CPM/TPM 或芯片归一化值）**。直接喂原始 counts
    会得到几十上百的 ``logFC``——那不是倍数，是"平均 counts 之差"，写进论文会被
    审稿人一眼看穿。原始 counts 先用 :func:`logcpm`（见 :mod:`kunai_std.omics.explore`）
    或你自己的 TPM/FPKM 流程转换。

    需要校正批次/年龄/性别时用 :func:`kunai_std.omics.de_adjusted`，它内部会做 logCPM。
    """
    # 图库里 expr 是"选一个 csv/xlsx"，读进来是 RangeIndex、首列 gene 还没成为行名，
    # 直接算会把 gene 列当成一个样本。这里统一还原成 行=基因、列=样本。
    if isinstance(expr.index, pd.RangeIndex):
        if "gene" in [str(c) for c in expr.columns]:
            expr = expr.set_index("gene")
        elif expr.shape[1] > 1 and expr.iloc[:, 0].dtype == object:
            expr = expr.set_index(expr.columns[0])
    expr = expr.copy()
    expr.columns = [str(c) for c in expr.columns]

    # group 允许三种写法：分组串（"A1,A2,A3,B1,B2,B3"）、表里的列名、Series/列表
    if isinstance(group, str):
        import re as _re

        txt = group.strip()
        if _re.search(r"[,;，；]", txt):
            group = [t.strip() for t in _re.split(r"[,;，；]+", txt) if t.strip()]
        elif txt in expr.columns:
            group = expr.pop(txt)
        else:
            raise ValueError(
                "分组需要写成与样本列等长的逗号串（如 A1,A2,A3,B1,B2,B3），"
                f"或表达矩阵里的某一列名；收到 {txt!r}")
    g = pd.Series(np.asarray(group), index=expr.columns) if not isinstance(group, pd.Series) else group
    levels = list(pd.unique(g.dropna()))
    if len(levels) != 2:
        raise ValueError(f"需要恰好两个分组，当前 {levels}")
    a, b = (group_a, group_b) if group_a and group_b else (levels[0], levels[1])
    cols_a = g.index[g == a]
    cols_b = g.index[g == b]
    X = expr[cols_a].to_numpy(float)
    Y = expr[cols_b].to_numpy(float)

    if method == "t":
        stat, p = st.ttest_ind(X, Y, axis=1, equal_var=False)
        stat = np.asarray(stat)
    elif method in {"wilcoxon", "mannwhitney"}:
        stat = np.zeros(X.shape[0])
        p = np.ones(X.shape[0])
        for i in range(X.shape[0]):
            try:
                r = st.mannwhitneyu(X[i], Y[i], alternative="two-sided")
                stat[i], p[i] = r.statistic, r.pvalue
            except ValueError:
                stat[i], p[i] = np.nan, 1.0
    else:
        raise ValueError("method 只能是 t / wilcoxon")

    out = pd.DataFrame({
        "gene": expr.index,
        "mean_a": X.mean(axis=1),
        "mean_b": Y.mean(axis=1),
        "logFC": X.mean(axis=1) - Y.mean(axis=1),
        "p": p,
    })
    out["padj"] = bh_fdr(out["p"].fillna(1).to_numpy())
    out["direction"] = np.where((out["padj"] < 0.05) & (out["logFC"] > 0), "上调",
                        np.where((out["padj"] < 0.05) & (out["logFC"] < 0), "下调", "无差异"))
    return out.sort_values("p").reset_index(drop=True)


def volcano(res: pd.DataFrame, run: RunContext | None = None, n_label: int = 10) -> Result:
    """火山图（标注 padj 最小且 |logFC| 最大的基因）。"""
    df = res.dropna(subset=["p"]).copy()
    df["neglog10p"] = -np.log10(df["p"].clip(lower=1e-300))
    plt = style()
    fig, ax = plt.subplots(figsize=(6.4, 5.2))
    colors = {"上调": "#c0392b", "下调": "#2f54eb", "无差异": "#b0b0b0"}
    for k, sub in df.groupby("direction"):
        ax.scatter(sub["logFC"], sub["neglog10p"], s=12, c=colors.get(k, "#b0b0b0"),
                   label=k, alpha=0.8, edgecolors="none")
    # 标注选点：原按 padj 排序取前 n 个，显著基因往往挤在图的中央顶部，
    # 十个标签会叠成一团。改成按 |logFC| × -log10(padj) 排序，优先取效应
    # 与显著性同时突出的，它们落在图的左右两侧，天然分散。
    df["_score"] = df["logFC"].abs() * (-np.log10(df["padj"].clip(lower=1e-300)))
    labels = df.sort_values("_score", ascending=False).head(n_label)
    xspan = float(df["logFC"].max() - df["logFC"].min()) or 1.0
    yspan = float(df["neglog10p"].max() - df["neglog10p"].min()) or 1.0
    placed = []       # (x, y, dy)：已放标注的位置与垂直偏移，用于避让
    for _, row in labels.iterrows():
        x, y = float(row["logFC"]), float(row["neglog10p"])
        dy = 4
        for _ in range(12):
            y_lab = y + dy * yspan / 240.0
            hit = any(abs(x - px) < xspan * 0.06 and
                      abs(y_lab - (py + pdy * yspan / 240.0)) < yspan * 0.05
                      for px, py, pdy in placed)
            if not hit:
                break
            dy += 10
        placed.append((x, y, dy))
        ax.annotate(row["gene"], (x, y), fontsize=7, xytext=(4, dy),
                    textcoords="offset points", color="#374151")
    ax.axhline(-np.log10(0.05), ls="--", c="grey", lw=0.8)
    ax.axvline(0, ls=":", c="grey", lw=0.8)
    ax.set_xlabel("logFC")
    ax.set_ylabel("-log10(P)")
    ax.set_title("差异表达火山图")
    ax.legend(frameon=False)
    r = Result.create("火山图", run, n=len(df))
    r.add_figure(fig, "volcano")
    plt.close(fig)
    r.add_table("deg", res.head(200))
    r.save()
    return r


def deg_report(expr: pd.DataFrame, group, group_a: str | None = None,
               group_b: str | None = None, method: str = "t",
               n_label: int = 10, run: RunContext | None = None) -> Result:
    """差异表达 + 火山图，一步出图（图库入口）。

    :func:`deg` 只回表格、:func:`volcano` 只吃差异结果，图库的「火山图」卡片
    需要一次点击拿到图，这里把两步串起来。
    """
    tab = deg(expr, group, group_a=group_a, group_b=group_b, method=method)
    return volcano(tab, run=run, n_label=n_label)


# ---------------------------------------------------------------------------
# WGCNA 精简版
# ---------------------------------------------------------------------------
def wgcna_lite(expr: pd.DataFrame, power: int = 6, min_module: int = 20,
               deep_split: int = 2) -> dict:
    """相关幂邻接 → TOM → 平均连锁层次聚类 → 模块 + kME。

    返回 ``{"modules": Series, "kme": DataFrame, "eigengenes": DataFrame}``。
    """
    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.spatial.distance import squareform

    # 从文件读进来的表是 RangeIndex，首列 gene 还是普通列，转 float 会报
    # "could not convert string to float: 'ENSG...'"。这里还原成 行=基因。
    if isinstance(expr.index, pd.RangeIndex):
        if "gene" in [str(c) for c in expr.columns]:
            expr = expr.set_index("gene")
        elif expr.shape[1] > 1 and expr.iloc[:, 0].dtype == object:
            expr = expr.set_index(expr.columns[0])
    expr = expr.copy()
    expr.columns = [str(c) for c in expr.columns]

    X = expr.to_numpy(float)
    gene_sd = X.std(axis=1)
    keep = gene_sd > 1e-8
    genes = np.asarray(expr.index)[keep]
    X = X[keep]

    corr = np.corrcoef(X)
    adj = np.abs(corr) ** power
    np.fill_diagonal(adj, 0.0)
    # TOM（简化）：共享邻居强度
    tom = adj @ adj + adj
    tom /= tom.max() if tom.max() > 0 else 1.0
    np.fill_diagonal(tom, 1.0)
    dist = 1 - tom
    np.fill_diagonal(dist, 0.0)
    dist = (dist + dist.T) / 2

    Z = linkage(squareform(dist, checks=False), method="average")
    base_height = 0.95
    modules = np.zeros(len(genes), dtype=int)
    label = 0
    heights = [base_height * (1 - 0.1 * i) for i in range(max(deep_split, 1))]
    next_label = 1
    for h in heights:
        cl = fcluster(Z, t=h, criterion="distance")
        for c in np.unique(cl):
            m = cl == c
            if m.sum() >= min_module and not modules[m].any():
                modules[m] = next_label
                next_label += 1
        if (modules > 0).sum() >= 0.6 * len(genes):
            break
    modules[modules == 0] = next_label
    names = {0: "grey", **{i: f"M{i}" for i in range(1, next_label + 1)}}
    mod_series = pd.Series([names.get(int(m), f"M{int(m)}") for m in modules], index=genes)

    # 模块特征基因（第一主成分）与 kME
    eigengenes = {}
    kme_rows = []
    Xz = (X - X.mean(axis=1, keepdims=True)) / np.where(X.std(axis=1, keepdims=True) == 0, 1,
                                                        X.std(axis=1, keepdims=True))
    for mod in sorted(set(mod_series)):
        idx = np.where(mod_series.to_numpy() == mod)[0]
        sub = Xz[idx]
        u, s, vt = np.linalg.svd(sub, full_matrices=False)
        me = vt[0]
        # 特征基因的符号是任意的：若与模块内基因的平均表达反相，整块 kME 会变成
        # 负值（看起来像"模块内基因全都负相关"）。统一翻到正相关那一侧。
        if np.corrcoef(me, sub.mean(axis=0))[0, 1] < 0:
            me = -me
        eigengenes[mod] = me
        for i in idx:
            r = float(np.corrcoef(Xz[i], me)[0, 1]) if s[0] > 0 else 0.0
            kme_rows.append({"gene": genes[i], "module": mod, "kME": r})

    keg = pd.DataFrame(eigengenes, index=expr.columns)
    return {"modules": mod_series, "kme": pd.DataFrame(kme_rows), "eigengenes": keg,
            "power": power, "n_genes": len(genes), "linkage": Z, "genes": list(genes)}


def wgcna_report(expr: pd.DataFrame, power: int = 6, min_module: int = 20,
                 run: RunContext | None = None) -> Result:
    """WGCNA 模块树 + 模块概览（图库一步出图版）。

    :func:`wgcna_lite` 只给 dict，图库里这张卡需要图：上面是基因的 TOM 聚类树，
    下面一条色带表示每个基因落在哪个模块；第二张图给模块大小与平均 kME。
    """
    from scipy.cluster.hierarchy import dendrogram, leaves_list

    res = wgcna_lite(expr, power=power, min_module=min_module)
    mods = res["modules"]
    Z = res["linkage"]
    kme = res["kme"]

    plt = style()
    order = leaves_list(Z)
    mod_seq = [mods.iloc[i] for i in order]
    uniq = list(dict.fromkeys(mods.tolist()))

    palette = ["#4C78A8", "#F58518", "#54A24B", "#E45756", "#72B7B2",
               "#B279A2", "#FF9DA6", "#9D755D", "#BAB0AC", "#8E6C8A"]
    cmap = {m: palette[i % len(palette)] for i, m in enumerate(uniq)}
    n = len(mods)

    # ---------------- 图 1：基因聚类树 + 模块色带 ----------------
    # 300 个基因原本撑到 11.4 inch（290mm）；TOM 图上没有基因名，
    # 宽到 239mm 已经完全够密，再多只是把 A4 撑破
    fig = plt.figure(figsize=(max(7.6, min(0.02 * n + 5.4, 9.4)), 4.8))
    ax1 = fig.add_axes([0.055, 0.30, 0.905, 0.63])
    ax2 = fig.add_axes([0.055, 0.17, 0.905, 0.115])

    dendrogram(Z, ax=ax1, no_labels=True, color_threshold=0,
               above_threshold_color="#8C8C8C",
               link_color_func=lambda k: "#8C8C8C")
    ax1.set_ylabel("1 − TOM", fontsize=9)
    ax1.set_xticks([])
    for s_ in ("top", "right", "bottom"):
        ax1.spines[s_].set_visible(False)

    for i, m in enumerate(mod_seq):
        ax2.bar(i * 10 + 5, 1.0, width=10.2, color=cmap[m], edgecolor="none")
    ax2.set_xlim(0, 10 * n)
    ax2.set_ylim(0, 1)
    ax2.set_xticks([])
    ax2.set_yticks([0.5])
    ax2.set_yticklabels(["module"], fontsize=7.5, rotation=0, va="center")
    for s_ in ax2.spines.values():
        s_.set_visible(False)

    handles = [plt.Rectangle((0, 0), 1, 1, facecolor=cmap[m]) for m in uniq]
    ax2.legend(handles, [f"{m} (n={int((mods == m).sum())})" for m in uniq],
               loc="upper center", bbox_to_anchor=(0.5, -0.55), ncol=min(len(uniq), 6),
               frameon=False, fontsize=8, handlelength=0.9, columnspacing=1.2)

    # ---------------- 图 2：模块大小与平均 kME ----------------
    fig2, ax = plt.subplots(figsize=(max(4.6, 0.7 * len(uniq) + 2.4), 3.6),
                            layout="constrained")
    sizes = [int((mods == m).sum()) for m in uniq]
    mkme = [float(kme.loc[kme["module"] == m, "kME"].mean() or 0) for m in uniq]
    bars = ax.bar(range(len(uniq)), sizes, color=[cmap[m] for m in uniq],
                  edgecolor="white", linewidth=0.8, width=0.68)
    for b, v, k in zip(bars, sizes, mkme):
        ax.text(b.get_x() + b.get_width() / 2, v + max(sizes) * 0.03,
                f"kME {k:.2f}", ha="center", fontsize=7.6, color="#555555")
    ax.set_xticks(range(len(uniq)))
    ax.set_xticklabels(uniq, fontsize=8.5)
    ax.set_ylabel("Number of genes", fontsize=9)
    ax.set_ylim(0, max(sizes) * 1.18)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)

    r = Result.create("WGCNA 模块", run, n_genes=n, n_modules=len(uniq),
                      power=power)
    r.add_figure(fig, "module_tree")
    r.add_figure(fig2, "module_size")
    plt.close(fig)
    plt.close(fig2)
    r.add_table("modules", mods.rename("module").reset_index().rename(columns={"index": "gene"}))
    r.add_table("kME", kme)
    r.save()
    return r


def module_trait(kme_eigengenes: pd.DataFrame, traits: pd.DataFrame) -> pd.DataFrame:
    """模块-性状相关（WGCNA 的标准输出）。"""
    rows = []
    for mod in kme_eigengenes.columns:
        for tr in traits.columns:
            r, p = st.pearsonr(kme_eigengenes[mod], traits[tr])
            rows.append({"module": mod, "trait": tr, "r": round(float(r), 3),
                         "p": float(p)})
    return pd.DataFrame(rows).sort_values("p")


# ---------------------------------------------------------------------------
# 预后签名
# ---------------------------------------------------------------------------
def signature_cox(expr: pd.DataFrame, time, event, top_k: int = 10,
                  screen_p: float = 0.05) -> dict:
    """单因素 Cox 筛基因 → 多因素 Cox 建签名 → 风险评分与 C-index。"""
    from ..radiomics.model import concordance_index
    from ..stats.survival import cox_fit

    t = np.asarray(time, dtype=float)
    e = np.asarray(event, dtype=int)
    if len(t) != expr.shape[1]:
        raise ValueError("time 长度必须等于样本数（expr 的列数）")

    univ = []
    for i, gene in enumerate(expr.index):
        x = expr.iloc[i].to_numpy(float)
        if np.std(x) == 0:
            continue
        try:
            fit = cox_fit(x.reshape(-1, 1), t, e, max_iter=30)
            beta = float(fit["beta"][0])
            se = float(fit["se"][0])
            if not np.isfinite(beta) or se <= 0:
                continue
            p = float(2 * st.norm.sf(abs(beta / se)))
            univ.append({"gene": gene, "beta": beta, "HR": float(np.exp(beta)), "p": p})
        except Exception:
            continue
    uni = pd.DataFrame(univ).sort_values("p")
    if uni.empty:
        raise ValueError("没有可用的基因（检查表达是否全为常数）")
    chosen = uni.loc[uni["p"] < screen_p, "gene"].head(top_k).tolist()
    if len(chosen) < 2:
        chosen = uni.head(min(top_k, len(uni)))["gene"].tolist()

    X = expr.loc[chosen].to_numpy(float).T
    Xz = (X - X.mean(0)) / np.where(X.std(0, ddof=1) == 0, 1, X.std(0, ddof=1))
    fit = cox_fit(Xz, t, e)
    risk = Xz @ fit["beta"]
    return {
        "univariate": uni,
        "selected": chosen,
        "coef": dict(zip(chosen, fit["beta"].tolist())),
        "risk": risk, "c_index": concordance_index(t, risk, e),
        "n": len(t), "events": int(e.sum()),
    }


def ssgsea_lite(expr: pd.DataFrame, gene_sets: "dict[str, list[str]] | str") -> pd.DataFrame:
    """简化 ssGSEA：基因按表达排序，集合内基因的秩和作为富集分（按集合大小归一）。

    ``gene_sets`` 也可给内置库名（kegg/go_bp/hallmark…）或 .gmt 路径。
    """
    if isinstance(gene_sets, (str, Path)):
        gene_sets = load_gene_sets(gene_sets)
    ranks = expr.rank(axis=0, method="average")
    out = {}
    for name, genes in gene_sets.items():
        present = [g for g in genes if g in ranks.index]
        if not present:
            continue
        out[name] = ranks.loc[present].mean(axis=0) / len(ranks)
    return pd.DataFrame(out)


def cerna(expr: pd.DataFrame, pairs: list[tuple[str, str]]) -> pd.DataFrame:
    """ceRNA 假设检验：lncRNA–miRNA / miRNA–mRNA 的相关方向（应为负相关）。"""
    rows = []
    for a, b in pairs:
        if a not in expr.index or b not in expr.index:
            continue
        x = expr.loc[a].to_numpy(float)
        y = expr.loc[b].to_numpy(float)
        r, p = st.pearsonr(x, y)
        rows.append({"pair": f"{a}–{b}", "r": round(float(r), 3), "p": float(p),
                     "consistent": bool(r < 0)})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 统一入口
# ---------------------------------------------------------------------------
def omics_report(kind: str, run: RunContext | None = None, **kwargs) -> Result:
    """``kind`` ∈ {deg, wgcna, signature, ssgsea, cerna, ora, gsea}。"""
    if kind in ("ora", "gsea"):
        from .enrich import enrichment as _enrich

        return _enrich(method=kind, run=run, **kwargs)

    if kind == "deg":
        expr, group = kwargs.pop("expr"), kwargs.pop("group")
        res = deg(expr, group, **kwargs)
        r = Result.create("差异表达分析", run, n_genes=len(res))
        r.add_table("deg", res.head(300))
        up = int((res["direction"] == "上调").sum())
        down = int((res["direction"] == "下调").sum())
        r.add_metric("n_up", up)
        r.add_metric("n_down", down)
        r.add_text(f"{len(res)} 个基因中，上调 {up} 个、下调 {down} 个（BH 校正 P<0.05）。")
        r.save()
        return r

    if kind == "wgcna":
        out = wgcna_lite(kwargs.pop("expr"), **kwargs)
        r = Result.create("WGCNA 模块分析", run, n_genes=out["n_genes"], power=out["power"])
        mods = out["modules"].value_counts().rename_axis("module").reset_index(name="n_genes")
        r.add_table("modules", mods)
        r.add_table("kme_top", out["kme"].reindex(
            out["kme"]["kME"].abs().sort_values(ascending=False).index).head(100).round(3))
        r.add_metric("n_modules", int(mods.shape[0]))
        r.add_text(f"{out['n_genes']} 个基因聚成 {mods.shape[0]} 个模块（power={out['power']}）。")
        r.save()
        return r

    if kind == "signature":
        out = signature_cox(kwargs.pop("expr"), **kwargs)
        from ..stats.survival import survival_analysis

        r = Result.create("预后签名", run, n=out["n"], events=out["events"])
        r.add_table("univariate", out["univariate"].head(100).round(4))
        r.add_table("signature", pd.DataFrame(
            [{"gene": g, "coef": round(b, 4)} for g, b in out["coef"].items()]))
        r.add_metric("c_index", round(out["c_index"], 4))
        r.add_text(f"签名含 {len(out['selected'])} 个基因，C-index={out['c_index']:.3f}。")
        r.save()
        return r

    if kind == "ssgsea":
        scores = ssgsea_lite(kwargs.pop("expr"), kwargs.pop("gene_sets"))
        r = Result.create("免疫/通路浸润打分（ssGSEA-lite）", run, n_sets=scores.shape[1])
        r.add_table("scores", scores.round(4))
        r.save()
        return r

    if kind == "cerna":
        table = cerna(kwargs.pop("expr"), kwargs.pop("pairs"))
        r = Result.create("ceRNA 关系检验", run, n_pairs=len(table))
        r.add_table("pairs", table)
        r.add_metric("consistent_ratio", round(float(table["consistent"].mean()), 3)
                     if not table.empty else None)
        r.save()
        return r

    raise ValueError(f"未知组学方法 {kind}（deg/wgcna/signature/ssgsea/cerna/ora/gsea）")


# ---------------------------------------------------------------------------
# 表达谱探索（七板块报告；对应 Sol42 的机制分析链）
# ---------------------------------------------------------------------------
from . import explore as _explore  # noqa: E402,F401
from .explore import (  # noqa: E402,F401
    coexpression,
    de_adjusted,
    explore_report,
    interpretation,
    logcpm,
    pathway_activity,
    qc_metrics,
    sample_correlation,
    sample_pca,
)
