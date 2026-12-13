# -*- coding: utf-8 -*-
"""
本地复现 KSEA 激酶底物富集分析（对齐 CNSknowall / KSEAapp::KSEA.Scores 口径）

参考底物库：KSEAapp 内置 KSData（PhosphoSitePlus 实验证据 + NetworKIN 预测，19757 条）
算法（Casado et al. 2013 Sci Signal 6:rs6；Wiredja et al. 2017 Bioinformatics）：
    log2FC   = log2(|FC|)
    mS       = 该激酶所有底物位点 log2FC 的均值
    m        = 该激酶匹配到的底物位点数
    m_all    = 全部输入位点 log2FC 均值；sd_all = 全部输入位点 log2FC 标准差
    Enrichment = mS / |m_all|
    z        = (mS - m_all) * sqrt(m) / sd_all
    p        = pnorm(-|z|)   （单尾）
    FDR      = BH

用法：python ksea_local.py
"""

import os

import numpy as np
import pandas as pd
from scipy.stats import norm

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, "data", "enrichment", "ksea")
PX_FILE = os.path.join(ROOT, "data", "enrichment", "KSEA富集.xlsx")
KS_FILE = os.path.join(BASE, "PSP_NetworKIN_Kinase_Substrate_Dataset_July2016.csv")

# ---- 参数（对应平台面板） ----
DATABASE = "PhosphoSitePlus + NetworKIN"   # 或 "PhosphoSitePlus"
NETWORKIN_CUTOFF = 2.0                     # NetworKIN 预测打分阈值
P_CUTOFF = 0.05                            # 显著性阈值（用于图上着色/筛选）
M_CUTOFF = 5                               # 激酶最少底物数
TOP_N = 20                                 # 显示 top 数量


def bh_fdr(p):
    """Benjamini-Hochberg，等价 R 的 p.adjust(method='fdr')"""
    p = np.asarray(p, dtype=float)
    n = p.size
    order = np.argsort(p)
    ranked = p[order] * n / (np.arange(n) + 1)
    ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty(n)
    out[order] = np.clip(ranked, 0, 1)
    return out


def load_px(path):
    """读入磷酸化组学结果，展开多残基肽段，返回 (逐位点表, 全表 log2FC 统计)"""
    px = pd.read_excel(path) if path.lower().endswith(("xlsx", "xls")) else pd.read_csv(path, sep=None, engine="python")
    px.columns = [str(c).strip() for c in px.columns]
    need = ["Protein", "Gene", "Peptide", "Residue.Both", "p", "FC"]
    missing = [c for c in need if c not in px.columns]
    if missing:
        raise ValueError(f"输入缺少必需列：{missing}（需按 Protein/Gene/Peptide/Residue.Both/p/FC 顺序）")
    px = px[need].copy()

    # 一个肽段命中多个位点（分号分隔）时拆成多行
    multi = px[px["Residue.Both"].astype(str).str.contains(";")]
    if len(multi):
        rows = []
        for _, r in multi.iterrows():
            for rsd in str(r["Residue.Both"]).split(";"):
                rows.append({**r.to_dict(), "Residue.Both": rsd.strip()})
        px = pd.concat([px[~px.index.isin(multi.index)], pd.DataFrame(rows)], ignore_index=True)

    px["log2FC"] = np.log2(np.abs(pd.to_numeric(px["FC"], errors="coerce")))
    px = px.dropna(subset=["log2FC"]).reset_index(drop=True)
    px = px.rename(columns={"Gene": "SUB_GENE", "Residue.Both": "SUB_MOD_RSD"})
    return px


def ksea_scores(px, ks):
    """核心计算：返回 (激酶打分表, 激酶-底物连接表)"""
    mean_all = px["log2FC"].mean()
    sd_all = px["log2FC"].std(ddof=1)

    # 底物位点去重：同一 (kinase, substrate, site, source) 取 log2FC 均值
    ds = ks.merge(px[["SUB_GENE", "SUB_MOD_RSD", "log2FC", "p", "FC", "Peptide"]],
                  on=["SUB_GENE", "SUB_MOD_RSD"], how="inner")
    links = (ds.groupby(["GENE", "SUB_GENE", "SUB_MOD_RSD", "Source"], as_index=False)
               .agg(log2FC=("log2FC", "mean"), p=("p", "first"), FC=("FC", "first")))
    links = links.rename(columns={"GENE": "Kinase.Gene", "SUB_GENE": "Substrate.Gene",
                                  "SUB_MOD_RSD": "Substrate.Mod"})

    g = links.groupby("Kinase.Gene")["log2FC"]
    sc = pd.DataFrame({
        "Kinase.Gene": g.mean().index,
        "mS": g.mean().values,
        "m": g.size().values,
    })
    sc["Enrichment"] = sc["mS"] / abs(mean_all)
    sc["z.score"] = (sc["mS"] - mean_all) * np.sqrt(sc["m"]) / sd_all
    sc["p.value"] = norm.cdf(-np.abs(sc["z.score"]))
    sc["FDR"] = bh_fdr(sc["p.value"])
    sc = sc.sort_values("z.score", ascending=False).reset_index(drop=True)
    return sc, links


def main():
    ks_all = pd.read_csv(KS_FILE, encoding="utf-8-sig", low_memory=False)
    ks_all["networkin_score"] = pd.to_numeric(ks_all["networkin_score"], errors="coerce")

    if DATABASE == "PhosphoSitePlus + NetworKIN":
        ks = ks_all[ks_all["networkin_score"].fillna(np.inf) >= NETWORKIN_CUTOFF]
    else:
        ks = ks_all[ks_all["Source"] == "PhosphoSitePlus"]

    px = load_px(PX_FILE)
    print(f"输入位点 {len(px)} 个，涉及基因 {px['SUB_GENE'].nunique()} 个")
    print(f"参考底物库 {DATABASE}: {len(ks)} 条")

    sc, links = ksea_scores(px, ks)
    print(f"匹配到激酶 {len(sc)} 个；m>={M_CUTOFF} 的 {int((sc['m'] >= M_CUTOFF).sum())} 个")

    # ---- 输出表格 ----
    out_xlsx = os.path.join(BASE, "KSEA_result.xlsx")
    with pd.ExcelWriter(out_xlsx, engine="openpyxl") as w:
        sc.to_excel(w, sheet_name="KSEA Kinase Scores", index=False)
        links.to_excel(w, sheet_name="Kinase-Substrate Links", index=False)
    print("表格已写:", out_xlsx)

    plot_bar(sc, os.path.join(BASE, "KSEA_barplot"))
    print(sc[sc["m"] >= M_CUTOFF].head(TOP_N).to_string(index=False))
    return sc, links


def plot_bar(sc, out_prefix, x_field="z.score"):
    """横向条形图，配色/布局对齐平台截图：正值红、负值紫，右侧竖直色标"""
    import matplotlib as mpl
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm

    mpl.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "axes.unicode_minus": False,
    })

    d = sc[sc["m"] >= M_CUTOFF].copy()
    half = max(TOP_N // 2, 1)
    top = pd.concat([d.nlargest(half, x_field), d.nsmallest(half, x_field)])
    top = top.drop_duplicates("Kinase.Gene").sort_values(x_field, ascending=False)

    cmap = LinearSegmentedColormap.from_list("ksea", ["#7A6CE0", "#FFFFFF", "#D6473A"])
    vmax = max(abs(top[x_field].min()), abs(top[x_field].max()))
    norm = TwoSlopeNorm(vmin=-vmax, vcenter=0, vmax=vmax)
    colors = [cmap(norm(v)) for v in top[x_field]]

    h = max(3.2, 0.34 * len(top) + 1.2)
    fig, ax = plt.subplots(figsize=(6.4, h), dpi=300)
    y = np.arange(len(top))
    ax.barh(y, top[x_field], color=colors, edgecolor="none", height=0.72)
    ax.set_yticks(y)
    ax.set_yticklabels(top["Kinase.Gene"], fontsize=9)
    ax.invert_yaxis()
    ax.set_xlabel(x_field.replace("z.score", "Kinase z-score"), fontsize=10)
    ax.set_ylabel("Kinase Gene", fontsize=10)
    ax.axvline(0, color="#333333", lw=0.8)
    ax.grid(axis="x", color="#E6E6E6", lw=0.6)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(labelsize=8.5)

    sm = mpl.cm.ScalarMappable(norm=norm, cmap=cmap)
    cb = fig.colorbar(sm, ax=ax, fraction=0.03, pad=0.02)
    cb.set_label("Z-score", fontsize=8)
    cb.ax.tick_params(labelsize=7.5)
    cb.outline.set_visible(False)

    fig.tight_layout()
    for ext in ("png", "pdf", "svg", "tiff"):
        kw = {"pil_kwargs": {"compression": "tiff_lzw"}} if ext == "tiff" else {}
        fig.savefig(f"{out_prefix}.{ext}", dpi=600, bbox_inches="tight",
                    facecolor="white", **kw)
    plt.close(fig)
    print("图已写:", out_prefix + ".{png,pdf,svg,tiff}")


if __name__ == "__main__":
    main()
