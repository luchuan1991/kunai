# -*- coding: utf-8 -*-
"""多组字母标识折线图：每组一条折线 + 误差棒，仅在最后一个时间点做多重比较并标字母。

数据：第一列 group，其余列按列名作为 x（周龄等连续变量）。
口径：one-way ANOVA + Fisher's LSD + compact letter display（作用于最后一列）。

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF + 末点比较表
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np, pandas as pd, matplotlib as mpl
import matplotlib.pyplot as plt
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
from anova_plot import cld
from letter_line_plot import fisher_lsd

DATA = Path(__file__).resolve().parents[1] / "data/group_compare/多组字母标识折线图.xlsx"
OUT = Path("D:/kunai/output/多组字母标识折线图"); STEM = "多组字母标识折线图"
COLS = ["#3A7A3A", "#E8799E", "#3FC0E0", "#E8A040", "#8B5CF6", "#26B5B5"]


def main(err="se"):
    mpl.rcParams.update({"font.family": "Arial", "font.size": 9,
                         "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
                         "savefig.facecolor": "white"})
    df = pd.read_excel(DATA); df.columns = [str(c).strip() for c in df.columns]
    gcol, xcols = df.columns[0], list(df.columns[1:])
    groups = list(pd.unique(df[gcol]))
    xs = [float(c) for c in xcols]

    fig, ax = plt.subplots(figsize=(6.6, 4.8))
    fig.subplots_adjust(left=0.10, right=0.90, top=0.955, bottom=0.125)

    ymax = 0.0
    for gi, g in enumerate(groups):
        s = df[df[gcol] == g]
        m = np.array([s[c].mean() for c in xcols], float)
        sd = np.array([s[c].std(ddof=1) for c in xcols], float)
        se = sd / np.sqrt(s.notna().sum().to_numpy()[:1][0] if False else len(s))
        e = {"se": se, "sd": sd, "ci": se * 1.96}[err]
        ax.errorbar(xs, m, yerr=e, color=COLS[gi % len(COLS)], marker="o",
                    markersize=2.6, linewidth=1.2, elinewidth=0.6, capsize=1.8,
                    capthick=0.6, label=g, alpha=0.95, zorder=3)
        ymax = max(ymax, float((m + e).max()))

    # 末点多重比较
    last = xcols[-1]
    gs = [df.loc[df[gcol] == g, last].dropna().to_numpy(float) for g in groups]
    means = np.array([a.mean() for a in gs])
    F, p = stats.f_oneway(*gs)
    pmat = pd.DataFrame(fisher_lsd(gs), index=groups, columns=groups)
    let, _ = cld(pmat, groups, means)

    for gi, g in enumerate(groups):
        ax.text(xs[-1] + 0.55, means[gi], let[g], ha="left", va="center",
                fontsize=9.5, fontweight="bold", color=COLS[gi % len(COLS)])
    ax.set_xlim(xs[0] - 0.8, xs[-1] + 2.4)
    ax.set_ylim(min(df[xcols].min()) - 1.5, ymax + 2.5)
    ax.set_xlabel("Week", fontsize=10)
    ax.set_ylabel("Body weight (g)", fontsize=10)
    ax.tick_params(axis="both", labelsize=8.5)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.52), frameon=False,
              fontsize=8.5, handlelength=1.6, labelspacing=0.6, borderaxespad=0)
    ax.text(0.015, 0.985, f"Last time point ({last}): ANOVA F({len(groups)-1}, "
            f"{sum(len(a) for a in gs)-len(groups)}) = {F:.2f}, p = {p:.3g}",
            transform=ax.transAxes, ha="left", va="top", fontsize=7.2, color="#444444")

    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"group": groups, "n": [len(a) for a in gs], "mean_last": means,
                  "letter": [let[g] for g in groups]}).to_csv(
        OUT / f"{STEM}_末点比较.csv", index=False, encoding="utf-8-sig")

    for ext, kw in (("png", {"dpi": 300}), ("pdf", {}), ("svg", {}),
                    ("tiff", {"dpi": 300, "pil_kwargs": {"compression": "tiff_lzw"}})):
        fig.savefig(OUT / f"{STEM}.{ext}", facecolor="white", **kw)
    plt.close(fig)
    from PIL import Image
    for ext, kw in (("png", {}), ("tiff", {"compression": "tiff_lzw"})):
        fp = OUT / f"{STEM}.{ext}"; im = Image.open(fp)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA"); bg = Image.new("RGB", im.size, "white"); bg.paste(im, mask=im.split()[-1]); im = bg
        elif im.mode != "RGB": im = im.convert("RGB")
        im.save(fp, dpi=(300, 300), **kw)

    print(f"{len(groups)} 组 × {len(xs)} 个时间点 ({xcols[0]}–{last})")
    print(f"末点 ANOVA F={F:.3f} p={p:.4g}")
    for g, m in zip(groups, means): print(f"  {g}: {m:.2f} [{let[g]}]")
    print("saved ->", OUT)


if __name__ == "__main__":
    main()
