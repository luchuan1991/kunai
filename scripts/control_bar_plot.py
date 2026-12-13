# -*- coding: utf-8 -*-
"""对照差异柱状图：第一列为对照，其余各实验组分别与对照做差异检验。

统计口径对齐平台默认：
- 差异算法 t_test，且「是否假设两个群体标准差相等 = 否」→ Welch t 检验（equal_var=False）
- 非配对检验
- 误差棒 = 标准差（SD, ddof=1）
同时给出 Mann-Whitney U 作为非参对照。

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF + 两两比较表
"""

from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

DATA_XLSX = Path(__file__).resolve().parents[1] / "data/group_compare/对照差异柱状图.xlsx"
OUT_DIR = Path("D:/kunai/output/对照差异柱状图")
STEM = "对照差异柱状图"

# 灰度序列：对照最深，实验组由深到浅，末组为白（靠描边区分）
GREYS = ["#1A1A1A", "#4A4A4A", "#767676", "#9C9C9C", "#C2C2C2", "#E2E2E2", "#FFFFFF"]


def star(p: float) -> str:
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def analyse(df: pd.DataFrame) -> pd.DataFrame:
    ctrl = df.columns[0]
    rows = []
    a = df[ctrl].dropna().to_numpy(float)
    for g in df.columns[1:]:
        b = df[g].dropna().to_numpy(float)
        t_w, p_w = stats.ttest_ind(a, b, equal_var=False)
        t_s, p_s = stats.ttest_ind(a, b, equal_var=True)
        u, p_u = stats.mannwhitneyu(a, b, alternative="two-sided")
        rows.append({
            "group": g, "n_control": len(a), "n_group": len(b),
            "mean_control": a.mean(), "mean_group": b.mean(),
            "sd_control": a.std(ddof=1), "sd_group": b.std(ddof=1),
            "diff": b.mean() - a.mean(),
            "t_welch": t_w, "p_welch": p_w,
            "t_student": t_s, "p_student": p_s,
            "U_mwu": u, "p_mwu": p_u,
            "sig_welch": star(p_w),
        })
    return pd.DataFrame(rows)


def draw(df: pd.DataFrame, res: pd.DataFrame) -> plt.Figure:
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 9,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
        "axes.linewidth": 1.0,
    })
    fig, ax = plt.subplots(figsize=(6.4, 5.6))
    fig.subplots_adjust(left=0.105, right=0.975, top=0.965, bottom=0.10)

    names = list(df.columns)
    groups = [df[c].dropna().to_numpy(float) for c in names]
    means = np.array([g.mean() for g in groups])
    sds = np.array([g.std(ddof=1) for g in groups])
    xpos = np.arange(len(groups))

    ax.bar(xpos, means, width=0.68, color=GREYS[:len(names)],
           edgecolor="#1A1A1A", linewidth=1.0, zorder=2)
    ax.errorbar(xpos, means, yerr=sds, fmt="none", ecolor="#1A1A1A",
                elinewidth=1.0, capsize=4.0, capthick=1.0, zorder=3)

    # 散点按柱色亮度反色：深色柱用浅点，浅色柱用深点，保证两头都看得见
    rng = np.random.default_rng(2026)
    for i, g in enumerate(groups):
        hexc = GREYS[i].lstrip("#")
        lum = (0.299 * int(hexc[0:2], 16) + 0.587 * int(hexc[2:4], 16)
               + 0.114 * int(hexc[4:6], 16)) / 255
        dot = "#F2F2F2" if lum < 0.45 else "#2F2F2F"
        jx = i + rng.uniform(-0.17, 0.17, len(g))
        ax.scatter(jx, g, s=6.5, c=dot, alpha=0.55, linewidths=0, zorder=4)

    # 显著性括号：全部从对照（x=0）出发，按跨度递增分层
    data_top = float(max(g.max() for g in groups))
    edges = [(0, i + 1, r["sig_welch"]) for i, r in res.iterrows()]
    edges.sort(key=lambda e: e[1])
    base = data_top * 1.035
    step = data_top * 0.052
    tip = data_top * 0.010
    for k, (x1, x2, sig) in enumerate(edges):
        y = base + k * step
        ax.plot([x1, x1, x2, x2], [y - tip, y, y, y - tip],
                color="#1A1A1A", linewidth=0.85, solid_capstyle="butt", zorder=5)
        ax.text((x1 + x2) / 2, y + data_top * 0.006, sig, ha="center", va="bottom",
                fontsize=8.5, fontweight="bold" if sig != "ns" else "normal",
                color="#1A1A1A", zorder=6)

    ax.set_xlim(-0.62, len(groups) - 0.38)
    ax.set_ylim(0, base + len(edges) * step + data_top * 0.05)
    ax.yaxis.set_major_locator(mpl.ticker.MultipleLocator(5))
    ax.set_xticks(xpos)
    ax.set_xticklabels(names, fontsize=10)
    ax.set_ylabel("Value", fontsize=10.5)
    ax.tick_params(axis="both", labelsize=9)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    return fig


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_excel(DATA_XLSX)
    df.columns = [str(c).strip() for c in df.columns]
    res = analyse(df)
    res.to_csv(OUT_DIR / f"{STEM}_两两比较.csv", index=False, encoding="utf-8-sig")

    desc = pd.DataFrame({
        "group": list(df.columns),
        "n": [int(df[c].notna().sum()) for c in df.columns],
        "mean": [df[c].mean() for c in df.columns],
        "sd": [df[c].std(ddof=1) for c in df.columns],
        "sem": [df[c].std(ddof=1) / np.sqrt(df[c].notna().sum()) for c in df.columns],
        "median": [df[c].median() for c in df.columns],
        "min": [df[c].min() for c in df.columns],
        "max": [df[c].max() for c in df.columns],
    })
    desc.to_csv(OUT_DIR / f"{STEM}_描述统计.csv", index=False, encoding="utf-8-sig")

    fig = draw(df, res)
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

    pd.set_option("display.width", 200)
    print(res[["group", "n_group", "mean_group", "sd_group", "t_welch",
               "p_welch", "p_mwu", "sig_welch"]].round(4).to_string(index=False))
    print("saved ->", OUT_DIR)


if __name__ == "__main__":
    main()
