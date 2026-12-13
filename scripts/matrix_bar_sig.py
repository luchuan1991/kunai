# -*- coding: utf-8 -*-
"""矩阵差异柱状图（Matrix differential bar plot）复现脚本。

对应平台卡片：统计分析 → 矩阵差异柱状图 (Nature+NC)
- 分面：5 个蛋白/指标（Beclin-1, mTOR, p-mTOR, ULK1, p-ULK1），2 列 × 3 行布局
- 分组：Tg-B1 / AMPK+-/Tg-B1 / AMPK+/+ / AMPK+/-
- 柱高：均值；误差棒：标准差 (SD, ddof=1)
- 差异检验：独立样本 t 检验 (Student, equal_var=True)，两两 6 对
- 星号：* p<0.05, ** p<0.01, *** p<0.001, ns p>=0.05
- y 轴自 0 起，不做截断（规范做法，避免夸大组间差异）

输出：PNG(300dpi, RGB) / PDF / SVG / TIFF(300dpi) 四件套 + 统计明细 CSV
"""

from __future__ import annotations

import itertools
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from scipy import stats

# ---------------------------------------------------------------- 全局设置
mpl.rcParams.update({
    "font.family": "Arial",
    "font.size": 8,
    "axes.linewidth": 0.8,
    "axes.edgecolor": "#000000",
    "xtick.direction": "out",
    "ytick.direction": "out",
    "xtick.major.width": 0.8,
    "ytick.major.width": 0.8,
    "xtick.major.size": 3,
    "ytick.major.size": 3,
    "pdf.fonttype": 42,      # 可编辑文本
    "ps.fonttype": 42,
    "svg.fonttype": "none",  # SVG 保留文字
    "savefig.facecolor": "white",
})

DATA_XLSX = Path(__file__).resolve().parents[1] / "data/group_compare/矩阵差异柱状图.xlsx"
OUT_DIR = Path("D:/kunai/output/矩阵差异柱状图")
STEM = "矩阵差异柱状图"

PROTEINS = ["Beclin-1", "mTOR", "p-mTOR", "ULK1", "p-ULK1"]
GROUPS = ["Tg-B1", "AMPK+-/Tg-B1", "AMPK+/+", "AMPK+/-"]
COLORS = {
    "Tg-B1": "#8FA9C4",
    "AMPK+-/Tg-B1": "#BB5FC0",
    "AMPK+/+": "#6B63C9",
    "AMPK+/-": "#F2C6C8",
}
EDGE_COLORS = {
    "Tg-B1": "#5C7A99",
    "AMPK+-/Tg-B1": "#8E3A93",
    "AMPK+/+": "#43409A",
    "AMPK+/-": "#D19EA2",
}

# 6 对比较的纵向层级（单位为一个层距 step）
# 共享端点的比较必须错开整层，否则星号会压在连线上
LEVELS = {
    (0, 1): 1.0,
    (2, 3): 1.0,
    (1, 2): 2.0,
    (0, 2): 3.0,
    (1, 3): 4.0,
    (0, 3): 5.0,
}
N_LEVELS = 5.25


def star_label(p: float) -> str:
    """按平台口径把 P 值转为星号标记。"""
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def compute_stats(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """返回 (描述统计, 两两检验结果)。"""
    desc_rows = []
    test_rows = []
    for prot in PROTEINS:
        for g in GROUPS:
            v = df.loc[df["group"] == g, prot].to_numpy(dtype=float)
            desc_rows.append({
                "protein": prot, "group": g, "n": len(v),
                "mean": v.mean(), "sd": v.std(ddof=1),
                "sem": v.std(ddof=1) / np.sqrt(len(v)),
                "min": v.min(), "max": v.max(),
            })
        for i, j in itertools.combinations(range(len(GROUPS)), 2):
            x = df.loc[df["group"] == GROUPS[i], prot].to_numpy(dtype=float)
            y = df.loc[df["group"] == GROUPS[j], prot].to_numpy(dtype=float)
            t, p = stats.ttest_ind(x, y, equal_var=True)
            tw, pw = stats.ttest_ind(x, y, equal_var=False)
            u, pu = stats.mannwhitneyu(x, y, alternative="two-sided")
            test_rows.append({
                "protein": prot, "group1": GROUPS[i], "group2": GROUPS[j],
                "mean_diff": x.mean() - y.mean(),
                "t": t, "p_t": p, "p_welch": pw, "p_mwu": pu,
                "signif": star_label(p),
            })
    return pd.DataFrame(desc_rows), pd.DataFrame(test_rows)


def build_figure(df: pd.DataFrame, desc: pd.DataFrame, tests: pd.DataFrame) -> plt.Figure:
    fig = plt.figure(figsize=(7.2, 6.4))  # ≈183 mm 宽
    gs = fig.add_gridspec(
        3, 3, width_ratios=[1, 1, 0.34],
        left=0.075, right=0.975, top=0.965, bottom=0.075,
        wspace=0.62, hspace=0.52,
    )

    bar_w = 0.62
    xpos = np.arange(len(GROUPS))
    rng = np.random.default_rng(2026)

    # 五个指标量纲一致（同一批样本的蛋白表达强度），统一 y 轴范围便于跨分面比较
    all_vals = df.loc[df["group"].isin(GROUPS), PROTEINS].to_numpy(dtype=float)
    global_top = float(all_vals.max())
    ymax = np.ceil(global_top / 0.45 / 50.0) * 50.0
    step = (ymax - global_top - 0.075 * ymax) / N_LEVELS
    tip = 0.008 * ymax

    axes = []
    for k, prot in enumerate(PROTEINS):
        r, c = divmod(k, 2)
        ax = fig.add_subplot(gs[r, c])
        axes.append(ax)

        sub = desc[desc["protein"] == prot].set_index("group").loc[GROUPS]
        means = sub["mean"].to_numpy()
        sds = sub["sd"].to_numpy()

        ax.bar(
            xpos, means, width=bar_w,
            color=[COLORS[g] for g in GROUPS],
            edgecolor=[EDGE_COLORS[g] for g in GROUPS],
            linewidth=0.6, zorder=2,
        )
        # 原始数据点（n=5，轻微抖动）
        for i, g in enumerate(GROUPS):
            v = df.loc[df["group"] == g, prot].to_numpy(dtype=float)
            jit = rng.uniform(-0.10, 0.10, size=v.size)
            ax.scatter(xpos[i] + jit, v, s=5.5, c="#2B2B2B",
                       alpha=0.65, linewidths=0, zorder=4)
        # SD 误差棒
        ax.errorbar(
            xpos, means, yerr=sds, fmt="none",
            ecolor="#1A1A1A", elinewidth=0.9, capsize=3.0, capthick=0.9, zorder=3,
        )

        ax.set_ylim(0, ymax)
        ax.set_yticks(np.arange(0, ymax + 1e-9, 50.0 if ymax <= 300 else 100.0))

        # 显著性连线：绝对高度全分面统一
        for (i, j), lv in LEVELS.items():
            row = tests[(tests["protein"] == prot)
                        & (tests["group1"] == GROUPS[i])
                        & (tests["group2"] == GROUPS[j])].iloc[0]
            y = global_top + lv * step
            ax.plot([xpos[i], xpos[i], xpos[j], xpos[j]],
                    [y - tip, y, y, y - tip],
                    color="black", linewidth=0.75, solid_capstyle="butt", zorder=5)
            ax.text((xpos[i] + xpos[j]) / 2, y + 0.003 * ymax, row["signif"],
                    ha="center", va="bottom", fontsize=7.2,
                    fontweight="bold" if row["signif"] != "ns" else "normal",
                    color="black", zorder=6)

        ax.set_xlim(-0.62, len(GROUPS) - 0.38)
        ax.set_xticks(xpos)
        ax.set_xticklabels([])
        ax.tick_params(axis="x", length=0)
        ax.set_xlabel(prot, fontsize=9, labelpad=5, color="black")
        ax.tick_params(axis="y", labelsize=7.5, pad=2)

        for side in ("top", "right"):
            ax.spines[side].set_visible(False)

    # 图例：右侧留白列，图级精确定位，避免文字被画布裁切
    handles = [Patch(facecolor=COLORS[g], edgecolor=EDGE_COLORS[g], linewidth=0.6, label=g)
               for g in GROUPS]
    fig.legend(handles=handles, loc="center left", bbox_to_anchor=(0.845, 0.40),
               frameon=False, fontsize=7.5, handlelength=1.0, handleheight=1.0,
               handletextpad=0.5, labelspacing=0.8, borderaxespad=0.0)

    return fig


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_excel(DATA_XLSX)
    df.columns = [str(c).strip() for c in df.columns]
    df["group"] = df["group"].astype(str).str.strip()

    desc, tests = compute_stats(df)
    desc.to_csv(OUT_DIR / f"{STEM}_描述统计.csv", index=False, encoding="utf-8-sig")
    tests.to_csv(OUT_DIR / f"{STEM}_两两检验.csv", index=False, encoding="utf-8-sig")

    fig = build_figure(df, desc, tests)

    fig.savefig(OUT_DIR / f"{STEM}.png", dpi=300, facecolor="white")
    fig.savefig(OUT_DIR / f"{STEM}.pdf", facecolor="white")
    fig.savefig(OUT_DIR / f"{STEM}.svg", facecolor="white")
    fig.savefig(OUT_DIR / f"{STEM}.tiff", dpi=300, facecolor="white",
                pil_kwargs={"compression": "tiff_lzw"})
    plt.close(fig)

    # 位图统一压平为 RGB（去 alpha 通道），符合期刊投稿要求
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
        print(ext, im.mode, im.size)

    print("saved ->", OUT_DIR)


if __name__ == "__main__":
    main()
