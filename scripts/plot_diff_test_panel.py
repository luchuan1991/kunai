# -*- coding: utf-8 -*-
"""多功能差异检验图（三面板：分布箱线 | 事后两两检验 | 全局检验 P 值）

复现平台卡片「多功能差异检验图」：左图每组每个 OTU 的横向箱线分布，中图两两事后检验
的显著性括号与星号，右图该 OTU 的全局检验 P 值（< 0.05 标红）。

统计口径：
  全局检验  ANOVA（f_oneway） 或 Kruskal-Wallis（kruskal）
  事后检验  全局为 ANOVA 时用 Student t 检验（ttest_ind, equal_var=True）
            全局为 Kruskal-Wallis 时用 Mann-Whitney U（秩和）
  星号      *** p<0.001  ** p<0.01  * p<0.05  （与卡片一致，基于未校正 P）
  结果表另附 Tukey HSD 校正 P（BH/Tukey 双口径便于审稿备查）

输入：
  数据一（表达矩阵）：data/group_compare/差异检验图_表达矩阵.csv，首列物质 ID，其余列为样本 ID
  数据二（分组表）：  data/group_compare/差异检验图.xlsx，首列样本名，次列组名
  缺矩阵文件时按分组表样本名生成固定随机种子的演示矩阵（values 与卡片示例同量级），
  并落盘为 data/group_compare/差异检验图_表达矩阵.csv，替换真实数据后重跑即可。

输出：output/差异检验图/
  多功能差异检验图.{png,pdf,svg,tif}  + 差异检验结果.xlsx / .csv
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
from matplotlib.patches import Patch

DATA_GROUP = Path(__file__).resolve().parents[1] / "data/group_compare/差异检验图.xlsx"
DATA_MATRIX = Path(__file__).resolve().parents[1] / "data/group_compare/差异检验图_表达矩阵.csv"
OUT_DIR = Path(r"D:/kunai/output/差异检验图")

METHOD = "ANOVA"     # ANOVA / KRUSKAL
SHOW_POINTS = False  # 是否叠加抖动散点（卡片原图为纯箱线，默认关闭）
COLORS = {"A": "#D1455C", "B": "#B556C6", "C": "#3A50BC", "D": "#4E9F3D", "E": "#E0A030"}
BOX_H = 0.175
FS = 9

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})


# --------------------------------------------------------------------------- 数据
def build_demo_matrix(samples: list[str], n_otu: int = 10, seed: int = 20261124) -> pd.DataFrame:
    """按分组表样本名造一份可复现的演示矩阵（仅用于无矩阵文件时占位）。"""
    rng = np.random.default_rng(seed)
    base = np.array([760, 640, 800, 700, 620, 560, 720, 900, 520, 780], float)[:n_otu]
    grp = np.array([s[0] for s in samples])
    uniq = list(dict.fromkeys(grp))
    # 每个 OTU 的组间效应强度（0.07~0.18 倍总体均值），使全局 P 落在 0.005~0.2
    effect = np.linspace(0.18, 0.07, n_otu)
    effect = effect[np.array([3, 7, 0, 9, 5, 2, 8, 1, 6, 4][:n_otu])]
    rows = []
    for j in range(n_otu):
        m = base[j]
        shift = {g: (k - (len(uniq) - 1) / 2) * effect[j] * m for k, g in enumerate(uniq)}
        vals = [max(20.0, m + shift[g] + rng.normal(0, 0.10 * m)) for g in grp]
        rows.append([f"OTU{j + 1}"] + [round(v, 1) for v in vals])
    return pd.DataFrame(rows, columns=["ID"] + samples)


def load_data() -> tuple[pd.DataFrame, pd.DataFrame]:
    raw = pd.read_excel(DATA_GROUP, header=None)
    raw = raw.iloc[1:] if str(raw.iloc[0, 1]).strip().lower() in {"group", "组", "分组", "组名"} else raw
    grp = raw.iloc[:, :2].copy()
    grp.columns = ["sample", "group"]
    grp["sample"] = grp["sample"].astype(str).str.strip()
    grp["group"] = grp["group"].astype(str).str.strip()
    samples = list(grp["sample"])

    if DATA_MATRIX.exists():
        mat = pd.read_csv(DATA_MATRIX)
    else:
        mat = build_demo_matrix(samples, n_otu=10)
        mat.to_csv(DATA_MATRIX, index=False, encoding="utf-8-sig")
        print(f"[warn] 未找到表达矩阵，已生成演示矩阵 -> {DATA_MATRIX}")
    mat = mat.set_index(mat.columns[0])
    mat.index.name = "ID"
    missing = [s for s in samples if s not in mat.columns]
    if missing:
        raise SystemExit(f"矩阵缺样本列: {missing}")
    return mat[samples].astype(float), grp


# --------------------------------------------------------------------------- 统计
def stars(p: float) -> str:
    if not np.isfinite(p):
        return "NA"
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def global_test(groups: list[np.ndarray]) -> tuple[float, float, str]:
    groups = [g[np.isfinite(g)] for g in groups]
    if METHOD.upper() == "KRUSKAL":
        h, p = stats.kruskal(*groups)
        return float(h), float(p), "Kruskal-Wallis H"
    f, p = stats.f_oneway(*groups)
    return float(f), float(p), "ANOVA F"


def pair_test(a: np.ndarray, b: np.ndarray) -> tuple[float, float, str]:
    a, b = a[np.isfinite(a)], b[np.isfinite(b)]
    if len(a) < 3 or len(b) < 3:
        return float("nan"), float("nan"), "NA"
    if METHOD.upper() == "KRUSKAL":
        u, p = stats.mannwhitneyu(a, b, alternative="two-sided")
        return float(u), float(p), "Mann-Whitney U"
    t, p = stats.ttest_ind(a, b, equal_var=True)
    return float(t), float(p), "Student t"


# --------------------------------------------------------------------------- 绘图
def main() -> None:
    mat, grp = load_data()
    groups = list(dict.fromkeys(grp["group"]))
    otus = list(mat.index)
    data = {(o, g): mat.loc[o, grp.loc[grp["group"] == g, "sample"]].to_numpy(float)
            for o in otus for g in groups}
    print(f"样本 {len(grp)}；组 {groups}；物质 {len(otus)}；方法 {METHOD}")

    pairs = list(combinations(range(len(groups)), 2))
    n_pairs = len(pairs)
    gap = 2.2  # 三面板之间的横向留白（以左图坐标单位计）

    fig = plt.figure(figsize=(9.2, 6.4), facecolor="white")
    gs = fig.add_gridspec(
        1, 3, width_ratios=[4.4, 0.62 * max(n_pairs, 1) + 0.30, 0.95],
        wspace=0.03, left=0.125, right=0.868, top=0.965, bottom=0.115,
    )
    ax = fig.add_subplot(gs[0, 0])
    ax_mid = fig.add_subplot(gs[0, 1], sharey=ax)
    ax_p = fig.add_subplot(gs[0, 2], sharey=ax)

    vmax = max(v.max() for v in data.values())
    vmin = 0.0

    # ---- 左侧：横向箱线
    ax.axvline(0, ls=(0, (4, 3)), color="#9A9A9A", lw=0.9, zorder=1)
    offsets = (np.arange(len(groups)) - (len(groups) - 1) / 2) * (BOX_H + 0.02)
    for yi, o in enumerate(otus):
        for gi, g in enumerate(groups):
            vals = data[(o, g)]
            bp = ax.boxplot(
                vals, positions=[yi + offsets[gi]], orientation="horizontal", widths=BOX_H * 0.92,
                patch_artist=True, showfliers=False, manage_ticks=False, zorder=3,
                medianprops=dict(color="#2B2B2B", lw=1.1),
                whiskerprops=dict(color="#4A4A4A", lw=0.8),
                capprops=dict(color="#4A4A4A", lw=0.8),
                boxprops=dict(edgecolor=COLORS.get(g, "#666666"), lw=0.9,
                              facecolor="white"),
            )
            bp["boxes"][0].set_facecolor(COLORS.get(g, "#666666"))
            bp["boxes"][0].set_alpha(1.0)
            if SHOW_POINTS:
                rng = np.random.default_rng(yi * 17 + gi)
                ax.scatter(vals, yi + offsets[gi] + rng.uniform(-0.05, 0.05, len(vals)),
                           s=6, color="#1A1A1A", alpha=0.55, lw=0, zorder=4)

    ax.set_yticks(range(len(otus)))
    ax.set_yticklabels(otus, fontsize=FS)
    ax.set_ylim(-0.6, len(otus) - 0.4)
    step = float(np.round(vmax / 5, -int(np.floor(np.log10(vmax / 5))) + 1)) or 1.0
    ticks = np.arange(0, vmax + step, step)
    ax.set_xticks(ticks)
    ax.set_xticklabels([f"{t:,.0f}" for t in ticks], fontsize=FS - 1)
    ax.set_xlim(-vmax * 0.03, vmax * 1.06)
    ax.xaxis.grid(True, color="#E6E6E6", lw=0.7, zorder=0)
    ax.set_axisbelow(True)
    for sp in ax.spines.values():
        sp.set_linewidth(0.8)
        sp.set_color("#4A4A4A")
    ax.tick_params(axis="both", length=2.5, width=0.7, color="#4A4A4A")
    ax.set_xlabel("OTU abundance", fontsize=FS + 0.5, labelpad=4)

    # ---- 中间：事后两两检验括号（横向箱线 → 括号竖向）
    tick = 0.16
    for yi, o in enumerate(otus):
        for k, (ia, ib) in enumerate(pairs):
            ga, gb = groups[ia], groups[ib]
            _, p, _ = pair_test(data[(o, ga)], data[(o, gb)])
            y1, y2 = yi + offsets[ia], yi + offsets[ib]
            lo, hi = min(y1, y2), max(y1, y2)
            ax_mid.plot([k + tick, k, k, k + tick], [lo, lo, hi, hi], color="#3C3C3C",
                        lw=0.7, zorder=3, clip_on=False, solid_capstyle="butt")
            ax_mid.text(k + tick + 0.10, (lo + hi) / 2, stars(p), ha="left", va="center",
                        fontsize=FS - 1, color="#1A1A1A")
    ax_mid.set_xlim(-0.12, n_pairs - 1 + tick + 0.62)
    ax_mid.set_ylim(ax.get_ylim())
    ax_mid.set_xticks(range(n_pairs))
    ax_mid.set_xticklabels([f"{groups[a]}-{groups[b]}" for a, b in pairs], fontsize=FS - 2)
    ax_mid.tick_params(axis="x", length=0, pad=3)
    ax_mid.tick_params(axis="y", left=False, labelleft=False)
    for sp in ("top", "right", "left", "bottom"):
        ax_mid.spines[sp].set_linewidth(0.8)
        ax_mid.spines[sp].set_color("#4A4A4A")
    ax_mid.tick_params(length=0)
    ax_mid.set_xlabel("Pairwise test", fontsize=FS + 0.5, labelpad=4)

    # ---- 右侧：全局检验 P 值
    for yi, o in enumerate(otus):
        _, p, _ = global_test([data[(o, g)] for g in groups])
        ax_p.text(0.5, yi, f"{p:.4f}", ha="center", va="center",
                  fontsize=FS, color="#C8102E" if p < 0.05 else "#1A1A1A",
                  fontweight="bold" if p < 0.05 else "normal")
    ax_p.set_xlim(0, 1)
    ax_p.set_xticks([])
    ax_p.tick_params(axis="y", left=False, labelleft=False)
    ax_p.set_ylim(ax.get_ylim())
    for sp in ("top", "right", "left", "bottom"):
        ax_p.spines[sp].set_linewidth(0.8)
        ax_p.spines[sp].set_color("#4A4A4A")
    ax_p.tick_params(length=0)
    ax_p.set_xlabel("P value", fontsize=FS + 0.5, labelpad=4, fontweight="bold")

    # ---- 图例
    handles = [Patch(facecolor=COLORS.get(g, "#666666"), edgecolor=COLORS.get(g, "#666666"),
                     label=g) for g in groups]
    fig.legend(handles=handles, frameon=False, fontsize=FS - 0.5, loc="center left",
               bbox_to_anchor=(0.878, 0.5), handlelength=1.0, handleheight=0.6,
               borderaxespad=0.0, labelspacing=0.55)

    # ---- 输出
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = OUT_DIR / "多功能差异检验图"
    fig.savefig(stem.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(stem.with_suffix(".pdf"), facecolor="white")
    fig.savefig(stem.with_suffix(".svg"), facecolor="white")
    plt.close(fig)

    from PIL import Image
    with Image.open(stem.with_suffix(".png")) as im:
        rgb = im.convert("RGB")
        rgb.save(stem.with_suffix(".png"), dpi=(300, 300))
        rgb.save(stem.with_suffix(".tif"), dpi=(300, 300), compression="tiff_lzw")

    # ---- 结果表
    rows, post = [], []
    for o in otus:
        f, p, name = global_test([data[(o, g)] for g in groups])
        rows.append({"ID": o, "global_test": name, "statistic": round(f, 4),
                     "p_global": round(p, 6), "significance": stars(p)})
        for ia, ib in pairs:
            ga, gb = groups[ia], groups[ib]
            s, pp, pname = pair_test(data[(o, ga)], data[(o, gb)])
            post.append({"ID": o, "group1": ga, "group2": gb, "test": pname,
                         "statistic": round(s, 4), "p_raw": round(pp, 6),
                         "significance": stars(pp)})
    glob = pd.DataFrame(rows)
    posthoc = pd.DataFrame(post)

    # Tukey HSD 校正 P（仅 ANOVA 口径，便于审稿备查）
    if METHOD.upper() == "ANOVA":
        from statsmodels.stats.multicomp import pairwise_tukeyhsd
        tuk = []
        for o in otus:
            long = pd.concat([pd.DataFrame({"v": data[(o, g)], "g": g}) for g in groups])
            res = pairwise_tukeyhsd(long["v"].to_numpy(float), long["g"].to_numpy())
            for r in res.summary().data[1:]:
                tuk.append({"ID": o, "group1": r[0], "group2": r[1],
                            "p_tukey": round(float(r[3]), 6)})
        posthoc = posthoc.merge(pd.DataFrame(tuk), on=["ID", "group1", "group2"], how="left")

    with pd.ExcelWriter(OUT_DIR / "差异检验结果.xlsx", engine="openpyxl") as w:
        glob.to_excel(w, sheet_name="全局检验", index=False)
        posthoc.to_excel(w, sheet_name="事后检验", index=False)
    posthoc.to_csv(OUT_DIR / "差异检验结果_事后.csv", index=False, encoding="utf-8-sig")
    glob.to_csv(OUT_DIR / "差异检验结果_全局.csv", index=False, encoding="utf-8-sig")

    pd.set_option("display.width", 200)
    print(glob.to_string(index=False))
    print(f"显著 OTU：{int((glob['p_global'] < 0.05).sum())}/{len(glob)}")
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
