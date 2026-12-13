# -*- coding: utf-8 -*-
"""矩阵交叉配对箱线图（分面矩阵 + 前后配对连线 + 显著性括号）

复现平台卡片「矩阵交叉配对箱线图」：
  首列 = 颜色分组（组别 A组 / B组）
  次列 = 横向分组（时间 治疗前 / 治疗后）
  第 3 列起每列 = 一个单元格（指标1…指标4）

每个单元格：
  横向两个时间点，每个时间点上两组各一箱（对比色），组内受试者用细线连接（配对关系）
  括号四层：组内前后配对 t 检验（A前-A后、B前-B后）+ 同时点组间比较（A前-B前、A后-B后）

统计口径
  配对比较  配对 t 检验（ttest_rel）；Wilcoxon 符号秩（wilcoxon）可切
  组间比较  两样本 t 检验（ttest_ind, equal_var=True）；Wilcoxon 秩和可切
  P 值未校正，直接标在括号上方；<0.05 标红

⚠ 配对依据：本表没有受试者 ID 列，配对按「同一组别内的行序」一一对应（与卡片一致）。
   真实数据若有受试者编号，应改用编号匹配，否则配对检验无效。

输出：output/矩阵交叉配对箱线图/
  矩阵交叉配对箱线图.{png,pdf,svg,tif}
  交叉配对箱线图结果.xlsx（描述统计 / 配对与组间检验）
"""

from __future__ import annotations

from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

DATA_FILE = Path(__file__).resolve().parents[1] / "data/charts/box_violin/矩阵交叉配对箱线图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/矩阵交叉配对箱线图")

METHOD = "t"                 # t / wilcox
COLORS = ["#C08F5E", "#8B3A9E", "#2E8B57", "#C0392B"]
BOX_W = 0.30
OFFSET = 0.19
FS = 8.5

plt.rcParams.update({
    "font.family": ["Arial", "Microsoft YaHei"],   # 逐字形回退，中文落到雅黑
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})


def stars(p: float) -> str:
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def paired_p(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    if METHOD == "wilcox":
        s, p = stats.wilcoxon(a, b)
        return float(s), float(p)
    s, p = stats.ttest_rel(a, b)
    return float(s), float(p)


def indep_p(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    if METHOD == "wilcox":
        s, p = stats.mannwhitneyu(a, b, alternative="two-sided")
        return float(s), float(p)
    s, p = stats.ttest_ind(a, b, equal_var=True)
    return float(s), float(p)


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    gcol, tcol = df.columns[0], df.columns[1]
    metrics = list(df.columns[2:])
    df[gcol] = df[gcol].astype(str).str.strip()
    df[tcol] = df[tcol].astype(str).str.strip()
    groups = list(dict.fromkeys(df[gcol]))
    times = list(dict.fromkeys(df[tcol]))
    print(f"分组 {groups}；时间 {times}；单元格 {metrics}")

    # 取值：data[(metric, group, time)] = ndarray（按行序，用于配对）
    data, desc, rec = {}, [], []
    for m in metrics:
        for g in groups:
            for t in times:
                v = pd.to_numeric(df[(df[gcol] == g) & (df[tcol] == t)][m],
                                  errors="coerce").dropna().to_numpy(float)
                data[(m, g, t)] = v
                desc.append({"单元格": m, "分组": g, "时间": t, "n": len(v),
                             "mean": round(float(v.mean()), 3),
                             "sd": round(float(v.std(ddof=1)), 3) if len(v) > 1 else None,
                             "median": round(float(np.median(v)), 3)})

    # 四种比较：组内前后配对（2 个）+ 同时点组间（2 个）
    for m in metrics:
        for g in groups:
            a, b = data[(m, g, times[0])], data[(m, g, times[1])]
            n = min(len(a), len(b))
            s, p = paired_p(a[:n], b[:n]) if n >= 3 else (np.nan, np.nan)
            rec.append({"单元格": m, "比较": f"{g}: {times[0]} vs {times[1]}",
                        "类型": "paired", "n": n, "statistic": round(s, 4) if n >= 3 else None,
                        "p": p, "significance": stars(p) if np.isfinite(p) else "NA"})
        if len(groups) >= 2:
            for t in times:
                a, b = data[(m, groups[0], t)], data[(m, groups[1], t)]
                s, p = indep_p(a, b)
                rec.append({"单元格": m, "比较": f"{groups[0]} vs {groups[1]} ({t})",
                            "类型": "independent", "n": f"{len(a)}/{len(b)}",
                            "statistic": round(s, 4), "p": p, "significance": stars(p)})
    tests = pd.DataFrame(rec)
    print(tests.to_string(index=False))

    # ---------------- 绘图：2 列矩阵
    ncol = 2
    nrow = int(np.ceil(len(metrics) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(3.75 * ncol + 0.5, 3.15 * nrow + 1.0),
                             facecolor="white", squeeze=False)
    for idx, m in enumerate(metrics):
        ax = axes[idx // ncol][idx % ncol]
        xs = np.arange(len(times), dtype=float)
        vals = np.concatenate([data[(m, g, t)] for g in groups for t in times])
        lo, hi = float(vals.min()), float(vals.max())
        rng = hi - lo if hi > lo else 1.0

        # 箱线
        for gi, g in enumerate(groups):
            off = (gi - (len(groups) - 1) / 2) * (OFFSET * 2)
            for ti, t in enumerate(times):
                v = data[(m, g, t)]
                pos = xs[ti] + off
                q1, med, q3 = np.percentile(v, [25, 50, 75])
                minh = rng * 0.020                       # 退化箱体给最小可见高度
                if q3 - q1 < minh:
                    q1, q3 = med - minh / 2, med + minh / 2
                st = {"med": float(med), "q1": float(q1), "q3": float(q3),
                      "whislo": float(v.min()), "whishi": float(v.max()), "fliers": []}
                bp = ax.bxp([st], positions=[pos], widths=BOX_W, patch_artist=True,
                            showfliers=False, manage_ticks=False, zorder=3,
                            medianprops=dict(color="#1A1A1A", lw=1.1),
                            whiskerprops=dict(color="#3A3A3A", lw=0.7),
                            capprops=dict(color="#3A3A3A", lw=0.7),
                            boxprops=dict(facecolor=COLORS[gi % len(COLORS)],
                                          edgecolor="#3A3A3A", lw=0.7))
                bp["boxes"][0].set_facecolor(COLORS[gi % len(COLORS)])
                ax.plot(np.full(len(v), pos), v, "o", ms=2.4,
                        mfc=COLORS[gi % len(COLORS)], mec="#2B2B2B", mew=0.4, zorder=5)
            # 配对连线
            a, b = data[(m, g, times[0])], data[(m, g, times[1])]
            n = min(len(a), len(b))
            for k in range(n):
                ax.plot([xs[0] + off, xs[1] + off], [a[k], b[k]], color="#6E6E6E",
                        lw=0.45, alpha=0.85, zorder=4)

        # 括号：窄（组间，同时点）在下，宽（组内前后）在上
        blocks = []
        if len(groups) >= 2:
            for ti, t in enumerate(times):
                x1 = xs[ti] - OFFSET
                x2 = xs[ti] + OFFSET
                row = tests[(tests["单元格"] == m) &
                            (tests["比较"] == f"{groups[0]} vs {groups[1]} ({t})")].iloc[0]
                blocks.append((x1, x2, float(row["p"])))
        for gi, g in enumerate(groups):
            off = (gi - (len(groups) - 1) / 2) * (OFFSET * 2)
            row = tests[(tests["单元格"] == m) &
                        (tests["比较"] == f"{g}: {times[0]} vs {times[1]}")].iloc[0]
            blocks.append((xs[0] + off, xs[1] + off, float(row["p"])))
        blocks.sort(key=lambda b: b[1] - b[0])

        step = rng * 0.100
        y0 = hi + rng * 0.075
        for k, (x1, x2, p) in enumerate(blocks):
            h = y0 + k * step
            ax.plot([x1, x1, x2, x2], [h, h + step * 0.22, h + step * 0.22, h],
                    color="#3A3A3A", lw=0.6, zorder=6, clip_on=False)
            ax.text((x1 + x2) / 2, h + step * 0.28,
                    ("P = %.3f" % p) if np.isfinite(p) else "P = NA",
                    ha="center", va="bottom", fontsize=FS - 2.2,
                    color="#B3121F" if (np.isfinite(p) and p < 0.05) else "#3A3A3A",
                    fontweight="bold" if (np.isfinite(p) and p < 0.05) else "normal",
                    zorder=7)

        ax.set_xlim(-0.55, len(times) - 1 + 0.55)
        ax.set_ylim(lo - rng * 0.07, y0 + step * (len(blocks) + 0.9))
        ax.set_xticks(xs)
        ax.set_xticklabels(times, fontsize=FS - 0.5)
        ax.set_title(m, fontsize=FS + 1, fontweight="bold", pad=6)
        ax.set_ylabel("", fontsize=FS - 0.5)
        ax.grid(True, axis="y", color="#EDEDED", lw=0.6, zorder=0)
        ax.set_axisbelow(True)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        for sp in ("left", "bottom"):
            ax.spines[sp].set_linewidth(0.8)
            ax.spines[sp].set_color("#3A3A3A")
        ax.tick_params(length=2, width=0.6, color="#3A3A3A")

    for k in range(len(metrics), nrow * ncol):
        axes[k // ncol][k % ncol].axis("off")

    handles = [Patch(facecolor=COLORS[i % len(COLORS)], edgecolor="#3A3A3A", lw=0.6,
                     label=g) for i, g in enumerate(groups)]
    handles.append(Line2D([0], [0], color="#6E6E6E", lw=0.8, label="paired subject"))
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 0.965),
               ncol=len(handles), frameon=False, fontsize=FS - 0.5, handlelength=1.2,
               handleheight=0.8, columnspacing=1.4)
    fig.subplots_adjust(left=0.105, right=0.985, top=0.905, bottom=0.165,
                        wspace=0.34, hspace=0.30)

    n_txt = " / ".join(f"{g} n = {len(data[(metrics[0], g, times[0])])}" for g in groups)
    fig.text(0.012, 0.085,
             "Boxes: Q1\u2013Q3 with median line, whiskers 1.5\u00d7IQR; dots = individual "
             "subjects; grey lines join paired observations of the same group.",
             fontsize=6.6, color="#404040", ha="left")
    lab = ("paired t-test within group, two-sample t-test between groups"
           if METHOD == "t" else
           "Wilcoxon signed-rank within group, rank-sum between groups")
    fig.text(0.012, 0.045,
             f"P values: {lab}; unadjusted. {n_txt}. "
             "Pairing is by row order within group (no subject ID column in the input).",
             fontsize=6.6, color="#404040", ha="left")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = OUT_DIR / "矩阵交叉配对箱线图"
    fig.savefig(stem.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(stem.with_suffix(".pdf"), facecolor="white")
    fig.savefig(stem.with_suffix(".svg"), facecolor="white")
    plt.close(fig)

    from PIL import Image
    with Image.open(stem.with_suffix(".png")) as im:
        rgb = im.convert("RGB")
        rgb.save(stem.with_suffix(".png"), dpi=(300, 300))
        rgb.save(stem.with_suffix(".tif"), dpi=(300, 300), compression="tiff_lzw")

    with pd.ExcelWriter(OUT_DIR / "交叉配对箱线图结果.xlsx", engine="openpyxl") as w:
        pd.DataFrame(desc).to_excel(w, sheet_name="描述统计", index=False)
        tests.to_excel(w, sheet_name="检验结果", index=False)
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
