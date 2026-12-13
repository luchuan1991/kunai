# -*- coding: utf-8 -*-
"""
多变量关系图（GGally::ggpairs 复现）
------------------------------------
平台卡片：关联分析 / 多变量关系图
数据：data/charts/scatter_line/多变量关系图.xlsx（R 内置 tips 数据集，244 x 7）
分组：sex（Male / Female）

参数映射（对应平台"参数设置-作图规划"面板）
  * 是否展示右上半边 / 左下半边  -> 是 / 是
  * 连续（连续 x 连续）          -> 散点（下半边叠加 LOWESS）
  * 组合（连续 x 离散）          -> 频次柱状图 / 箱线图（按组分色，下半边叠加抖动散点）
  * 离散（离散 x 离散）          -> 分面柱状图（按行变量分面，按组分色堆叠）
  * 是否展示对角线部分            -> 是；连续 -> 密度曲线；离散 -> 柱状图
  * 是否展示坐标轴                -> 是（仅外圈标注刻度数字）
  * 横纵变量标签布局              -> 上侧右侧（facet strip）
  * 按哪列分组                    -> sex

输出：PNG(300dpi, RGB) / PDF / SVG / TIFF
"""
from __future__ import annotations

import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch, Rectangle
from matplotlib.ticker import MaxNLocator

warnings.filterwarnings("ignore")

# ---------------------------------------------------------------- 全局样式
KEEP = ["total_bill", "tip", "sex", "smoker", "day", "time", "size"]
NUM_COLS = ["total_bill", "tip", "size"]      # 连续（size 为整数，R 视作 numeric）
CAT_COLS = ["sex", "smoker", "day", "time"]    # 离散
GROUP = "sex"

PALETTE = {"Male": "#00BFC4", "Female": "#F8766D"}   # ggplot2 双色默认色板
GRID_C, TXT_C, STRIP_C = "#EBEBEB", "#4D4D4D", "#D9D9D9"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "axes.linewidth": 0.5,
    "axes.edgecolor": TXT_C,
    "xtick.major.width": 0.5,
    "ytick.major.width": 0.5,
    "xtick.color": TXT_C,
    "ytick.color": TXT_C,
    "svg.fonttype": "none",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# ---------------------------------------------------------------- 板式常量（英寸）
CW = CH = 1.05
SH, SW = 0.20, 0.24
LEFT, BOTTOM = 0.66, 0.68
RIGHT_LEG, GAP = 0.74, 0.10


def load() -> pd.DataFrame:
    df = pd.read_excel(Path(__file__).resolve().parents[1] / "data" / "charts" / "scatter_line" / "多变量关系图.xlsx")
    df = df[KEEP].copy().dropna(subset=KEEP)
    for c in CAT_COLS:
        df[c] = df[c].astype(str)
    return df


def panel_style(ax: plt.Axes) -> None:
    ax.set_facecolor("white")
    ax.grid(True, color=GRID_C, lw=0.5, zorder=0)
    ax.set_axisbelow(True)
    for s in ax.spines.values():
        s.set_color(TXT_C)
        s.set_linewidth(0.5)


def lowess(x: np.ndarray, y: np.ndarray, frac: float = 0.62) -> np.ndarray:
    """局部加权二次回归（Cleveland LOWESS 简化版），用于下半边趋势线。"""
    n = x.size
    if n < 5:
        return np.full(n, y.mean())
    k = min(n, max(5, int(np.ceil(frac * n))))
    yhat = np.empty(n)
    for i in range(n):
        d = np.abs(x - x[i])
        h = np.partition(d, k - 1)[k - 1] or 1e-9
        w = np.clip(1 - (d / h) ** 3, 0, None) ** 3
        if w.sum() <= 0:
            yhat[i] = y[i]
            continue
        dx = x - x[i]
        X = np.column_stack([np.ones(n), dx, dx ** 2])
        XW = X * w[:, None]
        try:
            beta = np.linalg.solve(X.T @ XW + 1e-8 * np.eye(3), X.T @ (w * y))
            yhat[i] = beta[0]
        except np.linalg.LinAlgError:
            yhat[i] = y[i]
    return yhat


# ---------------------------------------------------------------- 单元绘制器
def draw_density(ax, df, col):
    x_all = df[col].to_numpy(float)
    q0, q1 = np.percentile(x_all, [0.5, 99.5])
    pad = (q1 - q0) * 0.10 or 1.0
    grid = np.linspace(q0 - pad, q1 + pad, 280)
    for lvl, c in PALETTE.items():
        v = df.loc[df[GROUP] == lvl, col].to_numpy(float)
        if v.size < 3:
            continue
        sd = v.std(ddof=1) or 1e-6
        bw = sd * v.size ** (-1 / 5)
        dens = np.exp(-0.5 * ((grid[:, None] - v[None, :]) / bw) ** 2).sum(1) \
            / (v.size * bw * np.sqrt(2 * np.pi))
        ax.fill_between(grid, dens, color=c, alpha=0.42, lw=0, zorder=2)
        ax.plot(grid, dens, color=c, lw=0.7, zorder=3)
    ax.set_xlim(q0 - pad, q1 + pad)
    ax.set_ylim(bottom=0)


def draw_scatter(ax, df, xcol, ycol, smooth=False):
    for lvl, c in PALETTE.items():
        s = df[df[GROUP] == lvl]
        ax.scatter(s[xcol], s[ycol], s=3.0, c=c, alpha=0.55, linewidths=0, zorder=2)
        if smooth and len(s) >= 5:
            xs = s[xcol].to_numpy(float)
            ys = s[ycol].to_numpy(float)
            o = np.argsort(xs)
            xs, ys = xs[o], ys[o]
            ax.plot(xs, lowess(xs, ys), color=c, lw=0.85, alpha=0.95, zorder=3)


def _box_core(ax, pos, data, colors, horizontal):
    bp = ax.boxplot(data, positions=pos, widths=0.28, patch_artist=True,
                    vert=not horizontal, showfliers=False, whis=1.5, zorder=3,
                    medianprops=dict(color="white", lw=0.7),
                    whiskerprops=dict(lw=0.45, color="#8C8C8C"),
                    capprops=dict(lw=0.45, color="#8C8C8C"),
                    boxprops=dict(lw=0.45))
    for patch, c in zip(bp["boxes"], colors):
        patch.set_facecolor(c)
        patch.set_edgecolor(c)


def _collect(df, catcol, numcol, cats):
    """收集箱线数据；若分类变量即分组变量，则不再错位，直接居中单箱。"""
    pos, data, colors = [], [], []
    same = (catcol == GROUP)
    for k, lvl in enumerate(cats):
        if same:
            v = df[df[GROUP] == lvl][numcol].to_numpy(float)
            if v.size >= 2:
                pos.append(k)
                data.append(v)
                colors.append(PALETTE.get(lvl, "#808080"))
            continue
        for off, (glvl, c) in zip((-0.17, 0.17), PALETTE.items()):
            v = df[(df[catcol] == lvl) & (df[GROUP] == glvl)][numcol].to_numpy(float)
            if v.size >= 2:
                pos.append(k + off)
                data.append(v)
                colors.append(c)
    return pos, data, colors


def draw_box_v(ax, df, catcol, numcol, cats, jitter=False):
    pos, data, colors = _collect(df, catcol, numcol, cats)
    if not data:
        return
    if jitter:
        rng = np.random.default_rng(20261124)
        for p, v, c in zip(pos, data, colors):
            ax.scatter(p + rng.uniform(-0.06, 0.06, v.size), v, s=1.4, c=c,
                       alpha=0.30, linewidths=0, zorder=1)
    _box_core(ax, pos, data, colors, horizontal=False)
    ax.set_xticks(range(len(cats)))
    ax.set_xticklabels([])
    ax.set_xlim(-0.6, len(cats) - 0.4)


def draw_box_h(ax, df, catcol, numcol, cats, jitter=False):
    pos, data, colors = _collect(df, catcol, numcol, cats)
    if not data:
        return
    if jitter:
        rng = np.random.default_rng(20261124)
        for p, v, c in zip(pos, data, colors):
            ax.scatter(v, p + rng.uniform(-0.06, 0.06, v.size), s=1.4, c=c,
                       alpha=0.30, linewidths=0, zorder=1)
    _box_core(ax, pos, data, colors, horizontal=True)
    ax.set_yticks(range(len(cats)))
    ax.set_yticklabels([])
    ax.set_ylim(len(cats) - 0.4, -0.6)      # 类别自上而下
    nv = df[numcol].to_numpy(float)
    lo, hi = np.percentile(nv, [0.5, 99.5])
    pad = (hi - lo) * 0.06 or 1.0
    ax.set_xlim(lo - pad, hi + pad)


def draw_cat_facet(fig, W, H, x0, y0, cw, ch, df, rowcat, colcat, rowlev, collevel, first_col):
    """离散 x 离散：按行变量分面（GGally facetbar），按组分色堆叠。"""
    k = len(rowlev)
    gap = 0.035
    w = (cw - gap * (k - 1)) / k
    ymax = 1.0
    for rl in rowlev:
        pre = df[df[rowcat] == rl]
        ymax = max(ymax, max((pre[colcat] == cl).sum() for cl in collevel))
    for t, rl in enumerate(rowlev):
        ax = fig.add_axes([(x0 + t * (w + gap)) / W, y0 / H, w / W, ch / H], zorder=2)
        panel_style(ax)
        pre = df[df[rowcat] == rl]
        bottoms = np.zeros(len(collevel))
        for glvl, c in PALETTE.items():
            h = np.array([((pre[colcat] == cl) & (pre[GROUP] == glvl)).sum()
                          for cl in collevel], dtype=float)
            ax.bar(range(len(collevel)), h, bottom=bottoms, width=0.80,
                   color=c, edgecolor="white", linewidth=0.3, zorder=2)
            bottoms += h
        ax.set_ylim(0, ymax * 1.06)
        ax.set_xlim(-0.6, len(collevel) - 0.4)
        ax.set_xticks(range(len(collevel)))
        ax.set_xticklabels([])
        ax.tick_params(length=1.2, pad=0.8, labelsize=4.0)
        if t == 0 and first_col:
            ax.yaxis.set_major_locator(MaxNLocator(3, prune="both"))
        else:
            ax.set_yticks([])


def draw_diag_cat(ax, df, col, cats):
    bottoms = np.zeros(len(cats))
    for lvl, c in PALETTE.items():
        h = np.array([((df[col] == cl) & (df[GROUP] == lvl)).sum() for cl in cats], dtype=float)
        ax.bar(range(len(cats)), h, bottom=bottoms, width=0.78,
               color=c, edgecolor="white", linewidth=0.4, zorder=2)
        bottoms += h
    ax.set_xticks(range(len(cats)))
    ax.set_xticklabels([])
    ax.set_xlim(-0.6, len(cats) - 0.4)
    ax.set_ylim(0, max(bottoms.max(), 1) * 1.08)


def style_ticks(ax, i, j, n, x_is_cat, y_is_cat, xlev, ylev):
    last_row, first_col = (i == n - 1), (j == 0)
    ax.tick_params(axis="both", which="both", length=1.6, pad=1.0, labelsize=6.0)
    if x_is_cat:
        ax.set_xticks(range(len(xlev)))
        if last_row:
            ax.set_xticklabels(xlev, rotation=45, ha="right",
                               rotation_mode="anchor", fontsize=6.0)
        else:
            ax.set_xticklabels([])
    else:
        ax.xaxis.set_major_locator(MaxNLocator(3, prune="both"))
        if not last_row:
            ax.set_xticklabels([])
    if y_is_cat:
        ax.set_yticks(range(len(ylev)))
        if first_col:
            ax.set_yticklabels(ylev, fontsize=6.0)
        else:
            ax.set_yticklabels([])
    else:
        ax.yaxis.set_major_locator(MaxNLocator(3, prune="both"))
        if not first_col:
            ax.set_yticklabels([])


# ---------------------------------------------------------------- 主流程
def build(df: pd.DataFrame) -> plt.Figure:
    n = len(KEEP)
    levels = {c: list(pd.unique(df[c])) for c in KEEP}

    W = LEFT + n * CW + SW + GAP + RIGHT_LEG
    H = BOTTOM + n * CH + SH + 0.16

    fig = plt.figure(figsize=(W, H), dpi=300)
    fig.patch.set_facecolor("white")

    canvas = fig.add_axes([0, 0, 1, 1], zorder=0)
    canvas.set_axis_off()
    canvas.set_xlim(0, W)
    canvas.set_ylim(0, H)

    last_col = n - 1
    for i, ycol in enumerate(KEEP):
        for j, xcol in enumerate(KEEP):
            x0 = LEFT + j * CW
            y0 = BOTTOM + (n - 1 - i) * CH
            xcat, ycat = xcol in CAT_COLS, ycol in CAT_COLS

            if i == j:
                ax = fig.add_axes([x0 / W, y0 / H, CW / W, CH / H], zorder=2)
                panel_style(ax)
                if xcat:
                    draw_diag_cat(ax, df, xcol, levels[xcol])
                    style_ticks(ax, i, j, n, True, False, levels[xcol], levels[ycol])
                else:
                    draw_density(ax, df, xcol)
                    style_ticks(ax, i, j, n, False, False, levels[xcol], levels[ycol])
            elif xcat and ycat:
                draw_cat_facet(fig, W, H, x0, y0, CW, CH, df,
                               ycol, xcol, levels[ycol], levels[xcol], first_col=(j == 0))
            else:
                ax = fig.add_axes([x0 / W, y0 / H, CW / W, CH / H], zorder=2)
                panel_style(ax)
                if xcat and not ycat:
                    draw_box_v(ax, df, xcol, ycol, levels[xcol], jitter=(j < i))
                    style_ticks(ax, i, j, n, True, False, levels[xcol], levels[ycol])
                elif ycat and not xcat:
                    draw_box_h(ax, df, ycol, xcol, levels[ycol], jitter=(j < i))
                    style_ticks(ax, i, j, n, False, True, levels[xcol], levels[ycol])
                else:
                    draw_scatter(ax, df, xcol, ycol, smooth=(j < i))
                    style_ticks(ax, i, j, n, False, False, levels[xcol], levels[ycol])

            if i == 0:
                canvas.add_patch(Rectangle((x0, y0 + CH), CW, SH, facecolor=STRIP_C,
                                           edgecolor="white", lw=0.9, zorder=3))
                canvas.text(x0 + CW / 2, y0 + CH + SH / 2, xcol, ha="center", va="center",
                            fontsize=7.6, color="#1A1A1A", zorder=4)
            if j == last_col:
                canvas.add_patch(Rectangle((x0 + CW, y0), SW, CH, facecolor=STRIP_C,
                                           edgecolor="white", lw=0.9, zorder=3))
                canvas.text(x0 + CW + SW / 2, y0 + CH / 2, ycol, ha="center", va="center",
                            rotation=270, fontsize=7.6, color="#1A1A1A", zorder=4)

    lg_x = LEFT + n * CW + SW + GAP + 0.08
    lg_y = BOTTOM + n * CH * 0.60
    handles = [Patch(facecolor=PALETTE["Male"], edgecolor="none", label="Male"),
               Patch(facecolor=PALETTE["Female"], edgecolor="none", label="Female")]
    leg = fig.legend(handles=handles, title=GROUP, loc="upper left",
                     bbox_to_anchor=(lg_x / W, lg_y / H),
                     frameon=False, fontsize=7.6, title_fontsize=7.6,
                     handlelength=1.05, handleheight=0.9, borderpad=0.2,
                     labelspacing=0.55, alignment="left")
    for t in leg.get_texts() + [leg.get_title()]:
        t.set_color("#1A1A1A")

    return fig


def strip_alpha(paths: list[Path]) -> None:
    """去除 alpha 通道，PNG/TIFF 统一为 RGB，符合期刊投稿要求。"""
    try:
        from PIL import Image
    except Exception:
        return
    for p in paths:
        if p.suffix.lower() in (".png", ".tif", ".tiff"):
            with Image.open(p) as im:
                if im.mode != "RGB":
                    im.convert("RGB").save(p, dpi=im.info.get("dpi", (300, 300)))


def main() -> None:
    out = Path(__file__).resolve().parents[1] / "output" / "多变量关系图"
    out.mkdir(parents=True, exist_ok=True)
    df = load()
    fig = build(df)
    stem = "多变量关系图"
    fig.savefig(out / f"{stem}.png", dpi=300, facecolor="white")
    fig.savefig(out / f"{stem}.pdf", facecolor="white")
    fig.savefig(out / f"{stem}.svg", facecolor="white")
    try:
        fig.savefig(out / f"{stem}.tif", dpi=300, facecolor="white",
                    pil_kwargs={"compression": "tiff_lzw"})
    except Exception as e:  # pragma: no cover
        print("TIFF 输出失败:", e)
    plt.close(fig)
    strip_alpha([out / f"{stem}.png", out / f"{stem}.tif"])

    from PIL import Image
    with Image.open(out / f"{stem}.png") as im:
        print(f"PNG {im.size[0]}x{im.size[1]} px  mode={im.mode}  dpi={im.info.get('dpi')}")
    print("n =", len(df), " 变量 =", len(KEEP), " 面板数 =", len(KEEP) ** 2)
    print("分组计数:", df[GROUP].value_counts().to_dict())
    for p in sorted(out.iterdir()):
        print(f"  {p.name}  {p.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
