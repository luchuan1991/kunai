"""质心 PCA（每个样本与组质心连线）平台卡片复现。

数据：data/dimred_cluster/质心PCA.xlsx，1270 个物质 × 12 个样本（wt1-3 / apc1-3 / kras1-3 / apckras1-3）；
data/dimred_cluster/质心PCA1.xlsx 为样本→分组对照（首行 wt1 被当成表头，按名称前缀补回 wt 组）。

计算：按 1270 个特征 z 标准化（ddof=1）后对 12 个样本做 PCA。
PC1 = 26.758%、PC2 = 12.866%（累计 39.62%），与平台轴标逐位一致。
平台 PC2 与 sklearn 默认方向相反，乘 −1 后 12 个样本坐标与截图逐点吻合（偏差 <0.1）。

绘制：每组 3 个重复散点 + 从每个重复指向组质心的连线（星形），虚线十字参考线。
"""

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from PIL import Image

mpl.rcParams.update({
    "font.family": "Arial",
    "font.size": 8,
    "axes.linewidth": 0.9,
    "axes.edgecolor": "#333333",
    "xtick.direction": "out",
    "ytick.direction": "out",
    "savefig.facecolor": "white",
})

XLSX = "data/dimred_cluster/质心PCA.xlsx"
GROUP = "data/dimred_cluster/质心PCA1.xlsx"
OUT = Path("figures/质心PCA_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

COLORS = {"wt": "#ADD528", "apc": "#FFB3B3", "kras": "#EFB042", "apckras": "#62D5F5"}
ORDER = ["wt", "apc", "kras", "apckras"]
FILL_ALPHA = 0.50


def hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


# ---------------------------------------------------------------- PCA
mat = pd.read_excel(XLSX)
samples = list(mat.columns[1:])
X = mat[samples].to_numpy(float).T                     # 12 × 1270
Z = (X - X.mean(0)) / X.std(0, ddof=1)

# 样本间协方差（12×12）的特征分解，等价于对 Z 做 PCA
C = Z @ Z.T / (Z.shape[1] - 1)
w, V = np.linalg.eigh(C)
order = np.argsort(w)[::-1]
w, V = w[order], V[:, order]
ratio = w / w.sum() * 100
scores = V * np.sqrt(w * (Z.shape[1] - 1))                  # 得分 = 特征向量 × √(特征值×(p−1))
scores[:, 1] *= -1                                          # 平台 PC2 与默认方向相反

print(f"PC1 {ratio[0]:.3f}%   PC2 {ratio[1]:.3f}%   累计 {ratio[0] + ratio[1]:.3f}%")
print("特征根:", np.round(w, 3)[:4])

gmap = {}
try:
    g = pd.read_excel(GROUP)
    for a, b in zip(g.iloc[:, 0], g.iloc[:, 1]):
        gmap[str(a)] = str(b)
except Exception as exc:                                    # pragma: no cover
    print("分组表读取失败:", exc)

groups = []
for s in samples:
    grp = gmap.get(s) or "".join(ch for ch in s if not ch.isdigit())
    groups.append(grp)
groups = np.array(groups)

# ---------------------------------------------------------------- 版面
fig = plt.figure(figsize=(5.6, 5.0), dpi=300, facecolor="white")
ax = fig.add_axes([0.145, 0.115, 3.6 / 5.6, 3.6 / 5.0])

ax.set_xlim(-30, 40)
ax.set_ylim(-30, 20)
ax.set_xticks(np.arange(-30, 41, 10))
ax.set_yticks(np.arange(-30, 21, 10))
ax.tick_params(axis="both", labelsize=7.2, length=3.2, width=0.8, pad=2.5)
for sp in ax.spines.values():
    sp.set_color("#333333")
    sp.set_linewidth(0.9)

ax.axhline(0, color="#999999", lw=0.7, ls=(0, (4, 3)), zorder=0)
ax.axvline(0, color="#999999", lw=0.7, ls=(0, (4, 3)), zorder=0)

cents = {}
for grp in ORDER:
    m = groups == grp
    pts = scores[m][:, :2]
    cen = pts.mean(0)
    cents[grp] = (cen, len(pts), pts.std(0, ddof=1))
    c = COLORS[grp]
    for p in pts:                                   # 样本 → 质心连线
        ax.plot([cen[0], p[0]], [cen[1], p[1]], color=c, lw=1.15,
                solid_capstyle="round", zorder=2)
    ax.scatter(pts[:, 0], pts[:, 1], s=18, marker="o",
               facecolors=[(*hex2rgb(c), FILL_ALPHA)], edgecolors=c,
               linewidths=0.8, zorder=4)
    ax.scatter([cen[0]], [cen[1]], s=7, marker="o", c=c,
               edgecolors="none", zorder=5)

ax.set_xlabel("PC1(26.758%)", fontsize=8.2, fontweight="bold", labelpad=3)
ax.set_ylabel("PC2(12.866%)", fontsize=8.2, fontweight="bold", labelpad=3)

# ---------------------------------------------------------------- 图例（纯彩色文字，与平台一致）
handles = [Line2D([], [], color=COLORS[g], lw=1.4) for g in ORDER]
leg = fig.legend(handles, ORDER, loc="center left", bbox_to_anchor=(0.788, 0.545),
                 frameon=False, fontsize=7.0, handlelength=0.0,
                 handletextpad=0.0, labelspacing=1.05, borderaxespad=0)
for txt, g in zip(leg.get_texts(), ORDER):
    txt.set_color(COLORS[g])

# ---------------------------------------------------------------- 导出
base = OUT / "质心PCA_分组连线"
fig.savefig(base.with_suffix(".png"), dpi=300)
fig.savefig(base.with_suffix(".pdf"))
fig.savefig(base.with_suffix(".svg"))
fig.savefig(base.with_suffix(".tif"), dpi=300, format="tiff",
            pil_kwargs={"compression": "tiff_lzw"})
for ext in ("png", "tif"):
    p = base.with_suffix("." + ext)
    im = Image.open(p).convert("RGBA")
    bg = Image.new("RGB", im.size, (255, 255, 255))
    bg.paste(im, mask=im.split()[3])
    bg.save(p, dpi=(300, 300))
plt.close(fig)

print(f"saved: {base.with_suffix('.png')}")
print("\n样本坐标（PC1, −PC2）:")
for s, g, xy in zip(samples, groups, scores[:, :2]):
    print(f"  {s:10s} {g:9s} ({xy[0]:7.2f}, {xy[1]:6.2f})")
print("\n组质心与组内标准差:")
for g in ORDER:
    cen, n, sd = cents[g]
    print(f"  {g:9s} n={n}  质心=({cen[0]:6.2f}, {cen[1]:6.2f})  "
          f"PC1 sd={sd[0]:5.2f}  PC2 sd={sd[1]:5.2f}")
print("\n质心间欧氏距离（2D）:")
for i, a in enumerate(ORDER):
    for b in ORDER[i + 1:]:
        d = np.linalg.norm(cents[a][0] - cents[b][0])
        print(f"  {a:9s} - {b:9s} {d:5.2f}")
