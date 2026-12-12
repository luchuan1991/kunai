"""数值变量统计描述：对齐 Zstats「数值变量统计描述」的五个页签。

页签与实现
----------
| 界面页签 | 本模块产出 |
|----------|-----------|
| 正态性检验 | ``normality`` 表：Shapiro-Wilk（首选）、Lilliefors 校正 K-S、D'Agostino、Anderson-Darling |
| 直方图 Histogram | ``figures/hist_*.png``（带正态密度线） |
| 箱式图 Boxplot | ``figures/box_*.png``（可选择分组） |
| QQ 图 Q-Q plot | ``figures/qq_*.png`` |
| 描述性统计分析 | ``describe`` 表（总体）+ ``by_group`` 表（分组） |

为什么要 Lilliefors
------------------
普通 K-S 检验假设均值/标准差已知，实际是用样本估计的；直接套 K-S 会**严重高估 P 值**
（该拒绝不拒绝）。Lilliefors 用模拟的零分布校正，与 R ``nortest::lillie.test`` 同口径。
本模块同时保留渐近 K-S P 作参考，但**判定以 Shapiro + Lilliefors 为主**。

判定规则
--------
* 三法（Shapiro / D'Agostino / Anderson-Darling）多数票
* 偏度绝对值 >1 直接判偏态
* n>5000 时 Shapiro 过度敏感，自动改用 D'Agostino + Lilliefors
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import fmt_p, style
from ..core.result import Result
from .common import desc_continuous, is_continuous, lilliefors_test, normality_multi

PLOT_KINDS = ("hist", "box", "qq")


def describe_data(
    df: pd.DataFrame,
    vars: list[str] | None = None,
    run: RunContext | None = None,
    plot: bool = True,
    max_plots: int = 6,
    by: str | None = None,
    plots: tuple[str, ...] | list[str] = PLOT_KINDS,
    n_sim: int = 500,
) -> Result:
    """输出描述表 + 正态性表（+ 分组描述表），并按需求画直方图/箱式图/QQ 图。

    参数
    ----
    vars
        要体检的列；默认全部列。
    by
        分组变量（可选）。给出后额外生成 ``by_group`` 描述表，箱式图按组排列。
    plots
        需要哪些图：``hist``（直方图）、``box``（箱式图）、``qq``（Q-Q 图）；
        传空元组则不画图。
    max_plots
        每类图最多覆盖几个变量（每图 4 格），避免 100 列变量刷出 25 张图。
    n_sim
        Lilliefors 检验的模拟次数；0 表示跳过（大表可关掉加速）。
    """
    cols = [v for v in (vars or list(df.columns)) if v in df.columns]
    if not cols:
        raise ValueError("没有可描述的变量")
    if by is not None and by not in df.columns:
        raise KeyError(f"分组列 {by} 不存在")
    if by:
        cols = [c for c in cols if c != by]
    bad = [p for p in plots if p not in PLOT_KINDS]
    if bad:
        raise ValueError(f"plots 只能取 {PLOT_KINDS}，收到 {bad}")

    res = Result.create("数值变量统计描述", run, n_rows=int(len(df)), n_vars=len(cols),
                        group=by or "无")
    rows: list[dict] = []
    norm_rows: list[dict] = []
    by_rows: list[dict] = []
    cont_cols: list[str] = []

    for v in cols:
        s = df[v]
        miss = int(s.isna().sum())
        if is_continuous(s):
            d = desc_continuous(s)
            nm = normality_multi(s)
            cont_cols.append(v)
            rows.append({
                "变量": v, "类型": "连续", "n": d["n"], "缺失": miss,
                "均值": round(d["mean"], 2), "SD": round(d["sd"], 2),
                "中位数": round(d["median"], 2),
                "P25": round(d["q1"], 2), "P75": round(d["q3"], 2),
                "最小值": round(d["min"], 2), "最大值": round(d["max"], 2),
                "偏度": round(nm["skew"], 2), "峰度": round(nm["kurtosis"], 2),
            })
            lf_p = float("nan")
            if n_sim and int(s.notna().sum()) >= 4:
                _, lf_p = lilliefors_test(pd.to_numeric(s, errors="coerce").dropna(),
                                          n_sim=n_sim)
            norm_rows.append({
                "变量": v, "n": nm["n"],
                "Shapiro P": fmt_p(nm["shapiro_p"]),
                "Lilliefors P": fmt_p(lf_p) if lf_p == lf_p else "-",
                "D'Agostino P": fmt_p(nm["dagostino_p"]),
                "Anderson-Darling": round(nm["ad_stat"], 3),
                "AD P": fmt_p(nm["ad_p"]),
                "K-S P（渐近）": fmt_p(nm["ks_p"]),
                "偏度": round(nm["skew"], 2),
                "判定": nm["judge"],
                "建议描述": "mean±SD" if nm["judge"] == "近似正态" else "median(P25–P75)",
            })
            if by:
                groups = df[by].astype("string")
                levels = sorted(groups.dropna().unique().tolist())
                by_rows.append(_group_row(v, "总体", s))
                for lv in levels:
                    by_rows.append(_group_row(v, str(lv), s[groups == lv]))
        else:
            sv = s.astype("string")
            vc = sv.value_counts(dropna=False)
            top = vc.head(1)
            rows.append({
                "变量": v, "类型": "分类", "n": int(sv.notna().sum()), "缺失": miss,
                "均值": None, "SD": None, "中位数": None, "P25": None, "P75": None,
                "最小值": None, "最大值": None, "偏度": None, "峰度": None,
                "水平数": int(sv.nunique(dropna=True)),
                "最常见": f"{top.index[0]}（{int(top.iloc[0])}）" if len(top) else "-",
            })

    main = pd.DataFrame(rows)
    res.add_table("describe", main)
    if norm_rows:
        nt = pd.DataFrame(norm_rows)
        res.add_table("normality", nt)
        n_normal = sum(1 for r in norm_rows if r["判定"] == "近似正态")
        res.add_metric("n_continuous", len(norm_rows))
        res.add_metric("n_normal", n_normal)
        res.add_text(
            f"连续变量 {len(norm_rows)} 个，其中 {n_normal} 个近似正态（可用 mean±SD 与 t 检验）；"
            "其余建议 median(P25–P75) 与秩和检验。"
        )
        res.add_text(
            "正态性以 Shapiro-Wilk（首选）与 Lilliefors 校正 K-S 为主，"
            "D'Agostino/Anderson-Darling 为辅，偏度绝对值>1 直接判偏态；"
            "渐近 K-S P 未校正参数估计，仅作参考。"
        )
    res.add_metric("n_missing_cells", int(df[cols].isna().sum().sum()))

    if by and by_rows:
        res.add_table("by_group", pd.DataFrame(by_rows))
        res.add_text(f"按 {by} 分组的描述统计见 by_group 表（每组 n、均值±SD、中位数与四分位数）。")

    if plot and cont_cols and plots:
        chosen = cont_cols[:max_plots]
        if "hist" in plots:
            _plot_grid(df, chosen, "hist", res)
        if "box" in plots:
            _plot_box(df, chosen, by, res)
        if "qq" in plots:
            _plot_grid(df, chosen, "qq", res)

    res.save()
    return res


def _group_row(v: str, label: str, s: pd.Series) -> dict:
    d = desc_continuous(s)
    if d.get("n", 0) == 0:
        return {"变量": v, "组别": label, "n": 0}
    return {
        "变量": v, "组别": label, "n": d["n"],
        "均值": round(d["mean"], 2), "SD": round(d["sd"], 2),
        "中位数": round(d["median"], 2),
        "P25": round(d["q1"], 2), "P75": round(d["q3"], 2),
        "最小值": round(d["min"], 2), "最大值": round(d["max"], 2),
    }


def _plot_grid(df: pd.DataFrame, cols: list[str], kind: str, res: Result) -> None:
    """直方图 / Q-Q 图：每张图最多 4 格（2 列）。"""
    plt = style()
    per_fig = 4
    for start in range(0, len(cols), per_fig):
        chunk = cols[start:start + per_fig]
        fig, axes = plt.subplots(len(chunk), 2, figsize=(10, 2.6 * len(chunk)), squeeze=False)
        for i, c in enumerate(chunk):
            v = pd.to_numeric(df[c], errors="coerce").dropna().to_numpy(dtype=float)
            ax = axes[i, 0]
            ax.hist(v, bins=min(20, max(5, int(np.sqrt(v.size)))), color="#8fb3ff",
                    edgecolor="white", density=True)
            if v.size > 1 and v.std(ddof=1) > 0:
                grid = np.linspace(v.min(), v.max(), 200)
                dens = np.exp(-((grid - v.mean()) ** 2) / (2 * v.var(ddof=1))) / np.sqrt(
                    2 * np.pi * v.var(ddof=1))
                ax.plot(grid, dens, color="#eb2f96", lw=1.4)
            ax.set_title(f"{c}（偏度 {pd.Series(v).skew():.2f}）")
            ax.set_ylabel("密度")

            ax = axes[i, 1]
            from scipy import stats as st

            st.probplot(v, dist="norm", plot=ax)
            ax.get_lines()[0].set_markersize(3)
            ax.get_lines()[1].set_color("#eb2f96")
            ax.set_title(f"{c} Q-Q")
        fig.tight_layout()
        res.add_figure(fig, f"{kind}_{start // per_fig + 1}")
        plt.close(fig)


def _plot_box(df: pd.DataFrame, cols: list[str], by: str | None, res: Result) -> None:
    """箱式图：有分组变量时分组建箱，否则每个变量一个箱。"""
    plt = style()
    per_fig = 4
    groups = df[by].astype("string") if by else None
    levels = sorted(groups.dropna().unique().tolist()) if groups is not None else ["全部"]
    for start in range(0, len(cols), per_fig):
        chunk = cols[start:start + per_fig]
        fig, axes = plt.subplots(len(chunk), 1, figsize=(6.4, 2.4 * len(chunk)), squeeze=False)
        for i, c in enumerate(chunk):
            ax = axes[i, 0]
            data, labels = [], []
            for lv in levels:
                s = df.loc[groups == lv, c] if groups is not None else df[c]
                v = pd.to_numeric(s, errors="coerce").dropna().to_numpy(dtype=float)
                if v.size:
                    data.append(v)
                    labels.append(f"{lv}\nn={v.size}")
            if not data:
                continue
            bp = ax.boxplot(data, patch_artist=True, widths=0.55,
                            medianprops={"color": "#eb2f96", "lw": 1.4})
            for patch in bp["boxes"]:
                patch.set_facecolor("#c7d7ff")
                patch.set_edgecolor("#2f54eb")
            ax.set_xticks(range(1, len(labels) + 1), labels)
            ax.set_title(c)
        fig.tight_layout()
        res.add_figure(fig, f"box_{start // per_fig + 1}")
        plt.close(fig)
