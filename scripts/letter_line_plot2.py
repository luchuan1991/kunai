# -*- coding: utf-8 -*-
"""字母标识折线图：多组均值折线（带误差棒）+ 事后检验字母。

口径：one-way ANOVA + 多重比较（默认 Fisher's LSD，可切换）+ compact letter display。
数据：宽表，每列一组，列名为组名。

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF + 均值/字母表 + 两两比较表
"""
from __future__ import annotations
import sys
from itertools import combinations
from pathlib import Path
import numpy as np, pandas as pd, matplotlib as mpl
import matplotlib.pyplot as plt
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
from anova_plot import cld
from letter_line_plot import fisher_lsd

DATA = Path(__file__).resolve().parents[1] / "data/group_compare/字母标识折线图.xlsx"
OUT = Path("D:/kunai/output/字母标识折线图"); STEM = "字母标识折线图"
C_LINE = "#8A6A3C"


def star(p):
    return "***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else "ns"


def main(err="se"):
    mpl.rcParams.update({"font.family": "Arial", "font.size": 9,
                         "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
                         "savefig.facecolor": "white"})
    df = pd.read_excel(DATA); df.columns = [str(c).strip() for c in df.columns]
    names = list(df.columns)
    gs = [df[c].dropna().to_numpy(float) for c in names]
    means = np.array([g.mean() for g in gs]); ses = np.array([g.std(ddof=1)/np.sqrt(len(g)) for g in gs])
    sds = np.array([g.std(ddof=1) for g in gs])
    errv = {"se": ses, "sd": sds,
            "ci": np.array([1.96*g.std(ddof=1)/np.sqrt(len(g)) for g in gs])}[err]

    F, p = stats.f_oneway(*gs)
    pmat = pd.DataFrame(fisher_lsd(gs), index=names, columns=names)
    let, _ = cld(pmat, names, means)

    fig, ax = plt.subplots(figsize=(6.6, 4.6))
    fig.subplots_adjust(left=0.105, right=0.975, top=0.945, bottom=0.155)
    x = np.arange(len(names))
    ax.errorbar(x, means, yerr=errv, color=C_LINE, marker="o", markersize=5,
                linewidth=1.4, elinewidth=1.0, capsize=3.5, capthick=1.0, zorder=3)

    top = float((means + errv).max()); bot = float((means - errv).min())
    span = top - bot
    pad = span * 0.22
    for i, m in enumerate(means):
        ax.text(i, m + errv[i] + span * 0.05, let[names[i]], ha="center", va="bottom",
                fontsize=9, color="#1A1A1A", fontweight="bold", zorder=5)

    ax.set_xticks(x); ax.set_xticklabels(names, fontsize=8)
    ax.set_xlim(-0.55, len(names) - 0.45)
    ax.set_ylim(bot - pad * 0.7, top + pad * 1.5)
    ax.set_ylabel("F/A (nmol/g)", fontsize=10)
    ax.tick_params(axis="y", labelsize=8.5)
    ax.tick_params(axis="x", length=0)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.text(0.985, 0.015, f"ANOVA F({len(names)-1}, {sum(len(g) for g in gs)-len(names)}) = {F:.2f}, p = {p:.3g}",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=7.2, color="#444444")

    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"group": names, "n": [len(g) for g in gs], "mean": means,
                  "sd": sds, "se": ses, "letter": [let[n] for n in names]}
                 ).to_csv(OUT / f"{STEM}_均值与字母.csv", index=False, encoding="utf-8-sig")
    rows = [{"g1": a, "g2": b, "diff": gs[names.index(a)].mean()-gs[names.index(b)].mean(),
             "p": pmat.loc[a, b], "signif": star(pmat.loc[a, b])}
            for a, b in combinations(names, 2)]
    pd.DataFrame(rows).to_csv(OUT / f"{STEM}_两两比较.csv", index=False, encoding="utf-8-sig")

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

    print(f"ANOVA F={F:.3f} p={p:.4g}")
    print(pd.DataFrame({"group": names, "mean": means.round(3), "se": ses.round(3),
                        "letter": [let[n] for n in names]}).to_string(index=False))
    print("saved ->", OUT)


if __name__ == "__main__":
    main()
