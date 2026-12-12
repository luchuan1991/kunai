"""率的标准化：两组年龄结构不同，粗率没法直接比。

核心问题
--------
"甲医院死亡率 3.1%，乙医院 2.4%，所以甲医院更差？"
如果甲医院收治的老年人更多，这个结论就反了。**率的标准化**就是把两组的
年龄/性别构成拉平到同一个"标准人口"上再比。

两种方法，用途不同
------------------
* **直接标准化**：有各层的**实际率**，乘标准人口权重加权。
  适合"我们自己的数据，两组对比"。结果单位是率，直观。
* **间接标准化（SMR）**：只有各层人数，用**外部标准率**算期望发病数，
  ``SMR = 实际数 / 期望数``。适合与外部人群（全省、全国）比较。
  SMR 的 95%CI 用 Poisson 精确法（不是正态近似），小样本也稳。

本模块同时输出：分层率表、粗率、标化率（直接）、SMR（间接）、两指标之比。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from ..core.validate import require_columns


def _level_key(v):
    t = str(v).strip()
    import re

    m = re.search(r"-?\d+(?:\.\d+)?", t)
    return (0, float(m.group())) if m else (1, t)


def rate_standardization(
    df: pd.DataFrame,
    cases: str,
    population: str,
    strata: str | None = None,
    group: str | None = None,
    std_pop: dict | list | None = None,
    std_rate: dict | list | None = None,
    run: RunContext | None = None,
    method: str = "both",
    per: int = 1000,
    year: str | None = None,
    xlabel: str | None = None,
    ylabel: str | None = None,
    title: str | None = None,
    plot: bool = True,
) -> Result:
    """粗率、直接标化率、间接标化率（SMR）一次算齐。

    参数
    ----
    cases / population
        每层的发病（死亡）数与人口数（或人年）。**一行一层**，不是个体数据。
    strata
        分层变量（如年龄组）。不给则视为单层（只能算粗率）。
    group
        分组变量（如医院/地区）。给出则比较各组标化率。
    std_pop
        标准人口构成，``{"0-14": 3000, "15-64": 20000, ...}`` 或与层顺序一致的列表。
        不给则用本数据合计人群作为"内标化"权重（比较两组时常用）。
    std_rate
        外部标准率（每 ``per`` 人），用于间接标准化；不给则用本数据总体粗率。
    per
        率的单位，默认每 1000 人。
    """
    if method not in {"direct", "indirect", "both"}:
        raise ValueError("method 只能是 direct / indirect / both")
    require_columns(df, [cases, population] + ([strata] if strata else [])
                    + ([group] if group else []), "率的标准化")
    data = df.copy()
    data[cases] = pd.to_numeric(data[cases], errors="coerce")
    data[population] = pd.to_numeric(data[population], errors="coerce")
    data = data.dropna(subset=[cases, population])
    data = data[data[population] > 0]
    if data.empty:
        raise ValueError("没有有效的人口/病例数据")

    groups = sorted(data[group].astype("string").unique().tolist()) if group else ["总体"]
    if group:
        data[group] = data[group].astype("string")
    if strata:
        data[strata] = data[strata].astype("string")
        levels = sorted(data[strata].unique().tolist(), key=_level_key)
    else:
        data["_all"] = "全部"
        strata = "_all"
        levels = ["全部"]

    res = Result.create("率的标准化", run, method=method, per=per, n_groups=len(groups))

    # ---- 分层表 ----
    strata_rows = []
    for g in groups:
        sub = data if g == "总体" and not group else data[data[group] == g]
        for lv in levels:
            s = sub[sub[strata] == lv]
            if s.empty:
                continue
            c, p = float(s[cases].sum()), float(s[population].sum())
            rate = per * c / p if p > 0 else float("nan")
            ci_low, ci_high = _poisson_ci(c, p, per)
            strata_rows.append({
                "组别": g, "分层": lv, "病例数": int(c), "人口数": int(p),
                f"率(/{per})": round(rate, 2),
                "95%CI": f"{ci_low:.2f}–{ci_high:.2f}",
            })
    strata_df = pd.DataFrame(strata_rows)
    res.add_table("strata_rates", strata_df)

    # ---- 标准人口权重 ----
    if std_pop is None:
        tot = data.groupby(strata)[population].sum()
        weights = {lv: float(tot.get(lv, 0)) for lv in levels}
        pop_source = "本数据合计人口（内标化）"
    elif isinstance(std_pop, dict):
        weights = {lv: float(std_pop.get(lv, 0)) for lv in levels}
        pop_source = "外部标准人口"
    else:
        weights = {lv: float(v) for lv, v in zip(levels, std_pop, strict=False)}
        pop_source = "外部标准人口"
    wsum = sum(weights.values())
    if wsum <= 0:
        raise ValueError("标准人口权重之和为 0，请检查 std_pop 与分层标签是否对应")
    w = {k: v / wsum for k, v in weights.items()}

    # ---- 外部标准率 ----
    overall_rate = per * float(data[cases].sum()) / float(data[population].sum())
    if std_rate is None:
        rate_ref = {lv: overall_rate for lv in levels}
        rate_source = "本数据总体粗率"
    elif isinstance(std_rate, dict):
        rate_ref = {lv: float(std_rate.get(lv, overall_rate)) for lv in levels}
        rate_source = "外部标准率"
    else:
        rate_ref = {lv: float(v) for lv, v in zip(levels, std_rate, strict=False)}
        rate_source = "外部标准率"

    # ---- 各组标化 ----
    rows = []
    for g in groups:
        sub = data if g == "总体" and not group else data[data[group] == g]
        tot_c = float(sub[cases].sum())
        tot_p = float(sub[population].sum())
        crude = per * tot_c / tot_p if tot_p > 0 else float("nan")
        crude_lo, crude_hi = _poisson_ci(tot_c, tot_p, per)

        direct = float("nan"), float("nan"), float("nan")
        if method in {"direct", "both"}:
            vals, var = 0.0, 0.0
            for lv in levels:
                s = sub[sub[strata] == lv]
                if s.empty:
                    continue
                c, p = float(s[cases].sum()), float(s[population].sum())
                r = c / p if p > 0 else 0.0
                vals += w[lv] * r
                var += w[lv] ** 2 * (r * (1 - r) / p if p > 0 else 0.0)
            d_rate = per * vals
            se = per * np.sqrt(max(var, 0))
            direct = (d_rate, d_rate - 1.96 * se, d_rate + 1.96 * se)

        smr = float("nan"), float("nan"), float("nan")
        if method in {"indirect", "both"}:
            obs, exp = 0.0, 0.0
            for lv in levels:
                s = sub[sub[strata] == lv]
                if s.empty:
                    continue
                c, p = float(s[cases].sum()), float(s[population].sum())
                obs += c
                exp += p * rate_ref[lv] / per
            if exp > 0:
                smr_val = obs / exp
                lo, hi = _smr_ci(obs, exp)
                smr = (smr_val, lo, hi)

        row = {
            "组别": g, "病例数": int(tot_c), "人口数": int(tot_p),
            f"粗率(/{per})": round(crude, 2),
            "粗率95%CI": f"{crude_lo:.2f}–{crude_hi:.2f}",
        }
        if method in {"direct", "both"}:
            row[f"标化率(/{per})"] = round(direct[0], 2)
            row["标化率95%CI"] = f"{direct[1]:.2f}–{direct[2]:.2f}"
        if method in {"indirect", "both"}:
            row["SMR"] = round(smr[0], 3) if smr[0] == smr[0] else "-"
            row["SMR 95%CI"] = f"{smr[1]:.2f}–{smr[2]:.2f}" if smr[0] == smr[0] else "-"
        rows.append(row)

    summary = pd.DataFrame(rows)
    res.add_table("standardized", summary)
    res.add_metric("standard_population", pop_source)
    res.add_metric("reference_rate", rate_source)

    # ---- 两组比较：标化率比 ----
    if len(groups) == 2 and method in {"direct", "both"}:
        a, b = summary.iloc[0], summary.iloc[1]
        if a[f"标化率(/{per})"] and b[f"标化率(/{per})"]:
            ratio = float(a[f"标化率(/{per})"] / b[f"标化率(/{per})"]) if b[f"标化率(/{per})"] else float("nan")
            # 近似 CI：各率相对 SE 由 CI 宽度反推
            se_a = (float(a["标化率95%CI"].split("–")[1]) - float(a["标化率95%CI"].split("–")[0])) / 3.92
            se_b = (float(b["标化率95%CI"].split("–")[1]) - float(b["标化率95%CI"].split("–")[0])) / 3.92
            se_ln = np.sqrt((se_a / a[f"标化率(/{per})"]) ** 2 + (se_b / b[f"标化率(/{per})"]) ** 2)
            lo, hi = float(np.exp(np.log(ratio) - 1.96 * se_ln)), float(np.exp(np.log(ratio) + 1.96 * se_ln))
            res.add_table("rate_ratio", pd.DataFrame([{
                "比较": f"{groups[0]} / {groups[1]}", "标化率比": round(ratio, 3),
                "95%CI": f"{lo:.3f}–{hi:.3f}",
                "P值": float(2 * st.norm.sf(abs(np.log(ratio) / se_ln))) if se_ln > 0 else float("nan"),
            }]))
            res.add_text(f"标化率比 {groups[0]}/{groups[1]}={ratio:.2f}（95%CI {lo:.2f}–{hi:.2f}）。")

    res.add_text(
        f"直接法用{pop_source}加权，间接法用{rate_source}计算期望数；SMR 置信区间为 Poisson 精确法。"
    )
    if strata == "_all":
        res.warn("未指定分层变量，只能得到粗率；标准化至少需要年龄或性别分层")
    if method == "direct" and any(
        float(data[data[strata] == lv][population].sum()) < 20 for lv in levels
    ):
        res.warn("某些层人口数很小，直接标化率不稳定，建议合并层或改用间接法")

    if plot and strata != "_all" and len(groups) <= 3:
        _plot(strata_df, levels, groups, per, res)

    # ---- 趋势：按年份算同一标准人口的标化率（界面「趋势数据」「折线图」）----
    if year and year in data.columns:
        from ..core.io import style as _style

        yrows = []
        for yv in sorted(pd.unique(data[year].astype("string").dropna())):
            sub_y = data[data[year].astype("string") == yv]
            for g in groups:
                sub_g = (sub_y if (g == "总体" and not group)
                         else sub_y[sub_y[group] == g])
                if sub_g.empty:
                    continue
                est, var = 0.0, 0.0
                ok = True
                for lv in levels:
                    sl = sub_g[sub_g[strata] == lv]
                    c = float(sl[cases].sum())
                    p_ = float(sl[population].sum())
                    if p_ <= 0:
                        ok = False
                        break
                    est += w[lv] * per * c / p_
                    var += (w[lv] ** 2) * (per ** 2) * c / (p_ ** 2)
                if not ok:
                    continue
                se_ = float(np.sqrt(max(var, 0)))
                yrows.append({
                    str(year): str(yv), "组别": g,
                    f"标化率(/{per})": round(est, 2),
                    "95%CI": f"{est - 1.96 * se_:.2f}–{est + 1.96 * se_:.2f}",
                    "SE": round(se_, 3),
                })
        if yrows:
            trend = pd.DataFrame(yrows)
            res.add_table("trend", trend)
            res.add_text(
                f"趋势按 {year} 分组、沿用同一套标准人口权重计算，"
                "各年可直接比较；若改标准人口，整条曲线会平移，但趋势形状不变。"
            )
            if plot:
                plt = _style()
                fig, ax = plt.subplots(figsize=(6.8, 4.4))
                for g in trend["组别"].unique():
                    sub = trend[trend["组别"] == g]
                    xs = sub[str(year)].astype(float)
                    ax.errorbar(xs, sub[f"标化率(/{per})"], yerr=1.96 * sub["SE"],
                                marker="o", lw=1.8, capsize=3, label=str(g))
                ax.set_xlabel(xlabel or year)
                ax.set_ylabel(ylabel or f"标化率（/{per}）")
                ax.set_title(title or "标化率趋势")
                ax.legend(frameon=False, fontsize=8)
                fig.tight_layout()
                res.add_figure(fig, "trend_plot")
                plt.close(fig)

    res.save()
    return res


def _poisson_ci(c: float, p: float, per: int) -> tuple[float, float]:
    """率的 Poisson 精确 95%CI（小样本也适用）。"""
    if p <= 0:
        return float("nan"), float("nan")
    lo = per * float(st.chi2.ppf(0.025, 2 * c)) / (2 * p) if c > 0 else 0.0
    hi = per * float(st.chi2.ppf(0.975, 2 * (c + 1))) / (2 * p)
    return lo, hi


def _smr_ci(obs: float, exp: float) -> tuple[float, float]:
    lo = float(st.chi2.ppf(0.025, 2 * obs)) / (2 * exp) if obs > 0 else 0.0
    hi = float(st.chi2.ppf(0.975, 2 * (obs + 1))) / (2 * exp)
    return lo, hi


def _plot(strata_df: pd.DataFrame, levels: list[str], groups: list[str],
          per: int, res: Result) -> None:
    plt = style()
    fig, ax = plt.subplots(figsize=(7.0, 4.4))
    width = 0.8 / max(len(groups), 1)
    x = np.arange(len(levels))
    for i, g in enumerate(groups):
        vals = []
        for lv in levels:
            row = strata_df[(strata_df["组别"] == g) & (strata_df["分层"] == lv)]
            vals.append(float(row[f"率(/{per})"].iloc[0]) if not row.empty else np.nan)
        ax.bar(x + i * width - 0.4 + width / 2, vals, width, label=g)
    ax.set_xticks(x, levels)
    ax.set_ylabel(f"率（/{per}）")
    ax.set_xlabel("分层")
    ax.set_title("分层率对比")
    ax.legend(frameon=False)
    res.add_figure(fig, "strata_rates")
    plt.close(fig)
