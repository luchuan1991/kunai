"""边际 PCA（PCA + 山峦边际密度）平台卡片复现。

数据：data/dimred_cluster/边际pca.xlsx，135 个样本，列为 name / PC1（23.3%）/ PC2（9.1%）/
Disease（C 99、H 36，决定颜色）/ Cohort（Guangzhou 89、Shenzhen 46，决定点形与线型）。

版式：主图（散点 + 按 Disease 的 95% 数据椭圆）+ 顶部 PC1 边际核密度 + 右侧 PC2 边际核密度。
边际密度按 Disease×Cohort 四个子组各画一条：实线 = Guangzhou，虚线 = Shenzhen，
密度为原始高度（未按组归一），四条曲线共用同一纵轴尺度，因此峰高可比。
"""

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from scipy.stats import chi2, gaussian_kde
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

XLSX = "data/dimred_cluster/边际pca.xlsx"
OUT = Path("figures/边际PCA_平台复现")
OUT.mkdir(parents=True, exist_ok=True)

LEVEL = 0.95
C_DIS = {"C": "#D6A276", "H": "#9E2CB1"}
SHAPE = {"Guangzhou": "o", "Shenzhen": "s"}
LINESTYLE = {"Guangzhou": "-", "Shenzhen": (0, (3.0, 1.8))}
COLOR_GRID = "#F0F3F9"


def kde_nrd0(v, grid):
    """R 的 density() 默认带宽 bw.nrd0 = 0.9*min(sd, IQR/1.349)*n^(-1/5)。"""
    n = len(v)
    sd = float(np.std(v, ddof=1))
    q75, q25 = np.percentile(v, [75, 25])
    bw = 0.9 * min(sd, (q75 - q25) / 1.349) * n ** (-0.2)
    if not np.isfinite(bw) or bw <= 0:
        bw = 0.9 * sd * n ** (-0.2)
    return gaussian_kde(v, bw_method=bw / sd)(grid)


def ci_ellipse(points, level=LEVEL):
    """数据椭圆：中心为组均值，协方差 × sqrt(chi2(level, 2))。"""
    mu = points.mean(0)
    cov = np.cov(points.T)
    w, v = np.linalg.eigh(cov)
    order = np.argsort(w)[::-1]
    w, v = w[order], v[:, order]
    r = np.sqrt(chi2.ppf(level, 2))
    t = np.linspace(0, 2 * np.pi, 720)
    a, b = r * np.sqrt(w[0]), r * np.sqrt(w[1])
    ex = mu[0] + a * np.cos(t) * v[0, 0] + b * np.sin(t) * v[0, 1]
    ey = mu[1] + a * np.cos(t) * v[1, 0] + b * np.sin(t) * v[1, 1]
    return ex, ey, mu, (2 * a, 2 * b), np.degrees(np.arctan2(v[1, 0], v[0, 0])) % 180


df = pd.read_excel(XLSX)
xcol, ycol = df.columns[1], df.columns[2]
df = df.rename(columns={xcol: "pc1", ycol: "pc2"})
x = df["pc1"].to_numpy(float)
y = df["pc2"].to_numpy(float)
diseases = list(dict.fromkeys(df["Disease"]))
cohorts = list(dict.fromkeys(df["Cohort"]))

XLAB = "PC1 (23.3%)"
YLAB = "PC2 (9.1%)"
XLIM, YLIM = (-0.9, 0.9), (-0.4, 0.6)

# ---------------------------------------------------------------- 版面
FIG_W, FIG_H = 7.55, 5.79
AX_W, AX_H = 4.30, 4.21
TOP_H, RIGHT_W = 0.91, 1.08
LEFT, BOT = 0.72, 0.55
GAP_Y, GAP_X = 0.035, 0.0

fig = plt.figure(figsize=(FIG_W, FIG_H), dpi=300, facecolor="white")
ax = fig.add_axes([LEFT / FIG_W, BOT / FIG_H, AX_W / FIG_W, AX_H / FIG_H])
ax_top = fig.add_axes([LEFT / FIG_W, (BOT + AX_H + GAP_Y) / FIG_H,
                       AX_W / FIG_W, TOP_H / FIG_H])
ax_right = fig.add_axes([(LEFT + AX_W + GAP_X) / FIG_W, BOT / FIG_H,
                         RIGHT_W / FIG_W, AX_H / FIG_H])

# ---------------------------------------------------------------- 主图
for spine in ax.spines.values():
    spine.set_color("#333333")
    spine.set_linewidth(0.9)

ax.set_xlim(*XLIM)
ax.set_ylim(*YLIM)
xt = np.round(np.arange(-0.9, 0.9001, 0.3), 10)
yt = np.round(np.arange(-0.4, 0.6001, 0.2), 10)
ax.set_xticks(xt)
ax.set_yticks(yt)
ax.set_xticklabels([f"{v + 0.0:g}" for v in xt])
ax.set_yticklabels([f"{v + 0.0:g}" for v in yt])
ax.tick_params(axis="both", labelsize=7.2, length=3.0, width=0.8, pad=2.5,
               colors="#333333")

for v in xt:                                   # 仅竖网格线，与平台一致
    ax.axvline(v, color=COLOR_GRID, lw=1.0, zorder=0)

ell_info = {}
for dis in diseases:
    m = (df["Disease"] == dis).to_numpy()
    ex, ey, mu, axes, ang = ci_ellipse(np.c_[x[m], y[m]])
    ax.plot(ex, ey, color=C_DIS[dis], lw=0.95, zorder=2)
    ell_info[dis] = (mu, axes, ang, int(m.sum()))

for dis in diseases:
    for coh in cohorts:
        m = ((df["Disease"] == dis) & (df["Cohort"] == coh)).to_numpy()
        ax.scatter(x[m], y[m], s=32 if SHAPE[coh] == "o" else 26,
                   marker=SHAPE[coh], c=C_DIS[dis], alpha=0.80,
                   edgecolors="none", zorder=3)

ax.set_xlabel(XLAB, fontsize=9.2, fontweight="bold", color="black", labelpad=4)
ax.set_ylabel(YLAB, fontsize=9.2, fontweight="bold", color="black", labelpad=4)

# ---------------------------------------------------------------- 边际核密度
gx = np.linspace(*XLIM, 500)
gy = np.linspace(*YLIM, 500)

dens_x, dens_y = {}, {}
for dis in diseases:
    for coh in cohorts:
        m = ((df["Disease"] == dis) & (df["Cohort"] == coh)).to_numpy()
        dens_x[(dis, coh)] = kde_nrd0(x[m], gx)
        dens_y[(dis, coh)] = kde_nrd0(y[m], gy)

peak_x = max(d.max() for d in dens_x.values())
peak_y = max(d.max() for d in dens_y.values())

for a, dens, grid, peak, horizontal in ((ax_top, dens_x, gx, peak_x, True),
                                        (ax_right, dens_y, gy, peak_y, False)):
    for spine in a.spines.values():
        spine.set_color("#333333")
        spine.set_linewidth(0.9)
    for dis in diseases:                       # 先填 C 再填 H，与平台叠放顺序一致
        for coh in cohorts:
            d = dens[(dis, coh)]
            if horizontal:
                a.fill_between(grid, 0, d, color=C_DIS[dis], alpha=0.60,
                               lw=0, zorder=2)
            else:
                a.fill_betweenx(grid, 0, d, color=C_DIS[dis], alpha=0.60,
                                lw=0, zorder=2)
    for dis in diseases:
        for coh in cohorts:
            d = dens[(dis, coh)]
            kw = dict(color=C_DIS[dis], lw=0.95, ls=LINESTYLE[coh], zorder=3,
                      solid_capstyle="round")
            if horizontal:
                a.plot(grid, d, **kw)
            else:
                a.plot(d, grid, **kw)

ax_top.set_xlim(*XLIM)
ax_top.set_ylim(0, peak_x * 1.10)
ax_top.set_xticks([])
ax_top.set_yticks([])

ax_right.set_ylim(*YLIM)
ax_right.set_xlim(0, peak_y * 1.10)
ax_right.set_xticks([])
ax_right.set_yticks([])

# ---------------------------------------------------------------- 图例
handles, labels = [], []
for dis in diseases:
    handles.append(Line2D([], [], marker="o", ls="none", ms=6.2,
                          markerfacecolor=C_DIS[dis], markeredgecolor="none"))
    labels.append(dis)
for coh in cohorts:
    handles.append(Line2D([], [], marker=SHAPE[coh], ls="none", ms=5.6,
                          markerfacecolor="#333333", markeredgecolor="none"))
    labels.append(coh)
for coh in cohorts:                            # 边际曲线的线型键
    handles.append(Line2D([], [], color="#8C8C8C", lw=1.2, ls=LINESTYLE[coh]))
    labels.append(f"{coh} (density)")

fig.legend(handles, labels, loc="center left",
           bbox_to_anchor=((LEFT + AX_W + RIGHT_W + 0.05) / FIG_W, 0.28),
           frameon=False, fontsize=6.8, handlelength=2.0, handletextpad=0.55,
           labelspacing=0.85, borderaxespad=0)

# ---------------------------------------------------------------- 导出
base = OUT / "边际PCA_分组散点与边际密度"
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
for dis, (mu, axes, ang, n) in ell_info.items():
    print(f"  椭圆 {dis}: n={n} 中心=({mu[0]:.3f}, {mu[1]:.3f}) "
          f"主轴={axes[0]:.2f} 次轴={axes[1]:.2f} 倾角={ang:.1f}°")
print(f"  边际密度峰值（nrd0 带宽）：PC1 {peak_x:.2f}，PC2 {peak_y:.2f}")
for key in dens_x:
    print(f"  {key[0]}-{key[1]:9s} PC1 峰高 {dens_x[key].max():.2f} @ "
          f"{gx[dens_x[key].argmax()]:+.3f}   PC2 峰高 {dens_y[key].max():.2f} @ "
          f"{gy[dens_y[key].argmax()]:+.3f}")
