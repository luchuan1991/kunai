# -*- coding: utf-8 -*-
"""关联和弦图：两组矩阵交叉相关，取 p<阈值 中 |r| 前 N 的对，画成弦图。

数据一 / 数据二：物质 × 样本（样本列名与顺序需一致）
节点颜色 = 来源矩阵，弦颜色 = 相关方向（红正 / 绿负），弦宽 ∝ |r|，
节点弧长 ∝ 该节点所有显著相关的 |r| 之和。

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF + topN 关联表 + 完整相关表
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.patches import Wedge, Rectangle
from matplotlib.lines import Line2D

D1 = Path(__file__).resolve().parents[1] / "data/correlation_network/关联和弦图.xlsx"    # 数据一（代谢物 Meta）
D2 = Path(__file__).resolve().parents[1] / "data/correlation_network/关联和弦图1.xlsx"   # 数据二（蛋白 Prot）
OUT = Path("D:/kunai/output/关联和弦图")
STEM = "关联和弦图"

P_THR = 0.05
TOPN = 20
METHOD = "pearson"

C_V1 = "#1B9EB5"
C_V2 = "#5FBF6A"
C_POS = "#E8543F"
C_NEG = "#8CD08C"
R_IN, R_OUT = 0.88, 0.945
GAP_DEG = 1.6         # 节点间空隙
GROUP_GAP_DEG = 7.0   # 两组之间的空隙


def load():
    d1 = pd.read_excel(D1)
    d2 = pd.read_excel(D2)
    d1 = d1.set_index(d1.columns[0])
    d2 = d2.set_index(d2.columns[0])
    d1.index = d1.index.astype(str)
    d2.index = d2.index.astype(str)
    assert list(d1.columns) == list(d2.columns), "两个矩阵样本列不一致"
    return d1, d2


def cross_corr(d1, d2, method="pearson"):
    A, B = d1.to_numpy(float), d2.to_numpy(float)
    if method == "spearman":
        from scipy.stats import rankdata
        A = np.apply_along_axis(rankdata, 1, A)
        B = np.apply_along_axis(rankdata, 1, B)
    R = np.corrcoef(np.vstack([A, B]))[:A.shape[0], A.shape[0]:]
    n = A.shape[1]
    from scipy import stats
    with np.errstate(divide="ignore", invalid="ignore"):
        t = R * np.sqrt(n - 2) / np.sqrt(1 - R**2)
    P = 2 * stats.t.sf(np.abs(t), n - 2)
    return R, P, n


def select(R, P, d1, d2, p_thr=P_THR, topn=TOPN):
    rec = []
    for i, g1 in enumerate(d1.index):
        for j, g2 in enumerate(d2.index):
            if P[i, j] < p_thr:
                rec.append((g1, g2, R[i, j], P[i, j]))
    df = pd.DataFrame(rec, columns=["var1", "var2", "r", "p"])
    df["absr"] = df["r"].abs()
    df = df.sort_values("absr", ascending=False).head(topn).reset_index(drop=True)
    # BH（在全矩阵范围内）
    flat = P.ravel()
    m = len(flat)
    o = np.argsort(flat)
    q = np.empty(m)
    q[o] = np.minimum.accumulate((flat[o] * m / np.arange(1, m + 1))[::-1])[::-1]
    q = np.clip(q, 0, 1).reshape(P.shape)
    df["q_BH"] = [q[list(d1.index).index(a), list(d2.index).index(b)] for a, b in zip(df.var1, df.var2)]
    return df


def arc(t0, t1, r, n=36):
    th = np.linspace(t0, t1, max(n, 3))
    return np.column_stack([r * np.cos(th), r * np.sin(th)])


def bez(p0, a0, a1, p1, r_mid=0.52, n=60):
    """从 (r,θ0) 弯到 (r,θ1) 的三次贝塞尔，控制点收向圆心。"""
    c0 = np.array([r_mid * np.cos(a0), r_mid * np.sin(a0)])
    c1 = np.array([r_mid * np.cos(a1), r_mid * np.sin(a1)])
    t = np.linspace(0, 1, n)[:, None]
    return ((1 - t) ** 3) * p0 + 3 * ((1 - t) ** 2) * t * c0 + 3 * (1 - t) * t**2 * c1 + t**3 * p1


def draw(df, d1, d2):
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 8,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })
    # 节点与权重
    w = {}
    for _, r in df.iterrows():
        w[r["var1"]] = w.get(r["var1"], 0) + abs(r["r"])
        w[r["var2"]] = w.get(r["var2"], 0) + abs(r["r"])
    v1 = [g for g in d1.index if g in w]
    v2 = [g for g in d2.index if g in w]
    nodes = v1 + v2
    total = sum(w.values())

    fig = plt.figure(figsize=(6.9, 5.3))
    ax = fig.add_axes([0.018, 0.085, 0.635, 0.83])
    ax.set_aspect("equal")
    ax.axis("off")

    gap = np.deg2rad(GAP_DEG)
    ggap = np.deg2rad(GROUP_GAP_DEG)
    avail = 2 * np.pi - gap * len(nodes) - 2 * ggap
    span = {k: w[k] / total * avail for k in nodes}

    # 从正上方顺时针；var1 占右半圈，var2 占左半圈
    ang, cur = {}, np.pi / 2
    for i, k in enumerate(v1):
        ang[k] = (cur, cur - span[k])
        cur -= span[k] + gap
    cur -= ggap
    for k in v2:
        ang[k] = (cur, cur - span[k])
        cur -= span[k] + gap

    # 节点环
    for k in nodes:
        a0, a1 = ang[k]
        ax.add_patch(Wedge((0, 0), R_OUT, np.degrees(a1), np.degrees(a0),
                           width=R_OUT - R_IN,
                           facecolor=C_V1 if k in v1 else C_V2, edgecolor="none"))

    # 每个节点的弦起点
    ptr = {k: ang[k][0] for k in nodes}
    for _, r in df.iterrows():
        a, b, rv = r["var1"], r["var2"], r["r"]
        wgt = abs(rv)
        s1 = wgt / w[a] * (ang[a][0] - ang[a][1])
        s2 = wgt / w[b] * (ang[b][0] - ang[b][1])
        p1a, p1b = ptr[a], ptr[a] - s1
        p2a, p2b = ptr[b], ptr[b] - s2
        ptr[a] -= s1
        ptr[b] -= s2
        poly = np.vstack([
            arc(p1a, p1b, R_IN, 24),
            bez(np.array([R_IN * np.cos(p1b), R_IN * np.sin(p1b)]), p1b, p2a,
                np.array([R_IN * np.cos(p2a), R_IN * np.sin(p2a)]))[1:],
            arc(p2a, p2b, R_IN, 24),
            bez(np.array([R_IN * np.cos(p2b), R_IN * np.sin(p2b)]), p2b, p1a,
                np.array([R_IN * np.cos(p1a), R_IN * np.sin(p1a)]))[1:],
        ])
        ax.fill(poly[:, 0], poly[:, 1], color=C_POS if rv > 0 else C_NEG,
                alpha=0.74, linewidth=0.35, edgecolor="white", zorder=1)

    # 标签
    for k in nodes:
        a0, a1 = ang[k]
        mid = (a0 + a1) / 2
        x, y = np.cos(mid) * (R_OUT + 0.045), np.sin(mid) * (R_OUT + 0.045)
        rot = np.degrees(mid)
        if np.cos(mid) < -1e-9:
            rot += 180
            ha = "right"
        else:
            ha = "left"
        ax.text(x, y, k, rotation=rot, rotation_mode="anchor", ha=ha, va="center",
                fontsize=6.2, color="#222222", zorder=5)

    ax.set_xlim(-1.32, 1.32)
    ax.set_ylim(-1.32, 1.32)

    # 图例（统一用 0–1 数据坐标，避免 transAxes 与 imshow 的 extent 冲突）
    axl = fig.add_axes([0.665, 0.10, 0.31, 0.80])
    axl.set_xlim(0, 1); axl.set_ylim(0, 1); axl.axis("off")

    axl.text(0.0, 0.97, "Groups", fontsize=8.6, fontweight="bold", va="top")
    for i, (lab, col) in enumerate((("var1  metabolite", C_V1), ("var2  protein", C_V2))):
        axl.add_patch(Rectangle((0.0, 0.855 - i * 0.075), 0.075, 0.048,
                                facecolor=col, edgecolor="none"))
        axl.text(0.105, 0.879 - i * 0.075, lab, fontsize=7.8, va="center")

    axl.text(0.0, 0.66, "Links", fontsize=8.6, fontweight="bold", va="top")

    cax = fig.add_axes([0.672, 0.28, 0.032, 0.27])
    sm = mpl.cm.ScalarMappable(
        norm=mpl.colors.Normalize(-1, 1),
        cmap=mpl.colors.LinearSegmentedColormap.from_list("rg", [C_NEG, "#FFFFFF", C_POS]))
    cb = fig.colorbar(sm, cax=cax, ticks=[-1, 0, 1])
    cb.outline.set_linewidth(0.5)
    cb.ax.tick_params(labelsize=7.2, length=2, width=0.5)
    cb.set_label("Correlation", fontsize=7.6, labelpad=5)

    axl.text(0.0, 0.20, f"{METHOD} correlation\np < {P_THR}, top {TOPN} by |r|",
             fontsize=7.2, va="top", color="#444444", linespacing=1.7)
    return fig


def save(fig, out, stem):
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
    d1, d2 = load()
    R, P, n = cross_corr(d1, d2, METHOD)
    df = select(R, P, d1, d2)
    fig = draw(df, d1, d2)
    save(fig, OUT, STEM)
    plt.close(fig)

    df.assign(**{"direction": np.where(df.r > 0, "positive", "negative")})[
        ["var1", "var2", "r", "absr", "p", "q_BH", "direction"]].to_csv(
        OUT / f"{STEM}_top{TOPN}关联表.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(R, index=d1.index, columns=d2.index).to_csv(
        OUT / f"{STEM}_相关矩阵.csv", encoding="utf-8-sig")
    pd.DataFrame(P, index=d1.index, columns=d2.index).to_csv(
        OUT / f"{STEM}_p值矩阵.csv", encoding="utf-8-sig")

    print(f"{d1.shape[0]} × {d2.shape[0]} = {d1.shape[0]*d2.shape[0]} 对 | 样本 {n}")
    print(f"p<{P_THR}: {int((P<P_THR).sum())} 对 | top{TOPN} 的 |r| 范围 "
          f"{df.absr.min():.3f}–{df.absr.max():.3f}")
    print(f"正 {int((df.r>0).sum())} / 负 {int((df.r<0).sum())} | 节点 "
          f"{df.var1.nunique()}+{df.var2.nunique()} = {df.var1.nunique()+df.var2.nunique()}")
    print(f"top{TOPN} 中 BH q<0.05 的: {int((df.q_BH<0.05).sum())} 条")
    print(df[["var1", "var2", "r", "p", "q_BH"]].round(4).to_string(index=False))
    print("saved ->", OUT)


if __name__ == "__main__":
    main()
