"""基线表（Table 1）：临床论文的第一张表，也是审稿人最先看的地方。

输出规范
--------
* 连续变量：正态 → ``均数 ± 标准差``；偏态 → ``中位数 (P25–P75)``
* 分类变量：``n (%)``，行内给出各水平
* 最后一列给检验方法与 P 值，方法名直接可写进 Methods
* 组间比较的检验选择统一走 :mod:`kunai_std.stats.common`，不在这里另立标准

为什么不返回 DataFrame 而是 Result
--------------------------------
医生要的是"能贴进论文的表 + 能放进附录的正态性检验"。两者一起给，
才不会出现"表里写了 mean±SD，但没做正态性检验"这种审稿硬伤。
"""
from __future__ import annotations

import pandas as pd

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars
from ..core.result import Result
from .common import (
    choose_cat_test,
    choose_multi_test,
    choose_test,
    desc_continuous,
    fmt_cat,
    fmt_continuous,
    normality,
)


def _p_for_continuous(
    df: pd.DataFrame, var: str, by: str | None, levels: list
) -> tuple[str, float]:
    if by is None or len(levels) < 2:
        return "-", float("nan")
    series = {lv: df.loc[df[by] == lv, var] for lv in levels}
    if len(levels) == 2:
        method, _, p = choose_test(series[levels[0]], series[levels[1]])
    else:
        method, _, p = choose_multi_test([series[lv] for lv in levels])
    return method, p


def _p_for_categorical(
    df: pd.DataFrame, var: str, by: str | None, levels: list
) -> tuple[str, float]:
    if by is None or len(levels) < 2:
        return "-", float("nan")
    ct = pd.crosstab(df[var], df[by])
    ct = ct[[lv for lv in levels if lv in ct.columns]]
    if ct.shape[0] < 2 or ct.shape[1] < 2:
        return "单一水平", float("nan")
    method, _, p = choose_cat_test(ct.to_numpy())
    return method, p


def table1(
    df: pd.DataFrame,
    by: str | None = None,
    vars: list[str] | None = None,
    run: RunContext | None = None,
    nonnormal: list[str] | None = None,
    digits: int = 2,
) -> Result:
    """生成基线表。

    参数
    ----
    df
        一行一个受试者的数据框。
    by
        分组列（如 ``group`` / ``arm``）。``None`` 时只出总体描述。
    vars
        要描述的变量；默认取除 ``by`` 之外的全部列。
    nonnormal
        强制按偏态处理的变量（即使正态性检验 P>0.05，例如已知偏态的住院天数）。
    """
    if by is not None and by not in df.columns:
        raise KeyError(f"分组列 {by} 不存在，可用列：{list(df.columns)[:20]}")
    vars = [v for v in (vars or [c for c in df.columns if c != by]) if v in df.columns]
    if not vars:
        raise ValueError("没有可描述的变量")

    res = Result.create("基线表 Table 1", run, n_rows=len(df), group=by or "无")
    levels: list = sorted(df[by].dropna().unique().tolist()) if by else []
    if by:
        miss = df[by].isna().sum()
        if miss:
            res.warn(f"分组列 {by} 有 {miss} 行缺失，已从分组统计中排除")

    rows: list[dict] = []
    norm_rows: list[dict] = []
    forced = set(nonnormal or [])

    for v in vars:
        # nonnormal 的语义是「连续但偏态」，不是「分类」。原来把 forced 并进这个条件，
        # BMI 这种高基数的连续变量会被当成分类变量，展开成几百行「每个取值一行」的表
        # （实测 2.9 万行的 BMI 出 500+ 行）。偏态只影响用均数还是中位数，见下面的 use_mean。
        if not pd.api.types.is_numeric_dtype(df[v]) or df[v].nunique() < 6:
            # ---- 分类变量 ----
            vc = df[v].astype("string").fillna("缺失")
            order = sorted(vc.unique().tolist(), key=lambda x: (x == "缺失", str(x)))
            method, p = _p_for_categorical(df, v, by, levels)
            head = {"变量": f"{v}", "总体": "", "检验方法": "", "P值": ""}
            if by:
                for lv in levels:
                    head[str(lv)] = ""
            rows.append(head)
            for lev in order:
                row = {"变量": f"  {lev}", "总体": fmt_cat(int((vc == lev).sum()), len(vc))}
                if by:
                    for lv in levels:
                        sub = vc[df[by] == lv]
                        row[str(lv)] = fmt_cat(int((sub == lev).sum()), len(sub))
                row["检验方法"] = ""
                row["P值"] = ""
                rows.append(row)
            rows.append({
                "变量": "", "总体": "", **({str(lv): "" for lv in levels} if by else {}),
                "检验方法": method, "P值": fmt_p(p) + p_stars(p),
            })
        else:
            # ---- 连续变量 ----
            method_n, p_n = normality(df[v])
            use_mean = (p_n > 0.05) and (v not in forced)
            norm_rows.append({
                "变量": v, "n": int(df[v].notna().sum()), "正态性检验": method_n,
                "P值": fmt_p(p_n), "采用描述": "均数±标准差" if use_mean else "中位数(P25–P75)",
            })
            method, p = _p_for_continuous(df, v, by, levels)
            row = {"变量": v, "总体": fmt_continuous(desc_continuous(df[v]), use_mean, digits)}
            if by:
                for lv in levels:
                    d = desc_continuous(df.loc[df[by] == lv, v])
                    row[str(lv)] = fmt_continuous(d, use_mean, digits)
            row["检验方法"] = method
            row["P值"] = fmt_p(p) + p_stars(p)
            rows.append(row)

    out = pd.DataFrame(rows)
    cols = ["变量", "总体"] + ([str(lv) for lv in levels] if by else []) + ["检验方法", "P值"]
    out = out[[c for c in cols if c in out.columns]]

    res.add_table("table1", out)
    if norm_rows:
        res.add_table("normality", pd.DataFrame(norm_rows))
    res.add_metric("n_total", len(df))
    if by:
        res.add_metric("n_groups", len(levels))
    res.add_text(
        "连续变量按正态性检验结果选择 mean±SD 或 median(P25–P75)；"
        "分类变量比较采用卡方/Fisher，连续变量采用 t/秩和/方差分析。"
    )
    if by and levels:
        res.add_metric("group_sizes", {str(k): int(v) for k, v in df[by].value_counts().items()})
        if len(levels) < 2:
            # 只有一组时 P 值列全是空的，表看起来"做完了"其实没有组间比较；
            # 不提示的话，用户会把单组描述当成基线表交上去
            res.warn(f"分组变量 {by} 只有 1 个水平（{levels[0]}），没有组间比较；"
                     f"若只想描述这批人，用「统计描述」即可")
    res.save()
    return res
