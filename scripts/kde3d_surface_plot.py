# -*- coding: utf-8 -*-
"""
三维密度图（二维核密度估计 + 3D 曲面）—— 平台卡片复现
--------------------------------------------------------
输入 data/charts/3d/三维密度图.xlsx：x / y 两列（135 个点）

版式反解（1691x479 平台截图逐像素标定）：
  · 40×40 网格上做二维高斯核密度（scipy gaussian_kde），带宽系数 0.38 时峰值 5.60，
    与截图色标 0.0/2.8/5.6 完全吻合；
  · 曲面用 jet 着色并叠加黑色细网格线；z 轴 0~6；色标竖直、只标 0.0/2.8/5.6 三个刻度；
  · 视角约 elev=22、azim=-58，三面白底浅灰网格，坐标轴标题 X / Y / Z。
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import cm
from scipy.stats import gaussian_kde
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures" / "三维密度图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

d = pd.read_excel(ROOT / "data" / "charts" / "3d" / "三维密度图.xlsx")
X, Y = d["x"].to_numpy(float), d["y"].to_numpy(float)

N = 40
gx = np.linspace(X.min(), X.max(), N)
gy = np.linspace(Y.min(), Y.max(), N)
GX, GY = np.meshgrid(gx, gy)
Z = gaussian_kde(np.vstack([X, Y]), bw_method=0.38)(
    np.vstack([GX.ravel(), GY.ravel()])).reshape(GX.shape)
zmax = Z.max()

fig = plt.figure(figsize=(6.6, 4.6), facecolor="white")
ax = fig.add_axes([-0.06, -0.02, 0.92, 1.04], projection="3d")
surf = ax.plot_surface(GX, GY, Z, cmap="jet", vmin=0, vmax=zmax,
                       rstride=1, cstride=1, linewidth=0.25,
                       edgecolor=(0, 0, 0, 0.55), antialiased=True, shade=False)

ax.set_zlim(0, 6)
ax.set_zticks([0, 1, 2, 3, 4, 5, 6])
ax.set_xlabel("X", fontsize=8.5, family="Arial", labelpad=4)
ax.set_ylabel("Y", fontsize=8.5, family="Arial", labelpad=4)
ax.set_zlabel("Z", fontsize=8.5, family="Arial", labelpad=2)
ax.tick_params(labelsize=7, pad=0)
for lb in ax.get_xticklabels() + ax.get_yticklabels() + ax.get_zticklabels():
    lb.set_family("Arial")
ax.view_init(elev=22, azim=-58)

for pane in (ax.xaxis.pane, ax.yaxis.pane, ax.zaxis.pane):
    pane.set_facecolor("white")
    pane.set_edgecolor("#C8C8C8")
    pane.set_alpha(1.0)
for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
    axis._axinfo["grid"].update(color="#DCDCDC", linewidth=0.7)

cax = fig.add_axes([0.80, 0.47, 0.016, 0.28])
cb = fig.colorbar(surf, cax=cax, ticks=[0, round(zmax / 2, 1), round(zmax, 1)])
cb.ax.set_yticklabels([f"{t:.1f}" for t in cb.get_ticks()], fontsize=7, family="Arial")
cb.outline.set_edgecolor("#999999")
cb.outline.set_linewidth(0.6)

fig.savefig(OUT / "三维密度图.pdf", facecolor="white")
fig.savefig(OUT / "三维密度图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "三维密度图.png", dpi=(300, 300))
im.save(OUT / "三维密度图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print(f"点数 {len(X)}；x {X.min():.3f}~{X.max():.3f}；y {Y.min():.3f}~{Y.max():.3f}")
print(f"核密度峰值 {zmax:.2f}（色标 0.0 / {zmax/2:.1f} / {zmax:.1f}）")
print("输出：", OUT)
