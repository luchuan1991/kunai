# -*- coding: utf-8 -*-
"""
Meta 漏斗图（contour-enhanced funnel plot）
数据：data/prediction_model/meta漏斗图.xlsx（author, year, events.e, total.e, events.c, total.c）
输出：PNG / PDF / SVG / TIFF

参数（改这两行即可换口径）：
    MEASURE = RR / OR / RD
    METHOD  = Inverse / MH / Peto / SSW
"""
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

OUT = r"D:/kunai"
F = os.path.join(OUT, "data", "prediction_model", "meta漏斗图.xlsx")

MEASURE = "RR"
METHOD = "Inverse"
CONTOUR = True

SHADE = ["#E8E8E8", "#C2C2C2", "#8E8E8E"]      # 0.1<p<0.05 / 0.05<p<0.01 / p<0.01
C_PT = "#1A1A1A"

# ---------------- 读数据 ----------------
d = pd.read_excel(F)
a = d["events.e"].to_numpy(float)
n1 = d["total.e"].to_numpy(float)
c = d["events.c"].to_numpy(float)
n2 = d["total.c"].to_numpy(float)
k = len(d)

# 零格 0.5 连续性校正（RR/OR 必须；RD 不需要）
zero = (a == 0) | (c == 0)
a_ = np.where(zero, a + 0.5, a)
c_ = np.where(zero, c + 0.5, c)
n1_ = np.where(zero, n1 + 0.5, n1)
n2_ = np.where(zero, n2 + 0.5, n2)

if MEASURE == "RR":
    est = (a_ / n1_) / (c_ / n2_)
    se = np.sqrt(1 / a_ - 1 / n1_ + 1 / c_ - 1 / n2_)
    y = np.log(est)
    null = 0.0
    xlab = "Risk Ratio"
elif MEASURE == "OR":
    est = (a_ / (n1_ - a_)) / (c_ / (n2_ - c_))
    se = np.sqrt(1 / a_ + 1 / (n1_ - a_) + 1 / c_ + 1 / (n2_ - c_))
    y = np.log(est)
    null = 0.0
    xlab = "Odds Ratio"
elif MEASURE == "RD":
    p1, p2 = a / n1, c / n2
    est = p1 - p2
    se = np.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    y = est
    null = 0.0
    xlab = "Risk Difference"
else:
    raise ValueError("MEASURE 仅支持 RR / OR / RD（ASD 需要均值与标准差，当前数据不适用）")

# ---------------- 合并 ----------------
if METHOD == "Inverse":
    w = 1 / se ** 2
    pooled = np.sum(w * y) / np.sum(w)
    se_pool = np.sqrt(1 / np.sum(w))
elif METHOD == "MH":
    if MEASURE != "RR":
        raise ValueError("MH 目前仅实现 RR 口径")
    N = n1 + n2
    R = np.sum(a * n2 / N) / np.sum(c * n1 / N)
    pooled = np.log(R)
    num = np.sum((n1 * n2 * (a + c) - a * c * N) / N ** 2)
    se_pool = np.sqrt(num / (np.sum(a * n2 / N) * np.sum(c * n1 / N)))
elif METHOD == "SSW":
    w = (n1 + n2) / np.sum(n1 + n2)
    pooled = np.sum(w * y)
    se_pool = np.sqrt(np.sum(w ** 2 * se ** 2))
else:
    raise ValueError("METHOD 仅支持 Inverse / MH / SSW（Peto 需 OR，GLMM 需拟合混合模型）")

Q = float(np.sum((1 / se ** 2) * (y - np.sum(y / se ** 2) / np.sum(1 / se ** 2)) ** 2))
I2 = max(0.0, (Q - (k - 1)) / Q) * 100

if MEASURE == "RD":
    pooled_x = pooled
    def xbound(z, s): return pooled * 0 + z * s          # 线性轴：0 ± z·se
    def to_x(v): return v
    to_data = lambda v: v
    fmtv = lambda v: "%.2f" % v
else:
    pooled_x = np.exp(pooled)
    def xbound(z, s): return np.exp(z * s)               # 对数轴：exp(±z·se)
    to_data = np.exp
    fmtv = lambda v: "%.2f" % v

print("k=%d  measure=%s  method=%s" % (k, MEASURE, METHOD))
print("pooled %s = %.3f (95%% CI %.3f–%.3f), Q=%.2f, I2=%.1f%%"
      % (MEASURE, pooled_x, to_data(pooled - 1.96 * se_pool), to_data(pooled + 1.96 * se_pool), Q, I2))
print("effect range %.3f–%.3f, SE range %.3f–%.3f" % (est.min(), est.max(), se.min(), se.max()))

# ---------------- 画图 ----------------
fig = plt.figure(figsize=(6.3, 5.4), facecolor="white")
ax = fig.add_axes([0.115, 0.115, 0.865, 0.845])

XMIN, XMAX = (0.05, 20.0) if MEASURE != "RD" else (-0.25, 0.25)
SE_MAX = float(np.ceil(se.max() * 10) / 10 + 0.05)

se_grid = np.linspace(0, SE_MAX, 400)

if CONTOUR:
    z90, z95, z99 = 1.645, 1.960, 2.576
    if MEASURE == "RD":
        b90 = (z90 * se_grid, z90 * se_grid)
        b95 = (z95 * se_grid, z95 * se_grid)
        b99 = (z99 * se_grid, z99 * se_grid)
        lo = lambda b: -b
        hi = lambda b: b
    else:
        b90 = (np.exp(-z90 * se_grid), np.exp(z90 * se_grid))
        b95 = (np.exp(-z95 * se_grid), np.exp(z95 * se_grid))
        b99 = (np.exp(-z99 * se_grid), np.exp(z99 * se_grid))
        lo = lambda b: b[0]
        hi = lambda b: b[1]

    ax.fill_betweenx(se_grid, lo(b90), lo(b95), color=SHADE[0], lw=0, zorder=1)
    ax.fill_betweenx(se_grid, hi(b95), hi(b90), color=SHADE[0], lw=0, zorder=1)
    ax.fill_betweenx(se_grid, lo(b95), lo(b99), color=SHADE[1], lw=0, zorder=1)
    ax.fill_betweenx(se_grid, hi(b99), hi(b95), color=SHADE[1], lw=0, zorder=1)
    ax.fill_betweenx(se_grid, XMIN, lo(b99), color=SHADE[2], lw=0, zorder=1)
    ax.fill_betweenx(se_grid, hi(b99), XMAX, color=SHADE[2], lw=0, zorder=1)

    ax.plot(lo(b95), se_grid, ls=(0, (4, 3)), color="#3A3A3A", lw=0.9, zorder=2)
    ax.plot(hi(b95), se_grid, ls=(0, (4, 3)), color="#3A3A3A", lw=0.9, zorder=2)

# 汇总效应竖线
ax.axvline(pooled_x, ls=(0, (3, 2.5)), color="#333333", lw=0.9, zorder=4)

# 研究点
ax.scatter(est, se, s=11, color=C_PT, alpha=0.9, linewidths=0, zorder=5)

ax.set_xscale("log" if MEASURE != "RD" else "linear")
ax.set_xlim(XMIN, XMAX)
ax.set_ylim(SE_MAX, 0)

ticks = [0.05, 0.10, 0.20, 0.50, 1.00, 2.00, 5.00, 10.00, 20.00]
if MEASURE == "RD":
    ticks = [-0.2, -0.1, 0.0, 0.1, 0.2]
ax.set_xticks(ticks)
ax.set_xticklabels(["%.2f" % t for t in ticks], fontsize=6.4)
yt = np.arange(0, SE_MAX + 1e-9, 0.5)
ax.set_yticks(yt)
ax.set_yticklabels(["%.1f" % v for v in yt], fontsize=6.4)
ax.set_xlabel(xlab, fontsize=7.4, color="#2F2F2F")
ax.set_ylabel("Standard Error", fontsize=7.4, color="#2F2F2F")
ax.tick_params(length=2.2, width=0.7, colors="#333333", pad=2.5)
for s in ("top", "right"):
    ax.spines[s].set_visible(True)
    ax.spines[s].set_color("#8C8C8C")
    ax.spines[s].set_linewidth(0.7)
for s in ("left", "bottom"):
    ax.spines[s].set_color("#8C8C8C")
    ax.spines[s].set_linewidth(0.7)

if CONTOUR:
    handles = [
        Patch(facecolor=SHADE[0], edgecolor="#808080", linewidth=0.5, label="0.1<p<0.05"),
        Patch(facecolor=SHADE[1], edgecolor="#808080", linewidth=0.5, label="0.05<p<0.01"),
        Patch(facecolor=SHADE[2], edgecolor="#808080", linewidth=0.5, label="p<0.01"),
    ]
    leg = ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.035, 0.985),
                    frameon=True, fontsize=6.2, borderpad=0.45, labelspacing=0.32,
                    handlelength=1.0, handleheight=0.75, handletextpad=0.45)
    leg.get_frame().set_edgecolor("#9A9A9A")
    leg.get_frame().set_linewidth(0.7)
    leg.get_frame().set_facecolor("white")
    leg.get_frame().set_alpha(1.0)
    leg.set_zorder(10)

base = os.path.join(OUT, "meta漏斗图")
fig.savefig(base + ".png", dpi=300, facecolor="white")
fig.savefig(base + ".pdf", facecolor="white")
fig.savefig(base + ".svg", facecolor="white")
fig.savefig(base + ".tif", dpi=300, facecolor="white", pil_kwargs={"compression": "tiff_lzw"})
plt.close(fig)

from PIL import Image
for ext in (".png", ".tif"):
    im = Image.open(base + ext).convert("RGB")
    im.save(base + ext, dpi=(300, 300),
            **({"compression": "tiff_lzw"} if ext == ".tif" else {}))

print("saved:", base + ".png/.pdf/.svg/.tif")
