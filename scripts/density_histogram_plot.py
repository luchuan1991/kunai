# -*- coding: utf-8 -*-
"""
密度图 + 堆叠直方图（density + stacked histogram）—— Nature/Nat Commun 复现案例
--------------------------------------------------------------------------------
输入 data/charts/box_violin/密度图-直方图.xlsx：5 列（A–E），每列一组，允许缺失
  · 上：各组核密度曲线（半透明填充 + 同色描边）
  · 下：各组频次堆叠直方图（Sturges 公式定 bin 数，按 A→E 自下而上堆叠）
  · 两图共用一条黑色虚线 = 全部数据的中位数

版式反解（1705x781 平台截图逐像素标定）：
  · 配色为色相渐变：A #FA5858 → B #FAAC58 → C #F8D358 → D #F4FA58 → E #CFFA58；
    直方图分段 α≈0.80，密度填充 α≈0.5，描边同色；
  · 密度曲线自后向前按 E→D→C→B→A 叠放（A 在最上层），故峰顶呈红；
  · 直方图 12 个等宽 bin（Sturges: k=⌈log2(1305)+1⌉=12），实测柱高 220/370/200/135…
    与 k=12 的理论频数 242/365/202/138 吻合。

与平台的一处差异：原图两个面板的 x 量程不一致（-10~120 与 4~100），
中位数虚线在两图中位置并不同，无法上下对照；本图统一为 0~105。
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from scipy.stats import gaussian_kde
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures" / "密度图-直方图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "密度图-直方图.xlsx")
GROUPS = list(df.columns)
COL = dict(zip(GROUPS, ["#FA5858", "#FAAC58", "#F8D358", "#F4FA58", "#CFFA58"]))

pooled = df.values.flatten()
pooled = pooled[~np.isnan(pooled)]
med = float(np.median(pooled))
n = len(pooled)
k = int(np.ceil(np.log2(n) + 1))
XMIN, XMAX = 0.0, 105.0

fig = plt.figure(figsize=(6.6, 7.0), facecolor="white")
ax1 = fig.add_axes([0.105, 0.605, 0.855, 0.315])   # 密度
ax2 = fig.add_axes([0.105, 0.185, 0.855, 0.290])   # 直方图

# ---------------------------------------------------------------- 密度图
grid = np.linspace(XMIN, XMAX, 600)
for g in GROUPS[::-1]:                              # 反向：A 最后画，压在最上
    v = df[g].dropna().to_numpy(float)
    if len(v) < 2:
        continue
    dens = gaussian_kde(v)(grid)
    ax1.fill_between(grid, 0, dens, color=COL[g], alpha=0.40, zorder=2, linewidth=0)
    ax1.plot(grid, dens, color=COL[g], lw=0.9, zorder=3)

ax1.axvline(med, color="black", ls=(0, (4, 3)), lw=1.2, zorder=5)
ax1.set_xlim(XMIN, XMAX)
ax1.set_ylim(0, 0.041)
ax1.set_yticks([0, 0.01, 0.02, 0.03, 0.04])
ax1.set_xticks(np.arange(0, 101, 20))
ax1.tick_params(labelsize=7.4, width=0.8, length=3, colors="#333333")
ax1.set_ylabel("y", fontsize=8.4, family="Arial")
ax1.set_xlabel("x", fontsize=8.4, family="Arial")
for sp in ("top", "right"):
    ax1.spines[sp].set_visible(False)
for sp in ("left", "bottom"):
    ax1.spines[sp].set_color("#333333")
    ax1.spines[sp].set_linewidth(0.9)
for lb in ax1.get_xticklabels() + ax1.get_yticklabels():
    lb.set_family("Arial")

# ---------------------------------------------------------------- 直方图
edges = np.linspace(pooled.min(), pooled.max(), k + 1)
counts = {g: np.histogram(df[g].dropna().to_numpy(float), bins=edges)[0] for g in GROUPS}
bottom = np.zeros(k)
widths = np.diff(edges)
for g in GROUPS:
    ax2.bar((edges[:-1] + edges[1:]) / 2, counts[g], width=widths * 0.98,
            bottom=bottom, color=COL[g], alpha=0.80, edgecolor="#3D3D3D",
            linewidth=0.5, zorder=2)
    bottom += counts[g]

ax2.axvline(med, color="black", ls=(0, (4, 3)), lw=1.2, zorder=5)
ax2.set_xlim(XMIN, XMAX)
ax2.set_ylim(0, 400)
ax2.set_yticks([0, 100, 200, 300, 400])
ax2.set_xticks(np.arange(0, 101, 20))
ax2.tick_params(labelsize=7.4, width=0.8, length=3, colors="#333333")
ax2.set_ylabel("y", fontsize=8.4, family="Arial")
ax2.set_xlabel("x", fontsize=8.4, family="Arial")
for sp in ("top", "right"):
    ax2.spines[sp].set_visible(False)
for sp in ("left", "bottom"):
    ax2.spines[sp].set_color("#333333")
    ax2.spines[sp].set_linewidth(0.9)
for lb in ax2.get_xticklabels() + ax2.get_yticklabels():
    lb.set_family("Arial")

# ---------------------------------------------------------------- 图例
handles = [Patch(fc=COL[g], ec="#3D3D3D", lw=0.4, alpha=0.85, label=g) for g in GROUPS]
for y in (0.545, 0.095):
    leg = fig.legend(handles=handles, loc="center", bbox_to_anchor=(0.52, y),
                     ncol=len(GROUPS), frameon=False, handlelength=1.0,
                     handleheight=1.0, columnspacing=1.4, fontsize=8.2)
    for t in leg.get_texts():
        t.set_family("Arial")

fig.savefig(OUT / "密度图-直方图.pdf", facecolor="white")
fig.savefig(OUT / "密度图-直方图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "密度图-直方图.png", dpi=(300, 300))
im.save(OUT / "密度图-直方图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print(df.notna().sum().to_string())
print(f"合并 n={n}，中位数={med:.2f}，Sturges k={k}，bin 宽 {(edges[1]-edges[0]):.2f}")
print("各 bin 合计：", bottom.astype(int).tolist())
print("输出：", OUT)
