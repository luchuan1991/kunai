# -*- coding: utf-8 -*-
"""PLS-PM 结构方程路径图（复现平台「PLS-PM结构方差模型分析」卡片）。

模型：satisfaction 数据集，6 个潜变量
外部模型 blocks：1:5=IMAG, 6:10=EXPE, 11:15=QUAL, 16:19=VAL, 20:23=SAT, 24:27=LOY
内部模型：下三角布尔矩阵，列影响行，共 10 条路径

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF + 路径系数表 + 拟合优度表
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pls_pm_core import bootstrap_paths, block_quality, pls_pm, star  # noqa: E402

DATA_XLSX = Path(__file__).resolve().parents[1] / "data/regression/PLS-PM结构方差模型分析.xlsx"
MODEL_XLSX = Path(__file__).resolve().parents[1] / "data/regression/PLS-PM结构方差模型分析 (1).xlsx"
OUT_DIR = Path("D:/kunai/output/PLS-PM结构方差模型分析")
STEM = "PLS-PM结构方程路径图"

BLOCKS = [
    ["imag1", "imag2", "imag3", "imag4", "imag5"],
    ["expe1", "expe2", "expe3", "expe4", "expe5"],
    ["qual1", "qual2", "qual3", "qual4", "qual5"],
    ["val1", "val2", "val3", "val4"],
    ["sat1", "sat2", "sat3", "sat4"],
    ["loy1", "loy2", "loy3", "loy4"],
]

# 节点坐标（画布 0-10 × 0-10）
NODE_POS = {
    "LOY": (2.55, 8.35),
    "IMAG": (7.35, 8.35),
    "SAT": (2.55, 5.15),
    "QUAL": (7.45, 4.30),
    "EXPE": (2.55, 1.55),
    "VAL": (7.35, 1.55),
}
NODE_W, NODE_H = 2.05, 0.72

COL_POS = "#D93A26"
COL_NEG = "#2B57B8"
COL_NS = "#9B9B9B"


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    X = pd.read_excel(DATA_XLSX)
    pm = pd.read_excel(MODEL_XLSX, index_col=0)
    pm.index = [str(i).strip() for i in pm.index]
    pm.columns = [str(c).strip() for c in pm.columns]
    return X, pm


def compute(X: pd.DataFrame, pm: pd.DataFrame, n_boot: int = 500):
    inds = [c for b in BLOCKS for c in b]
    Xi = X[inds]
    res = pls_pm(Xi, BLOCKS, pm)
    se, tv, pv = bootstrap_paths(Xi, BLOCKS, pm, n_boot=n_boot)

    lv = list(pm.index)
    E = pm.to_numpy(float)
    rows = []
    for k in range(len(lv)):
        for j in range(len(lv)):
            if E[k, j] != 0:
                rows.append({
                    "source": lv[j], "target": lv[k],
                    "beta": res.paths.iloc[k, j],
                    "se": se.iloc[k, j], "t": tv.iloc[k, j], "p": pv.iloc[k, j],
                    "sig": star(pv.iloc[k, j]),
                })
    edges = pd.DataFrame(rows).sort_values("beta", ascending=False)
    qual = block_quality(res, Xi, BLOCKS)
    return res, edges, qual


def draw(res, edges: pd.DataFrame, out_png: Path) -> plt.Figure:
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 9,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })
    fig, ax = plt.subplots(figsize=(6.6, 5.6))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    ax.axis("off")
    fig.subplots_adjust(left=0.02, right=0.98, top=0.98, bottom=0.03)

    boxes = {}
    for name, (x, y) in NODE_POS.items():
        box = FancyBboxPatch(
            (x - NODE_W / 2, y - NODE_H / 2), NODE_W, NODE_H,
            boxstyle="round,pad=0.02,rounding_size=0.18",
            linewidth=1.1, edgecolor="#2B2B2B", facecolor="white", zorder=3,
        )
        ax.add_patch(box)
        ax.text(x, y, name, ha="center", va="center",
                fontsize=11, fontweight="bold", color="#1A1A1A", zorder=4)
        boxes[name] = box

    # 标注位置微调（按各线实际斜率取垂直偏移，避免压线/相互重叠）
    label_off = {
        ("IMAG", "LOY"): (0.0, 0.34),
        ("IMAG", "SAT"): (-0.30, 0.24),
        ("IMAG", "EXPE"): (0.85, 1.30),
        ("SAT", "LOY"): (-0.62, 0.0),
        ("EXPE", "SAT"): (0.60, 0.0),
        ("QUAL", "SAT"): (-0.45, 0.58),
        ("VAL", "SAT"): (0.05, 0.42),
        ("EXPE", "QUAL"): (0.0, -0.40),
        ("EXPE", "VAL"): (0.0, -0.30),
        ("QUAL", "VAL"): (0.72, 0.0),
    }

    for _, r in edges.iterrows():
        a, b = r["source"], r["target"]
        if a not in NODE_POS or b not in NODE_POS:
            continue
        sig = r["sig"] != "ns"
        color = COL_NS if not sig else (COL_POS if r["beta"] >= 0 else COL_NEG)
        ls = (0, (4, 3)) if not sig else "-"
        arrow = FancyArrowPatch(
            NODE_POS[a], NODE_POS[b],
            patchA=boxes[a], patchB=boxes[b],
            arrowstyle="-|>,head_width=3.2,head_length=6.5",
            mutation_scale=1.0, linewidth=1.5 if sig else 1.2,
            linestyle=ls, color=color, shrinkA=1.5, shrinkB=1.5,
            joinstyle="miter", zorder=2,
        )
        ax.add_patch(arrow)

        ox, oy = label_off.get((a, b), (0.0, 0.25))
        px = (NODE_POS[a][0] + NODE_POS[b][0]) / 2 + ox
        py = (NODE_POS[a][1] + NODE_POS[b][1]) / 2 + oy
        txt = f"{r['beta']:.3f}" + (f" {r['sig']}" if r["sig"] != "ns" else " ns")
        ax.text(px, py, txt, ha="center", va="center", fontsize=8.2,
                color=color, zorder=5,
                fontweight="bold" if sig else "normal",
                bbox=dict(boxstyle="square,pad=0.12", fc="white", ec="none", alpha=0.9))

    ax.text(5.0, 0.30, f"Goodness of Fit: {res.gof:.2f}",
            ha="center", va="center", fontsize=11.5, color="#1A1A1A")
    return fig


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    X, pm = load()
    res, edges, qual = compute(X, pm)

    edges.to_csv(OUT_DIR / f"{STEM}_路径系数.csv", index=False, encoding="utf-8-sig")
    qual.to_csv(OUT_DIR / f"{STEM}_块质量.csv", index=False, encoding="utf-8-sig")

    fit = pd.DataFrame([{
        "GoF": res.gof,
        "n_samples": len(X),
        "n_indicators": sum(len(b) for b in BLOCKS),
        "n_paths": len(edges),
        "n_sig": int((edges["sig"] != "ns").sum()),
        "iterations": res.n_iter,
        "converged": res.converged,
    }])
    fit.to_csv(OUT_DIR / f"{STEM}_拟合优度.csv", index=False, encoding="utf-8-sig")

    r2 = res.r2.dropna()
    r2.rename("R2").to_csv(OUT_DIR / f"{STEM}_R2.csv", index_label="LV", encoding="utf-8-sig")

    fig = draw(res, edges, OUT_DIR / f"{STEM}.png")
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

    print(edges.to_string(index=False))
    print(f"\nGoF = {res.gof:.4f}   R2 = {r2.round(3).to_dict()}")
    print("saved ->", OUT_DIR)


if __name__ == "__main__":
    main()
