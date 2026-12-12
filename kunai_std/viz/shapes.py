"""形状类图形：柱、条、饼、环、面积、气泡、雷达、树图。

为什么单独一个模块
------------------
``plots.py`` 解决的是"审稿人要求但 matplotlib 没有现成函数"的图（桑基、雨云、
瀑布、带风险的 KM）；这里解决另一半高频需求——**医生在 GraphPad/Origin 里
最常画的那几种形状图**。两者共用同一套主题、字体与产物协议。

设计取舍（重要）
----------------
1. **不引入 seaborn / squarify**。柱状误差线、树图布局都能用 numpy 手写，
   多一个依赖就多一份装不上的风险（医院内网常离线）。
2. **误差线口径必须显式**。期刊图里 "bar ± SE" 与 "bar ± SD" 外观一样、
   含义差很远，故 ``err`` 参数必须在调用处写清，默认 ``se`` 并在图注里标注。
3. **饼图类超过 8 类一律合并"其他"**。不是美观问题：小扇区标签必然重叠，
   读者读到的是噪声。
4. 所有函数返回 ``Result``，与平台其余命令一致，产物落 ``figures/``。

对外命令（registry 里的入口）
------------------------------
``bar`` / ``bar_grouped`` / ``bar_stacked`` / ``barh`` / ``pie`` / ``bar_pie``
``area`` / ``line_multi`` / ``bubble`` / ``radar`` / ``treemap``
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from matplotlib.ticker import FormatStrFormatter, StrMethodFormatter

from ..core import theme
from ..core.io import style
from ..core.result import Result
from ..core.validate import require_columns

__all__ = [
    "bar", "bar_grouped", "bar_stacked", "barh", "pie", "bar_pie",
    "pie_collection",
    "bar_pct", "bar_pct_cut", "river_origami", "bar_count_stack",
    "matrix_stack", "facet_stack_line", "bar_stack_break",
    "bar_3d_group_stack", "area",
    "line_multi", "bubble", "radar", "treemap", "lollipop", "density",
]

#: 误差线口径 → 中文标注（写进图注，避免"±"含义不明）
_ERR_CN = {"se": "标准误 SE", "sd": "标准差 SD", "ci": "95% 置信区间", "none": ""}

#: 汇总口径 → 坐标轴与图注里的中文
_AGG_CN = {"sum": "合计", "mean": "均值", "median": "中位数"}


def _legend_top(ax, ncol: int | None = None, title: str | None = None) -> None:
    """把图例移到坐标区上方横排。

    ``ax.legend()`` 默认 ``loc="best"`` 会自己找一个"不挡数据"的位置；但柱状图
    柱子高、内部几乎没有空位时，它仍然会落在轴内，直接压住柱子（实测并列柱
    尤其明显：图例框盖在左起第一根柱子的中下部）。改成轴外上方横排后，
    ``tight_layout`` 会把这块高度算进去，不再与数据抢位置。
    """
    handles, labels = ax.get_legend_handles_labels()
    if not handles:
        return
    ax.legend(handles, labels, frameon=False, fontsize=8,
              loc="lower left", bbox_to_anchor=(0.0, 1.01),
              ncol=ncol or len(handles), columnspacing=1.3, handlelength=1.2,
              title=title, title_fontsize=8, borderaxespad=0.0)


def _plt():
    """统一入口：先套期刊风格再 import pyplot（顺序反了 rcParams 不生效）。"""
    return style()


def _colors(n: int) -> list:
    pal = list(theme.palette())
    if not pal:
        pal = ["#4C72B0"]
    return [pal[i % len(pal)] for i in range(max(n, 1))]


def _num(df: pd.DataFrame, col: str, ctx: str) -> pd.Series:
    """取一列并转数值；非数值列直接报错，不做静默丢弃。"""
    require_columns(df, [col], ctx)
    s = pd.to_numeric(df[col], errors="coerce")
    if s.notna().sum() == 0:
        raise ValueError(f"{ctx}：列 {col} 没有可用数值")
    return s


def _agg(values: pd.Series, how: str) -> float:
    how = (how or "mean").lower()
    if how in ("mean", "avg"):
        return float(values.mean())
    if how in ("median", "med"):
        return float(values.median())
    if how in ("sum", "total"):
        return float(values.sum())
    raise ValueError(f"未知汇总方式：{how}（可选 mean/median/sum）")


def _err(values: pd.Series, kind: str) -> float:
    """误差线半宽：se / sd / ci（正态近似 1.96·SE）/ none。"""
    kind = (kind or "se").lower()
    n = int(values.notna().sum())
    if kind == "none" or n < 2:
        return 0.0
    sd = float(values.std(ddof=1))
    se = sd / np.sqrt(n)
    if kind == "sd":
        return sd
    if kind == "se":
        return se
    if kind in ("ci", "95ci"):
        return 1.96 * se
    raise ValueError(f"未知误差线：{kind}（可选 se/sd/ci/none）")


def _finish(fig, name: str, key: str, note: str = "", **meta) -> Result:
    res = Result.create(name, None, **meta)
    res.add_figure(fig, key)
    _plt().close(fig)
    res.add_text(note or f"已生成{name}。")
    res.save()
    return res


# ---------------------------------------------------------------------------
# 柱状 / 条形
# ---------------------------------------------------------------------------
def bar(
    data: pd.DataFrame,
    x: str,
    y: str,
    by: str | None = None,
    agg: str = "mean",
    err: str = "se",
    sort: bool = True,
    ylabel: str | None = None,
    title: str = "",
    fmt: str = "png",
):
    """单组柱状图：按 ``x`` 分组汇总 ``y``，误差线口径由 ``err`` 指定。

    ``by`` 传入第二个分类变量时退化为"分组柱"（并列两组），与
    :func:`bar_grouped` 的区别是这里只允许两水平，够用即可。
    """
    plt = _plt()
    require_columns(data, [x, y], "柱状图")
    df = data.copy()
    df[y] = _num(df, y, "柱状图")
    df = df.dropna(subset=[y])

    if by:
        require_columns(df, [by], "柱状图")
        groups = list(pd.unique(df[by].astype(str)))
        if len(groups) > 6:
            raise ValueError(f"{by} 有 {len(groups)} 个水平，柱状图最多 6 组；请先合并")
        cats = list(pd.unique(df[x].astype(str)))
        if sort and not pd.api.types.is_numeric_dtype(df[x]):
            cats = (df.groupby(df[x].astype(str))[y].apply(lambda s: _agg(s, agg))
                    .sort_values(ascending=False).index.tolist())
        width = 0.8 / len(groups)
        fig, ax = plt.subplots(figsize=(max(4.6, 0.62 * len(cats) * len(groups) + 2.0), 3.9))
        colors = _colors(len(groups))
        for gi, g in enumerate(groups):
            sub = df[df[by].astype(str) == g]
            vals, errs = [], []
            for c in cats:
                s = sub[sub[x].astype(str) == c][y]
                vals.append(_agg(s, agg) if len(s) else np.nan)
                errs.append(_err(s, err) if len(s) else 0)
            pos = np.arange(len(cats)) + (gi - (len(groups) - 1) / 2) * width
            ax.bar(pos, vals, width * 0.92, yerr=errs, capsize=2.4, color=colors[gi],
                   edgecolor="white", linewidth=.6, label=g,
                   error_kw={"elinewidth": .9, "ecolor": "#4b5563"})
        ax.set_xticks(np.arange(len(cats)), [str(c) for c in cats],
                      rotation=0 if len(cats) <= 6 else 35,
                      ha="right" if len(cats) > 6 else "center")
        _legend_top(ax, ncol=len(groups), title=by)
        note = f"分组变量：{by}（{len(groups)} 组）"
    else:
        cats = list(pd.unique(df[x].astype(str)))
        stats_ = df.groupby(df[x].astype(str))[y]
        rows = [(c, _agg(stats_.get_group(c), agg), _err(stats_.get_group(c), err),
                 int(stats_.get_group(c).notna().sum())) for c in cats]
        if sort:
            rows.sort(key=lambda r: (np.isnan(r[1]), -r[1] if not np.isnan(r[1]) else 0))
        cats = [r[0] for r in rows]
        fig, ax = plt.subplots(figsize=(max(4.2, 0.66 * len(cats) + 1.8), 3.8))
        ax.bar(np.arange(len(cats)), [r[1] for r in rows], yerr=[r[2] for r in rows],
               capsize=2.6, color=_colors(1)[0], edgecolor="white", linewidth=.6,
               error_kw={"elinewidth": .9, "ecolor": "#4b5563"}, width=.66)
        ax.set_xticks(np.arange(len(cats)), cats, rotation=0 if len(cats) <= 6 else 35,
                      ha="right" if len(cats) > 6 else "center")
        note = "；".join(f"{r[0]} n={r[3]}" for r in rows[:8])

    ax.set_xlabel(x)
    ax.set_ylabel(ylabel or f"{y}（{agg}）")
    if title:
        ax.set_title(title)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e8ebf2", linewidth=.7)
    ax.set_axisbelow(True)
    if err and err != "none":
        note += f"｜误差线 = {_ERR_CN.get(err, err)}"
    fig.tight_layout()
    return _finish(fig, "柱状图", f"bar.{fmt}" if fmt != "png" else "bar",
                   f"柱高为{agg}，{note}。", n=int(len(df)))


def barh(
    data: pd.DataFrame,
    label: str,
    value: str,
    agg: str = "mean",
    top: int = 15,
    title: str = "",
    xlabel: str | None = None,
):
    """水平条形图（排序）：类别多、标签长时比竖柱可读。

    通路名、基因名这类长标签场景首选；``top`` 截断到前 N 条，其余丢弃并在图注说明。
    """
    plt = _plt()
    require_columns(data, [label, value], "条形图")
    df = data.copy()
    df[value] = _num(df, value, "条形图")
    df = df.dropna(subset=[value])
    g = df.groupby(df[label].astype(str))[value].apply(lambda s: _agg(s, agg))
    g = g.sort_values(ascending=True)
    cut = max(1, int(top or 15))
    dropped = max(0, len(g) - cut)
    g = g.tail(cut)
    fig, ax = plt.subplots(figsize=(5.4, max(3.0, 0.30 * len(g) + 1.5)))
    colors = [_colors(len(g))[i] for i in range(len(g))]
    ax.barh(np.arange(len(g)), g.values, color=colors, height=.68,
            edgecolor="white", linewidth=.5)
    ax.set_yticks(np.arange(len(g)), list(g.index), fontsize=8.5)
    ax.set_xlabel(xlabel or f"{value}（{agg}）")
    if title:
        ax.set_title(title)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="x", color="#e8ebf2", linewidth=.7)
    ax.set_axisbelow(True)
    for i, v in enumerate(g.values):
        ax.text(v, i, f" {v:.3g}", va="center", fontsize=7.5, color="#37414f")
    fig.tight_layout()
    note = f"按{agg}排序取前 {len(g)} 项" + (f"，另有 {dropped} 项未显示" if dropped else "")
    return _finish(fig, "条形图", "barh", note + "。", n=int(len(df)))


def bar_grouped(
    data: pd.DataFrame,
    x: str,
    cols: list[str],
    agg: str = "mean",
    err: str = "se",
    ylabel: str | None = None,
    title: str = "",
):
    """分组柱状图：同一 x 下并列多个指标（``cols``），常用于"干预前后 × 指标"。

    与 :func:`bar` 的 ``by`` 区别：这里并列的是**不同变量**（各指标量纲可能不同，
    故不合并量纲，需调用者确认可比），``by`` 并列的是同一变量的不同水平。
    """
    plt = _plt()
    cols = [c for c in (cols or []) if c]
    if not cols:
        raise ValueError("请至少选一个数值列")
    require_columns(data, [x] + cols, "分组柱状图")
    df = data.copy()
    for c in cols:
        df[c] = _num(df, c, "分组柱状图")
    cats = list(pd.unique(df[x].astype(str)))
    width = 0.8 / len(cols)
    fig, ax = plt.subplots(figsize=(max(4.6, 0.7 * len(cats) * len(cols) + 2.0), 3.9))
    colors = _colors(len(cols))
    for ci, c in enumerate(cols):
        vals, errs = [], []
        for cat in cats:
            s = df[df[x].astype(str) == cat][c].dropna()
            vals.append(_agg(s, agg) if len(s) else np.nan)
            errs.append(_err(s, err) if len(s) else 0)
        pos = np.arange(len(cats)) + (ci - (len(cols) - 1) / 2) * width
        ax.bar(pos, vals, width * .92, yerr=errs, capsize=2.2, color=colors[ci],
               edgecolor="white", linewidth=.6, label=c,
               error_kw={"elinewidth": .9, "ecolor": "#4b5563"})
    ax.set_xticks(np.arange(len(cats)), cats, rotation=0 if len(cats) <= 6 else 35,
                  ha="right" if len(cats) > 6 else "center")
    _legend_top(ax, ncol=len(cols))
    ax.set_xlabel(x)
    ax.set_ylabel(ylabel or f"{agg}值")
    if title:
        ax.set_title(title)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e8ebf2", linewidth=.7)
    ax.set_axisbelow(True)
    fig.tight_layout()
    note = f"并列指标 {len(cols)} 个；误差线 = {_ERR_CN.get(err or 'se', err)}"
    return _finish(fig, "分组柱状图", "bar_grouped", note + "。", n=int(len(df)))


def bar_stacked(
    data: pd.DataFrame,
    x: str,
    cols: list[str],
    percent: bool = True,
    title: str = "",
    ylabel: str | None = None,
):
    """堆叠柱状图：``percent=True`` 为百分比堆叠（各组构成比），否则为绝对计数。

    构成比图只在"每个 x 的合计有意义"时成立；若合计本身是抽样量（如每例 reads
    数差异巨大），百分比堆叠会夸大结论，此时应改用绝对计数并说明。
    """
    plt = _plt()
    cols = [c for c in (cols or []) if c]
    if not cols:
        raise ValueError("请至少选一个数值列")
    require_columns(data, [x] + cols, "堆叠柱状图")
    df = data.copy()
    for c in cols:
        df[c] = _num(df, c, "堆叠柱状图")
    mat = df.groupby(df[x].astype(str))[cols].sum()
    if percent:
        total = mat.sum(axis=1).replace(0, np.nan)
        mat = mat.div(total, axis=0).fillna(0) * 100
    fig, ax = plt.subplots(figsize=(max(4.6, 0.7 * len(mat) + 1.8), 4.0))
    colors = _colors(len(cols))
    bottom = np.zeros(len(mat))
    xs = np.arange(len(mat))
    for ci, c in enumerate(cols):
        ax.bar(xs, mat[c].to_numpy(), bottom=bottom, color=colors[ci], width=.66,
               label=c, edgecolor="white", linewidth=.5)
        bottom += mat[c].to_numpy()
    ax.set_xticks(xs, list(mat.index), rotation=0 if len(mat) <= 6 else 35,
                  ha="right" if len(mat) > 6 else "center")
    ax.set_xlabel(x)
    ax.set_ylabel(ylabel or ("构成比（%）" if percent else "合计值"))
    ax.set_ylim(0, 100 if percent else None)
    ax.legend(frameon=False, fontsize=8, ncol=min(3, len(cols)))
    if title:
        ax.set_title(title)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    mode = "百分比堆叠" if percent else "绝对计数堆叠"
    return _finish(fig, "堆叠柱状图", "bar_stacked",
                   f"{mode}，列：{'、'.join(cols)}。", n=int(len(df)))


# ---------------------------------------------------------------------------
# 百分比堆积（含截断）
# ---------------------------------------------------------------------------
def _ramp(n: int) -> list:
    """同色系由深到浅的 n 档渐变。

    截断图里各块是**有序**的（按占比排过），单色渐变正好把"谁大谁小"编码进
    颜色深浅；而主题色只有 7 个，9–15 个类别取模循环会让隔几块撞色，
    读者会把两块当成同一类。
    """
    from matplotlib.colors import to_hex, to_rgb

    base = theme.palette() or ["#2f54eb"]
    c0 = to_rgb(base[0])
    out = []
    for i in range(max(n, 1)):
        t = 0.0 if n <= 1 else (i / (n - 1)) * 0.62      # 最浅一档封到 62%，白底仍可辨
        out.append(to_hex([1 - (1 - ch) * (1 - t) for ch in c0]))
    return out


def _cat_colors(n: int) -> list:
    """分类色：主题色够用就直接取；不够时把重复的那几档提亮，避免相邻撞色。"""
    from matplotlib.colors import to_hex, to_rgb

    pal = list(theme.palette()) or ["#2f54eb"]
    if n <= len(pal):
        return pal[:n]
    out = list(pal)
    i = 0
    while len(out) < n:
        base = to_rgb(pal[i % len(pal)])
        t = 0.35 if i < len(pal) else 0.62
        out.append(to_hex([1 - (1 - c) * (1 - t) for c in base]))
        i += 1
    return out[:n]


def _pct_matrix(data: pd.DataFrame, label: str, cols: list[str], *,
                sort_share: bool = False, big_top: bool = False,
                ctx: str = "百分比堆积") -> tuple[pd.DataFrame, pd.DataFrame,
                                                       list[str]]:
    """宽表 → 变量×分组百分比矩阵（每列归一化到 100），并按需排序。

    列归一化而不是行归一化：这类图问的是"每个分组内部的构成"，所以分母是
    该分组的合计。行归一化（每个变量自己的 100%）会把"样本量差异"抹掉，
    跟图注里写的"占比"不是一回事。
    """
    cols = [c for c in (cols or []) if c]
    if len(cols) < 2:
        raise ValueError(f"{ctx}至少要 2 个分组列（列名即 X 轴标签）")
    require_columns(data, [label] + cols, ctx)

    df = data.copy()
    df[label] = df[label].astype(str).str.strip()
    df = df[(df[label] != "") & (df[label].str.lower() != "nan")]
    if df.empty:
        raise ValueError(f"{ctx}：列 {label} 没有可用变量名")
    for c in cols:
        df[c] = _num(df, c, ctx)
    mat = df.groupby(label, sort=False)[cols].sum()
    if len(mat) < 2:
        raise ValueError("至少需要 2 个变量才谈得上构成比")
    if len(mat) > 20:
        raise ValueError(f"变量 {len(mat)} 个，超过 20 个时色阶与图例都读不清："
                         "先合并低频类别再画")

    total = mat.sum(axis=0).replace(0, np.nan)
    pct = (mat.div(total, axis=1) * 100).fillna(0)      # 每个分组各自归一化
    share = pct.sum(axis=1)
    if sort_share:
        # 堆叠自下而上按 index 顺序：ascending=True → 小的在下、大的在上
        pct = pct.loc[share.sort_values(ascending=big_top).index]
    return pct, mat.loc[pct.index], cols


def _pct_stack(data: pd.DataFrame, label: str, cols: list[str], *, name: str,
               key: str, cut_low: float = 0.0, cut_high: float = 0.0,
               sort_share: bool = True, big_top: bool = True, ramp: bool = True,
               explain_cut: bool = True, ylabel: str | None = None,
               title: str = "") -> Result:
    """百分比堆积的公共实现：宽表 → 每组归一化 → 排序 → 画（可选截断）。"""
    plt = _plt()
    pct, _, cols = _pct_matrix(data, label, cols, sort_share=sort_share,
                               big_top=big_top, ctx=name)
    n_var, n_grp = len(pct), len(cols)
    share = pct.sum(axis=1)
    ylabel = ylabel or "构成比（%）"

    # ---------------- 截断区间 ----------------
    top = pct.iloc[-1].to_numpy(dtype=float)             # 顶部那一块
    is_max_top = bool(np.isclose(share.loc[pct.index[-1]], share.max()))
    lo, hi = float(cut_low or 0), float(cut_high or 0)
    why = ""
    if lo < 0:                                           # 显式关掉截断：要完整 0–100 轴
        lo = hi = 0.0
        why = "按设置未截断（完整 0–100 轴）。"
    elif not (0.0 < lo < hi <= 100.0):
        if not is_max_top:
            lo = hi = 0.0
            why = "最大的变量不在顶部，截断会切掉中间那些小块，故未截断。"
        else:
            lo = float(np.max(100.0 - top)) + 2.0        # 小变量全部落在下段
            hi = 100.0 - max(8.0, 0.18 * float(np.max(top)))
            if float(np.max(top)) < 45.0:
                lo = hi = 0.0
                why = "最大变量不足 45%，无需截断。"
            elif lo >= hi - 4.0:
                lo = hi = 0.0
                why = "最大变量在各分组的边界差异过大，截断会切掉真实变化，故未截断。"
    broken = hi > lo > 0.0

    # ---------------- 画布 ----------------
    fig = plt.figure(figsize=(6.3, 4.7))
    left, right, bottom, topm = 0.105, 0.775, 0.135, 0.945
    if broken:
        gs = fig.add_gridspec(2, 1, height_ratios=[100.0 - hi, lo], hspace=0.055,
                              left=left, right=right, bottom=bottom, top=topm)
        ax_hi, ax_lo = fig.add_subplot(gs[0]), fig.add_subplot(gs[1])
    else:
        ax_lo = ax_hi = fig.add_axes([left, bottom, right - left, topm - bottom])

    colors = _ramp(n_var) if ramp else _cat_colors(n_var)
    xs = np.arange(n_grp)
    for ax in ({ax_lo, ax_hi} if broken else {ax_lo}):
        bot = np.zeros(n_grp)
        for i in range(n_var):
            vals = pct.iloc[i].to_numpy(dtype=float)
            lab = pct.index[i] + ("（截断）" if broken and i == n_var - 1 else "")
            ax.bar(xs, vals, bottom=bot, width=0.86, color=colors[i],
                   edgecolor="white", linewidth=0.4, zorder=3, label=lab)
            bot += vals
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_xlim(-0.6, n_grp - 0.4)

    if broken:
        # 断口：上下两个面板各画一对斜杠，告诉读者中间的刻度被剪掉了
        d = 0.014
        kw = dict(color="#333333", clip_on=False, linewidth=0.8)
        # 右轴脊是隐的，只在左脊画断口；两侧都画会在空白处留下两截孤立的斜杠
        for ax, y in ((ax_lo, 1.0), (ax_hi, 0.0)):
            ax.plot((-d, d), (y - d, y + d), transform=ax.transAxes, **kw)
        ax_lo.set_ylim(0, lo)
        ax_hi.set_ylim(hi, 100)
        ax_lo.spines["top"].set_visible(False)
        ax_hi.spines["bottom"].set_visible(False)
        ax_hi.tick_params(axis="x", bottom=False, labelbottom=False)
        ax_hi.set_yticks([hi, 100] if 100 - hi <= 20 else [(hi + 100) / 2, 100])
        ax_hi.yaxis.set_major_formatter(FormatStrFormatter("%.0f"))
        ax_lo.set_yticks(np.arange(0, lo, 10))
    else:
        ax_lo.set_ylim(0, 100)
        ax_lo.set_yticks([0, 25, 50, 75, 100])

    ax_lo.set_xticks(xs, [str(c) for c in cols], fontsize=8)
    # 纵轴标题跨两块面板居中；挂在下面那块上会显得整体下移
    fig.text(0.038, 0.5, ylabel, rotation=90, va="center", ha="center", fontsize=9)
    handles, labels = ax_hi.get_legend_handles_labels()
    # 图例按堆叠顺序自上而下排，读者才不用在图里做倒序换算
    ax_hi.legend(handles[::-1], labels[::-1], loc="upper left",
                 bbox_to_anchor=(1.01, 1.0), frameon=False, fontsize=7.4,
                 handlelength=1.0, handleheight=0.9, labelspacing=0.32,
                 borderaxespad=0.0)
    if title:
        ax_hi.set_title(title)

    order_cn = ("按跨组累计占比，大的在顶部" if sort_share and big_top else
                "按跨组累计占比，大的在底部" if sort_share else "按表内行序")
    note = f"各分组分别归一化到 100%（{n_grp} 组 × {n_var} 个变量）；变量{order_cn}自下而上堆叠。"
    if broken:
        note += (f"纵轴在 {lo:.0f}–{hi:.0f}% 处截断：该区间各柱都是同一变量，"
                 "截掉不损失信息，小占比因此可读。")
    elif why and explain_cut:
        note += why
    return _finish(fig, name, key, note, groups=n_grp, variables=n_var)


def bar_pct(
    data: pd.DataFrame,
    label: str,
    cols: list[str],
    sort_share: bool = False,
    big_top: bool = False,
    ramp: bool = False,
    ylabel: str | None = None,
    title: str = "",
):
    """百分比堆积柱状图：每组各自归一化到 100%，看组内构成与组间差异。

    输入是**宽表**：第一列是变量名（物种、免疫细胞、通路），其余列是分组
    （样本、时间点、处理组），列名直接当 X 轴标签。数值是原始数量，
    百分比由本函数按列归一化算出 —— 不要事先转成百分比再传进来，
    否则"每组合计是否为 100"这件事就没人校验了。

    :param sort_share: 按跨分组的累计占比排序；关掉则按表内行序（与平台截图一致）。
    :param big_top: 排序时把合计最大的放在顶部；关掉则放底部（"从下往上降序"）。
    :param ramp: 单色渐变（有序）+ 多色区分（无序）二选一。分类变量用多色。
    """
    return _pct_stack(data, label, cols, name="百分比堆积柱状图", key="bar_pct",
                      cut_low=-1.0, sort_share=sort_share, big_top=big_top,
                      ramp=ramp, explain_cut=False, ylabel=ylabel, title=title)


def bar_pct_cut(
    data: pd.DataFrame,
    label: str,
    cols: list[str],
    cut_low: float = 0.0,
    cut_high: float = 0.0,
    sort_share: bool = True,
    big_top: bool = True,
    ramp: bool = True,
    ylabel: str | None = None,
    title: str = "",
):
    """截断百分比堆积柱状图：各组构成比，纵轴在中间截一刀，小占比才看得见。

    与 :func:`bar_pct` 同一份宽表、同一套归一化口径，只多做一件事——截断。

    为什么必须截断：9 个变量里常有一个占 60–70%，按真实比例画，其余 8 个只能
    挤在底部几毫米里，颜色块看得见、比例读不出。截断的做法是：把那个大块内部
    （各分组都相同的一段）从纵轴上去掉，大块的上下边界仍然画着，所以
    **不丢信息**，而小变量获得了大部分画布高度。

    :param cut_low: 截断区间下界（%）。0 表示自动（取最大块底边的最高处 +2）；
        -1 表示**不截断**，画完整 0–100 轴（对照用）。
    :param cut_high: 截断区间上界（%）。0 表示自动：留出最大块顶部约 8–18%。
    :param sort_share: 按跨分组的合计占比排序。大块要在顶部，截断才有意义
        （在底部时截掉的正是小变量）。
    """
    return _pct_stack(data, label, cols, name="截断百分比堆积柱状图",
                      key="bar_pct_cut", cut_low=cut_low, cut_high=cut_high,
                      sort_share=sort_share, big_top=big_top, ramp=ramp,
                      ylabel=ylabel, title=title)


def _ink(color: str) -> str:
    """按背景色亮度选字色：主题色里既有深蓝也有亮黄，一律白字必有一半读不出。"""
    from matplotlib.colors import to_rgb

    r, g, b = to_rgb(color)
    return "#1F1F1F" if 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.55 else "white"


def bar_count_stack(
    data: pd.DataFrame,
    label: str,
    cols: list[str],
    show_total: bool = True,
    show_pct: bool = True,
    min_pct: float = 4.0,
    ylabel: str | None = None,
    title: str = "",
):
    """堆叠柱状图（绝对计数）：柱高是各组真实合计，段内标的是组内占比。

    与 :func:`bar_pct` 的区别在纵轴口径：那个把每组拉到 100%，只看构成；
    这个保留真实量级，所以"总数减少但某类占比上升"这种情形不会丢——
    柱子矮下去、里面那一段比例却变粗，一眼能看出来。代价是各组总数差异大时
    小组的构成看不清，那种情况才该换百分比堆积。

    行=变量、列=分组，与 :func:`bar_pct` 同一套宽表约定；段内百分比的分母是
    该柱的合计（不是全表），这是"堆叠"这个图形本身的口径。

    :param min_pct: 段内占比低于此值不标字（否则小段上的字会压到相邻段）。
    """
    plt = _plt()
    pct, mat, cols = _pct_matrix(data, label, cols, ctx="堆叠柱状图")
    n_var, n_grp = len(pct), len(cols)
    vals = mat.to_numpy(dtype=float)
    pt = pct.to_numpy(dtype=float)
    totals = vals.sum(axis=0)
    colors = _cat_colors(n_var)
    ylabel = ylabel or "计数"

    fig = plt.figure(figsize=(6.3, 4.3))
    ax = fig.add_axes([0.095, 0.175, 0.755, 0.745])
    x = np.arange(n_grp)
    bot = np.zeros(n_grp)
    for i in range(n_var):
        ax.bar(x, vals[i], bottom=bot, width=0.62, color=colors[i],
               edgecolor="white", linewidth=0.6, zorder=3, label=str(pct.index[i]))
        if show_pct:
            for k in range(n_grp):
                if pt[i, k] >= min_pct and vals[i, k] > 0:
                    ax.text(x[k], bot[k] + vals[i, k] / 2, f"{pt[i, k]:.0f}%",
                            ha="center", va="center", fontsize=6.6,
                            color=_ink(colors[i]), zorder=4)
        bot += vals[i]

    span = float(totals.max()) if totals.size else 1.0
    if show_total:
        for k in range(n_grp):
            ax.text(x[k], totals[k] + span * 0.012, f"{totals[k]:.0f}",
                    ha="center", va="bottom", fontsize=7.4, color="#222222",
                    fontweight="bold", zorder=5)
    ax.set_ylim(0, span * 1.13)
    ax.set_xlim(-0.6, n_grp - 0.4)
    long = max(len(str(c)) for c in cols) > 4
    ax.set_xticks(x, [str(c) for c in cols], fontsize=8,
                  rotation=45 if (long or n_grp > 8) else 0,
                  ha="right" if (long or n_grp > 8) else "center")
    ax.set_ylabel(ylabel, fontsize=9)
    ax.yaxis.set_major_formatter(FormatStrFormatter("%.0f"))
    ax.grid(axis="y", color="#e8ebf2", linewidth=0.7)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="upper left", bbox_to_anchor=(1.02, 1.0), frameon=False,
              fontsize=7.4, handlelength=1.0, handleheight=0.9,
              labelspacing=0.34, borderaxespad=0.0)
    if title:
        ax.set_title(title, fontsize=9, loc="left")

    note = (f"{n_grp} 组 × {n_var} 个变量；柱高为绝对计数（合计 "
            f"{totals.min():.0f}–{totals.max():.0f}，合计 {totals.sum():.0f}），")
    if show_pct:
        note += (f"段内数字是占该柱合计的百分比，低于 {min_pct:.0f}% 的段不标字。")
    else:
        note += "未标段内占比。"
    return _finish(fig, "堆叠柱状图（带合计与占比）", "bar_count_stack", note,
                   groups=n_grp, variables=n_var)


# ---------------------------------------------------------------------------
# 折纸河流图（百分比堆积 + 平滑河流带 + 极坐标环）
# ---------------------------------------------------------------------------
def _smooth_shares(vals: np.ndarray, x: np.ndarray, xf: np.ndarray) -> np.ndarray:
    """把每个变量的占比沿分组方向平滑插值，再逐列归一。

    为什么不直接插值堆叠边界：两条边界各自插值会在陡变处交叉，出现负高度
    或越过 100% 的缝隙。先插"份额"再归一，曲线永远非负且每列合计 100。
    """
    try:
        from scipy.interpolate import PchipInterpolator
        f = lambda row: PchipInterpolator(x, row)(xf)      # noqa: E731  保形插值，不振荡
    except Exception:
        f = lambda row: np.interp(xf, x, row)              # noqa: E731  无 scipy 就折线
    sm = np.array([f(row) for row in vals]).clip(min=0.0)
    tot = sm.sum(axis=0)
    tot[tot <= 0] = 1.0
    return sm / tot * 100.0


def river_origami(
    data: pd.DataFrame,
    label: str,
    cols: list[str],
    polar: bool = True,
    sort_share: bool = False,
    big_top: bool = False,
    ylabel: str | None = None,
    title: str = "",
):
    """折纸河流图：百分比堆积柱 + 平滑河流带，可选卷成极坐标环。

    同一份构成画了两层：实心柱是各组**实测**的构成比，半透明带是把这套构成
    沿分组方向平滑内插后的"河流"。两层错开的那部分就是所谓"折纸"效果——
    柱子高过河面的地方颜色深，河面高过柱子的地方颜色浅，一眼能看出哪个组
    偏离趋势。卷成极坐标后，角度=累计百分比、半径=分组，就是卡片右侧那两圈。

    输入与 :func:`bar_pct` 完全相同：第一列变量名、其余列分组；每个分组
    各自归一化到 100%。

    :param polar: 是否同时画极坐标环；关掉只留直角版（窄图、单栏排版用）。
    :param sort_share: 按跨组累计占比排序（默认按表内行序，与平台截图一致）。
    """
    plt = _plt()
    pct, _, cols = _pct_matrix(data, label, cols, sort_share=sort_share,
                               big_top=big_top, ctx="折纸河流图")
    n_var, n_grp = len(pct), len(cols)
    vals = pct.to_numpy(dtype=float)
    colors = _cat_colors(n_var)
    x = np.arange(n_grp)
    ylabel = ylabel or "构成比（%）"

    fig = plt.figure(figsize=(6.3, 3.75))
    if polar:
        gs = fig.add_gridspec(1, 2, width_ratios=[1.18, 1.0], wspace=0.02,
                              left=0.075, right=0.985, bottom=0.130, top=0.815)
        ax = fig.add_subplot(gs[0])
        axp = fig.add_subplot(gs[1], projection="polar")
    else:
        ax = fig.add_axes([0.075, 0.145, 0.90, 0.65])
        axp = None

    # ---------------- 左：柱 + 河流带 ----------------
    xf = np.linspace(0.0, float(n_grp - 1), 400)
    sm = _smooth_shares(vals, x.astype(float), xf)
    cum = np.vstack([np.zeros(xf.size), np.cumsum(sm, axis=0)])
    for i in range(n_var):
        ax.fill_between(xf, cum[i], cum[i + 1], color=colors[i], alpha=0.28,
                        linewidth=0, zorder=2)
    bot = np.zeros(n_grp)
    for i in range(n_var):
        ax.bar(x, vals[i], bottom=bot, width=0.44, color=colors[i],
               edgecolor="white", linewidth=0.5, zorder=3)
        bot += vals[i]
    ax.set_xlim(-0.6, n_grp - 0.4)
    ax.set_ylim(0, 100)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_xticks(x, [str(c) for c in cols], fontsize=7,
                  rotation=0 if n_grp <= 12 else 40,
                  ha="center" if n_grp <= 12 else "right")
    ax.set_ylabel(ylabel, fontsize=9)
    ax.grid(axis="y", color="#e8ebf2", linewidth=0.7)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    if title:
        ax.set_title(title, fontsize=9, loc="left")

    # ---------------- 右：极坐标环 ----------------
    if axp is not None:
        axp.set_theta_offset(np.pi / 2)      # 0% 在正上方，顺时针累加
        axp.set_theta_direction(-1)
        hole = 0.42
        rh = (1.0 - hole) / n_grp - 0.008
        for k in range(n_grp):
            r0 = hole + k * (rh + 0.008)
            start = 0.0
            for i in range(n_var):
                frac = vals[i, k] / 100.0
                if frac <= 0:
                    continue
                axp.bar(start * 2 * np.pi, rh, width=frac * 2 * np.pi, bottom=r0,
                        align="edge", color=colors[i], edgecolor="white",
                        linewidth=0.6, zorder=3)
                start += frac
            # 环名压在 0% 那道接缝上：字号必须小于环厚（10 环时约 5 pt），
            # 加白底会把弧线切出一段缺口，故不加 bbox
            axp.text(0, r0 + rh / 2, str(cols[k]), ha="center", va="center",
                     fontsize=5.0, color="#404040", zorder=5)
        axp.set_ylim(0, hole + n_grp * (rh + 0.008))
        axp.set_yticks([])
        axp.set_xticks(np.deg2rad([0, 90, 180, 270]))
        axp.set_xticklabels(["0", "25", "50", "75"], fontsize=6.5)
        axp.tick_params(axis="x", pad=-1)
        axp.spines["polar"].set_color("#D9D9D9")
        axp.grid(False)

    handles = [plt.Rectangle((0, 0), 1, 1, facecolor=colors[i], edgecolor="none")
               for i in range(n_var)]
    fig.legend(handles, [str(v) for v in pct.index], loc="upper center",
               ncol=min(n_var, 6), frameon=False, fontsize=7.2,
               bbox_to_anchor=(0.52, 0.995), handlelength=1.0,
               columnspacing=1.1, handletextpad=0.45)

    note = (f"各分组分别归一化到 100%（{n_grp} 组 × {n_var} 个变量）；实心柱为各组"
            "实测构成，浅色带为同一套构成沿分组平滑内插的河流")
    note += ("；右侧极坐标环角度=累计百分比、半径=分组，由内向外依次为 "
             f"{cols[0]}…{cols[-1]}（与左图横轴同序）。" if polar else "。")
    return _finish(fig, "折纸河流图", "river_origami", note,
                   groups=n_grp, variables=n_var)


# ---------------------------------------------------------------------------
# 矩阵堆叠柱状图（多个小面板，每格一组 100% 堆叠柱）
# ---------------------------------------------------------------------------
def _matrix_pct(df: pd.DataFrame, stack: str, xgroup: str, cols: list[str],
                a_lv: list[str], b_lv: list[str]) -> dict[str, np.ndarray]:
    """每个面板一张 [横轴水平 × 堆叠水平] 的百分比矩阵（每行归一化到 100）。

    负数照常归一（logFC 常常全为负，同号相除仍是正构成比）；同一柱里正负混在
    一起就没法谈"占比"了，直接报错而不是画出超过 100% 的怪柱子。
    """
    out: dict[str, np.ndarray] = {}
    for c in cols:
        wide = (df.groupby([xgroup, stack], sort=False)[c].sum()
                  .unstack(stack).reindex(index=b_lv, columns=a_lv)).fillna(0.0)
        v = wide.to_numpy(dtype=float)
        tot = v.sum(axis=1, keepdims=True)
        if np.any((v > 0) & (tot <= 0)) or np.any((v < 0) & (tot >= 0)):
            raise ValueError(f"面板 {c} 有柱子内正负值混在一起，无法归一化成构成比")
        with np.errstate(divide="ignore", invalid="ignore"):
            out[c] = np.where(tot != 0, v / tot * 100.0, np.nan)
    return out


def matrix_stack(
    data: pd.DataFrame,
    stack: str,
    xgroup: str,
    cols: list[str],
    ncol: int = 4,
    show_pct: bool = False,
    min_pct: float = 5.0,
    ylabel: str | None = None,
    title: str = "",
):
    """矩阵堆叠柱状图：一个指标一个小面板，面板内每根柱是一组 100% 堆叠。

    长表输入：``stack`` 列是堆叠项（如 WD/Rev 两个处理），``xgroup`` 列是面板内
    的横轴（如 3/4/6 个月），``cols`` 里的每个数值列各画成一个面板（如 Apoc1、
    Ldlr2…）。每个柱单独归一化到 100%，所以读的是"这个时间点里两组各占多少"，
    不是绝对高低。

    负数也照常归一（logFC 常全为负）：同一柱内符号不一致时无法谈构成比，
    直接报错而不是画出一块超过 100% 的怪柱子。

    :param ncol: 一行放几个面板；面板超过 4 列时字会挤，一般 4 列封顶。
    :param show_pct: 在每段里标整数百分比；面板小、段又窄时按 ``min_pct`` 过滤。
    """
    plt = _plt()
    cols = [c for c in (cols or []) if c]
    if not cols:
        raise ValueError("请至少选一个指标列（每个指标画成一个小面板）")
    if len(cols) > 12:
        raise ValueError(f"指标 {len(cols)} 个，超过 12 个面板时单格小于 1 英寸，读不出")
    require_columns(data, [stack, xgroup] + cols, "矩阵堆叠柱状图")

    df = data.copy()
    for c in (stack, xgroup):
        df[c] = df[c].astype(str).str.strip()
    for c in cols:
        df[c] = _num(df, c, "矩阵堆叠柱状图")

    a_lv = list(pd.unique(df[stack]))
    b_lv = list(pd.unique(df[xgroup]))
    if not 2 <= len(a_lv) <= 4:
        raise ValueError(f"堆叠项应有 2–4 个水平，当前 {len(a_lv)} 个")
    if not 2 <= len(b_lv) <= 6:
        raise ValueError(f"横轴分组应有 2–6 个水平，当前 {len(b_lv)} 个")

    panels = _matrix_pct(df, stack, xgroup, cols, a_lv, b_lv)

    colors = _cat_colors(len(a_lv))
    n_p = len(cols)
    ncol = max(1, min(int(ncol or 4), n_p))
    nrow = int(np.ceil(n_p / ncol))
    fig = plt.figure(figsize=(6.3, 0.62 + 1.62 * nrow))
    gs = fig.add_gridspec(nrow, ncol, left=0.085, right=0.885, bottom=0.105,
                          top=0.895, wspace=0.22, hspace=0.55)

    ylabel = ylabel or "构成比（%）"
    x = np.arange(len(b_lv))
    for k, c in enumerate(cols):
        ax = fig.add_subplot(gs[k // ncol, k % ncol])
        v = panels[c]
        bot = np.zeros(len(b_lv))
        # 倒着叠：第一水平画在最上面，与图例自上而下的顺序一致（平台卡片就是这个排法）
        for j in reversed(range(len(a_lv))):
            ax.bar(x, v[:, j], bottom=bot, width=0.74, color=colors[j],
                   edgecolor="white", linewidth=0.5, zorder=3)
            if show_pct:                      # 段内标整数百分比：小格子里小数点纯属噪声
                for kk in range(len(b_lv)):
                    seg = v[kk, j]
                    if seg >= min_pct:
                        ax.text(x[kk], bot[kk] + seg / 2, f"{seg:.0f}%",
                                ha="center", va="center", fontsize=6.2,
                                color=_ink(colors[j]), zorder=4)
            bot += np.nan_to_num(v[:, j])
        ax.set_ylim(0, 100)
        ax.set_xlim(-0.62, len(b_lv) - 0.38)
        ax.set_xticks(x, b_lv, fontsize=6.8, rotation=45, ha="right")
        if k % ncol == 0:                       # 只给最左一列刻度，免得八套数字打架
            ax.set_yticks([0, 25, 50, 75, 100])
            ax.set_yticklabels(["0", "25", "50", "75", "100"], fontsize=6.6)
            ax.set_ylabel(ylabel, fontsize=7.6)
        else:
            ax.set_yticks([0, 25, 50, 75, 100])
            ax.set_yticklabels([])
        ax.tick_params(axis="y", length=2)
        ax.grid(axis="y", color="#ededed", linewidth=0.6)
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_title(str(c), fontsize=7.4, pad=4,
                     bbox={"boxstyle": "square,pad=0.28", "facecolor": "#ECECEC",
                           "edgecolor": "#C6C6C6", "linewidth": 0.5})

    handles = [plt.Rectangle((0, 0), 1, 1, facecolor=colors[j], edgecolor="none")
               for j in range(len(a_lv))]
    fig.legend(handles, a_lv, loc="upper left", bbox_to_anchor=(0.895, 0.895),
               frameon=False, fontsize=7.4, handlelength=1.0, handleheight=0.9,
               labelspacing=0.32)
    if title:
        fig.text(0.085, 0.945, title, fontsize=9, ha="left", va="bottom")

    note = (f"{n_p} 个指标 × {len(b_lv)} 个时间点；每个面板内每根柱各自归一化到 "
            f"100%，读的是同一时间点里 {'/'.join(a_lv)} 的构成比，柱高不代表绝对量。")
    if show_pct:
        note += f"段内数字为该段占本柱的百分比，低于 {min_pct:.0f}% 的段不标。"
    return _finish(fig, "矩阵堆叠柱状图", "matrix_stack", note,
                   panels=n_p, stack=len(a_lv), xgroup=len(b_lv))


# ---------------------------------------------------------------------------
# 复合连线堆叠柱（分面：平滑百分比堆叠带 + 其中一条折线）
# ---------------------------------------------------------------------------
def facet_stack_line(
    data: pd.DataFrame,
    series: str,
    time: str,
    panel: str,
    value: str,
    line: str = "",
    ncol: int = 2,
    ylabel: str | None = None,
    title: str = "",
):
    """复合连线堆叠柱：上面板逐格画"平滑百分比堆叠带 + 一条折线"。

    长表四列：系列（A/B/C/D）、横轴（3/4/6 月）、面板名、数值。每个面板**每个
    时间点**把该面板的全部系列归一化到 100，然后：除 ``line`` 外的系列叠成
    平滑色带，``line`` 那条单独画折线（标记点），两条轨迹共用同一根 0–100 轴。

    这样"带子顶端 + 折线"正好说清一件事：折线占了多大一块，剩下那部分由色带
    瓜分。平台原图纵轴是 0–1，这里统一换成 0–100（%），量纲更直白。

    :param line: 画折线的系列名；留空取系列列的第一个水平。
    :param ncol: 一行放几个面板。
    """
    plt = _plt()
    require_columns(data, [series, time, panel, value], "复合连线堆叠柱")
    df = data.copy()
    for c in (series, time, panel):
        df[c] = df[c].astype(str).str.strip()
    df[value] = _num(df, value, "复合连线堆叠柱")

    s_lv = list(pd.unique(df[series]))
    p_lv = list(pd.unique(df[panel]))
    if len(s_lv) < 2:
        raise ValueError("系列列至少要 2 个水平（一个画折线，其余堆叠）")
    if not 1 <= len(p_lv) <= 6:
        raise ValueError(f"面板应有 1–6 个，当前 {len(p_lv)} 个")
    line = (line or "").strip() or s_lv[0]
    if line not in s_lv:
        raise ValueError(f"折线系列 {line} 不在 {series} 列里（可选 {'、'.join(s_lv)}）")
    band = [x for x in s_lv if x != line]

    colors = _cat_colors(len(band))
    line_c = "#C0392B"          # 折线要与所有堆叠块都拉得开，不跟主题色抢
    ncol = max(1, min(int(ncol or 2), len(p_lv)))
    nrow = int(np.ceil(len(p_lv) / ncol))
    fig = plt.figure(figsize=(6.3, 0.75 + 2.5 * nrow))
    gs = fig.add_gridspec(nrow, ncol, left=0.085, right=0.80, bottom=0.135,
                          top=0.925, wspace=0.26, hspace=0.42)
    ylabel = ylabel or "构成比（%）"

    for k, pname in enumerate(p_lv):
        sub = df[df[panel] == pname]
        t_lv = list(pd.unique(sub[time]))
        if len(t_lv) < 2:
            raise ValueError(f"面板 {pname} 只有 1 个时间点，画不出趋势")
        wide = (sub.pivot_table(index=time, columns=series, values=value,
                                aggfunc="sum")
                   .reindex(index=t_lv, columns=s_lv).fillna(0.0))
        tot = wide.sum(axis=1).replace(0, np.nan)
        pct = wide.div(tot, axis=0) * 100.0
        x = np.arange(len(t_lv))
        xf = np.linspace(0.0, float(len(t_lv) - 1), 300)

        ax = fig.add_subplot(gs[k // ncol, k % ncol])
        band_v = pct[band].to_numpy(dtype=float).T           # (n_band, n_t)
        sm = _smooth_pct(band_v, x.astype(float), xf)
        cum = np.vstack([np.zeros(xf.size), np.cumsum(sm, axis=0)])
        for j in range(len(band)):
            ax.fill_between(xf, cum[j], cum[j + 1], color=colors[j], alpha=0.55,
                            linewidth=0, zorder=2)
            ax.plot(xf, cum[j + 1], color=colors[j], lw=1.0, zorder=3)  # 分界细线
        ax.plot(x, pct[line].to_numpy(dtype=float), color=line_c, lw=1.3,
                marker="o", markersize=3.2, markerfacecolor="white",
                markeredgecolor=line_c, markeredgewidth=1.1, zorder=5)

        ax.set_xlim(-0.35, len(t_lv) - 0.65)
        ax.set_ylim(0, 100)
        ax.set_xticks(x, t_lv, fontsize=7, rotation=45, ha="right")
        if k % ncol == 0:
            ax.set_yticks([0, 20, 40, 60, 80, 100])
            ax.set_yticklabels(["0", "20", "40", "60", "80", "100"], fontsize=6.8)
            ax.set_ylabel(ylabel, fontsize=8)
        else:
            ax.set_yticks([0, 20, 40, 60, 80, 100])
            ax.set_yticklabels([])
        ax.tick_params(axis="y", length=2)
        ax.grid(axis="y", color="#ededed", linewidth=0.6)
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_title(pname, fontsize=7.8, pad=4,
                     bbox={"boxstyle": "square,pad=0.3", "facecolor": "#ECECEC",
                           "edgecolor": "#C6C6C6", "linewidth": 0.5})

    handles = [plt.Rectangle((0, 0), 1, 1, facecolor=colors[j], alpha=0.55,
                             edgecolor="none") for j in range(len(band))]
    handles.append(plt.Line2D([0], [0], color=line_c, lw=1.3, marker="o",
                              markersize=3.2, markerfacecolor="white",
                              markeredgecolor=line_c))
    fig.legend(handles, band + [line], loc="center left", bbox_to_anchor=(0.815, 0.5),
               frameon=False, fontsize=7.6, handlelength=1.2, handleheight=0.9,
               labelspacing=0.5)

    note = (f"{len(p_lv)} 个面板；每个面板每个时间点把 {len(s_lv)} 个系列归一化到 "
            f"100%——{'/'.join(band)} 叠成平滑色带（色带总高 = 100 − {line} 的占比），"
            f"{line} 单独画折线，两者共用同一根 0–100 轴。")
    return _finish(fig, "复合连线堆叠柱", "facet_stack_line", note,
                   panels=len(p_lv), series=len(s_lv))


def _smooth_pct(vals: np.ndarray, x: np.ndarray, xf: np.ndarray) -> np.ndarray:
    """把各系列占比沿时间平滑插值；插值后总量若超过 100% 就整体压回去。"""
    try:
        from scipy.interpolate import PchipInterpolator
        f = lambda row: PchipInterpolator(x, row)(xf)      # noqa: E731
    except Exception:
        f = lambda row: np.interp(xf, x, row)              # noqa: E731
    sm = np.array([f(row) for row in vals]).clip(min=0.0)
    tot = sm.sum(axis=0)
    over = tot > 100.0
    if np.any(over):
        sm[:, over] *= 100.0 / tot[over]
    return sm


# ---------------------------------------------------------------------------
# 堆积截断柱状图（抽掉一段空区间，再把紧邻的一小段放大）
# ---------------------------------------------------------------------------
def _tick_step(span: float, target: int = 3) -> float:
    """按跨度挑一个"好看"的刻度步长（0.1/0.05/0.02…），避免出现 0.06、0.12。"""
    for st in (0.5, 0.2, 0.1, 0.05, 0.02, 0.01, 0.005, 0.002, 0.001):
        if span / target >= st * 0.999:      # 容差：0.3/3 会算成 0.0999…，会掉到 0.05

            return st
    return span / target


def bar_stack_break(
    data: pd.DataFrame,
    label: str,
    cols: list[str],
    cut_low: float = 0.3,
    cut_high: float = 0.4,
    zoom: float = 5.0,
    ylabel: str | None = None,
    title: str = "",
):
    """堆积截断柱状图：抽掉一段没人住的区间，把紧邻的一小段放大来看。

    丰度/占比类数据常见两种麻烦：0.3–0.4 这种区间所有样本都没有值，白占半张图；
    而 0.4–0.5 里挤着好几类，按原比例画只有几个像素。这张图一次解决两件：
    **剪掉 [cut_low, cut_high]，再把紧邻的等宽窗口按 zoom 倍拉开**，于是
    0.4–0.5 里谁高谁低能看清，柱子又不会缩成一条线。

    三段各自线性、刻度各标各的，读图时**不能跨段比斜率**——这是截断轴的固有
    代价，图注里也写明了。

    :param cut_low: 剪掉区间的下界（含）。
    :param cut_high: 剪掉区间的上界；同时是放大窗口的下界。
    :param zoom: 放大窗口相对原比例的倍数（5 表示 0.1 的跨度按 0.5 画）。
    """
    plt = _plt()
    cols = [c for c in (cols or []) if c]
    if len(cols) < 2:
        raise ValueError("至少要有 2 个样本列（列名即横轴标签）")
    require_columns(data, [label] + cols, "堆积截断柱状图")

    df = data.copy()
    df[label] = df[label].astype(str).str.strip()
    df = df[(df[label] != "") & (df[label].str.lower() != "nan")]
    for c in cols:
        df[c] = _num(df, c, "堆积截断柱状图")
    mat = df.groupby(label, sort=False)[cols].sum()
    if len(mat) > 20:
        raise ValueError(f"分类 {len(mat)} 个，超过 20 个时图例与色板都读不清："
                         "先把低频类合并成 Other")
    vals = mat.to_numpy(dtype=float)
    if (vals < 0).any():
        raise ValueError("堆积柱要求非负值；有负值请改用分组柱或双向条形图")
    totals = vals.sum(axis=0)
    ymax = float(np.ceil(totals.max() / 0.1) * 0.1)   # 顶到整刻度，最高柱才不会压住轴顶
    if not (0 <= cut_low < cut_high <= ymax):
        raise ValueError(f"截断区间 {cut_low}–{cut_high} 不合理：应在 0 到最大值 "
                         f"{ymax:.2f} 之间")
    if zoom < 1.0:
        raise ValueError("zoom 至少为 1（1=不放大，只剪掉中间那段）")

    zhi = cut_high + (cut_high - cut_low)          # 放大窗口与剪掉区间等宽
    segs: list[tuple[float, float, float]] = [(0.0, cut_low, cut_low)]
    segs.append((cut_high, zhi, (cut_high - cut_low) * zoom))
    if ymax > zhi:
        segs.append((zhi, ymax, ymax - zhi))
    else:                                          # 最大的柱子不够高，末段并进放大段
        lo0, hi0, h0 = segs.pop()
        segs.append((hi0, max(ymax, zhi), h0))

    n_s = len(cols)
    x = np.arange(n_s)
    colors = _cat_colors(len(mat))
    fig = plt.figure(figsize=(6.3, 4.9))
    # gs[0] 在最上面，而 segs 是按数值从低到高排的，所以倒着放
    gs = fig.add_gridspec(len(segs), 1, height_ratios=[h for _, _, h in segs][::-1],
                          left=0.115, right=0.70, bottom=0.135, top=0.925,
                          hspace=0.07)
    axes = [fig.add_subplot(gs[len(segs) - 1 - i]) for i in range(len(segs))]

    for ax, (lo, hi, _) in zip(axes, segs, strict=False):
        bot = np.zeros(n_s)
        for i in range(len(mat)):
            ax.bar(x, vals[i], bottom=bot, width=0.62, color=colors[i],
                   edgecolor="white", linewidth=0.5, zorder=3, label=str(mat.index[i]))
            bot += vals[i]
        ax.set_ylim(lo, hi)
        ax.set_xlim(-0.6, n_s - 0.4)
        ax.spines[["top", "right"]].set_visible(False)
        step = _tick_step(hi - lo)
        ax.set_yticks(np.round(np.arange(np.ceil(lo / step - 1e-9) * step,
                                         hi + 1e-9, step), 10) + 0.0)  # +0.0 消掉 -0
        ax.yaxis.set_major_formatter(StrMethodFormatter("{x:g}"))
        ax.grid(axis="y", color="#ededed", linewidth=0.6)
        ax.set_axisbelow(True)

    # 断口：相邻两段各画一侧斜杠
    d = 0.012
    kw = dict(color="#333333", clip_on=False, linewidth=0.8)
    for k in range(len(axes) - 1):
        axes[k].plot((-d, d), (1 - d, 1 + d), transform=axes[k].transAxes, **kw)
        axes[k + 1].plot((-d, d), (-d, d), transform=axes[k + 1].transAxes, **kw)
        axes[k].spines["top"].set_visible(False)
        axes[k + 1].spines["bottom"].set_visible(False)
    for ax in axes[1:]:                    # axes[0] 是最下面那段，只有它留横轴标签
        ax.tick_params(axis="x", bottom=False, labelbottom=False)
    axes[0].set_xticks(x, [str(c) for c in cols], fontsize=8)
    fig.text(0.034, 0.53, ylabel or "数值", rotation=90, va="center", ha="center",
             fontsize=9)
    handles, labels = axes[0].get_legend_handles_labels()
    axes[0].legend(handles[::-1], labels[::-1], loc="upper left",
                   bbox_to_anchor=(1.02, 1.0), frameon=False, fontsize=6.6,
                   handlelength=1.0, handleheight=0.85, labelspacing=0.28,
                   borderaxespad=0.0)
    if title:
        axes[0].set_title(title, fontsize=9, loc="left")

    note = (f"{n_s} 个样本 × {len(mat)} 个分类；柱高为各分类原值之和（未归一化），"
            f"纵轴剪掉 {cut_low:g}–{cut_high:g}，并把 {cut_high:g}–{zhi:g} 放大 {zoom:g} 倍。"
            "三段刻度各自线性，不可跨段比较斜率。")
    return _finish(fig, "堆积截断柱状图", "bar_stack_break", note,
                   samples=n_s, taxa=len(mat))


# ---------------------------------------------------------------------------
# 3D 分组堆叠柱（x=列，深度=分组，层高=各分类值）
# ---------------------------------------------------------------------------
def bar_3d_group_stack(
    data: pd.DataFrame,
    label: str,
    group: str,
    cols: list[str],
    elev: float = 18.0,
    azim: float = -60.0,
    zlabel: str | None = None,
    title: str = "",
):
    """3D 分组堆叠柱：横轴是列，纵深是分组，柱内再按分类堆叠。

    三个维度一次说清：x=列（A/B/C…），纵深=分组（亚洲/欧洲…），层高=该分类的
    数值，同一根柱内各分类自下而上累加。所以柱高是**该分组在该列的合计**，
    层与层的分界就是各分类的贡献。

    投稿实话：3D 透视会让后柱被前柱挡住，读者无法从画面上准确读数（同一根柱
    因为角度不同，高 10% 和宽 10% 分不清）。正式配图建议用
    :func:`bar_grouped` 或 :func:`bar_pct` 的二维版本；这张留给汇报、海报和
    "先看个大概"的场合。图注里也写了这句。

    :param elev: 俯仰角；18–25 之间纵深看得清又不至于把柱子压扁。
    :param azim: 方位角；-60 是惯用的"从左前方看"。
    """
    plt = _plt()
    cols = [c for c in (cols or []) if c]
    if len(cols) < 2:
        raise ValueError("至少要有 2 个横轴列（列名即 X 轴刻度）")
    require_columns(data, [label, group] + cols, "3D 分组堆叠柱")

    df = data.copy()
    for c in (label, group):
        df[c] = df[c].astype(str).str.strip()
    for c in cols:
        df[c] = _num(df, c, "3D 分组堆叠柱")

    labs = list(pd.unique(df[label]))
    grps = list(pd.unique(df[group]))
    if not 1 <= len(labs) <= 8:
        raise ValueError(f"分类（{label}）应有 1–8 个水平，当前 {len(labs)} 个")
    if not 1 <= len(grps) <= 5:
        raise ValueError(f"分组（{group}）应有 1–5 个水平，当前 {len(grps)} 个")
    if len(cols) > 8:
        raise ValueError(f"横轴 {len(cols)} 列太多，3D 里会互相遮挡，最多 8 列")

    tall = (df.groupby([group, label], sort=False)[cols].sum())
    if (tall.to_numpy() < 0).any():
        raise ValueError("3D 柱不能画负值：负的层高会穿到柱子里去")

    colors = _cat_colors(len(labs))
    fig = plt.figure(figsize=(5.6, 4.8))
    ax = fig.add_subplot(111, projection="3d")
    # 先画后排、再画前排：matplotlib 的 3D 深度排序对同 x 同 y 的堆叠层不保证正确
    for gy in range(len(grps) - 1, -1, -1):
        g = grps[gy]
        for i in range(len(cols)):
            z0 = 0.0
            for li, lab in enumerate(labs):
                key = (g, lab)
                if key not in tall.index:
                    continue
                h = float(tall.loc[key, cols[i]])
                if h <= 0:
                    continue
                ax.bar3d(i - 0.26, gy - 0.26, z0, 0.52, 0.52, h,
                         color=colors[li], edgecolor="white", linewidth=0.7,
                         shade=True)
                z0 += h

    ax.set_xticks(range(len(cols)), cols, fontsize=7.5)
    ax.set_yticks(range(len(grps)), grps, fontsize=7.5)
    ax.set_zlabel(zlabel or "数值", fontsize=8.5, labelpad=2)
    ax.tick_params(axis="z", labelsize=7)
    ax.view_init(elev=elev, azim=azim)
    # 盒子比例：横轴拉长、纵深收窄，两排柱子才不会前后糊在一起
    ax.set_box_aspect((len(cols) * 1.05, len(grps) * 1.25, 1.35), zoom=1.35)
    for pane in (ax.xaxis.pane, ax.yaxis.pane, ax.zaxis.pane):
        pane.set_facecolor("#F7F7F7")
        pane.set_edgecolor("#D9D9D9")
        pane.set_alpha(1.0)
    ax.grid(True)
    if title:
        ax.set_title(title, fontsize=9, pad=-4)
    fig.subplots_adjust(left=0.02, right=0.92, bottom=0.10, top=0.99)

    handles = [plt.Rectangle((0, 0), 1, 1, facecolor=colors[i], edgecolor="none")
               for i in range(len(labs))]
    fig.legend(handles, [str(x) for x in labs], loc="lower center", ncol=min(len(labs), 4),
               frameon=False, fontsize=7.2, handlelength=1.0, handleheight=0.9,
               columnspacing=1.2, handletextpad=0.45, bbox_to_anchor=(0.5, 0.035))

    note = (f"{len(cols)} 列 × {len(grps)} 组 × {len(labs)} 个分类；柱高为该分组在该列的"
            "合计，层高为各分类的贡献。3D 透视会遮挡后排，精确读数请看二维分组柱。")
    return _finish(fig, "3D 分组堆叠柱", "bar_3d_group_stack", note,
                   columns=len(cols), groups=len(grps), categories=len(labs))


# ---------------------------------------------------------------------------
# 饼 / 环
# ---------------------------------------------------------------------------
def pie(
    data: pd.DataFrame,
    label: str,
    value: str | None = None,
    donut: bool = False,
    top: int = 8,
    title: str = "",
):
    """饼图 / 环形图：``value`` 省略时按 ``label`` 计数（频数饼图）。

    超过 ``top`` 类合并为"其他"并在图注写明被合并的类别数 —— 小扇区标签
    必然重叠，读者拿到的是噪声而不是信息。
    """
    plt = _plt()
    require_columns(data, [label], "饼图")
    if value:
        df = data.copy()
        df[value] = _num(df, value, "饼图")
        s = df.groupby(df[label].astype(str))[value].sum().sort_values(ascending=False)
    else:
        s = data[label].astype(str).value_counts()
    s = s[s > 0]
    if s.empty:
        raise ValueError("没有可画的类别（值为 0 或全缺失）")
    merged = 0
    cut = max(2, int(top or 8))
    if len(s) > cut:
        merged = len(s) - cut
        s = pd.concat([s.head(cut), pd.Series({"其他": s.iloc[cut:].sum()})])

    fig, ax = plt.subplots(figsize=(4.8, 4.2))
    colors = _colors(len(s))
    wedgeprops = {"width": 0.42, "edgecolor": "white", "linewidth": 1.2} if donut else {
        "edgecolor": "white", "linewidth": 1.2}
    ax.pie(s.values, labels=None, colors=colors, startangle=90, counterclock=False,
           autopct=lambda p: f"{p:.1f}%" if p >= 3 else "", pctdistance=0.78,
           wedgeprops=wedgeprops, textprops={"fontsize": 8.5})
    ax.legend(s.index, loc="center left", bbox_to_anchor=(1.0, .5), frameon=False, fontsize=8.5)
    ax.set_aspect("equal")
    if title:
        ax.set_title(title)
    fig.tight_layout()
    note = ("环形图" if donut else "饼图") + f"，共 {len(s)} 类"
    if merged:
        note += f"（{merged} 个小类合并为「其他」）"
    return _finish(fig, "环形图" if donut else "饼图", "donut" if donut else "pie",
                   note + "。", n=int(len(s)))


# ---------------------------------------------------------------------------
# 集合饼图（一排小饼，每个类别一个）
# ---------------------------------------------------------------------------
def pie_collection(
    data: pd.DataFrame,
    label: str,
    cols: list[str],
    ncol: int = 0,
    title: str = "",
):
    """集合饼图：一个类别一个饼，横排铺开比构成。

    每个饼只代表它自己那一行，单独归一化到 100%，所以饼与饼之间比的是"构成
    差异"，不是样本量——样本量差 10 倍的两个类别，饼一样大。想看量的差别要
    配柱状图或在标签里写 n。

    :param ncol: 一行放几个饼；0 表示按类别数自适应（最多 7 个一行，再多折行）。
    """
    plt = _plt()
    cols = [c for c in (cols or []) if c]
    if len(cols) < 2:
        raise ValueError("集合饼图至少要 2 个构成项（如 Restored / Not Restored）")
    if len(cols) > 4:
        raise ValueError(f"构成项 {len(cols)} 个太多：小饼的扇区会细到看不见，最多 4 个")
    require_columns(data, [label] + cols, "集合饼图")

    df = data.copy()
    df[label] = df[label].astype(str).str.strip()
    df = df[(df[label] != "") & (df[label].str.lower() != "nan")]
    for c in cols:
        df[c] = _num(df, c, "集合饼图")
    if len(df) < 2:
        raise ValueError("至少需要 2 行（每行一个饼）")
    if len(df) > 24:
        raise ValueError(f"类别 {len(df)} 个，超过 24 个一排饼就读不清：先分组再画")

    vals = df[cols].to_numpy(dtype=float)
    tot = vals.sum(axis=1, keepdims=True)
    if np.any(tot <= 0):
        bad = df.loc[tot.ravel() <= 0, label].tolist()
        raise ValueError(f"这些类别合计为 0，画不出构成比：{'、'.join(bad[:5])}")

    n = len(df)
    ncol = int(ncol or 0) or min(n, 7)
    ncol = max(1, min(ncol, n))
    nrow = int(np.ceil(n / ncol))

    cell = 0.955 / ncol                       # 每个饼占的宽度（画布比例）
    cell_in = cell * 6.3                      # 饼径（inch）——饼高必须等于它才是正圆
    row_h = cell_in + 0.30                    # 每行 = 饼 + 上方标题
    fig_h = 0.34 + row_h * nrow               # 0.34 inch 留给底部图例
    fig = plt.figure(figsize=(6.3, fig_h))
    colors = _cat_colors(len(cols))
    pie_h = cell_in / fig_h

    skipped = 0
    for i in range(n):
        r, c = divmod(i, ncol)
        n_in_row = min(ncol, n - r * ncol)
        left = 0.02 + (0.955 - cell * n_in_row) / 2 + c * cell   # 不足一行时居中
        y0 = (0.34 + (nrow - 1 - r) * row_h) / fig_h
        sub = fig.add_axes([left, y0, cell, pie_h])
        wedges, _ = sub.pie(
            vals[i], startangle=90, counterclock=False, colors=colors,
            radius=1.0, wedgeprops={"edgecolor": "white", "linewidth": 0.7,
                                    "zorder": 3})
        sub.set_xlim(-1.35, 1.35)
        sub.set_ylim(-1.35, 1.35)
        sub.set_aspect("equal")
        skipped += _pct_in_pie(sub, wedges, vals[i])
        sub.axis("off")
        sub.set_title(df[label].iloc[i], fontsize=7.4, pad=1)

    handles = [plt.Rectangle((0, 0), 1, 1, facecolor=colors[j], edgecolor="none")
               for j in range(len(cols))]
    fig.legend(handles, cols, loc="lower center", ncol=len(cols), frameon=False,
               fontsize=7.6, handlelength=1.0, handleheight=0.9,
               columnspacing=1.4, handletextpad=0.5, bbox_to_anchor=(0.5, 0.035))
    if title:
        fig.text(0.5, 0.97, title, fontsize=9, ha="center", va="top")

    note = (f"{n} 个类别 × {len(cols)} 个构成项；每个饼单独归一化到 100%，"
            "百分比为该类别内部的占比，饼的大小不表示样本量。")
    if skipped:
        note += f"（{skipped} 个过窄扇区放不下百分比，未标注，可由 100% 减主扇区推得）"
    return _finish(fig, "集合饼图", "pie_collection", note,
                   pies=n, slices=len(cols))


# ---------------------------------------------------------------------------
# 柱饼复合：多组柱 + 逐类饼
# ---------------------------------------------------------------------------
def _text_w_in(txt: str, size: float) -> float:
    """量出文本宽度（inch）：用字形度量，而不是按字符数拍脑袋估。"""
    import matplotlib.pyplot as plt
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath

    fam = plt.rcParams.get("font.family") or "sans-serif"
    if isinstance(fam, (list, tuple)):
        fam = fam[0] if fam else "sans-serif"
    try:
        fp = FontProperties(family=fam, size=size)
        return float(TextPath((0, 0), txt, prop=fp).get_extents().width) / 72.0
    except Exception:                       # 字体探不到就按 0.62 em 保守估
        return 0.62 * size * len(txt) / 72.0


def _pct_in_pie(ax, wedges, values, radius: float = 1.0) -> int:
    """饼图百分比标签：按实测字宽逐扇区试放，放不下的直接留白。

    为什么不用「引线拉到饼外」：一行 5 个饼时每个饼只有 ~1.1 inch，饼径
    0.95 inch，左右加起来只剩 0.08 inch 的缝，而 "15.8%" 要 0.25 inch。
    外置标签必然叠到隔壁饼上，比不标更糟 —— 相邻两个饼的数字糊在一起，
    读者会把 A 病毒的占比算成 B 病毒的。

    判据：字宽 ≤ 该半径处的弦长 × 0.94，且字框不出圆；字号从 6.7 pt 退到
    5.6 pt，仍放不下就不标（返回被跳过的扇区数，写进图注）。
    """
    total = float(np.sum(values))
    if total <= 0:
        return 0
    # 数据单位 → inch：饼按 xlim 铺满轴宽
    pos = ax.get_position()
    ax_w_in = pos.width * ax.figure.get_size_inches()[0]
    x0, x1 = ax.get_xlim()
    unit_in = ax_w_in / max(abs(x1 - x0), 1e-9)

    def _in_sector(x: float, y: float, half: float) -> bool:
        """点 (x, y) 是否落在当前扇区内（该扇区中心角为 ang、半角 half）。"""
        rr = float(np.hypot(x, y))
        if rr > 0.96 * radius:
            return False
        d = abs(((np.arctan2(y, x) - ang + np.pi) % (2 * np.pi)) - np.pi)
        return d <= max(half - 0.015, 0.0)

    skipped = 0
    for w, v in zip(wedges, values, strict=True):
        pct = 100.0 * v / total
        ang = np.deg2rad(0.5 * (w.theta1 + w.theta2))
        half = np.deg2rad(abs(w.theta2 - w.theta1) / 2.0)
        txt = f"{pct:.1f}%"
        for r, size in ((0.78, 6.7), (0.70, 6.3), (0.62, 5.9), (0.54, 5.6)):
            w_in = _text_w_in(txt, size)
            hw = (w_in / 2.0) / unit_in
            hh = (size * 1.06 / 72.0 / 2.0) / unit_in
            cx, cy = r * np.cos(ang), r * np.sin(ang)
            # 四个角都要落在扇区内：只比弦长会漏掉「标签沿半径方向顶出圆外」这种
            # 情况（横排字在饼的左/右侧正好是径向排布）
            if all(_in_sector(x, y, half)
                   for x in (cx - hw, cx + hw) for y in (cy - hh, cy + hh)):
                ax.text(cx, cy, txt, ha="center", va="center", fontsize=size,
                        color="white", fontweight="bold", zorder=5)
                break
        else:
            # 横排放不下就沿半径旋转排放：窄扇区里这样只占字高，不占字宽
            phi = ang if -np.pi / 2 <= ang <= np.pi / 2 else ang + np.pi
            for r, size in ((0.68, 6.0), (0.60, 5.7)):
                w_in = _text_w_in(txt, size)
                hw = (w_in / 2.0) / unit_in
                hh = (size * 1.06 / 72.0 / 2.0) / unit_in
                cx, cy = r * np.cos(ang), r * np.sin(ang)
                c, s_ = np.cos(phi), np.sin(phi)
                corners = [(cx + dx * c - dy * s_, cy + dx * s_ + dy * c)
                           for dx in (-hw, hw) for dy in (-hh, hh)]
                if all(_in_sector(x, y, half) for x, y in corners):
                    ax.text(cx, cy, txt, ha="center", va="center", fontsize=size,
                            color="white", fontweight="bold", zorder=5,
                            rotation=np.rad2deg(phi))
                    break
            else:
                skipped += 1
    return skipped


def bar_pie(
    data: pd.DataFrame,
    x: str,
    cols: list[str],
    agg: str = "sum",
    swap: bool = False,
    ylabel: str | None = None,
    title: str = "",
):
    """复合柱饼图：上半区柱看数量，下半区饼看构成。

    一张宽表能读两件事：柱状图回答「各变量（或各类目）的数量谁高谁低」，
    饼图回答「同一个变量内部，各类目各占多少」。二者共用一套颜色，故图例只给
    一次 —— 分两个图例等于让读者自己配对颜色，是最常见的一类误读来源。

    ``swap=True`` 把两个维度对调（横轴从「变量」换成「类目」、柱内从「类目」
    换成「变量」），与在线作图工具里的「横纵坐标互换」是同一件事：想看
    「哪个年龄段感染最多」和「哪个病毒在哪个年龄段占比最高」用的是同一份数据。

    :param agg: 同一类目下多行的汇总方式，sum（默认，计数型）/ mean / median。
    :param swap: 是否交换横轴与柱内系列。
    """
    plt = _plt()
    cols = [c for c in (cols or []) if c]
    if not cols:
        raise ValueError("请至少选一个数值列（如各年龄段的感染人数）")
    if len(cols) > 7:
        raise ValueError(f"复合柱饼图最多 7 个系列，当前 {len(cols)} 个："
                         "扇区窄到放不下百分比，改画堆叠柱状图更清楚")
    require_columns(data, [x] + cols, "复合柱饼图")
    how = (agg or "sum").lower()
    if how not in ("sum", "mean", "median"):
        raise ValueError(f"未知汇总方式：{agg}（可选 sum/mean/median）")

    df = data.copy()
    df[x] = df[x].astype(str).str.strip()
    df = df[(df[x] != "") & (df[x].str.lower() != "nan")]
    if df.empty:
        raise ValueError(f"复合柱饼图：列 {x} 没有可用类目")
    for c in cols:
        df[c] = _num(df, c, "复合柱饼图")

    # 类目顺序按原表出现顺序：年龄段（<20 … >80）、分期（I–IV）都有天然序，
    # 按数值或字典序重排会把图读错
    cats = list(pd.unique(df[x]))
    if len(cats) > 8:
        raise ValueError(f"复合柱饼图最多 8 个类目，当前 {len(cats)} 个："
                         "一行排 8 个以上的饼，直径会小于 1 cm")
    mat = (df.groupby(x, sort=False)[cols].agg(how)
             .reindex(cats).fillna(0).to_numpy(dtype=float))

    if swap:
        mat, cats, series = mat.T, list(cols), list(cats)
    else:
        series = list(cols)
    n_x, n_s = len(cats), len(series)

    fig = plt.figure(figsize=(6.3, 5.1))
    ax = fig.add_axes([0.088, 0.425, 0.895, 0.500])
    colors = _colors(n_s)
    xs = np.arange(n_x)
    group_w = 0.76
    bw = group_w / n_s
    for j in range(n_s):
        ax.bar(xs - group_w / 2 + bw * (j + 0.5), mat[:, j], width=bw * 0.95,
               color=colors[j], edgecolor="white", linewidth=0.9, zorder=3,
               label=series[j])
    ax.set_xticks(xs, cats)
    ax.set_xlim(-0.52, n_x - 0.48)
    ax.set_ylim(0, np.ceil(np.nanmax(mat) / 10.0) * 10 + 8)
    ax.set_ylabel(ylabel or f"数值（{_AGG_CN[how]}）")
    ax.grid(axis="y", color="#e8ebf2", linewidth=0.7)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.text(-0.075, 1.02, "A", transform=ax.transAxes, fontsize=10,
            fontweight="bold", ha="left", va="bottom")

    # 每个类目一个饼：扇区 = 该类目下各系列的构成比（与柱同色）
    pie_w = 0.895 / n_x
    pie_h = pie_w * 6.3 / 5.1                 # 折算成内接正方形，饼才是正圆
    # 类目少时饼会撑得比柱组还宽：把视窗按比例放大，饼径封顶在 1.13 inch，
    # 否则 2 个类目时饼径 2.8 inch，饼比整张图还高
    zoom = max(1.0, pie_w * 6.3 / 1.128)
    skipped = 0
    for i in range(n_x):
        sub = fig.add_axes([0.088 + i * pie_w, 0.125, pie_w, pie_h])
        if mat[i].sum() <= 0:
            sub.axis("off")
            continue
        wedges, _ = sub.pie(
            mat[i], startangle=90, counterclock=False, colors=colors, radius=1.0,
            wedgeprops={"edgecolor": "white", "linewidth": 0.9, "zorder": 3})
        # 先定视窗再摆标签：标签宽度要按「数据单位 → inch」折算，视窗没定就没法算
        sub.set_xlim(-1.18 * zoom, 1.18 * zoom)
        sub.set_ylim(-1.18 * zoom, 1.18 * zoom)
        sub.set_aspect("equal")
        skipped += _pct_in_pie(sub, wedges, mat[i])
        sub.axis("off")
    # 饼不再重复类目名：柱子正下方逐列对齐，再写一遍就是同一行字出现两次。
    # B 标号落在柱子刻度行之下、饼之上，两行文字才不打架
    fig.text(0.048, 0.350, "B", fontsize=10, fontweight="bold",
             ha="left", va="bottom")

    fig.legend(
        [plt.Rectangle((0, 0), 1, 1, facecolor=colors[j], edgecolor="none")
         for j in range(n_s)],
        series, loc="lower center", ncol=n_s, frameon=False, fontsize=7.8,
        handlelength=1.0, handleheight=0.85, columnspacing=1.4,
        handletextpad=0.5, bbox_to_anchor=(0.535, 0.025),
    )
    if title:
        ax.set_title(title)
    note = (f"横轴 {n_x} 类 × 柱内 {n_s} 个系列（柱高 = {_AGG_CN[how]}）；下方每个饼为"
            f"该类目内各系列的构成比，合计 {mat.sum():.0f}。")
    note = note.replace(".0。", "。")
    if skipped:
        note += f"（{skipped} 个极窄扇区连旋转后也放不下百分比，未标注）"
    return _finish(fig, "复合柱饼图", "bar_pie", note,
                   n=int(df[x].nunique()), series=n_s)


# ---------------------------------------------------------------------------
# 面积 / 多列折线
# ---------------------------------------------------------------------------
def area(
    data: pd.DataFrame,
    x: str,
    cols: list[str],
    stacked: bool = True,
    title: str = "",
    ylabel: str | None = None,
):
    """面积图：多指标随连续变量（时间/剂量）的累积趋势，可堆叠。"""
    plt = _plt()
    cols = [c for c in (cols or []) if c]
    if not cols:
        raise ValueError("请至少选一个数值列")
    require_columns(data, [x] + cols, "面积图")
    df = data.copy()
    df[x] = _num(df, x, "面积图")
    for c in cols:
        df[c] = _num(df, c, "面积图")
    df = df.dropna(subset=[x]).sort_values(x)
    fig, ax = plt.subplots(figsize=(5.6, 3.9))
    colors = _colors(len(cols))
    if stacked:
        ax.stackplot(df[x], *[df[c].fillna(0) for c in cols], labels=cols,
                     colors=colors, alpha=.85, edgecolor="white", linewidth=.4)
    else:
        for ci, c in enumerate(cols):
            ax.fill_between(df[x], df[c].fillna(0), color=colors[ci], alpha=.30)
            ax.plot(df[x], df[c], color=colors[ci], lw=1.6, label=c)
    ax.set_xlabel(x)
    ax.set_ylabel(ylabel or "数值")
    ax.legend(frameon=False, fontsize=8, ncol=min(3, len(cols)))
    if title:
        ax.set_title(title)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return _finish(fig, "面积图", "area",
                   ("堆叠面积" if stacked else "重叠面积") + f"，列：{'、'.join(cols)}。",
                   n=int(len(df)))


def line_multi(
    data: pd.DataFrame,
    x: str,
    cols: list[str],
    marker: bool = True,
    title: str = "",
    ylabel: str | None = None,
):
    """多列折线图：同一横轴下并列若干指标（如同一指标的多个随访点均值）。

    传 ``cols`` 而不是长表 + 分组，是为了让医生少做一次 reshape —— 临床上
    一个随访点一列的宽表更常见。
    """
    plt = _plt()
    cols = [c for c in (cols or []) if c]
    if not cols:
        raise ValueError("请至少选一个数值列")
    require_columns(data, [x] + cols, "折线图")
    df = data.copy()
    df[x] = _num(df, x, "折线图")
    for c in cols:
        df[c] = _num(df, c, "折线图")
    df = df.dropna(subset=[x]).sort_values(x)
    fig, ax = plt.subplots(figsize=(5.6, 3.9))
    colors = _colors(len(cols))
    for ci, c in enumerate(cols):
        ax.plot(df[x], df[c], color=colors[ci], lw=1.7, label=c,
                marker="o" if marker else None, ms=4, mfc="white", mew=1.2)
    ax.set_xlabel(x)
    ax.set_ylabel(ylabel or "数值")
    ax.legend(frameon=False, fontsize=8)
    if title:
        ax.set_title(title)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e8ebf2", linewidth=.7)
    ax.set_axisbelow(True)
    fig.tight_layout()
    return _finish(fig, "折线图", "line_multi", f"列：{'、'.join(cols)}。", n=int(len(df)))


# ---------------------------------------------------------------------------
# 气泡 / 雷达
# ---------------------------------------------------------------------------
def bubble(
    data: pd.DataFrame,
    x: str,
    y: str,
    size: str | None = None,
    color: str | None = None,
    label: str | None = None,
    alpha: float = .75,
    title: str = "",
    xlabel: str | None = None,
    ylabel: str | None = None,
):
    """气泡图：x/y 定位，``size`` 映射样本量或权重，``color`` 映射显著性/效应量。

    这是 CNS 图库里出现频率最高的"三变量一张图"；比散点多的两维必须写进图注，
    否则读者只能看到"点的大小不同"却不知代表什么。
    """
    plt = _plt()
    require_columns(data, [x, y], "气泡图")
    df = data.copy()
    for c in [x, y] + [c for c in (size, color) if c]:
        df[c] = _num(df, c, "气泡图")
    df = df.dropna(subset=[x, y])
    if df.empty:
        raise ValueError("去掉缺失后没有数据点")
    if size:
        sz = df[size].to_numpy(float)
        sz = np.where(np.isfinite(sz), sz, np.nanmedian(sz))
        lo, hi = np.nanmin(sz), np.nanmax(sz)
        rng = hi - lo or 1.0
        sizes = 18 + 420 * (sz - lo) / rng
    else:
        sizes = 60
    fig, ax = plt.subplots(figsize=(5.6, 4.2))
    if color:
        sc = ax.scatter(df[x], df[y], s=sizes, c=df[color], cmap="RdYlBu_r",
                        alpha=alpha, edgecolors="white", linewidths=.5)
        cb = fig.colorbar(sc, ax=ax, fraction=.045, pad=.02)
        cb.set_label(color, fontsize=8.5)
        cb.ax.tick_params(labelsize=7.5)
    else:
        ax.scatter(df[x], df[y], s=sizes, color=_colors(1)[0], alpha=alpha,
                   edgecolors="white", linewidths=.5)
    if label:
        require_columns(df, [label], "气泡图")
        for _, r in df.head(30).iterrows():
            ax.annotate(str(r[label])[:14], (r[x], r[y]), fontsize=6.8,
                        xytext=(3, 3), textcoords="offset points", color="#37414f")
    ax.set_xlabel(xlabel or x)
    ax.set_ylabel(ylabel or y)
    if title:
        ax.set_title(title)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    dims = [f"x={x}", f"y={y}"]
    if size:
        dims.append(f"点大小={size}")
    if color:
        dims.append(f"颜色={color}")
    return _finish(fig, "气泡图", "bubble",
                   f"四维映射：{'，'.join(dims)}；透明度 {alpha}；标注前 30 点。",
                   n=int(len(df)))


def radar(
    data: pd.DataFrame,
    label: str,
    cols: list[str],
    scale: str = "max",
    title: str = "",
):
    """雷达图：多指标"画像"对比（体质辨识、证候维度、多器官指标）。

    ``scale`` 三选一，默认 ``max``（各指标除以该指标最大值）——这是唯一
    保留组间比例关系的做法。``minmax`` 把每轴拉到 0–1，两组时必然出现
    "一组全 0、另一组全 1"的假象，只在多组比较相对位次时用，且必须图注说明。
    ``raw`` 不做缩放，仅在指标量纲一致时可用。
    """
    plt = _plt()
    cols = [c for c in (cols or []) if c]
    if len(cols) < 3:
        raise ValueError("雷达图至少需要 3 个指标")
    require_columns(data, [label] + cols, "雷达图")
    df = data.copy()
    for c in cols:
        df[c] = _num(df, c, "雷达图")
    g = df.groupby(df[label].astype(str))[cols].mean()
    if len(g) > 6:
        raise ValueError(f"{label} 有 {len(g)} 组，雷达图最多 6 组（再多线条不可辨）")
    mat = g.to_numpy(float)
    if scale == "max":
        hi = np.nanmax(mat, axis=0)
        hi = np.where(np.abs(hi) < 1e-12, 1.0, hi)
        mat = mat / hi
        note_scale = "各指标除以该指标最大值（保留组间比例）"
    elif scale == "minmax":
        lo = np.nanmin(mat, axis=0)
        hi = np.nanmax(mat, axis=0)
        rng = np.where((hi - lo) == 0, 1.0, hi - lo)
        mat = (mat - lo) / rng
        note_scale = "各指标 min-max 归一化（0–1 为相对位次，不保留比例）"
    elif scale == "raw":
        note_scale = "原始量纲（仅当各指标单位一致时可用）"
    else:
        raise ValueError("scale 只能是 max / minmax / raw")
    ang = np.linspace(0, 2 * np.pi, len(cols), endpoint=False).tolist()
    ang += ang[:1]
    fig = plt.figure(figsize=(4.9, 4.6))
    ax = fig.add_subplot(111, polar=True)
    colors = _colors(len(g))
    for i, name in enumerate(g.index):
        vals = mat[i].tolist() + [mat[i][0]]
        ax.plot(ang, vals, color=colors[i], lw=1.6, label=str(name))
        ax.fill(ang, vals, color=colors[i], alpha=.14)
    ax.set_xticks(ang[:-1], cols, fontsize=8.5)
    ax.set_yticklabels([])
    if scale != "raw":
        ax.set_ylim(0, max(1.02, float(np.nanmax(mat)) * 1.02))
    ax.grid(color="#dfe4ee", linewidth=.7)
    ax.legend(loc="upper right", bbox_to_anchor=(1.24, 1.10), frameon=False, fontsize=8)
    if title:
        ax.set_title(title, pad=16)
    fig.tight_layout()
    return _finish(fig, "雷达图", "radar",
                   f"坐标为组均值，{note_scale}；指标 {len(cols)} 个，组数 {len(g)}。",
                   n=int(len(df)))


# ---------------------------------------------------------------------------
# 树图
# ---------------------------------------------------------------------------
def _squarify(values: list[float], x: float, y: float, w: float, h: float) -> list[tuple]:
    """squarify 布局（Bruls 等 2000）：保证矩形尽量接近正方形。

    自实现 30 行，避免为一个树图引入依赖；算法与 squarify 库一致：
    沿当前最短边铺一行，行内面积按比例分配，铺满后切到剩余矩形。
    """
    vals = [v for v in values if v > 0]
    total = sum(vals)
    if total <= 0:
        return []
    scaled = [v * (w * h) / total for v in vals]
    out: list[tuple] = []
    i = 0
    while i < len(scaled):
        # 当前剩余矩形的最短边决定行高
        if w >= h:
            row, acc, j = [], 0.0, i
            while j < len(scaled) and (not row or acc + scaled[j] <= w * h * 0.35):
                row.append(scaled[j])
                acc += scaled[j]
                j += 1
            row_h = acc / w if w else 0
            cx = x
            for v in row:
                rw = v / row_h if row_h else 0
                out.append((cx, y, rw, row_h))
                cx += rw
            y += row_h
            h -= row_h
            i = j
        else:
            row, acc, j = [], 0.0, i
            while j < len(scaled) and (not row or acc + scaled[j] <= w * h * 0.35):
                row.append(scaled[j])
                acc += scaled[j]
                j += 1
            row_w = acc / h if h else 0
            cy = y
            for v in row:
                rh = v / row_w if row_w else 0
                out.append((x, cy, row_w, rh))
                cy += rh
            x += row_w
            w -= row_w
            i = j
    return out


def treemap(
    data: pd.DataFrame,
    label: str,
    value: str | None = None,
    top: int = 14,
    title: str = "",
):
    """矩形树图：面积正比于数值，适合展示"分类占比 + 量级"双重信息。

    与饼图的分工：类别多于 8 个、且面积差异大时树图更清晰（无角度误差）；
    类别少且只需看占比时仍用饼图。
    """
    plt = _plt()
    require_columns(data, [label], "树图")
    if value:
        df = data.copy()
        df[value] = _num(df, value, "树图")
        s = df.groupby(df[label].astype(str))[value].sum()
    else:
        s = data[label].astype(str).value_counts()
    s = s[s > 0].sort_values(ascending=False)
    if s.empty:
        raise ValueError("没有可画的类别")
    merged = 0
    cut = max(2, int(top or 14))
    if len(s) > cut:
        merged = len(s) - cut
        s = pd.concat([s.head(cut), pd.Series({"其他": s.iloc[cut:].sum()})])
    total = float(s.sum())
    fig, ax = plt.subplots(figsize=(6.0, 4.2))
    rects = _squarify(s.to_numpy(float).tolist(), 0.0, 0.0, 100.0, 100.0)
    colors = _colors(len(s))
    for (rx, ry, rw, rh), name, v, c in zip(rects, s.index, s.values, colors):
        ax.add_patch(plt.Rectangle((rx, ry), rw, rh, facecolor=c, edgecolor="white", lw=1.6))
        share = v / total * 100
        if rw * rh > 120:
            ax.text(rx + rw / 2, ry + rh / 2, f"{name}\n{share:.1f}%", ha="center",
                    va="center", fontsize=8.5, color="white", linespacing=1.35)
        elif rw * rh > 45:
            ax.text(rx + rw / 2, ry + rh / 2, f"{share:.0f}%", ha="center", va="center",
                    fontsize=7.5, color="white")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")
    if title:
        ax.set_title(title)
    fig.tight_layout()
    note = f"面积 ∝ 数值；共 {len(s)} 块" + (f"（{merged} 个小类合并为「其他」）" if merged else "")
    return _finish(fig, "矩形树图", "treemap", note + "。", n=int(len(s)))


# ---------------------------------------------------------------------------
# 棒棒糖 / 密度曲线
# ---------------------------------------------------------------------------
def lollipop(
    data: pd.DataFrame,
    label: str,
    value: str,
    agg: str = "mean",
    top: int = 15,
    title: str = "",
    xlabel: str | None = None,
):
    """棒棒糖图：点 + 细线，排序展示排名类数据。

    与条形图的分工：条形用面积编码长度，棒棒糖只留端点，视觉更轻；
    类别多、数值差异大时，读者更容易比较端点位置而不是条块面积。
    学术场景常见于「基因突变频率」「通路富集显著性」排名。
    """
    plt = _plt()
    require_columns(data, [label, value], "棒棒糖图")
    df = data.copy()
    df[value] = _num(df, value, "棒棒糖图")
    df = df.dropna(subset=[value])
    g = df.groupby(df[label].astype(str))[value].apply(lambda s: _agg(s, agg))
    g = g.sort_values(ascending=True)
    cut = max(1, int(top or 15))
    dropped = max(0, len(g) - cut)
    g = g.tail(cut)

    fig, ax = plt.subplots(figsize=(5.2, max(3.0, 0.32 * len(g) + 1.4)))
    ys = np.arange(len(g))
    ax.hlines(ys, 0, g.values, color="#c9d4e6", linewidth=1.4)
    ax.scatter(g.values, ys, s=52, color=_colors(1)[0], zorder=3,
               edgecolors="white", linewidths=.8)
    for y, v in zip(ys, g.values):
        ax.text(v, y, f" {v:.3g}", va="center", fontsize=7.5, color="#37414f")
    ax.set_yticks(ys, list(g.index), fontsize=8.5)
    ax.set_xlabel(xlabel or f"{value}（{agg}）")
    if title:
        ax.set_title(title)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="x", color="#e8ebf2", linewidth=.7)
    ax.set_axisbelow(True)
    fig.tight_layout()
    note = f"按{agg}排序，显示前 {len(g)} 项" + (f"（另有 {dropped} 项未显示）" if dropped else "")
    return _finish(fig, "棒棒糖图", "lollipop", note + "。", n=int(len(df)))


def density(
    data: pd.DataFrame,
    x: str,
    by: str | None = None,
    fill: bool = True,
    title: str = "",
    xlabel: str | None = None,
):
    """核密度曲线：看分布形状比直方图平滑，组间叠加对比尤其清楚。

    带宽用 Silverman/Scott 规则自动取；样本量 < 30 时不建议用 —— 小样本的
    密度曲线几乎完全由带宽决定，看着平滑其实是假象，此时用箱线或雨云更诚实。
    """
    plt = _plt()
    require_columns(data, [x] + ([by] if by else []), "密度图")
    df = data.copy()
    df[x] = _num(df, x, "密度图")
    df = df.dropna(subset=[x])
    if len(df) < 30:
        res_note = f"样本量仅 {len(df)}，密度曲线受带宽影响大，建议改用箱线或雨云图。"
    else:
        res_note = ""

    groups = list(pd.unique(df[by].astype(str))) if by else [None]
    if len(groups) > 6:
        raise ValueError(f"{by} 有 {len(groups)} 个水平，密度曲线最多 6 组，否则线条互相遮挡")
    fig, ax = plt.subplots(figsize=(5.6, 3.9))
    colors = _colors(len(groups))
    try:
        from scipy.stats import gaussian_kde

        for gi, g in enumerate(groups):
            sub = df[df[by].astype(str) == g][x] if g is not None else df[x]
            if len(sub) < 3 or sub.nunique() < 2:
                continue
            kde = gaussian_kde(sub.to_numpy(float))
            xs = np.linspace(sub.min(), sub.max(), 200)
            ys = kde(xs)
            ax.plot(xs, ys, color=colors[gi], lw=1.8, label=str(g) if g is not None else x)
            if fill:
                ax.fill_between(xs, ys, color=colors[gi], alpha=.18)
    except Exception:  # 极端数据（全同值）kde 会失败，退回直方图
        ax.hist(df[x], bins=24, color=_colors(1)[0], alpha=.75)
        res_note += "（核密度估计失败，已退回直方图）"

    ax.set_xlabel(xlabel or x)
    ax.set_ylabel("密度")
    if by:
        ax.legend(frameon=False, fontsize=8, title=by, title_fontsize=8)
    if title:
        ax.set_title(title)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return _finish(fig, "密度曲线", "density", res_note or "核密度曲线（Silverman 带宽）。",
                   n=int(len(df)))
