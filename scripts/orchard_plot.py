# -*- coding: utf-8 -*-
"""果园图（orchard plot）——三水平元分析结果可视化。

果园图由森林图演化而来：
- 蓝色气泡 = 单个效应量，面积 ∝ 抽样方差的倒数（精度）
- 浅灰粗线 = 预测区间 PR（lowerPR ~ upperPR）
- 黑色粗线 = 置信区间 CL（lowerCL ~ upperCL）
- 白色圆点 = 模型估计值 estimate

数据：第一列样本名、第二列效应量 yi、第三列抽样方差 vi、
      第四列研究编号、第五列效应量编号（三水平随机效应模型）

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF + 结果表
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from meta_3level import fit_3level, modality_table  # noqa: E402

DATA_XLSX = Path(__file__).resolve().parents[1] / "data/charts/scatter_line/果园图.xlsx"
OUT_DIR = Path("D:/kunai/output/果园图")
STEM = "果园图"

C_BUBBLE = "#2196D6"
C_PI = "#DEDEDE"
C_CI = "#1A1A1A"


def load() -> tuple[pd.DataFrame, list[str]]:
    df = pd.read_excel(DATA_XLSX)
    df.columns = [str(c).strip() for c in df.columns]
    order = list(pd.unique(df[df.columns[0]]))
    return df, order


def analyse(df: pd.DataFrame, order: list[str]):
    col_m, col_y, col_v, col_study = df.columns[0], "yi", "vi", "Article"
    X = np.column_stack([(df[col_m] == m).astype(float) for m in order])
    res = fit_3level(df[col_y].to_numpy(float), X, df[col_v].to_numpy(float),
                     df[col_study].to_numpy())
    tab = modality_table(res, order)
    tab["n"] = tab["modality"].map(df[col_m].value_counts())
    tab["k_study"] = tab["modality"].map(
        df.groupby(col_m)[col_study].nunique())
    return res, tab


def draw(df: pd.DataFrame, order: list[str], res: dict, tab: pd.DataFrame,
         out_base: Path) -> plt.Figure:
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 9,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })
    fig, ax = plt.subplots(figsize=(7.6, 5.4))
    fig.subplots_adjust(left=0.155, right=0.685, top=0.955, bottom=0.145)

    col_m, col_y, col_v = df.columns[0], "yi", "vi"
    ypos = {m: len(order) - 1 - i for i, m in enumerate(order)}   # 首行在最上

    prec = 1.0 / df[col_v].to_numpy(float)
    lp = np.log10(prec)
    lo, hi = lp.min(), lp.max()
    size = 4.0 + 30.0 * (lp - lo) / (hi - lo)      # 面积（pt²）

    rng = np.random.default_rng(2026)
    yj = np.array([ypos[m] for m in df[col_m]])
    base = np.array([ypos[m] for m in df[col_m]], float)
    # 点云只在区间条上方散开，避免侵入下一行
    yj = base + np.clip(np.abs(rng.normal(0, 0.30, len(base))), 0.0, 0.78)

    # x = 0 参考线（效应量方向的分界）
    ax.axvline(0, color="#B8B8B8", linewidth=0.8, linestyle=(0, (4, 3)), zorder=1)
    ax.scatter(df[col_y], yj, s=size, c=C_BUBBLE, alpha=0.50,
               linewidths=0, zorder=2)

    for _, r in tab.iterrows():
        y = ypos[r["modality"]]
        ax.plot([r["lowerPR"], r["upperPR"]], [y, y], color=C_PI,
                linewidth=7.5, solid_capstyle="butt", zorder=3)
        ax.plot([r["lowerCL"], r["upperCL"]], [y, y], color=C_CI,
                linewidth=2.4, solid_capstyle="butt", zorder=4)
        ax.plot([r["estimate"]], [y], marker="o", markersize=6.2,
                markerfacecolor="white", markeredgecolor=C_CI,
                markeredgewidth=1.1, zorder=5)

    # 坐标轴
    xmin = float(min(df[col_y].min(), tab["lowerPR"].min())) - 0.12
    xmax = float(max(df[col_y].max(), tab["upperPR"].max())) + 0.12
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(-1.55, len(order) - 0.10)
    ax.set_yticks([ypos[m] for m in order])
    ax.set_yticklabels(order, fontsize=9)
    ax.tick_params(axis="y", length=0, pad=6)
    ax.tick_params(axis="x", labelsize=8.5)
    ax.set_xlabel("Effect size", fontsize=9.5, labelpad=6)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_linewidth(0.9)

    # 右侧统计列
    xr = xmax + 0.06 * (xmax - xmin)
    ax.text(xr, len(order) - 0.45, "b (SE)", fontsize=8, color="#555555",
            ha="left", va="center", clip_on=False, fontweight="bold")
    ax.text(xr + 0.30 * (xmax - xmin), len(order) - 0.45, "n", fontsize=8,
            color="#555555", ha="left", va="center", clip_on=False, fontweight="bold")
    for _, r in tab.iterrows():
        y = ypos[r["modality"]]
        ax.text(xr, y, f"{r['estimate']:.3f} ({r['se']:.3f})", fontsize=7.8,
                color="#1A1A1A", ha="left", va="center", clip_on=False)
        ax.text(xr + 0.30 * (xmax - xmin), y, f"{int(r['n'])}", fontsize=7.8,
                color="#1A1A1A", ha="left", va="center", clip_on=False)

    # 底部精度图例
    leg_y = -0.82
    ax.text(xmin + 0.02, leg_y + 0.38, "Precision (1/vi)", fontsize=7.6,
            color="#444444", ha="left", va="bottom")
    marks = [10, 50, 200, 1000]
    xs = np.linspace(xmin + 0.06, xmin + 0.06 + 0.72 * (xmax - xmin), len(marks))
    for x, m in zip(xs, marks):
        s = 5.0 + 38.0 * (np.log10(m) - lo) / (hi - lo)
        ax.scatter([x], [leg_y], s=s, c=C_BUBBLE, alpha=0.6, linewidths=0, clip_on=False)
        ax.text(x, leg_y - 0.30, f"{m}", fontsize=7, color="#444444",
                ha="center", va="top")
    return fig


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df, order = load()
    res, tab = analyse(df, order)

    tab.to_csv(OUT_DIR / f"{STEM}_各门元分析结果.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame([{
        "k_effects": int(res["k"]), "k_studies": int(res["n_study"]),
        "tau2_article": res["tau2_article"], "tau2_datapoint": res["tau2_datapoint"],
        "tau2_total": res["tau2_total"],
        "prop_heterogeneity_between_study": res["tau2_article"] / res["tau2_total"],
        "negll": res["negll"], "converged": res["converged"],
    }]).to_csv(OUT_DIR / f"{STEM}_模型参数.csv", index=False, encoding="utf-8-sig")

    fig = draw(df, order, res, tab, OUT_DIR / f"{STEM}.png")
    fig.savefig(OUT_DIR / f"{STEM}.png", dpi=300, facecolor="white")
    fig.savefig(OUT_DIR / f"{STEM}.pdf", facecolor="white")
    fig.savefig(OUT_DIR / f"{STEM}.svg", facecolor="white")
    fig.savefig(OUT_DIR / f"{STEM}.tiff", dpi=300, facecolor="white",
                pil_kwargs={"compression": "tiff_lzw"})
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

    print(tab.round(4).to_string(index=False))
    print(f"\ntau2_article={res['tau2_article']:.4f} tau2_datapoint={res['tau2_datapoint']:.4f}")
    print("saved ->", OUT_DIR)


if __name__ == "__main__":
    main()
