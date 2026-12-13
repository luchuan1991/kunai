# -*- coding: utf-8 -*-
"""交叉配对柱状图（组内配对 + 组间比较 + 四层 P 值括号）

复现平台卡片「交叉配对柱状图」：
  第 1 列 = 分组标签（groupA / groupB …）
  第 2、3 列 = 两种条件（如 治疗前 / 治疗后）的配对数值

每个分组画两根柱（均值 + SD 误差棒），同一样本的前后值用细线连接（配对关系）；
四个括号：组内前后配对检验（每组一个）+ 同一条件下的组间检验（每个条件一个）。

统计口径
  组内   配对 t 检验（ttest_rel）；wilcox 切换为 Wilcoxon 符号秩
  组间   Welch t 检验（equal_var=False）—— 与平台结果逐位吻合（本例 P=0.5237 / 0.001716）
  P 值未校正，直接标在括号上方，<0.05 标红

输出：output/交叉配对柱状图/
  交叉配对柱状图.{png,pdf,svg,tif}
  交叉配对柱状图结果.xlsx（描述统计 / 检验结果）
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

DATA_FILE = Path(__file__).resolve().parents[1] / "data/charts/bar/交叉配对柱状图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/交叉配对柱状图")

METHOD = "t"                 # t / wilcox（组内）
ERR = "sd"                   # sd / se
COND_COLORS = ["#C08F5E", "#8B3A9E"]
BAR_W = 0.34
FS = 9
YL = "Value"                 # 纵轴标题（可改成具体指标名）

plt.rcParams.update({
    "font.family": ["Arial", "Microsoft YaHei"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})


def fmt_p(p: float) -> str:
    if not np.isfinite(p):
        return "P = NA"
    if p >= 0.01:
        return f"P = {p:.4f}"
    return f"P = {p:.2e}"


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    gcol = df.columns[0]
    conds = [df.columns[1], df.columns[2]]
    df[gcol] = df[gcol].astype(str).str.strip()
    groups = list(dict.fromkeys(df[gcol]))
    for c in conds:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    print(f"分组 {groups}；条件 {conds}")

    # ---------------- 统计
    desc, tests = [], []
    for g in groups:
        s = df[df[gcol] == g].dropna(subset=conds)
        a, b = s[conds[0]].to_numpy(float), s[conds[1]].to_numpy(float)
        for c, v in zip(conds, (a, b)):
            desc.append({"分组": g, "条件": c, "n": len(v),
                         "mean": round(float(v.mean()), 4),
                         "sd": round(float(v.std(ddof=1)), 4),
                         "se": round(float(v.std(ddof=1) / np.sqrt(len(v))), 4),
                         "median": round(float(np.median(v)), 4)})
        if METHOD == "wilcox":
            st, p = stats.wilcoxon(a, b)
        else:
            st, p = stats.ttest_rel(a, b)
        d = (b - a).mean() / (b - a).std(ddof=1) if len(a) > 1 else np.nan
        tests.append({"类型": "组内配对", "对比": f"{g}: {conds[0]} vs {conds[1]}",
                      "n": len(a), "statistic": round(float(st), 4),
                      "p": float(p), "cohens_dz": round(float(d), 3) if np.isfinite(d) else None})
    for c in conds:
        x = df.loc[df[gcol] == groups[0], c].dropna().to_numpy(float)
        y = df.loc[df[gcol] == groups[1], c].dropna().to_numpy(float)
        if METHOD == "wilcox":
            st, p = stats.mannwhitneyu(x, y, alternative="two-sided")
        else:
            st, p = stats.ttest_ind(x, y, equal_var=False)
        tests.append({"类型": "组间", "对比": f"{groups[0]} vs {groups[1]} ({c})",
                      "n": f"{len(x)}/{len(y)}", "statistic": round(float(st), 4),
                      "p": float(p), "cohens_dz": None})
    tests = pd.DataFrame(tests)
    print(tests.to_string(index=False))

    # ---------------- 绘图
    gap = 1.05
    xpos = {g: i * (2.0 + gap) for i, g in enumerate(groups)}
    off = 0.20

    vals = df[conds].to_numpy(float).ravel()
    vmax = float(np.nanmax(vals))
    vmin = min(0.0, float(np.nanmin(vals)))

    fig, ax = plt.subplots(figsize=(4.6, 5.2), facecolor="white")
    for g in groups:
        x = xpos[g]
        s = df[df[gcol] == g].dropna(subset=conds)
        for k, c in enumerate(conds):
            v = s[c].to_numpy(float)
            bx = x + (k - 0.5) * 2 * off
            err = v.std(ddof=1) if ERR == "sd" else v.std(ddof=1) / np.sqrt(len(v))
            ax.bar(bx, v.mean(), width=BAR_W, color=COND_COLORS[k], edgecolor="#2B2B2B",
                   linewidth=0.8, zorder=2)
            ax.errorbar(bx, v.mean(), yerr=err, fmt="none", ecolor="#2B2B2B",
                        elinewidth=0.8, capsize=3.2, capthick=0.8, zorder=4)
            jitter = np.linspace(-0.06, 0.06, len(v))
            ax.plot(bx + jitter, v, "o", ms=2.8, mfc=COND_COLORS[k], mec="#1A1A1A",
                    mew=0.4, zorder=5)
        # 配对连线
        a = s[conds[0]].to_numpy(float)
        b = s[conds[1]].to_numpy(float)
        ja = np.linspace(-0.06, 0.06, len(a))
        for i in range(len(a)):
            ax.plot([x - off + ja[i], x + off + ja[i]], [a[i], b[i]], color="#5A5A5A",
                    lw=0.55, alpha=0.9, zorder=3)
        # 条件名与组名（放在轴下方，用混合坐标避免被裁剪）
        tr = ax.get_xaxis_transform()
        for k, c in enumerate(conds):
            ax.text(x + (k - 0.5) * 2 * off, -0.035, c, transform=tr,
                    ha="right", va="top", rotation=45, rotation_mode="anchor",
                    fontsize=FS - 2, color="#333333")
        ax.text(x, -0.145, g, transform=tr, ha="center", va="top",
                fontsize=FS - 0.5, fontweight="bold", color="#1A1A1A")

    # 四层括号：窄的（组内）在下，宽的（组间）在上
    blocks = []
    for g in groups:
        row = tests[(tests["类型"] == "组内配对") &
                    (tests["对比"] == f"{g}: {conds[0]} vs {conds[1]}")].iloc[0]
        blocks.append((xpos[g] - off, xpos[g] + off, float(row["p"])))
    for c in conds:
        row = tests[(tests["类型"] == "组间") &
                    (tests["对比"] == f"{groups[0]} vs {groups[1]} ({c})")].iloc[0]
        k = conds.index(c)
        blocks.append((xpos[groups[0]] + (k - 0.5) * 2 * off,
                       xpos[groups[-1]] + (k - 0.5) * 2 * off, float(row["p"])))
    blocks.sort(key=lambda b: b[1] - b[0])

    step = (vmax - vmin) * 0.115
    y0 = vmax + (vmax - vmin) * 0.10
    for k, (x1, x2, p) in enumerate(blocks):
        h = y0 + k * step
        ax.plot([x1, x1, x2, x2], [h, h + step * 0.22, h + step * 0.22, h],
                color="#2B2B2B", lw=0.8, zorder=6, clip_on=False)
        ax.text((x1 + x2) / 2, h + step * 0.30, fmt_p(p), ha="center", va="bottom",
                fontsize=FS - 3.2, color="#B3121F" if p < 0.05 else "#3A3A3A",
                fontweight="bold" if p < 0.05 else "normal", zorder=7)

    ax.set_xlim(xpos[groups[0]] - 0.55, xpos[groups[-1]] + 0.55)
    ax.set_ylim(vmin, y0 + step * (len(blocks) + 0.7))
    ax.set_xticks([xpos[g] for g in groups])
    ax.set_xticklabels([])
    ax.tick_params(axis="x", length=0)
    ax.set_ylabel(YL, fontsize=FS + 0.5, labelpad=6)
    ax.set_xlabel("")
    ax.grid(True, axis="y", color="#EDEDED", lw=0.6, zorder=0)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_linewidth(0.9)
        ax.spines[sp].set_color("#3A3A3A")
    ax.tick_params(axis="y", labelsize=FS - 1.5, length=2.5, width=0.7, color="#3A3A3A")

    handles = [Line2D([0], [0], color=COND_COLORS[i], lw=6, label=c)
               for i, c in enumerate(conds)]
    ax.legend(handles=handles, frameon=False, fontsize=FS - 1.5, loc="upper left",
              handlelength=0.9, handleheight=0.65, labelspacing=0.35,
              borderaxespad=0.2)

    fig.subplots_adjust(left=0.135, right=0.975, top=0.905, bottom=0.235)
    lab = ("paired t-test within group; Welch's t-test between groups"
           if METHOD == "t" else
           "Wilcoxon signed-rank within group; Mann-Whitney U between groups")
    fig.text(0.012, 0.062, f"Bars = mean with {'SD' if ERR == 'sd' else 'SE'} error bars; "
             "lines join paired observations; dots = individual samples.",
             fontsize=6.4, color="#404040", ha="left")
    fig.text(0.012, 0.022, f"P values: {lab}, unadjusted; "
             f"n = {len(df[df[gcol] == groups[0]])} per group.",
             fontsize=6.4, color="#404040", ha="left")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = OUT_DIR / "交叉配对柱状图"
    fig.savefig(stem.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(stem.with_suffix(".pdf"), facecolor="white")
    fig.savefig(stem.with_suffix(".svg"), facecolor="white")
    plt.close(fig)

    from PIL import Image
    with Image.open(stem.with_suffix(".png")) as im:
        rgb = im.convert("RGB")
        rgb.save(stem.with_suffix(".png"), dpi=(300, 300))
        rgb.save(stem.with_suffix(".tif"), dpi=(300, 300), compression="tiff_lzw")

    with pd.ExcelWriter(OUT_DIR / "交叉配对柱状图结果.xlsx", engine="openpyxl") as w:
        pd.DataFrame(desc).to_excel(w, sheet_name="描述统计", index=False)
        tests.to_excel(w, sheet_name="检验结果", index=False)
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
