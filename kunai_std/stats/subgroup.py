"""亚组分析与森林图：回答"这个效应在所有人群里都成立吗"。

必须给的三样东西
----------------
1. **各亚组的效应值**（OR/HR/β）与 95%CI —— 森林图的主体
2. **交互作用 P**（LRT：``暴露×亚组`` 是否显著）—— 判断"效应是否异质"的唯一正规依据
3. **每格样本量与事件数** —— 事件太少（<10）时亚组结论不可信，必须标注

常见错误
--------
* 拿"各亚组内 P 是否<0.05"当交互检验 → 错误。正确做法是加交互项的似然比检验
* 亚组内多组比较不校正 → 本模块保留原始 P，并在提示里要求谨慎解读
* 亚组变量与暴露高度相关（如按暴露本身分层）→ 直接报错
* 三水平暴露做交互时只乘第一个哑变量 → 交互项自由度少算，P 值偏大（已修）
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from .common import parse_exports
from ..core.config import RunContext
from ..core.io import fmt_p, p_stars, style
from ..core.result import Result
from ..core.validate import binary_array, coerce_binary, require_columns
from .adjust import _fit_matrix_names
from .linear import design_matrix


def _fit_cat(df: pd.DataFrame, y: str, exposure: str, adjust: list[str], family: str,
             time: str | None, event: str | None,
             categorical: list[str] | None = None) -> dict:
    """与 adjust._fit 同口径，但支持显式分类变量（界面「请选择分类自变量」）。"""
    xs = [exposure, *adjust]
    X, names, refs = design_matrix(df, xs, categorical)
    out = _fit_matrix_names(X, names, df, y, family, time, event)
    out.update({"idx": [i for i, nm in enumerate(names)
                        if nm == exposure or nm.startswith(f"{exposure}=")],
                "names": names, "refs": refs})
    return out


def _model_cols(y: str, exposure: str, adjust: list[str], family: str,
                time: str | None, event: str | None) -> list[str]:
    """参与建模的全部列。缺失值必须在拟合前整行剔除。

    以前只对 outcome/exposure/亚组变量 dropna，协变量有缺失时 ``lstsq`` 会把整行
    算成 NaN，系数与 CI 静默变成 nan —— 图上是一条空线段，表格里是 "nan–nan"，
    没有任何报错。
    """
    cols = [y, exposure, *adjust]
    if family == "cox":
        cols += [time, event]
    return [c for c in dict.fromkeys(cols) if c]


def _clean(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    keep = [c for c in cols if c in df.columns]
    return df.dropna(subset=keep) if keep else df


def _events(df: pd.DataFrame, outcome: str, family: str, event: str | None) -> int | None:
    """该格的事件数。线性回归没有"事件"概念，返回 None。"""
    try:
        if family == "logistic":
            return int(coerce_binary(df[outcome], outcome).sum())
        if family == "cox":
            return int(binary_array(df[event], event).sum())
    except Exception:                     # pragma: no cover - 单水平等异常情形
        return None
    return None


def _effect(df: pd.DataFrame, y: str, exposure: str, adjust: list[str], family: str,
            time: str | None, event: str | None, ref_level: str | None = None,
            categorical: list[str] | None = None) -> dict:
    df = _clean(df, _model_cols(y, exposure, adjust, family, time, event))
    out = _fit_cat(df, y, exposure, adjust, family, time, event, categorical)
    names = out["names"]
    cand = [i for i, nm in enumerate(names) if nm == exposure or nm.startswith(f"{exposure}=")]
    if not cand:
        raise ValueError(f"模型中没有找到暴露项 {exposure}，请检查编码")
    if len(cand) > 1:
        # 多水平暴露：默认取最高水平 vs 参考，或按 ref_level 指定
        pick = None
        for i in cand:
            nm = names[i]
            if ref_level and nm.endswith(f"={ref_level}"):
                pick = i
                break
        i = pick if pick is not None else cand[-1]
    else:
        i = cand[0]
    b, se = float(out["beta"][i]), float(out["se"][i])
    z = b / se if se > 0 else float("nan")
    p = float(2 * st.norm.sf(abs(z)))
    if family == "linear":
        est, lo, hi = b, b - 1.96 * se, b + 1.96 * se
    else:
        est, lo, hi = float(np.exp(b)), float(np.exp(b - 1.96 * se)), float(np.exp(b + 1.96 * se))
    return {"name": names[i], "est": est, "lo": lo, "hi": hi, "p": p,
            "n": out["n"], "events": out.get("events"), "loglik": out["loglik"]}


def _interaction_p(df: pd.DataFrame, y: str, exposure: str, subgroup: str, adjust: list[str],
                   family: str, time: str | None, event: str | None,
                   categorical: list[str] | None = None) -> tuple[float, int, int]:
    """暴露×亚组 的似然比检验。返回 (P, 交互项自由度, 参与拟合的样本量)。

    多水平暴露必须**每个暴露哑变量都乘每个亚组哑变量**：三水平暴露×二水平亚组
    是 2×1=2 个交互项、自由度 2。早期只乘第一个暴露哑变量，自由度恒为亚组水平数-1，
    P 值系统性偏大，本该显著的异质性会被判成"无交互"。
    """
    df = _clean(df, _model_cols(y, exposure, adjust, family, time, event) + [subgroup])
    xs = [exposure, subgroup, *adjust]
    # 数字编码的亚组也按水平建模，交互项与分层展示使用同一组别定义。
    X, names, _ = design_matrix(df, xs, [*(categorical or []), subgroup])
    e_idx = [i for i, nm in enumerate(names)
             if nm == exposure or nm.startswith(f"{exposure}=")]
    s_idx = [i for i, nm in enumerate(names) if nm.startswith(f"{subgroup}=")]
    if not s_idx:
        raise ValueError(f"亚组变量 {subgroup} 不是分类变量或只有一个水平")
    if not e_idx:
        raise ValueError(f"模型中没有找到暴露项 {exposure}")
    base = _fit_matrix_names(X, names, df, y, family, time, event)
    inter = np.column_stack([X[:, i] * X[:, j] for i in e_idx for j in s_idx])
    Xf = np.hstack([X, inter])
    full = _fit_matrix_names(Xf, names + [f"_inter{k}" for k in range(inter.shape[1])],
                             df, y, family, time, event)
    lr = 2 * (full["loglik"] - base["loglik"])
    dof = inter.shape[1]
    return float(st.chi2.sf(max(lr, 0), dof)), dof, int(len(df))


def subgroup_analysis(
    df: pd.DataFrame,
    outcome: str,
    exposure: str,
    subgroups: list[str],
    run: RunContext | None = None,
    family: str = "logistic",
    time: str | None = None,
    event: str | None = None,
    adjust: list[str] | None = None,
    min_n: int = 10,
    min_events: int = 10,
    categorical: list[str] | None = None,
    exposure_type: str | None = None,
    digits: int = 3,
    forest_colors: dict[str, str] | None = None,
    forest_title: str | None = None,
    dpi: int = 300,
    fmt: str = "png",
    plot: bool = True,
    export: str | tuple[str, ...] | None = None,
) -> Result:
    """按多个亚组变量分层，输出效应值、交互 P 与森林图（界面「亚组分析及森林图」）。

    参数
    ----
    outcome
        结局列（logistic 需二分类；cox 下为事件列，需同时给 time）。
    exposure
        主要暴露（二分类或连续；多分类暴露需指定参考水平）。
    subgroups
        分层变量（分类变量；连续变量会按中位数二分并提示）。
    adjust
        每个亚组模型内校正的协变量（不要包含亚组变量本身）。
        **给了 adjust 时会同时输出未校正与校正两套结果**，对应界面四个结果页签。
    categorical
        强制按分类处理的协变量（界面「请选择分类自变量」）。
    exposure_type
        ``"binary"`` 把暴露按 0/1 编码（非 0 一律记为 1）；``"continuous"`` 强制数值；
        缺省自动判断。
    min_n / min_events
        亚组最小样本量与最小事件数。任一不足则只列 n 与事件数、不做估计：
        10 例 2 个事件的 OR 置信区间宽到没有信息量，画进森林图反而误导。
    forest_colors
        森林图配色：``{"point": 主色, "overall": 总体色, "ci": 区间色}``。
    """
    if exposure_type in (None, "", "auto"):     # 界面下拉的 "auto" 等价于不指定
        exposure_type = None
    adjust = [a for a in (adjust or []) if a not in subgroups]
    for sg in subgroups:
        if sg == exposure:
            raise ValueError(f"亚组变量不能是暴露本身（{exposure}）：按暴露分层看暴露的效应没有意义")
    need = [outcome, exposure, *subgroups, *adjust]
    if time:
        need.append(time)
    if family == "cox" and event:
        need.append(event)
    require_columns(df, need, "亚组分析")
    data = df.copy()
    if family == "logistic":
        data[outcome] = coerce_binary(data[outcome], outcome)
    elif family == "cox":
        if not time or not event:
            raise ValueError("Cox 亚组分析需要 time 与 event")
        data[event] = coerce_binary(data[event], event)
        data[time] = pd.to_numeric(data[time], errors="coerce")
    else:
        data[outcome] = pd.to_numeric(data[outcome], errors="coerce")

    if exposure_type == "binary" or (
        exposure_type is None and data[exposure].nunique() == 2
    ):
        data[exposure] = coerce_binary(data[exposure], exposure)
    elif exposure_type == "continuous":
        data[exposure] = pd.to_numeric(data[exposure], errors="coerce")

    res = Result.create("亚组分析与森林图", run, n=int(len(data)), family=family,
                        exposure_type=exposure_type or "auto",
                        n_subgroups=len(subgroups))

    # 连续亚组变量先统一二分，两套模型（未校正/校正）用同一套分组
    for sg in subgroups:
        s_ = data[sg]
        if pd.api.types.is_numeric_dtype(s_) and s_.nunique() > 4:
            med = float(s_.median())
            data[sg] = pd.Series(np.where(s_ > med, f">{med:g}", f"≤{med:g}"),
                                 index=data.index, name=sg)
            res.warn(f"{sg} 为连续变量，已按中位数 {med:g} 二分（信息有损，建议改用原始"
                     f"连续变量做交互检验）")

    interaction_rows: list[dict] = []

    def _run(adj: list[str], suffix: str) -> tuple[pd.DataFrame, dict, list[dict]]:
        overall = _effect(data, outcome, exposure, adj, family, time, event,
                          categorical=categorical)
        rows: list[dict] = []
        blocks: list[dict] = []
        for sg in subgroups:
            levels = sorted(data[sg].astype("string").dropna().unique().tolist())
            p_int, dof_int, n_int = float("nan"), None, None
            try:
                p_int, dof_int, n_int = _interaction_p(
                    data, outcome, exposure, sg, adj, family, time, event,
                    categorical=categorical)
            except Exception as exc:      # pragma: no cover
                res.warn(f"{sg} 交互检验失败：{type(exc).__name__}: {exc}")
            if not suffix:
                interaction_rows.append({
                    "亚组": sg, "交互P": fmt_p(p_int) if p_int == p_int else "-",
                    "自由度": dof_int if dof_int is not None else "-",
                    "参与拟合 n": n_int if n_int is not None else "-",
                    "结论": ("存在效应修饰" if (p_int == p_int and p_int < 0.05)
                             else "未见效应修饰" if p_int == p_int else "无法检验"),
                })
            level_rows: list[dict] = []
            few_events: list[str] = []
            for lv in levels:
                sub = _clean(data.loc[data[sg].astype("string") == lv],
                             _model_cols(outcome, exposure, adj, family, time, event))
                ev = _events(sub, outcome, family, event)
                note = ""
                if len(sub) < max(min_n, len(adj) + 5):
                    note = "样本量不足"
                elif ev is not None and ev < min_events:
                    note = f"事件数<{min_events}"
                    few_events.append(f"{lv}({ev})")
                if note:
                    rows.append({"亚组": sg, "水平": lv, "n": len(sub),
                                 "事件数": ev if ev is not None else "-",
                                 "效应值": None, "95%CI": "-", "P值": "-",
                                 "交互P": fmt_p(p_int) if p_int == p_int else "-",
                                 "备注": note})
                    level_rows.append({"label": f"  {lv}", "est": None, "lo": None,
                                       "hi": None, "n": len(sub),
                                       "events": ev, "p": "-", "note": note})
                    continue
                try:
                    ef = _effect(sub, outcome, exposure, adj, family, time, event,
                                 categorical=categorical)
                except Exception as exc:  # pragma: no cover
                    res.warn(f"{sg}={lv} 模型失败：{type(exc).__name__}")
                    continue
                p_txt = fmt_p(ef["p"]) + p_stars(ef["p"])
                rows.append({
                    "亚组": sg, "水平": lv, "n": ef["n"],
                    "事件数": ef.get("events") if ef.get("events") is not None else "-",
                    "效应值": round(ef["est"], digits),
                    "95%CI": f"{ef['lo']:.{digits}f}–{ef['hi']:.{digits}f}",
                    "P值": p_txt,
                    "交互P": fmt_p(p_int) if p_int == p_int else "-",
                    "备注": "",
                })
                level_rows.append({"label": f"  {lv}", "est": ef["est"], "lo": ef["lo"],
                                   "hi": ef["hi"], "n": ef["n"],
                                   "events": ef.get("events"), "p": p_txt, "note": ""})
            if few_events:
                res.warn(f"{sg} 中 {'、'.join(few_events)} 事件数不足 {min_events}，"
                         f"该格未做估计（森林图中留空）")
            blocks.append({"subgroup": sg,
                           "p_int": fmt_p(p_int) if p_int == p_int else "-",
                           "levels": level_rows})
        table = pd.DataFrame(rows)
        res.add_table("subgroup" + suffix, table)
        if plot and blocks:
            _forest(blocks, overall, family, res,
                    key="subgroup_forest" + suffix,
                    colors=forest_colors,
                    title=forest_title or ("亚组分析森林图（未校正）" if suffix
                                           else "亚组分析森林图"),
                    digits=digits, dpi=dpi, fmt=fmt,
                    overall_label="总体（未校正）" if suffix else "总体（校正后）")
        return table, overall, blocks

    if adjust:
        _run([], "_uni")
        table, overall, blocks = _run(adjust, "")
        res.add_text("已同时给出未校正（subgroup_uni）与校正（subgroup）两套结果，"
                     "投稿时以校正结果为主，未校正可作为敏感性分析。")
    else:
        table, overall, blocks = _run([], "")

    if interaction_rows:
        res.add_table("interaction", pd.DataFrame(interaction_rows))

    res.add_metric("overall_effect", round(overall["est"], 4))
    res.add_metric("overall_ci", f"{overall['lo']:.3f}–{overall['hi']:.3f}")
    n_sig = sum(1 for r in interaction_rows if r["结论"] == "存在效应修饰")
    res.add_metric("n_sig_interaction", n_sig)
    sig_int = [r["亚组"] for r in interaction_rows if r["结论"] == "存在效应修饰"]
    res.add_text(
        f"总体效应 {overall['est']:.3f}（95%CI {overall['lo']:.3f}–{overall['hi']:.3f}）。"
        "交互 P 来自暴露×亚组的似然比检验，P>0.05 表示各亚组效应无统计学异质性。"
    )
    if sig_int:
        res.warn(f"以下亚组存在交互作用（P<0.05）：{sig_int}，需谨慎做亚组结论")
    res.add_text(
        "亚组分析属探索性：即使交互 P<0.05，也需在讨论中说明机制与既往证据，"
        "不能用「某亚组 P<0.05」替代交互检验。亚组内 P 值不做多重校正时只作描述。"
    )
    _export_subgroup(res, export)
    res.save()
    return res


def _is_sig(p_text: str) -> bool:
    t = str(p_text).replace("<", "").replace("*", "").strip()
    try:
        return float(t) < 0.05
    except ValueError:
        return False


def _forest(blocks: list[dict], overall: dict, family: str, res: Result,
            key: str = "subgroup_forest", colors: dict | None = None,
            title: str | None = None, digits: int = 3, dpi: int = 300,
            fmt: str = "png", overall_label: str = "总体") -> None:
    """亚组森林图：左侧分组标签 + 右侧 n / 事件数 / 效应（95%CI）/ P / 交互P。

    期刊里的亚组森林图必须让读者一眼看到"这一格有多少人、多少事件"，
    只有点和线的图会被审稿人要求重画；亚组名单独作粗体行、下面挂各水平，
    多个亚组混在一起时才分得清层次。
    """
    colors = colors or {}
    c_point = colors.get("point", "#2f54eb")
    c_overall = colors.get("overall", "#eb2f96")
    c_ci = colors.get("ci", "#595959")
    ref = 1.0 if family != "linear" else 0.0
    unit = "OR" if family == "logistic" else "HR" if family == "cox" else "β"

    items: list[tuple[str, dict | None, str]] = [("overall", overall, overall_label)]
    for b in blocks:
        items.append(("header", b, b["subgroup"]))
        for lv in b["levels"]:
            items.append(("level", lv, lv["label"]))
    n_items = len(items)
    row_h = 0.36
    fig_h = max(3.2, row_h * (n_items + 2) + 1.5)

    plt = style()
    fig = plt.figure(figsize=(9.2, fig_h))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.25, 1.0], wspace=0.03,
                          left=0.24, right=0.985,
                          top=1 - 0.55 / fig_h, bottom=0.75 / fig_h)
    ax = fig.add_subplot(gs[0])
    axt = fig.add_subplot(gs[1], sharey=ax)
    axt.set_xlim(0, 1)
    axt.axis("off")

    top = n_items + 0.6
    ax.set_ylim(0.2, top + 0.9)
    labels: list[str] = []
    bold: list[bool] = []
    ests_lo: list[float] = []
    ests_hi: list[float] = []

    for i, (kind, obj, lab) in enumerate(items):
        y = top - i
        if kind == "overall":
            ax.plot([obj["lo"], obj["hi"]], [y, y], color=c_ci, lw=1.5)
            ax.scatter(obj["est"], y, s=95, marker="D", color=c_overall, zorder=3)
            ests_lo.append(obj["lo"])
            ests_hi.append(obj["hi"])
            axt.text(0.00, y, f"{obj['n']}", fontsize=8.5, va="center")
            axt.text(0.13, y, f"{obj.get('events') if obj.get('events') is not None else '—'}",
                     fontsize=8.5, va="center")
            axt.text(0.28, y, f"{obj['est']:.{digits}f}（{obj['lo']:.{digits}f}–"
                             f"{obj['hi']:.{digits}f}）", fontsize=8.5, va="center")
            axt.text(0.82, y, fmt_p(obj["p"]), fontsize=8.5, va="center")
        elif kind == "header":
            ax.axhline(y - 0.42, color="#ededed", lw=0.9)
            axt.text(0.91, y, obj["p_int"], fontsize=8.5, va="center", color="#8c8c8c")
        else:
            if obj["est"] is not None:
                ax.plot([obj["lo"], obj["hi"]], [y, y], color=c_ci, lw=1.2)
                ax.scatter(obj["est"], y, s=52, color=c_point, zorder=3)
                ests_lo.append(obj["lo"])
                ests_hi.append(obj["hi"])
                axt.text(0.28, y, f"{obj['est']:.{digits}f}（{obj['lo']:.{digits}f}–"
                                 f"{obj['hi']:.{digits}f}）", fontsize=8.5, va="center")
            else:
                axt.text(0.28, y, obj["note"] or "—", fontsize=8, va="center",
                         color="#bfbfbf")
            axt.text(0.00, y, f"{obj['n']}", fontsize=8.5, va="center")
            axt.text(0.13, y, f"{obj['events'] if obj['events'] is not None else '—'}",
                     fontsize=8.5, va="center")
            axt.text(0.82, y, str(obj["p"]), fontsize=8.5, va="center")
        labels.append(lab)
        bold.append(kind in ("overall", "header"))

    # 列标题
    yh = top + 0.55
    for x, name in ((0.00, "n"), (0.13, "事件"), (0.28, f"{unit}（95%CI）"),
                    (0.82, "P"), (0.91, "交互P")):
        axt.text(x, yh, name, fontsize=8.5, fontweight="bold", va="center")
    ax.axhline(yh - 0.3, color="#d9d9d9", lw=0.9)

    # 横轴范围：极端 CI（如 0.01–120）会把其余点压成一条竖线，按分位裁一下
    clipped = False
    if family == "linear":
        lo_x = min(min(ests_lo), 0.0)
        hi_x = max(max(ests_hi), 0.0)
        pad = max((hi_x - lo_x) * 0.1, 1e-6)
        ax.set_xlim(lo_x - pad, hi_x + pad)
    else:
        lo_x = max(min(ests_lo), ref * 0.02)
        hi_x = min(max(ests_hi), ref * 60)
        clipped = any(v < lo_x or v > hi_x for v in ests_lo + ests_hi)
        ax.set_xscale("log")
        ax.set_xlim(lo_x * 0.9, hi_x * 1.1)
        # 对数轴默认会给 4×10⁻¹ 这种科学计数刻度，临床读者读不出"0.4"；
        # 固定成 0.1/0.2/0.5/1/2/5/10 这类整数，落在范围内的才画
        from matplotlib.ticker import (FixedLocator, FuncFormatter, NullFormatter,
                                       NullLocator)

        cand = [0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 50.0, 100.0]
        ticks = [t for t in cand if lo_x * 0.9 <= t <= hi_x * 1.1]
        if len(ticks) < 3:
            ticks = list(np.round(np.geomspace(lo_x * 0.9, hi_x * 1.1, 4), 3))
        ax.xaxis.set_major_locator(FixedLocator(ticks))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
        ax.xaxis.set_minor_formatter(NullFormatter())
        ax.xaxis.set_minor_locator(NullLocator())

    ax.axvline(ref, color="black", ls=":", lw=0.9)
    ax.axvline(overall["est"], color=c_overall, ls="--", lw=0.9, alpha=0.7)
    ax.set_yticks([top - i for i in range(n_items)], labels)
    ticklabels = ax.get_yticklabels()
    for t, b in zip(ticklabels, bold, strict=False):
        if b:
            t.set_fontweight("bold")
    ax.tick_params(axis="y", length=0, labelsize=8.5)
    ax.set_xlabel(f"{unit}（95%CI）")
    ax.grid(axis="x", ls=":", color="#ededed")
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.set_title(title or "亚组分析森林图", fontsize=10.5, loc="left")
    if clipped:
        fig.text(0.24, 0.012, "注：部分置信区间超出横轴范围，区间被截断显示",
                 fontsize=7.5, color="#8c8c8c")
    key = key if fmt == "png" else f"{key}.{fmt}"
    res.add_figure(fig, key, dpi=dpi)
    plt.close(fig)


def _export_subgroup(res: Result, export) -> None:
    """导出亚组表（Excel/Word 三线表）。森林图已存 png，可在 Word 中插入。"""
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    files: list[str] = []
    for key, title in (("subgroup", "表 亚组分析（校正后）"),
                       ("subgroup_uni", "表 亚组分析（未校正）"),
                       ("interaction", "表 各亚组变量的交互作用检验")):
        if key not in res.tables:
            continue
        t = res.tables[key]
        if "excel" in exports:
            files.append(str(write_xlsx_table(
                res.run.tables_dir / f"{key}.xlsx", t.astype(str).values.tolist(),
                sheet_name=key[:28])))
        if "word" in exports:
            files.append(str(write_docx_table(
                res.run.tables_dir / f"{key}.docx",
                [list(t.columns)] + [list(map(str, r)) for r in t.itertuples(index=False)],
                title=title)))
    if files:
        res.add_metric("files", files)
