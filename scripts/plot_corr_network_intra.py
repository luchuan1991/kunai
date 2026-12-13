"""相关性网络图 (intra-omics correlation network, 环形布局).

单一矩阵内物质两两相关 (pearson/spearman), 保留 |r| > 阈值且 p < alpha 的边,
节点按圆周均匀排布; 点大小 ∝ degree, 线色表正负 (橘 / 绿), 线宽 ∝ |r|.

输出 data/相关性网络图_output/: png(300dpi RGB) / pdf / svg / tiff(LZW) + 边表/节点表
"""
import itertools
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

XLSX = "data/correlation_network/相关性网络图.xlsx"
OUTDIR = "data/相关性网络图_output"
STEM = "相关性网络图"

METHOD = "pearson"
R_THR = 0.8
P_THR = 0.05

NODE_COLOR, NODE_EDGE = "#E8912A", "#B86A12"
COL_POS, COL_NEG = "#E8745B", "#5FA97B"     # 正相关橘 / 负相关绿
LW_MIN, LW_MAX = 0.4, 1.4
NODE_S0, NODE_S1 = 30.0, 48.0
FS_NODE = 5.0


def load(path):
    df = pd.read_excel(path)
    ids = df.iloc[:, 0].astype(str).str.strip()
    mat = df.iloc[:, 1:].apply(pd.to_numeric, errors="coerce")
    mat.index = ids
    keep = np.isfinite(mat.values).any(axis=1) & (np.nansum(np.abs(mat.values), axis=1) > 0)
    return mat[keep]


def build_edges(mat, method, r_thr, p_thr):
    f = pearsonr if method == "pearson" else spearmanr
    names = list(mat.index)
    rows = []
    for i, j in itertools.combinations(range(len(names)), 2):
        a, b = mat.iloc[i].values, mat.iloc[j].values
        if np.std(a) == 0 or np.std(b) == 0:
            continue
        r, p = f(a, b)
        if abs(r) > r_thr and p < p_thr:
            rows.append({"source": names[i], "target": names[j],
                         "r": float(r), "p": float(p)})
    return pd.DataFrame(rows)


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    mat = load(XLSX)
    edges = build_edges(mat, METHOD, R_THR, P_THR)
    if edges.empty:
        raise SystemExit("当前阈值下没有显著相关边, 请降低相关性阈值")

    deg = {}
    for row in edges.itertuples():
        deg[row.source] = deg.get(row.source, 0) + 1
        deg[row.target] = deg.get(row.target, 0) + 1
    nodes = sorted(deg)          # 按 ID 顺序环绕, 与卡片一致
    n = len(nodes)

    # 圆周布局: 正上方起顺时针
    pos, ang = {}, {}
    for k, name in enumerate(nodes):
        a = 90 - 360 * k / n
        pos[name] = (np.cos(np.deg2rad(a)), np.sin(np.deg2rad(a)))
        ang[name] = a

    fig, ax = plt.subplots(figsize=(8.0, 7.0), facecolor="white")
    fig.subplots_adjust(left=0.015, right=0.80, bottom=0.02, top=0.98)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_xlim(-1.34, 1.34)
    ax.set_ylim(-1.28, 1.20)

    # 节点半径(数据坐标), 供边线截断
    fig.canvas.draw()
    o = ax.transData.transform((0.0, 0.0))
    u1 = ax.transData.transform((1.0, 0.0))
    px_per_unit = float(np.hypot(*(u1 - o))) or 1.0

    def node_radius(d):
        return np.sqrt((NODE_S0 + NODE_S1 * d) / np.pi) * (fig.dpi / 72.0) / px_per_unit

    segs, cols, lws = [], [], []
    for row in edges.itertuples():
        p1, p2 = np.array(pos[row.source]), np.array(pos[row.target])
        u = (p2 - p1) / np.linalg.norm(p2 - p1)
        segs.append([p1 + u * node_radius(deg[row.source]) * 0.96,
                     p2 - u * node_radius(deg[row.target]) * 0.96])
        cols.append(COL_POS if row.r > 0 else COL_NEG)
        lws.append(LW_MIN + (LW_MAX - LW_MIN) * (abs(row.r) - R_THR) / (1 - R_THR))
    ax.add_collection(LineCollection(segs, colors=cols, linewidths=lws, alpha=0.68,
                                     zorder=1, capstyle="round"))

    for name in nodes:
        x, y = pos[name]
        ax.scatter([x], [y], s=NODE_S0 + NODE_S1 * deg[name], color=NODE_COLOR,
                   edgecolor=NODE_EDGE, linewidth=0.7, zorder=3)
        a = np.deg2rad(ang[name])
        lx, ly = 1.115 * np.cos(a), 1.115 * np.sin(a)
        degd = ang[name] - 360 if ang[name] > 180 else ang[name]
        if -90 < degd < 90:
            rot, ha = degd, "left"
        else:
            rot, ha = degd + 180, "right"
        ax.text(lx, ly, name, fontsize=FS_NODE, color="#333333", rotation=rot,
                rotation_mode="anchor", ha=ha, va="center", zorder=5)

    # 图例 1: |r| 线宽
    lv = [round(float(edges.r.abs().min()), 3), round(float(edges.r.abs().max()), 3)]
    h1 = [Line2D([0], [0], color="#B0B0B0",
                 lw=LW_MIN + (LW_MAX - LW_MIN) * (abs(v) - R_THR) / (1 - R_THR),
                 label=f"{v:.3f}") for v in lv]
    leg1 = ax.legend(handles=h1, title="|r|", loc="upper left", bbox_to_anchor=(1.02, 0.94),
                     frameon=False, fontsize=7.0, title_fontsize=7.8, handlelength=2.0,
                     borderpad=0.0, labelspacing=0.55, alignment="left")
    leg1._legend_box.align = "left"
    ax.add_artist(leg1)

    # 图例 2: 相关方向
    h2 = [Line2D([0], [0], color=COL_POS, lw=1.6, label="正相关"),
          Line2D([0], [0], color=COL_NEG, lw=1.6, label="负相关")]
    leg2 = ax.legend(handles=h2, title="Correlation", loc="upper left",
                     bbox_to_anchor=(1.02, 0.76), frameon=False, fontsize=7.0,
                     title_fontsize=7.8, handlelength=2.0, borderpad=0.0,
                     labelspacing=0.55, alignment="left")
    leg2._legend_box.align = "left"
    ax.add_artist(leg2)

    # 图例 3: degree
    dmax = max(deg.values())
    ds = sorted(set([1, max(2, round(dmax * 0.35)), max(3, round(dmax * 0.7)), dmax]))
    h3 = [Line2D([0], [0], marker="o", linestyle="none",
                 markersize=np.sqrt(NODE_S0 + NODE_S1 * d) * 0.86,
                 markerfacecolor=NODE_COLOR, markeredgecolor=NODE_EDGE,
                 markeredgewidth=0.6, label=str(d)) for d in ds]
    leg3 = ax.legend(handles=h3, title="Degree", loc="upper left",
                     bbox_to_anchor=(1.02, 0.55), frameon=False, fontsize=7.0,
                     title_fontsize=7.8, handletextpad=0.9, borderpad=0.0,
                     labelspacing=0.95, alignment="left")
    leg3._legend_box.align = "left"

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

    pd.DataFrame(edges).to_csv(f"{OUTDIR}/{STEM}_边表.csv", index=False,
                               encoding="utf-8-sig", float_format="%.4g")
    pd.DataFrame([{"id": k, "degree": deg[k], "x": round(pos[k][0], 4),
                   "y": round(pos[k][1], 4)} for k in nodes]
                 ).to_csv(f"{OUTDIR}/{STEM}_节点表.csv", index=False, encoding="utf-8-sig")

    print(f"物质 {len(mat)} 个; 显著边 {len(edges)} 条 (正 {(edges.r>0).sum()} / "
          f"负 {(edges.r<0).sum()}); 入图节点 {n} 个; 最大度 {dmax}")
    print(f"|r| [{edges.r.abs().min():.3f}, {edges.r.abs().max():.3f}]")
    print(f"[ok] {OUTDIR}")


if __name__ == "__main__":
    main()
