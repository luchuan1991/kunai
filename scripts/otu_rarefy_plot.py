# -*- coding: utf-8 -*-
"""OTU 抽平诊断图：抽平前后深度/损失/检出 OTU/结构保真 + 稀释曲线"""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).parent))
from otu_rarefy import load_otu, rarefy_column, SRC

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.facecolor"] = "white"
plt.rcParams["axes.facecolor"] = "white"
plt.rcParams["axes.edgecolor"] = "#B8C4CE"
plt.rcParams["axes.labelcolor"] = "#1F2D3A"
plt.rcParams["text.color"] = "#1F2D3A"
plt.rcParams["xtick.color"] = "#4A5A6A"
plt.rcParams["ytick.color"] = "#4A5A6A"
plt.rcParams["axes.grid"] = True
plt.rcParams["grid.color"] = "#E6ECF2"
plt.rcParams["grid.linewidth"] = 0.8
plt.rcParams["axes.axisbelow"] = True
plt.rcParams["savefig.dpi"] = 300
plt.rcParams["savefig.bbox"] = "tight"

C_BLUE = "#2C6E8F"
C_TEAL = "#2E9E7E"
C_GREY = "#C9D6DF"
C_RED = "#D9534F"
C_SAND = "#E8B04B"

OUT = Path(r"D:\kunai\data\OTU抽平_output")

diag = pd.read_csv(OUT / "sample_diagnosis.csv")
target = int(diag.depth_after.iloc[0])
d = diag.sort_values("depth_before", ascending=False).reset_index(drop=True)

# ---------------- Figure 1 ----------------
fig, axes = plt.subplots(2, 2, figsize=(12.6, 9.4))
fig.subplots_adjust(hspace=0.46, wspace=0.26, top=0.90)

# A 抽平前后深度
ax = axes[0, 0]
x = np.arange(len(d))
w = 0.4
ax.bar(x - w / 2, d.depth_before / 1e6, width=w, color=C_GREY, label="抽平前")
ax.bar(x + w / 2, d.depth_after / 1e6, width=w, color=C_TEAL, label="抽平后")
ax.axhline(target / 1e6, color=C_RED, ls="--", lw=1.4)
ax.text(9, 285, f"目标深度 {target:,}", color=C_RED, fontsize=9.5,
        bbox=dict(boxstyle="round,pad=0.25", fc="white", ec=C_RED, lw=0.8))
ax.set_xticks(x)
ax.set_xticklabels(d["sample"], rotation=90, fontsize=7.5)
ax.set_ylabel("序列数（百万 reads）")
ax.set_title("A  抽平前后样本测序深度", loc="left", fontsize=12.5, fontweight="bold", pad=8)
ax.legend(frameon=False, fontsize=9, loc="upper right")

# B 损失率（竖向柱，避免 34 个 y 轴标签重叠）
ax = axes[0, 1]
dl = d.sort_values("depth_before", ascending=False)
colors = [C_RED if v > 90 else (C_SAND if v > 70 else C_TEAL) for v in dl.reads_lost_pct]
xb = np.arange(len(dl))
ax.bar(xb, dl.reads_lost_pct, color=colors, width=0.72)
ax.axhline(dl.reads_lost_pct.mean(), color="#1F2D3A", ls="--", lw=1.2)
ax.text(len(dl) - 0.6, dl.reads_lost_pct.mean() + 2.5, f"均值 {dl.reads_lost_pct.mean():.1f}%",
        fontsize=9, color="#1F2D3A", ha="right")
ax.set_xticks(xb)
ax.set_xticklabels(dl["sample"], rotation=90, fontsize=6.8)
ax.set_xlabel("")
ax.set_ylabel("reads 损失率 (%)")
ax.set_ylim(0, 100)
ax.set_title("B  各样本 reads 损失", loc="left", fontsize=12.5, fontweight="bold", pad=8)

# C 检出 OTU 数（竖向哑铃图）
ax = axes[1, 0]
dc = d.sort_values("depth_before", ascending=False)
xc = np.arange(len(dc))
ax.vlines(xc, dc.otu_detected_after, dc.otu_detected_before, color="#D9E2EA", lw=2.0)
ax.scatter(xc, dc.otu_detected_before, s=22, color=C_BLUE, label="抽平前", zorder=3)
ax.scatter(xc, dc.otu_detected_after, s=22, color=C_TEAL, label="抽平后", zorder=3)
ax.set_xticks(xc)
ax.set_xticklabels(dc["sample"], rotation=90, fontsize=6.8)
ax.set_ylabel("检出的 OTU 数")
ax.set_title("C  单样本检出 OTU 数变化", loc="left", fontsize=12.5, fontweight="bold", pad=8)
ax.legend(frameon=False, fontsize=9, loc="lower left", ncol=2)
ax.set_ylim(9000, 16000)

# D ρ 与深度
ax = axes[1, 1]
ax.scatter(d.depth_before / 1e6, d.spearman_rho, s=46, color=C_BLUE,
           alpha=0.85, edgecolor="white", linewidth=0.8)
for _, r in d.iterrows():
    if r.spearman_rho < 0.985 or r.depth_before == d.depth_before.max():
        ax.annotate(f"{r['sample']}  ρ={r.spearman_rho:.3f}",
                    xy=(r.depth_before / 1e6, r.spearman_rho),
                    xytext=(-10, -14), textcoords="offset points", fontsize=8,
                    color=C_RED, ha="right")
ax.axhline(d.spearman_rho.mean(), color=C_RED, ls="--", lw=1.2)
ax.text(248, 0.9972, f"均值 ρ = {d.spearman_rho.mean():.4f}", fontsize=9,
        color=C_RED, ha="left", va="center")
ax.set_ylim(0.905, 1.005)
ax.set_xlabel("抽平前测序深度（百万 reads）")
ax.set_ylabel("抽平前后相对丰度 Spearman ρ")
ax.set_title("D  丰度结构保真度 vs 原始深度", loc="left", fontsize=12.5, fontweight="bold", pad=8)

fig.suptitle(f"抽平诊断：34 个样本统一至 {target:,} reads（vegan rrarefy，seed=20261123）",
             fontsize=14, fontweight="bold", y=0.975)
fig.savefig(OUT / "fig1_rarefy_diagnosis.png")
plt.close(fig)

# ---------------- Figure 2: 稀释曲线 ----------------
mat = load_otu(SRC)
depth_before = mat.sum(axis=0)
pick = {"UT2": "深度最大", "PB1": "PB 组代表", "EC1": "中等深度", "RU1": "深度最小（目标）"}
depths = np.unique(np.round(np.logspace(np.log10(2e4), np.log10(depth_before.min()), 9)).astype(int))
rng = np.random.default_rng(7)

fig, ax = plt.subplots(figsize=(9.2, 5.4))
palette = {"UT2": C_RED, "PB1": C_BLUE, "EC1": C_TEAL, "RU1": C_SAND}
for s, lab in pick.items():
    v = mat[s].to_numpy()
    obs = []
    for dp in depths:
        sub = rarefy_column(v, int(dp), rng)
        obs.append(int((sub > 0).sum()))
    ax.plot(depths / 1e6, obs, marker="o", ms=3.6, lw=1.9, color=palette[s],
            label=f"{s}（{lab}）")
    ax.scatter([target / 1e6], [obs[-1]], s=30, color=palette[s], zorder=5,
               edgecolor="white", linewidth=0.8)
    if s == "UT2":
        ax.annotate(f"目标深度处 {obs[-1]:,} 个 OTU\n（原始 13,183，损失 26%）",
                    xy=(target / 1e6, obs[-1]), xytext=(19.5, 11200),
                    fontsize=8.5, color=palette[s], ha="right",
                    arrowprops=dict(arrowstyle="-", color=palette[s], lw=0.9))
ax.axvline(target / 1e6, color="#1F2D3A", ls="--", lw=1.3)
ax.text(target / 1e6 * 0.93, ax.get_ylim()[1] * 0.30,
        f"抽平目标\n{target/1e6:.1f}M", fontsize=9, va="center", ha="right")
ax.set_xscale("log")
ax.set_xlabel("抽样深度（百万 reads，log 轴）")
ax.set_ylabel("观测到的 OTU 数")
ax.set_ylim(0, 17000); ax.set_title("代表样本稀释曲线：20M 处仍在上升，未达饱和平台", loc="left",
             fontsize=12.5, fontweight="bold")
ax.legend(frameon=False, fontsize=9, loc="lower right")
fig.savefig(OUT / "fig2_rarefaction_curve.png")
plt.close(fig)

print("saved fig1, fig2")
print("target:", target)
