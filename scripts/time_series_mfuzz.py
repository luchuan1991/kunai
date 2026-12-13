# -*- coding: utf-8 -*-
"""时间序列趋势分析（Mfuzz 风格模糊 C 均值聚类图）。

复现平台「时间序列趋势分析」卡片的作图结果，输出投稿级四件套：
PNG(300dpi, RGB) / PDF / SVG / TIFF(300dpi, LZW)。

流程与 R 包 Mfuzz 对齐：
1. standardise：按行 z-score（(x - mean)/sd，sd 用 n-1）
2. mestimate：m = 1 + (1418/N + 22.05)·d^-2 + (12.33/N + 0.243)·d^(-0.0406·lnN - 0.1134)
3. e1071::cmeans 等价的标准 FCM（Bezdek），目标函数 J = Σ u^m · d²
4. 绘图：每簇一个面板，成员曲线按 membership 上色，中心线加粗

运行：python scripts/time_series_mfuzz.py
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.cm import ScalarMappable
from matplotlib.colors import Normalize
from PIL import Image
from scipy.spatial.distance import cdist

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "charts" / "dynamic" / "时间序列趋势分析.xlsx"
OUT_STEM = ROOT / "时间序列趋势分析"
OUT_TAB = ROOT / "时间序列趋势分析_聚类结果.xlsx"

N_CLUSTERS = 10
M_FUZZ = None  # None → 用 mestimate 估计
SEED = 42
N_INIT = 12
MAX_ITER = 500
TOL = 1e-6
PLOT_SPACE = "raw"  # "raw" 原始值（与平台一致）/ "z" 标准化值

CMAP = "RdYlBu_r"

plt.rcParams.update(
    {
        "font.family": ["Times New Roman", "DejaVu Serif"],
        "font.size": 9,
        "axes.labelsize": 9.5,
        "axes.titlesize": 9.5,
        "axes.linewidth": 0.8,
        "axes.edgecolor": "#3F3F3F",
        "xtick.labelsize": 7.2,
        "ytick.labelsize": 7.2,
        "xtick.major.width": 0.7,
        "ytick.major.width": 0.7,
        "xtick.major.size": 2.8,
        "ytick.major.size": 2.8,
        "figure.facecolor": "white",
        "savefig.facecolor": "white",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
    }
)


def standardise(x: np.ndarray) -> np.ndarray:
    """按行 z-score，与 Mfuzz::standardise 一致（sd 取 n-1）。"""
    mu = x.mean(axis=1, keepdims=True)
    sd = x.std(axis=1, ddof=1, keepdims=True)
    sd = np.where(sd < 1e-12, 1.0, sd)
    return (x - mu) / sd


def mestimate(n_points: int, dim: int) -> float:
    """Mfuzz::mestimate 的公式（Schwämmle & Jensen 2010）。"""
    return (
        1
        + (1418 / n_points + 22.05) * dim**-2
        + (12.33 / n_points + 0.243) * dim ** (-0.0406 * np.log(n_points) - 0.1134)
    )


def fcm(x: np.ndarray, c: int, m: float, seed: int, n_init: int) -> tuple[float, np.ndarray, np.ndarray]:
    """标准模糊 C 均值（Bezdek），多次随机初始化取目标函数最小者。"""
    n = x.shape[0]
    best: tuple[float, np.ndarray, np.ndarray] | None = None
    for k in range(n_init):
        rng = np.random.default_rng(seed + k)
        u = rng.random((n, c))
        u /= u.sum(axis=1, keepdims=True)
        dist = cdist(x, np.zeros((c, x.shape[1])))
        for _ in range(MAX_ITER):
            um = u**m
            centers = (um.T @ x) / um.sum(axis=0)[:, None]
            dist = np.fmax(cdist(x, centers), 1e-12)
            ratio = (dist[:, :, None] / dist[:, None, :]) ** (2.0 / (m - 1.0))
            u_new = 1.0 / ratio.sum(axis=2)
            diff = np.abs(u_new - u).max()
            u = u_new
            if diff < TOL:
                break
        j = float(((u**m) * dist**2).sum())
        if best is None or j < best[0]:
            best = (j, u, centers)
    assert best is not None
    return best


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clusters", type=int, default=N_CLUSTERS)
    ap.add_argument("--m", type=float, default=None)
    ap.add_argument("--out", type=str, default=None, help="输出文件名主干（不含扩展名）")
    args = ap.parse_args()

    df = pd.read_excel(DATA)
    gene_col = df.columns[0]
    samples = list(df.columns[1:])
    raw = df[samples].to_numpy(float)
    genes = df[gene_col].astype(str).to_numpy()

    z = standardise(raw)
    n_points, dim = z.size, z.shape[1]
    m = args.m if args.m is not None else mestimate(n_points, dim)
    c = args.clusters

    j, u, centers_z = fcm(z, c, m, SEED, N_INIT)
    hard = u.argmax(axis=1)
    mem_max = u.max(axis=1)

    # 簇编号按中心曲线「末值 − 首值」升序重排，读图时由下降→上升递进
    delta = centers_z[:, -1] - centers_z[:, 0]
    order = np.argsort(delta)
    remap = {old: new for new, old in enumerate(order)}
    hard = np.array([remap[h] for h in hard])
    u_sorted = u[:, order]
    centers_z = centers_z[order, :]

    plot_mat = raw if PLOT_SPACE == "raw" else z
    centers_plot = np.vstack([plot_mat[hard == k].mean(axis=0) for k in range(c)])

    # ---------------------------------------------------------------- 绘图
    ncol = min(5, c)
    nrow = int(np.ceil(c / ncol))
    fig_h = 2.85 * nrow if nrow > 1 else 3.65
    fig, axes = plt.subplots(nrow, ncol, figsize=(14.0, fig_h), squeeze=False,
                             sharex=True)
    xs = np.arange(dim)
    norm = Normalize(vmin=0, vmax=1)
    cmap = plt.get_cmap(CMAP)

    for k in range(c):
        ax = axes[k // ncol][k % ncol]
        idx = np.where(hard == k)[0]
        mem = u_sorted[idx, k]
        order_i = np.argsort(mem)  # membership 低的先画，高的压在上层
        idx, mem = idx[order_i], mem[order_i]
        for i, mv in zip(idx, mem, strict=True):
            ax.plot(xs, plot_mat[i], color=cmap(norm(mv)), linewidth=0.75, alpha=0.55, zorder=2)
        ax.plot(xs, centers_plot[k], color="#1A1A1A", linewidth=2.1, zorder=5,
                solid_capstyle="round",
                path_effects=[pe.withStroke(linewidth=3.4, foreground="white")])
        ax.set_title(f"Cluster {k + 1}  (n={len(idx)})", pad=5)
        ax.set_xticks(xs)
        ax.set_xticklabels(samples, rotation=45, ha="right")
        if nrow > 1 and k // ncol < nrow - 1:
            ax.tick_params(labelbottom=False)
        ax.grid(True, axis="y", color="#E8E8E8", linewidth=0.6, zorder=0)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.margins(x=0.04, y=0.10)

    for k in range(c, nrow * ncol):
        axes[k // ncol][k % ncol].axis("off")

    # 共享 y 轴标签与 x 轴标签
    fig.supxlabel("Developmental stage", fontsize=10.5, y=0.022 if nrow == 1 else 0.038, x=0.468)
    fig.supylabel("Expression level", fontsize=10.5, x=0.012)

    # 颜色条
    cax = fig.add_axes([0.918, 0.42, 0.011, 0.26])
    cb = fig.colorbar(ScalarMappable(norm=norm, cmap=cmap), cax=cax)
    cb.set_ticks([0, 0.25, 0.5, 0.75, 1.0])
    cb.ax.set_title("Membership\nvalue", fontsize=8.5, pad=6)
    cb.ax.tick_params(labelsize=7.5, width=0.6, length=2.5)
    cb.outline.set_linewidth(0.6)

    fig.subplots_adjust(left=0.052, right=0.885, top=0.930, bottom=0.255 if nrow == 1 else 0.165,
                        wspace=0.30, hspace=0.42)

    out_stem = Path(args.out) if args.out else OUT_STEM
    out_tab = out_stem.with_name(out_stem.name + "_聚类结果.xlsx")
    out_stem.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(f"{out_stem}.png", dpi=300)
    fig.savefig(f"{out_stem}.pdf")
    fig.savefig(f"{out_stem}.svg")
    fig.savefig(f"{out_stem}.tif", dpi=300, pil_kwargs={"compression": "tiff_lzw"})
    plt.close(fig)

    for suffix, kw in ((".png", {"dpi": (300, 300)}), (".tif", {"compression": "tiff_lzw", "dpi": (300, 300)})):
        with Image.open(f"{out_stem}{suffix}") as im:
            if im.mode != "RGB":
                im.convert("RGB").save(f"{out_stem}{suffix}", **kw)

    # ---------------------------------------------------------------- 结果表
    out = pd.DataFrame({gene_col: genes, "Cluster": hard + 1, "Max_membership": mem_max})
    for k in range(c):
        out[f"mem_C{k + 1}"] = u_sorted[:, k]
    cent_raw = pd.DataFrame(centers_plot, columns=samples)
    cent_raw.insert(0, "Cluster", np.arange(1, c + 1))
    cent_z = pd.DataFrame(centers_z, columns=samples)
    cent_z.insert(0, "Cluster", np.arange(1, c + 1))
    with pd.ExcelWriter(out_tab) as xw:
        out.to_excel(xw, sheet_name="基因归属", index=False)
        cent_raw.to_excel(xw, sheet_name="簇中心_原始值", index=False)
        cent_z.to_excel(xw, sheet_name="簇中心_标准化", index=False)
        pd.DataFrame(
            {
                "参数": ["样本数", "基因数", "时间点数", "簇数", "模糊系数 m", "目标函数 J", "随机种子"],
                "值": [len(genes), len(genes), dim, c, round(m, 4), round(j, 2), SEED],
            }
        ).to_excel(xw, sheet_name="参数", index=False)

    print(f"基因 {len(genes)} × 时间点 {dim}；m={m:.4f}；c={c}；J={j:.2f}")
    print("各簇成员数:", pd.Series(hard + 1).value_counts().sort_index().tolist())
    print("saved:", f"{out_stem}.[png|pdf|svg|tif]", out_tab, sep="\n  ")


if __name__ == "__main__":
    main()
