# -*- coding: utf-8 -*-
"""多重变量相关性检测堆积柱图（百分比堆积 + 逐柱卡方检验 P 值）

复现平台卡片「多重变量相关性检测堆积柱图」：
  X 轴 = 第 X_COL 列分类变量（默认第 1 列，与原卡片参数一致）
  堆叠 = 第 Y_COL 列分类变量（默认第 2 列）
  每根柱子上方标注该柱的卡方检验 P 值，柱内标注各分类的百分比，柱下标 n

统计口径（与 R 的 chisq.test 对齐）：
  整体检验   r×c 列联表 Pearson 卡方（correction=False，等价 chisq.test(correct=FALSE)）
  逐柱检验   以该柱的观测频数对「全样本 Y 边际分布」做拟合优度卡方（df = k-1）
             该分解满足 Pearson 卡方的可加性：Σ 逐柱 χ² = 整体 χ²，故逐柱 P 可视为
             整体检验在每根柱子上的「贡献显著性」，这是卡片逐柱标 P 的合理口径。
  效应量     Cramér's V = sqrt(χ² / (n·(min(r,c)-1)))

输出：output/多重变量相关性检测堆积柱图/
  多重变量相关性检测堆积柱图.{png,pdf,svg,tif}
  卡方检验结果.xlsx（列联表 / 逐柱检验 / 全变量两两卡方）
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

DATA_FILE = Path(__file__).resolve().parents[1] / "data/correlation_network/多重变量相关性检测堆积柱图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/多重变量相关性检测堆积柱图")

X_COL = 1     # X 轴分类变量所在列（1 起算，与原卡片参数一致）
Y_COL = 2     # 堆叠分类变量所在列
MISSING_TOKENS = {"", "na", "nan", "none", "unknow", "unknown", "-"}
DROP_MISSING = False   # True 时把缺失/unknown 当缺失剔除；False 时作为独立分类保留

PALETTE = ["#C8354A", "#33518F", "#2E8B57", "#E0A030", "#7B4FA8", "#4E9F9F"]
FS = 9

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})


# --------------------------------------------------------------------------- 工具
def apportion(pcts: np.ndarray) -> list[int]:
    """最大余数法把百分比取整，保证各段相加恰为 100。"""
    floor = np.floor(pcts).astype(int)
    rest = 100 - floor.sum()
    if rest:
        order = np.argsort(-(pcts - floor))
        for i in order[:rest]:
            floor[i] += 1
    return floor.tolist()


def natural_key(s: str) -> list:
    """自然排序键：A1 < A2 < A10，Stage I < II < III。"""
    import re
    roman = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5}
    parts = re.split(r"(\d+)", str(s))
    key = []
    for p in parts:
        if p.isdigit():
            key.append((1, int(p), ""))
        else:
            key.append((0, 0, p.lower()))
    low = str(s).strip().lower()
    return [key, roman.get(low, 99)]


def chi2_table(ct: pd.DataFrame) -> dict:
    """r×c 列联表 Pearson 卡方（不校正）。"""
    chi2, p, dof, exp = stats.chi2_contingency(ct.to_numpy(float), correction=False)
    n = ct.to_numpy().sum()
    v = float(np.sqrt(chi2 / (n * (min(ct.shape) - 1))))
    return {"chi2": float(chi2), "p": float(p), "dof": int(dof),
            "cramers_v": round(v, 4), "min_expected": float(exp.min()),
            "cells_lt5": int((exp < 5).sum())}


# --------------------------------------------------------------------------- 主流程
def main() -> None:
    df = pd.read_excel(DATA_FILE)
    xname, yname = df.columns[X_COL - 1], df.columns[Y_COL - 1]
    d = df[[xname, yname]].copy()
    for c in (xname, yname):
        d[c] = d[c].astype(str).str.strip()
    if DROP_MISSING:
        mask = ~(d[xname].str.lower().isin(MISSING_TOKENS) |
                 d[yname].str.lower().isin(MISSING_TOKENS))
        d = d[mask]
    print(f"X = {xname}（{d[xname].nunique()} 类）；Y = {yname}（{d[yname].nunique()} 类）；n = {len(d)}")

    ct = pd.crosstab(d[xname], d[yname])
    ct = ct.loc[sorted(ct.index, key=natural_key)]        # 保持 A1/A2/A3 这类自然顺序
    y_order = list(ct.sum(0).sort_values(ascending=False).index)   # 频数多的压底
    ct = ct[y_order]
    overall = chi2_table(ct)

    # ---- 逐柱拟合优度卡方（对全样本 Y 边际分布）
    tot = ct.sum(0).to_numpy(float)
    N = tot.sum()
    per_bar = []
    for x in ct.index:
        obs = ct.loc[x].to_numpy(float)
        n = obs.sum()
        exp = n * tot / N
        c2 = float(((obs - exp) ** 2 / exp).sum())
        per_bar.append({"X": x, "n": int(n), "chi2": round(c2, 6),
                        "dof": len(obs) - 1, "p": float(stats.chi2.sf(c2, len(obs) - 1))})
    per_bar = pd.DataFrame(per_bar)
    print(f"整体 χ² = {overall['chi2']:.3f}, df = {overall['dof']}, p = {overall['p']:.3e}, "
          f"Cramér's V = {overall['cramers_v']}")
    print(per_bar.assign(p=per_bar['p'].map(lambda v: f'{v:.3e}')).to_string(index=False))
    assert abs(per_bar["chi2"].sum() - overall["chi2"]) < 1e-4, "逐柱 χ² 之和应等于整体 χ²"

    # ---- 绘图
    fig, ax = plt.subplots(figsize=(5.6, 4.9), facecolor="white")
    xs = np.arange(len(ct))
    bw = 0.62
    color_of = {y: PALETTE[i % len(PALETTE)] for i, y in enumerate(ct.columns)}

    pct_mat = ct.div(ct.sum(1), axis=0).to_numpy(float) * 100
    ints = [apportion(row) for row in pct_mat]                    # 每根柱的整数百分比
    bottoms = np.zeros(len(ct))
    for yi, y in enumerate(ct.columns):
        pct = pct_mat[:, yi]
        ax.bar(xs, pct, bottom=bottoms, width=bw, color=color_of[y], edgecolor="white",
               linewidth=0.9, label=y, zorder=2)
        for xi, (v, b) in enumerate(zip(pct, bottoms)):
            if v >= 6:
                ax.text(xs[xi], b + v / 2, f"{ints[xi][yi]}%", ha="center",
                        va="center", fontsize=FS - 0.5, color="white", zorder=3)
        bottoms += pct

    # 柱子外框
    ax.bar(xs, np.full(len(ct), 100.0), width=bw, fill=False, edgecolor="#3A3A3A",
           linewidth=0.8, zorder=4)

    # 柱顶 P 值
    for xi, pv in enumerate(per_bar["p"]):
        ax.text(xs[xi], 101.6, f"p = {pv:.2e}", ha="center", va="bottom",
                fontsize=FS - 1, color="#B3121F" if pv < 0.05 else "#4D4D4D",
                fontweight="bold" if pv < 0.05 else "normal")

    ax.set_xticks(xs)
    ax.set_xticklabels([f"{x}\n(n = {int(n)})" for x, n in zip(ct.index, ct.sum(1))],
                       fontsize=FS - 0.5)
    ax.set_xlim(-0.62, len(ct) - 0.38)
    ax.set_ylim(0, 112)
    ax.set_yticks([0, 20, 40, 60, 80, 100])
    ax.set_yticklabels(["0%", "20%", "40%", "60%", "80%", "100%"], fontsize=FS - 1)
    ax.set_xlabel(xname, fontsize=FS + 1, labelpad=4)
    ax.set_ylabel("Percentage", fontsize=FS + 1, labelpad=6)
    ax.yaxis.grid(True, color="#EBEBEB", lw=0.7, zorder=0)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_linewidth(0.9)
        ax.spines[sp].set_color("#3A3A3A")
    ax.tick_params(axis="x", length=0, pad=4)
    ax.tick_params(axis="y", length=2.5, width=0.7, color="#3A3A3A")

    handles, labels = ax.get_legend_handles_labels()
    ax.legend(handles[::-1], labels[::-1], title=yname, frameon=False, fontsize=FS - 1,
              title_fontsize=FS - 0.5, loc="center left", bbox_to_anchor=(1.01, 0.5),
              handlelength=1.0, handleheight=0.9, labelspacing=0.5, borderaxespad=0.0)
    fig.subplots_adjust(left=0.115, right=0.80, top=0.93, bottom=0.20)

    # 图注：整体检验结果 + 逐柱口径（便于图注直接引用）
    fig.text(0.012, 0.068,
             f"Overall $\\chi^2$({overall['dof']}) = {overall['chi2']:.2f}, "
             f"p = {overall['p']:.2e}, Cramér's V = {overall['cramers_v']:.2f}, n = {int(N)}",
             fontsize=6.8, color="#404040", ha="left")
    fig.text(0.012, 0.028,
             f"Per-bar p: goodness-of-fit of each bar against the marginal {yname} distribution "
             f"(df = k$-$1); $\\sum$ per-bar $\\chi^2$ = overall $\\chi^2$",
             fontsize=6.8, color="#404040", ha="left")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = OUT_DIR / "多重变量相关性检测堆积柱图"
    fig.savefig(stem.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(stem.with_suffix(".pdf"), facecolor="white")
    fig.savefig(stem.with_suffix(".svg"), facecolor="white")
    plt.close(fig)

    from PIL import Image
    with Image.open(stem.with_suffix(".png")) as im:
        rgb = im.convert("RGB")
        rgb.save(stem.with_suffix(".png"), dpi=(300, 300))
        rgb.save(stem.with_suffix(".tif"), dpi=(300, 300), compression="tiff_lzw")

    # ---- 全变量两两卡方（探索用，含 Cramér's V）
    pair_rows = []
    cols = [c for c in df.columns]
    for a, b in combinations(cols, 2):
        sub = df[[a, b]].astype(str)
        sub = sub[~(sub[a].str.lower().isin(MISSING_TOKENS) | sub[b].str.lower().isin(MISSING_TOKENS))]
        if sub[a].nunique() < 2 or sub[b].nunique() < 2:
            continue
        c = pd.crosstab(sub[a], sub[b])
        r = chi2_table(c)
        pair_rows.append({"var1": a, "var2": b, "n": len(sub),
                          "chi2": round(r["chi2"], 3), "dof": r["dof"],
                          "p": r["p"], "cramers_v": r["cramers_v"],
                          "min_expected": round(r["min_expected"], 2),
                          "cells_lt5": r["cells_lt5"]})
    pairs = pd.DataFrame(pair_rows).sort_values("p")

    with pd.ExcelWriter(OUT_DIR / "卡方检验结果.xlsx", engine="openpyxl") as w:
        ct.to_excel(w, sheet_name=f"列联表_{xname}_{yname}")
        per_bar.to_excel(w, sheet_name="逐柱检验", index=False)
        pd.DataFrame([{"X": xname, "Y": yname, **overall}]).to_excel(
            w, sheet_name="整体检验", index=False)
        pairs.to_excel(w, sheet_name="全变量两两卡方", index=False)
    per_bar.to_csv(OUT_DIR / "逐柱检验.csv", index=False, encoding="utf-8-sig")
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
