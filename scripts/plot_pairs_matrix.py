# -*- coding: utf-8 -*-
"""矩阵变量配对图（ggpairs 风格：4 变量两两配对矩阵）

复现平台卡片「矩阵变量配对图」：
  对角 = 单变量分布（连续变量密度曲线，分类变量柱图）
  下三角 = 散点（连续×连续）、箱线（分类×连续）、堆积柱（分类×分类）
  上三角 = 相关系数文字（连续×连续）、分组密度（分类×连续）、堆积柱（分类×分类）

输入：固定 4 列 —— 分类、连续、分类、连续。第 1 个分类变量用作颜色分组。

统计口径
  相关系数 Pearson r；星号 *** p<0.001, ** p<0.01, * p<0.05（未校正）
  组内相关按颜色分组分别给出，用于检验“关联是否被分组改变”

输出：output/矩阵变量配对图/
  矩阵变量配对图.{png,pdf,svg,tif}
  矩阵变量配对图结果.xlsx（描述统计 / 相关系数）
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

DATA_FILE = Path(__file__).resolve().parents[1] / "data/charts/scatter_line/矩阵变量配对图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/矩阵变量配对图")

PALETTES = [["#D64550", "#2E5F8A"],      # 第 1 个分类变量（颜色分组）
            ["#4C9F70", "#E0A030"],      # 第 2 个分类变量
            ["#7B4FA8", "#8C6D31"]]
DENS_COLOR = "#D64550"
FS = 7

plt.rcParams.update({
    "font.family": ["Arial", "Microsoft YaHei"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})


def stars(p: float) -> str:
    if not np.isfinite(p):
        return ""
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return ""


def corr_text(x: np.ndarray, y: np.ndarray, g: np.ndarray | None,
              levels: list[str], colors: dict[str, str]) -> list[tuple[str, str]]:
    """返回 [(文字, 颜色)] 列表：总体 + 各分组。"""
    out = []
    r, p = stats.pearsonr(x, y)
    out.append((f"Corr: {r:.3f}{stars(p)}", "#C62828"))
    if g is not None:
        for lv, color in colors.items():
            m = g == lv
            if m.sum() > 2:
                r2, p2 = stats.pearsonr(x[m], y[m])
                out.append((f"{lv}: {r2:.3f}{stars(p2)}", color))
    return out


def kde(v: np.ndarray, grid: np.ndarray) -> np.ndarray:
    v = v[np.isfinite(v)]
    if len(v) < 3 or v.std() == 0:
        return np.zeros_like(grid)
    return stats.gaussian_kde(v, bw_method="scott")(grid)


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    cols = list(df.columns[:4])
    kinds = ["cat" if df[c].dtype == object or df[c].nunique() <= 3 else "cont" for c in cols]

    # 颜色分组取第 1 个分类变量
    catvars = [c for c, k in zip(cols, kinds) if k == "cat"]
    cmap_all = {}
    for ci_, cv in enumerate(catvars):
        lv = list(dict.fromkeys(df[cv].astype(str)))
        pal = PALETTES[ci_ % len(PALETTES)]
        cmap_all[cv] = {v: pal[i % len(pal)] for i, v in enumerate(lv)}
    gcol = catvars[0]
    glevels = list(cmap_all[gcol])
    gmap = cmap_all[gcol]
    print(f"变量 {list(zip(cols, kinds))}；颜色分组 {gcol}: {glevels}；n = {len(df)}")

    rec = []
    for i, ci in enumerate(cols):
        for j, cj in enumerate(cols):
            if i < j and kinds[i] == "cont" and kinds[j] == "cont":
                r, p = stats.pearsonr(df[ci], df[cj])
                rec.append({"类型": "相关", "变量1": ci, "变量2": cj, "分组": "overall",
                            "r": round(float(r), 4), "p": float(p)})
                for lv in glevels:
                    m = df[gcol].astype(str) == lv
                    if m.sum() > 2:
                        r2, p2 = stats.pearsonr(df.loc[m, ci], df.loc[m, cj])
                        rec.append({"类型": "相关", "变量1": ci, "变量2": cj, "分组": lv,
                                    "r": round(float(r2), 4), "p": float(p2)})
    desc = df.describe().T.round(4).reset_index().rename(columns={"index": "变量"})
    print(pd.DataFrame(rec).to_string(index=False))

    # ---------------- 绘图
    n = len(cols)
    fig, axes = plt.subplots(n, n, figsize=(7.4, 7.4), facecolor="white")
    for i, ci in enumerate(cols):
        for j, cj in enumerate(cols):
            ax = axes[i][j]
            ki, kj = kinds[i], kinds[j]
            ax.set_facecolor("white")

            if i == j:                                        # ---------- 对角
                if ki == "cont":
                    v = df[cj].to_numpy(float)
                    grid = np.linspace(v.min(), v.max(), 256)
                    ax.fill_between(grid, kde(v, grid), color=DENS_COLOR, lw=0, alpha=0.95)
                    ax.plot(grid, kde(v, grid), color="#2B2B2B", lw=0.6)
                else:
                    cnt = df[cj].astype(str).value_counts()
                    ax.bar(range(len(cnt)), cnt.to_numpy(),
                           color=[cmap_all[cj].get(v, DENS_COLOR) for v in cnt.index],
                           edgecolor="#2B2B2B", lw=0.5, width=0.85)
                    ax.set_xticks(range(len(cnt)))
                    ax.set_xticklabels(cnt.index, fontsize=FS - 1)

            elif ki == "cont" and kj == "cont":               # ---------- 连续 × 连续
                if i > j:
                    g = df[gcol].astype(str).to_numpy()
                    for lv in glevels:
                        m = g == lv
                        ax.scatter(df.loc[m, cj], df.loc[m, ci], s=6,
                                   color=gmap[lv], alpha=0.8, lw=0, zorder=3)
                else:
                    texts = corr_text(df[cj].to_numpy(float), df[ci].to_numpy(float),
                                      df[gcol].astype(str).to_numpy(), glevels, gmap)
                    ys = np.linspace(0.78, 0.22, len(texts))
                    for (t, c), y0 in zip(texts, ys):
                        ax.text(0.5, y0, t, transform=ax.transAxes, ha="center",
                                va="center", fontsize=FS, color=c)

            elif {ki, kj} == {"cat", "cont"}:                 # ---------- 分类 × 连续
                cvar = ci if ki == "cat" else cj
                nvar = cj if ki == "cat" else ci
                lvls = list(dict.fromkeys(df[cvar].astype(str)))
                if i > j:                                     # 箱线
                    for k, lv in enumerate(lvls):
                        v = df.loc[df[cvar].astype(str) == lv, nvar].to_numpy(float)
                        bp = ax.boxplot(v, positions=[k], widths=0.55, patch_artist=True,
                                        showfliers=True, manage_ticks=False, zorder=3,
                                        medianprops=dict(color="#1A1A1A", lw=0.9),
                                        whiskerprops=dict(color="#3A3A3A", lw=0.6),
                                        capprops=dict(color="#3A3A3A", lw=0.6),
                                        flierprops=dict(marker="o", ms=2, mfc="none",
                                                        mec="#6E6E6E", mew=0.5),
                                        boxprops=dict(facecolor=cmap_all[cvar].get(lv, "#999999"),
                                                      edgecolor="#2B2B2B", lw=0.6))
                    ax.set_xticks(range(len(lvls)))
                    ax.set_xticklabels(lvls, fontsize=FS - 1)
                else:                                         # 分组密度
                    gg = np.linspace(df[nvar].min(), df[nvar].max(), 256)
                    for lv in lvls:
                        v = df.loc[df[cvar].astype(str) == lv, nvar].to_numpy(float)
                        ax.fill_between(gg, kde(v, gg),
                                        color=cmap_all[cvar].get(lv, "#999999"),
                                        lw=0, alpha=0.55)

            else:                                             # ---------- 分类 × 分类
                lv_i = list(dict.fromkeys(df[ci].astype(str)))
                lv_j = list(dict.fromkeys(df[cj].astype(str)))
                ct = pd.crosstab(df[ci].astype(str), df[cj].astype(str)).reindex(
                    index=lv_i, columns=lv_j).fillna(0)
                bottom = np.zeros(len(ct))
                pal2 = list(cmap_all.get(cj, {}).values())
                for lv, color in zip(ct.columns, pal2):
                    if i > j:
                        ax.bar(range(len(ct)), ct[lv].to_numpy(), bottom=bottom, width=0.8,
                               color=color, edgecolor="#2B2B2B", lw=0.5)
                    else:
                        ax.barh(range(len(ct)), ct[lv].to_numpy(), left=bottom, height=0.8,
                                color=color, edgecolor="#2B2B2B", lw=0.5)
                    bottom = bottom + ct[lv].to_numpy()
                if i > j:
                    ax.set_xticks(range(len(ct)))
                    ax.set_xticklabels(ct.index, fontsize=FS - 1)
                else:
                    ax.set_yticks(range(len(ct)))
                    ax.set_yticklabels(ct.index, fontsize=FS - 1)

            # 轴外观：只保留外框刻度标签
            for sp in ax.spines.values():
                sp.set_linewidth(0.6)
                sp.set_color("#8A8A8A")
            ax.tick_params(length=2, width=0.5, labelsize=FS - 1.5, color="#4A4A4A")
            if kinds[j] == "cont" and i != n - 1:
                ax.set_xticklabels([])
            elif kinds[j] == "cat":
                ax.tick_params(axis="x", labelsize=FS - 1.5)
            if kinds[i] == "cont" and j != 0:
                ax.set_yticklabels([])
            elif kinds[i] == "cat":
                ax.tick_params(axis="y", labelsize=FS - 1.5)

        # 列标题、行标题
        axes[0][i].set_title(cols[i], fontsize=FS + 1, fontweight="bold", pad=6)
        axes[i][0].set_ylabel(cols[i], fontsize=FS + 0.5, labelpad=5)

    handles, labels = [], []
    for cv in catvars:
        for lv, c in cmap_all[cv].items():
            handles.append(Patch(facecolor=c, edgecolor="#2B2B2B", lw=0.5))
            labels.append(f"{cv}: {lv}")
    fig.legend(handles=handles, labels=labels, loc="upper center",
               bbox_to_anchor=(0.55, 0.975), ncol=len(handles), frameon=False,
               fontsize=FS - 0.5, handlelength=0.9, handleheight=0.7,
               columnspacing=1.0)
    fig.subplots_adjust(left=0.075, right=0.985, top=0.895, bottom=0.115,
                        wspace=0.20, hspace=0.24)
    fig.text(0.012, 0.055,
             "Diagonal: density (continuous) or counts (categorical). Lower triangle: "
             "scatter / box plot / stacked bar; upper triangle: Pearson correlation, "
             "group-wise density, or stacked bar.",
             fontsize=6.2, color="#404040", ha="left")
    fig.text(0.012, 0.022,
             f"Correlations are Pearson r (unadjusted; * p<0.05, ** p<0.01, *** p<0.001), "
             f"shown overall and within each {gcol} level. n = {len(df)}.",
             fontsize=6.2, color="#404040", ha="left")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = OUT_DIR / "矩阵变量配对图"
    fig.savefig(stem.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(stem.with_suffix(".pdf"), facecolor="white")
    fig.savefig(stem.with_suffix(".svg"), facecolor="white")
    plt.close(fig)

    from PIL import Image
    with Image.open(stem.with_suffix(".png")) as im:
        rgb = im.convert("RGB")
        rgb.save(stem.with_suffix(".png"), dpi=(300, 300))
        rgb.save(stem.with_suffix(".tif"), dpi=(300, 300), compression="tiff_lzw")

    with pd.ExcelWriter(OUT_DIR / "矩阵变量配对图结果.xlsx", engine="openpyxl") as w:
        desc.to_excel(w, sheet_name="描述统计", index=False)
        pd.DataFrame(rec).to_excel(w, sheet_name="相关系数", index=False)
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
