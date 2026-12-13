"""关联网络图 (cross-omics correlation network).

两组学物质两两相关 (pearson/spearman), 保留 |r| > 阈值且 p < alpha 的边,
以圆周布局绘制: 上半圆为组学 1, 下半圆为组学 2; 节点大小 ∝ degree,
边色表正负 (橘红 / 紫蓝), 边宽 ∝ |r|.

输出 data/关联网络图_output/: png(300dpi RGB) / pdf / svg / tiff(LZW) + 边表/节点表
"""
import os

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from scipy.stats import pearsonr, spearmanr

plt.rcParams.update({
    "font.family": ["Arial", "Microsoft YaHei"],
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
    "axes.unicode_minus": False,
})

X_FILE = "data/correlation_network/关联网络图1.xlsx"     # 数据一 (代谢物)
Y_FILE = "data/correlation_network/关联网络图2.xlsx"     # 数据二 (蛋白)
OUTDIR = "data/关联网络图_output"
STEM = "关联网络图"

METHOD = "pearson"
R_THR = 0.8
P_THR = 0.05

COL_X, EDGE_X = "#E8912A", "#C9741B"   # 组学 1 节点 (橙)
COL_Y, EDGE_Y = "#1F5C99", "#15406E"   # 组学 2 节点 (蓝)
COL_POS = "#E4635E"                    # 正相关
COL_NEG = "#6B6BC8"                    # 负相关
LW_MIN, LW_MAX = 0.7, 2.2
NODE_S0, NODE_S1 = 26.0, 21.0   # 节点面积 = S0 + S1 * degree
FS_NODE = 6.4


def load(path):
    df = pd.read_excel(path)
    ids = df.iloc[:, 0].astype(str).str.strip()
    mat = df.iloc[:, 1:].apply(pd.to_numeric, errors="coerce")
    mat.index = ids
    return mat


def build_edges(A, B, method, r_thr, p_thr):
    f = pearsonr if method == "pearson" else spearmanr
    rows = []
    for i, ra in A.iterrows():
        if ra.std() == 0:
            continue
        for j, rb in B.iterrows():
            if rb.std() == 0:
                continue
            r, p = f(ra.values, rb.values)
            if abs(r) > r_thr and p < p_thr:
                rows.append({"source": i, "target": j, "r": float(r), "p": float(p)})
    return pd.DataFrame(rows)


def layout(g_top, g_bot, sx=1.18, r=1.0):
    """上半圆放组学 2 (蛋白, 163° -> 17°), 下半圆放组学 1 (代谢, -17° -> -163°)，

    x 方向按 sx 拉伸成横向椭圆, 与卡片观感一致.
    """
    pos, ang = {}, {}
    for items, a0, a1 in ((g_top, 163, 17), (g_bot, -17, -163)):
        angles = np.linspace(a0, a1, len(items)) if len(items) > 1 else [(a0 + a1) / 2]
        for name, deg in zip(items, angles):
            pos[name] = (sx * r * np.cos(np.deg2rad(deg)), r * np.sin(np.deg2rad(deg)))
            ang[name] = deg
    return pos, ang


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    A, B = load(X_FILE), load(Y_FILE)
    samples = [c for c in A.columns if c in set(B.columns)]
    A, B = A[samples], B[samples]
    print(f"组学1 {A.shape[0]} x {len(samples)} 样本; 组学2 {B.shape[0]}")

    edges = build_edges(A, B, METHOD, R_THR, P_THR)
    if edges.empty:
        raise SystemExit("当前阈值下没有显著相关边, 请降低相关性阈值")
    deg = {}
    for row in edges.itertuples():
        deg[row.source] = deg.get(row.source, 0) + 1
        deg[row.target] = deg.get(row.target, 0) + 1

    g1 = sorted([n for n in A.index if n in deg], key=lambda s: (-deg[s], s))
    g2 = sorted([n for n in B.index if n in deg], key=lambda s: (-deg[s], s))
    pos, ang = layout(g2, g1)

    edges["source"] = edges["source"].astype(str)
    edges["target"] = edges["target"].astype(str)
    edges.to_csv(f"{OUTDIR}/{STEM}_边表.csv", index=False, encoding="utf-8-sig",
                 float_format="%.4g")
    pd.DataFrame([{"id": n, "omics": "omcs1" if n in A.index else "omcs2",
                   "degree": deg[n], "x": round(pos[n][0], 4), "y": round(pos[n][1], 4)}
                  for n in list(g1) + list(g2)]
                 ).to_csv(f"{OUTDIR}/{STEM}_节点表.csv", index=False, encoding="utf-8-sig")

    fig, ax = plt.subplots(figsize=(7.4, 5.2), facecolor="white")
    fig.subplots_adjust(left=0.015, right=0.795, bottom=0.02, top=0.98)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_xlim(-1.40, 1.40)
    ax.set_ylim(-1.10, 1.06)

    # 节点半径(数据坐标) = 散点面积换算的显示半径, 使边线正好止于节点边缘
    fig.canvas.draw()
    o = ax.transData.transform((0.0, 0.0))
    u1 = ax.transData.transform((1.0, 0.0))
    px_per_unit = float(np.hypot(*(u1 - o))) or 1.0

    def node_radius(d):
        area = NODE_S0 + NODE_S1 * d
        return np.sqrt(area / np.pi) * (fig.dpi / 72.0) / px_per_unit

    segs, cols, lws = [], [], []
    for row in edges.itertuples():
        p1, p2 = np.array(pos[row.source]), np.array(pos[row.target])
        u = (p2 - p1) / np.linalg.norm(p2 - p1)
        r1 = node_radius(deg[row.source]) * 0.98
        r2 = node_radius(deg[row.target]) * 0.98
        segs.append([p1 + u * r1, p2 - u * r2])
        cols.append(COL_POS if row.r > 0 else COL_NEG)
        lws.append(LW_MIN + (LW_MAX - LW_MIN) * (abs(row.r) - R_THR) / (1 - R_THR))
    ax.add_collection(LineCollection(segs, colors=cols, linewidths=lws, alpha=0.9,
                                     zorder=1, capstyle="round"))

    for n in list(g1) + list(g2):
        x, y = pos[n]
        is_x = n in A.index
        ax.scatter([x], [y], s=NODE_S0 + NODE_S1 * deg[n],
                   color=COL_X if is_x else COL_Y,
                   edgecolor=EDGE_X if is_x else EDGE_Y,
                   linewidth=0.8, zorder=3, alpha=0.98)
        # 标签沿节点所在角度外推固定距离, 避免长轴端标签飘得太远
        th = np.deg2rad(ang[n])
        lx = x + 0.062 * np.cos(th)
        ly = y + 0.052 * np.sin(th)
        ax.text(lx, ly, n, fontsize=FS_NODE, color="#333333",
                ha="left" if lx > 0.12 else "right" if lx < -0.12 else "center",
                va="bottom" if ly > 0.18 else "top" if ly < -0.18 else "center",
                zorder=5)

    h1 = [Line2D([0], [0], marker="o", linestyle="none", markersize=7.5,
                 markerfacecolor=COL_X, markeredgecolor=EDGE_X, markeredgewidth=0.7,
                 label="omcs1"),
          Line2D([0], [0], marker="o", linestyle="none", markersize=7.5,
                 markerfacecolor=COL_Y, markeredgecolor=EDGE_Y, markeredgewidth=0.7,
                 label="omcs2")]
    leg1 = ax.legend(handles=h1, title="Group", loc="upper left",
                     bbox_to_anchor=(1.01, 0.99), frameon=False, fontsize=7.4,
                     title_fontsize=8.0, handletextpad=0.35, borderpad=0.0,
                     labelspacing=0.45, alignment="left")
    leg1._legend_box.align = "left"
    ax.add_artist(leg1)

    h2 = [Line2D([0], [0], marker="o", linestyle="none",
                 markersize=np.sqrt(NODE_S0 + NODE_S1 * d) * 0.86,
                 markerfacecolor="#2B2B2B", markeredgecolor="none", label=str(d))
          for d in (1, 4, 7, 10)]
    leg2 = ax.legend(handles=h2, title="Degree", loc="upper left",
                     bbox_to_anchor=(1.01, 0.735), frameon=False, fontsize=7.4,
                     title_fontsize=8.0, handletextpad=0.9, borderpad=0.0,
                     labelspacing=0.85, alignment="left")
    leg2._legend_box.align = "left"
    ax.add_artist(leg2)

    h3 = [Line2D([0], [0], color=COL_POS, lw=1.6, label="Positive correlation"),
          Line2D([0], [0], color=COL_NEG, lw=1.6, label="Negative correlation")]
    ax.legend(handles=h3, title="Correlation", loc="upper left",
              bbox_to_anchor=(1.005, 0.40), frameon=False, fontsize=7.2,
              title_fontsize=8.0, handlelength=1.8, borderpad=0.0,
              labelspacing=0.55, alignment="left")._legend_box.align = "left"

    for ext, kw in (("png", dict(dpi=300)), ("pdf", {}), ("svg", {}),
                    ("tiff", dict(dpi=300, pil_kwargs={"compression": "tiff_lzw"}))):
        fig.savefig(f"{OUTDIR}/{STEM}.{ext}", facecolor="white", **kw)
    fig.savefig(f"{OUTDIR}/{STEM}_preview.png", dpi=130, facecolor="white")
    plt.close(fig)

    from PIL import Image
    for ext in ("png", "tiff"):
        path = f"{OUTDIR}/{STEM}.{ext}"
        im = Image.open(path)
        if im.mode != "RGB":
            kwargs = {"dpi": (300, 300)}
            if ext == "tiff":
                kwargs["compression"] = "tiff_lzw"
            im.convert("RGB").save(path, **kwargs)

    print(f"边 {len(edges)} 条 (正 {(edges.r>0).sum()} / 负 {(edges.r<0).sum()}), "
          f"节点 {len(deg)} 个 (omcs1 {len(g1)} / omcs2 {len(g2)})")
    print(f"|r| 范围 [{edges.r.abs().min():.3f}, {edges.r.abs().max():.3f}]; "
          f"最大度 {max(deg.values())} ({max(deg, key=deg.get)})")
    print(f"[ok] {OUTDIR}")


if __name__ == "__main__":
    main()
