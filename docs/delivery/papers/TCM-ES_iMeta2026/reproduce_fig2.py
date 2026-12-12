"""复现 TCM-ES 论文 Figure 2 的可复现面板。

来源：figure_data/fig2.Rmd（作者提供的 source-data reproduction 脚本）。
面板：2A（GO 模块在 PC 上的暴露）、2B–E（TCM-ES 距离与 PPI 网络一致性）、
      2F（疾病 kNN 网络）。2G 为知识图谱手绘图，作者未 deposited 数值，不复造。

统计量口径严格照作者脚本：分箱点 ± supplied SEM；趋势为分箱均值的 OLS +
Student-t 95%CI；蛋白置换对照为「跨置换均值的样本 SD (ddof=1)」，与观测 SEM
是两种不同误差定义，图中分别标注。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.stats import t

from reproduce_common import (
    FD, OUT, DPI, PALETTE, GROUP_WIDTH, POINT_SIZE,
    read_table, nonnegative, save_figure,
)

# ----------------------------------------------------------------------------
# 2A：GO 模块在 PC1/2/3 上的列份额（观测 repeat 均值±SD；置换均值±SD）
# 作者原脚本对 5 个 top_k 全画，这里按 top_k 分别出图，避免混叠
# ----------------------------------------------------------------------------
def _shares_chart(data, mean_col, sd_col, title, outname, modules_order=None):
    modules = modules_order or list(data.module.unique())
    pcs = sorted(data.pc.unique())
    fig, ax = plt.subplots(figsize=(7, 4))
    width = GROUP_WIDTH / len(modules)
    for i, module in enumerate(modules):
        rows = data.loc[data.module == module].set_index("pc").loc[pcs]
        nonnegative(rows[sd_col])
        ax.bar(np.arange(len(pcs)) + (i - (len(modules) - 1) / 2) * width,
               rows[mean_col], yerr=rows[sd_col], width=width, capsize=3, label=module,
               color=PALETTE[i % len(PALETTE)])
    ax.set(xticks=range(len(pcs)), xticklabels=[f"PC{pc}" for pc in pcs],
           ylabel="Column share (mean ± SD)", title=title)
    ax.legend(fontsize=8)
    save_figure(fig, outname)


def panel_2a() -> None:
    obs = read_table(FD / "2A" / "repeat_go_module_axis_mean_sd_by_topk.csv",
                     ["top_k", "pc", "repeat_mean_column_share", "repeat_sd_column_share"],
                     ["top_k", "module", "pc"])
    null = read_table(FD / "2A" / "permutation_axis_summary.csv",
                      ["top_k", "pc", "mean_column_share", "sd_column_share"],
                      ["source", "top_k", "module", "pc"])
    # 论文主图取 top_k=200（与置换摘要一致），其余 top_k 作敏感性另出一张汇总
    for k, group in obs.groupby("top_k", sort=True):
        _shares_chart(group, "repeat_mean_column_share", "repeat_sd_column_share",
                      f"Observed repeats; top-k={k}", f"图2A_观测GO模块_top{k}")
    for (source, k), group in null.groupby(["source", "top_k"], sort=True):
        _shares_chart(group, "mean_column_share", "sd_column_share",
                      f"{source}; top-k={k}", f"图2A_置换GO模块_{source}_top{k}")


# ----------------------------------------------------------------------------
# 2B–E：分箱一致性 + OLS/t-CI；蛋白组柱状 + 置换对照（ddof=1）
# ----------------------------------------------------------------------------
CONFIDENCE = 0.95
TREND_GRID = 200
PERMUTATION_COLOR = "#888888"


def _bin_trend(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    if len(x) < 3 or len(x) != len(y) or not np.isfinite(np.r_[x, y]).all():
        raise ValueError("OLS 需要至少 3 个有限分箱")
    sxx = np.sum((x - x.mean()) ** 2)
    if sxx <= 0:
        raise ValueError("OLS 需要分箱 x 有变异")
    slope = np.sum((x - x.mean()) * (y - y.mean())) / sxx
    intercept = y.mean() - slope * x.mean()
    dof = len(x) - 2
    mse = np.sum((y - intercept - slope * x) ** 2) / dof
    grid = np.linspace(x.min(), x.max(), TREND_GRID)
    fitted = intercept + slope * grid
    se = np.sqrt(mse * (1 / len(x) + (grid - x.mean()) ** 2 / sxx))
    delta = t.ppf((1 + CONFIDENCE) / 2, dof) * se
    return grid, fitted, fitted - delta, fitted + delta, slope


def _protein_null_summary(data):
    if data.empty or data.duplicated(["permutation", "group_id"]).any():
        raise ValueError("置换蛋白数据空或重复")
    matrix = data.pivot(index="permutation", columns="group_id", values="mean")
    if matrix.isna().any().any() or len(matrix) < 2:
        raise ValueError("置换需≥2个完整且分组一致的重复")
    rows = []
    for gid, g in data.groupby("group_id", sort=True):
        rows.append({"group_id": gid, "ppi_group": str(g.ppi_group.iloc[0]),
                     "null_mean": float(g["mean"].mean()),
                     "null_sd": float(g["mean"].std(ddof=1)), "n_perm": len(g)})
    return pd.DataFrame(rows)


def panel_2be() -> None:
    bins = read_table(FD / "2B–E" / "B–D_observed_module_percentile_binned_data.csv",
                      ["bin_id", "x_mean", "y_mean", "y_sem", "count"],
                      ["model", "analysis", "bin_id"])
    protein = read_table(FD / "2B–E" / "E_observed_protein_percentile_group_data.csv",
                         ["group_id", "mean", "sem", "count"], ["model", "analysis", "group_id"])
    perm = read_table(FD / "2B–E" / "E_permutation_protein_group_data.csv",
                      ["group_id", "mean", "sem"], ["permutation", "group_id"])
    null = _protein_null_summary(perm)

    analyses = ["herb_herb", "disease_disease", "disease_herb"]
    fig, axes = plt.subplots(1, 4, figsize=(16, 4))
    d = bins.loc[bins.model == "main"]
    for ax, analysis in zip(axes[:3], analyses):
        g = d.loc[d.analysis == analysis].sort_values("bin_id")
        nonnegative(g.y_sem)
        ax.errorbar(g.x_mean, g.y_mean, yerr=g.y_sem, fmt="o", capsize=2)
        grid, mean, lo, hi, slope = _bin_trend(g.x_mean, g.y_mean)
        ax.plot(grid, mean, label=f"OLS fit (slope={slope:.3f})")
        ax.fill_between(grid, lo, hi, alpha=0.2)
        ax.set(title=analysis, xlabel="Within-model distance percentile",
               ylabel="Standardized PPI separation")
        ax.legend(fontsize=7, frameon=False)
    dp = protein.loc[protein.model == "main"].sort_values("group_id")
    nonnegative(dp["sem"])
    ctrl = null.set_index("group_id").loc[dp.group_id].reset_index()
    if ctrl.ppi_group.tolist() != dp.ppi_group.astype(str).tolist():
        raise ValueError("观测与置换 PPI 组标签不一致")
    pos = np.arange(len(dp))
    axes[3].bar(pos, dp["mean"], yerr=dp["sem"], capsize=3, label="Observed mean ± SEM",
                color=PALETTE[0])
    axes[3].errorbar(pos, ctrl.null_mean, yerr=ctrl.null_sd, color=PERMUTATION_COLOR,
                     fmt="o-", markersize=3, capsize=3, linewidth=1,
                     label="Permutation mean ± SD")
    axes[3].set(xticks=pos, xticklabels=dp.ppi_group.astype(str),
                title="protein_protein", xlabel="PPI shortest-path group",
                ylabel="Embedding distance percentile")
    axes[3].legend(fontsize=7, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.20))
    fig.suptitle("main model — TCM-ES / PPI concordance")
    save_figure(fig, "图2B-E_TCMES与PPI一致性")

    # 置换包络（模块）独立一张
    nulld = read_table(FD / "2B–E" / "B–D_permutation_module_reference_envelopes.csv",
                       ["bin_id", "x_mean", "null_mean", "null_q025", "null_q975"],
                       ["analysis", "bin_id"])
    fig, axes = plt.subplots(1, nulld.analysis.nunique(), figsize=(12, 4))
    for ax, (analysis, g) in zip(np.atleast_1d(axes), nulld.groupby("analysis", sort=False)):
        g = g.sort_values("bin_id")
        if (g.null_q025 > g.null_q975).any():
            raise ValueError("置换分位数反序")
        ax.plot(g.x_mean, g.null_mean, color=PERMUTATION_COLOR)
        ax.fill_between(g.x_mean, g.null_q025, g.null_q975, alpha=0.2, color=PERMUTATION_COLOR)
        ax.set(title=analysis, xlabel="Within-model distance percentile",
               ylabel="Null standardized PPI separation")
    save_figure(fig, "图2B-D_置换包络")


# ----------------------------------------------------------------------------
# 2F：疾病 kNN 网络（186 边；灰=共享基因/症状，红=无共享；宽度随 Weight）
# ----------------------------------------------------------------------------
def panel_2f() -> None:
    import networkx as nx
    from matplotlib.lines import Line2D
    d = read_table(FD / "2F" / "2F.csv", ["Weight"])
    keys = [tuple(sorted((a, b))) for a, b in zip(d.Node1, d.Node2)]
    if len(set(keys)) != len(keys) or (d.Node1 == d.Node2).any():
        raise ValueError("2F 存在重复无向边或自环")
    g = nx.Graph()
    for a, b, w, flag in d.itertuples(index=False, name=None):
        g.add_edge(a, b, weight=float(w), overlap=bool(flag))
    pos = nx.spring_layout(g, seed=42, iterations=200, weight=None)
    labels = {n: str(i) for i, n in enumerate(sorted(g.nodes), 1)}
    w_min, w_max = 0.6, 1.8
    values = d.Weight.to_numpy(float)
    span = values.max() - values.min()
    widths = (np.full(len(values), (w_min + w_max) / 2) if span == 0
              else w_min + (w_max - w_min) * (values - values.min()) / span)
    fig, ax = plt.subplots(figsize=(12, 10))
    nx.draw_networkx_nodes(g, pos, node_size=120, node_color="#dce9f3", ax=ax)
    nx.draw_networkx_labels(g, pos, labels=labels, font_size=6, ax=ax)
    edges = list(g.edges())
    ew = dict(zip(edges, widths))
    colors = ["#929292" if g[a][b]["overlap"] else "#E53935" for a, b in edges]
    nx.draw_networkx_edges(g, pos, edgelist=edges, edge_color=colors,
                           width=[ew[e] for e in edges], style="solid", ax=ax)
    handles = [Line2D([0], [0], color=c, label=l) for c, l in
               [("#929292", "Shared genes or symptoms"), ("#E53935", "No shared genes or symptoms")]]
    for val in np.linspace(values.min(), values.max(), 3):
        w = w_min + (w_max - w_min) * (val - values.min()) / span if span else (w_min + w_max) / 2
        handles.append(Line2D([0], [0], color="#505050", linewidth=w, label=f"Weight {val:.3f}"))
    ax.legend(handles=handles, loc="upper left", frameon=False)
    ax.set_title(f"{g.number_of_nodes()} nodes; {g.number_of_edges()} deposited edges")
    ax.axis("off")
    save_figure(fig, "图2F_疾病关系网络")


def main() -> None:
    for fn in (panel_2a, panel_2be, panel_2f):
        print("[fig2]", fn.__name__)
        fn()


if __name__ == "__main__":
    main()
