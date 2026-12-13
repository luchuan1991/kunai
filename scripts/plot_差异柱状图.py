# -*- coding: utf-8 -*-
"""
差异柱状图（平台科研作图卡片复现）
----------------------------------
平台卡片：统计学分析 / 差异柱状图
数据：data/group_compare/差异柱状图.xlsx（4 组 × 5 重复 × 5 个指标）

参数映射（对应平台"参数选择 / 图形设置"面板）
  * 差异检测     -> t_test（R t.test 默认 Welch 双侧，不等方差）
  * 误差棒计算   -> 标准差（SD）
  * 图形颜色     -> 深蓝灰 / 珊瑚红 / 浅橙 / 浅青
  * 标题、坐标轴 -> Relative protein density，0~210 step 30
  * 显著性       -> 两两比较中仅标注 p<0.05 的组合，按 (i,j) 升序自下而上排布

验证事实（Welch t-test, n=5/组）：
  Beclin-1 : 1-3*, 2-3*, 3-4*                    （3 条，与平台截图一致）
  mTOR     : 1-3**, 2-3*, 3-4*                   （3 条）
  p-mTOR   : 1-3**, 1-4*, 2-3*, 3-4*             （4 条）
  ULK1     : 1-3**, 1-4**, 2-3**, 3-4*           （4 条）
  p-ULK1   : 1-2*, 1-3***, 1-4**, 2-3**, 3-4*    （5 条）

输出：PNG(300dpi, RGB) / PDF / SVG / TIFF
"""
from __future__ import annotations

import itertools
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

warnings.filterwarnings("ignore")

# ---------------------------------------------------------------- 参数
TEST = "t_test"           # "t_test" or "wilcox_test"
ERROR_BAR = "sd"          # "sd" or "sem"
ALPHA = 0.05

COLORS = ["#34495E", "#E87461", "#F5B97F", "#B8DBE0"]
EDGE = "#222222"
YLABEL = "Relative protein density"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "axes.edgecolor": EDGE,
    "axes.linewidth": 0.9,
    "xtick.color": EDGE,
    "ytick.color": EDGE,
    "svg.fonttype": "none",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "axes.unicode_minus": False,
})


def load():
    df = pd.read_excel(Path(__file__).resolve().parents[1] / "data" / "group_compare" / "差异柱状图.xlsx")
    groups = list(pd.unique(df["group"]))
    markers = [c for c in df.columns if c != "group"]
    return df, groups, markers


def stars(p: float) -> str:
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def test_p(a, b):
    from scipy import stats
    if TEST == "wilcox_test":
        return float(stats.mannwhitneyu(a, b, alternative="two-sided").pvalue)
    # R t.test 默认 Welch（equal_var=False）
    return float(stats.ttest_ind(a, b, equal_var=False).pvalue)


def bracket(ax, x1, x2, y, label, fontsize=8.2):
    """带两端下折的显著性括号。"""
    h = 1.1
    ax.plot([x1, x1, x2, x2], [y, y + h, y + h, y],
            color=EDGE, lw=0.8, solid_capstyle="butt", zorder=6)
    ax.text((x1 + x2) / 2, y + h + 1.0, label,
            ha="center", va="bottom", fontsize=fontsize, color=EDGE, zorder=7)


def build(df, groups, markers) -> plt.Figure:
    n_group, n_mark = len(groups), len(markers)
    W, H = 9.2, 6.4
    fig, ax = plt.subplots(figsize=(W, H), dpi=300)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    step = 0.92                       # 组内柱间距
    xpos = lambda g, k: g * (n_group * step + 1.1) + k * step   # noqa: E731

    # 统计量 + 两两检验
    summary = {}
    sig_all = {}
    for m in markers:
        vals = [df.loc[df["group"] == gp, m].to_numpy(float) for gp in groups]
        means = np.array([v.mean() for v in vals])
        errs = np.array([v.std(ddof=1) / (np.sqrt(len(v)) if ERROR_BAR == "sem" else 1.0)
                         for v in vals])
        summary[m] = (means, errs, vals)
        sig = []
        for i, j in itertools.combinations(range(n_group), 2):
            p = test_p(vals[i], vals[j])
            if p < ALPHA:
                sig.append((i, j, stars(p), p))
        sig_all[m] = sig

    top_mean = max((m + e).max() for m, e, _ in summary.values())
    y_base = top_mean + 4.0
    line_step = 6.2
    max_lines = max(len(v) for v in sig_all.values())
    y_max = int(np.ceil((y_base + (max_lines - 1) * line_step + 14) / 30) * 30)

    # 绘制
    for g, m in enumerate(markers):
        means, errs, vals = summary[m]
        for k in range(n_group):
            x = xpos(g, k)
            ax.bar(x, means[k], width=0.62, color=COLORS[k], edgecolor=EDGE,
                   linewidth=0.85, zorder=2)
            # 原始散点（jitter）
            rng = np.random.default_rng(20261124 + g * 100 + k)
            xj = x + rng.uniform(-0.16, 0.16, len(vals[k]))
            ax.scatter(xj, vals[k], s=20, c=COLORS[k], edgecolors=EDGE,
                       linewidths=0.45, zorder=4)
            # 误差棒
            ax.errorbar(x, means[k], yerr=errs[k], fmt="none", ecolor=EDGE,
                        elinewidth=0.85, capsize=3.2, capthick=0.85, zorder=5)

        # 显著性括号：按 (i,j) 升序自下而上
        for level, (i, j, lab, _) in enumerate(sig_all[m]):
            y = y_base + level * line_step
            bracket(ax, xpos(g, i) - 0.23, xpos(g, j) + 0.23, y, lab)

    ax.set_xticks([xpos(g, (n_group - 1) / 2) for g in range(n_mark)])
    ax.set_xticklabels(markers, fontsize=10.5, color=EDGE)
    ax.set_xlim(xpos(0, 0) - 0.75,
                xpos(n_mark - 1, n_group - 1) + 0.75)
    ax.set_ylabel(YLABEL, fontsize=11, color=EDGE, labelpad=8)
    ax.set_ylim(0, max(210, y_max))
    ax.set_yticks(np.arange(0, max(210, y_max) + 1, 30))
    ax.tick_params(axis="y", labelsize=9.5, length=4, width=0.8, pad=4)
    ax.tick_params(axis="x", length=0, pad=8)
    ax.grid(False)

    handles = [Patch(facecolor=COLORS[k], edgecolor=EDGE, linewidth=0.8, label=gp)
               for k, gp in enumerate(groups)]
    leg = ax.legend(handles=handles, loc="upper left", frameon=True,
                    bbox_to_anchor=(1.01, 1.0),            # 图外右侧，避免遮挡 p-ULK1 显著性括号
                    fontsize=9.2, handlelength=1.2, handleheight=1.0,
                    borderpad=0.5, labelspacing=0.35, edgecolor=EDGE)
    leg.get_frame().set_facecolor("white")
    leg.get_frame().set_linewidth(0.8)
    for t in leg.get_texts():
        t.set_color(EDGE)

    fig.subplots_adjust(left=0.095, right=0.79, top=0.97, bottom=0.12)
    return fig, sig_all


def strip_alpha(paths):
    try:
        from PIL import Image
    except Exception:
        return
    for p in paths:
        if p.suffix.lower() in (".png", ".tif", ".tiff"):
            with Image.open(p) as im:
                if im.mode != "RGB":
                    im.convert("RGB").save(p, dpi=im.info.get("dpi", (300, 300)))


def main():
    out = Path(__file__).resolve().parents[1] / "output" / "差异柱状图"
    out.mkdir(parents=True, exist_ok=True)
    df, groups, markers = load()
    fig, sig_all = build(df, groups, markers)
    stem = "差异柱状图"
    fig.savefig(out / f"{stem}.png", dpi=300, facecolor="white")
    fig.savefig(out / f"{stem}.pdf", facecolor="white")
    fig.savefig(out / f"{stem}.svg", facecolor="white")
    fig.savefig(out / f"{stem}.tif", dpi=300, facecolor="white",
                pil_kwargs={"compression": "tiff_lzw"})
    plt.close(fig)
    strip_alpha([out / f"{stem}.png", out / f"{stem}.tif"])

    from PIL import Image
    with Image.open(out / f"{stem}.png") as im:
        print(f"PNG {im.size[0]}x{im.size[1]} px  mode={im.mode}  dpi={im.info.get('dpi')}")
    print(f"检验={TEST}  误差棒={ERROR_BAR}  组数={len(groups)}  指标={len(markers)}  n/组=5")
    for m, sig in sig_all.items():
        print(f"  {m}: {len(sig)} 条 -> " + ", ".join(f"{i+1}-{j+1}{lab}" for i, j, lab, _ in sig))
    for p in sorted(out.iterdir()):
        print(f"  {p.name}  {p.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
