"""多变量关系图 (ggpairs 风格配对矩阵).

版式对齐平台卡片「多变量关系图」:
  对角线   连续 -> 按分组着色的密度曲线;  分类 -> 按分组堆叠的柱状图
  下三角   连续x连续 -> 分组散点 + 组内线性拟合;  分类x连续 -> 频次(分箱)堆叠柱;
           分类x分类 -> 堆叠柱
  上三角   连续x连续 -> 相关系数文字(整体 + 分组);  连续x分类 -> 分组箱线;
           分类x分类 -> 堆叠柱

数据: data/charts/scatter_line/多变量关系图.xlsx (每列一个变量, 含一列分类变量作颜色分组)
"""
import os

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from matplotlib.patches import Patch
from scipy import stats

plt.rcParams.update({
    "font.family": "Arial",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
    "axes.unicode_minus": False,
})

XLSX = "data/charts/scatter_line/多变量关系图.xlsx"
OUTDIR = "data/多变量关系图_output"
STEM = "多变量关系图"

GROUP_COL = 3          # 分组列 (1-based); 0 表示不分组
N_BINS = 8             # 下三角 combo 面板的连续变量分箱数

C1 = "#E23B3B"         # 分组水平 1 (Female)
C2 = "#2B6CB0"         # 分组水平 2 (Male)
CORR_INK = "#C0392B"
INK = "#333333"
GRID = "#DCDCDC"

FS_TICK = 4.6
FS_CORR = 5.2
FS_LABEL = 7.6


def stars(p):
    if not np.isfinite(p):
        return ""
    return "***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else ""


def is_cont(s):
    # ggpairs 语义: 数值型即连续, 仅二元(0/1)编码按分类处理
    return pd.api.types.is_numeric_dtype(s) and s.nunique() > 2


def fmt_axis(ax, r, c, n):
    ax.tick_params(direction="out", length=1.6, width=0.45, pad=1.0,
                   labelsize=FS_TICK, colors=INK,
                   labelbottom=(r == n - 1), labelleft=(c == 0))
    for sp in ax.spines.values():
        sp.set_color("#B8B8B8")
        sp.set_linewidth(0.5)


def panel_density(ax, v, g, order, colors):
    lo, hi = np.nanmin(v), np.nanmax(v)
    if hi <= lo:
        hi = lo + 1
    for k in order:
        sub = v[g == k].dropna()
        if len(sub) < 3:
            continue
        kde = stats.gaussian_kde(sub)
        xs = np.linspace(lo, hi, 220)
        ys = kde(xs)
        ax.fill_between(xs, ys, color=colors[k], alpha=0.55, linewidth=0)
        ax.plot(xs, ys, color=colors[k], linewidth=0.8)
    ax.set_xlim(lo, hi)
    ax.set_ylim(0, None)
    ax.set_yticks([])


def panel_bar(ax, s, g, order, colors, levels):
    bottoms = np.zeros(len(levels))
    for k in order:
        counts = np.array([((s == lv) & (g == k)).sum() for lv in levels], float)
        ax.bar(np.arange(len(levels)), counts, bottom=bottoms, width=0.82,
               color=colors[k], edgecolor="white", linewidth=0.25)
        bottoms += counts
    ax.set_xticks(np.arange(len(levels)))
    ax.set_xticklabels(levels, fontsize=FS_TICK, rotation=90 if len(levels) > 3 else 0)
    ax.set_xlim(-0.6, len(levels) - 0.4)
    ax.set_ylim(0, bottoms.max() * 1.08 if bottoms.max() > 0 else 1)
    ax.set_yticks([])


def panel_scatter(ax, x, y, g, order, colors):
    for k in order:
        m = g == k
        ax.scatter(x[m], y[m], s=3.2, color=colors[k], alpha=0.55,
                   linewidths=0, rasterized=True)
        if m.sum() >= 3:
            b, a = np.polyfit(x[m], y[m], 1)
            xs = np.linspace(np.nanmin(x), np.nanmax(x), 50)
            ax.plot(xs, a + b * xs, color=colors[k], linewidth=0.9, alpha=0.95)
    ax.set_xlim(np.nanmin(x), np.nanmax(x))
    ax.set_ylim(np.nanmin(y), np.nanmax(y))


def panel_facet_hist(ax, cont, cat, g, order, colors, levels):
    """组合面板: 按行分类变量的水平竖向分面, 每个分面内 x 为连续变量分箱, 堆叠计数."""
    ax.set_xticks([])
    ax.set_yticks([])
    edges = np.linspace(np.nanmin(cont), np.nanmax(cont), N_BINS + 1)
    centers = (edges[:-1] + edges[1:]) / 2
    width = (edges[1] - edges[0]) * 0.86
    idx = np.clip(np.digitize(cont, edges) - 1, 0, N_BINS - 1)

    m = len(levels)
    gap = 0.10 / m
    for k, lv in enumerate(levels):
        h = (1.0 - 0.06) / m
        sub = ax.inset_axes([0.02, 1.0 - (k + 1) * h - 0.03, 0.98, h - gap])
        mask = cat == lv
        bottoms = np.zeros(N_BINS)
        for kk in order:
            cnt = np.bincount(idx[mask & (g == kk)], minlength=N_BINS).astype(float)
            keep = cnt > 0                      # 零高度柱会留下白色描边痕迹
            # 不描边: 极矮柱的白色描边会拖出一条横线, 柱间靠宽度留白分隔
            sub.bar(centers[keep], cnt[keep], width=width, bottom=bottoms[keep],
                    color=colors[kk], edgecolor="none", linewidth=0)
            bottoms = bottoms + cnt
        sub.set_xlim(edges[0], edges[-1])
        sub.set_ylim(0, max(bottoms.max(), 1) * 1.12)
        sub.set_xticks([])
        sub.set_yticks([])
        for sp in sub.spines.values():
            sp.set_visible(False)
        sub.text(0.012, 0.94, str(lv), transform=sub.transAxes, ha="left", va="top",
                 fontsize=3.5, color="#5A5A5A")


def panel_box(ax, y, cat, g, order, colors, levels):
    pos, ticks = [], []
    for i, lv in enumerate(levels):
        for j, k in enumerate(order):
            sub = y[(cat == lv) & (g == k)].dropna()
            if len(sub) < 2:
                continue
            p = i + (j - (len(order) - 1) / 2) * 0.32
            bp = ax.boxplot([sub.values], positions=[p], widths=0.28,
                            patch_artist=True, showfliers=True,
                            medianprops=dict(color="white", linewidth=0.7),
                            boxprops=dict(linewidth=0.45, edgecolor="#4A4A4A"),
                            whiskerprops=dict(linewidth=0.45, color="#4A4A4A"),
                            capprops=dict(linewidth=0.45, color="#4A4A4A"),
                            flierprops=dict(marker="o", markersize=1.0,
                                            markerfacecolor="#6E6E6E",
                                            markeredgecolor="none", alpha=0.7))
            bp["boxes"][0].set_facecolor(colors[k])
            bp["boxes"][0].set_alpha(0.9)
        ticks.append(i)
    ax.set_xticks(ticks)
    ax.set_xticklabels(levels, fontsize=FS_TICK, rotation=90 if len(levels) > 3 else 0)
    ax.set_xlim(-0.6, len(levels) - 0.4)
    ax.set_ylim(np.nanmin(y) - 0.05 * np.ptp(y), np.nanmax(y) + 0.05 * np.ptp(y))
    ax.tick_params(labelbottom=True)
    for lb in ax.get_xticklabels():
        lb.set_fontsize(3.8)
        lb.set_rotation(90 if len(levels) > 2 else 0)


def panel_corr_text(ax, x, y, g, order, colors, names):
    ax.set_xticks([])
    ax.set_yticks([])
    r, p = stats.pearsonr(x, y)
    ax.text(0.05, 0.96, f"Corr:\n{r:.3f}{stars(p)}", transform=ax.transAxes,
            ha="left", va="top", fontsize=FS_CORR, color=CORR_INK,
            linespacing=1.35)
    yy = 0.60
    for k in order:
        m = g == k
        if m.sum() < 3:
            continue
        rk, pk = stats.pearsonr(x[m], y[m])
        ax.text(0.05, yy, f"{k}: {rk:.3f}{stars(pk)}", transform=ax.transAxes,
                ha="left", va="top", fontsize=FS_CORR - 0.4, color=colors[k],
                linespacing=1.35)
        yy -= 0.20


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    df = pd.read_excel(XLSX).dropna(how="all")
    names = [str(c).strip() for c in df.columns]
    df.columns = names

    if GROUP_COL:
        gname = names[GROUP_COL - 1]
        gcol = df[gname].astype(str)
    else:
        gname = None
        gcol = pd.Series(["All"] * len(df))

    order = sorted(gcol.dropna().unique())
    palette = [C1, C2, "#4C9F70", "#B8860B"]
    colors = {k: palette[i % len(palette)] for i, k in enumerate(order)}

    n = len(names)
    fig = plt.figure(figsize=(9.6, 8.9))
    gs = GridSpec(n, n, figure=fig, left=0.062, right=0.905, top=0.938,
                  bottom=0.062, wspace=0.14, hspace=0.14)

    for i, row in enumerate(names):          # 行变量 (y)
        for j, col in enumerate(names):      # 列变量 (x)
            ax = fig.add_subplot(gs[i, j])
            sx, sy = df[col], df[row]
            cx, cy = is_cont(sx), is_cont(sy)
            fmt_axis(ax, i, j, n)

            if i == j:                       # 对角线
                if cx:
                    panel_density(ax, sx.astype(float), gcol, order, colors)
                else:
                    panel_bar(ax, sx.astype(str), gcol, order, colors,
                              sorted(sx.astype(str).unique()))
                if i == 0:
                    ax.set_title(col, fontsize=FS_LABEL, color=INK, pad=5)
                if j == n - 1:
                    ax.annotate(row, xy=(1.04, 0.5), xycoords="axes fraction",
                                rotation=-90, ha="left", va="center",
                                fontsize=FS_LABEL, color=INK, annotation_clip=False)
                continue

            if i > j:                        # 下三角
                if cx and cy:
                    panel_scatter(ax, sx.astype(float).values, sy.astype(float).values,
                                  gcol.values, order, colors)
                elif cx and not cy:          # 行分类, 列连续 -> 分面频次柱
                    panel_facet_hist(ax, sx.astype(float).values,
                                     sy.astype(str).values, gcol.values, order, colors,
                                     sorted(sy.astype(str).unique()))
                elif cy and not cx:          # 行连续, 列分类 -> 分面频次柱
                    panel_facet_hist(ax, sy.astype(float).values,
                                     sx.astype(str).values, gcol.values, order, colors,
                                     sorted(sx.astype(str).unique()))
                else:                        # 分类 x 分类 -> 堆叠柱
                    panel_bar(ax, sx.astype(str), gcol, order, colors,
                              sorted(sx.astype(str).unique()))
            else:                            # 上三角
                if cx and cy:
                    panel_corr_text(ax, sx.astype(float).values,
                                    sy.astype(float).values, gcol.values,
                                    order, colors, names)
                elif cx and not cy:          # 行分类, 列连续 -> 分组箱线
                    panel_box(ax, sx.astype(float), sy.astype(str), gcol, order,
                              colors, sorted(sy.astype(str).unique()))
                elif cy and not cx:          # 行连续, 列分类 -> 分组箱线
                    panel_box(ax, sy.astype(float), sx.astype(str), gcol, order,
                              colors, sorted(sx.astype(str).unique()))
                else:
                    panel_bar(ax, sx.astype(str), gcol, order, colors,
                              sorted(sx.astype(str).unique()))

            if i == 0:
                ax.set_title(col, fontsize=FS_LABEL, color=INK, pad=5)
            if j == n - 1:
                ax.annotate(row, xy=(1.04, 0.5), xycoords="axes fraction",
                            rotation=-90, ha="left", va="center",
                            fontsize=FS_LABEL, color=INK, annotation_clip=False)

    handles = [Patch(facecolor=colors[k], edgecolor="none", label=k) for k in order]
    fig.legend(handles=handles, title=gname if gname else "group",
               loc="upper left", bbox_to_anchor=(0.918, 0.998), frameon=False,
               fontsize=7.4, title_fontsize=7.6, handlelength=1.1,
               handleheight=0.9, labelspacing=0.5, alignment="left")

    for ext, kw in (("png", dict(dpi=300)), ("pdf", {}), ("svg", {}),
                    ("tiff", dict(dpi=300, pil_kwargs={"compression": "tiff_lzw"}))):
        fig.savefig(f"{OUTDIR}/{STEM}.{ext}", facecolor="white", **kw)
    fig.savefig(f"{OUTDIR}/{STEM}_preview.png", dpi=120, facecolor="white")
    plt.close(fig)

    from PIL import Image
    for ext in ("png", "tiff"):
        path = f"{OUTDIR}/{STEM}.{ext}"
        im = Image.open(path)
        if im.mode != "RGB":
            kwargs = {"dpi": (300, 300)}
            if ext == "tiff":
                kwargs["compression"] = "tiff_lzw"
            im.convert("RGB").save(path, **kwargs)

    # 相关系数矩阵 (供核对)
    cont = [c for c in names if is_cont(df[c])]
    m = pd.DataFrame(index=cont, columns=cont, dtype=float)
    for a in cont:
        for b in cont:
            m.loc[a, b] = stats.pearsonr(df[a], df[b])[0]
    m.round(4).to_csv(f"{OUTDIR}/连续变量相关矩阵.csv", encoding="utf-8-sig",
                      float_format="%.4f")
    print(m.round(3).to_string())
    print(f"[ok] {OUTDIR}  n={len(df)}  vars={n}  group={gname}")


if __name__ == "__main__":
    main()
