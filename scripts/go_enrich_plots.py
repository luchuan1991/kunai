# -*- coding: utf-8 -*-
"""
GO 富集结果出图（对齐 CNSknowall 版式：柱状图 / 气泡图 / 网络图 / 圈图）

输入：data/go_enrich/GO_enrichment_result.xlsx
输出：GO_enrichment_panel.png/.pdf/.svg  +  单图 fig1_bar / fig2_dot / fig3_cnet / fig4_circle

配色采用 ggsci NPG（与 CNSknowall 一致）：BP 红 / CC 蓝 / MF 绿
"""

import os
import textwrap

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Wedge

BASE = r"D:/kunai/data/go_enrich"
XLSX = os.path.join(BASE, "GO_enrichment_result.xlsx")

C = {"BP": "#E64B35", "CC": "#4DBBD5", "MF": "#00A087"}
ORDER = ["BP", "CC", "MF"]
plt.rcParams.update({
    "font.family": "Arial" if "Arial" in [f.name for f in matplotlib.font_manager.fontManager.ttflist] else "DejaVu Sans",
    "font.size": 9,
    "axes.linewidth": 0.9,
    "axes.edgecolor": "#333333",
    "pdf.fonttype": 42,
    "svg.fonttype": "none",
})

MIN_COUNT = 2          # 出图最小命中基因数（单基因 term 不进图，保留在表中）
TOPN_BAR = 20          # 柱状图 / 气泡图 term 数（与网站一致）
TOPN_NET = 5           # 网络图 term 数（与网站一致）
TOPN_CIRC = 10         # 圈图 term 数（过多会导致标签不可读）


def wrap(s, width=42):
    return "\n".join(textwrap.wrap(s, width))


def load():
    res = pd.read_excel(XLSX, sheet_name="ALL")
    res["logP"] = -np.log10(res["pvalue"])
    res["Count"] = res["GeneRatio"].str.split("/").str[0].astype(int)
    res["n_fg"] = res["GeneRatio"].str.split("/").str[1].astype(int)
    res["GeneRatio_num"] = res["Count"] / res["n_fg"]
    res["Ontology"] = pd.Categorical(res["Ontology"], ORDER, ordered=True)
    return res


def pick(res, topn, by="pvalue"):
    """按 ont 轮转取 top（保证三类都有代表），不足则按全局补足"""
    r = res[res["Count"] >= MIN_COUNT].sort_values(by)
    per = max(1, topn // 3)
    sel = []
    for ont in ORDER:
        sel.append(r[r["Ontology"] == ont].head(per))
    out = pd.concat(sel).drop_duplicates(subset="GOID")
    if len(out) < topn:
        rest = r[~r["GOID"].isin(out["GOID"])].head(topn - len(out))
        out = pd.concat([out, rest])
    out = out.sort_values(["Ontology", "pvalue"])
    return out.head(topn).reset_index(drop=True)


# ---------------------------------------------------------------- fig1 柱状图
def fig_bar(ax, d):
    d = d.iloc[::-1].reset_index(drop=True)
    y = np.arange(len(d))
    ax.barh(y, d["logP"], color=[C[o] for o in d["Ontology"]], height=0.72,
            edgecolor="#222222", linewidth=0.35)
    ax.set_yticks(y)
    ax.set_yticklabels([wrap(t, 38) for t in d["Description"]], fontsize=7.2)
    ax.set_xlabel(r"$-\log_{10}(P\ \mathrm{value})$", fontsize=9)
    ax.set_title("GO enrichment — top terms", fontsize=10.5, pad=8, loc="left", weight="bold")
    for yi, v, cnt in zip(y, d["logP"], d["Count"]):
        ax.text(v + max(d["logP"]) * 0.01, yi, str(int(cnt)), va="center", fontsize=6.5, color="#444444")
    ax.set_xlim(0, max(d["logP"]) * 1.12)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    ax.grid(axis="x", ls=":", lw=0.6, color="#bbbbbb", alpha=0.7)
    ax.set_axisbelow(True)
    ax.legend(handles=[Patch(facecolor=C[o], edgecolor="#222222", lw=0.35, label=o) for o in ORDER],
              loc="lower right", frameon=False, fontsize=8, title=None)


# ---------------------------------------------------------------- fig2 气泡图
def fig_dot(ax, d):
    d = d.iloc[::-1].reset_index(drop=True)
    y = np.arange(len(d))
    x = d["GeneRatio_num"] * 100
    sizes = 18 + (d["Count"] / d["Count"].max()) * 190
    sc = ax.scatter(x, y, s=sizes, c=d["p.adjust"], cmap="RdYlBu_r",
                    norm=matplotlib.colors.LogNorm(vmin=max(d["p.adjust"].min(), 1e-12),
                                                   vmax=d["p.adjust"].max()),
                    edgecolor="#333333", linewidth=0.5, alpha=0.92, zorder=3)
    ax.set_yticks(y)
    ax.set_yticklabels([wrap(t, 38) for t in d["Description"]], fontsize=7.2)
    ax.set_xlabel("Gene ratio (%)", fontsize=9, labelpad=4)
    ax.set_title("GO enrichment — bubble plot", fontsize=10.5, pad=8, loc="left", weight="bold")
    ax.set_xlim(0, max(x) * 1.15)
    ax.grid(ls=":", lw=0.6, color="#bbbbbb", alpha=0.7)
    ax.set_axisbelow(True)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    cb = plt.colorbar(sc, ax=ax, fraction=0.032, pad=0.03)
    cb.set_label("adjusted $P$", fontsize=8)
    cb.ax.tick_params(labelsize=7)
    ax.text(0.99, 0.015, "size = gene count", transform=ax.transAxes,
            ha="right", va="bottom", fontsize=6.2, color="#888888")


# ---------------------------------------------------------------- fig3 网络图
def fig_cnet(ax, d):
    """term–gene 二分网络（top5 term），term 节点居左，基因节点居右弧线排布"""
    d = d.sort_values("pvalue").head(TOPN_NET).reset_index(drop=True)
    genes = sorted({g for s in d["geneID"] for g in s.split("/")})
    ny = np.linspace(0.06, 0.94, len(d))[::-1]
    gy = np.linspace(0.02, 0.98, len(genes))[::-1]
    tx, gx = 0.22, 0.84
    Yt = {t: ny[i] for i, t in enumerate(d["Description"])}
    Yg = {g: gy[i] for i, g in enumerate(genes)}
    for _, row in d.iterrows():
        for g in row["geneID"].split("/"):
            ax.plot([tx, gx], [Yt[row["Description"]], Yg[g]], color=C[row["Ontology"]],
                    lw=0.65, alpha=0.55, zorder=1)
    for _, row in d.iterrows():
        cl = C[row["Ontology"]]
        ax.scatter(tx, Yt[row["Description"]], s=90 + row["Count"] * 26, c=cl,
                   edgecolor="#222222", lw=0.6, zorder=3, alpha=0.95)
        ax.text(tx - 0.035, Yt[row["Description"]], wrap(row["Description"], 26),
                ha="right", va="center", fontsize=6.6)
    for g in genes:
        ax.scatter(gx, Yg[g], s=42, c="#FFFFFF", edgecolor="#444444", lw=0.7, zorder=3)
        ax.text(gx + 0.028, Yg[g], g, ha="left", va="center", fontsize=6.4, style="italic")
    ax.set_xlim(0, 1.16)
    ax.set_ylim(-0.02, 1.0)
    ax.axis("off")
    ax.set_title("GO enrichment — term–gene network (top 5)", fontsize=10.5, pad=4, loc="left", weight="bold")


# ---------------------------------------------------------------- fig4 圈图
def _radial_text(ax, r, deg, txt, fs, outward=True, color="#222222", style="normal"):
    """在极坐标 (r, deg) 处沿半径排布文字，自动翻转保证正立可读"""
    d = (deg + 180) % 360 - 180
    if outward:
        rot, ha = d, "left"
        if d > 90 or d < -90:
            rot, ha = d + 180, "right"
    else:
        rot = (d + 180 + 180) % 360 - 180
        if -90 <= rot <= 90:
            rot, ha = rot, "left"
        else:
            rot, ha = (rot - 180 + 180) % 360 - 180, "right"
    a = np.deg2rad(deg)
    ax.text(r * np.cos(a), r * np.sin(a), txt, rotation=rot, rotation_mode="anchor",
            ha=ha, va="center", fontsize=fs, color=color, style=style)


def fig_circle(ax, d, genes_all):
    """外环 gene、内环 term 的环形图（GOChord 风格），term 名称沿半径朝内"""
    d = d.sort_values("pvalue").head(TOPN_CIRC).reset_index(drop=True)
    genes = [g for g in genes_all if any(g in s.split("/") for s in d["geneID"])]
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_xlim(-1.60, 1.60)
    ax.set_ylim(-1.50, 1.58)

    # ---- 外环：gene，等分
    n = len(genes)
    step = 360 / n
    g_ang = {}
    for j, g in enumerate(genes):
        a0 = 90 - j * step
        g_ang[g] = a0 - step / 2
        ax.add_patch(Wedge((0, 0), 1.14, a0 - step + 0.03, a0, width=0.15,
                           facecolor="#EDEDED", edgecolor="#8C8C8C", lw=0.45))
        _radial_text(ax, 1.17, g_ang[g], g, 5.4, outward=True, style="italic")

    # ---- 内环：term，弧宽 ∝ -log10P，名称朝圆心
    w = d["logP"].values
    total = w.sum()
    t_ang = {}
    start = 90.0
    for i, row in d.iterrows():
        span = 360 * w[i] / total
        t_ang[row["GOID"]] = start - span / 2
        ax.add_patch(Wedge((0, 0), 0.86, start - span + 0.6, start - 0.6, width=0.22,
                           facecolor=C[row["Ontology"]], edgecolor="white", lw=1.0))
        _radial_text(ax, 0.60, t_ang[row["GOID"]],
                     textwrap.shorten(row["Description"], 40, placeholder="…"),
                     5.1, outward=False)
        start -= span

    # ---- 连线：term 弧 → 命中 gene
    for _, row in d.iterrows():
        a1 = np.deg2rad(t_ang[row["GOID"]])
        for g in row["geneID"].split("/"):
            b = np.deg2rad(g_ang[g])
            ax.plot([0.86 * np.cos(a1), 0.99 * np.cos(b)], [0.86 * np.sin(a1), 0.99 * np.sin(b)],
                    color=C[row["Ontology"]], lw=0.55, alpha=0.55, zorder=1)

    ax.set_title("GO enrichment — circle plot", fontsize=10.5, pad=2, loc="left", weight="bold")
    ax.legend(handles=[Patch(facecolor=C[o], edgecolor="none", label=o) for o in ORDER],
              loc="lower center", bbox_to_anchor=(0.5, -0.02), ncol=3, frameon=False, fontsize=7.5)


def main():
    res = load()
    genes_all = sorted({g for s in res["geneID"] for g in s.split("/")})
    d_bar = pick(res, TOPN_BAR)

    # 四联图（与网站 2×2 布局一致）
    fig, axes = plt.subplots(2, 2, figsize=(14.0, 12.6), gridspec_kw=dict(wspace=0.42, hspace=0.20,
                                                                    width_ratios=[1, 1.02]))
    fig_bar(axes[0, 0], d_bar)
    fig_dot(axes[0, 1], d_bar)
    fig_cnet(axes[1, 0], d_bar)
    fig_circle(axes[1, 1], d_bar, genes_all)
    fig.text(0.01, 0.005, "Hypergeometric test; BH-FDR; background = 20,188 human Swiss-Prot genes (GO Consortium, 2026-11); numbers on bars / bubble size = gene count",
             fontsize=6.5, color="#666666")
    for ext, dpi in [("png", 600), ("pdf", None), ("svg", None)]:
        p = os.path.join(BASE, f"GO_enrichment_panel.{ext}")
        fig.savefig(p, dpi=dpi or 300, bbox_inches="tight", facecolor="white")
        print("[out]", p)
    plt.close(fig)

    # 单图
    for name, fn in [("fig1_bar", fig_bar), ("fig2_dot", fig_dot)]:
        f, a = plt.subplots(figsize=(6.4, 6.9))
        fn(a, d_bar)
        f.tight_layout()
        f.savefig(os.path.join(BASE, f"{name}.png"), dpi=600, bbox_inches="tight", facecolor="white")
        f.savefig(os.path.join(BASE, f"{name}.pdf"), bbox_inches="tight", facecolor="white")
        plt.close(f)
        print("[out]", name)

    f, a = plt.subplots(figsize=(7.6, 6.2))
    fig_cnet(a, d_bar)
    f.tight_layout()
    f.savefig(os.path.join(BASE, "fig3_cnet.png"), dpi=600, bbox_inches="tight", facecolor="white")
    f.savefig(os.path.join(BASE, "fig3_cnet.pdf"), bbox_inches="tight", facecolor="white")
    plt.close(f)

    f, a = plt.subplots(figsize=(7.6, 7.6))
    fig_circle(a, d_bar, genes_all)
    f.tight_layout()
    f.savefig(os.path.join(BASE, "fig4_circle.png"), dpi=600, bbox_inches="tight", facecolor="white")
    f.savefig(os.path.join(BASE, "fig4_circle.pdf"), bbox_inches="tight", facecolor="white")
    plt.close(f)
    print("[out] fig4_circle")


if __name__ == "__main__":
    main()
