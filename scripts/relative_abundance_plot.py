# -*- coding: utf-8 -*-
"""相对丰度计算诊断图：群落组成 / 秩丰度 / 分布 / 累计贡献"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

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

OUT = Path(r"D:\kunai\data\相对丰度计算_output")
SRC = Path(__file__).resolve().parents[1] / "data/microbiome/相对丰度计算.xlsx"

C_BLUE, C_TEAL, C_SAND = "#2C6E8F", "#2E9E7E", "#E8B04B"
C_RED, C_GREY = "#D9534F", "#C9D6DF"

df = pd.read_excel(SRC, sheet_name=0).dropna(how="all")
df = df[df.iloc[:, 0].notna()]
df.columns = [str(c).strip() for c in df.columns]
df = df.rename(columns={df.columns[0]: "OTU"}).drop_duplicates("OTU").set_index("OTU")
mat = df.apply(pd.to_numeric, errors="coerce").fillna(0).round().astype(np.int64)
samples = list(mat.columns)
rel = mat.div(mat.sum(axis=0), axis=1)

# 统一按三样本平均丰度排序，取 Top 8
order = rel.mean(axis=1).sort_values(ascending=False).index
top = list(order[:8])
other = rel.loc[[i for i in rel.index if i not in top]].sum(axis=0)
palette = ["#4C78A8", "#F58518", "#54A24B", "#E45756", "#72B7B2",
           "#B279A2", "#EECA3B", "#9D755D"]

fig, axes = plt.subplots(2, 2, figsize=(12.2, 8.6))
fig.subplots_adjust(hspace=0.62, wspace=0.24, top=0.90)

# A 100% 堆叠柱
ax = axes[0, 0]
x = np.arange(len(samples))
bottom = np.zeros(len(samples))
for i, otu in enumerate(top):
    h = rel.loc[otu].values * 100
    ax.bar(x, h, bottom=bottom, color=palette[i], width=0.55,
           edgecolor="white", linewidth=1.2,
           label=f"{otu}（{rel.loc[otu].mean()*100:.1f}%）")
    bottom += h
ax.bar(x, other.values * 100, bottom=bottom, color=C_GREY, width=0.55,
       edgecolor="white", linewidth=1.2, label="其余 15,221 个 OTU")
for i, s in enumerate(samples):
    ax.text(i, rel.loc[top[0], s] * 100 / 2, f"{rel.loc[top[0], s]*100:.1f}%",
            ha="center", va="center", color="white", fontsize=11, fontweight="bold")
ax.set_xticks(x)
ax.set_xticklabels(samples, fontsize=11)
ax.set_ylim(0, 100)
ax.set_ylabel("相对丰度 (%)")
ax.set_title("A  群落组成（Top 8 OTU）", loc="left", fontsize=12.5, fontweight="bold", pad=8)
ax.legend(frameon=False, fontsize=7.6, loc="upper center", bbox_to_anchor=(0.5, -0.13),
          ncol=3, columnspacing=1.1, handlelength=1.1, handletextpad=0.5)

# B 秩丰度曲线
ax = axes[0, 1]
rank_colors = [C_BLUE, C_TEAL, C_SAND]
for s, c in zip(samples, rank_colors):
    v = rel[s][rel[s] > 0].sort_values(ascending=False).values
    ax.plot(np.arange(1, len(v) + 1), v, color=c, lw=1.6, label=s)
ax.set_xscale("log")
ax.set_yscale("log")
ax.set_xlabel("OTU 秩次（log）")
ax.set_ylabel("相对丰度（log）")
ax.set_yticks([1, 1e-1, 1e-2, 1e-3, 1e-4])
ax.set_title("B  秩丰度曲线", loc="left", fontsize=12.5, fontweight="bold", pad=8)
ax.legend(frameon=False, fontsize=9, loc="upper right")
ax.annotate("Top1 独占 75–84%", xy=(1, 0.8), xytext=(6, 0.35), fontsize=9, color=C_RED,
            arrowprops=dict(arrowstyle="-|>", color=C_RED, lw=1))

# C 相对丰度分布
ax = axes[1, 0]
bins = np.linspace(-7, 0, 40)
for s, c in zip(samples, rank_colors):
    v = rel[s][rel[s] > 0]
    ax.hist(np.log10(v), bins=bins, color=c, alpha=0.55, label=f"{s}（n={len(v):,}）")
ax.set_xlabel("log$_{10}$(相对丰度)")
ax.set_ylabel("OTU 数量")
ax.set_title("C  非零相对丰度分布", loc="left", fontsize=12.5, fontweight="bold", pad=8)
ax.legend(frameon=False, fontsize=9, loc="upper left")

# D 累计贡献曲线
ax = axes[1, 1]
ns = [1, 2, 3, 5, 8, 10, 15, 20, 30, 50, 100, 200, 500, 1000]
for s, c in zip(samples, rank_colors):
    v = rel[s].sort_values(ascending=False).values
    cum = np.cumsum(v)
    ax.plot(ns, cum[[n - 1 for n in ns]] * 100, marker="o", ms=4, lw=1.8, color=c, label=s)
ax.set_xscale("log")
ax.axhline(90, color=C_RED, ls="--", lw=1.2)
ax.text(1.15, 91.2, "90% 阈值", color=C_RED, fontsize=9)
ax.set_xlabel("贡献度最高的前 N 个 OTU（log）")
ax.set_ylabel("累计相对丰度 (%)")
ax.set_ylim(60, 101)
ax.set_title("D  Top-N 累计贡献", loc="left", fontsize=12.5, fontweight="bold", pad=8)
ax.legend(frameon=False, fontsize=9, loc="lower right")

fig.suptitle("相对丰度计算：3 个样本 · 15,229 个 OTU · 单样本 48,970 reads", fontsize=14,
             fontweight="bold", y=0.975)
fig.savefig(OUT / "fig1_relative_abundance.png")
plt.close(fig)
print("saved", OUT / "fig1_relative_abundance.png")
print("top8 mean%:", (rel.loc[top].mean(axis=1) * 100).round(2).to_dict())
print("others mean%:", round(other.mean() * 100, 2))
