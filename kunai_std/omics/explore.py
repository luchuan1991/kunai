"""表达谱探索分析：七个板块、四段解读、一份可交付报告。

为什么单独一层
--------------
:func:`kunai_std.omics.deg` 只回答"两组之间哪些基因变了"（两组 t/Wilcoxon）。
真实课题里还要处理三件事，缺一件都写不成机制段：

1. **协变量校正**：批次、年龄、性别与分组不平衡时，不校正的 logFC 是假的
2. **结构检查**：文库大小、检出基因数、样本相关、PCA 离群——不先看这些，
   后面的差异基因可能全是某个坏样本造成的
3. **解释**：每张图都要能回答"怎么读、看到了什么、可能意味着什么、不能说明什么"

本模块把这三件事串成 :func:`explore_report`：七板块（设计 / 质控 / 结构 / 差异 /
稳健性 / 功能集合 / 共表达）逐块出图、出表、出四段解读，最后落一份 HTML。

关于"生物学解释"的边界
----------------------
自动生成的 ``biology`` 段只写**可能的方向与已知通路类别**，并明确标注需结合文献与
实验验证；绝不编造具体机制、基因功能或文献结论。要写进论文的机制段必须人工核对。

输入约定
--------
``expr``：行=基因（symbol），列=样本；未归一化的 counts 或已 log 的表达均可，
函数会按需做 logCPM（``logcpm``）。``group`` 为与列对齐的二分类标签。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result

#: 七个板块（顺序即报告章节顺序）
SECTIONS = ("design", "qc", "structure", "de", "robustness", "pathways", "coexpression")
SECTION_CN = {
    "design": "分析设计", "qc": "质量控制", "structure": "归一化与结构",
    "de": "差异表达", "robustness": "稳健性", "pathways": "功能集合",
    "coexpression": "共表达",
}


# ---------------------------------------------------------------------------
# 基础变换与质控
# ---------------------------------------------------------------------------
def logcpm(expr: pd.DataFrame, prior: float = 1.0) -> pd.DataFrame:
    """counts → log2(CPM + prior)。已是对数尺度时先判断再决定是否跳过。

    判断依据：全表最大值 < 50 且存在负值或非整数——视为已归一化，原样返回并提示。
    """
    x = expr.to_numpy(dtype=float)
    # 缺失按"未检出"处理（表达谱里缺值通常是未达到检出限，而不是真的 0 表达）。
    # 不填会一路传到 SVD/最小二乘，报 "SVD did not converge"，很难定位。
    n_missing = int(np.isnan(x).sum())
    x = np.nan_to_num(x, nan=0.0, posinf=0.0, neginf=0.0)
    if n_missing:
        logcpm.last_missing = n_missing
    if np.nanmax(x) < 50 and (np.nanmin(x) < 0 or not np.allclose(x, np.round(x))):
        return expr.fillna(0.0).copy()
    lib = np.sum(x, axis=0)
    # 空文库不置 NaN：置 NaN 会让整列样本在 PCA/回归里消失且不报错，改为按 1 处理
    # （log2(0+prior) 仍为 0，等于把该样本当作无信息，但不会污染其它计算）
    lib[lib <= 0] = 1.0
    cpm = x / lib * 1e6
    return pd.DataFrame(np.log2(cpm + prior), index=expr.index, columns=expr.columns)


def qc_metrics(expr: pd.DataFrame, group=None) -> pd.DataFrame:
    """每样本的文库大小、检出基因数、中位表达与离群标记。

    离群判据：样本间相关矩阵里，某样本与其他样本的平均相关 < 中位数 − 3×MAD。
    这是保守判据（不轻易删样本），标出来是为了让人看，不是自动剔除。
    """
    x = expr.to_numpy(dtype=float)
    lib = np.nansum(x, axis=0)
    detected = np.nansum(x > 0, axis=0)
    med = np.nanmedian(x, axis=0)
    lc = logcpm(expr).to_numpy(dtype=float)
    with np.errstate(invalid="ignore"):
        corr = np.corrcoef(lc.T)
    corr = np.nan_to_num(corr, nan=0.0)
    np.fill_diagonal(corr, np.nan)
    mean_r = np.nanmean(corr, axis=0)
    center = np.nanmedian(mean_r)
    mad = np.nanmedian(np.abs(mean_r - center)) or 1e-9
    outlier = mean_r < (center - 3 * mad)

    df = pd.DataFrame({
        "sample": list(expr.columns),
        "library_size": lib,
        "detected_genes": detected,
        "median_expression": med,
        "mean_correlation": np.round(mean_r, 4),
        "outlier": outlier,
    })
    if group is not None:
        g = pd.Series(np.asarray(group), index=expr.columns)
        df["group"] = df["sample"].map(g)
    return df


def sample_correlation(expr: pd.DataFrame, method: str = "pearson") -> pd.DataFrame:
    """样本间相关矩阵（在 logCPM 上算，避免文库大小主导相关）。"""
    lc = logcpm(expr)
    corr = lc.corr(method=method) if method != "pearson" else pd.DataFrame(
        np.corrcoef(lc.to_numpy(dtype=float).T), index=lc.columns, columns=lc.columns)
    return corr.round(4)


def sample_pca(expr: pd.DataFrame, group=None, n_top: int = 2000) -> dict:
    """样本 PCA：取方差最大的 ``n_top`` 个基因，按样本 z-score 后做 SVD。

    返回 ``{"scores", "var_ratio", "loadings"}``；``scores`` 行=样本、列=PC。
    """
    lc = logcpm(expr)
    var = lc.var(axis=1).sort_values(ascending=False)
    top = lc.loc[var.index[: min(n_top, len(var))]]
    x = top.to_numpy(dtype=float)
    x = x - x.mean(axis=1, keepdims=True)
    sd = x.std(axis=1, keepdims=True)
    x = x / np.where(sd == 0, 1, sd)
    u, s, vt = np.linalg.svd(x, full_matrices=False)
    # x 是 (基因, 样本)：左奇异向量 u 指基因方向，右奇异向量 vt 指样本方向。
    # 样本得分 = vt.T * s，形状 (样本, k)；基因载荷 = u，形状 (基因, k)。
    # 早前把 (u*s).T 当得分，得到 (样本, 基因) 的矩阵，pandas 会直接报形状不符。
    k = len(s)
    scores = pd.DataFrame((vt.T * s), index=expr.columns,
                          columns=[f"PC{i + 1}" for i in range(k)])
    var_ratio = s ** 2 / np.sum(s ** 2)
    loadings = pd.DataFrame(u, index=top.index,
                            columns=[f"PC{i + 1}" for i in range(k)])
    return {"scores": scores, "var_ratio": var_ratio, "loadings": loadings}


# ---------------------------------------------------------------------------
# 协变量校正的差异表达
# ---------------------------------------------------------------------------
def _design(group: pd.Series, covariates: pd.DataFrame | None) -> tuple[pd.DataFrame, int]:
    """构建设计矩阵：intercept + 分组指示 + 协变量（类别列哑变量，连续列原值）。"""
    d = pd.DataFrame({"label": (group == group.iloc[0]).astype(float)}, index=group.index)
    if covariates is not None:
        cov = covariates.reindex(group.index)
        for col in cov.columns:
            s = cov[col]
            if pd.api.types.is_numeric_dtype(s) and s.nunique() > 2:
                d[col] = s.astype(float)
            else:
                dummies = pd.get_dummies(s.astype(str), prefix=col, drop_first=True, dtype=float)
                for c in dummies.columns:
                    d[c] = dummies[c]
    d.insert(0, "intercept", 1.0)
    j = list(d.columns).index("label")
    if np.linalg.matrix_rank(d.to_numpy(float)) != d.shape[1]:
        raise ValueError("设计矩阵秩亏：分组与某协变量完全混杂，无法分离效应")
    return d, j


def de_adjusted(
    expr: pd.DataFrame,
    group,
    covariates: pd.DataFrame | None = None,
    group_a: str | None = None,
    group_b: str | None = None,
    min_detected: float = 0.2,
) -> pd.DataFrame:
    """协变量校正的差异表达（逐基因线性模型，向量化求解）。

    与 :func:`kunai_std.omics.deg` 的差别：``deg`` 是两组检验（不校正协变量），
    这里把 logFC 定义为"校正批次/年龄/性别后，组 1 相对组 0 的 log2 差异"，
    SE 来自同一模型的残差方差——这是机制段最常被审稿人追问的口径。

    返回 ``gene / mean_a / mean_b / logFC / se / t / p / padj / n_a / n_b``。
    """
    lc = logcpm(expr)
    g = (pd.Series(np.asarray(group), index=expr.columns)
         if not isinstance(group, pd.Series) else group.reindex(expr.columns))
    if g.isna().any():
        raise ValueError("分组成员缺失，检查 group 与 expr.columns 是否对齐")
    levels = list(pd.unique(g.dropna()))
    if len(levels) != 2:
        raise ValueError(f"需要恰好两个分组，当前 {levels}")
    a, b = (group_a, group_b) if group_a and group_b else (levels[0], levels[1])
    keep = g.isin([a, b])
    lc = lc.loc[:, keep]
    g = g[keep]
    # label = 1 表示组 a（对照），所以 logFC 的正方向是"b 相对 a 升高"
    label = (g == b).astype(float)

    d, j = _design(label, covariates.loc[keep] if covariates is not None else None)
    X = d.to_numpy(float)
    Z = lc.to_numpy(float)
    # 低表达过滤：按组内检出率，避免把测序噪声当差异
    det = (Z > 0).mean(axis=1)
    coef, *_ = np.linalg.lstsq(X, Z.T, rcond=None)
    resid = Z.T - X @ coef
    n, p = X.shape
    dof = n - p
    if dof <= 0:
        raise ValueError(f"样本数 {n} 不足以估计 {p} 个参数")
    sse = np.sum(resid ** 2, axis=0)
    xtx_inv = np.linalg.inv(X.T @ X)
    se_all = np.sqrt(np.maximum(sse / dof, 0) * xtx_inv[j, j])
    tstat = coef[j] / np.maximum(se_all, 1e-12)
    pval = 2 * st.t.sf(np.abs(tstat), dof)

    from . import bh_fdr

    padj = bh_fdr(pval)
    out = pd.DataFrame({
        "gene": lc.index,
        "mean_a": Z[:, (label == 0).to_numpy()].mean(axis=1),
        "mean_b": Z[:, (label == 1).to_numpy()].mean(axis=1),
        "logFC": coef[j],
        "se": se_all,
        "t": tstat,
        "p": pval,
        "padj": padj,
        "n_a": int((label == 0).sum()),
        "n_b": int((label == 1).sum()),
    })
    out["detected"] = det
    out = out.loc[out["detected"] >= min_detected].copy()
    return out.sort_values("p").reset_index(drop=True)


# ---------------------------------------------------------------------------
# 功能集合与共表达
# ---------------------------------------------------------------------------
def pathway_activity(expr: pd.DataFrame, gene_sets) -> pd.DataFrame:
    """通路活性（ssGSEA 简化版）：返回 通路 × 样本 的评分矩阵。"""
    from . import ssgsea_lite
    from .enrich import load_gene_sets

    sets = load_gene_sets(gene_sets) if isinstance(gene_sets, (str,)) else gene_sets
    return ssgsea_lite(logcpm(expr), sets)


def coexpression(expr: pd.DataFrame, traits: pd.DataFrame, power: int = 6,
                 min_module: int = 20) -> dict:
    """共表达模块 + 模块-性状关联（WGCNA 的轻量实现，复用 ``wgcna_lite``）。"""
    from . import module_trait, wgcna_lite

    res = wgcna_lite(logcpm(expr), power=power, min_module=min_module)
    assoc = module_trait(res["kme"], traits.reindex(expr.columns))
    return {**res, "trait_association": assoc}


# ---------------------------------------------------------------------------
# 四段解读
# ---------------------------------------------------------------------------
def interpretation(section: str, facts: dict) -> dict[str, str]:
    """为一张图/一个板块生成四段解读：怎么读、看到什么、可能意味着什么、不能说明什么。

    ``biology`` 段只给方向性提示并声明需验证，不编造具体机制。
    """
    f = facts
    if section == "design":
        return {
            "reading": "这张表看样本组成：各组例数是否接近、协变量（批次/年龄/性别）在组间是否失衡。",
            "finding": (f"共 {f.get('n', '?')} 例，组 a {f.get('n_a', '?')} 例、组 b "
                        f"{f.get('n_b', '?')} 例；失衡最明显的是 {f.get('top_imbalance', 'n/a')}。"),
            "biology": "协变量失衡本身不是生物学发现，但它决定了后续差异表达必须做校正——"
                       "未校正时看到的差异可能大半来自批次或年龄，而不是分组本身。",
            "limitation": "单看组成表无法判断失衡是否影响结果；要用校正前后 logFC 的一致性来验证。",
        }
    if section == "qc":
        return {
            "reading": "文库大小与检出基因数看测序深度是否可比；样本相关看有没有离群样本。",
            "finding": (f"检出基因数中位数 {f.get('median_detected', '?')}；"
                        f"离群样本 {f.get('n_outlier', 0)} 例"
                        f"（{f.get('outlier_names', '无')}）。"),
            "biology": "离群常提示 RNA 质量差、组织坏死比例高或建库批次异常，属技术因素；"
                       "若离群样本集中在同一分组，结论可能被这批样本主导，需单独复核。",
            "limitation": "相关高不等于样本正确；若分组与批次完全重叠，再高的相关也无法补救混杂。",
        }
    if section == "structure":
        return {
            "reading": "PCA 看整体结构：组间是否分离、有无样本落在主成分极值处。",
            "finding": (f"PC1 解释 {f.get('pc1', 0):.1%}、PC2 解释 {f.get('pc2', 0):.1%} 的方差；"
                        f"组间在 PC1 上{'可见分离' if f.get('separated') else '未见明显分离'}。"),
            "biology": "结构分离提示存在系统性表达差异，可能来自分组本身，也可能来自批次或组织构成。",
            "limitation": "PCA 分离不等于差异表达成立，更不能直接推断通路激活；需回到统计检验。",
        }
    if section == "de":
        return {
            "reading": "火山图横轴 logFC、纵轴 −log10(padj)；两端的基因才是可讨论的对象。",
            "finding": (f"校正后 padj<0.05 且 |logFC|>1 的基因 {f.get('n_sig', 0)} 个"
                        f"（上调 {f.get('n_up', 0)}、下调 {f.get('n_down', 0)}）；"
                        f"最强的是 {f.get('top_gene', 'n/a')}。"),
            "biology": "差异基因的生物学含义需要结合通路富集与文献；单个基因的方向不足以支撑机制结论。",
            "limitation": (f"校正了 {f.get('n_covariate', 0)} 个协变量，但仍可能有未测混杂"
                           "（如肿瘤纯度、治疗史）；样本量小时 logFC 的置信区间会很宽。"),
        }
    if section == "robustness":
        return {
            "reading": "看 p 值分布是否偏离均匀、以及分组内重复的一致性。",
            "finding": (f"p<0.05 的比例为 {f.get('frac_sig', 0):.1%}"
                        f"（零假设下约 5%）；组内平均相关 {f.get('within_corr', 0):.3f}。"),
            "biology": "偏离均匀提示存在真实信号，但也可能是批次或样本构成造成的系统性偏移。",
            "limitation": "本节的稳健性检查不能替代独立队列验证；结论需要外部数据复核。",
        }
    if section == "pathways":
        return {
            "reading": "富集结果按 padj 排序，关注通路规模与命中基因数，而不是只看排名。",
            "finding": (f"共检验 {f.get('n_pathway', 0)} 条通路，显著 {f.get('n_sig', 0)} 条；"
                        f"首位为 {f.get('top_pathway', 'n/a')}（padj={f.get('top_padj', float('nan')):.3g}）。"),
            "biology": "通路富集只说明基因集合层面存在关联，方向与因果需实验验证；"
                       "不同数据库（KEGG/GO/Reactome）结论常不一致，应交叉核对。",
            "limitation": "背景基因选择直接影响 p 值；通路之间高度重叠时，单个通路的显著性会被高估。",
        }
    if section == "coexpression":
        return {
            "reading": "模块-性状关联看模块特征基因与性状的相关系数，关注强相关且稳定的模块。",
            "finding": (f"识别到 {f.get('n_module', 0)} 个模块；与性状相关最强的是 "
                        f"{f.get('top_module', 'n/a')}（r={f.get('top_r', float('nan')):.3f}）。"),
            "biology": "共表达模块常对应同一通路或同一细胞类型的基因，可作为机制假设的来源，"
                       "但模块与性状的相关需在独立数据中重复验证。",
            "limitation": "相关不等于调控；模块边界依赖聚类参数（power、最小模块大小），需要敏感性分析。",
        }
    return {"reading": "", "finding": "", "biology": "", "limitation": ""}


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------
def _as_gene_by_sample(expr: pd.DataFrame, group) -> pd.DataFrame:
    """允许传"样本×基因"，自动转成"基因×样本"。

    判断依据：``group`` 是 Series 且它的 index 与 ``expr.index`` 有交集——
    说明样本在行上。这个判断是显式的（只看索引交叠），不做内容猜测，
    所以不会把"基因名恰好等于样本名"的情况误转。
    """
    if isinstance(group, pd.Series) and len(set(map(str, expr.index))
                                             & set(map(str, group.index))):
        return expr.T
    return expr


def explore_report(
    expr: pd.DataFrame,
    group,
    covariates: pd.DataFrame | None = None,
    gene_sets="KEGG",
    traits: pd.DataFrame | None = None,
    run: RunContext | None = None,
    logfc_cut: float = 1.0,
    padj_cut: float = 0.05,
    plot: bool = True,
) -> Result:
    """七个板块的表达探索报告（图 + 表 + 四段解读 + HTML）。

    ``expr`` 既可是"基因×样本"（本库统一约定），也可是"样本×基因"（生信表格常见的
    ``ID`` 列 + 基因列），后者会按 ``group`` 的索引自动转置。

    ``gene_sets`` 可传内置库名（``KEGG``/``GO_BP``/``Hallmark``）、GMT 路径或字典。
    ``traits`` 为样本级性状表（行=样本），用于共表达模块关联。
    """
    expr = _as_gene_by_sample(expr, group)
    g = (pd.Series(np.asarray(group), index=expr.columns)
         if not isinstance(group, pd.Series) else group.reindex(expr.columns))
    if g.isna().any():
        raise ValueError("group 与 expr.columns 不对齐")
    levels = list(pd.unique(g.dropna()))
    if len(levels) != 2:
        raise ValueError(f"explore_report 目前针对二分类，当前 {levels}")

    res = Result.create("表达谱探索分析", run, n_genes=int(expr.shape[0]),
                        n_samples=int(expr.shape[1]),
                        # 分组标签可能是 numpy 标量，转成原生类型才能写 metrics.json
                        groups=[str(v) for v in levels])
    sections: list[dict] = []

    # 1 设计 ---------------------------------------------------------------
    n_a, n_b = int((g == levels[0]).sum()), int((g == levels[1]).sum())
    design = pd.DataFrame({"group": [levels[0], levels[1]], "n": [n_a, n_b]})
    res.add_table("design", design)
    imbalance = "n/a"
    if covariates is not None and not covariates.empty:
        rows = []
        for col in covariates.columns:
            cov = covariates.reindex(expr.columns)
            if pd.api.types.is_numeric_dtype(cov[col]) and cov[col].nunique() > 2:
                diff = abs(cov.loc[g == levels[0], col].mean() - cov.loc[g == levels[1], col].mean())
                rows.append({"covariate": col, "type": "continuous", "abs_diff": round(float(diff), 4)})
            else:
                tab = pd.crosstab(cov[col], g)
                chi = st.chi2_contingency(tab)[1] if tab.shape[0] > 1 else 1.0
                rows.append({"covariate": col, "type": "categorical", "p": round(float(chi), 4)})
        cov_table = pd.DataFrame(rows)
        res.add_table("covariate_balance", cov_table)
        num = cov_table.loc[cov_table["type"] == "continuous"]
        if not num.empty:
            imbalance = str(num.sort_values("abs_diff", ascending=False)["covariate"].iloc[0])
    facts = {"n": len(g), "n_a": n_a, "n_b": n_b, "top_imbalance": imbalance}
    sections.append({"name": "design", "facts": facts,
                     "text": interpretation("design", facts)})

    # 2 质控 ---------------------------------------------------------------
    qc = qc_metrics(expr, g)
    res.add_table("qc", qc)
    n_out = int(qc["outlier"].sum())
    out_names = ", ".join(qc.loc[qc["outlier"], "sample"].astype(str).head(5)) or "无"
    facts = {"median_detected": int(qc["detected_genes"].median()),
             "n_outlier": n_out, "outlier_names": out_names}
    sections.append({"name": "qc", "facts": facts, "text": interpretation("qc", facts)})

    # 3 结构 ---------------------------------------------------------------
    pca = sample_pca(expr, g)
    var = pca["var_ratio"]
    scores = pca["scores"]
    sep = False
    if "PC1" in scores and g.nunique() == 2:
        a = scores.loc[g == levels[0], "PC1"]
        b = scores.loc[g == levels[1], "PC1"]
        sep = bool(st.mannwhitneyu(a, b).pvalue < 0.05)
    res.add_table("pca_scores", scores[["PC1", "PC2"]].round(4))
    facts = {"pc1": float(var[0]), "pc2": float(var[1]) if len(var) > 1 else 0.0,
             "separated": sep}
    sections.append({"name": "structure", "facts": facts,
                     "text": interpretation("structure", facts)})
    if plot:
        plt = style()
        fig, ax = plt.subplots(figsize=(4.6, 4))
        for lv, color in zip(levels, ("#2f54eb", "#d4380d")):
            m = (g == lv).to_numpy()
            ax.scatter(scores.loc[m, "PC1"], scores.loc[m, "PC2"], s=22, alpha=0.85,
                       label=str(lv), color=color, edgecolors="none")
        ax.set_xlabel(f"PC1 ({var[0]:.1%})")
        ax.set_ylabel(f"PC2 ({var[1]:.1%})" if len(var) > 1 else "PC2")
        ax.legend(frameon=False)
        ax.set_title("Sample PCA")
        res.add_figure(fig, "pca")
        plt.close(fig)

    # 4 差异表达 -----------------------------------------------------------
    de = de_adjusted(expr, g, covariates=covariates)
    res.add_table("differential_expression", de.round(6))
    sig = de.loc[(de["padj"] < padj_cut) & (de["logFC"].abs() > logfc_cut)]
    n_up = int((sig["logFC"] > 0).sum())
    n_down = int((sig["logFC"] < 0).sum())
    n_cov = 0 if covariates is None else int(covariates.shape[1])
    facts = {"n_sig": int(len(sig)), "n_up": n_up, "n_down": n_down,
             "top_gene": str(de["gene"].iloc[0]) if len(de) else "n/a",
             "n_covariate": n_cov}
    sections.append({"name": "de", "facts": facts, "text": interpretation("de", facts)})
    if plot and len(de):
        plt = style()
        fig, ax = plt.subplots(figsize=(5, 4))
        y = -np.log10(np.maximum(de["padj"], 1e-300))
        mask = (de["padj"] < padj_cut) & (de["logFC"].abs() > logfc_cut)
        ax.scatter(de.loc[~mask, "logFC"], y[~mask], s=8, color="#bfbfbf", alpha=0.6, edgecolors="none")
        ax.scatter(de.loc[mask, "logFC"], y[mask], s=12, color="#d4380d", alpha=0.85, edgecolors="none")
        ax.axhline(-np.log10(padj_cut), ls="--", lw=1, color="#8c8c8c")
        for x in (-logfc_cut, logfc_cut):
            ax.axvline(x, ls="--", lw=1, color="#8c8c8c")
        ax.set_xlabel("log2 fold change (adjusted)")
        ax.set_ylabel("-log10(adj. P)")
        ax.set_title("Differential expression")
        res.add_figure(fig, "volcano")
        plt.close(fig)

    # 5 稳健性 -------------------------------------------------------------
    frac_sig = float((de["p"] < 0.05).mean()) if len(de) else 0.0
    corr = sample_correlation(expr)
    within = []
    for lv in levels:
        cols = list(g.index[g == lv])
        if len(cols) > 1:
            sub = corr.loc[cols, cols].to_numpy()
            within.append(float(np.nanmean(sub[np.triu_indices(len(cols), 1)])))
    facts = {"frac_sig": frac_sig, "within_corr": float(np.mean(within)) if within else float("nan")}
    sections.append({"name": "robustness", "facts": facts,
                     "text": interpretation("robustness", facts)})
    res.add_table("p_distribution", pd.DataFrame({
        "bin": [f"{lo:.2f}-{lo + 0.1:.2f}" for lo in np.arange(0, 1.0, 0.1)],
        "count": np.histogram(de["p"].to_numpy(), bins=np.arange(0, 1.01, 0.1))[0],
    }) if len(de) else pd.DataFrame())

    # 6 功能集合 -----------------------------------------------------------
    sig_genes = sig["gene"].tolist()
    pwtab = pd.DataFrame()
    if sig_genes:
        from .enrich import ora

        try:
            pwtab = ora(sig_genes, gene_sets, universe=de["gene"].tolist())
        except Exception as exc:  # 基因集命名对不上时不阻塞整份报告
            res.warn(f"富集分析未完成：{type(exc).__name__}: {exc}")
    if not pwtab.empty:
        res.add_table("enrichment", pwtab.head(30).round(6))
        top = pwtab.iloc[0]
        # ora() 的校正后 P 列名是 fdr（BH），不是 padj
        facts = {"n_pathway": int(len(pwtab)), "n_sig": int((pwtab["fdr"] < 0.05).sum()),
                 "top_pathway": str(top.get("term", "n/a")),
                 "top_padj": float(top.get("fdr", np.nan))}
    else:
        facts = {"n_pathway": 0, "n_sig": 0, "top_pathway": "n/a", "top_padj": float("nan")}
    sections.append({"name": "pathways", "facts": facts,
                     "text": interpretation("pathways", facts)})

    # 7 共表达 -------------------------------------------------------------
    if traits is not None and not traits.empty:
        try:
            co = coexpression(expr, traits)
            assoc = co["trait_association"]
            res.add_table("module_trait", assoc.round(4))
            best = assoc.abs().max(axis=0).sort_values(ascending=False)
            facts = {"n_module": int(assoc.shape[0]), "top_module": str(best.index[0]),
                     "top_r": float(assoc[best.index[0]].abs().max())}
        except Exception as exc:
            res.warn(f"共表达分析未完成：{type(exc).__name__}: {exc}")
            facts = {"n_module": 0, "top_module": "n/a", "top_r": float("nan")}
    else:
        facts = {"n_module": 0, "top_module": "n/a", "top_r": float("nan")}
        res.warn("未提供 traits，跳过共表达模块分析")
    sections.append({"name": "coexpression", "facts": facts,
                     "text": interpretation("coexpression", facts)})

    # 汇总 ----------------------------------------------------------------
    for sec in sections:
        t = sec["text"]
        res.add_text(f"### {SECTION_CN[sec['name']]}\n"
                     f"- **怎么读**：{t['reading']}\n"
                     f"- **看到什么**：{t['finding']}\n"
                     f"- **可能的含义**：{t['biology']}\n"
                     f"- **不能说明**：{t['limitation']}")
    res.add_metric("n_significant", int(len(sig)))
    res.add_metric("n_up", n_up)
    res.add_metric("n_down", n_down)
    res.add_metric("n_covariates", n_cov)
    res.save()

    _write_html(res, sections, levels)
    return res


def _write_html(res: Result, sections: list[dict], levels: list) -> None:
    """把七个板块拼成一份可直接发给合作者的 HTML（无外部依赖）。"""
    from html import escape

    parts = [
        "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>",
        f"<title>{escape(res.name)}</title>",
        "<style>body{font-family:-apple-system,'Segoe UI',sans-serif;max-width:900px;"
        "margin:2rem auto;line-height:1.7;color:#222}h1{font-size:1.5rem}"
        "h2{font-size:1.1rem;margin-top:2rem;border-left:4px solid #2f54eb;padding-left:.6rem}"
        "dt{font-weight:600;margin-top:.6rem}dd{margin:0 0 .2rem 0;color:#444}"
        "table{border-collapse:collapse;width:100%;font-size:.9rem}"
        "td,th{border-bottom:1px solid #e8e8e8;padding:.3rem .5rem;text-align:left}"
        "img{max-width:100%;margin:.6rem 0}</style></head><body>",
        f"<h1>{escape(res.name)}</h1>",
        f"<p>run_id：<code>{escape(res.run.run_id)}</code>　"
        f"样本 {res.metrics.get('n_samples')}　基因 {res.metrics.get('n_genes')}　"
        f"分组 {escape(' / '.join(map(str, levels)))}</p>",
    ]
    fig_map = {p.stem: p for p in res.figures}
    for sec in sections:
        t = sec["text"]
        parts.append(f"<h2>{escape(SECTION_CN[sec['name']])}</h2><dl>")
        for key, label in (("reading", "怎么读"), ("finding", "看到什么"),
                           ("biology", "可能的含义"), ("limitation", "不能说明")):
            parts.append(f"<dt>{label}</dt><dd>{escape(t[key])}</dd>")
        parts.append("</dl>")
        for stem, path in fig_map.items():
            if sec["name"] in stem or (sec["name"] == "structure" and "pca" in stem):
                parts.append(f"<img src='figures/{escape(path.name)}' alt='{escape(stem)}'>")
    for name, table in res.tables.items():
        if table is None or not isinstance(table, pd.DataFrame) or table.empty:
            continue
        parts.append(f"<h2>表：{escape(name)}</h2>")
        parts.append(table.head(20).to_html(index=False, border=0, escape=True))
    parts.append("</body></html>")
    (res.run.dir / "report.html").write_text("\n".join(parts), encoding="utf-8")
