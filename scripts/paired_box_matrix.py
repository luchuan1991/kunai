# -*- coding: utf-8 -*-
"""配对检验矩阵箱线图：多个变量各一个面板，面板内两组配对箱线图 + 连线 + p 值。

数据结构（宽表）：Subject | Condition | Group1 … GroupN
同一 Subject 在每个 Condition 下各一行；每个 Group 列生成一个面板。

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF + 配对检验结果表
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

DATA_XLSX = Path(__file__).resolve().parents[1] / "data/group_compare/配对检验矩阵箱线图.xlsx"
OUT_DIR = Path("D:/kunai/output/配对检验矩阵箱线图")
STEM = "配对检验矩阵箱线图"

C_LINE = "#F0187F"
DOT_COLORS = ["#2E9E4F", "#8B5CF6", "#F09030", "#2B7FD9", "#26B5B5",
              "#C0399F", "#8A8A00", "#E05050"]


def star(p: float) -> str:
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def load():
    df = pd.read_excel(DATA_XLSX)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns={df.columns[0]: "subject", df.columns[1]: "cond"})
    df["subject"] = df["subject"].astype(str).str.strip()
    df["cond"] = df["cond"].astype(str).str.strip()
    groups = [c for c in df.columns if c.startswith("Group") or c not in ("subject", "cond")]
    groups = [c for c in df.columns[2:] if c not in ("subject", "cond")]
    conds = list(pd.unique(df["cond"]))
    return df, groups, conds


def draw(df, groups, conds, method: str):
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 8.5,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })
    k = len(groups)
    ncol = 3
    nrow = int(np.ceil(k / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(2.55 * ncol, 2.6 * nrow),
                             squeeze=False)
    fig.subplots_adjust(left=0.075, right=0.985, top=0.945, bottom=0.085,
                        wspace=0.36, hspace=0.42)

    subjects = list(pd.unique(df["subject"]))
    c2c = {s: DOT_COLORS[i % len(DOT_COLORS)] for i, s in enumerate(subjects)}
    rng = np.random.default_rng(2026)
    rows = []

    for idx, g in enumerate(groups):
        ax = axes[idx // ncol][idx % ncol]
        piv = df.pivot_table(index="subject", columns="cond", values=g, aggfunc="mean")
        piv = piv.reindex(columns=conds)
        a = piv[conds[0]].to_numpy(float)
        b = piv[conds[1]].to_numpy(float)
        ok = ~(np.isnan(a) | np.isnan(b))
        a, b = a[ok], b[ok]
        ns = len(a)

        if method == "wilcoxon":
            stat, p = stats.wilcoxon(a, b)
        else:
            stat, p = stats.ttest_rel(a, b)
        rows.append({"group": g, "n_pairs": ns,
                     f"mean_{conds[0]}": a.mean(), f"mean_{conds[1]}": b.mean(),
                     "mean_diff": (a - b).mean(), "p": p, "signif": star(p),
                     "test": method})

        # 配对连线
        for j in range(ns):
            ax.plot([0, 1], [a[j], b[j]], color=C_LINE, linewidth=1.3,
                    alpha=0.85, zorder=4, solid_capstyle="round")

        # 箱线图（白底黑边）
        bp = ax.boxplot([a, b], positions=[0, 1], widths=0.46, patch_artist=True,
                        showfliers=False, zorder=3,
                        medianprops=dict(color="#1A1A1A", linewidth=1.3),
                        boxprops=dict(facecolor="white", edgecolor="#1A1A1A", linewidth=1.0),
                        whiskerprops=dict(color="#1A1A1A", linewidth=0.9),
                        capprops=dict(color="#1A1A1A", linewidth=0.9))
        for patch in bp["boxes"]:
            patch.set_alpha(0.92)

        # 散点（按 subject 着色）
        jit = rng.uniform(-0.075, 0.075, ns)
        for j, sub in enumerate(np.array(subjects)[ok]):
            ax.scatter(0 + jit[j], a[j], s=22, c=c2c[sub], edgecolor="#333333",
                       linewidth=0.4, zorder=6)
            ax.scatter(1 + jit[j], b[j], s=22, c=c2c[sub], edgecolor="#333333",
                       linewidth=0.4, zorder=6)

        # p 值
        lo = float(min(a.min(), b.min()))
        hi = float(max(a.max(), b.max()))
        span = hi - lo if hi > lo else 1.0
        ax.set_ylim(lo - 0.16 * span, hi + 0.34 * span)
        ybar1 = hi + 0.14 * span
        ybar2 = hi + 0.20 * span
        ax.plot([0, 0, 1, 1], [ybar1, ybar2, ybar2, ybar1], color="#1A1A1A",
                linewidth=0.8, zorder=5)
        ax.text(0.5, ybar2 + 0.012 * span, star(p), ha="center", va="bottom",
                fontsize=9.5, fontweight="bold", color="#1A1A1A")

        ax.set_xlim(-0.6, 1.6)
        ax.set_xticks([0, 1])
        ax.set_xticklabels(conds, fontsize=8)
        ax.set_title(g, fontsize=9, pad=5)
        ax.tick_params(axis="y", labelsize=7.2)
        ax.tick_params(axis="x", length=0)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        if idx % ncol == 0:
            ax.set_ylabel("content", fontsize=9)

    # 隐藏多余子图
    for j in range(k, nrow * ncol):
        axes[j // ncol][j % ncol].axis("off")
    return fig, pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--method", default="ttest", choices=["ttest", "wilcoxon"])
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df, groups, conds = load()
    fig, res = draw(df, groups, conds, args.method)
    res.to_csv(OUT_DIR / f"{STEM}_配对检验.csv", index=False, encoding="utf-8-sig")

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

    print(f"条件: {conds} | 变量数 {len(groups)} | 配对数 {df['subject'].nunique()}")
    print(res.round(4).to_string(index=False))
    print("saved ->", OUT_DIR)


if __name__ == "__main__":
    main()
