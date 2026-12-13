# -*- coding: utf-8 -*-
"""矩阵差异小提琴图（分面矩阵 + 组间 P 值）

复现平台卡片「矩阵差异小提琴图」：
  首行 = 分面（每个小图一个指标，如 LSC17 score / LSC6 score）
  首列 = 每个小图内的颜色分组（如 Non FLT3-ITD / FLT3-ITD）
  其余为数值，允许空/NA

统计与绘图口径
  核密度   Gaussian KDE，带宽默认 nrd0（= R density() 默认口径），可换 scott / silverman / 数值
  小提琴   按观测范围裁剪（trim），宽度 = 密度；内部白盒 = IQR，横线 = 中位数
  差异检验 两样本 t 检验（equal_var=True）或 Wilcoxon 秩和（Mann-Whitney U），P 标在图上
  结果表另给 Cohen's d、中位数差、t / U 双口径 P，便于判断偏态数据是否该换非参数

输出：output/矩阵差异小提琴图/
  矩阵差异小提琴图.{png,pdf,svg,tif}
  小提琴图结果.xlsx（描述统计 / 差异检验）
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

DATA_FILE = Path(__file__).resolve().parents[1] / "data/group_compare/矩阵差异小提琴图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/矩阵差异小提琴图")

METHOD = "t"            # t / wilcox
BANDWIDTH = "nrd0"      # nrd0 / scott / silverman / 数值（如 0.35）
COLORS = ["#E5B33F", "#5B2C6F", "#2E8B57", "#C0392B", "#2E5F8A"]
FS = 9

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})


def kde_curve(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """返回 (grid, density)，在观测范围内裁剪。"""
    x = np.asarray(x, float)
    if BANDWIDTH == "nrd0":
        sd = x.std(ddof=1)
        iqr = np.subtract(*np.percentile(x, [75, 25]))
        h = 0.9 * min(sd, iqr / 1.34) * len(x) ** -0.2
        factor = h / sd if sd > 0 else 0.3
    elif BANDWIDTH in ("scott", "silverman"):
        factor = BANDWIDTH
    else:
        factor = float(BANDWIDTH) / x.std(ddof=1) if x.std(ddof=1) > 0 else 0.3
    grid = np.linspace(x.min(), x.max(), 256)
    dens = stats.gaussian_kde(x, bw_method=factor)(grid)
    return grid, dens


def fmt_p(p: float) -> str:
    if p >= 0.001:
        return f"P = {p:.3f}"
    return f"P = {p:.1e}"


def main() -> None:
    raw = pd.read_excel(DATA_FILE, header=None)
    panels = [str(v).strip() for v in raw.iloc[0, 1:].tolist() if pd.notna(v)]
    body = raw.iloc[1:].copy()
    body.columns = ["grp"] + panels
    body["grp"] = body["grp"].astype(str).str.strip()
    groups = list(dict.fromkeys(body["grp"]))
    print(f"分面 {panels}；分组 {groups}；原始行 {len(body)}")

    data, desc, tests = {}, [], []
    for pn in panels:
        for g in groups:
            v = pd.to_numeric(body.loc[body["grp"] == g, pn], errors="coerce").dropna().to_numpy()
            data[(pn, g)] = v
            desc.append({"分面": pn, "分组": g, "n": len(v),
                         "mean": round(float(v.mean()), 3) if len(v) else None,
                         "sd": round(float(v.std(ddof=1)), 3) if len(v) > 1 else None,
                         "median": round(float(np.median(v)), 3) if len(v) else None,
                         "q1": round(float(np.percentile(v, 25)), 3) if len(v) else None,
                         "q3": round(float(np.percentile(v, 75)), 3) if len(v) else None,
                         "min": round(float(v.min()), 3) if len(v) else None,
                         "max": round(float(v.max()), 3) if len(v) else None})
        if len(groups) >= 2:
            for a, b in [(groups[0], g) for g in groups[1:]]:
                xa, xb = data[(pn, a)], data[(pn, b)]
                if len(xa) < 2 or len(xb) < 2:
                    continue
                t, p_t = stats.ttest_ind(xa, xb, equal_var=True)
                u, p_u = stats.mannwhitneyu(xa, xb, alternative="two-sided")
                sp = np.sqrt(((len(xa) - 1) * xa.var(ddof=1) +
                              (len(xb) - 1) * xb.var(ddof=1)) / (len(xa) + len(xb) - 2))
                d = (xb.mean() - xa.mean()) / sp if sp > 0 else np.nan
                p_use = p_t if METHOD == "t" else p_u
                tests.append({"分面": pn, "group1": a, "group2": b,
                              "n1": len(xa), "n2": len(xb),
                              "mean1": round(float(xa.mean()), 3),
                              "mean2": round(float(xb.mean()), 3),
                              "median1": round(float(np.median(xa)), 3),
                              "median2": round(float(np.median(xb)), 3),
                              "median_diff": round(float(np.median(xb) - np.median(xa)), 3),
                              "mean_diff": round(float(xb.mean() - xa.mean()), 3),
                              "cohens_d": round(float(d), 4),
                              "t": round(float(t), 4), "p_ttest": float(p_t),
                              "U": round(float(u), 2), "p_wilcoxon": float(p_u),
                              "method_used": METHOD, "p_used": float(p_use),
                              "significance": "ns" if p_use >= 0.05 else
                                              ("*" if p_use < 0.05 else "")})
    tests = pd.DataFrame(tests)
    print(tests[["分面", "group1", "group2", "n1", "n2", "cohens_d",
                 "p_ttest", "p_wilcoxon"]].to_string(index=False))

    # ---------------- 绘图（1 行 × 分面数）
    npanel = len(panels)
    fig, axes = plt.subplots(1, npanel, figsize=(3.3 * npanel + 0.6, 4.0),
                             facecolor="white", squeeze=False)
    for j, pn in enumerate(panels):
        ax = axes[0][j]
        vals_all = np.concatenate([data[(pn, g)] for g in groups if len(data[(pn, g)])])
        lo, hi = vals_all.min(), vals_all.max()
        rng = hi - lo if hi > lo else 1.0
        for k, g in enumerate(groups):
            v = data[(pn, g)]
            if len(v) < 2:
                continue
            grid, dens = kde_curve(v)
            half = 0.46 * dens / dens.max()
            ax.fill_betweenx(grid, k - half, k + half, facecolor=COLORS[k % len(COLORS)],
                             edgecolor="#2B2B2B", linewidth=0.6, zorder=2)
            q1, med, q3 = np.percentile(v, [25, 50, 75])
            ax.add_patch(plt.Rectangle((k - 0.075, q1), 0.15, q3 - q1, facecolor="white",
                                       edgecolor="#2B2B2B", linewidth=0.6, zorder=3))
            ax.plot([k - 0.075, k + 0.075], [med, med], color="#1A1A1A", lw=1.0, zorder=4)
            ax.plot([k, k], [v.min(), q1], color="#2B2B2B", lw=0.6, zorder=3)
            ax.plot([k, k], [q3, v.max()], color="#2B2B2B", lw=0.6, zorder=3)

        # 顶部 P 值
        row = tests[tests["分面"] == pn]
        if len(row):
            p = float(row.iloc[0]["p_used"])
            d = float(row.iloc[0]["cohens_d"])
            label = (fmt_p(p) + (" (ns)" if p >= 0.05 else "")
                     + f"; d = {d:+.2f}".replace("-", "\u2212"))
            ax.text((len(groups) - 1) / 2, hi + rng * 0.07, label, ha="center",
                    va="bottom", fontsize=FS - 0.5,
                    color="#4D4D4D" if p >= 0.05 else "#B3121F",
                    fontweight="normal" if p >= 0.05 else "bold")

        ax.set_xlim(-0.6, len(groups) - 0.4)
        ax.set_ylim(lo - rng * 0.05, hi + rng * 0.15)
        ax.set_xticks(range(len(groups)))
        ax.set_xticklabels(["\n".join(textwrap.wrap(g, 16)) for g in groups],
                           fontsize=FS - 1.5)
        ax.set_title(pn, fontsize=FS + 1, fontweight="bold", pad=6)
        ax.set_ylabel("Score", fontsize=FS, labelpad=4)
        ax.grid(True, axis="y", color="#EDEDED", lw=0.6, zorder=0)
        ax.set_axisbelow(True)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        for sp in ("left", "bottom"):
            ax.spines[sp].set_linewidth(0.8)
            ax.spines[sp].set_color("#3A3A3A")
        ax.tick_params(length=2, width=0.6, color="#3A3A3A")

    n_txt = "; ".join(
        f"{pn}: n = " + " vs ".join(str(len(data[(pn, g)])) for g in groups)
        for pn in panels)
    fig.subplots_adjust(left=0.085, right=0.985, top=0.86, bottom=0.235, wspace=0.30)
    fig.text(0.012, 0.105,
             "Violins: Gaussian kernel density (bandwidth = "
             f"{BANDWIDTH}, trimmed to observed range); inner white box = IQR with median; "
             "whisker line spans min\u2013max.",
             fontsize=6.6, color="#404040", ha="left")
    lab = "two-sample t-test" if METHOD == "t" else "Wilcoxon rank-sum test"
    fig.text(0.012, 0.062,
             f"P values from {lab} (unadjusted, one comparison per facet); d = Cohen's d. "
             f"{n_txt}.",
             fontsize=6.6, color="#404040", ha="left")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = OUT_DIR / "矩阵差异小提琴图"
    fig.savefig(stem.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(stem.with_suffix(".pdf"), facecolor="white")
    fig.savefig(stem.with_suffix(".svg"), facecolor="white")
    plt.close(fig)

    from PIL import Image
    with Image.open(stem.with_suffix(".png")) as im:
        rgb = im.convert("RGB")
        rgb.save(stem.with_suffix(".png"), dpi=(300, 300))
        rgb.save(stem.with_suffix(".tif"), dpi=(300, 300), compression="tiff_lzw")

    with pd.ExcelWriter(OUT_DIR / "小提琴图结果.xlsx", engine="openpyxl") as w:
        pd.DataFrame(desc).to_excel(w, sheet_name="描述统计", index=False)
        tests.to_excel(w, sheet_name="差异检验", index=False)
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
