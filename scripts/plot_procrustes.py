# -*- coding: utf-8 -*-
"""普式分析（Procrustes analysis）配对连线图

数据一 / 数据二：行=物质，列=样本（两份列名必须一致）
数据三：样本 -> 分组（决定点的颜色）

流程：Bray-Curtis 距离 -> PCoA（取前两轴）-> 平移/缩放/旋转叠合 -> M2 与置换 P。
M2 = 1 - r^2（r 为叠合后的 Procrustes 相关系数），r 越接近 1、M2 越接近 0，两份数据越一致。
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from scipy.linalg import eigh

ROOT = Path(__file__).resolve().parents[1]
DATA1 = ROOT / "data" / "microbiome" / "普式分析.xlsx"
DATA2 = ROOT / "data" / "microbiome" / "普式分析1.xlsx"
GROUP = ROOT / "data" / "microbiome" / "普式分析 (2).xlsx"
if len(sys.argv) > 1:
    DATA1 = Path(sys.argv[1]) if Path(sys.argv[1]).is_absolute() else ROOT / sys.argv[1]
    DATA2 = Path(sys.argv[2]) if Path(sys.argv[2]).is_absolute() else ROOT / sys.argv[2]
    GROUP = Path(sys.argv[3]) if Path(sys.argv[3]).is_absolute() else ROOT / sys.argv[3]

OUT_DIR = ROOT / "output" / "普式分析"
NAME = "普式分析"
NPERM = 9999
SEED = 20261125
AXES = 2

C_ORANGE = "#FF9933"
C_RED = "#F63333"


def bray_curtis(X):
    X = np.asarray(X, float)
    n = X.shape[0]
    D = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            s = X[i] + X[j]
            d = np.abs(X[i] - X[j]).sum() / s.sum() if s.sum() > 0 else 0.0
            D[i, j] = D[j, i] = d
    return D


def pcoa(D):
    n = D.shape[0]
    J = np.eye(n) - np.ones((n, n)) / n
    G = -0.5 * J @ (D ** 2) @ J
    w, v = eigh(G)
    idx = np.argsort(w)[::-1]
    w, v = w[idx], v[:, idx]
    keep = w > 1e-9
    w, v = w[keep], v[:, keep]
    return v * np.sqrt(w), w


def procrustes(X, Y, scale=True):
    Xc = X - X.mean(0)
    Yc = Y - Y.mean(0)
    if scale:
        Yc = Yc * np.sqrt((Xc ** 2).sum() / (Yc ** 2).sum())
    U, S, Vt = np.linalg.svd(Yc.T @ Xc)
    R = U @ Vt
    Yrot = Yc @ R
    r = (Xc * Yrot).sum() / np.sqrt((Xc ** 2).sum() * (Yrot ** 2).sum())
    # 回归形式的叠合：把旋转后的构型再乘相关系数 r，剩下的 X - r*Yrot 就是残差，
    # 其平方和 / ||X||^2 正好等于 1 - r^2，也就是 M2。图上也按这个位置画。
    Yr = r * Yrot
    ss = ((Xc - Yr) ** 2).sum()
    return {"X": Xc, "Y": Yr, "Yrot": Yrot, "R": R, "ss": ss, "r": r, "m2": 1 - r ** 2}


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    d1 = pd.read_excel(DATA1, index_col=0)
    d2 = pd.read_excel(DATA2, index_col=0)
    grp = pd.read_excel(GROUP)
    grp.columns = [str(c).strip() for c in grp.columns]
    grp.iloc[:, 0] = grp.iloc[:, 0].astype(str).str.strip()
    grp.iloc[:, 1] = grp.iloc[:, 1].astype(str).str.strip()
    gmap = dict(zip(grp.iloc[:, 0], grp.iloc[:, 1]))

    common = [c for c in d1.columns if c in d2.columns]
    common = [c for c in common if c in gmap]
    assert len(common) >= 3, "两个数据集的样本名与分组表对不上"
    d1 = d1[common].apply(pd.to_numeric, errors="coerce")
    d2 = d2[common].apply(pd.to_numeric, errors="coerce")
    # 两份表的行索引名不同（Meta* / Prot*），必须按位置对齐而不是按索引对齐
    keep_rows = d1.notna().all(1).values & d2.notna().all(1).values
    d1, d2 = d1.loc[keep_rows], d2.loc[keep_rows]

    X = d1.T.values
    Y = d2.T.values
    c1, w1 = pcoa(bray_curtis(X))
    c2, w2 = pcoa(bray_curtis(Y))
    pct1 = w1 / w1.sum() * 100

    fit = procrustes(c1[:, :AXES], c2[:, :AXES])

    rng = np.random.default_rng(SEED)
    n = len(common)
    cnt = 0
    perm_m2 = []
    for _ in range(NPERM):
        idx = rng.permutation(n)
        m = procrustes(fit["X"], c2[idx][:, :AXES], scale=True)["m2"]
        perm_m2.append(m)
        if m <= fit["m2"]:
            cnt += 1
    pval = (cnt + 1) / (NPERM + 1)

    # ---------------- 画图 ----------------
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "DejaVu Sans"],
        "axes.unicode_minus": False,
    })

    fig, ax = plt.subplots(figsize=(7.9, 4.6))
    fig.subplots_adjust(left=0.105, right=0.775, top=0.915, bottom=0.125)

    Xc, Yr = fit["X"], fit["Y"]

    # 旋转后的坐标轴（type2 的坐标系叠合到 type1 后的方向）
    R = fit["R"]
    allx = np.concatenate([Xc[:, 0], Yr[:, 0]])
    ally = np.concatenate([Xc[:, 1], Yr[:, 1]])
    xpad = (allx.max() - allx.min()) * 0.06
    ypad = (ally.max() - ally.min()) * 0.06
    xlim = (allx.min() - xpad, allx.max() + xpad)
    ylim = (ally.min() - ypad, ally.max() + ypad)
    for k in (0, 1):
        d = R[:, k]
        t = 3.0 * max(xlim[1], ylim[1]) / max(abs(d[0]), 1e-9)
        ax.plot([-d[0] * t, d[0] * t], [-d[1] * t, d[1] * t],
                color="#CFCFCF", lw=0.9, zorder=0, solid_capstyle="butt")

    ax.axhline(0, color="#D6D6D6", lw=0.9, ls=(0, (6, 4)), zorder=0)
    ax.axvline(0, color="#D6D6D6", lw=0.9, ls=(0, (6, 4)), zorder=0)

    # 配对连线
    for i in range(n):
        ax.plot([Xc[i, 0], Yr[i, 0]], [Xc[i, 1], Yr[i, 1]],
                color="#1A1A1A", lw=0.9, zorder=2, solid_capstyle="round")

    groups = list(dict.fromkeys(gmap[c] for c in common))
    gcolor = {g: c for g, c in zip(groups, [C_ORANGE, C_RED, "#4C78A8", "#55A868"])}

    xs, ys = Xc, Yr
    for i, s in enumerate(common):
        col = gcolor[gmap[s]]
        ax.scatter(xs[i, 0], xs[i, 1], s=34, marker="o", color=col,
                   edgecolors="none", zorder=4)
        ax.scatter(ys[i, 0], ys[i, 1], s=40, marker="^", color=col,
                   edgecolors="none", zorder=4)
        # 标签挂在圆点（type1）旁边：它比三角更分散，不容易叠成一团
        left = xs[i, 0] < 0
        ax.annotate(s, (xs[i, 0], xs[i, 1]),
                    xytext=(-7, 4) if left else (6, -8),
                    textcoords="offset points", fontsize=5.6, color="#333333",
                    ha="right" if left else "left", zorder=5)

    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(True)
        ax.spines[side].set_linewidth(0.8)
        ax.spines[side].set_color("#333333")
    ax.tick_params(direction="out", length=3, width=0.8, labelsize=7.5, colors="#1A1A1A")

    ax.set_xlabel("PCo1(%.2f%%)" % pct1[0], fontsize=10.5, fontweight="bold", labelpad=6)
    ax.set_ylabel("PCo2(%.2f%%)" % pct1[1], fontsize=10.5, fontweight="bold", labelpad=6)

    ax.text(0.5, 1.035, "M2 = %.4f    P-value = %.4f" % (fit["m2"], pval),
            transform=ax.transAxes, ha="center", va="bottom",
            fontsize=9.5, fontweight="bold", color="#1A1A1A")

    # 两个图例：group 与 type
    ghandles = [Line2D([], [], marker="o", ls="none", markersize=5.2,
                       markerfacecolor=gcolor[g], markeredgecolor="none", label=g)
                for g in groups]
    leg1 = ax.legend(handles=ghandles, loc="center left", bbox_to_anchor=(1.015, 0.70),
                     frameon=False, fontsize=8, title="group", handletextpad=0.35,
                     borderaxespad=0, labelspacing=0.55, alignment="left")
    leg1.get_title().set_fontsize(8)
    ax.add_artist(leg1)

    thandles = [Line2D([], [], marker="o", ls="none", markersize=5.2,
                       markerfacecolor="#1A1A1A", markeredgecolor="none", label="type1"),
                Line2D([], [], marker="^", ls="none", markersize=5.6,
                       markerfacecolor="#1A1A1A", markeredgecolor="none", label="type2")]
    leg2 = ax.legend(handles=thandles, loc="center left", bbox_to_anchor=(1.015, 0.38),
                     frameon=False, fontsize=8, title="type", handletextpad=0.35,
                     borderaxespad=0, labelspacing=0.55, alignment="left")
    leg2.get_title().set_fontsize(8)

    for ext in ("png", "pdf", "svg", "tif"):
        fig.savefig(OUT_DIR / "{}.{}".format(NAME, ext), dpi=300, facecolor="white")
    plt.close(fig)

    from PIL import Image as _Img
    for e in ("png", "tif"):
        pth = OUT_DIR / "{}.{}".format(NAME, e)
        im = _Img.open(pth)
        if im.mode != "RGBA":
            im.close()
            continue
        bg = _Img.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[-1])
        im.close()
        tmp = pth.with_name(pth.stem + "_conv" + pth.suffix)
        bg.save(tmp, dpi=(300, 300), **({"compression": "tiff_lzw"} if e == "tif" else {}))
        bg.close()
        tmp.replace(pth)

    # ---------------- 结果表 ----------------
    rows = []
    for i, s in enumerate(common):
        rows.append({"样本": s, "分组": gmap[s],
                     "type1_PCo1": round(float(Xc[i, 0]), 4),
                     "type1_PCo2": round(float(Xc[i, 1]), 4),
                     "type2_PCo1": round(float(Yr[i, 0]), 4),
                     "type2_PCo2": round(float(Yr[i, 1]), 4),
                     "残差距离": round(float(np.hypot(*(Xc[i] - Yr[i]))), 4)})
    coords = pd.DataFrame(rows)
    with pd.ExcelWriter(OUT_DIR / "普式分析结果.xlsx") as w:
        coords.to_excel(w, sheet_name="逐样本坐标", index=False)
        pd.DataFrame({
            "指标": ["M2（1 - r²）", "Procrustes 相关系数 r", "置换 P", "置换次数",
                     "叠合残差平方和", "距离", "降维方式", "PCo1 解释度(%)",
                     "PCo2 解释度(%)", "样本数", "物质数", "旋转角(度)"],
            "值": [round(float(fit["m2"]), 4), round(float(fit["r"]), 4),
                   round(float(pval), 4), NPERM, round(float(fit["ss"]), 4),
                   "Bray-Curtis（原始计数）", "PCoA", round(float(pct1[0]), 2),
                   round(float(pct1[1]), 2), n, int(d1.shape[0]),
                   round(float(np.degrees(np.arctan2(R[1, 0], R[0, 0]))), 2)],
        }).to_excel(w, sheet_name="检验信息", index=False)
        pd.DataFrame({"置换M2": np.round(perm_m2, 6)}).to_excel(
            w, sheet_name="置换分布", index=False)

    print("样本", n, "物质", d1.shape[0])
    print("PCo1 %.2f%%  PCo2 %.2f%%" % (pct1[0], pct1[1]))
    print("M2=%.4f  r=%.4f  P=%.4f (%d/%d)  旋转角=%.2f"
          % (fit["m2"], fit["r"], pval, cnt, NPERM,
             np.degrees(np.arctan2(R[1, 0], R[0, 0]))))


if __name__ == "__main__":
    main()
