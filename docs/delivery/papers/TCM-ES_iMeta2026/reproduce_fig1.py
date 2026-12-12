"""复现 TCM-ES 论文 Figure 1 的可复现面板。

来源：figure_data/fig1.Rmd（作者提供的 source-data reproduction 脚本）。
面板：1B inset（药性 rank 密度）、1C（证候分布）、1D（外部方剂预测）、
      1E（方症距离）、1F（双向检索）、1G（距离-改善关联）。
1A 为框架示意图、1B 主图为 Illustrator 手绘，作者未 deposited 数值，故不复造。

所有数值来自 figure_data 原始 CSV，不改写、不补 Missing、不重新拟合 PCA。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.stats import gaussian_kde

from reproduce_common import (
    FD, OUT, DPI, PALETTE, GROUP_WIDTH, POINT_SIZE, POINT_ALPHA,
    read_table, nonnegative, save_figure,
)

# ----------------------------------------------------------------------------
# 1B inset：三类药性在 PC1/2/3 投影 rank 上的核密度（等权、Scott 带宽）
# ----------------------------------------------------------------------------
HERB_DENSITY_COLORS = {"Cold & Cool": "#00A6D6", "Mild": "#FFBE00", "Warm & Hot": "#D80027"}


def panel_1b() -> None:
    tables = {pc: read_table(FD / "1B" / f"{pc}.csv", ["rank"], ["herbs"])
              for pc in ("PC1", "PC2", "PC3")}
    groups = list(HERB_DENSITY_COLORS)
    ref = tables["PC1"].set_index("herbs").categories.sort_index()
    for pc, d in tables.items():
        if set(d.categories) != set(groups):
            raise ValueError(f"1B 药性类别异常: {pc}")
        if not d.set_index("herbs").categories.sort_index().equals(ref):
            raise ValueError(f"1B 各 PC 药材身份/药性不一致: {pc}")
    grid = np.linspace(min(d["rank"].min() for d in tables.values()),
                       max(d["rank"].max() for d in tables.values()), 512)
    densities = []
    for d in tables.values():
        for g in groups:
            v = d.loc[d.categories == g, "rank"].to_numpy(float)
            densities.append(gaussian_kde(v, bw_method="scott")(grid))
    ymax = 1.25 * max(densities[i].max() for i in range(len(densities)))

    fig, axes = plt.subplots(len(groups), len(tables), figsize=(13, 7), sharex=True, sharey=True)
    for col, pc in enumerate(("PC1", "PC2", "PC3")):
        d = tables[pc]
        for row, g in enumerate(groups):
            ax = axes[row, col]
            v = d.loc[d.categories == g, "rank"].to_numpy(float)
            kde = gaussian_kde(v, bw_method="scott")
            dens = kde(grid)
            color = HERB_DENSITY_COLORS[g]
            ax.fill_between(grid, 0, dens, color=color, alpha=0.9)
            ax.plot(grid, dens, color="#252525", linewidth=0.9)
            ax.plot(v, np.zeros(len(v)), "|", color=color, alpha=0.2, markersize=3)
            ax.text(0.98, 0.90, f"{g} (n={len(v)})", transform=ax.transAxes,
                    ha="right", va="top", fontsize=8)
            if col == 0:
                ax.set_ylabel("Density")
            if row == 0:
                ax.set_title(pc)
            if row == len(groups) - 1:
                ax.set_xlabel("Projection rank")
    axes[0, 0].set_ylim(0, ymax)
    axes[0, 0].set_xlim(grid.min(), grid.max())
    fig.suptitle("Herb-nature rank distributions across three principal components")
    save_figure(fig, "图1B_药性投影位次密度")


# ----------------------------------------------------------------------------
# 1C：7 类证候在 TCM-ES 前 3 主成分的分布（症状模式 / 方剂，上下两块）
# 实际 deposited 文件为中文标签两张表（各 1129 点），与 Rmd 里英文版表头不一致，
# 这里按实际文件适配；颜色沿用论文英文版配色，中文标签→英文一一映射。
# ----------------------------------------------------------------------------
SYNDROME_CN2EN = {
    "寒邪犯胃证": "Stomach Cold",
    "脾寒证": "Spleen Cold",
    "心热证": "Heart Heat",
    "肺热炽盛证": "Lung Heat",
    "肝血虚证": "Liver Blood deficiency",
    "肾气虚证": "Kidney Qi deficiency",
    "风邪袭表证": "Exterior wind",
}
SYNDROME_COLORS = {
    "Stomach Cold": "#0000FF", "Spleen Cold": "#6485F4", "Heart Heat": "#A00000",
    "Lung Heat": "#FF0000", "Liver Blood deficiency": "#FF9900",
    "Kidney Qi deficiency": "#008800", "Exterior wind": "#00C8D8",
}
PANELS_1C = [
    ("Symptom-pattern embedding", "syndrome_distribution_record_symptom_plot_data.csv", "s"),
    ("Formula embedding", "syndrome_distribution_record_herb_plot_data.csv", "o"),
]


def panel_1c() -> None:
    tabs = [read_table(FD / "1C" / path, ["PC1_scaled", "PC2_scaled", "PC3_scaled"], ["row_index"])
            for _, path, _ in PANELS_1C]
    for d in tabs:
        if set(d.syndrome) != set(SYNDROME_CN2EN):
            raise ValueError(f"1C 证候标签异常: {set(d.syndrome) ^ set(SYNDROME_CN2EN)}")
    lim = {pc: (min(d[f"{pc}_scaled"].min() for d in tabs),
                max(d[f"{pc}_scaled"].max() for d in tabs)) for pc in ("PC1", "PC2", "PC3")}
    fig = plt.figure(figsize=(9, 10))
    for idx, ((title, _, marker), d) in enumerate(zip(PANELS_1C, tabs), 1):
        ax = fig.add_subplot(2, 1, idx, projection="3d")
        for cn, en in SYNDROME_CN2EN.items():
            g = d.loc[d.syndrome == cn]
            ax.scatter(g.PC1_scaled, g.PC2_scaled, g.PC3_scaled,
                       s=POINT_SIZE, alpha=0.65, marker=marker,
                       facecolors="none", edgecolors=SYNDROME_COLORS[en],
                       label=f"{cn} / {en}")
        ax.set(xlabel="PC1", ylabel="PC2", zlabel="PC3",
               title=f"{title} (n={len(d)})",
               xlim=lim["PC1"], ylim=lim["PC2"], zlim=lim["PC3"])
        if idx == 1:
            ax.legend(loc="upper left", bbox_to_anchor=(1, 1), fontsize=7)
    save_figure(fig, "图1C_证候在TCMES的分布")


# ----------------------------------------------------------------------------
# 1D：TCM-PD 外部基准，9 个模型 P/R/F1 × k=5/10/20 分组柱状图
# ----------------------------------------------------------------------------
def panel_1d() -> None:
    metrics = [f"{m}@{k}" for m in ("P", "R", "F1") for k in (5, 10, 20)]
    d = read_table(FD / "1D" / "combined_comparsion.csv", metrics, ["Model"])
    if not ((d[metrics] >= 0) & (d[metrics] <= 1)).all().all():
        raise ValueError("1D 指标越界 [0,1]")
    fig, axes = plt.subplots(1, 3, figsize=(13, 5))
    width = GROUP_WIDTH / len(d)
    for ax, m, title in zip(axes, ("P", "R", "F1"), ("Precision", "Recall", "F1")):
        for i, (_, row) in enumerate(d.iterrows()):
            ax.bar(np.arange(3) + (i - (len(d) - 1) / 2) * width,
                   row[[f"{m}@{k}" for k in (5, 10, 20)]].to_numpy(float),
                   width=width, label=row.Display_model, color=PALETTE[i % len(PALETTE)])
        ax.set(xticks=range(3), xticklabels=[5, 10, 20],
               xlabel="Recommendation cutoff k", ylabel=title)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center", ncol=3, fontsize=7)
    fig.subplots_adjust(bottom=0.30)
    save_figure(fig, "图1D_外部方剂预测基准")


# ----------------------------------------------------------------------------
# 1E：三队列「已缓解 vs 未缓解/其他症状」的方剂-症状距离（小提琴+箱线）
# ----------------------------------------------------------------------------
COHORTS_1E = [
    ("COVID-19", "COVID.csv", ["mean_distance_alleviated", "mean_distance_unalleviated"], ["A", "U"]),
    ("General", "general.csv", ["prescription_symptoms_distance", "prescription_randomsymptoms_distance"], ["A", "U"]),
    ("Long COVID", "long_COVID.csv", ["prescription_symptoms_distance", "prescription_randomsymptoms_distance"], ["A", "O"]),
]


def panel_1e() -> None:
    colors = ["#FF9900", "#D8D8D8"]
    fig, axes = plt.subplots(1, len(COHORTS_1E), figsize=(10, 4), sharey=True)
    for ax, (title, path, cols, labels) in zip(axes, COHORTS_1E):
        d = read_table(FD / "1E" / path, cols)
        values = [d[c].to_numpy(float) for c in cols]
        for v in values:
            nonnegative(v)
        bodies = ax.violinplot(values, showextrema=False, bw_method="scott")
        for body, color in zip(bodies["bodies"], colors):
            body.set_facecolor(color)
            body.set_edgecolor("black")
            body.set_alpha(1)
        ax.boxplot(values, widths=0.2, showfliers=False, whis=1.5, patch_artist=True,
                   boxprops={"facecolor": "white", "edgecolor": "black"},
                   medianprops={"color": "black"})
        ax.set(xticks=[1, 2], xticklabels=labels, title=f"{title} (n={len(d)})")
    axes[0].set_ylabel("Embedding distance")
    axes[0].set_ylim(bottom=0)
    save_figure(fig, "图1E_方剂症状距离")


# ----------------------------------------------------------------------------
# 1F：双向集合检索 Hit@1/5/10（mean ± SEM）
# ----------------------------------------------------------------------------
RETRIEVAL_1F = [
    ("Initial symptom-pattern → formula", "initial_symptom_to_formula.csv", "Original", "derived"),
    ("Formula → alleviated symptom-pattern", "formula_to_alleviated_symptom.csv", "Original_encoder_set", "supplied"),
]
CUTOFFS = [1, 5, 10]
MODEL_COLORS = ["#007DB3", "#EFC45A", "#FF6548"]
DISPLAY_MODELS = ["TCM-ES", "Co-occurrence SVD", "Co-occurrence graph"]


def panel_1f() -> None:
    fig, axes = plt.subplots(2, 1, figsize=(7, 7), sharey=True)
    for ax, (title, path, tcmes_source, err_src) in zip(axes, RETRIEVAL_1F):
        metrics = [f"hit_at_{k}" for k in CUTOFFS]
        err_cols = [m + ("_sd" if err_src == "derived" else "_sem") for m in metrics]
        d = read_table(FD / "1F" / path, metrics + err_cols + ["n_repeats", "n_cases", "n_candidates"], ["Source"])
        order = [tcmes_source, "SVD baseline", "Graph baseline"]
        if set(d.Source) != set(order):
            raise ValueError(f"1F 模型名异常: {path}")
        if not ((d[metrics] >= 0) & (d[metrics] <= 1)).all().all():
            raise ValueError("1F Hit rate 越界")
        d = d.set_index("Source").loc[order]
        width = GROUP_WIDTH / len(d)
        for i, (source, row) in enumerate(d.iterrows()):
            vals = row[metrics].to_numpy(float)
            raw = row[err_cols].to_numpy(float)
            nonnegative(raw)
            errs = raw / np.sqrt(float(row.n_repeats)) if err_src == "derived" else raw
            ax.bar(np.arange(len(CUTOFFS)) + (i - (len(d) - 1) / 2) * width, vals,
                   yerr=errs, width=width, capsize=3, color=MODEL_COLORS[i], label=DISPLAY_MODELS[i])
        ax.set(xticks=range(len(CUTOFFS)), xticklabels=[f"Hit@{k}" for k in CUTOFFS],
               ylabel="Hit rate (mean ± SEM)", title=f"{title} (n={int(d.n_cases.iloc[0])})")
        ax.legend(fontsize=8, frameon=False, loc="upper left")
    save_figure(fig, "图1F_双向集合检索")


# ----------------------------------------------------------------------------
# 1G：within-formula 标准化距离 vs 已校正改善（描述性 OLS，不重建协变量模型）
# ----------------------------------------------------------------------------
def panel_1g() -> None:
    d = read_table(FD / "1G" / "1G.csv", ["within_formula_z_distance", "adjusted_improvement"], ["case_id"])
    x = d.within_formula_z_distance.to_numpy(float)
    y = d.adjusted_improvement.to_numpy(float)
    slope = np.sum((x - x.mean()) * (y - y.mean())) / np.sum((x - x.mean()) ** 2)
    intercept = y.mean() - slope * x.mean()
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.scatter(x, y, s=POINT_SIZE, alpha=POINT_ALPHA, color="#F39C12")
    xl = np.array([x.min(), x.max()])
    ax.plot(xl, intercept + slope * xl, color="#202020", linewidth=2,
            label=f"Descriptive OLS: slope = {slope:.3f}")
    ax.legend(frameon=False)
    ax.set(xlabel="Within-formula standardized distance", ylabel="Deposited adjusted improvement")
    save_figure(fig, "图1G_距离与改善关联")


def main() -> None:
    for fn in (panel_1b, panel_1c, panel_1d, panel_1e, panel_1f, panel_1g):
        print("[fig1]", fn.__name__)
        fn()


if __name__ == "__main__":
    main()
