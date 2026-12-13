"""相关性饼图 (correlation pie network).

节点为饼图: 扇区 = A/B/C 三组的平均相对丰度占比, 半径 = 物质整体含量 (面积映射).
边: Pearson 相关系数 |r| > 阈值且 p < alpha, 橘色正相关 / 绿色负相关, 线宽 ∝ |r|.

数据: data/correlation_network/相关性饼图.xlsx (第一列物质 ID, 其余列为样本), data/correlation_network/相关性饼图 (1).xlsx (样本分组)
"""
import itertools
import os

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Patch, Wedge
from matplotlib.lines import Line2D
from matplotlib.collections import LineCollection
from scipy.stats import pearsonr, spearmanr

plt.rcParams.update({
    "font.family": "Arial",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})

XLSX = "data/correlation_network/相关性饼图.xlsx"
GROUP_XLSX = "data/correlation_network/相关性饼图 (1).xlsx"
OUTDIR = "data/相关性饼图_output"
STEM = "相关性饼图"

METHOD = "pearson"      # pearson | spearman
R_THR = 0.8             # 相关性阈值
P_THR = 0.05            # p 值阈值

GROUP_COLORS = {"A": "#1F77B4", "B": "#F07C22", "C": "#2E9B57"}
COL_POS = "#F08A2E"     # 正相关: 橘
COL_NEG = "#3E9B62"     # 负相关: 绿
R_MIN, R_MAX = 0.068, 0.132   # 节点半径区间 (数据坐标)
LW_MIN, LW_MAX = 0.45, 3.0


def load():
    df = pd.read_excel(XLSX)
    grp = pd.read_excel(GROUP_XLSX)
    mat = df.set_index(df.columns[0])
    mat.index.name = "Taxonomy"
    g = dict(zip(grp.iloc[:, 0].astype(str), grp.iloc[:, 1].astype(str)))
    mat = mat[[c for c in mat.columns if str(c) in g]]
    groups = [g[str(c)] for c in mat.columns]
    order = list(dict.fromkeys(groups))
    return mat, groups, order


def correlation(mat):
    names = list(mat.index)
    X = mat.values.astype(float)
    keep = X.sum(axis=1) > 0
    names = [n for n, k in zip(names, keep) if k]
    X = X[keep]
    f = pearsonr if METHOD == "pearson" else spearmanr
    rows = []
    for i, j in itertools.combinations(range(len(names)), 2):
        if X[i].std() == 0 or X[j].std() == 0:
            continue
        r, p = f(X[i], X[j])
        if abs(r) > R_THR and p < P_THR:
            rows.append({"node1": names[i], "node2": names[j],
                         "r": float(r), "p": float(p)})
    return pd.DataFrame(rows)


def draw_pie(ax, cx, cy, r, fracs, colors):
    start = 90.0
    for frac, col in zip(fracs, colors):
        if frac <= 0:
            continue
        t1 = start - 360.0 * frac
        # 扇区之间不描白边 (三色本身可区分), 否则极窄扇区会变成一条白线
        ax.add_patch(Wedge((cx, cy), r, t1, start, facecolor=col,
                           edgecolor=col, linewidth=0.3, zorder=3,
                           joinstyle="round"))
        start = t1
        ax.add_patch(Circle((cx, cy), r, facecolor="none", edgecolor="white",
                           linewidth=0.9, zorder=4))


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    mat, groups, order = load()
    edges = correlation(mat)

    nodes = list(mat.index)
    # 圆周布局, 从正上方顺时针
    n = len(nodes)
    R = 1.0
    ang = {name: np.deg2rad(90 - 360 * i / n) for i, name in enumerate(nodes)}
    pos = {k: (R * np.cos(a), R * np.sin(a)) for k, a in ang.items()}

    # 含量 -> 半径 (面积正比, 压缩到固定区间以便小丰度可见)
    content = mat.sum(axis=1)
    cs = np.sqrt(content.values)
    rad = R_MIN + (R_MAX - R_MIN) * (cs - cs.min()) / (cs.max() - cs.min() + 1e-12)
    radius = dict(zip(nodes, rad))

    # 饼图组成 = 各分组的平均相对丰度
    comp = {}
    for name in nodes:
        vals = [mat.loc[name, [c for c, gg in zip(mat.columns, groups) if gg == k]].mean()
                for k in order]
        vals = np.array(vals, dtype=float)
        comp[name] = vals / vals.sum() if vals.sum() > 0 else np.zeros_like(vals)

    fig, ax = plt.subplots(figsize=(8.9, 8.5))
    fig.subplots_adjust(left=0.01, right=0.99, top=0.985, bottom=0.015)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_xlim(-1.98, 1.98)
    ax.set_ylim(-1.92, 1.80)

    # 边 (先画, 位于饼图下层), 线段在节点边缘处截断
    segs, cols, lws = [], [], []
    for e in edges.itertuples():
        p1, p2 = np.array(pos[e.node1]), np.array(pos[e.node2])
        d = p2 - p1
        L = np.linalg.norm(d)
        u = d / L
        a = p1 + u * (radius[e.node1] * 0.96)
        b = p2 - u * (radius[e.node2] * 0.96)
        segs.append([a, b])
        cols.append(COL_POS if e.r > 0 else COL_NEG)
        lws.append(LW_MIN + (LW_MAX - LW_MIN) * (abs(e.r) - R_THR) / (1 - R_THR))
    ax.add_collection(LineCollection(segs, colors=cols, linewidths=lws,
                                     zorder=1, alpha=0.9, capstyle="round"))

    # 节点饼图
    gcolors = [GROUP_COLORS[k] for k in order]
    for name in nodes:
        cx, cy = pos[name]
        draw_pie(ax, cx, cy, radius[name], comp[name], gcolors)
        # 标签: 沿半径方向外展
        a = ang[name]
        lx, ly = (R + radius[name] + 0.045) * np.cos(a), (R + radius[name] + 0.045) * np.sin(a)
        deg = np.rad2deg(a)
        deg = deg - 360 if deg > 180 else deg
        if -90 < deg < 90:
            rot, ha = deg, "left"
        else:
            rot, ha = deg + 180, "right"
        ax.text(lx, ly, name, fontsize=7.2, style="italic", color="#222222",
                rotation=rot, rotation_mode="anchor", ha=ha, va="center", zorder=5)

    # 图例 1: 分组
    h1 = [Patch(facecolor=GROUP_COLORS[k], edgecolor="white", label=k) for k in order]
    leg1 = ax.legend(handles=h1, title="group", loc="upper left",
                     bbox_to_anchor=(0.005, 0.995), frameon=False, fontsize=7.6,
                     title_fontsize=8.0, handlelength=1.0, handleheight=1.0,
                     borderpad=0.2, labelspacing=0.45, alignment="left")
    leg1._legend_box.align = "left"
    ax.add_artist(leg1)

    # 图例 2: 边
    h2 = [Line2D([0], [0], color=COL_POS, lw=2.2, label="Positive"),
          Line2D([0], [0], color=COL_NEG, lw=2.2, label="Negative")]
    leg2 = ax.legend(handles=h2, title=f"r ({METHOD})", loc="lower left",
                     bbox_to_anchor=(0.005, 0.005), frameon=False, fontsize=7.6,
                     title_fontsize=8.0, handlelength=2.2, borderpad=0.2,
                     labelspacing=0.45, alignment="left")
    leg2._legend_box.align = "left"
    ax.add_artist(leg2)

    # 图例 3: 线宽
    h3 = [Line2D([0], [0], color="#9A9A9A", lw=LW_MIN + (LW_MAX - LW_MIN) * (v - R_THR) / (1 - R_THR),
                 label=f"{v:.1f}") for v in (0.8, 0.9, 1.0)]
    leg3 = ax.legend(handles=h3, title="|r|", loc="lower right",
                     bbox_to_anchor=(0.995, 0.005), frameon=False, fontsize=7.6,
                     title_fontsize=8.0, handlelength=2.2, borderpad=0.2,
                     labelspacing=0.75, alignment="left")
    leg3._legend_box.align = "left"

    fig.savefig(f"{OUTDIR}/{STEM}.png", dpi=300, facecolor="white",
                bbox_inches="tight", pad_inches=0.08)
    fig.savefig(f"{OUTDIR}/{STEM}.pdf", facecolor="white",
                bbox_inches="tight", pad_inches=0.08)
    fig.savefig(f"{OUTDIR}/{STEM}.svg", facecolor="white",
                bbox_inches="tight", pad_inches=0.08)
    fig.savefig(f"{OUTDIR}/{STEM}.tiff", dpi=300, facecolor="white",
                bbox_inches="tight", pad_inches=0.08,
                pil_kwargs={"compression": "tiff_lzw"})
    fig.savefig(f"{OUTDIR}/{STEM}_preview.png", dpi=110, facecolor="white",
                bbox_inches="tight", pad_inches=0.08)
    plt.close(fig)

    # 统一转 RGB: 投稿要求无 alpha 通道
    from PIL import Image
    for ext in ("png", "tiff"):
        path = f"{OUTDIR}/{STEM}.{ext}"
        im = Image.open(path)
        if im.mode != "RGB":
            kwargs = {"dpi": (300, 300)}
            if ext == "tiff":
                kwargs["compression"] = "tiff_lzw"
            im.convert("RGB").save(path, **kwargs)

    # 核对表
    edges_out = edges.copy()
    edges_out["node1"] = edges_out["node1"].astype(str)
    edges_out["node2"] = edges_out["node2"].astype(str)
    edges_out.to_csv(f"{OUTDIR}/相关性边列表.csv", index=False, encoding="utf-8-sig")

    summary = pd.DataFrame({
        "Taxonomy": nodes,
        "content": content.values.round(4),
        "radius": [round(float(radius[x]), 4) for x in nodes],
        **{f"frac_{k}": [round(float(comp[x][i]), 4) for x in nodes] for i, k in enumerate(order)},
        "degree": [int(((edges.node1 == x) | (edges.node2 == x)).sum()) for x in nodes],
    })
    summary.to_csv(f"{OUTDIR}/节点属性汇总.csv", index=False, encoding="utf-8-sig")

    print(f"nodes={n}  edges={len(edges)}  pos={(edges.r>0).sum()}  neg={(edges.r<0).sum()}")
    print(edges.to_string(index=False))
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
