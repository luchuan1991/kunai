# -*- coding: utf-8 -*-
"""
富集网络饼图 (enrichment network + pie nodes) —— 科研作图平台卡片复现
--------------------------------------------------------------------
数据（平台三张表）：
  表1 富集网络饼图.xlsx    fromNode / toNode      -> 网络边
  表2 富集网络饼图1.xlsx   name / term / category / radius -> 节点分组与圆半径
  表3 富集网络饼图2.xlsx   name / label / value     -> 饼图四分类数值

版式反解（基于平台导出的 1771x835 像素截图逐点标定）：
  · 画布两个面板 509x571 px，左侧红条 33 px 竖排 "Upregulated"，
    右侧蓝条 33 px 竖排 "Downregulated"，面板边框同色 1 px。
  · 背景团块 = 组内节点圆的凸包 + 约 6 px 外扩（左：Group3+4、Group1+2 两块，
    右：Group5-8 一块），纯色填充无描边。
  · 节点饼图 = 扇区按数值降序、自 90°(正上) 顺时针排布，扇区间 0.5 px 白缝。
  · 节点半径 px = 4.6 + 0.449 * radius（线性经像素标定，非面积映射）。
  · 大小图例：4 个圆共切于同一点（上切点），自上而下依次变大，虚线引至数值。
  · 图例数值 = 该分区 radius 的最小值到最大值四等分。
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle, Polygon, Wedge
from matplotlib.lines import Line2D
from scipy.spatial import ConvexHull
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "figures" / "富集网络饼图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------- 配色（像素取色）
C_UP, C_DOWN = "#F9ECEA", "#EAECF4"           # 背景团块填充
C_UP_BAR, C_DOWN_BAR = "#C0392B", "#2C3E90"   # 面板竖条 / 边框
C_CAT = {"SMC": "#4DA6FF", "EC": "#80D4FF", "Other": "#4DCF4D", "Per": "#B266FF"}
C_EDGE = "#9C9C9C"
CATS = ["SMC", "EC", "Other", "Per"]

# ---------------------------------------------------------------- 读数据
nodes = pd.read_excel(DATA / "enrichment" / "富集网络饼图1.xlsx")
edges = pd.read_excel(DATA / "enrichment" / "富集网络饼图.xlsx")
vals = pd.read_excel(DATA / "enrichment" / "富集网络饼图2.xlsx")
piv = (vals.pivot(index="name", columns="label", values="value")
       .reindex(columns=CATS).fillna(0.0))

# 节点坐标：平台力导向布局无法由数据复原，按截图逐点标定（像素坐标，y 向下）
POS = {
    # Upregulated —— Group3
    "n9": (190.4, 275.5), "n12": (155.1, 300.3), "n11": (206.9, 322.5),
    "n8": (158.2, 354.4), "n10": (208.7, 376.9),
    # Group4
    "n14": (401.6, 338.1), "n15": (400.6, 386.0), "n13": (446.3, 393.2),
    # Group1
    "n3": (165.1, 515.1), "n1": (219.8, 515.4), "n2": (202.5, 569.2),
    # Group2
    "n6": (381.8, 501.5), "n5": (423.7, 486.7), "n4": (419.3, 537.9),
    "n7": (367.1, 545.1),
    # Downregulated —— Group7
    "n25": (868.3, 292.9), "n27": (916.3, 292.2), "n23": (834.5, 335.3),
    "n24": (897.4, 345.6), "n26": (865.3, 397.6),
    # Group6
    "n20": (664.6, 423.2), "n19": (711.9, 427.7), "n21": (649.7, 457.9),
    "n22": (683.7, 462.2),
    # Group5
    "n16": (961.3, 479.9), "n17": (922.1, 494.6), "n18": (950.0, 519.0),
    # Group8
    "n29": (729.2, 584.6), "n30": (764.9, 554.3), "n28": (775.3, 596.4),
}
GROUP_LABEL = {   # 截图文字包围盒中心（像素）
    "Group3": (185.0, 261.0), "Group4": (408.5, 306.5),
    "Group1": (191.5, 467.0), "Group2": (400.0, 451.5),
    "Group7": (875.0, 266.5), "Group6": (684.5, 367.5),
    "Group5": (946.0, 425.5), "Group8": (752.5, 509.0),
}


def px_radius(r):
    """radius 数值 -> 饼图绘制半径（像素）"""
    return 6.98 + 0.457 * float(r)


def yy(y):
    return -float(y)


# ---------------------------------------------------------------- 画布
S = 0.704  # 1 像素 ≈ 0.704 pt（字号按此折算）
fig = plt.figure(figsize=(11.0, 5.77), facecolor="white")
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(35, 1160)
ax.set_ylim(-760, -170)
ax.set_aspect("equal")
ax.set_axis_off()

# ---------------------------------------------------------------- 面板与竖条
for x0, x1, col, txt in [(40, 549, C_UP_BAR, "Upregulated"),
                         (549, 1059, C_DOWN_BAR, "Downregulated")]:
    ax.add_patch(Rectangle((x0, yy(747)), x1 - x0, 571, fill=False,
                           ec=col, lw=0.9, zorder=1))
    ax.add_patch(Rectangle((x0, yy(747)), 32.5, 571, fc=col, ec="none", zorder=1.2))
    ax.text(x0 + 16, yy(461.5), txt, rotation=90, ha="center", va="center",
            color="white", fontsize=12.0, fontweight="bold",
            family="Arial", zorder=2)


# ---------------------------------------------------------------- 背景团块
def blob(ax, names, color, pad=6.0, z=2):
    pts = []
    for n in names:
        r = px_radius(nodes.set_index("name").loc[n, "radius"]) + pad
        cx, cy = POS[n]
        th = np.linspace(0, 2 * np.pi, 72, endpoint=False)
        pts.append(np.c_[cx + r * np.cos(th), -(cy + r * np.sin(th))])
    hull = ConvexHull(np.vstack(pts))
    poly = np.vstack(pts)[hull.vertices]
    ax.add_patch(Polygon(poly, closed=True, fc=color, ec="none", zorder=z,
                         joinstyle="round"))


g = nodes.groupby("term")["name"].apply(list).to_dict()
blob(ax, g["Group3"] + g["Group4"], C_UP, pad=3.0)
blob(ax, g["Group1"] + g["Group2"], C_UP, pad=9.0)
blob(ax, sum([g[f"Group{i}"] for i in (5, 6, 7, 8)], []), C_DOWN, pad=4.5)

# ---------------------------------------------------------------- 网络边
for _, e in edges.iterrows():
    if e.fromNode not in POS or e.toNode not in POS:
        continue
    (x1, y1), (x2, y2) = POS[e.fromNode], POS[e.toNode]
    ax.add_line(Line2D([x1, x2], [yy(y1), yy(y2)], color=C_EDGE, lw=0.85,
                       ls=(0, (2.6, 2.2)), alpha=0.8, zorder=6,
                       solid_capstyle="butt"))

# ---------------------------------------------------------------- 节点饼图
for name, (cx, cy) in POS.items():
    r = px_radius(nodes.set_index("name").loc[name, "radius"])
    v = piv.loc[name].sort_values(ascending=False)
    # 数值降序；自正上方（90°）顺时针排布
    ang = 90.0
    tot = float(v.sum())
    for cat, val in v.items():
        span = 360.0 * float(val) / tot
        ax.add_patch(Wedge((cx, yy(cy)), r, ang - span, ang,
                           fc=C_CAT[cat], ec=C_CAT[cat], lw=0.4,
                           antialiased=True, zorder=5))
        # 扇区分隔：细白线（不描外圈，避免出现白环）
        ax.add_line(Line2D([cx, cx + r * np.cos(np.radians(ang))],
                           [yy(cy), yy(cy) + r * np.sin(np.radians(ang))],
                           color="white", lw=0.62, zorder=5.1,
                           solid_capstyle="butt"))
        ang -= span

# ---------------------------------------------------------------- 组标签
for lab, (lx, ly) in GROUP_LABEL.items():
    ax.text(lx, yy(ly), lab, ha="center", va="center", fontsize=9.3,
            fontweight="bold", color="black", family="Arial", zorder=8)


# ---------------------------------------------------------------- 大小图例
def size_legend(ax, anchor_x, anchor_y, values, label_x, label_y0, dy=23.0):
    """四圆共切于上切点，自上而下变大，虚线引至数值"""
    for i, v in enumerate(values):
        r = px_radius(v)
        ax.add_patch(Circle((anchor_x, yy(anchor_y + r)), r, fill=False,
                            ec="#9A9A9A", lw=1.05, zorder=4))
        ylab = label_y0 + i * dy
        ax.add_line(Line2D([anchor_x + r * 0.96, label_x - 21],
                           [yy(anchor_y + r), yy(ylab)],
                           color="#6E6E6E", lw=0.85, ls=(0, (3.2, 2.4)),
                           zorder=4))
        ax.text(label_x, yy(ylab), f"{v:g}", ha="right", va="center",
                fontsize=9.2, family="Arial", color="black", zorder=6)


up_r = nodes.loc[nodes.category == "Upregulated", "radius"]
dn_r = nodes.loc[nodes.category == "Downregulated", "radius"]
up_vals = np.round(np.linspace(up_r.min(), up_r.max(), 4)).astype(int)
dn_vals = np.round(np.linspace(dn_r.min(), dn_r.max(), 4)).astype(int)
size_legend(ax, 449.0, 635.0, up_vals, 540.0, 663.0)
size_legend(ax, 959.0, 635.0, dn_vals, 1050.0, 663.0)

# ---------------------------------------------------------------- 分类图例
leg_y = [415.5, 440.1, 464.4, 488.6]
for cat, y in zip(CATS, leg_y):
    ax.add_patch(Circle((1069.5, yy(y)), 5.2, fc=C_CAT[cat], ec="none", zorder=6))
    ax.text(1085, yy(y), cat, ha="left", va="center", fontsize=8.3,
            family="Arial", color="#111111", zorder=6)

# ---------------------------------------------------------------- 输出
fig.savefig(OUT / "富集网络饼图.pdf", facecolor="white")
fig.savefig(OUT / "富集网络饼图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")          # 去 alpha，白底
im.save(OUT / "富集网络饼图.png", dpi=(300, 300))
im.save(OUT / "富集网络饼图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

# ---------------------------------------------------------------- 数值核对
print("节点数:", len(nodes), "边数:", len(edges), "饼图分类:", list(piv.columns))
print("Upregulated:", len(up_r), "个节点 radius", up_r.min(), "-", up_r.max(),
      "| 图例", list(up_vals))
print("Downregulated:", len(dn_r), "个节点 radius", dn_r.min(), "-", dn_r.max(),
      "| 图例", list(dn_vals))
print("每节点分类合计 (=radius?):")
chk = piv.sum(1).rename("sum").to_frame().join(
    nodes.set_index("name")["radius"])
print(chk.assign(diff=chk["sum"] - chk["radius"]).T.to_string())
print("输出目录:", OUT)
for f in sorted(OUT.iterdir()):
    print("  ", f.name, round(f.stat().st_size / 1024, 1), "KB")
