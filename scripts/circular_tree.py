# -*- coding: utf-8 -*-
"""
环形进化树（基础版）—— 等价实现生信平台「微生物生信 > 环形进化树」
输入：带 bootstrap 的 Newick；输出：叶对齐的环形树，根的两个子分支分别着色。
"""
from __future__ import annotations
from pathlib import Path
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).parent))
from phylo_tree import NewickParser, iter_nodes, tree_height

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.facecolor"] = "white"
plt.rcParams["text.color"] = "#1F2D3A"
plt.rcParams["savefig.dpi"] = 300
plt.rcParams["savefig.bbox"] = "tight"

OUT = Path(r"D:\kunai\data\环形进化树_16S_output")
NW = Path(__file__).resolve().parents[1] / "data/microbiome/环形进化树_16S_fixed.nwk"

C1 = "#7FB3D5"   # 分支 1（浅蓝）
C2 = "#8FCB6B"   # 分支 2（浅绿）
INK = "#2F3B47"


def polar(r, t):
    return r * np.cos(t), r * np.sin(t)


def arc(ax, r, t0, t1, color, lw, n=80, z=2):
    t = np.linspace(t0, t1, n)
    ax.plot(r * np.cos(t), r * np.sin(t), color=color, lw=lw,
            solid_capstyle="round", zorder=z)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    nw = NW.read_text(encoding="utf-8").strip()
    root = NewickParser(nw).parse()
    nodes = list(iter_nodes(root))
    leaves = [n for n in nodes if not n.children]
    n = len(leaves)
    H = tree_height(root)

    # 层级
    def set_level(node, lv, clade):
        node.level = lv
        node.clade = clade
        for i, c in enumerate(node.children):
            set_level(c, lv + 1, clade if clade is not None else i)
    set_level(root, 0, None)
    max_lv = max(x.level for x in nodes)

    # 叶角度（12 点起顺时针）
    for i, lf in enumerate(leaves):
        lf.theta = np.pi / 2 - 2 * np.pi * (i + 0.5) / n

    def set_theta(node):
        for c in node.children:
            set_theta(c)
        if node.children:
            node.theta = float(np.mean([c.theta for c in node.children]))
    set_theta(root)

    # 半径：cladogram（叶统一 r=1）
    for x in nodes:
        x.r = 1.0 if not x.children else 0.09 + 0.86 * (x.level / max_lv)

    # 支持度统计
    boot = [int(x.name) for x in nodes if x.children and x.name.isdigit()]
    weak = [b for b in boot if b < 70]

    def short(name: str) -> str:
        parts = name.replace("_", " ").split()
        if len(parts) >= 2:
            return f"{parts[0][0]}. " + " ".join(parts[1:])
        return name

    for mode in ("cladogram",):  # phylogram 在本数据上会被超长枝压扁，不再输出
        if mode == "phylogram":
            for x in nodes:
                x.r = 0.06 + 0.90 * (x.depth / H) if x.depth else 0.06

        fig, ax = plt.subplots(figsize=(11.2, 11.2))
        ax.set_aspect("equal")
        ax.axis("off")

        # 枝
        for node in nodes:
            if not node.children:
                continue
            col = C1 if node.clade == 0 else C2
            thetas = [c.theta for c in node.children]
            arc(ax, node.r, min(thetas), max(thetas), col, 1.5 if mode == "cladogram" else 1.4)
            for c in node.children:
                p = polar(node.r, c.theta)
                q = polar(c.r, c.theta)
                ax.plot([p[0], q[0]], [p[1], q[1]], color=col, lw=1.5 if mode == "cladogram" else 1.4,
                        solid_capstyle="round", zorder=3)
                ax.plot(q[0], q[1], "o", ms=2.6, mfc="white",
                        mec=col if c.children else INK, mew=0.9, zorder=4)

        # 叶标签
        for lf in leaves:
            ang = np.degrees(lf.theta) % 360
            x, y = polar(lf.r + 0.012, lf.theta)
            if 90 < ang < 270:          # 左半：文字翻转，向右延伸
                rot, ha = ang - 180, "right"
            else:                        # 右半：正常向外
                rot, ha = ang, "left"
            label = short(lf.name)
            ax.text(x, y, label, rotation=rot, rotation_mode="anchor", ha=ha, va="center",
                    fontsize=6.2, color="#2F3B47", style="italic")

        lim = 1.40
        ax.set_xlim(-lim, lim)
        ax.set_ylim(-lim, lim)
        title = ("环形进化树（cladogram，叶对齐）" if mode == "cladogram"
                 else "环形进化树（phylogram，半径 = 枝长）")
        ax.set_title(title, fontsize=15, fontweight="bold", pad=6)
        ax.text(0, -lim * 1.03, f"{n} 条序列 · 根的两个主分支分别着色（蓝 / 绿）",
                ha="center", va="top", fontsize=9.5, color="#6A7A88")

        fname = "fig1_circular_tree.png" if mode == "cladogram" else "fig2_circular_tree_phylogram.png"
        fig.savefig(OUT / fname)
        plt.close(fig)
        print("saved", fname)

    # 统计导出
    import pandas as pd
    groups = {"分支1（蓝）": sum(1 for lf in leaves if lf.clade == 0),
              "分支2（绿）": sum(1 for lf in leaves if lf.clade == 1)}
    stats = pd.DataFrame({
        "指标": ["序列数", "内部分支数", "带 bootstrap 的节点数", "bootstrap < 70 的节点数",
                 "bootstrap < 50 的节点数", "最大枝长", "平均枝长", "零枝长叶数",
                 "分支1 叶数（蓝）", "分支2 叶数（绿）"],
        "数值": [n, sum(1 for x in nodes if x.children), len(boot),
                 len([b for b in boot if b < 70]), len([b for b in boot if b < 50]),
                 round(max(lf.length for lf in leaves), 5),
                 round(float(np.mean([lf.length for lf in leaves])), 5),
                 sum(1 for lf in leaves if lf.length == 0),
                 groups["分支1（蓝）"], groups["分支2（绿）"]],
    })
    stats.to_csv(OUT / "tree_summary.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame({"tip": [lf.name for lf in leaves],
                  "clade": [lf.clade for lf in leaves],
                  "terminal_length": [lf.length for lf in leaves]}).to_csv(
        OUT / "tips.csv", index=False, encoding="utf-8-sig")
    print(stats.to_string(index=False))
    print("bootstrap 分布:", sorted(boot))
    print("输出:", OUT)


if __name__ == "__main__":
    main()
