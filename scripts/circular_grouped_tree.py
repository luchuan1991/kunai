# -*- coding: utf-8 -*-
"""
环形分组进化树（circular grouped tree）—— 等价实现生信平台「微生物生信 > 环形分组进化树」

两个输入（与平台一致）：
  1) Newick 树文件
  2) 分组表（label / group 两列），用于外圈色带与图例

绘制逻辑：
  · 叶节点沿圆周等角分布，从 12 点方向顺时针
  · 内部节点角度取其子节点的角度均值，半径按层级（cladogram）或累积枝长（phylogram）
  · 外圈弧形色带按连续同组的叶段绘制，组名标注在色带外侧
"""
from __future__ import annotations
from pathlib import Path
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

sys.path.insert(0, str(Path(__file__).parent))
from phylo_tree import NewickParser, annotate, iter_nodes, tree_height

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.facecolor"] = "white"
plt.rcParams["text.color"] = "#1F2D3A"
plt.rcParams["savefig.dpi"] = 300
plt.rcParams["savefig.bbox"] = "tight"

INK = "#2F3B47"
PALETTE = ["#7B6AA8", "#6C7BA8", "#2F7FA8", "#2E9E7E",
           "#8FBF5A", "#B6C94A", "#E0A64B", "#D97B4F",
           "#C75B6A", "#8E6BA8"]


def polar(r, theta):
    return r * np.cos(theta), r * np.sin(theta)


def arc(ax, r, t0, t1, *, color, lw, n=60, zorder=2, alpha=1.0):
    t = np.linspace(t0, t1, n)
    ax.plot(r * np.cos(t), r * np.sin(t), color=color, lw=lw,
            solid_capstyle="round", zorder=zorder, alpha=alpha)


def build_circular(root, mode: str = "cladogram"):
    """为每个节点计算 (theta, r)。返回 (root, leaves, max_r)。"""
    annotate(root)                      # 计算 depth 与 is_leaf
    leaves = [n for n in iter_nodes(root) if n.is_leaf]
    n = len(leaves)
    # 叶角度：12 点方向起，顺时针
    for i, lf in enumerate(leaves):
        lf.theta = np.pi / 2 - 2 * np.pi * (i + 0.5) / n

    H = tree_height(root)

    # 层级
    def set_level(node, lv):
        node.level = lv
        for c in node.children:
            set_level(c, lv + 1)
    set_level(root, 0)
    max_lv = max(x.level for x in iter_nodes(root))

    def set_theta(node):
        for c in node.children:
            set_theta(c)
        if node.children:
            node.theta = float(np.mean([c.theta for c in node.children]))
    set_theta(root)

    # 半径
    for x in iter_nodes(root):
        if mode == "phylogram":
            x.r = 0.08 + 0.92 * (x.depth / H)
        else:
            x.r = 0.07 + 0.86 * (x.level / max_lv) if not x.is_leaf else 1.0
    return root, leaves


def draw(ax, root, leaves, groups, *, mode="cladogram", lw=1.15,
         tip_fs=10, group_fs=12.5, group_colors=None):
    max_r = 1.0
    # 枝
    for node in iter_nodes(root):
        if not node.children:
            continue
        thetas = [c.theta for c in node.children]
        arc(ax, node.r, min(thetas), max(thetas), color=INK, lw=lw)
        for c in node.children:
            p = polar(node.r, c.theta)
            q = polar(c.r, c.theta)
            ax.plot([p[0], q[0]], [p[1], q[1]], color=INK, lw=lw,
                    solid_capstyle="round", zorder=3)

    # 叶标签
    for lf in leaves:
        ang = np.degrees(lf.theta) % 360
        x, y = polar(lf.r + 0.022, lf.theta)
        rot = ang - 90 if ang <= 180 else ang + 90
        ha = "left" if ang <= 180 else "right"
        ax.text(x, y, lf.name, rotation=rot, rotation_mode="anchor",
                ha=ha, va="center", fontsize=tip_fs, color="#33404C")

    # 分组色带
    r_in, r_out = 1.105, 1.165
    order = [lf.name for lf in leaves]
    segs = []
    cur, start = None, 0
    for i, name in enumerate(order):
        g = groups.get(name, "")
        if i == 0:
            cur, start = g, 0
        elif g != cur:
            segs.append((cur, start, i - 1))
            cur, start = g, i
    segs.append((cur, start, len(order) - 1))

    used = []
    for g, i0, i1 in segs:
        if not g:
            continue
        color = (group_colors or {}).get(g)
        if color is None:
            color = PALETTE[len(used) % len(PALETTE)]
        used.append(g)
        t0 = leaves[i0].theta + np.pi / len(order) * 1.02
        t1 = leaves[i1].theta - np.pi / len(order) * 1.02
        if t1 > t0:
            t0, t1 = t1, t0
        seg_r = float(np.mean([leaves[i].r for i in range(i0, i1 + 1)])) + 0.125
        arc(ax, seg_r, t0, t1, color=color, lw=13, zorder=1, alpha=0.95)
        # 组名
        tm = (t0 + t1) / 2
        x, y = polar(1.33, tm)
        ax.text(x, y, g, ha="center", va="center", fontsize=group_fs,
                fontweight="bold", color=color, zorder=6,
                bbox=dict(boxstyle="round,pad=0.16", fc="white", ec="none", alpha=0.85))
    return used


def main():
    OUT = Path(r"D:\kunai\data\环形进化树_output")
    OUT.mkdir(parents=True, exist_ok=True)

    newick = ("(((((((A:4,B:4):6,C:5):8,D:6):3,E:21):10,((F:4,G:12):14,H:8):13):13,"
              "((I:5,J:2):30,(K:11,L:11):2):17):4,M:56);")
    groups = {"A": "Clade 1", "B": "Clade 1", "C": "Clade 1", "D": "Clade 1", "E": "Clade 1",
              "F": "Clade 2", "G": "Clade 2", "H": "Clade 2",
              "I": "Clade 3", "J": "Clade 3", "K": "Clade 3", "L": "Clade 3",
              "M": "Outgroup"}
    gcolors = {"Clade 1": "#4C4E8A", "Clade 2": "#2E9E7E",
               "Clade 3": "#E0A64B", "Outgroup": "#C75B6A"}

    (OUT / "tree_newick.txt").write_text(newick, encoding="utf-8")
    (OUT / "group_table.tsv").write_text(
        "label\tgroup\n" + "\n".join(f"{k}\t{v}" for k, v in groups.items()), encoding="utf-8")

    for mode, fname, title in [
        ("cladogram", "fig1_circular_cladogram.png", "环形分组进化树（cladogram，叶对齐）"),
        ("phylogram", "fig2_circular_phylogram.png", "环形分组进化树（phylogram，半径=枝长）"),
    ]:
        root = NewickParser(newick).parse()
        root, leaves = build_circular(root, mode=mode)
        fig, ax = plt.subplots(figsize=(8.6, 8.6))
        ax.set_aspect("equal")
        ax.axis("off")
        draw(ax, root, leaves, groups, mode=mode, group_colors=gcolors)
        lim = 1.56
        ax.set_xlim(-lim, lim)
        ax.set_ylim(-lim, lim)
        ax.set_title(title, fontsize=15, fontweight="bold", pad=6)
        ax.text(0, -lim * 1.03,
                "13 tips · 4 groups · branch lengths from input Newick",
                ha="center", va="top", fontsize=9, color="#6A7A88")
        fig.savefig(OUT / fname)
        plt.close(fig)
        print("saved", fname)

    # 分组表校验
    _chk = NewickParser(newick).parse()
    annotate(_chk)
    tip_names = {x.name for x in iter_nodes(_chk) if x.is_leaf}
    missing_in_table = tip_names - set(groups)
    extra_in_table = set(groups) - tip_names
    print(f"\n分组覆盖检查: 叶 {len(tip_names)} 个 | 无分组叶: {sorted(missing_in_table) or '无'}"
          f" | 表中多余: {sorted(extra_in_table) or '无'}")
    print("输出目录:", OUT)


if __name__ == "__main__":
    main()
