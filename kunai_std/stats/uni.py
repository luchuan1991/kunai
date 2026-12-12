"""单因素 + 多因素一键回归：中文临床论文最常被要求的那张表。

为什么单独成模块
----------------
"先单因素筛选（P<0.1 进入），再多因素校正"是国内期刊的常规套路。
手工做有两个坑：

1. **单因素与多因素必须用同一批样本**（否则纳入变量后样本骤减，效应变化无法解释）
2. **多分类变量不能只看某一个哑变量的 P**，要用整体似然比检验决定是否纳入

本模块把这两件事固定下来：所有模型共用完整样本；每个变量给**整体 LRT P**；
多分类变量另出分层表（各水平 vs 参照）。

支持结局
--------
* ``linear``：连续结局（β）
* ``logistic``：二分类结局（OR）
* ``cox``：生存结局（HR，需给 time/event）

输出
----
``uni_multivar`` 表：变量 | 单因素效应(95%CI) | 单因素P | 多因素效应(95%CI) | 多因素P | 是否纳入
``multi_level`` 表：多分类变量各水平的效应（单因素/多因素）
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from .common import parse_exports
from ..core.config import RunContext
from ..core.io import fmt_p, p_stars
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns
from .adjust import _fit_matrix_names
from .linear import design_matrix

FAMILIES = {"linear": ("β", "线性回归"), "logistic": ("OR", "Logistic 回归"),
            "cox": ("HR", "Cox 回归")}


def _fit_terms(data: pd.DataFrame, y: str, terms: list[str], family: str,
               time: str | None, event: str | None,
               categorical: list[str] | None = None):
    X, names, refs = design_matrix(data, terms, categorical)
    out = _fit_matrix_names(X, names, data, y, family, time, event)
    return out, names, refs


def _joint_test(data: pd.DataFrame, y: str, term: str, others: list[str],
                family: str, time: str | None, event: str | None,
                categorical: list[str] | None = None) -> tuple[float, int]:
    """该变量的整体 LRT（多分类变量看整体，不看单个哑变量）。"""
    full, nf, _ = _fit_terms(data, y, [term] + others, family, time, event, categorical)
    red, nr, _ = _fit_terms(data, y, others, family, time, event, categorical)
    df = len(nf) - len(nr)
    stat = 2 * (full["loglik"] - red["loglik"])
    p = float(st.chi2.sf(max(stat, 0), df)) if df > 0 else float("nan")
    return p, df


def _term_effect(data: pd.DataFrame, y: str, term: str, others: list[str],
                 family: str, time: str | None, event: str | None,
                 categorical: list[str] | None = None) -> dict:
    """取该变量的效应（连续/二分类给系数；多分类取第一个非参照水平）与整体 P。"""
    out, names, refs = _fit_terms(data, y, [term] + others, family, time, event, categorical)
    idx = [i for i, nm in enumerate(names) if nm == term or nm.startswith(f"{term}=")]
    p_joint, df_joint = _joint_test(data, y, term, others, family, time, event, categorical)
    if not idx:
        return {"effect": "-", "p": p_joint, "df": df_joint, "levels": 0}
    i = idx[0]
    b, se = float(out["beta"][i]), float(out["se"][i])
    if family == "linear":
        est = b
        lo, hi = b - 1.96 * se, b + 1.96 * se
    else:
        est, lo, hi = float(np.exp(b)), float(np.exp(b - 1.96 * se)), float(np.exp(b + 1.96 * se))
    digits = 3
    effect = f"{est:.{digits}f} ({lo:.{digits}f}–{hi:.{digits}f})"
    if len(idx) > 1:
        effect = "多水平（见分层表）"
    # 单变量（df=1）的 P 必须与 CI 同源：CI 是 Wald，P 却用似然比，
    # 强偏态变量会出现「P=0.019 但 95%CI 0.012–1.137 跨 1」的自相矛盾，
    # 审稿人一看就认为表算错了。多水平才用整体似然比检验。
    p_used = p_joint
    if df_joint <= 1 and se > 0 and np.isfinite(se):
        p_wald = float(2 * st.norm.sf(abs(b / se)))
        if np.isfinite(p_wald):
            p_used = p_wald
    # 多水平分类变量只返回第一个哑变量会让森林图丢掉最强的那一条
    # （如 access 的 CVC vs AVF 常常比 AVG 大一倍），这里把每个水平都存下来
    per_level: list[dict] = []
    for i in idx:
        b_i, se_i = float(out["beta"][i]), float(out["se"][i])
        if family == "linear":
            e_i, l_i, h_i = b_i, b_i - 1.96 * se_i, b_i + 1.96 * se_i
        else:
            e_i = float(np.exp(b_i))
            l_i, h_i = float(np.exp(b_i - 1.96 * se_i)), float(np.exp(b_i + 1.96 * se_i))
        z_i = b_i / se_i if se_i > 0 else float("nan")
        q_i = float(2 * st.norm.sf(abs(z_i))) if np.isfinite(z_i) else float("nan")
        nm_i = names[i]
        per_level.append({"level": nm_i.split("=", 1)[-1] if "=" in nm_i else nm_i,
                          "est": e_i, "lo": l_i, "hi": h_i, "p": q_i})

    return {"effect": effect, "p": p_used, "df": df_joint, "levels": len(idx),
            "beta": b, "se": se, "ref": refs.get(term), "per_level": per_level,
            "est_val": float(est), "lo_val": float(lo), "hi_val": float(hi)}


def _level_table(
    data: pd.DataFrame,
    y: str,
    terms_uni: list[str],
    terms_multi: list[str],
    family: str,
    time: str | None,
    event: str | None,
    categorical: list[str] | None = None,
) -> pd.DataFrame:
    """多分类变量逐水平效应（相对参照水平），同时给单因素与多因素两列。"""
    def _one(out, names, refs, nm: str) -> dict:
        i = names.index(nm)
        b, se = float(out["beta"][i]), float(out["se"][i])
        z = b / se if se > 0 else float("nan")
        if family == "linear":
            est, lo, hi = b, b - 1.96 * se, b + 1.96 * se
        else:
            est, lo, hi = float(np.exp(b)), float(np.exp(b - 1.96 * se)), float(np.exp(b + 1.96 * se))
        return {"est": f"{est:.3f} ({lo:.3f}–{hi:.3f})",
                "p": fmt_p(float(2 * st.norm.sf(abs(z)))) + p_stars(float(2 * st.norm.sf(abs(z))))}

    rows = []
    for var in terms_uni:
        ou, nu, ru = _fit_terms(data, y, [var], family, time, event, categorical)
        if var in terms_multi:
            om, nm_, rm = _fit_terms(data, y, terms_multi, family, time, event, categorical)
        else:
            om = nm_ = rm = None
        for nm in nu[1:]:
            if "=" not in nm:
                continue
            _, lev = nm.split("=", 1)
            u = _one(ou, nu, ru, nm)
            if om is not None and nm in nm_:
                m = _one(om, nm_, rm, nm)
                rows.append({"变量": var, "水平": lev, "参照": ru.get(var, ""),
                             "单因素效应(95%CI)": u["est"], "单因素P": u["p"],
                             "多因素效应(95%CI)": m["est"], "多因素P": m["p"]})
            else:
                rows.append({"变量": var, "水平": lev, "参照": ru.get(var, ""),
                             "单因素效应(95%CI)": u["est"], "单因素P": u["p"],
                             "多因素效应(95%CI)": "-", "多因素P": "-"})
    return pd.DataFrame(rows)


def uni_multivar(
    df: pd.DataFrame,
    # y 在 family="cox" 时可以不给（用 time/event），必须给默认值，
    # 否则网页驱动会判成"缺少必填参数 y"，Cox 模式直接点不动
    y: str | None = None,
    candidates: list[str] | None = None,
    run: RunContext | None = None,
    family: str = "logistic",
    time: str | None = None,
    event: str | None = None,
    p_enter: float | None = 0.1,
    forced: list[str] | None = None,
    categorical: list[str] | None = None,
    max_terms: int | None = None,
    stepwise: str = "none",
    p_step: float = 0.05,
    digits: int = 3,
    plot: bool = True,
    export: str | tuple[str, ...] | None = None,
    r_code: bool = True,
    name: str | None = None,
) -> Result:
    """一键完成"单因素筛选 + 多因素校正"。

    参数
    ----
    y
        结局列；``family="cox"`` 时可传随访时间列（也可传 ``None``，另用 ``time``）。
    candidates
        候选自变量（临床先验选定的混杂/暴露，不是把所有列都丢进去）。
    p_enter
        单因素 P 小于该值才进入多因素（常用 0.1；写 0.05 会更保守）。
    forced
        无论单因素 P 多少都强制纳入的变量（如年龄、性别等公认混杂）。
    max_terms
        多因素模型最多纳入多少个变量（按单因素 P 从小到大）；用于控制 EPV。
    """
    if family not in FAMILIES:
        raise ValueError(f"family 只能是 {list(FAMILIES)}")
    candidates = [c for c in (candidates or []) if c]
    if not candidates:
        raise ValueError("请选择候选自变量（candidates）")
    if family != "cox" and not y:
        raise ValueError(f"{family} 需要指定结局列 y")
    if family == "cox":
        if not time or not event:
            raise ValueError("Cox 需要 time 与 event")
        outcome_col = y or time
        need_y = [outcome_col, time, event]
    else:
        if not y:
            raise ValueError("需要结局列 y")
        outcome_col = y
        need_y = [y]

    cand = [c for c in dict.fromkeys(candidates) if c not in need_y]
    forced = [c for c in dict.fromkeys(forced or []) if c not in need_y and c not in cand]
    all_terms = forced + cand
    if not all_terms:
        raise ValueError("没有可分析的候选变量")

    cols = list(dict.fromkeys([*need_y, *all_terms]))
    require_columns(df, cols, "单因素+多因素回归")
    data = df[cols].copy()
    if family == "linear":
        data[outcome_col] = pd.to_numeric(data[outcome_col], errors="coerce")
    if family == "cox":
        data[event] = coerce_binary(data[event], event)
        data[time] = pd.to_numeric(data[time], errors="coerce")
    data = data.dropna()
    if len(data) < 20:
        raise ValueError(f"完整样本仅 {len(data)} 例，不足以做多因素回归")
    if family == "logistic":
        events = int(coerce_binary(data[outcome_col], outcome_col).sum())
    elif family == "cox":
        events = int(data[event].sum())
    else:
        events = None

    res = Result.create(name or "单因素+多因素回归", run, family=family, n=int(len(data)),
                        n_candidates=len(cand), p_enter=p_enter)
    if events is not None:
        res.add_metric("events", events)

    # ---- 单因素 ----
    uni = {}
    for t in all_terms:
        try:
            uni[t] = _term_effect(data, outcome_col, t, [], family, time, event, categorical)
        except Exception as exc:  # 某变量完全分离/共线时跳过，不拖垮整体
            uni[t] = {"effect": "-", "p": float("nan"), "df": 0, "levels": 0}
            res.warn(f"{t} 单因素模型失败：{type(exc).__name__}")

    entered = [t for t in forced]
    if p_enter is None:
        entered += [t for t in cand if t not in entered]
        res.add_text("单因素 P 不设进入标准（界面「不限制」），全部候选变量进入多因素。")
    else:
        for t in cand:
            p = uni[t]["p"]
            if p == p and p < p_enter:
                entered.append(t)
    if max_terms and len(entered) > max_terms:
        # 强制纳入的优先保留，其余按单因素 P 排序截断
        rest = [t for t in entered if t not in forced]
        rest.sort(key=lambda t: uni[t]["p"] if uni[t]["p"] == uni[t]["p"] else 1.0)
        entered = forced + rest[: max(0, max_terms - len(forced))]
        res.warn(f"多因素变量数超过上限 {max_terms}，已按单因素 P 截断")

    if stepwise not in {"none", "forward", "backward", "both", "p"}:
        raise ValueError("stepwise 只能是 none / forward / backward / both / p")
    step_path: list[str] = []
    if stepwise != "none" and len(entered) > 1:
        crit = p_step if stepwise == "p" else 0.05
        direction = "both" if stepwise == "p" else stepwise
        current = list(forced)
        pool = [t for t in entered if t not in current]
        if direction == "backward":
            current, pool = list(entered), []
        for _round in range(len(entered) + 5):
            changed = False
            if direction in {"forward", "both"} and pool:
                best, best_p = None, float("inf")
                for t in pool:
                    p_t = _joint_test(data, outcome_col, t, current, family, time, event,
                                      categorical)[0]
                    if p_t == p_t and p_t < best_p:
                        best, best_p = t, p_t
                if best is not None and best_p < crit:
                    current.append(best)
                    pool.remove(best)
                    changed = True
                    step_path.append(f"+{best}（P={best_p:.3f}）")
            if direction in {"backward", "both"} and len(current) > len(forced):
                worst, worst_p = None, -1.0
                for t in current:
                    if t in forced:
                        continue
                    p_t = _joint_test(data, outcome_col, t,
                                      [x for x in current if x != t], family, time, event,
                                      categorical)[0]
                    if p_t == p_t and p_t > worst_p:
                        worst, worst_p = t, p_t
                if worst is not None and worst_p > crit:
                    current.remove(worst)
                    changed = True
                    step_path.append(f"−{worst}（P={worst_p:.3f}）")
            if not changed:
                break
        if step_path:
            res.add_text("逐步回归过程：" + "；".join(step_path))
        entered = [t for t in all_terms if t in current]
        res.add_metric("stepwise", stepwise)
        res.add_metric("stepwise_steps", len(step_path))

    # ---- 多因素 ----
    multi = {}
    multi_tbl = pd.DataFrame()
    if entered:
        if events is not None:
            epv = events / max(len(entered), 1)
            res.add_metric("epv", round(epv, 1))
            if epv < 10:
                res.warn(f"EPV={epv:.1f}<10（每变量事件数不足），多因素结果不稳定")
        for t in entered:
            multi[t] = _term_effect(data, outcome_col, t,
                                    [x for x in entered if x != t], family, time, event,
                                    categorical)
        multi_level_terms = [t for t in all_terms
                             if any(nm.startswith(f"{t}=") for nm in
                                    design_matrix(data, [t], categorical)[1])]
        multi_tbl = _level_table(data, outcome_col, multi_level_terms, entered,
                                 family, time, event, categorical)
        if not multi_tbl.empty:
            res.add_table("multi_level", multi_tbl)
    else:
        res.warn("没有变量达到进入标准，未拟合多因素模型")

    # ---- 汇总表 ----
    unit = FAMILIES[family][0]
    for t in list(uni) + list(multi):
        src = uni[t] if t in uni else multi[t]
        if "est_val" not in src:
            continue
        src["effect"] = (f"{src['est_val']:.{digits}f}"
                         f" ({src['lo_val']:.{digits}f}–{src['hi_val']:.{digits}f})")
        if src.get("levels", 0) > 1:
            src["effect"] = "多水平（见分层表）"
    rows = []
    for t in all_terms:
        rows.append({
            "变量": t,
            f"单因素{unit}(95%CI)": uni[t]["effect"],
            "单因素P": fmt_p(uni[t]["p"]) + p_stars(uni[t]["p"]),
            f"多因素{unit}(95%CI)": multi.get(t, {}).get("effect", "-"),
            "多因素P": (fmt_p(multi[t]["p"]) + p_stars(multi[t]["p"])) if t in multi else "-",
            "纳入多因素": "是" if t in entered else "",
        })
    table = pd.DataFrame(rows)
    res.add_table("uni_multivar", table)

    # 单独两张表，对应界面右侧"批量单因素线性回归"与"多因素线性回归"两个页签：
    # 有些期刊要求单因素与多因素分表排版，而不是并成一列。
    single = pd.DataFrame([{
        "变量": t, f"{unit}(95%CI)": uni[t]["effect"],
        "P值": fmt_p(uni[t]["p"]) + p_stars(uni[t]["p"]),
    } for t in all_terms])
    res.add_table("uni_single", single)
    if entered:
        multi_only = pd.DataFrame([{
            "变量": t, f"{unit}(95%CI)": multi[t]["effect"] if t in multi else "-",
            "P值": (fmt_p(multi[t]["p"]) + p_stars(multi[t]["p"])) if t in multi else "-",
        } for t in entered])
        res.add_table("multi_only", multi_only)
    res.add_metric("n_entered", len(entered))
    res.add_metric("entered", entered)

    refs = {}
    for t in entered or all_terms:
        _, _, r = design_matrix(data, [t], categorical)
        refs.update(r)
    if refs:
        res.add_metric("reference_levels", refs)
        res.add_text("分类变量参考水平：" + "；".join(f"{k}={v}" for k, v in refs.items()))

    crit_text = "不限制" if p_enter is None else f"P<{p_enter:g}"
    res.add_text(
        f"单因素筛选标准：{crit_text}，最终纳入 {len(entered)} 个变量"
        f"（{'、'.join(entered) if entered else '无'}）；所有模型使用同一完整样本 n={len(data)}。"
    )
    if family != "linear":
        res.add_text("多分类变量以整体似然比检验判断是否纳入，逐水平效应见 multi_level 表。")
    res.add_text("单因素 P 仅用于筛选，不能作为最终结论；结论以多因素校正后为准。")
    if family == "cox":
        # Cox 的全部解释都建立在比例风险假设上，交付前必须提醒核对
        res.add_text("Cox 的 HR 只有在比例风险假设成立时才可解释为「恒定风险比」；"
                     "请再用「比例风险检验」（Schoenfeld 残差）核对，假设不成立时应改用时依系数 Cox 或分层 Cox。")

    # ---- 森林图（单因素 / 多因素）----
    if plot:
        from .forest import forest_plot

        def _forest_rows(src: dict, terms: list[str]) -> list[dict]:
            """多水平分类变量拆成每个水平一行：只画第一个哑变量会漏掉最强的效应。"""
            rows: list[dict] = []
            for t in terms:
                d = src.get(t) or {}
                if "est_val" not in d:
                    continue
                pl = d.get("per_level") or []
                if len(pl) > 1:
                    ref_lv = d.get("ref") or "参考"
                    for lv in pl:
                        rows.append({"label": f"{t}：{lv['level']} vs {ref_lv}",
                                     "est": lv["est"], "lo": lv["lo"],
                                     "hi": lv["hi"], "p": lv["p"]})
                else:
                    rows.append({"label": t, "est": d["est_val"], "lo": d["lo_val"],
                                 "hi": d["hi_val"], "p": d["p"]})
            return rows

        uni_rows = _forest_rows(uni, all_terms)
        if uni_rows:
            forest_plot(uni_rows, unit=unit, title="单因素回归森林图",
                        label="forest_uni", res=res, digits=digits)
        multi_rows = _forest_rows(multi, entered)
        if multi_rows:
            forest_plot(multi_rows, unit=unit, title="多因素回归森林图",
                        label="forest_multi", res=res, digits=digits)

    if r_code:
        _write_r_code(res, data, outcome_col, entered, family, time, event)

    _export_uni(res, export)
    res.save()
    return res


def _write_r_code(res: Result, data: pd.DataFrame, y: str, terms: list[str],
                  family: str, time: str | None, event: str | None) -> None:
    """写一份可直接运行的 R 脚本（界面最后的「R语言回归分析结果复现」页签）。"""
    def q(name: str) -> str:
        return f"`{name}`"

    path = res.run.dir / "analysis.R"
    lines = [
        "# 由 kunai_std 自动生成：线性/Logistic/Cox 回归复现代码",
        "# 数据列名含中文，统一用反引号引用；read.csv 需 check.names = FALSE",
        f'd <- read.csv("{res.run.run_id}_data.csv", check.names = FALSE,',
        '              fileEncoding = "UTF-8-BOM")',
        "",
    ]
    keep = [c for c in dict.fromkeys([y, *(terms or []), *([time] if time else []),
                                      *([event] if event else [])]) if c in data.columns]
    data[keep].to_csv(res.run.dir / f"{res.run.run_id}_data.csv", index=False,
                      encoding="utf-8-sig")

    if family == "linear":
        rhs = " + ".join(q(t) for t in terms) if terms else "1"
        lines += [f"m <- lm({q(y)} ~ {rhs}, data = d)", "summary(m)",
                  "confint(m)   # 95%CI"]
    elif family == "logistic":
        rhs = " + ".join(q(t) for t in terms) if terms else "1"
        lines += [f"m <- glm({q(y)} ~ {rhs}, data = d, family = binomial())",
                  "summary(m)",
                  "exp(cbind(OR = coef(m), confint(m)))   # OR 与 95%CI"]
    else:
        rhs = " + ".join(q(t) for t in terms) if terms else "1"
        lines += ["library(survival)",
                  f"m <- coxph(Surv({q(time)}, {q(event)}) ~ {rhs}, data = d)",
                  "summary(m)"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    res.add_metric("r_code", str(path))
    res.add_text(f"R 复现代码与数据已写出：{path.name}（配套 {res.run.run_id}_data.csv）。")


def _export_uni(res: Result, export) -> None:
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    files: list[str] = []
    for key in ("uni_multivar", "multi_level"):
        if key not in res.tables:
            continue
        t = res.tables[key]
        if "excel" in exports:
            files.append(str(write_xlsx_table(res.run.tables_dir / f"{key}.xlsx",
                                              t.astype(str).values.tolist(),
                                              sheet_name=key[:28])))
        if "word" in exports:
            files.append(str(write_docx_table(res.run.tables_dir / f"{key}.docx",
                                              [list(t.columns)] + t.astype(str).values.tolist(),
                                              title="表 单因素与多因素回归")))
    if files:
        res.add_metric("files", files)
