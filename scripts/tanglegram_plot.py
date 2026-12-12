# -*- coding: utf-8 -*-
"""配对连线进化树绘图：左 Newick 树 + 右 UPGMA 树 + 中间同菌株连线"""
from pathlib import Path
import sys
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from scipy.cluster.hierarchy import leaves_list

sys.path.insert(0, str(Path(__file__).parent))
from phylo_tree import NewickParser, iter_nodes

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.facecolor"] = "white"
plt.rcParams["axes.facecolor"] = "white"
plt.rcParams["text.color"] = "#1F2D3A"
plt.rcParams["savefig.dpi"] = 300
plt.rcParams["savefig.bbox"] = "tight"

OUT = Path(r"D:\kunai\data\配对连线进化树_output")
INK = "#3C4A57"
PALETTE = {
    "Flavobacteriia": "#6B6B6B",
    "Alphaproteobacteria": "#E8853A",
    "Gammaproteobacteria": "#B9C94A",
    "Actinomycetia": "#2E9E9E",
    "Bacilli": "#6A5AA8",
}

nw = (OUT / "tree_newick.txt").read_text(encoding="utf-8")
root = NewickParser(nw).parse()
nodes = list(iter_nodes(root))
leaves = [n for n in nodes if not n.children]
for n in leaves:
    n.name = n.name.strip()
left_order = [n.name for n in leaves]

pair = pd.read_csv(OUT / "leaf_positions.csv")
gmap = dict(zip(pair["label"], pair["group"]))
orders = json.loads((OUT / "labels_order.json").read_text(encoding="utf-8"))
right_order = orders["right"]
Z = np.load(OUT / "linkage.npy")
n = len(left_order)
Dmax = float(Z[:, 2].max())

# ---------------- 坐标 ----------------
XL0, XL1 = 0.020, 0.300          # 左树：根 → 叶
BOX_L, BOX_R = 0.405, 0.560      # 连线两端方块列
XR0, XR1 = 0.665, 0.945          # 右树：叶 → 根

# 左树层级
def set_level(node, lv):
    node.level = lv
    for c in node.children:
        set_level(c, lv + 1)
set_level(root, 0)
max_lv = max(x.level for x in nodes)

ypos = {}
for i, lf in enumerate(leaves):
    ypos[id(lf)] = float(n - 1 - i)

def set_y(node):
    for c in node.children:
        set_y(c)
    if node.children:
        ypos[id(node)] = float(np.mean([ypos[id(c)] for c in node.children]))
set_y(root)

def xl(node):
    if not node.children:
        return XL1
    return XL0 + (XL1 - XL0) * node.level / max_lv

# 右树
yR = {}
for i, lab in enumerate(right_order):
    yR[lab] = float(n - 1 - i)
node_y = {i: yR[right_order[i]] for i in range(n)}
node_x = {i: XR0 for i in range(n)}
node_y = {i: yR[right_order[i]] for i in range(n)}
node_x = {i: XR0 for i in range(n)}
node_start = {i: (i,) for i in range(n)}

fig, ax = plt.subplots(figsize=(11.4, 7.4))

# ---------------- 左树 ----------------
for node in nodes:
    if not node.children:
        continue
    ys = [ypos[id(c)] for c in node.children]
    ax.plot([xl(node), xl(node)], [min(ys), max(ys)], color=INK, lw=1.15,
            solid_capstyle="round", zorder=2)
    for c in node.children:
        col = PALETTE.get(gmap.get(c.name, ""), INK) if not c.children else INK
        lw = 1.9 if not c.children else 1.15
        ax.plot([xl(node), xl(c)], [ypos[id(c)], ypos[id(c)]], color=col, lw=lw,
                solid_capstyle="round", zorder=3)

# ---------------- 右树 ----------------
for k, (a, b, dist, cnt) in enumerate(Z):
    a, b = int(a), int(b)
    xk = XR0 + (XR1 - XR0) * dist / Dmax
    ya, yb = node_y[a], node_y[b]
    ax.plot([xk, xk], [ya, yb], color=INK, lw=1.15, solid_capstyle="round", zorder=2)
    for child, yy in ((a, ya), (b, yb)):
        if child < n:
            lab = right_order[child]
            col = PALETTE.get(gmap.get(lab, ""), INK)
            lw = 1.9
        else:
            col, lw = INK, 1.15
        ax.plot([node_x[child], xk], [yy, yy], color=col, lw=lw,
                solid_capstyle="round", zorder=3)
    node_y[n + k] = (ya + yb) / 2
    node_x[n + k] = xk

# ---------------- 叶标签与方块 ----------------
for i, lab in enumerate(left_order):
    y = ypos[id(leaves[i])]
    col = PALETTE.get(gmap.get(lab, ""), INK)
    ax.text(XL1 + 0.007, y, lab, va="center", ha="left", fontsize=9.0, color="#33404C")
    ax.plot(BOX_L, y, "s", ms=6.5, color=col, zorder=5)

for i, lab in enumerate(right_order):
    y = yR[lab]
    col = PALETTE.get(gmap.get(lab, ""), INK)
    ax.text(XR0 - 0.007, y, lab, va="center", ha="right", fontsize=9.0, color="#33404C")
    ax.plot(BOX_R, y, "s", ms=6.5, color=col, zorder=5)

# ---------------- 连线 ----------------
for lab in left_order:
    y1 = ypos[id(leaves[left_order.index(lab)])]
    y2 = yR[lab]
    col = PALETTE.get(gmap.get(lab, ""), INK)
    ax.plot([BOX_L, BOX_R], [y1, y2], color=col, lw=1.5, alpha=0.8, zorder=1,
            solid_capstyle="round")

# ---------------- 标尺与图例 ----------------
ax.text((XL0 + XL1) / 2, n + 0.05, "系统发育树（Newick）", ha="center", va="bottom",
        fontsize=12, fontweight="bold", color=INK)
ax.text((XR0 + XR1) / 2, n + 0.05, "层次聚类树（Bray-Curtis / UPGMA）", ha="center",
        va="bottom", fontsize=12, fontweight="bold", color=INK)
ax.text((BOX_L + BOX_R) / 2, n + 0.05, "同菌株", ha="center", va="bottom",
        fontsize=10.5, color="#6A7A88")

handles = [Line2D([0], [0], marker="s", color="none", mfc=c, mec="none", ms=8, label=g)
           for g, c in PALETTE.items()]
ax.legend(handles=handles, frameon=False, fontsize=9.5, loc="lower left",
          bbox_to_anchor=(0.0, -0.075), ncol=5, handletextpad=0.45, columnspacing=1.4)

ax.set_xlim(-0.01, 1.02)
ax.set_ylim(-0.8, n + 0.75)
ax.axis("off")
ax.set_title("配对连线进化树：进化关系与丰度表型一致性检验（ρ = 0.021，交叉率 47%）",
             loc="left", fontsize=13.5, fontweight="bold", pad=26)
fig.savefig(OUT / "fig1_tanglegram.png")
plt.close(fig)
print("saved fig1_tanglegram.png")
