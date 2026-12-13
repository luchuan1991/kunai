# -*- coding: utf-8 -*-
"""关键词共现网络图：节点=关键词，边=共现次数。

输入支持两种格式：
  长数据：fromNode | toNode | count
  宽数据：第一列节点名，其余为邻接矩阵（0 表示无共现）
反向重复的边（A→B 与 B→A）按无向边合并，count 相加。

节点颜色按 Louvain 社区划分（输入无分组列时）；节点大小 ∝ 加权度；边宽 ∝ 共现次数。

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF + 节点表 + 边表
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import networkx as nx
import matplotlib as mpl
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch

LONG = Path(__file__).resolve().parents[1] / "data/correlation_network/关键词共现图.xlsx"
WIDE = Path(__file__).resolve().parents[1] / "data/correlation_network/关键词共现图1.xlsx"
OUT = Path("D:/kunai/output/关键词共现图")
STEM = "关键词共现图"

MODE = "long"          # long / wide
SEED = 2026
PALETTE = ["#1F6FB2", "#F08A24", "#3FAE49", "#B45BA6", "#E0C33C",
           "#5BBEC9", "#8C6D4F", "#D9607A"]


def load_long() -> nx.Graph:
    e = pd.read_excel(LONG)
    e.columns = [str(c).strip() for c in e.columns]
    G = nx.Graph()
    for a, b, c in zip(e.iloc[:, 0], e.iloc[:, 1], e.iloc[:, 2]):
        u, v = sorted((str(a).strip(), str(b).strip()))
        if G.has_edge(u, v):
            G[u][v]["weight"] += float(c)
        else:
            G.add_edge(u, v, weight=float(c))
    return G


def load_wide() -> nx.Graph:
    d = pd.read_excel(WIDE)
    d = d.set_index(d.columns[0])
    d.index = d.index.astype(str)
    d.columns = [str(c) for c in d.columns]
    G = nx.Graph()
    for i, a in enumerate(d.index):
        for b in d.columns[i + 1:]:
            w = float(d.loc[a, b]) if a in d.index else 0.0
            if w > 0:
                u, v = sorted((a, b))
                G.add_edge(u, v, weight=w)
    return G


def order_key(n: str):
    import re
    m = re.search(r"(\d+)", n)
    return (0, int(m.group(1))) if m else (1, n)


def spine_order(G):
    """先找图的主链（最长最短路），再把每个节点的挂叶紧挨在其后，得到圆周顺序。

    这样链上的相邻节点在圆周上也相邻，所有边都成为短弦。
    """
    # 双扫法求直径路径
    u = next(iter(G))
    d = nx.single_source_shortest_path_length(G, u)
    a = max(d, key=d.get)
    d = nx.single_source_shortest_path_length(G, a)
    b = max(d, key=d.get)
    spine = nx.shortest_path(G, a, b)

    leaves = {n: [] for n in G}
    for n in G:
        if n in spine:
            continue
        nbr = [x for x in G.neighbors(n) if x in spine]
        att = nbr[0] if nbr else max(G.neighbors(n), key=lambda x: G.degree(x))
        leaves.setdefault(att, []).append(n)

    order = []
    for n in spine:
        order.append(n)
        order += sorted(leaves.get(n, []), key=order_key)
    rest = [n for n in G if n not in order]
    order += sorted(rest, key=order_key)
    return order


def layout_circular(G, comms, gap_deg=1.8, group_gap_deg=3.2):
    """沿主链顺序排在圆周上；社区之间留缝，边自然成为短弦。"""
    order = spine_order(G)
    gid = {n: i for i, s in enumerate(comms) for n in s}
    n = len(order)
    gap = np.deg2rad(gap_deg)
    ggap = np.deg2rad(group_gap_deg)
    avail = 2 * np.pi - gap * n - ggap * (len(comms) - 1)
    step = avail / n
    pos, ang = {}, {}
    cur = np.pi / 2
    for i, node in enumerate(order):
        ang[node] = cur
        pos[node] = (np.cos(cur), np.sin(cur))
        cur -= step + gap
        if i + 1 < n and gid.get(node) != gid.get(order[i + 1]):
            cur -= ggap
    return pos, ang


def draw(G: nx.Graph):
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 8,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })
    comms = nx.community.louvain_communities(G, seed=7, weight="weight")
    # 社区按成员的编号中位数排序，使圆周顺序与原图的链条顺序一致（避免长弦横穿圆心）
    comms = sorted(comms, key=lambda c: np.median([order_key(n)[1] for n in c]))
    cmap = {}
    for i, s in enumerate(comms):
        for n in s:
            cmap[n] = PALETTE[i % len(PALETTE)]

    pos, ang = layout_circular(G, comms)
    spine = set(spine_order(G)[:0])  # 占位，下面按度判断
    wdeg = dict(G.degree(weight="weight"))
    wmin, wmax = min(wdeg.values()), max(wdeg.values())
    size = {n: 42 + 150 * (wdeg[n] - wmin) / max(wmax - wmin, 1e-9) for n in G}

    fig = plt.figure(figsize=(7.4, 6.6))
    ax = fig.add_axes([0.03, 0.02, 0.72, 0.96])
    ax.set_aspect("equal"); ax.axis("off")

    ew = [G[u][v]["weight"] for u, v in G.edges()]
    e0, e1 = min(ew), max(ew)
    for (u, v) in G.edges():
        col = cmap[u] if cmap[u] == cmap[v] else "#B0B0B0"
        lw = 0.65 + 1.55 * (G[u][v]["weight"] - e0) / max(e1 - e0, 1e-9)
        ax.add_patch(FancyArrowPatch(pos[u], pos[v], arrowstyle="-",
                                     connectionstyle="arc3,rad=0.10",
                                     lw=lw, color=col, alpha=0.78,
                                     shrinkA=4.0, shrinkB=4.0, zorder=1))

    for n in G:
        ax.scatter(pos[n][0], pos[n][1], s=size[n], c=cmap[n],
                   edgecolors="white", linewidths=0.75, zorder=3)

    # 径向标签（左半侧翻转 180°，保证自下而上阅读）
    for n in G:
        a = ang[n]
        x, y = np.cos(a) * 1.075, np.sin(a) * 1.075
        rot = np.degrees(a)
        if np.cos(a) < -1e-9:
            rot += 180
            ha = "right"
        else:
            ha = "left"
        ax.text(x, y, n, rotation=rot, rotation_mode="anchor", ha=ha, va="center",
                fontsize=5.6, color="#2A2A2A", zorder=5)

    ax.set_xlim(-1.26, 1.26); ax.set_ylim(-1.26, 1.26)

    handles = [Line2D([], [], marker="o", linestyle="", markersize=7,
                      markerfacecolor=PALETTE[i % len(PALETTE)],
                      markeredgecolor="none", label=f"Group{chr(65+i)} (n={len(comms[i])})")
               for i in range(len(comms))]
    ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.995, 0.99),
              frameon=False, fontsize=7.8, title="Communities", title_fontsize=8.2,
              handletextpad=0.4, labelspacing=0.75, borderaxespad=0)
    ax.text(0.995, 0.02, f"{G.number_of_nodes()} keywords\n{G.number_of_edges()} links\n"
            f"layout: circular\norder: community",
            transform=ax.transAxes, fontsize=7.0, color="#555555",
            ha="right", va="bottom", linespacing=1.7)
    return fig, comms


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
    G = load_long() if MODE == "long" else load_wide()
    fig, comms = draw(G)
    save(fig, OUT, STEM)
    plt.close(fig)

    spine = set(spine_order(G)[:0])  # 占位，下面按度判断
    wdeg = dict(G.degree(weight="weight"))
    pd.DataFrame({"node": list(G.nodes()),
                  "degree": [G.degree(n) for n in G],
                  "weighted_degree": [wdeg[n] for n in G],
                  "community": [next((f"Group{chr(65+i)}" for i, s in enumerate(comms) if n in s), "?")
                                for n in G]}).sort_values("weighted_degree", ascending=False
                                                          ).to_csv(OUT / f"{STEM}_节点表.csv",
                                                                   index=False, encoding="utf-8-sig")
    pd.DataFrame([{"from": u, "to": v, "count": G[u][v]["weight"]} for u, v in G.edges()]).to_csv(
        OUT / f"{STEM}_边表.csv", index=False, encoding="utf-8-sig")

    print(f"节点 {G.number_of_nodes()} | 边 {G.number_of_edges()}（无向合并后）"
          f"| 密度 {nx.density(G):.3f} | 连通分量 {nx.number_connected_components(G)}")
    print(f"社区 {len(comms)} 个，模度 {nx.community.modularity(G, comms, weight='weight'):.3f}，"
          f"规模 {[len(s) for s in comms]}")
    print("度最高的 5 个：" + ", ".join(f"{n}({wdeg[n]:.0f})"
                                       for n, _ in sorted(wdeg.items(), key=lambda t: -t[1])[:5]))
    print("saved ->", OUT)


if __name__ == "__main__":
    main()
