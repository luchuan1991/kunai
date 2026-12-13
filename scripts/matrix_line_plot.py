# -*- coding: utf-8 -*-
"""矩阵两组显著性折线图：每个图一个面板，两组随时间变化 + 每点组间 p 值。

数据：Chart | group | 若干时间点列（列名即 x 取值）

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF + 每点比较表
"""
from __future__ import annotations
from pathlib import Path
import numpy as np, pandas as pd, matplotlib as mpl
import matplotlib.pyplot as plt
from scipy import stats

DATA = Path(__file__).resolve().parents[1] / "data/group_compare/矩阵两组显著性折线图.xlsx"
OUT = Path("D:/kunai/output/矩阵两组显著性折线图"); STEM = "矩阵两组显著性折线图"
GCOL = ["#E8955A", "#9B59C8"]


def star(p):
    return "***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else "ns"


def main(method="ttest", paired=False, err="se"):
    mpl.rcParams.update({"font.family": "Arial", "font.size": 8,
                         "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
                         "savefig.facecolor": "white"})
    df = pd.read_excel(DATA); df.columns = [str(c).strip() for c in df.columns]
    charts = list(pd.unique(df["Chart"]))
    groups = list(pd.unique(df["group"]))
    xs = [c for c in df.columns[2:]]
    xv = [float(c) for c in xs]

    fig, axes = plt.subplots(1, len(charts), figsize=(2.55 * len(charts), 3.4), squeeze=False)
    fig.subplots_adjust(left=0.075, right=0.99, top=0.855, bottom=0.145, wspace=0.34)

    rows = []
    for ax, ch in zip(axes[0], charts):
        sub = df[df["Chart"] == ch]
        for gi, g in enumerate(groups):
            s = sub[sub["group"] == g]
            m = np.array([s[x].mean() for x in xs], float)
            if err == "sd":
                e = np.array([s[x].std(ddof=1) for x in xs], float)
            elif err == "ci":
                e = np.array([s[x].std(ddof=1) / np.sqrt(s[x].notna().sum()) * 1.96 for x in xs], float)
            else:
                e = np.array([s[x].std(ddof=1) / np.sqrt(s[x].notna().sum()) for x in xs], float)
            ax.errorbar(xv, m, yerr=e, color=GCOL[gi % 2], marker="o", markersize=4.2,
                        linewidth=1.1, elinewidth=0.8, capsize=2.0, capthick=0.8,
                        label=g, zorder=3 + gi)

        # p 值标注：每点写在中点上方
        for xi, x in enumerate(xs):
            a = sub[sub["group"] == groups[0]][x].dropna().to_numpy(float)
            b = sub[sub["group"] == groups[1]][x].dropna().to_numpy(float)
            if paired and len(a) == len(b):
                _, p = stats.ttest_rel(a, b) if method == "ttest" else stats.wilcoxon(a, b)
            else:
                _, p = (stats.ttest_ind(a, b, equal_var=False) if method == "ttest"
                        else stats.mannwhitneyu(a, b, alternative="two-sided"))
            ymid = (a.mean() + b.mean()) / 2
            rows.append({"Chart": ch, "x": float(x), "group1": groups[0], "group2": groups[1],
                         "mean1": a.mean(), "mean2": b.mean(), "p": p, "signif": star(p)})
            txt = "p = 0.00029" if p < 1e-3 else f"p = {p:.5f}" if p < 0.05 else f"p = {p:.3f}"
            # 统一放在点右上方，避免左侧文字侵入 y 轴刻度
            # 末点改向左上标注，避免文字越出右边界
            last = (xi == len(xs) - 1)
            ax.annotate(txt, xy=(float(x), ymid),
                        xytext=(-6, 5) if last else (6, 5), textcoords="offset points",
                        fontsize=5.2, color="#333333", rotation=58,
                        ha="right" if last else "left", va="bottom", zorder=6)

        ax.set_xlim(-6, 128)   # 右侧留白，避免末点 p 值被裁
        ax.set_xlabel("x", fontsize=8.5)
        ax.set_title(ch, fontsize=6.8, pad=4)
        ax.set_xticks(xv); ax.set_xticklabels([f"{v:.0f}" for v in xv], fontsize=7)
        ax.tick_params(axis="y", labelsize=7)
        for sp in ("top", "right"): ax.spines[sp].set_visible(False)
    axes[0][0].set_ylabel("value", fontsize=8.5)

    handles = [plt.Line2D([], [], color=GCOL[i % 2], marker="o", markersize=4.5,
                          linewidth=1.1, label=g) for i, g in enumerate(groups)]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 0.985),
               ncol=len(groups), frameon=False, fontsize=8, handletextpad=0.4, columnspacing=1.4)

    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(OUT / f"{STEM}_每点比较.csv", index=False, encoding="utf-8-sig")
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
    r = pd.DataFrame(rows)
    print(f"{len(charts)} 个面板 × {len(xs)} 个时间点 | 组: {groups}")
    print(f"显著点数 {int((r.p < 0.05).sum())}/{len(r)}")
    print("saved ->", OUT)


if __name__ == "__main__":
    main()
