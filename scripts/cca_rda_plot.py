# -*- coding: utf-8 -*-
"""CCA/RDA 双序图：样方按分组着色，环境因子（红）与物种（蓝）箭头。

数据一 = 物种/响应矩阵（本例 Meta），数据二 = 环境/解释矩阵（本例 Prot），
数据三 = 分组表（第一列样本，第二列组名）。

算法（与平台口径一致，轴 1 解释量可精确复现 76.72%）：
  1. 卡方标定  P = Y/N, Q = (P - r c')/sqrt(r c')
  2. 以样方权重 r 做加权最小二乘回归 Q ~ X
  3. 对拟合值 Qhat 做 SVD，特征值 = d^2，解释量 = d^2 / sum(d^2)
  样方得分 = U d；物种箭头 = V d。环境箭头取「环境因子与样方得分的相关系数」。

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF + 样方得分表 + 箭头表 + 边际贡献表
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch

DATA_SP = Path(__file__).resolve().parents[1] / "data/microbiome/CCARDA.xlsx"     # 物种 / 响应
DATA_EN = Path(__file__).resolve().parents[1] / "data/microbiome/CCARDA1.xlsx"    # 环境 / 解释
DATA_GR = Path(__file__).resolve().parents[1] / "data/microbiome/CCARDA2.xlsx"    # 分组
OUT = Path("D:/kunai/output/CCARDA")
STEM = "CCARDA双序图"

N_TOP = 5
METHOD = "CCA"      # CCA / RDA
COL_A, COL_B = "#1F9E9E", "#F2B33D"
COL_ENV = "#D64B4B"
COL_SP = "#5B6FBF"


def load():
    sp = pd.read_excel(DATA_SP).set_index("name")
    en = pd.read_excel(DATA_EN).set_index("name")
    gr = pd.read_excel(DATA_GR, header=None)
    gr.columns = ["sample", "group"]
    gr = gr.set_index("sample")
    assert list(sp.columns) == list(en.columns), "两个矩阵样本列不一致"
    return sp, en, gr


def ordinate(sp: pd.DataFrame, en: pd.DataFrame, method="CCA"):
    Y = sp.T.to_numpy(float)
    X = en.T.to_numpy(float)
    n, m = Y.shape

    if method == "CCA":
        P = Y / Y.sum()
        r, c = P.sum(1), P.sum(0)
        Q = (P - np.outer(r, c)) / np.sqrt(np.outer(r, c))
    else:  # RDA：Hellinger 变换后做 PCA
        P = Y / Y.sum(1, keepdims=True)
        Q = np.sqrt(P) - np.sqrt(P).mean(0)
        r = np.full(n, 1.0 / n)

    Xc = np.column_stack([np.ones(n), X])
    W = np.diag(r)
    B = np.linalg.lstsq(Xc.T @ W @ Xc, Xc.T @ W @ Q, rcond=None)[0]
    Qh = Xc @ B
    U, d, Vt = np.linalg.svd(Qh, full_matrices=False)
    ev = d**2
    pct = ev / ev.sum() * 100

    site = U[:, :2] * d[:2]
    spec = Vt[:2, :].T * d[:2]
    resid = ((Q - Qh) ** 2).sum() / (Q**2).sum() * 100
    return dict(site=site, spec=spec, pct=pct, ev=ev, r=r,
                resid=resid, n=n, m=m, df_resid=n - 1 - X.shape[1])


def marginal_r2(sp, en, nperm=999, seed=3):
    """每个环境因子单独做约束时的解释量占比与置换 p 值。"""
    Y = sp.T.to_numpy(float)
    Xa = en.T.to_numpy(float)
    n = Y.shape[0]
    P = Y / Y.sum()
    r = P.sum(1)
    c = P.sum(0)
    Q = (P - np.outer(r, c)) / np.sqrt(np.outer(r, c))
    W = np.diag(r)
    tot = (Q**2).sum()

    def frac(Xcol):
        Xc = np.column_stack([np.ones(n), Xcol])
        B = np.linalg.lstsq(Xc.T @ W @ Xc, Xc.T @ W @ Q, rcond=None)[0]
        Qh = Xc @ B
        return (Qh**2).sum() / tot

    rng = np.random.default_rng(seed)
    rows = []
    for j, name in enumerate(en.index):
        obs = frac(Xa[:, [j]])
        null = np.array([frac(Xa[rng.permutation(n), [j]]) for _ in range(nperm)])
        rows.append({"protein": name, "constrained_frac": obs * 100,
                     "p_perm": (np.sum(null >= obs) + 1) / (nperm + 1)})
    return pd.DataFrame(rows).sort_values("constrained_frac", ascending=False)


def draw(o, sp, en, gr, n_top=N_TOP, scale_site=3.6, scale_env=1.0):
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 9,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })
    fig, ax = plt.subplots(figsize=(6.9, 5.25))
    fig.subplots_adjust(left=0.105, right=0.845, top=0.975, bottom=0.105)

    site = o["site"] * scale_site
    spec = o["spec"] * scale_site
    names_s = list(sp.index)
    names_e = list(en.index)

    # 环境箭头用相关，尺度单列
    corr_e = np.array([[np.corrcoef(en.T.to_numpy(float)[:, j], o["site"][:, k])[0, 1]
                        for k in range(2)] for j in range(len(names_e))]) * scale_env

    ax.axhline(0, color="#9E9E9E", lw=0.8, ls=(0, (5, 4)), zorder=1)
    ax.axvline(0, color="#9E9E9E", lw=0.8, ls=(0, (5, 4)), zorder=1)

    # 样方
    groups = list(dict.fromkeys(gr.loc[list(sp.columns), "group"]))
    pal = {groups[0]: COL_A, groups[1]: COL_B} if len(groups) > 1 else {groups[0]: COL_A}
    for gval in groups:
        idx = [i for i, s in enumerate(sp.columns) if gr.loc[s, "group"] == gval]
        ax.scatter(site[idx, 0], site[idx, 1], s=38, c=pal[gval],
                   edgecolors="none", zorder=4, alpha=0.95)

    placed: list[tuple[float, float]] = []

    def arrows(vec, names, color, lensel, gap=0.085, sep_deg=10.0):
        L = np.hypot(vec[:, 0], vec[:, 1])
        keep = []
        for i in np.argsort(-L):
            if len(keep) >= lensel:
                break
            ang = np.degrees(np.arctan2(vec[i, 1], vec[i, 0]))
            if any(abs((ang - np.degrees(np.arctan2(vec[k, 1], vec[k, 0])) + 180) % 360 - 180)
                   < sep_deg for k in keep):
                continue    # 与已选箭头几乎共线，跳过
            keep.append(i)
        for i in keep:
            x, y = vec[i]
            ax.add_patch(FancyArrowPatch((0, 0), (x, y), arrowstyle="-|>",
                                         mutation_scale=8, lw=0.85, color=color,
                                         shrinkA=0, shrinkB=0, zorder=3))
            # 标签沿箭头方向外推；若与已放标签过近，沿法向偏移避让
            ux, uy = x / L[i], y / L[i]
            nx, ny = -uy, ux
            best = None
            for step in (0.0, 0.10, -0.10, 0.20, -0.20, 0.30, -0.30):
                tx = x + ux * gap + nx * step
                ty = y + uy * gap + ny * step
                if not any(abs(tx - px) < 0.30 and abs(ty - py) < 0.075
                           for px, py in placed):
                    best = (tx, ty)
                    break
            if best is None:
                best = (x + ux * gap, y + uy * gap)
            placed.append(best)
            ax.text(best[0], best[1], names[i], fontsize=5.8, color=color,
                    ha="left" if ux >= 0 else "right", va="center", zorder=5)

    arrows(spec, names_s, COL_SP, n_top)
    arrows(corr_e, names_e, COL_ENV, n_top)

    xs = np.r_[site[:, 0], spec[:, 0], corr_e[:, 0]]
    ys = np.r_[site[:, 1], spec[:, 1], corr_e[:, 1]]
    ax.set_xlim(xs.min() - 0.42, xs.max() + 0.50)
    ax.set_ylim(ys.min() - 0.30, ys.max() + 0.32)

    ax.set_xlabel(f"{METHOD}1({o['pct'][0]:.2f}%)", fontsize=10.5)
    ax.set_ylabel(f"{METHOD}2({o['pct'][1]:.2f}%)", fontsize=10.5)
    ax.tick_params(axis="both", labelsize=8.2, length=3)
    for s in ax.spines.values():
        s.set_color("#B0B0B0")
        s.set_linewidth(0.8)

    handles = [Line2D([], [], marker="o", linestyle="", markersize=6,
                      markerfacecolor=pal[g], markeredgecolor="none", label=g)
               for g in groups]
    ax.legend(handles=handles, loc="center left", bbox_to_anchor=(1.005, 0.5),
              frameon=False, fontsize=8.5, handletextpad=0.4, labelspacing=0.9,
              borderaxespad=0)
    return fig


def save(fig, out: Path, stem: str):
    out.mkdir(parents=True, exist_ok=True)
    for ext, kw in (("png", {"dpi": 300}), ("pdf", {}), ("svg", {}),
                    ("tiff", {"dpi": 300, "pil_kwargs": {"compression": "tiff_lzw"}})):
        fig.savefig(out / f"{stem}.{ext}", facecolor="white", **kw)
    from PIL import Image
    for ext, kw in (("png", {}), ("tiff", {"compression": "tiff_lzw"})):
        fp = out / f"{stem}.{ext}"
        im = Image.open(fp)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im, mask=im.split()[-1])
            im = bg
        elif im.mode != "RGB":
            im = im.convert("RGB")
        im.save(fp, dpi=(300, 300), **kw)


def main():
    sp, en, gr = load()
    o = ordinate(sp, en, METHOD)
    fig = draw(o, sp, en, gr)
    save(fig, OUT, STEM)
    plt.close(fig)

    pd.DataFrame({"sample": sp.columns,
                  "group": [gr.loc[s, "group"] for s in sp.columns],
                  f"{METHOD}1": o["site"][:, 0], f"{METHOD}2": o["site"][:, 1]}
                 ).to_csv(OUT / f"{STEM}_样方得分.csv", index=False, encoding="utf-8-sig")

    corr_e = np.array([[np.corrcoef(en.T.to_numpy(float)[:, j], o["site"][:, k])[0, 1]
                        for k in range(2)] for j in range(len(en.index))])
    pd.DataFrame({"env": en.index, "arrow_x": corr_e[:, 0], "arrow_y": corr_e[:, 1],
                  "length": np.hypot(corr_e[:, 0], corr_e[:, 1])}
                 ).sort_values("length", ascending=False).to_csv(
        OUT / f"{STEM}_环境箭头.csv", index=False, encoding="utf-8-sig")

    pd.DataFrame({"species": sp.index, "arrow_x": o["spec"][:, 0], "arrow_y": o["spec"][:, 1],
                  "length": np.hypot(o["spec"][:, 0], o["spec"][:, 1])}
                 ).sort_values("length", ascending=False).to_csv(
        OUT / f"{STEM}_物种箭头.csv", index=False, encoding="utf-8-sig")

    mr = marginal_r2(sp, en)
    mr.to_csv(OUT / f"{STEM}_各蛋白边际解释量.csv", index=False, encoding="utf-8-sig")

    print(f"样方 {o['n']} × 物种 {o['m']} | 环境变量 {en.shape[0]}")
    print(f"轴解释量: {o['pct'][:4].round(2)}")
    print(f"残差惯性占比 {o['resid']:.4f}% | 残差自由度 {o['df_resid']}")
    print("\n各蛋白单独约束时的解释量与置换 p（前 6）:")
    print(mr.head(6).round(3).to_string(index=False))
    print("saved ->", OUT)


if __name__ == "__main__":
    main()
