# -*- coding: utf-8 -*-
"""矩形进化树绘图：phylogram（主）+ cladogram（叶对齐，备选）"""
from pathlib import Path
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

sys.path.insert(0, str(Path(__file__).parent))
from phylo_tree import NewickParser, annotate, iter_nodes, assign_groups, tree_height, NEWICK

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.facecolor"] = "white"
plt.rcParams["axes.facecolor"] = "white"
plt.rcParams["axes.edgecolor"] = "#B8C4CE"
plt.rcParams["axes.labelcolor"] = "#1F2D3A"
plt.rcParams["text.color"] = "#1F2D3A"
plt.rcParams["xtick.color"] = "#4A5A6A"
plt.rcParams["ytick.color"] = "#4A5A6A"
plt.rcParams["savefig.dpi"] = 300
plt.rcParams["savefig.bbox"] = "tight"

OUT = Path(r"D:\kunai\data\进化树_output")
PALETTE = ["#2C6E8F", "#2E9E7E", "#E8B04B", "#D9534F", "#B279A2", "#72B7B2"]

root = NewickParser(NEWICK).parse()
leaves = annotate(root)
grp = assign_groups(root, max_size=5)
H = tree_height(root)
INK = "#3C4A57"


def draw_tree(ax, root, leaves, grp, *, align_tips: bool = False,
              show_lengths: bool = False, lw: float = 1.7):
    """递归画直角折线树。align_tips=True 时所有叶末端对齐（cladogram）。"""
    tip_x = H if align_tips else None
    scale = {}
    if align_tips:
        # 每个叶缩放到同一末端
        for lf in leaves:
            scale[lf.name] = H / lf.depth if lf.depth > 0 else 0.0

    def xpos(n) -> float:
        return n.depth * scale.get(n.name, 1.0) if (align_tips and n.is_leaf) else n.depth

    def walk(n):
        x = n.depth
        if n.children:
            ys = [c.y for c in n.children]
            ax.plot([x, x], [min(ys), max(ys)], color=INK, lw=lw,
                    solid_capstyle="round", zorder=2)
            ax.plot(x, n.y, "o", ms=4.2, mfc="white", mec=INK, mew=1.2, zorder=4)
        for c in n.children:
            xe = tip_x if (align_tips and c.is_leaf) else c.depth
            col = PALETTE[grp[c.name] % len(PALETTE)] if c.is_leaf else INK
            ax.plot([x, xe], [c.y, c.y], color=col, lw=lw + (0.3 if c.is_leaf else 0),
                    solid_capstyle="round", zorder=3)
            if c.children:
                ax.plot(xe, c.y, "o", ms=4.2, mfc="white", mec=INK, mew=1.2, zorder=4)
            else:
                ax.plot(xe, c.y, "o", ms=5.0, mfc=col, mec="white", mew=1.0, zorder=5)
                ax.text(xe + H * 0.012, c.y, c.name, va="center", ha="left",
                        fontsize=12, fontweight="bold",
                        color=PALETTE[grp[c.name] % len(PALETTE)])
                if show_lengths:
                    ax.text(H * 1.10, c.y, f"{c.length:g}", va="center", ha="right",
                            fontsize=8.8, color="#7A8896")
            walk(c)

    walk(root)


# ---------------- Figure 1: phylogram + tip distance ----------------
fig = plt.figure(figsize=(11.6, 7.0))
gs = fig.add_gridspec(1, 2, width_ratios=[3.05, 1.0], wspace=0.06)
ax = fig.add_subplot(gs[0, 0])
ax2 = fig.add_subplot(gs[0, 1], sharey=ax)

draw_tree(ax, root, leaves, grp, align_tips=False, show_lengths=True)
ax.set_xlim(-H * 0.03, H * 1.30)
ax.set_ylim(min(l.y for l in leaves) - 0.75, max(l.y for l in leaves) + 0.75)
ax.axis("off")

# 分支长度标尺
sb = 10.0
y0 = min(l.y for l in leaves) - 1.35
ax.plot([0, sb], [y0, y0], color=INK, lw=2.2, solid_capstyle="butt")
ax.plot([0, 0], [y0 - 0.14, y0 + 0.14], color=INK, lw=1.4)
ax.plot([sb, sb], [y0 - 0.14, y0 + 0.14], color=INK, lw=1.4)
ax.text(sb / 2, y0 - 0.30, f"branch length = {sb:g}", ha="center", va="top",
        fontsize=9.5, color="#4A5A6A")

ax.set_title("矩形进化树 · rectangular phylogram（枝长按比例绘制）", loc="left",
             fontsize=13, fontweight="bold", pad=14)
ax.text(H * 1.10, max(l.y for l in leaves) + 0.62, "枝长", ha="right", va="bottom",
        fontsize=9, color="#4A5A6A", fontweight="bold")

# 右：到根距离条形
labels = [l.name for l in leaves]
vals = [l.depth for l in leaves]
colors = [PALETTE[grp[l.name] % len(PALETTE)] for l in leaves]
ax2.barh([l.y for l in leaves], vals, height=0.52, color=colors, alpha=0.92)
for l, v in zip(leaves, vals):
    ax2.text(v + H * 0.02, l.y, f"{v:g}", va="center", ha="left", fontsize=9,
             color="#4A5A6A", fontweight="bold")
ax2.set_xlim(0, H * 1.22)
ax2.set_xlabel("到根距离 (tip-to-root)", fontsize=10)
ax2.set_title("枝长累积", loc="left", fontsize=11.5, fontweight="bold", pad=14)
ax2.tick_params(axis="y", left=False, labelleft=False)
ax2.grid(axis="x", color="#E6ECF2", lw=0.8)
ax2.set_axisbelow(True)
for s in ["top", "right", "left"]:
    ax2.spines[s].set_visible(False)
ax2.spines["bottom"].set_color("#B8C4CE")

# 图例：支系
handles = [Line2D([0], [0], color="none", marker="s", ms=8, mfc=PALETTE[i], mec="none",
                  label=f"Clade {i+1}") for i in sorted(set(grp.values()))]
ax.legend(handles=handles, frameon=False, fontsize=9, loc="upper right",
          bbox_to_anchor=(1.0, 1.0), ncol=2, handlelength=0.9, handletextpad=0.5)

fig.savefig(OUT / "fig1_phylogram.png")
plt.close(fig)

# ---------------- Figure 2: cladogram（叶对齐，与平台一致） ----------------
fig, ax = plt.subplots(figsize=(9.2, 6.4))
draw_tree(ax, root, leaves, grp, align_tips=True, show_lengths=False, lw=1.8)
ax.set_xlim(-H * 0.03, H * 1.16)
ax.set_ylim(min(l.y for l in leaves) - 0.8, max(l.y for l in leaves) + 0.8)
ax.axis("off")
ax.set_title("叶对齐版本（cladogram，仅拓扑，不读枝长）", loc="left",
             fontsize=13, fontweight="bold", pad=12)
fig.savefig(OUT / "fig2_cladogram.png")
plt.close(fig)

print("saved fig1_phylogram.png, fig2_cladogram.png")
print("tree height:", H)
