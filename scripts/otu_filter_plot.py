# -*- coding: utf-8 -*-
"""OTU 筛选诊断图：4 面板 + 样本级保留率"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch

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

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "microbiome" / "OTU筛选_output"
OUT = ROOT / "data" / "microbiome" / "OTU筛选_output"
THR = 1e-4

tbl = pd.read_csv(DATA / "all_OTU_stat.csv")
mat = pd.read_xml if False else None
df_counts = pd.read_csv(DATA / "OTU_filtered_counts.txt", sep="\t")


def panel_label(ax, s):
    ax.text(-0.13, 1.06, s, transform=ax.transAxes, fontsize=14,
            fontweight="bold", va="top", ha="left", color="#1F2D3A")


# ---------------- Figure 1 ----------------
fig, axes = plt.subplots(2, 2, figsize=(12.4, 9.2))
fig.subplots_adjust(hspace=0.42, wspace=0.28)

# A: 筛选漏斗
ax = axes[0, 0]
n_all, n_keep = len(tbl), int(tbl.keep.sum())
bars = ax.bar(["原始 OTU", "筛选后 OTU"], [n_all, n_keep],
              color=[C_GREY, C_BLUE], width=0.52, edgecolor="white", linewidth=1.5)
for b, v in zip(bars, [n_all, n_keep]):
    ax.text(b.get_x() + b.get_width() / 2, v + n_all * 0.02, f"{v:,}",
            ha="center", va="bottom", fontsize=13, fontweight="bold",
            color="#1F2D3A")
ax.annotate("", xy=(1, n_keep + n_all * 0.10), xytext=(0, n_all * 1.0),
            arrowprops=dict(arrowstyle="-|>", color=C_RED, lw=1.8,
                            connectionstyle="arc3,rad=-0.25"))
ax.text(0.52, n_all * 0.62, f"剔除 {(n_all - n_keep):,}\n({(n_all - n_keep) / n_all * 100:.1f}%)",
        fontsize=11, color=C_RED, ha="center", va="center",
        bbox=dict(boxstyle="round,pad=0.35", fc="white", ec=C_RED, lw=1))
ax.set_ylim(0, n_all * 1.18)
ax.set_ylabel("OTU 数量")
ax.set_title("A  筛选前后 OTU 数量", loc="left", fontsize=12.5, fontweight="bold", pad=8)
panel_label(ax, "")

# B: 平均相对丰度分布
ax = axes[0, 1]
logv = np.log10(tbl.mean_rel_abund.clip(lower=1e-9))
bins = np.linspace(-9, 0, 46)
ax.hist(logv[tbl.keep], bins=bins, color=C_TEAL, alpha=0.95, label=f"保留 (n={n_keep})")
ax.hist(logv[~tbl.keep], bins=bins, color=C_GREY, alpha=0.95, label=f"剔除 (n={n_all - n_keep})")
ax.axvline(np.log10(THR), color=C_RED, ls="--", lw=1.8)
ax.annotate("阈值 0.01%\n(1e-4)", xy=(np.log10(THR), ax.get_ylim()[1] * 0.45),
            xytext=(-2.2, ax.get_ylim()[1] * 0.55),
            color=C_RED, fontsize=9.5, ha="left", va="center",
            arrowprops=dict(arrowstyle="-|>", color=C_RED, lw=1,
                            connectionstyle="arc3,rad=0.2"))
ax.set_xlabel("log$_{10}$(平均相对丰度)")
ax.set_ylabel("OTU 数量")
ax.set_title("B  平均相对丰度分布", loc="left", fontsize=12.5, fontweight="bold", pad=8)
ax.legend(frameon=False, fontsize=9.5, loc="upper left", bbox_to_anchor=(0.0, 0.98))

# C: 出现样本数分布
ax = axes[1, 0]
vc = tbl.n_present.value_counts().sort_index()
ax.bar(vc.index, vc.values, color=[C_GREY if i < 6.8 else C_BLUE for i in vc.index],
       width=0.85, edgecolor="white", linewidth=0.6)
ax.axvline(6.8, color=C_RED, ls="--", lw=1.8)
ax.text(7.6, vc.values.max() * 0.85, "阈值 6.8 个样本\n(0.2 × 34)", color=C_RED, fontsize=9.5, va="top")
ax.set_yscale("log")
ax.set_xlabel("出现该 OTU 的样本数")
ax.set_ylabel("OTU 数量 (log)")
ax.set_title("C  出现频次分布（34 个样本）", loc="left", fontsize=12.5, fontweight="bold", pad=8)

# D: 阈值敏感度
ax = axes[1, 1]
ths = np.logspace(-6, -2, 60)
kept = [(tbl.mean_rel_abund >= t).sum() for t in ths]
ax.semilogx(ths, kept, color=C_BLUE, lw=2.4)
ax.axvline(THR, color=C_RED, ls="--", lw=1.5)
ax.scatter([THR], [n_keep], s=70, color=C_RED, zorder=5, edgecolor="white", linewidth=1.2)
ax.annotate(f"0.01% → {n_keep} 个\n(占 reads 89.0%)", xy=(THR, n_keep),
            xytext=(THR * 3.2, n_keep * 2.4), fontsize=9.5, color=C_RED,
            arrowprops=dict(arrowstyle="-", color=C_RED, lw=1))
ax.set_xlabel("平均相对丰度阈值")
ax.set_ylabel("保留 OTU 数")
ax.set_title("D  阈值敏感度曲线", loc="left", fontsize=12.5, fontweight="bold", pad=8)

fig.suptitle("OTU 筛选诊断：34 个样本 · 16,383 个 OTU · 保留 591 个（3.6%）",
             fontsize=14.5, fontweight="bold", x=0.5, y=1.01)
fig.savefig(OUT / "fig1_OTU_filter_diagnosis.png")
plt.close(fig)

# ---------------- Figure 2: 样本级 reads 保留率 ----------------
raw = pd.read_excel(ROOT / "data" / "microbiome" / "OTU筛选.xlsx", sheet_name=0)
raw = raw.dropna(how="all")
raw = raw[raw.iloc[:, 0].notna()]
raw.columns = [str(c).strip() for c in raw.columns]
raw = raw.rename(columns={raw.columns[0]: "OTU"}).drop_duplicates("OTU").set_index("OTU")
raw = raw.apply(pd.to_numeric, errors="coerce").fillna(0.0)
kept_ids = df_counts["OTU"].tolist()
tot = raw.sum(axis=0)
keep_tot = raw.loc[kept_ids].sum(axis=0)
frac = (keep_tot / tot * 100)

fig, ax = plt.subplots(figsize=(11.6, 4.6))
order = frac.sort_values(ascending=False).index
x = np.arange(len(order))
ax.bar(x, frac.loc[order], color=C_TEAL, width=0.68, edgecolor="white", linewidth=0.8)
ax.axhline(frac.mean(), color=C_RED, ls="--", lw=1.4)
ax.text(len(order) - 0.4, frac.mean() + 0.6, f"平均 {frac.mean():.2f}%", color=C_RED,
        fontsize=9.5, ha="right")
ax.set_xticks(x)
ax.set_xticklabels(order, rotation=60, ha="right", fontsize=9)
ax.set_ylabel("保留 OTU 的 reads 占比 (%)")
ax.set_ylim(min(frac.min() - 3, 70), 100)
ax.set_title("筛选后各样本 reads 保留率（剔除低丰度 OTU 的测序信息损失）",
             loc="left", fontsize=12.5, fontweight="bold")
fig.savefig(OUT / "fig2_sample_reads_retention.png")
plt.close(fig)

print("saved:", OUT / "fig1_OTU_filter_diagnosis.png")
print("saved:", OUT / "fig2_sample_reads_retention.png")
print("min/max retention:", round(frac.min(), 2), round(frac.max(), 2))
