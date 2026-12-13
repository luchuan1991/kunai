# -*- coding: utf-8 -*-
"""曼哈顿图：按染色体分段着色的 -log10(P) 散点图。

数据：SNP | CHR | P
x 轴为「染色体顺序 + 染色体内 SNP 序号」（数据无 BP 列，因此按等间距排布，
染色体宽度正比于该染色体的 SNP 数量）。

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF + 各染色体先导 SNP 表 + 显著位点表
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator

DATA = Path(__file__).resolve().parents[1] / "data/omics/曼哈顿图.xlsx"
OUT = Path("D:/kunai/output/曼哈顿图")
STEM = "曼哈顿图"

GW_SIG = 5e-8        # 全基因组显著阈值
SUGGEST = 1e-5       # 提示性阈值
LABEL_CUT = 4.0      # 标注各染色体最高点的 -log10P 下限

C_A = "#E4392F"      # 奇数染色体
C_B = "#2A3FC7"      # 偶数染色体
C_GW = "#E4573D"
C_SG = "#5468CF"


def prep(df: pd.DataFrame):
    df = df.copy()
    df["CHR"] = df["CHR"].astype(str).str.strip()
    order = [str(i) for i in range(1, 23)] + ["X", "Y", "MT"]
    chrs = [c for c in order if c in set(df["CHR"])]
    chrs += [c for c in dict.fromkeys(df["CHR"]) if c not in chrs]
    df["CHR"] = pd.Categorical(df["CHR"], categories=chrs, ordered=True)
    df = df.sort_values(["CHR"], kind="stable").reset_index(drop=True)
    df["mlog"] = -np.log10(df["P"].astype(float))

    # 累积坐标：染色体内等间距 + 段间留 0.6% 空隙
    gap = len(df) * 0.006
    x, centers, bounds = [], {}, []
    cur = 0.0
    for c in chrs:
        idx = df.index[df["CHR"] == c]
        n = len(idx)
        x.extend(cur + np.arange(n) + 0.5)
        centers[c] = cur + n / 2
        bounds.append((cur, cur + n))
        cur += n + gap
    df["x"] = x
    return df, chrs, centers, gap


def draw(df, chrs, centers, gap, n_total):
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 8,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })
    fig, ax = plt.subplots(figsize=(6.9, 3.9))
    fig.subplots_adjust(left=0.085, right=0.985, top=0.975, bottom=0.145)

    for i, c in enumerate(chrs):
        s = df[df["CHR"] == c]
        ax.scatter(s["x"], s["mlog"], s=4.6, c=(C_A if i % 2 == 0 else C_B),
                   linewidths=0, alpha=0.92, zorder=2)

    ymax = df["mlog"].max()
    ytop = max(ymax * 1.12, -np.log10(GW_SIG) * 1.12)

    # 阈值线
    ax.axhline(-np.log10(GW_SIG), color=C_GW, lw=0.85, zorder=3)
    ax.axhline(-np.log10(SUGGEST), color=C_SG, lw=0.85, zorder=3)
    ax.text(n_total * 0.004, -np.log10(GW_SIG) + ytop * 0.012, "5×10$^{-8}$",
            fontsize=6.6, color=C_GW, va="bottom", ha="left", zorder=6)
    ax.text(n_total * 0.004, -np.log10(SUGGEST) + ytop * 0.012, "1×10$^{-5}$",
            fontsize=6.6, color=C_SG, va="bottom", ha="left", zorder=6)

    # 各染色体先导 SNP 标注
    lead = (df.loc[df.groupby("CHR", observed=True)["mlog"].idxmax()]
            .sort_values("mlog", ascending=False))
    for _, r in lead[lead["mlog"] >= LABEL_CUT].iterrows():
        ax.annotate(r["SNP"], xy=(r["x"], r["mlog"]),
                    xytext=(0, 5), textcoords="offset points",
                    fontsize=5.6, color="#2B2B2B", ha="center", va="bottom", zorder=6)

    ax.set_xlim(-n_total * 0.008, n_total * 1.005)
    ax.set_ylim(0, ytop)
    ax.set_ylabel("−log$_{10}$(P)", fontsize=9.5)
    ax.set_xlabel("Chromosome", fontsize=9)
    ax.set_yticks(np.arange(0, np.floor(ytop) + 1, 2))

    # x 轴：标签过密时只标奇数染色体
    widths = {c: (df["CHR"] == c).sum() for c in chrs}
    labels = [c if widths[c] >= n_total * 0.01 else "" for c in chrs]
    ax.set_xticks([centers[c] for c in chrs])
    ax.set_xticklabels(labels, fontsize=6.4)
    ax.tick_params(axis="y", labelsize=7.5, length=3, width=0.8)
    ax.tick_params(axis="x", length=3, width=0.8, pad=2)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_linewidth(0.9)
    return fig, lead


def save(fig, out, stem):
    out.mkdir(parents=True, exist_ok=True)
    for ext, kw in (("png", {"dpi": 300}), ("pdf", {}), ("svg", {}),
                    ("tiff", {"dpi": 300, "pil_kwargs": {"compression": "tiff_lzw"}})):
        fig.savefig(out / f"{stem}.{ext}", facecolor="white", **kw)
    from PIL import Image
    for ext, kw in (("png", {}), ("tiff", {"compression": "tiff_lzw"})):
        fp = out / f"{stem}.{ext}"
        im = Image.open(fp)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im, mask=im.split()[-1])
            im = bg
        elif im.mode != "RGB":
            im = im.convert("RGB")
        im.save(fp, dpi=(300, 300), **kw)


def main():
    raw = pd.read_excel(DATA)
    raw.columns = [str(c).strip() for c in raw.columns]
    df, chrs, centers, gap = prep(raw)
    fig, lead = draw(df, chrs, centers, gap, len(df))
    save(fig, OUT, STEM)
    plt.close(fig)

    lead_out = lead[["SNP", "CHR", "P", "mlog"]].rename(columns={"mlog": "neg_log10P"})
    lead_out.to_csv(OUT / f"{STEM}_各染色体先导SNP.csv", index=False, encoding="utf-8-sig")

    sig = df[df["P"] < GW_SIG][["SNP", "CHR", "P", "mlog", "x"]]
    sig.rename(columns={"mlog": "neg_log10P"}).to_csv(
        OUT / f"{STEM}_全基因组显著位点.csv", index=False, encoding="utf-8-sig")

    from scipy import stats
    lam = np.median(stats.chi2.isf(df["P"], 1)) / 0.4549
    print(f"SNP {len(df)} | 染色体 {len(chrs)} | 布局累计宽度 {df['x'].max():.0f}")
    print(f"p<5e-8: {int((df['P']<GW_SIG).sum())} | p<1e-5: {int((df['P']<SUGGEST).sum())} "
          f"| p<0.05: {int((df['P']<0.05).sum())} ({(df['P']<0.05).mean()*100:.1f}%)")
    print(f"lambda_GC = {lam:.3f}")
    print("\n先导 SNP（各染色体最高点，前 5）:")
    print(lead_out.head(5).round(4).to_string(index=False))
    print("saved ->", OUT)


if __name__ == "__main__":
    main()
