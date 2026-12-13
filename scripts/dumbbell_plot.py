# -*- coding: utf-8 -*-
"""配对哑铃组合图。

上部：分类格子热图（MSI / AFP 两个分类变量，每列一个样本）
下部：配对哑铃图（value1 → value2 的配对连线）+ LOESS 拟合曲线（含 95% CI）

LOESS 用 statsmodels 的 lowess 实现，置信区间由 bootstrap 重采样给出（点估计不入 CI，
仅反映拟合随样本波动的程度）。

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF
"""

from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from statsmodels.nonparametric.smoothers_lowess import lowess

DATA_XLSX = Path(__file__).resolve().parents[1] / "data/charts/bar/配对哑铃组合图.xlsx"
OUT_DIR = Path("D:/kunai/output/配对哑铃组合图")
STEM = "配对哑铃组合图"

C_LOW = "#8FB3DE"      # value1 点（蓝）
C_HIGH = "#F1948A"     # value2 点（红）
C_LINK = "#F7CBCB"     # 哑铃连线
C_CAT1 = "#BFBFBF"     # 分类：灰
C_CAT2 = "#F08080"     # 分类：红
C_BLANK = "#FFFFFF"


def loess_band(x: np.ndarray, y: np.ndarray, frac=0.55, n_boot=300,
               seed=2026, grid_n=220):
    """LOESS 拟合 + bootstrap 95% 置信带。"""
    grid = np.linspace(x.min(), x.max(), grid_n)
    base = lowess(y, x, frac=frac, it=2, return_sorted=True)
    yhat = np.interp(grid, base[:, 0], base[:, 1])

    rng = np.random.default_rng(seed)
    n = len(x)
    sims = np.empty((n_boot, grid_n))
    for b in range(n_boot):
        idx = rng.integers(0, n, n)
        xs, ys = x[idx], y[idx]
        order = np.argsort(xs)
        try:
            f = lowess(ys[order], xs[order], frac=frac, it=2, return_sorted=True)
        except Exception:
            sims[b] = np.nan
            continue
        # 重复的 x 可能让 interp 报错，去重后再插值
        ux, ui = np.unique(f[:, 0], return_index=True)
        sims[b] = np.interp(grid, ux, f[ui, 1])
    lo = np.nanpercentile(sims, 2.5, axis=0)
    hi = np.nanpercentile(sims, 97.5, axis=0)
    return grid, yhat, lo, hi


def build(df: pd.DataFrame) -> plt.Figure:
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 9,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
        "axes.linewidth": 0.9,
    })
    n = len(df)
    x = np.arange(n, dtype=float)
    v1 = df["value1"].to_numpy(float)
    v2 = df["value2"].to_numpy(float)

    fig = plt.figure(figsize=(7.2, 5.6))
    gs = fig.add_gridspec(2, 1, height_ratios=[0.16, 1.0], hspace=0.06,
                          left=0.085, right=0.985, top=0.975, bottom=0.175)
    ax_h = fig.add_subplot(gs[0])
    ax = fig.add_subplot(gs[1], sharex=ax_h)

    # ---------------- 分类格子热图 ----------------
    # 每行取最常见的两类着色，其余类别留白
    rows, row_labels = [], []
    for col, lab in (("MSI", "MSI"), ("AFP", "AFP")):
        s = df[col].astype(str).str.strip()
        # 按字母序固定「灰=前一类、红=后一类」：MSI 为 N/Y，AFP 为 H/L
        top2 = sorted(s.unique())[:2]
        code = np.where(s == top2[0], 0, np.where(s == top2[1], 1, 2))
        rows.append(code)
        row_labels.append((lab, top2))
    mat = np.vstack(rows)
    cmap = ListedColormap([C_CAT1, C_CAT2, C_BLANK])
    ax_h.imshow(mat, aspect="auto", cmap=cmap, vmin=0, vmax=2, interpolation="nearest",
                extent=(-0.5, n - 0.5, -0.5, 1.5), zorder=2)
    ax_h.set_yticks([1, 0])
    ax_h.set_yticklabels([lab for lab, _ in row_labels], fontsize=8.8)
    ax_h.tick_params(axis="y", length=0, pad=4)
    ax_h.set_xticks([])
    for s in ("top", "right", "left", "bottom"):
        ax_h.spines[s].set_visible(False)
    # 两行之间的细分隔线
    ax_h.axhline(0.5, color="white", linewidth=0.9, zorder=3)

    # ---------------- 配对哑铃 ----------------
    ax.vlines(x, v1, v2, color=C_LINK, linewidth=0.8, zorder=1)
    ax.scatter(x, v2, s=11, c=C_HIGH, linewidths=0, zorder=3)
    ax.scatter(x, v1, s=11, c=C_LOW, linewidths=0, zorder=3)

    # LOESS 曲线 + 95% CI
    for yv, col, ls in ((v2, C_HIGH, "-"), (v1, C_LOW, (0, (4, 2)))):
        g, yhat, lo, hi = loess_band(x, yv, frac=0.55, n_boot=300)
        ax.fill_between(g, lo, hi, color=col, alpha=0.16, linewidth=0, zorder=2)
        ax.plot(g, yhat, color=col, linewidth=1.8, linestyle=ls, zorder=4)

    ax.set_xlim(-1.5, n - 0.5)
    ax.set_ylim(0, 1)
    ax.set_xticks([])
    ax.set_xlabel("sample", fontsize=10, labelpad=8)
    ax.set_ylabel("value", fontsize=10)
    ax.tick_params(axis="y", labelsize=9)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)

    # ---------------- 图例 ----------------
    leg1 = ax.legend(
        handles=[Line2D([], [], color=C_LOW, linestyle=(0, (4, 2)), linewidth=1.8,
                        marker="o", markersize=5, markerfacecolor=C_LOW,
                        markeredgecolor="none", label="value1"),
                 Line2D([], [], color=C_HIGH, linestyle="-", linewidth=1.8,
                        marker="o", markersize=5, markerfacecolor=C_HIGH,
                        markeredgecolor="none", label="value2")],
        loc="upper left", bbox_to_anchor=(0.012, -0.085), ncol=2, frameon=False,
        title="Sample types (LOESS, 95% CI)", fontsize=8, title_fontsize=8.2,
        handlelength=2.2, handletextpad=0.4, columnspacing=1.1, borderaxespad=0)
    leg1._legend_box.align = "left"
    ax.add_artist(leg1)

    x0 = 0.42
    for k, (lab, top2) in enumerate(row_labels):
        hd = [Patch(facecolor=C_CAT1, edgecolor="none", label=top2[0]),
              Patch(facecolor=C_CAT2, edgecolor="none", label=top2[1])]
        lg = ax.legend(handles=hd, loc="upper left",
                       bbox_to_anchor=(x0 + k * 0.15, -0.085), ncol=2, frameon=False,
                       title=lab, fontsize=8, title_fontsize=8.5,
                       handlelength=0.9, handleheight=0.9,
                       handletextpad=0.3, columnspacing=0.8, borderaxespad=0)
        lg._legend_box.align = "left"
        ax.add_artist(lg)
    return fig


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_excel(DATA_XLSX)
    df.columns = [str(c).strip() for c in df.columns]
    fig = build(df)
    for ext, kw in (("png", {"dpi": 300}), ("pdf", {}), ("svg", {}),
                    ("tiff", {"dpi": 300, "pil_kwargs": {"compression": "tiff_lzw"}})):
        fig.savefig(OUT_DIR / f"{STEM}.{ext}", facecolor="white", **kw)
    plt.close(fig)

    from PIL import Image
    for ext, kw in (("png", {}), ("tiff", {"compression": "tiff_lzw"})):
        fp = OUT_DIR / f"{STEM}.{ext}"
        im = Image.open(fp)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im, mask=im.split()[-1])
            im = bg
        elif im.mode != "RGB":
            im = im.convert("RGB")
        im.save(fp, dpi=(300, 300), **kw)

    print(f"n = {len(df)}; value1<value2 = {(df['value1'] < df['value2']).sum()}/{len(df)}")
    for c in ("MSI", "AFP"):
        print(c, dict(df[c].value_counts()))
    print("saved ->", OUT_DIR)


if __name__ == "__main__":
    main()
