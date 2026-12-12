"""组间比较：一次给出"用了什么检验、统计量多少、P 多少"。

与 :mod:`kunai_std.stats.table1` 的分工
-------------------------------------
table1 面向"论文第一张表"（多变量、行内混合类型）；
compare 面向"我想快速知道这几组有没有差别"，输出是整齐的一行一变量，
适合塞进 Results 段落或补充材料。
"""
from __future__ import annotations

import re

import pandas as pd

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars
from ..core.result import Result
from .common import (
    adjust_pvalues,
    choose_cat_test,
    choose_multi_test,
    choose_test,
    desc_continuous,
    fdr_bh,
    fmt_continuous,
    is_continuous,
    normality,
)


def compare_groups(
    df: pd.DataFrame,
    by: str,
    vars: list[str] | None = None,
    run: RunContext | None = None,
) -> Result:
    """按 ``by`` 分组比较各变量。

    检验选择规则（写进表格的"检验方法"列，可直接抄进 Methods）：

    * 连续 + 2 组：Shapiro 都正态 → Levene 定方差 → Student t / Welch t；否则 Mann-Whitney U
    * 连续 + ≥3 组：全正态 → ANOVA；否则 Kruskal-Wallis
    * 分类：2×2 期望频数 <5 → Fisher 精确；否则卡方（连续校正）
    """
    if by not in df.columns:
        raise KeyError(f"分组列 {by} 不存在")
    levels = sorted(df[by].dropna().unique().tolist())
    if len(levels) < 2:
        raise ValueError(f"分组列 {by} 只有 {len(levels)} 个水平，无法比较")

    vars = [v for v in (vars or [c for c in df.columns if c != by]) if v in df.columns]
    res = Result.create("组间比较", run, group=by, n_rows=len(df), n_groups=len(levels))

    rows = []
    pvals = []
    for v in vars:
        sub = df[[v, by]].dropna()
        if sub.empty:
            rows.append({"变量": v, "类型": "全缺失", "方法": "-", "统计量": None, "P值": "-"})
            continue
        if is_continuous(sub[v]):
            groups = [sub.loc[sub[by] == lv, v] for lv in levels]
            if len(levels) == 2:
                method, stat, p = choose_test(groups[0], groups[1])
            else:
                method, stat, p = choose_multi_test(groups)
            kind = "连续"
            desc = "；".join(
                f"{lv}: {g.mean():.2f}±{g.std(ddof=1):.2f} (n={len(g)})"
                for lv, g in zip(levels, groups, strict=False)
            )
        else:
            ct = pd.crosstab(sub[v], sub[by])
            ct = ct[[lv for lv in levels if lv in ct.columns]]
            method, stat, p = choose_cat_test(ct.to_numpy())
            kind = "分类"
            desc = "；".join(
                f"{lv}: " + ", ".join(f"{idx}={int(row[lv])}" for idx, row in ct.iterrows())
                for lv in levels
            )
        pvals.append(p)
        rows.append({
            "变量": v, "类型": kind, "方法": method,
            "统计量": None if pd.isna(stat) else round(float(stat), 3),
            "P值": fmt_p(p) + p_stars(p), "描述": desc,
        })

    out = pd.DataFrame(rows)
    res.add_table("compare", out)
    sig = sum(1 for x in pvals if x == x and x < 0.05)
    res.add_metric("n_significant", int(sig))
    res.add_metric("n_tested", len(out))
    res.add_text(
        f"共比较 {len(out)} 个变量，{int(sig)} 个达到 P<0.05；"
        "多重比较未校正，探索性分析请注明。"
    )
    res.save()
    return res


def batch_compare(
    df: pd.DataFrame,
    by: str | None = None,
    vars: list[str] | None = None,
    run: RunContext | None = None,
    normal: list[str] | None = None,
    skewed: list[str] | None = None,
    categorical: list[str] | None = None,
    percent: str = "column",
    missing: str = "report",
    digits: int = 2,
    p_value: bool = True,
    correct: str = "fdr",
    report: str = "full",
    export: str | tuple[str, ...] | None = None,
    title: str | None = None,
    note: str | None = None,
    name: str = "分组批量差异性分析",
) -> Result:
    """分组批量差异性分析（对齐 Zstats「分组批量差异性分析」界面参数）。

    参数对应关系
    ------------
    ``by``
        分组变量，**可选**。不给时只出描述性汇总表（与网站"可选"一致）。
    ``normal`` / ``skewed`` / ``categorical``
        显式指定哪些变量按正态 / 偏态 / 分类处理。
        未列出的变量按数据类型自动判定（数值型且唯一值≥6 视为连续，再按正态性分流）。
        这样可避免"住院天数被 Shapiro 判成正态"这类不符合临床常识的自动判定。
    ``percent``
        分类变量的百分比分母：``column`` 列百分比（组内构成，默认）、
        ``row`` 行百分比（各水平在组间的分布）、``total`` 占总合计。
    ``missing``
        ``report`` 报告缺失数（默认）；``exclude`` 不显示缺失列；
        ``as_level`` 把缺失作为分类变量的一个水平参与统计。
    ``digits``
        小数位数（连续变量与百分比共用）。
    ``p_value``
        是否计算 P 值；关掉可加速大表导出。
    ``report``
        ``full``（默认，方法+统计量+FDR+分布判定）或 ``simple``
        （只留描述与 P，对应界面的"简单版"）。
    ``export``
        ``"excel"`` / ``"word"`` / ``("excel","word")``：结果直接落盘（零依赖写出器）。
    ``name``
        结果名称（定量批量模块复用本函数时改名）。

    输出
    ----
    * 连续变量一行：总体与各组 mean±SD 或 median(P25–P75) + 检验方法/统计量/P
    * 分类变量：变量行给组内 n 与整体 P，其下逐水平列 n(%) + FDR q
    * 多指标同时给原始 P 与 **FDR 校正 q**（不给校正就是挑阳性）
    """
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    if by is not None and by not in df.columns:
        raise KeyError(f"分组列 {by} 不存在")
    if percent not in {"column", "row", "total"}:
        raise ValueError("percent 只能是 column / row / total")
    if missing not in {"report", "exclude", "as_level"}:
        raise ValueError("missing 只能是 report / exclude / as_level")
    if report not in {"simple", "full"}:
        raise ValueError("report 只能是 simple / full")

    levels = sorted(df[by].dropna().astype("string").unique().tolist()) if by else []
    if by and len(levels) < 2:
        raise ValueError(f"{by} 只有 {len(levels)} 个水平，无法分组比较")

    all_cols = [c for c in df.columns if c != by]
    if vars:
        cand = [v for v in vars if v in df.columns]
    else:
        # 默认排除 ID 类与近唯一列（患者编号、住院号、姓名等），否则会刷出上百行
        id_re = re.compile(r"(编号|序号|^id$|_id$|姓名|住院号|门诊号|病案号|mrn)", re.I)
        cand, dropped = [], []
        for c in all_cols:
            n_unique = df[c].nunique(dropna=True)
            if id_re.search(str(c)) or (len(df) and n_unique >= 0.95 * len(df)):
                dropped.append(c)
            else:
                cand.append(c)
    if not cand:
        raise ValueError("没有可分析的变量")

    declared = set(normal or []) | set(skewed or []) | set(categorical or [])
    unknown = declared - set(cand)
    if unknown:
        raise KeyError(f"指定的变量不在数据中：{sorted(unknown)}")

    res = Result.create(name, run, n_rows=int(len(df)),
                        group=by or "无", n_vars=len(cand))
    rows: list[dict] = []
    pvals: list[float] = []
    var_rows: list[int] = []
    methods_used: set[str] = set()

    def _fmt(n: int, denom: int) -> str:
        pct = 100.0 * n / denom if denom else 0.0
        return f"{n} ({pct:.{digits}f}%)"

    for v in cand:
        raw = df[v]
        is_cat = v in set(categorical or []) or (
            v not in set(normal or []) | set(skewed or []) and not is_continuous(raw)
        )
        miss = int(raw.isna().sum())

        if not is_cat:
            use_mean = v in set(normal or []) or (
                v not in set(skewed or []) and normality(raw)[1] > 0.05
            )
            d_all = desc_continuous(raw)
            row = {"变量": v, "总体": fmt_continuous(d_all, use_mean, digits)}
            groups = []
            if by:
                for lv in levels:
                    g = pd.to_numeric(df.loc[df[by].astype("string") == lv, v], errors="coerce").dropna()
                    groups.append(g)
                    row[str(lv)] = fmt_continuous(desc_continuous(g), use_mean, digits)
            if missing == "report":
                row["缺失"] = miss
            if p_value and by:
                if len(levels) == 2:
                    method, stat, p = choose_test(groups[0], groups[1])
                else:
                    method, stat, p = choose_multi_test(groups)
                row["检验方法"] = method
                row["统计量"] = None if pd.isna(stat) else round(float(stat), 3)
                row["P值"] = fmt_p(p) + p_stars(p)
                pvals.append(float(p))
                var_rows.append(len(rows))
                methods_used.add(method)
            rows.append(row)
            continue

        # ---- 分类变量 ----
        vc = raw.astype("string")
        if missing == "as_level":
            vc = vc.fillna("缺失")
        n_valid = int(vc.notna().sum())
        if p_value and by:
            ct = pd.crosstab(vc, df[by].astype("string"))
            ct = ct[[lv for lv in levels if lv in ct.columns]]
            if ct.shape[0] < 2 or ct.shape[1] < 2:
                method, stat, p = "单一水平", float("nan"), float("nan")
            else:
                method, stat, p = choose_cat_test(ct.to_numpy())
        else:
            method, stat, p = "-", float("nan"), float("nan")

        head = {"变量": v, "总体": f"n={n_valid}"}
        if by:
            gcol = df[by].astype("string")
            for lv in levels:
                head[str(lv)] = f"n={int((gcol == lv).sum())}"
        if missing == "report":
            head["缺失"] = miss
        if p_value and by:
            head["检验方法"] = method
            head["统计量"] = None if pd.isna(stat) else round(float(stat), 3)
            head["P值"] = fmt_p(p) + p_stars(p)
            pvals.append(float(p))
            var_rows.append(len(rows))
            methods_used.add(method)
        rows.append(head)

        grand = n_valid
        for lev in sorted(vc.dropna().unique().tolist(), key=lambda x: (x == "缺失", str(x))):
            if percent == "total":
                total_cell = _fmt(int((vc == lev).sum()), grand)
            else:
                total_cell = _fmt(int((vc == lev).sum()), n_valid)
            row = {"变量": f"  {lev}", "总体": total_cell}
            if by:
                row_total = int((vc == lev).sum())
                for lv in levels:
                    s = vc[df[by].astype("string") == lv]
                    denom = int(s.notna().sum()) if percent == "column" else (
                        row_total if percent == "row" else grand)
                    row[str(lv)] = _fmt(int((s == lev).sum()), denom)
            if missing == "report":
                row["缺失"] = ""
            if p_value and by:
                row.update({"检验方法": "", "统计量": "", "P值": ""})
            rows.append(row)

    out = pd.DataFrame(rows)
    cols = ["变量", "总体"] + levels + (["缺失"] if missing == "report" else [])
    if p_value and by:
        cols += ["检验方法", "统计量", "P值"]
    out = out[[c for c in cols if c in out.columns]]

    # 多重比较：原来只认 FDR，选了 holm 会被静默忽略（表里根本没有校正列），
    # 医生以为校正了其实没算。统一走 common.adjust_pvalues（holm/bonf/fdr_bh）。
    corr = (correct or "none").lower()
    if p_value and by and pvals and corr not in {"none", "no", "off", ""}:
        try:
            q = adjust_pvalues(pvals, method=corr)
        except ValueError:
            q = None
            res.warn(f"未知的多重比较校正方法 {correct}，已按未校正处理")
        if q:
            col = {"holm": "P(Holm)", "bonferroni": "P(Bonferroni)"}.get(corr, "P(FDR)")
            out[col] = ""
            for qi, ri in zip(q, var_rows, strict=False):
                out.loc[ri, col] = fmt_p(qi) + p_stars(qi)
            n_q = sum(1 for v in q if v == v and v < 0.05)
            res.add_metric("n_significant_adj", int(n_q))
            res.add_metric("adjust_method", corr)
            label = {"holm": "Holm", "bonferroni": "Bonferroni"}.get(corr, "FDR（BH）")
            res.add_text(
                f"共 {len(pvals)} 个变量参与检验，原始 P<0.05 有 "
                f"{sum(1 for v in pvals if v < 0.05)} 个，{label} 校正后仍有 {n_q} 个（q<0.05）。"
            )

    if not vars:
        excluded = [c for c in all_cols if c not in cand]
        if excluded:
            res.warn(f"未指定变量，已自动排除 ID/近唯一列：{excluded}")
    if report == "simple":
        keep = ["变量", "总体"] + levels + (["缺失"] if missing == "report" else [])
        if p_value and by:
            keep.append("P值")
        out = out[[c for c in keep if c in out.columns]]

    # 界面「2 统计分析方法」页签：每个变量用了什么检验，单独列一张表
    if p_value and by and "检验方法" in out.columns:
        method_rows = []
        for _, r in out.iterrows():
            name = str(r["变量"])
            if name.startswith("  "):
                continue
            how = "" if r["检验方法"] is None or r["检验方法"] == "" else str(r["检验方法"])
            method_rows.append({
                "变量": name,
                "分布/类型": "分类" if name in set(categorical or []) else
                            ("正态" if name in set(normal or []) else
                             ("偏态" if name in set(skewed or []) else "按数据判定")),
                "组间检验": how or "-",
                "多重比较校正": ({"fdr": "FDR（BH）", "bh": "FDR（BH）", "fdr_bh": "FDR（BH）",
                                  "holm": "Holm", "bonferroni": "Bonferroni",
                                  "none": "未校正（探索性）"}.get(correct.lower(), correct)),
                "缺失处理": {"report": "报告缺失数", "exclude": "不显示",
                             "as_level": "缺失作为水平"}[missing],
            })
        res.add_table("methods", pd.DataFrame(method_rows))

    res.add_table("batch_compare", out)
    sizes = {lv: int((df[by].astype("string") == lv).sum()) for lv in levels} if by else {}
    narr = _narrative_en(len(df), by, sizes, methods_used, p_value)
    res.add_table("description_en", pd.DataFrame({"英文描述示例": [narr]}))
    res.add_text("英文描述示例：" + narr)
    res.add_metric("report", report)
    res.add_metric("n_variables", len(cand))
    res.add_metric("percent_type", percent)
    res.add_metric("missing_handling", missing)
    pct_cn = {"column": "组内", "row": "行合计", "total": "总合计"}[percent]
    mis_cn = {"report": "报告缺失数", "exclude": "不显示", "as_level": "缺失作为水平"}[missing]
    res.add_text(
        "连续变量按指定或自动判定的分布类型给 mean±SD / median(P25–P75)；"
        f"分类变量百分比分母为{pct_cn}；缺失处理为{mis_cn}。"
    )

    # ---- 导出（零依赖）----
    # 前端把多选写成 "word,excel" 一个字符串；不拆开就一个也匹配不上，静默不导出
    if isinstance(export, str):
        exports = tuple(x.strip().lower() for x in export.replace("，", ",").split(",") if x.strip())
    else:
        exports = tuple(export or ())
    files: list[str] = []
    if exports:
        t = title or ("表 分组批量差异性分析" + (f"（按{by}分组）" if by else ""))
        # 表注必须跟着实际用的校正方法走：写死"FDR 校正"而实际跑的是 Holm，
        # 表注与列名互相矛盾，审稿人一眼就能看出来
        adj_cn = {"holm": "Holm 法", "bonferroni": "Bonferroni 法",
                  "fdr": "FDR（BH）法", "bh": "FDR（BH）法", "fdr_bh": "FDR（BH）法",
                  "none": ""}.get((correct or "none").lower(), correct)
        adj_col = {"holm": "P(Holm)", "bonferroni": "P(Bonferroni)"}.get(
            (correct or "none").lower(), "P(FDR)")
        n = note or ("注：连续变量以 mean±SD 或 median(P25–P75) 表示；分类变量以 n(%) 表示；"
                     "P 值为组间比较"
                     + (f"；{adj_col} 为{adj_cn}多重比较校正后的 P 值。" if adj_cn else "。"))
        if "excel" in exports:
            files.append(str(write_xlsx_table(
                res.run.tables_dir / "batch_compare.xlsx", out.values.tolist(), sheet_name="结果")))
        if "word" in exports:
            files.append(str(write_docx_table(
                res.run.tables_dir / "batch_compare.docx",
                [list(out.columns)] + out.astype(str).values.tolist(),
                title=t, note=n)))
        res.add_metric("files", files)
        res.add_text("已导出：" + "、".join(files))

    res.save()
    return res


def _en_test(name: str) -> str | None:
    """把中文检验名映射成 Methods 里可直接用的英文。"""
    table = {
        "Student t": "Student's t-test",
        "Welch t": "Welch's t-test",
        "Mann-Whitney U": "Mann–Whitney U test",
        "ANOVA": "one-way ANOVA",
        "Kruskal-Wallis": "Kruskal–Wallis test",
        "卡方": "chi-square test",
        "卡方（连续校正）": "chi-square test with continuity correction",
        "卡方（期望频数偏低，结果需谨慎）": "chi-square test (some expected counts <5)",
        "Fisher 精确": "Fisher's exact test",
        "单一水平": None,
        "样本过少": None,
        "空组": None,
    }
    return table.get(name, name)


def _narrative_en(n: int, by: str | None, sizes: dict, methods: set[str],
                  p_value: bool) -> str:
    """生成可直接放进 Methods/Results 的英文描述示例。"""
    parts = []
    if by:
        detail = "; ".join(f"{lv}: n={k}" for lv, k in sizes.items())
        parts.append(f"A total of {n} participants were included and grouped by {by} ({detail}).")
    else:
        parts.append(f"A total of {n} participants were included.")

    tests = [t for t in (_en_test(m) for m in sorted(methods)) if t]
    cont_tests = [t for t in tests if any(k in t for k in ("t-test", "Mann", "ANOVA", "Kruskal"))]
    cat_tests = [t for t in tests if any(k in t for k in ("chi-square", "Fisher"))]

    cont = ("Continuous variables are presented as mean ± standard deviation for approximately "
            "normal distributions or median (interquartile range) otherwise")
    if cont_tests:
        cont += " and compared using the " + " or ".join(cont_tests)
    parts.append(cont + ".")

    cat = "Categorical variables are presented as counts (percentages)"
    if cat_tests:
        cat += " and compared using the " + " or ".join(cat_tests)
    parts.append(cat + ".")

    if p_value:
        parts.append("Two-sided P < 0.05 was considered statistically significant.")
    return " ".join(parts)


def quant_compare(
    df: pd.DataFrame,
    vars: list[str],
    group: str | None = None,
    normality: str = "test",
    digits: int = 2,
    p_value: bool = True,
    correct: str = "fdr",
    missing: bool = True,
    export: str | tuple[str, ...] | None = None,
    report: str = "full",
    english: bool = True,
    run: RunContext | None = None,
    title: str | None = None,
    note: str | None = None,
) -> Result:
    """定量数据批量差异性分析（对齐 Zstats 独立模块）。

    与 :func:`batch_compare` 的区别：本模块**只处理定量变量**，并要求先声明
    "这些指标是正态还是偏态"，对应界面上的三个单选项：

    * ``normality="normal"``：全部按正态处理（mean±SD，t / ANOVA）
    * ``normality="skewed"``：全部按偏态处理（median(IQR)，Mann-Whitney / Kruskal-Wallis）
    * ``normality="test"``：由软件逐指标做正态性检验后决定（默认）

    ``group`` 可选：不给只出描述表；给出则开展分组比较。
    ``missing`` True 时报告缺失数（界面"是否统计缺失"）。
    """
    from .common import normality as _norm

    vars = [v for v in vars if v in df.columns]
    if not vars:
        raise ValueError("没有可分析的定量变量")
    if normality not in {"normal", "skewed", "test"}:
        raise ValueError("normality 只能是 normal / skewed / test")

    data = df.copy()
    rows, normal, skewed = [], [], []
    for v in vars:
        x = pd.to_numeric(data[v], errors="coerce")
        bad = float((data[v].notna() & x.isna()).mean())
        if bad > 0.2:
            raise ValueError(f"{v} 有 {bad:.0%} 非数值内容，请先清洗")
        data[v] = x
        if normality == "normal":
            p, judge, how = float("nan"), "按正态处理", "mean±SD"
            normal.append(v)
        elif normality == "skewed":
            p, judge, how = float("nan"), "按偏态处理", "median(P25–P75)"
            skewed.append(v)
        else:
            p = float(_norm(x)[1])
            judge = "近似正态" if p > 0.05 else "偏态"
            how = "mean±SD" if p > 0.05 else "median(P25–P75)"
            (normal if p > 0.05 else skewed).append(v)
        rows.append({
            "变量": v, "n": int(x.notna().sum()), "缺失": int(x.isna().sum()),
            "正态性检验P": "-" if p != p else fmt_p(p),
            "判定": judge, "描述方式": how,
        })

    res = batch_compare(
        data, by=group, vars=vars, normal=normal, skewed=skewed, categorical=[],
        missing="report" if missing else "exclude", digits=digits, p_value=p_value,
        correct=correct,          # 原来写死默认 FDR，界面上没得选，与 batch 的口径对不上
        export=export, report=report, title=title, note=note,
        name="定量数据批量差异性分析",
    )
    res.add_table("normality_decision", pd.DataFrame(rows))

    # 界面「2 统计分析方法」页签：把"每个指标用了什么检验"单独列一张表
    k = int(df[group].nunique(dropna=True)) if group else 0
    method_rows = []
    for r in rows:
        is_normal = r["判定"] in {"近似正态", "按正态处理"}
        if not group:
            test = "—（未分组，仅描述）"
        elif is_normal:
            test = "两独立样本 t 检验" if k == 2 else f"单因素方差分析（{k} 组）"
        else:
            test = "Mann-Whitney U" if k == 2 else f"Kruskal-Wallis（{k} 组）"
        method_rows.append({
            "变量": r["变量"], "分布判定": r["判定"], "描述方式": r["描述方式"],
            "组间检验": test,
            "多重比较校正": ({"fdr": "FDR（BH）", "bh": "FDR（BH）", "fdr_bh": "FDR（BH）",
                              "holm": "Holm", "bonferroni": "Bonferroni",
                              "none": "未校正（探索性）"}.get((correct or "none").lower(), correct)
                             if (p_value and group and k >= 2) else "—"),
            "缺失处理": "报告缺失数" if missing else "不显示",
        })
    res.add_table("methods", pd.DataFrame(method_rows))
    res.add_metric("normality_mode", normality)
    res.add_metric("n_normal", len(normal))
    res.add_metric("n_skewed", len(skewed))
    res.add_text(
        f"共 {len(vars)} 个定量指标：正态 {len(normal)} 个、偏态 {len(skewed)} 个"
        f"（判定方式：{'软件检验' if normality == 'test' else '人工指定'}）。"
    )

    # 界面「4 描述示例（英文）」：一段可直接放进 Results 的英文文字
    if english:
        en_tbl = _english_report(data, vars, group, rows, digits, p_value, missing)
        res.add_table("report_en", en_tbl)
        res.add_text("英文描述见 report_en 表，可直接用于 SCI 投稿的 Results 段。")
    if export:
        _export_extra(res, export, ["report_en", "methods", "normality_decision"])
    res.save()
    return res


def _en_test_name(cn: str, k: int) -> str:
    """把中文检验名翻成英文（用于英文描述段）。"""
    t = cn.lower()
    if "welch" in t:
        return "Welch's t-test"
    if "t 检验" in cn or "t检验" in cn or t.startswith("student"):
        return "two-sample t-test"
    if "mann" in t or "rank" in t:
        return "Mann-Whitney U test"
    if "方差分析" in cn or "anova" in t:
        return "one-way ANOVA"
    if "kruskal" in t:
        return "Kruskal-Wallis test"
    if "样本过少" in cn:
        return "not tested (too few observations)"
    return "the appropriate test"


def _english_report(
    data: pd.DataFrame, vars: list[str], group: str | None,
    rows: list[dict], digits: int, p_value: bool, missing: bool = True,
) -> pd.DataFrame:
    """生成英文描述表：Methods 段 + 逐指标 Results 行。

    单位与变量名沿用数据列名（中文列名会原样保留，投稿前请改为英文列名）。
    """
    out: list[dict] = []
    levels = (sorted(data[group].astype("string").dropna().unique().tolist())
              if group else [])
    k = len(levels)

    used: list[str] = []
    for r in rows:
        v = r["变量"]
        x = pd.to_numeric(data[v], errors="coerce")
        use_mean = r["判定"] in {"近似正态", "按正态处理"}
        d_all = desc_continuous(x)
        if group and k >= 2:
            series = [pd.to_numeric(data.loc[data[group].astype("string") == lv, v],
                                    errors="coerce") for lv in levels]
            if k == 2:
                method, _, p = choose_test(series[0], series[1], normal=use_mean)
            else:
                method, _, p = choose_multi_test(series, normal=use_mean)
            parts = [fmt_continuous(desc_continuous(s), use_mean, digits) for s in series]
            desc = " vs ".join(parts)
            test_en = _en_test_name(method, k)
            if test_en not in used:
                used.append(test_en)
            p_txt = f"P = {fmt_p(p)}" if p_value else ""
            out.append({"项目": v, "内容(full)": f"{desc}; {p_txt} ({test_en})" if p_txt
                        else f"{desc} ({test_en})"})
        else:
            desc = fmt_continuous(d_all, use_mean, digits)
            out.append({"项目": v, "内容(full)": f"{desc} (n = {int(x.notna().sum())})"})

    # Methods 段：只列实际用到的检验
    if group and k >= 2:
        tests = ", ".join(used) if used else "the appropriate test"
        method_txt = (
            f"Continuous variables are presented as mean ± SD or median (interquartile range) "
            f"as appropriate. Between-group differences were assessed using {tests}. "
            + ("Two-sided P values < 0.05 were considered statistically significant. "
               if p_value else "")
            + ("Missing values are reported for each variable." if missing else "")
        )
    else:
        method_txt = ("Continuous variables are summarized as mean ± SD or median "
                      "(interquartile range) as appropriate, with the number of "
                      "non-missing observations for each variable.")
    head = pd.DataFrame([
        {"项目": "Methods（可直接引用）", "内容(full)": method_txt.strip()},
        {"项目": "表注（Table footnote）", "内容(full)": (
            "Values are mean ± SD or median (IQR). "
            + (f"Groups compared with {', '.join(used)}. " if used and group else "")
            + ("P values are two-sided." if p_value else ""))},
    ])
    body = pd.DataFrame(out) if out else pd.DataFrame(columns=["项目", "内容(full)"])
    simple = body.copy()
    if not simple.empty:
        # 简单版只保留"值 + P"，去掉检验名，便于正文一句话描述
        simple["内容(simple)"] = simple["内容(full)"].str.replace(
            r"\s*\([^()]*test[^()]*\)$", "", regex=True)
    head["内容(simple)"] = head["内容(full)"]
    if not body.empty:
        body["内容(simple)"] = simple["内容(simple)"]
    else:
        body["内容(simple)"] = []
    return pd.concat([head, body], ignore_index=True)


def _export_extra(res: Result, export, keys: list[str]) -> None:
    """导出主表之外的附加表（英文描述、方法、正态性判定）。"""
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    # 前端把多选写成 "word,excel" 一个字符串；不拆开就一个也匹配不上，静默不导出
    if isinstance(export, str):
        exports = tuple(x.strip().lower() for x in export.replace("，", ",").split(",") if x.strip())
    else:
        exports = tuple(export or ())
    files: list[str] = list(res.metrics.get("files") or [])
    for key in keys:
        if key not in res.tables:
            continue
        t = res.tables[key]
        try:
            if "excel" in exports:
                files.append(str(write_xlsx_table(
                    res.run.tables_dir / f"{key}.xlsx", t.astype(str).values.tolist(),
                    sheet_name=key[:28])))
            if "word" in exports:
                files.append(str(write_docx_table(
                    res.run.tables_dir / f"{key}.docx",
                    [list(t.columns)] + [list(map(str, r)) for r in t.itertuples(index=False)],
                    title=f"表 {key}")))
        except Exception:
            continue
    if files:
        res.add_metric("files", files)
