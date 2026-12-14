"""基因组与肿瘤队列的表格分析。"""
import numpy as np
import pandas as pd
from scipy.stats import hypergeom
from ..microbiome_core import bh_fdr
from .clinical import decompose


def pathway(df, ax):
    if df.gene.duplicated().any() or not set(df.hit).issubset({0, 1}) or df.hit.nunique() != 2:
        raise ValueError("背景每个基因一行，hit 应包含 0 和 1")
    data = df.assign(pathway=df.pathways.str.split("|", regex=False)).explode("pathway")
    data = data[data.pathway != "-"].drop_duplicates(["gene", "pathway"])
    rows = []
    for name, part in data.groupby("pathway"):
        k = part.hit.sum()
        p = hypergeom.sf(k-1, len(df), df.hit.sum(), len(part))
        rows.append((name, len(part), k, p, "|".join(part.loc[part.hit == 1, "gene"].astype(str))))
    if not rows:
        raise ValueError("请提供通路成员关系")
    table = pd.DataFrame(rows, columns=["pathway", "size", "hits", "p", "genes"])
    table["FDR"] = bh_fdr(table.p)
    table = table.sort_values("p")
    top = table.head(15).iloc[::-1]
    ax.barh(top.pathway, -np.log10(np.maximum(top.FDR, 1e-300)))
    ax.set_xlabel("−log10 FDR")
    return f"超几何检验与 BH 校正 · 背景 {len(df)} 个基因 · {len(table)} 条通路", {"通路": table}


def clone(df, ax):
    from scipy.cluster.hierarchy import linkage, cut_tree
    from scipy.spatial.distance import pdist
    if ((df.purity<=0) | (df.purity>1) | (df["copy"]<df.multiplicity) | (df.multiplicity<=0)).any():
        raise ValueError("核对纯度、拷贝数和突变拷贝数")
    raw = df.vaf * (df.purity*df["copy"] + 2*(1-df.purity)) / (df.purity*df.multiplicity)
    matrix = df.assign(ccf=raw.clip(0, 1)).pivot(index="variant", columns="time", values="ccf")
    if matrix.isna().any().any() or min(matrix.shape)<2 or np.ptp(matrix.to_numpy(), axis=0).max()==0:
        raise ValueError("至少两个不同变异，且每个变异需要完整的多时点数据")
    from sklearn.metrics import silhouette_score
    tree = linkage(pdist(matrix), method="average")
    labels = np.arange(len(matrix))
    if len(matrix) > 2:
        candidates = cut_tree(tree, n_clusters=list(range(2, min(6, len(matrix)-1)+1)))
        labels = max(candidates.T, key=lambda g: silhouette_score(matrix, g))
    profiles = matrix.groupby(labels+1).mean()
    for group, row in profiles.iterrows():
        ax.plot(row.index, row.values, "o-", label=f"C{group}")
    ax.set(xlabel="Time", ylabel="Mean CCF", ylim=(0, 1.05))
    ax.legend()
    return f"纯度与拷贝数校正 · 层次聚类得到 {len(profiles)} 组轨迹 · 超界截断 {sum(raw>1)} 条", {
        "变异归组": matrix.assign(cluster=labels+1).reset_index(),
        "克隆均值": profiles.rename_axis("cluster").reset_index()}


def density(df, ax):
    if (df.groupby("chrom").length.nunique()>1).any() or ((df.position<1)|(df.position>df.length)).any():
        raise ValueError("每条染色体长度应一致，位置应在 1 到染色体长度之间")
    fig = ax.figure
    ax.remove()
    ax = fig.add_subplot(projection="polar")
    rows = []
    start = 0
    total = df.groupby("chrom").length.first().sum()
    for chrom, part in df.groupby("chrom"):
        length = part.length.iloc[0]
        bins = np.linspace(0, length, 11)
        counts = np.histogram(part.position-.5, bins=bins)[0]
        width = 2*np.pi*length/total/10
        theta = start + width*(np.arange(10)+.5)
        values = counts*1e6/(length/10)
        ax.bar(theta, values, width=width*.9)
        rows.extend(zip([chrom]*10, bins[:-1], bins[1:], counts, values))
        start += width*10
    ax.set_xticks([])
    ax.set_yticks([])
    lengths = df.groupby("chrom").length.first()
    for chrom, mid in (lengths.cumsum()-.5*lengths).items():
        ax.text(2*np.pi*mid/total, ax.get_ylim()[1]*1.08, str(chrom), ha="center")
    return "每条染色体分 10 个等宽窗口 · 单位为变异数 / Mb", {
        "窗口密度": pd.DataFrame(rows, columns=["chrom", "start0", "end", "count", "per_Mb"])}


def run(key, df, ax):
    if key == "genome-circos":
        return density(df, ax)
    if key == "tb-signature":
        return decompose(df, ax, signatures=True)
    if key == "tb-pathway":
        return pathway(df, ax)
    if key == "tt_tv":
        pair = df.ref.str.upper()+df.alt.str.upper()
        if not pair.str.fullmatch("[ACGT]{2}").all() or (pair.str[0]==pair.str[1]).any():
            raise ValueError("ref、alt 需要不同的单碱基")
        transitions = pair.isin(["AG", "GA", "TC", "CT"])
        table = df.assign(Ti=transitions, Tv=~transitions).groupby("sample")[["Ti", "Tv"]].sum()
        table["Ti/Tv"] = table.Ti / table.Tv.replace(0, np.nan)
        table[["Ti", "Tv"]].head(25).plot.bar(ax=ax, rot=45)
        return "逐样本计算转换和颠换 · 分母为零时比值留空", {"替换类型": table.reset_index()}
    if key in {"vaf", "tb-clone"}:
        if ((df.depth <= 0) | (df.alt_count < 0) | (df.alt_count > df.depth)).any():
            raise ValueError("深度须为正，变异读段数应在零与深度之间")
        df["vaf"] = df.alt_count/df.depth
        if key == "tb-clone":
            return clone(df, ax)
        ax.hist(df.vaf, bins=np.linspace(0, 1, 21))
        ax.set(xlabel="VAF", ylabel="Count")
        return f"{len(df)} 条变异 · VAF 中位数 {df.vaf.median():.3f}", {"逐位点": df}
    if key == "tb-cnv":
        matrix = df.pivot_table(index="gene", columns="sample", values="log2", aggfunc="median")
        top = matrix.iloc[:30, :30]
        im = ax.imshow(top.to_numpy(float), aspect="auto", cmap="RdBu_r", vmin=-1, vmax=1)
        ax.set_xticks(np.arange(top.shape[1]), top.columns, rotation=60)
        ax.set_yticks(np.arange(len(top)), top.index)
        ax.figure.colorbar(im, ax=ax, label="log2 ratio")
        counts = pd.DataFrame({"gain": (matrix>.3).sum(axis=1), "loss": (matrix<-.3).sum(axis=1)})
        return "基因水平 log2 比值中位数 · 增益 > 0.3，缺失 < −0.3 · 图示前 30×30", {
            "变异频次": counts.reset_index(), "基因矩阵": matrix.reset_index()}
    if key == "tb-fusion":
        if (df.reads<0).any():
            raise ValueError("支持读段数不能为负")
        table = df.groupby(["gene5", "gene3"]).agg(samples=("sample", "nunique"), reads=("reads", "sum"))
        table = table.sort_values("reads", ascending=False).reset_index()
        top = table.head(16).iloc[::-1]
        ax.barh(top.gene5.astype(str)+" → "+top.gene3.astype(str), top.reads)
        ax.set_xlabel("Supporting reads")
        return f"按方向汇总 {len(table)} 个融合对，按支持读段数排序", {"融合对": table}
    if not df.vaf.between(0, 1).all() or not df.rank_pct.between(0, 100).all() or (df.tpm<0).any():
        raise ValueError("核对已评分的候选表，百分位为 0–100，VAF 为 0–1，表达量非负")
    if df.duplicated(["sample", "candidate"]).any():
        raise ValueError("每个样本的候选编号应唯一")
    df["selected"] = (df.rank_pct<=2) & (df.tpm>=1) & (df.vaf>=.05)
    counts = df.groupby("sample").selected.agg(["size", "sum"]).reset_index()
    ax.bar(counts["sample"].astype(str), counts["sum"])
    ax.set_ylabel("Selected candidates")
    return "基于外部亲和力评分筛选 · rank ≤ 2%，TPM ≥ 1，VAF ≥ 0.05", {"候选汇总": counts, "逐条筛选": df}
