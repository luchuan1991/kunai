# -*- coding: utf-8 -*-
"""
分层网络图（root → ONTOLOGY → pathway 三圈）—— 平台卡片复现
------------------------------------------------------------
输入 data/correlation_network/分层网络图.xlsx：root / ONTOLOGY / Pathway / DEG_Number

版式反解（1688x831 平台截图极坐标测量）：
  · 中心 root 圆 r≈53（相对叶环 200 → 0.265），浅青 #CCF2F3；
    三个 ONTOLOGY 圆挂在 r≈0.39 的环上，半径按该分类 DEG 总数开方缩放到 root 的 0.62；
    叶节点落在同一环 r=1.0 上，点径随 DEG 数增大；连线为微弯二次贝塞尔。
  · 三个扇区角度按截图实测：BP 264°→90°（跨 0°）、CC 161°→260°、MF 92°→157°。
  · 标签两种排法：horizontal（平台原样，左半右对齐）与 radial（沿半径旋转）。

说明：86 个通路名在半径 380 的圆周上水平排布必然互相压叠（平台原图同样如此），
故额外输出一份径向标签版。
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, PathPatch
from matplotlib.path import Path as MPath
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures" / "分层网络图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(ROOT / "data" / "correlation_network" / "分层网络图.xlsx")
root_name = str(df["root"].iloc[0])

CAT_ORDER = ["MF", "CC", "BP"]                 # 逆时针，从 92° 起
SPAN = {"MF": (92, 157), "CC": (161, 260), "BP": (264, 450)}
COL = {"BP": "#66CEE3", "CC": "#FFC782", "MF": "#CF72FF", root_name: "#CCF2F3"}
R_LEAF, R_RING, R_ROOT = 380.0, 148.0, 96.0
LABEL_FS = 5.6
total_deg = df["DEG_Number"].sum()


def pol(r, deg):
    t = np.radians(deg)
    return r * np.cos(t), r * np.sin(t)


def draw(mode, n):
    fig = plt.figure(figsize=(10, 10), facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(-560, 560)
    ax.set_ylim(-560, 560)
    ax.set_aspect("equal")
    ax.set_axis_off()

    ax.add_patch(Circle((0, 0), R_ROOT, fc=COL[root_name], ec="#8FD9E5", lw=1.2, zorder=3))
    ax.text(0, 0, root_name, ha="center", va="center", fontsize=11,
            family="Arial", color="#333333", zorder=5)

    for cat in CAT_ORDER:
        sub = df[df["ONTOLOGY"] == cat]
        deg = sub["DEG_Number"].to_numpy(float)
        a0, a1 = SPAN[cat]
        angles = np.linspace(a0, a1, len(sub) + 2)[1:-1]

        bis = (a0 + a1) / 2
        nx, ny = pol(R_RING, bis)
        nr = 0.62 * R_ROOT * np.sqrt(deg.sum() / total_deg)
        ax.plot([0, nx], [0, ny], color=COL[cat], lw=0.9, zorder=2)
        ax.add_patch(Circle((nx, ny), nr, fc=COL[cat], ec="white", lw=0.8, zorder=4))
        ax.text(nx, ny, cat, ha="center", va="center", fontsize=8.5,
                family="Arial", color="#333333", zorder=6)

        for a, d, name in zip(angles, deg, sub["Pathway"]):
            lx, ly = pol(R_LEAF, a)
            cx = nx + 0.55 * (lx - nx) + 0.10 * R_LEAF * np.cos(np.radians(bis))
            cy = ny + 0.55 * (ly - ny) + 0.10 * R_LEAF * np.sin(np.radians(bis))
            ax.add_patch(PathPatch(MPath([(nx, ny), (cx, cy), (lx, ly)],
                                         [MPath.MOVETO, MPath.CURVE3, MPath.CURVE3]),
                                   fill=False, ec=COL[cat], lw=0.8, alpha=0.95, zorder=1))
            ax.add_patch(Circle((lx, ly), 2.2 + 0.55 * d, fc=COL[cat], ec="none", zorder=4))

            tx, ty = pol(R_LEAF + 8, a)
            if mode == "radial":
                aa = a % 360
                right = aa <= 90 or aa >= 270
                ax.text(tx, ty, str(name),
                        rotation=a if right else a - 180,
                        rotation_mode="anchor",
                        ha="left" if right else "right", va="center",
                        fontsize=LABEL_FS, family="Arial", color="#444444", zorder=5)
            else:
                left = 90 < (a % 360) < 270
                ax.text(tx, ty, str(name), ha="right" if left else "left",
                        va="center", fontsize=LABEL_FS, family="Arial",
                        color="#444444", zorder=5)

    tag = "" if mode == "horizontal" else "_径向标签"
    fig.savefig(OUT / f"{n}{tag}.pdf", facecolor="white")
    fig.savefig(OUT / f"{n}{tag}.svg", facecolor="white")
    tmp = OUT / "_tmp.png"
    fig.savefig(tmp, dpi=300, facecolor="white")
    im = Image.open(tmp).convert("RGB")
    im.save(OUT / f"{n}{tag}.png", dpi=(300, 300))
    im.save(OUT / f"{n}{tag}.tif", compression="tiff_lzw", dpi=(300, 300))
    tmp.unlink()
    plt.close(fig)


for m in ("horizontal", "radial"):
    draw(m, "分层网络图")

print(f"root={root_name}；通路 {len(df)} 条；DEG 合计 {total_deg}")
print(df.groupby("ONTOLOGY").DEG_Number.agg(["count", "sum", "max"]).to_string())
print("输出：", OUT)
for f in sorted(OUT.iterdir()):
    print("  ", f.name, round(f.stat().st_size / 1024, 1), "KB")
