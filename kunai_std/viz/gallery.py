"""基础分析图库：旭日、玫瑰、极坐标、漏斗、河流、哑铃、蜂群等"看着高级、参数很少"的图。

为什么单独一个模块
------------------
``shapes.py`` 收的是论文里出现频率最高的那十来种形状（柱、条、饼、环、面积、
气泡、雷达、树图）；``plots.py`` 收的是 matplotlib 没有现成函数的图（桑基、
雨云、瀑布、KM）。这里是第三类需求：**在 CNS 级期刊图库里常见、医生点开就想用，
但 matplotlib 侧要手写几十行布局**的图 —— 极坐标柱、旭日、玫瑰、漏斗、河流图、
哑铃、蜂群、包泡……每张图单独做一个命令会让能力台膨胀到几百条，故用一个
``gallery`` 入口 + ``kind`` 枚举分发，与 ``stats.viz`` 的做法一致。

设计取舍
--------
1. **零新依赖**。只用 numpy / pandas / matplotlib（含 mpl_toolkits），
   不用 squarify、wordcloud、geopandas —— 医院内网离线装不上就全废。
2. **每张图只吃长表 + 列映射**。前端只问「哪个是分组、哪个是数值」，
   布局细节在函数内定好，医生不需要理解 theta/radius。
3. **值缺失直接报错，不静默丢行**。图注里写清样本量与聚合口径，
   避免"图上少了一半人但没人发现"。
4. **配色跟随主题**。一律走 ``theme.palette()``，换主题时整库同步变。

对外命令
--------
``gallery(data, kind, ...)``：``kind`` 取 :data:`KINDS` 里的值。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from matplotlib.cm import ScalarMappable
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, Polygon, Wedge

from ..core import theme
from ..core.io import style
from ..core.result import Result
from ..core.validate import require_columns

__all__ = ["gallery", "KINDS", "KIND_NAMES"]

#: kind → 中文名（同时用于图注与图库条目）
KIND_NAMES: dict[str, str] = {
    "sunburst": "旭日图",
    "donut_nested": "嵌套环形图",
    "rose": "玫瑰图",
    "half_donut": "半环图",
    "ring_bar": "环形柱状图",
    "polar_bar": "极坐标柱状图",
    "polar_scatter": "极坐标散点图",
    "polar_heatmap": "极坐标热力图",
    "pie_3d": "3D 饼图",
    "funnel": "漏斗图",
    "pyramid": "金字塔图",
    "bar_percent": "百分比堆积条形图",
    "bar_diverging": "正负双向条形图",
    "bar_3d": "3D 柱状图",
    "bar_dot": "点图",
    "area_percent": "百分比堆积面积图",
    "streamgraph": "河流图",
    "step": "阶梯图",
    "slope": "坡道图",
    "dumbbell": "哑铃图",
    "scatter_3d": "3D 散点图",
    "hexbin": "六边形分箱图",
    "scatter_jitter": "抖动散点图",
    "ridgeline": "山脊图",
    "beeswarm": "蜂群图",
    "box_jitter": "箱线散点图",
    "bubble_pack": "包泡图",
    "pairplot": "散点矩阵图",
}

KINDS: list[str] = list(KIND_NAMES)


# ---------------------------------------------------------------------------
# 公共小工具
# ---------------------------------------------------------------------------
def _plt():
    """先套期刊风格再 import pyplot（顺序反了 rcParams 不生效）。"""
    return style()


def _colors(n: int) -> list[str]:
    pal = list(theme.palette()) or ["#4C72B0"]
    return [pal[i % len(pal)] for i in range(max(int(n), 1))]


def _shade(color: str, factor: float) -> tuple[float, float, float]:
    """按系数提亮/压暗一个十六进制颜色，用于同色系分层（旭日、3D 饼）。"""
    from matplotlib.colors import to_rgb

    r, g, b = to_rgb(color)
    if factor >= 1:
        return (r + (1 - r) * (factor - 1), g + (1 - g) * (factor - 1),
                b + (1 - b) * (factor - 1))
    return (r * factor, g * factor, b * factor)


def _num(df: pd.DataFrame, col: str, ctx: str) -> pd.Series:
    require_columns(df, [col], ctx)
    s = pd.to_numeric(df[col], errors="coerce")
    if s.notna().sum() == 0:
        raise ValueError(f"{ctx}：列 {col} 没有可用数值")
    return s


def _need(p: dict, key: str, ctx: str) -> str:
    v = p.get(key)
    if not v:
        raise ValueError(f"{ctx}：缺少必填字段 {key}")
    return str(v)


def _finish(fig, kind: str, note: str, key: str | None = None, **meta) -> Result:
    plt = _plt()
    name = KIND_NAMES.get(kind, kind)
    res = Result.create(name, None, **meta)
    res.add_figure(fig, key or kind)
    plt.close(fig)
    res.add_text(note or f"已生成{name}。")
    res.save()
    return res


def _label_col(df: pd.DataFrame, col: str) -> pd.Series:
    """分类列统一转字符串并去掉空值，避免 groupby 把 NaN 当成一类。"""
    s = df[col].astype("string").fillna("缺失").astype(str)
    return s


def _agg_table(df: pd.DataFrame, keys: list[str], value: str | None,
               how: str = "sum") -> pd.Series:
    """按 ``keys`` 汇总：有 ``value`` 用它的和/均值，没有就计数。"""
    tmp = pd.DataFrame({k: _label_col(df, k) for k in keys})
    if value:
        tmp["_v"] = pd.to_numeric(df[value], errors="coerce")
        out = tmp.groupby(keys, observed=True)["_v"].agg(how)
    else:
        out = tmp.groupby(keys, observed=True).size()
    out = out.dropna()
    if out.empty or float(np.nansum(out.to_numpy())) <= 0:
        raise ValueError("汇总结果为空或全为 0，检查分组列与数值列是否选对")
    return out


def _cut_top(s: pd.Series, top: int) -> tuple[pd.Series, int]:
    """类别过多时保留前 ``top`` 个，其余合并为「其他」。返回 (序列, 被合并类数)。"""
    cut = max(2, int(top or 8))
    if len(s) <= cut:
        return s, 0
    return pd.concat([s.head(cut), pd.Series({"其他": s.iloc[cut:].sum()})]), len(s) - cut


def _sector(t1: float, t2: float, r_in: float, r_out: float, n: int = 28) -> np.ndarray:
    """扇环 → 笛卡尔多边形顶点（``t1``/``t2`` 为角度，单位度）。"""
    th = np.linspace(np.radians(t1), np.radians(t2), n)
    outer = np.c_[r_out * np.cos(th), r_out * np.sin(th)]
    inner = np.c_[r_in * np.cos(th[::-1]), r_in * np.sin(th[::-1])]
    return np.vstack([outer, inner])


def _kde(values: np.ndarray, grid: np.ndarray) -> np.ndarray:
    """高斯核密度；样本太少时退化为正态近似，避免 gaussian_kde 抛奇异矩阵。"""
    v = values[np.isfinite(values)]
    if v.size < 3:
        mu, sd = (float(v.mean()) if v.size else 0.0), (float(v.std(ddof=1)) if v.size > 1 else 1.0)
        sd = sd or 1.0
        return np.exp(-0.5 * ((grid - mu) / sd) ** 2) / (sd * np.sqrt(2 * np.pi))
    from scipy import stats as st

    try:
        return st.gaussian_kde(v)(grid)
    except Exception:  # 全等值等病态输入
        sd = float(v.std(ddof=1)) or 1.0
        return np.exp(-0.5 * ((grid - float(v.mean())) / sd) ** 2) / (sd * np.sqrt(2 * np.pi))


# ---------------------------------------------------------------------------
# 分类轴工具：类别位置 + 标签
# ---------------------------------------------------------------------------
def _cat_positions(df: pd.DataFrame, col: str, order: list[str] | None = None):
    cats = order or list(dict.fromkeys(_label_col(df, col)))
    pos = {c: i for i, c in enumerate(cats)}
    return cats, pos


# ---------------------------------------------------------------------------
# 饼图家族
# ---------------------------------------------------------------------------
_HANDLERS: dict = {}


def _chart(kind: str):
    def deco(fn):
        _HANDLERS[kind] = fn
        return fn

    return deco


@_chart("sunburst")
def _sunburst(plt, df, p):
    """旭日图：内环一级分类，外环二级分类，扇区角度正比于数值。"""
    label = _need(p, "label", "旭日图")
    by = p.get("by")
    keys = [label] + ([by] if by else [])
    agg = _agg_table(df, keys, p.get("value"))
    total = agg.groupby(level=0, observed=True).sum().sort_values(ascending=False)
    total, merged = _cut_top(total, p.get("top") or 8)
    agg = agg[agg.index.get_level_values(0).isin(total.index)]

    fig, ax = plt.subplots(figsize=(5.4, 5.4))
    base = _colors(len(total))
    outer_vals, outer_cols = [], []
    for i, k in enumerate(total.index):
        sub = agg.loc[k]
        if isinstance(sub, float) or np.isscalar(sub):
            sub = pd.Series({k: sub})
        sub = sub.sort_values(ascending=False)
        for j, v in enumerate(sub.to_numpy()):
            outer_vals.append(float(v))
            outer_cols.append(_shade(base[i], max(0.45, 1 - 0.18 * j)))
    ax.pie(outer_vals, radius=1.0, colors=outer_cols, startangle=90, counterclock=False,
           wedgeprops={"width": 0.30, "edgecolor": "white", "linewidth": 1.0})
    ax.pie(total.to_numpy(), radius=0.70, colors=base, startangle=90, counterclock=False,
           wedgeprops={"width": 0.30, "edgecolor": "white", "linewidth": 1.0})
    for i, (k, v) in enumerate(total.items()):
        frac = v / total.sum()
        ang = 90 - 360 * (frac / 2 + sum(total.iloc[:i]) / total.sum())
        rad = np.deg2rad(ang)
        ax.text(0.53 * np.cos(rad), 0.53 * np.sin(rad), f"{k}\n{frac:.0%}",
                ha="center", va="center", fontsize=7.6, color="#33415c")
    ax.text(0, 0, f"合计\n{int(total.sum()) if float(total.sum()).is_integer() else total.sum():,}",
            ha="center", va="center", fontsize=9, color="#5b6472")
    ax.legend(total.index, loc="center left", bbox_to_anchor=(1.02, .5), frameon=False, fontsize=8)
    ax.set_aspect("equal")
    fig.tight_layout()
    note = f"内环＝{label}" + (f"，外环＝{by}" if by else "（单层）") + "；角度正比于合计值"
    if merged:
        note += f"，{merged} 个小类已合并为「其他」"
    return fig, note + "。"


@_chart("donut_nested")
def _donut_nested(plt, df, p):
    """双环图：外环为二级分类，内环为一级分类合计。"""
    label = _need(p, "label", "嵌套环形图")
    by = _need(p, "by", "嵌套环形图")
    agg = _agg_table(df, [by, label], p.get("value"))
    outer = agg.groupby(level=1, observed=True).sum().sort_values(ascending=False)
    inner = agg.groupby(level=0, observed=True).sum().sort_values(ascending=False)
    fig, ax = plt.subplots(figsize=(5.4, 5.0))
    oc = _colors(len(outer))
    ax.pie(inner.to_numpy(), radius=0.70, colors=[_shade(c, 0.55) for c in _colors(len(inner))],
           startangle=90, counterclock=False,
           wedgeprops={"width": 0.40, "edgecolor": "white", "linewidth": 1.2})
    ax.pie(outer.to_numpy(), radius=1.0, colors=oc, startangle=90, counterclock=False,
           wedgeprops={"width": 0.26, "edgecolor": "white", "linewidth": 1.2})
    ax.legend([f"{i}（{by}）" for i in inner.index] + list(outer.index),
              loc="center left", bbox_to_anchor=(1.02, .5), frameon=False, fontsize=7.6)
    ax.set_aspect("equal")
    ax.set_title(f"内环：{by}｜外环：{label}", fontsize=10)
    fig.tight_layout()
    return fig, f"内环为 {by} 合计（{len(inner)} 类），外环为 {label} 分布（{len(outer)} 项）。"


@_chart("rose")
def _rose(plt, df, p):
    """玫瑰图（南丁格尔玫瑰）：半径正比于数值，角度等分。"""
    label = _need(p, "label", "玫瑰图")
    s = _agg_table(df, [label], p.get("value")).sort_values(ascending=False)
    s, merged = _cut_top(s, p.get("top") or 12)
    n = len(s)
    theta = np.linspace(0, 2 * np.pi, n, endpoint=False) + np.pi / n
    fig = plt.figure(figsize=(5.0, 5.0))
    ax = fig.add_subplot(projection="polar")
    ax.bar(theta, s.to_numpy(), width=2 * np.pi / n * 0.92, color=_colors(n),
           edgecolor="white", linewidth=.8, alpha=.9)
    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)
    ax.set_xticks(theta, [str(i) for i in s.index], fontsize=7.6)
    ax.set_yticklabels([])
    ax.grid(color="#e8ebf2", linewidth=.7)
    ax.set_title(f"{label} 玫瑰图", fontsize=10, pad=14)
    fig.tight_layout()
    note = f"共 {n} 个扇区，半径正比于数值" + (f"（{merged} 类已合并为「其他」）" if merged else "")
    return fig, note + "。"


@_chart("half_donut")
def _half_donut(plt, df, p):
    """半环图：上半圆环，标签放在扇区外侧，适合少量类别的构成比。

    用 ``Wedge`` 手绘而不是 ``ax.pie``：``pie`` 永远铺满 360°，靠裁 ylim 做半圆
    在不同 matplotlib 版本下会被 aspect 重置，画出来还是整圆。
    """
    label = _need(p, "label", "半环图")
    s = _agg_table(df, [label], p.get("value")).sort_values(ascending=False)
    s, merged = _cut_top(s, p.get("top") or 8)
    total = float(s.sum())
    fig, ax = plt.subplots(figsize=(5.4, 3.0))
    colors = _colors(len(s))
    ang = 0.0
    for (k, v), c in zip(s.items(), colors):
        span = 180 * float(v) / total
        ax.add_patch(Wedge((0, 0), 1.0, ang, ang + span, width=0.42, facecolor=c,
                           edgecolor="white", linewidth=1.4))
        mid = np.deg2rad(ang + span / 2)
        share = 100 * float(v) / total
        ax.text(0.79 * np.cos(mid), 0.79 * np.sin(mid),
                f"{share:.0f}%" if share >= 5 else "", ha="center", va="center",
                fontsize=8, color="white", fontweight="bold")
        ax.text(1.08 * np.cos(mid), 1.08 * np.sin(mid), f"{k}\n{v:,.0f}", ha="center",
                va="center", fontsize=8, color="#33415c")
        ang += span
    ax.plot([-1.02, 1.02], [0, 0], color="white", linewidth=2, solid_capstyle="butt", zorder=5)
    ax.text(0, 0.30, f"合计 {total:,.0f}", ha="center", va="center", fontsize=10, color="#5b6472")
    ax.set_xlim(-1.45, 1.45)
    # 上界原来给到 1.34，而最外标签只在 1.08 + 两行字高：多出来的 0.2 全变成顶部白边
    ax.set_ylim(-0.12, 1.20)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.tight_layout()
    note = f"上半圆环，共 {len(s)} 类构成比" + (f"（{merged} 类合并）" if merged else "")
    return fig, note + "。"


@_chart("ring_bar")
def _ring_bar(plt, df, p):
    """环形柱状图：类别沿圆周排布，柱高＝数值，适合展示周期/排名。"""
    label = _need(p, "label", "环形柱状图")
    s = _agg_table(df, [label], p.get("value")).sort_values(ascending=False)
    s, merged = _cut_top(s, p.get("top") or 16)
    n = len(s)
    theta = np.linspace(0, 2 * np.pi, n, endpoint=False)
    fig = plt.figure(figsize=(5.4, 5.4))
    ax = fig.add_subplot(projection="polar")
    bars = ax.bar(theta, s.to_numpy(), width=2 * np.pi / n * 0.78,
                  color=_colors(n), edgecolor="white", linewidth=.6)
    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)
    ax.set_xticks([])
    ax.set_yticklabels([])
    ax.spines["polar"].set_visible(False)
    ax.grid(False)
    vmax = float(s.max())
    for i, (k, v) in enumerate(s.items()):
        a = theta[i]
        r = v + vmax * 0.10
        rot = np.degrees(-a) % 360
        rot = rot if rot <= 180 else rot - 360
        ax.text(a, r, str(k), ha="center", va="center", fontsize=7.4,
                rotation=rot, rotation_mode="anchor", color="#33415c")
    ax.set_ylim(0, vmax * 1.28)
    ax.set_title(f"{label} 环形柱状图", fontsize=10, pad=18)
    fig.tight_layout()
    note = f"沿圆周排布 {n} 个类别，柱高＝数值；标签环绕外圈" + (
        f"（{merged} 类合并）" if merged else "")
    return fig, note + "。"


@_chart("pie_3d")
def _pie_3d(plt, df, p):
    """3D 饼图：饼图加厚度，观感更"海报"，数值读法与普通饼图一致。"""
    label = _need(p, "label", "3D 饼图")
    s = _agg_table(df, [label], p.get("value")).sort_values(ascending=False)
    s, merged = _cut_top(s, p.get("top") or 8)
    vals = s.to_numpy(dtype=float)
    fracs = vals / vals.sum()
    fig, ax = plt.subplots(figsize=(5.6, 4.4))
    depth = 0.18
    colors = _colors(len(vals))
    start = 90.0
    wedges = []
    for f, c in zip(fracs, colors):
        span = 360 * f
        t1, t2 = start - span, start
        wedges.append((t1, t2, f, c))
        start = t1
    # 先铺完所有扇区的侧面，再统一盖顶面：否则后一个扇区的侧面会压在前一个顶面上，
    # 出现"内嵌一块深色梯形"的错位感。
    for t1, t2, _f, c in wedges:
        for k in range(14, 0, -1):
            ax.add_patch(Wedge((0, -depth * k / 14), 1.0, t1, t2,
                               facecolor=_shade(c, 0.55 + 0.02 * (14 - k)), edgecolor="none"))
    for t1, t2, f, c in wedges:
        ax.add_patch(Wedge((0, 0), 1.0, t1, t2, facecolor=c, edgecolor="white", linewidth=1.0))
        mid = np.deg2rad((t1 + t2) / 2)
        ax.text(0.62 * np.cos(mid), 0.62 * np.sin(mid), f"{f:.0%}", ha="center", va="center",
                fontsize=8, color="white", fontweight="bold")
    ax.set_xlim(-1.1, 1.1)
    ax.set_ylim(-1.1 - depth, 1.1)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.legend([f"{k} ({v:,.0f})" for k, v in s.items()], loc="center left",
              bbox_to_anchor=(1.0, .5), frameon=False, fontsize=8)
    fig.tight_layout()
    note = f"3D 观感饼图，共 {len(s)} 类，百分比标注在扇区内" + (
        f"（{merged} 类合并为「其他」）" if merged else "")
    return fig, note + "。"


# ---------------------------------------------------------------------------
# 极坐标家族
# ---------------------------------------------------------------------------
@_chart("polar_bar")
def _polar_bar(plt, df, p):
    """极坐标柱状图：角度＝分类，半径＝数值；``by`` 给两水平时并列双环。"""
    x = _need(p, "x", "极坐标柱状图")
    y = _need(p, "y", "极坐标柱状图")
    by = p.get("by")
    df = df.assign(_v=_num(df, y, "极坐标柱状图"))
    cats = list(dict.fromkeys(_label_col(df, x)))
    fig = plt.figure(figsize=(5.4, 5.2))
    ax = fig.add_subplot(projection="polar")
    theta = np.linspace(0, 2 * np.pi, len(cats), endpoint=False)
    if by:
        groups = list(dict.fromkeys(_label_col(df, by)))[:4]
        width = 2 * np.pi / len(cats) / (len(groups) + 1)
        for gi, g in enumerate(groups):
            sub = df[_label_col(df, by) == g].groupby(_label_col(df, x))["_v"].mean()
            vals = [float(sub.get(c, np.nan)) for c in cats]
            ax.bar(theta + (gi - (len(groups) - 1) / 2) * width, vals, width=width * 0.9,
                   color=_colors(len(groups))[gi], edgecolor="white", linewidth=.6,
                   label=g, alpha=.92)
        ax.legend(loc="upper right", bbox_to_anchor=(1.18, 1.1), frameon=False, fontsize=7.6)
    else:
        sub = df.groupby(_label_col(df, x))["_v"].mean()
        vals = [float(sub.get(c, np.nan)) for c in cats]
        ax.bar(theta, vals, width=2 * np.pi / len(cats) * 0.72, color=_colors(len(cats)),
               edgecolor="white", linewidth=.6, alpha=.92)
    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)
    ax.set_xticks(theta, cats, fontsize=7.8)
    ax.set_ylabel(y, fontsize=8, labelpad=16)
    ax.grid(color="#e9edf4", linewidth=.7)
    fig.tight_layout()
    note = f"径向为 {y} 的均值" + (f"，按 {by} 并列" if by else "") + f"，共 {len(cats)} 个角度类别"
    return fig, note + "。"


@_chart("polar_scatter")
def _polar_scatter(plt, df, p):
    """极坐标散点：半径＝数值；``x`` 为数值时按角度铺开，为分类时按类别分扇区。"""
    y = _need(p, "y", "极坐标散点图")
    x = p.get("x")
    by = p.get("by")
    df = df.assign(_r=_num(df, y, "极坐标散点图"))
    df = df[df["_r"].notna()]
    fig = plt.figure(figsize=(5.4, 5.2))
    ax = fig.add_subplot(projection="polar")
    numeric_x = bool(x) and pd.api.types.is_numeric_dtype(df[x]) and x != y
    if numeric_x:
        xs = pd.to_numeric(df[x], errors="coerce")
        lo, hi = float(xs.min()), float(xs.max())
        theta = 2 * np.pi * (xs - lo) / ((hi - lo) or 1)
        ax.set_xticks(np.linspace(0, 2 * np.pi, 8, endpoint=False),
                      [f"{lo + (hi - lo) * k / 8:.0f}" for k in range(8)], fontsize=7.4)
        ax.set_xlabel(x, fontsize=8)
    else:
        cats = list(dict.fromkeys(_label_col(df, x))) if x else ["全部"]
        theta = np.zeros(len(df))
        for i, c in enumerate(cats):
            m = (np.ones(len(df), bool) if not x else (_label_col(df, x) == c).to_numpy())
            n = int(m.sum())
            theta[m] = (2 * np.pi * i / len(cats)
                        + (np.arange(n) + 0.5) * (2 * np.pi / len(cats) / max(n, 1)))
        ax.set_xticks(np.linspace(0, 2 * np.pi, len(cats), endpoint=False), cats, fontsize=7.8)
    if by:
        groups = list(dict.fromkeys(_label_col(df, by)))[:6]
        for i, g in enumerate(groups):
            m = (_label_col(df, by) == g).to_numpy()
            ax.scatter(theta[m], df["_r"].to_numpy()[m], s=22, alpha=.75,
                       color=_colors(len(groups))[i], edgecolors="white", linewidths=.3, label=g)
        ax.legend(loc="upper right", bbox_to_anchor=(1.18, 1.12), frameon=False, fontsize=7.6)
    else:
        ax.scatter(theta, df["_r"], s=26, color=_colors(1)[0], alpha=.75,
                   edgecolors="white", linewidths=.3)
    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)
    ax.set_ylabel(y, fontsize=8, labelpad=16)
    ax.grid(color="#e9edf4", linewidth=.7)
    fig.tight_layout()
    note = f"n={len(df)}，半径＝{y}" + (f"，按 {by} 着色" if by else "")
    return fig, note + "。"


@_chart("polar_heatmap")
def _polar_heatmap(plt, df, p):
    """极坐标热力图：角度＝分类（组均值），半径方向＝多个指标（列内 z 标准化）。"""
    label = _need(p, "label", "极坐标热力图")
    cols = [c for c in (p.get("cols") or []) if c]
    if len(cols) < 2:
        raise ValueError("极坐标热力图至少需要 2 个数值列")
    require_columns(df, [label] + cols, "极坐标热力图")
    tmp = pd.DataFrame({label: _label_col(df, label)})
    for c in cols:
        tmp[c] = pd.to_numeric(df[c], errors="coerce")
    # 每个扇区是"一组"的均值剖面：逐样本画会变成 400 条花屏，读不出任何结论
    g = tmp.groupby(label, observed=True)[cols].mean().dropna(how="all")
    counts = tmp.groupby(label, observed=True).size()
    g = g.loc[counts.sort_values(ascending=False).index.intersection(g.index)]
    keep = list(g.index)[:24]
    g = g.loc[keep]
    z = (g - g.mean()) / g.std(ddof=0).replace(0, np.nan)
    z = z.fillna(0.0)
    fig, ax = plt.subplots(figsize=(5.8, 5.2))
    # 用笛卡尔坐标手绘扇环，而不是 polar 投影下的 Wedge/pcolormesh：
    # polar 投影把 x 当弧度，而 Wedge 的角度是度，混用会被转两圈，画成一朵"花瓣"。
    from matplotlib import colormaps
    from matplotlib import colors as mcolors

    norm = mcolors.Normalize(vmin=-2, vmax=2)
    cmap = colormaps["RdBu_r"]
    step = (1.0 - 0.30) / len(cols)
    n = len(keep)
    for i, k in enumerate(keep):
        t1 = 90.0 - 360.0 * (i + 1) / n
        t2 = 90.0 - 360.0 * i / n
        for j, c in enumerate(cols):
            r_in = 0.30 + j * step
            ax.add_patch(Polygon(_sector(t1, t2, r_in, r_in + step),
                                 closed=True, facecolor=cmap(norm(float(z.loc[k, c]))),
                                 edgecolor="white", linewidth=.7))
        mid = np.radians((t1 + t2) / 2)
        ax.text(1.10 * np.cos(mid), 1.10 * np.sin(mid),
                f"{k}\n(n={int(counts.get(k, 0))})", ha="center", va="center", fontsize=7.4)
    for j, c in enumerate(cols):
        ax.text(0.02, 0.30 + (j + .5) * step, c, fontsize=7.0, color="#33415c",
                bbox={"boxstyle": "round,pad=0.15", "fc": "white", "ec": "none", "alpha": .85})
    ax.add_patch(Circle((0, 0), 1.0, fill=False, edgecolor="#c9d4e6", linewidth=1.0))
    ax.set_xlim(-1.55, 1.55)
    ax.set_ylim(-1.42, 1.42)
    ax.set_aspect("equal")
    ax.axis("off")
    sm = ScalarMappable(norm=norm, cmap=cmap)
    cb = fig.colorbar(sm, ax=ax, shrink=.62, pad=.02)
    cb.set_label("列内 z 值（组均值）", fontsize=8)
    fig.tight_layout()
    note = (f"角度＝{label}（{len(keep)} 组，括号内为该组样本量），半径方向＝{len(cols)} 个指标；"
            "色块为该组均值在各列内做 z 标准化后的值")
    return fig, note + "。"


# ---------------------------------------------------------------------------
# 漏斗 / 金字塔
# ---------------------------------------------------------------------------
@_chart("funnel")
def _funnel(plt, df, p):
    """漏斗图：阶段按数值从上到下收缩，宽度正比于数值，配转化率。"""
    label = _need(p, "label", "漏斗图")
    s = _agg_table(df, [label], p.get("value"))
    s = s.sort_values(ascending=False)
    s, merged = _cut_top(s, p.get("top") or 8)
    vals = s.to_numpy(dtype=float)
    n = len(vals)
    fig, ax = plt.subplots(figsize=(5.8, max(3.2, .62 * n + 1.4)))
    top = vals.max()
    colors = _colors(n)
    for i, (k, v) in enumerate(s.items()):
        w = v / top
        w_next = (vals[i + 1] / top) if i + 1 < n else w * 0.82
        y0 = n - i - 1
        ax.add_patch(Polygon([[0, y0 + .36], [w, y0 + .36], [w_next, y0 - .36], [0, y0 - .36]],
                             closed=True, facecolor=colors[i], edgecolor="white", alpha=.94))
        rate = "" if i == 0 else f"（{v / vals[i - 1]:.0%}）"
        ax.text(max(w, w_next) + .04, y0, f"{v:,.0f}{rate}", va="center", fontsize=8.4,
                color="#33415c")
        ax.text(-.02, y0, str(k), va="center", ha="right", fontsize=8.4)
    # 左界原来给到 -0.55，而罗马数字标签最左只到 -0.14：那 0.4 的空白全落在左侧
    ax.set_xlim(-.22, 1.45)
    ax.set_ylim(-.7, n - .3)
    ax.axis("off")
    ax.set_title("漏斗图（括号内为相对上一阶段的转化率）", fontsize=10)
    fig.tight_layout()
    note = f"共 {n} 个阶段，宽度正比于数值；括号内为阶段间转化率" + (
        f"；{merged} 个小类合并为「其他」" if merged else "")
    return fig, note + "。"


@_chart("pyramid")
def _pyramid(plt, df, p):
    """金字塔图：两组的横向条形背靠背，常用于年龄/性别结构对比。"""
    label = _need(p, "label", "金字塔图")
    by = _need(p, "by", "金字塔图")
    s = _agg_table(df, [label, by], p.get("value")).unstack(fill_value=0)
    if s.shape[1] < 2:
        raise ValueError(f"{by} 只有 1 个水平，金字塔图需要 2 组对比")
    left_col, right_col = s.columns[0], s.columns[1]
    cats = list(s.index)[::-1]
    left = s.loc[cats, left_col].to_numpy(dtype=float)
    right = s.loc[cats, right_col].to_numpy(dtype=float)
    fig, ax = plt.subplots(figsize=(5.8, max(3.0, .5 * len(cats) + 1.4)))
    y = np.arange(len(cats))
    c0, c1 = _colors(2)
    ax.barh(y, -left, color=c0, edgecolor="white", linewidth=.6, label=str(left_col))
    ax.barh(y, right, color=c1, edgecolor="white", linewidth=.6, label=str(right_col))
    ax.set_yticks(y, cats, fontsize=8)
    ax.axvline(0, color="#9aa4b5", linewidth=.9)
    vmax = max(left.max(), right.max())
    ax.set_xlim(-vmax * 1.18, vmax * 1.18)
    ticks = np.linspace(-vmax, vmax, 5)
    ax.set_xticks(ticks, [f"{abs(t):.0f}" for t in ticks], fontsize=8)
    ax.set_xlabel(p.get("value") or "数值（左侧为镜像）", fontsize=9)
    # 原来放在右下角，正好盖住最下面几根条形；抬到轴外上方
    h, l = ax.get_legend_handles_labels()
    if h:
        ax.legend(h, l, frameon=False, fontsize=8, loc="lower left",
                  bbox_to_anchor=(0.0, 1.01), ncol=len(h), handlelength=1.2,
                  columnspacing=1.4, borderaxespad=0.0)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.grid(axis="x", color="#eef1f7", linewidth=.7)
    ax.set_axisbelow(True)
    fig.tight_layout()
    note = f"左＝{left_col}，右＝{right_col}，共 {len(cats)} 个类别"
    return fig, note + "。"


# ---------------------------------------------------------------------------
# 条形 / 柱状家族
# ---------------------------------------------------------------------------
@_chart("bar_percent")
def _bar_percent(plt, df, p):
    """百分比堆积条形图：每行归一到 100%，看构成比而不是绝对量。"""
    x = _need(p, "x", "百分比堆积条形图")
    by = _need(p, "by", "百分比堆积条形图")
    ct = pd.crosstab(_label_col(df, x), _label_col(df, by))
    if ct.empty:
        raise ValueError("交叉表为空，检查两个分类列")
    pct = ct.div(ct.sum(axis=1).replace(0, np.nan), axis=0) * 100
    pct = pct.loc[pct.sum(axis=1).sort_values(ascending=True).index]
    fig, ax = plt.subplots(figsize=(5.8, max(3.0, .46 * len(pct) + 1.5)))
    left = np.zeros(len(pct))
    colors = _colors(pct.shape[1])
    for j, col in enumerate(pct.columns):
        ax.barh(pct.index.astype(str), pct[col].to_numpy(), left=left, color=colors[j],
                edgecolor="white", linewidth=.8, label=str(col), height=.66)
        for i, v in enumerate(pct[col].to_numpy()):
            if v >= 8:
                ax.text(left[i] + v / 2, i, f"{v:.0f}", ha="center", va="center",
                        fontsize=7, color="white")
        left += pct[col].to_numpy()
    ax.set_xlabel("构成比（%）", fontsize=9)
    ax.set_xlim(0, 100)
    ax.legend(frameon=False, fontsize=8, ncol=min(4, pct.shape[1]),
              loc="lower center", bbox_to_anchor=(.5, 1.02))
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="x", color="#eef1f7", linewidth=.7)
    ax.set_axisbelow(True)
    fig.tight_layout()
    note = f"每行归一到 100%（共 {len(pct)} 行），堆叠项＝{by}（{pct.shape[1]} 项）"
    return fig, note + "。"


@_chart("bar_diverging")
def _bar_diverging(plt, df, p):
    """正负双向条形图：以 0（或总体均值）为轴，左右分列。"""
    label = _need(p, "label", "正负双向条形图")
    s = _agg_table(df, [label], p.get("value"), how="mean" if p.get("value") else "sum")
    s, merged = _cut_top(s, p.get("top") or 12)
    vals = s.to_numpy(dtype=float)
    centered = False
    if (vals >= 0).all() and vals.max() > 0:
        vals = vals - vals.mean()
        centered = True
    order = np.argsort(vals)
    vals = vals[order]
    names = np.asarray(s.index)[order]
    fig, ax = plt.subplots(figsize=(5.6, max(3.0, .40 * len(vals) + 1.4)))
    colors = ["#d6455d" if v >= 0 else "#3f7fbf" for v in vals]
    ax.barh(np.arange(len(vals)), vals, color=colors, edgecolor="white", height=.68)
    ax.axvline(0, color="#33415c", linewidth=.9)
    for i, v in enumerate(vals):
        ax.text(v + (abs(vals).max() * .02 if v >= 0 else -abs(vals).max() * .02), i,
                f"{v:+.2f}", va="center", ha="left" if v >= 0 else "right", fontsize=7.4)
    ax.set_yticks(np.arange(len(vals)), [str(n) for n in names], fontsize=8)
    ax.set_xlim(vals.min() - abs(vals).max() * .18, vals.max() + abs(vals).max() * .18)
    ax.set_xlabel("相对总体均值的偏差" if centered else (p.get("value") or "数值"), fontsize=9)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.grid(axis="x", color="#eef1f7", linewidth=.7)
    ax.set_axisbelow(True)
    fig.tight_layout()
    note = "以 0 为轴左右分列" if not centered else "原始值全为正，已减去总体均值后左右分列，轴为偏差"
    return fig, note + "。"


@_chart("bar_3d")
def _bar_3d(plt, df, p):
    """3D 柱状图：x × 第二分类的方阵柱，高度＝数值。"""
    x = _need(p, "x", "3D 柱状图")
    y = _need(p, "y", "3D 柱状图")
    by = _need(p, "by", "3D 柱状图")
    df = df.assign(_v=_num(df, y, "3D 柱状图"))
    xs = list(dict.fromkeys(_label_col(df, x)))
    ys = list(dict.fromkeys(_label_col(df, by)))[:8]
    grid = np.zeros((len(xs), len(ys)))
    for i, a in enumerate(xs):
        for j, b in enumerate(ys):
            sub = df[(_label_col(df, x) == a) & (_label_col(df, by) == b)]["_v"]
            grid[i, j] = float(sub.mean()) if len(sub) else np.nan
    fig = plt.figure(figsize=(6.2, 4.8))
    ax = fig.add_subplot(projection="3d")
    X, Y = np.meshgrid(np.arange(len(xs)), np.arange(len(ys)), indexing="ij")
    z = np.nan_to_num(grid)
    colors = np.empty(z.shape, dtype=object)
    base = _colors(len(ys))
    for j in range(len(ys)):
        colors[:, j] = base[j]
    ax.bar3d(X.ravel(), Y.ravel(), np.zeros(z.size), 0.62, 0.62, z.ravel(),
             color=colors.ravel(), shade=True, alpha=.95)
    ax.set_xticks(np.arange(len(xs)) + .3, xs, fontsize=7.6)
    ax.set_yticks(np.arange(len(ys)) + .3, ys, fontsize=7.6)
    ax.set_zlabel(y, fontsize=8)
    ax.view_init(elev=24, azim=-58)
    ax.grid(False)
    fig.tight_layout()
    note = f"x＝{x}（{len(xs)} 类），y＝{by}（{len(ys)} 类），高度＝{y} 的均值；空格表示该组合无样本"
    return fig, note + "。"


@_chart("bar_dot")
def _bar_dot(plt, df, p):
    """点图（Cleveland）：横轴上只有一个点 + 一条引导线，比条形更省墨。"""
    label = _need(p, "label", "点图")
    by = p.get("by")
    if by:
        tab = _agg_table(df, [label, by], p.get("value"), how="mean" if p.get("value") else "sum").unstack()
        cats = list(tab.index)
        fig, ax = plt.subplots(figsize=(5.6, max(3.0, .44 * len(cats) + 1.4)))
        for j, col in enumerate(tab.columns):
            vals = tab[col].to_numpy(dtype=float)
            ax.scatter(vals, np.arange(len(cats)), s=42, color=_colors(tab.shape[1])[j],
                       label=str(col), zorder=3, edgecolors="white", linewidths=.8)
            for i, v in enumerate(vals):
                if np.isfinite(v):
                    ax.plot([0, v], [i, i], color=_colors(tab.shape[1])[j], alpha=.35, linewidth=1.1)
        ax.legend(frameon=False, fontsize=8)
    else:
        s = _agg_table(df, [label], p.get("value"), how="mean" if p.get("value") else "sum")
        s = s.sort_values(ascending=True)
        cats = list(s.index)
        fig, ax = plt.subplots(figsize=(5.6, max(2.8, .40 * len(cats) + 1.2)))
        for i, v in enumerate(s.to_numpy(dtype=float)):
            ax.plot([0, v], [i, i], color="#c9d4e6", linewidth=1.4, zorder=1)
        ax.scatter(s.to_numpy(dtype=float), np.arange(len(cats)), s=46, color=_colors(1)[0],
                   zorder=3, edgecolors="white", linewidths=.8)
    ax.set_yticks(np.arange(len(cats)), [str(c) for c in cats], fontsize=8)
    ax.set_xlabel(p.get("value") or "数值", fontsize=9)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.grid(axis="x", color="#eef1f7", linewidth=.7)
    ax.set_axisbelow(True)
    fig.tight_layout()
    note = f"共 {len(cats)} 个类别，引导线从 0 引出" + (f"，按 {by} 并列" if by else "")
    return fig, note + "。"


# ---------------------------------------------------------------------------
# 面积 / 折线家族
# ---------------------------------------------------------------------------
def _wide(df: pd.DataFrame, x: str, cols: list[str], ctx: str):
    require_columns(df, [x] + cols, ctx)
    xs = pd.to_numeric(df[x], errors="coerce")
    mat = df[cols].apply(pd.to_numeric, errors="coerce")
    out = pd.concat([xs.rename("_x"), mat], axis=1).dropna(subset=["_x"]).sort_values("_x")
    if out.empty:
        raise ValueError(f"{ctx}：{x} 列没有可用数值（面积/折线类图需要数值型 X 轴）")
    return out


@_chart("area_percent")
def _area_percent(plt, df, p):
    """百分比堆积面积图：每个 x 位置归一到 100%，看构成随时间的变化。"""
    x = _need(p, "x", "百分比堆积面积图")
    cols = [c for c in (p.get("cols") or []) if c]
    if not cols:
        raise ValueError("请至少选择一个数值列")
    w = _wide(df, x, cols, "百分比堆积面积图")
    share = w[cols].div(w[cols].sum(axis=1).replace(0, np.nan), axis=0) * 100
    share = share.fillna(0)
    fig, ax = plt.subplots(figsize=(6.0, 3.8))
    ax.stackplot(w["_x"], *[share[c].to_numpy() for c in cols], labels=cols,
                 colors=_colors(len(cols)), alpha=.9, edgecolor="white", linewidth=.5)
    ax.set_ylim(0, 100)
    ax.set_xlabel(x, fontsize=9)
    ax.set_ylabel("构成比（%）", fontsize=9)
    ax.set_xlim(float(w["_x"].min()), float(w["_x"].max()))
    ax.legend(frameon=False, fontsize=8, ncol=min(4, len(cols)), loc="lower center",
              bbox_to_anchor=(.5, 1.02))
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return fig, f"{len(cols)} 个指标在每个 {x} 位置归一到 100%，n={len(w)}。"


@_chart("streamgraph")
def _streamgraph(plt, df, p):
    """河流图（主题河流）：堆叠面积的居中版本，看各成分此消彼长。"""
    x = _need(p, "x", "河流图")
    cols = [c for c in (p.get("cols") or []) if c]
    if len(cols) < 2:
        raise ValueError("河流图至少需要 2 个数值列")
    w = _wide(df, x, cols, "河流图")
    vals = w[cols].to_numpy(dtype=float)
    # 以每个 x 的堆叠中心为基线，形成上下起伏的"河流"
    cum = np.cumsum(vals, axis=1)
    center = cum[:, -1] / 2
    baseline = center[:, None] - cum + vals / 2
    fig, ax = plt.subplots(figsize=(6.2, 3.8))
    colors = _colors(len(cols))
    for j, c in enumerate(cols):
        low = baseline[:, j] - vals[:, j] / 2
        up = baseline[:, j] + vals[:, j] / 2
        ax.fill_between(w["_x"], low, up, color=colors[j], alpha=.85, label=c, linewidth=0)
    ax.set_xlabel(x, fontsize=9)
    ax.set_ylabel("数值（居中堆叠）", fontsize=9)
    ax.set_xlim(float(w["_x"].min()), float(w["_x"].max()))
    ax.legend(frameon=False, fontsize=8, ncol=min(4, len(cols)), loc="lower center",
              bbox_to_anchor=(.5, 1.02))
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.set_yticks([])
    fig.tight_layout()
    return fig, f"{len(cols)} 个指标的居中堆叠河流图，n={len(w)}；纵轴为相对高度，读构成变化而非绝对量。"


@_chart("step")
def _step(plt, df, p):
    """阶梯图：值在区间内保持，到下一个 x 才跳变，适合剂量/分期这类阶梯式暴露。"""
    x = _need(p, "x", "阶梯图")
    cols = [c for c in (p.get("cols") or []) if c]
    if not cols and p.get("y"):
        cols = [str(p["y"])]
    if not cols:
        raise ValueError("请选择至少一个数值列")
    w = _wide(df, x, cols, "阶梯图")
    fig, ax = plt.subplots(figsize=(5.8, 3.6))
    for j, c in enumerate(cols):
        ax.step(w["_x"], w[c], where="post", color=_colors(len(cols))[j], linewidth=1.8,
                label=c, marker="o", markersize=3.4)
    ax.set_xlabel(x, fontsize=9)
    ax.set_ylabel(cols[0] if len(cols) == 1 else "数值", fontsize=9)
    if len(cols) > 1:
        ax.legend(frameon=False, fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#eef1f7", linewidth=.7)
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig, f"{len(cols)} 条阶梯线（where=post），n={len(w)}。"


@_chart("slope")
def _slope(plt, df, p):
    """坡道图：两个时点（或两组）之间每个类别一条连线，看谁升谁降。"""
    label = _need(p, "label", "坡道图")
    by = _need(p, "by", "坡道图")
    val = _need(p, "value", "坡道图")
    tab = _agg_table(df, [label, by], val, how="mean").unstack()
    if tab.shape[1] != 2:
        lo = list(tab.columns)[:2]
        tab = tab[lo]
    left_col, right_col = tab.columns[0], tab.columns[1]
    tab = tab.dropna()
    fig, ax = plt.subplots(figsize=(5.4, 4.2))
    colors = _colors(len(tab))
    for i, (k, row) in enumerate(tab.iterrows()):
        a, b = float(row[left_col]), float(row[right_col])
        c = colors[i]
        ax.plot([0, 1], [a, b], color=c, linewidth=1.8, alpha=.9, marker="o", markersize=5)
        ax.text(-.03, a, str(k), ha="right", va="center", fontsize=7.8, color=c)
        ax.text(1.03, b, f"{b:.2f}", ha="left", va="center", fontsize=7.8, color=c)
    ax.set_xlim(-.42, 1.30)
    ax.set_xticks([0, 1], [str(left_col), str(right_col)], fontsize=9)
    ax.set_ylabel(f"{val}（均值）", fontsize=9)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#eef1f7", linewidth=.7)
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig, f"{len(tab)} 条坡道线，左＝{left_col}，右＝{right_col}；端点标注为右侧数值。"


@_chart("dumbbell")
def _dumbbell(plt, df, p):
    """哑铃图：同一行的两个数值用一条线连起来，看两组差距。"""
    label = _need(p, "label", "哑铃图")
    a_col = _need(p, "x", "哑铃图")
    b_col = _need(p, "y", "哑铃图")
    tab = df.assign(_a=_num(df, a_col, "哑铃图"), _b=_num(df, b_col, "哑铃图"))
    g = tab.groupby(_label_col(df, label))[["_a", "_b"]].mean().dropna()
    g = g.sort_values("_a")
    fig, ax = plt.subplots(figsize=(5.6, max(2.8, .44 * len(g) + 1.3)))
    c0, c1 = _colors(2)
    for i, (k, row) in enumerate(g.iterrows()):
        ax.plot([row["_a"], row["_b"]], [i, i], color="#c9d4e6", linewidth=2.6, zorder=1)
    ax.scatter(g["_a"], np.arange(len(g)), s=52, color=c0, label=a_col, zorder=3,
               edgecolors="white", linewidths=.8)
    ax.scatter(g["_b"], np.arange(len(g)), s=52, color=c1, label=b_col, zorder=3,
               edgecolors="white", linewidths=.8)
    ax.set_yticks(np.arange(len(g)), [str(k) for k in g.index], fontsize=8)
    ax.set_xlabel("数值（均值）", fontsize=9)
    ax.legend(frameon=False, fontsize=8)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.grid(axis="x", color="#eef1f7", linewidth=.7)
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig, f"{len(g)} 行，每行连接 {a_col} 与 {b_col} 的均值。"


# ---------------------------------------------------------------------------
# 散点家族
# ---------------------------------------------------------------------------
@_chart("scatter_3d")
def _scatter_3d(plt, df, p):
    """3D 散点：三个连续变量一张图，颜色/大小可再加两维。"""
    x = _need(p, "x", "3D 散点图")
    y = _need(p, "y", "3D 散点图")
    z_col = _need(p, "size", "3D 散点图")
    by = p.get("by")
    d = df.assign(_x=_num(df, x, "3D 散点图"), _y=_num(df, y, "3D 散点图"),
                  _z=_num(df, z_col, "3D 散点图")).dropna(subset=["_x", "_y", "_z"])
    fig = plt.figure(figsize=(6.0, 4.8))
    ax = fig.add_subplot(projection="3d")
    if by:
        groups = list(dict.fromkeys(_label_col(d, by)))[:6]
        for i, g in enumerate(groups):
            m = (_label_col(d, by) == g).to_numpy()
            ax.scatter(d["_x"][m], d["_y"][m], d["_z"][m], s=26, alpha=.8,
                       color=_colors(len(groups))[i], label=g, edgecolors="white", linewidths=.3)
        ax.legend(frameon=False, fontsize=7.6, loc="upper left")
    else:
        ax.scatter(d["_x"], d["_y"], d["_z"], s=28, alpha=.8, color=_colors(1)[0],
                   edgecolors="white", linewidths=.3)
    ax.set_xlabel(x, fontsize=8)
    ax.set_ylabel(y, fontsize=8)
    ax.set_zlabel(z_col, fontsize=8)
    ax.view_init(elev=22, azim=-60)
    ax.grid(False)
    fig.tight_layout()
    return fig, f"n={len(d)}，三轴为 {x} / {y} / {z_col}" + (f"，按 {by} 着色" if by else "") + "。"


@_chart("hexbin")
def _hexbin(plt, df, p):
    """六边形分箱图：点太密时用颜色表示密度，避免散点糊成一片。"""
    x = _need(p, "x", "六边形分箱图")
    y = _need(p, "y", "六边形分箱图")
    d = df.assign(_x=_num(df, x, "六边形分箱图"), _y=_num(df, y, "六边形分箱图")).dropna(
        subset=["_x", "_y"])
    fig, ax = plt.subplots(figsize=(5.6, 4.2))
    hb = ax.hexbin(d["_x"], d["_y"], gridsize=max(8, int(p.get("bins") or 24)), cmap="viridis",
                   mincnt=1, linewidths=.2, edgecolors="white")
    cb = fig.colorbar(hb, ax=ax, shrink=.85, pad=.02)
    cb.set_label("样本数", fontsize=8)
    ax.set_xlabel(x, fontsize=9)
    ax.set_ylabel(y, fontsize=9)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return fig, f"n={len(d)}，颜色＝该六边形内样本数（gridsize={max(8, int(p.get('bins') or 24))}）。"


@_chart("scatter_jitter")
def _scatter_jitter(plt, df, p):
    """抖动散点图：分类 X 上的每个个体都画出来，附组均值横线。"""
    x = _need(p, "x", "抖动散点图")
    y = _need(p, "y", "抖动散点图")
    d = df.assign(_v=_num(df, y, "抖动散点图"))
    d = d[d["_v"].notna()]
    cats = list(dict.fromkeys(_label_col(d, x)))
    rng = np.random.default_rng(20260101)
    fig, ax = plt.subplots(figsize=(max(4.4, .62 * len(cats) + 2.0), 3.8))
    colors = _colors(len(cats))
    for i, c in enumerate(cats):
        v = d[_label_col(d, x) == c]["_v"].to_numpy()
        ax.scatter(i + rng.normal(0, .075, len(v)), v, s=18, alpha=.68, color=colors[i],
                   edgecolors="white", linewidths=.3)
        ax.hlines(float(np.mean(v)), i - .28, i + .28, color="#33415c", linewidth=2.0)
        ax.text(i + .30, float(np.mean(v)), f"{np.mean(v):.2f}", va="center", fontsize=7.4,
                color="#33415c")
    ax.set_xticks(np.arange(len(cats)), cats, fontsize=8)
    ax.set_ylabel(y, fontsize=9)
    ax.legend(handles=[ax.scatter([], [], s=18, color="#5b6472", alpha=.7)],
              labels=[f"个体（n={len(d)}）"], frameon=False, fontsize=7.6, loc="upper right")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#eef1f7", linewidth=.7)
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig, f"每个点为一个样本，横线＝组均值；n={len(d)}，{len(cats)} 组。"


@_chart("beeswarm")
def _beeswarm(plt, df, p):
    """蜂群图：点按数值避让排布，既不重叠又能看出分布形状。"""
    x = _need(p, "x", "蜂群图")
    y = _need(p, "y", "蜂群图")
    d = df.assign(_v=_num(df, y, "蜂群图"))
    d = d[d["_v"].notna()]
    cats = list(dict.fromkeys(_label_col(d, x)))
    fig, ax = plt.subplots(figsize=(max(4.4, .66 * len(cats) + 2.0), 3.8))
    for i, c in enumerate(cats):
        v = d[_label_col(d, x) == c]["_v"].to_numpy()
        v.sort()
        # 按数值分箱，箱内左右交替偏移 —— 简化版蜂群布局，效果接近且没有算法依赖
        step = (v.max() - v.min()) / 26 if v.max() > v.min() else 1.0
        width = min(0.055, 0.9 / max(len(v), 8))
        counters: dict[int, int] = {}
        offsets = []
        for val in v:
            b = int((val - v.min()) / step) if step else 0
            k = counters.get(b, 0)
            counters[b] = k + 1
            offsets.append(((k % 2) * 2 - 1) * ((k + 1) // 2) * width)
        ax.scatter(np.asarray(offsets) + i, v, s=16, alpha=.75, color=_colors(len(cats))[i],
                   edgecolors="white", linewidths=.25)
        ax.hlines(float(np.median(v)), i - .34, i + .34, color="#33415c", linewidth=1.8,
                  linestyle="--")
    ax.set_xticks(np.arange(len(cats)), cats, fontsize=8)
    ax.set_ylabel(y, fontsize=9)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#eef1f7", linewidth=.7)
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig, f"点按数值避让排布，虚横线＝组中位数；n={len(d)}，{len(cats)} 组。"


@_chart("ridgeline")
def _ridgeline(plt, df, p):
    """山脊图：多组密度曲线沿纵向错位排列，组间分布差异一眼可见。"""
    y = _need(p, "y", "山脊图")
    by = _need(p, "by", "山脊图")
    d = df.assign(_v=_num(df, y, "山脊图"))
    d = d[d["_v"].notna()]
    # 层序原来用"首次出现顺序"，数据行一打乱就变成 I/II/IV/III 这种乱序，
    # 读者看不出峰位在往哪个方向移动。改按各组中位数降序（右偏数据用中位数
    # 比均值稳），画出来就是自下而上单调移动的阶梯。
    groups = list(dict.fromkeys(_label_col(d, by)))
    med = {}
    for g in groups:
        v = d[_label_col(d, by) == g]["_v"].to_numpy()
        med[g] = float(np.median(v)) if len(v) else 0.0
    groups = sorted(groups, key=lambda g: med[g], reverse=True)[:8]
    fig, ax = plt.subplots(figsize=(4.4, max(3.2, .56 * len(groups) + 1.4)))
    grid = np.linspace(float(d["_v"].min()), float(d["_v"].max()), 240)
    step = 1.0 / max(len(groups), 1)
    colors = _colors(len(groups))
    for i, g in enumerate(groups[::-1]):
        v = d[_label_col(d, by) == g]["_v"].to_numpy()
        dens = _kde(v, grid)
        dens = dens / (dens.max() or 1) * step * 1.5
        ax.fill_between(grid, i * step, i * step + dens, color=colors[i], alpha=.72, linewidth=0)
        ax.plot(grid, i * step + dens, color=_shade(colors[i], .6), linewidth=1.0)
        ax.text(float(grid.min()), i * step + step * .18, f"{g} (n={len(v)})", fontsize=7.6,
                color="#33415c")
    ax.set_xlabel(y, fontsize=9)
    ax.set_yticks([])
    ax.set_xlim(float(grid.min()), float(grid.max()))
    ax.spines[["top", "right", "left"]].set_visible(False)
    fig.tight_layout()
    return fig, f"{len(groups)} 组密度曲线按中位数降序排列，横轴为 {y}；每层高度已各自归一。"


@_chart("box_jitter")
def _box_jitter(plt, df, p):
    """箱线 + 原始点：统计摘要与个体分布同时给，小样本图的首选。"""
    y = _need(p, "y", "箱线散点图")
    by = _need(p, "by", "箱线散点图")
    d = df.assign(_v=_num(df, y, "箱线散点图"))
    d = d[d["_v"].notna()]
    cats = list(dict.fromkeys(_label_col(d, by)))
    fig, ax = plt.subplots(figsize=(max(4.4, .64 * len(cats) + 2.0), 3.8))
    groups = [d[_label_col(d, by) == c]["_v"].to_numpy() for c in cats]
    bp = ax.boxplot(groups, patch_artist=True, widths=.5, showfliers=False,
                    medianprops={"color": "#33415c", "linewidth": 1.6})
    colors = _colors(len(cats))
    for i, patch in enumerate(bp["boxes"]):
        patch.set_facecolor(colors[i])
        patch.set_alpha(.28)
        patch.set_edgecolor(_shade(colors[i], .75))
    rng = np.random.default_rng(20260101)
    for i, v in enumerate(groups):
        ax.scatter(i + 1 + rng.normal(0, .06, len(v)), v, s=15, alpha=.7, color=colors[i],
                   edgecolors="white", linewidths=.25, zorder=3)
    ax.set_xticks(np.arange(1, len(cats) + 1), cats, fontsize=8)
    ax.set_ylabel(y, fontsize=9)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#eef1f7", linewidth=.7)
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig, f"箱体＝四分位（不画离群点，所有个体均已绘出）；n={len(d)}，{len(cats)} 组。"


@_chart("bubble_pack")
def _bubble_pack(plt, df, p):
    """包泡图：面积正比于数值的圆堆叠，类别多时比饼图更省空间。"""
    label = _need(p, "label", "包泡图")
    s = _agg_table(df, [label], p.get("value")).sort_values(ascending=False)
    s, merged = _cut_top(s, p.get("top") or 10)
    radii = np.sqrt(s.to_numpy(dtype=float) / s.sum())
    placed = _pack_circles(radii)
    fig, ax = plt.subplots(figsize=(5.6, 5.0))
    colors = _colors(len(s))
    handles = []
    for (cx, cy, r), (k, v), c in zip(placed, s.items(), colors):
        ax.add_patch(Circle((cx, cy), r, facecolor=c, edgecolor="white", linewidth=1.6, alpha=.92))
        handles.append(Line2D([], [], marker="o", linestyle="", markersize=9,
                              markerfacecolor=c, markeredgecolor="white"))
        if r > 0.075:
            ax.text(cx, cy, str(k), ha="center", va="center", fontsize=7.4 if r < .13 else 8.8,
                    color="white", fontweight="bold")
    ax.set_xlim(-1.12, 1.12)
    ax.set_ylim(-1.12, 1.12)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.legend(handles, [f"{k}（{v:,.0f}）" for k, v in s.items()], loc="center left",
              bbox_to_anchor=(1.0, .5), frameon=False, fontsize=7.8,
              labelspacing=.9, handlelength=1.2)
    ax.set_title(f"{label} 构成（面积正比于数值）", fontsize=10)
    fig.tight_layout()
    note = f"共 {len(s)} 个气泡，面积正比于数值" + (f"（{merged} 类合并）" if merged else "")
    return fig, note + "。"


def _pack_circles(radii: np.ndarray) -> list[tuple[float, float, float]]:
    """贪心螺旋放置：互不重叠，最后整体缩放到单位圆内；返回 (x, y, r) 列表。"""
    order = np.argsort(-radii)
    out: list[tuple[float, float, float] | None] = [None] * len(radii)
    out[int(order[0])] = (0.0, 0.0, float(radii[order[0]]))
    for idx in order[1:]:
        r = float(radii[idx])
        best = None
        for k in range(1, 6000):
            ang = k * 0.33
            rad = 0.0035 * k  # 线性外扩：间距足够时才可能放得下大圆
            x, y = rad * np.cos(ang), rad * np.sin(ang)
            if all((x - px) ** 2 + (y - py) ** 2 >= (r + pr + 0.004) ** 2
                   for px, py, pr in (o for o in out if o)):
                best = (x, y, r)
                break
        out[int(idx)] = best or (0.0, 0.0, r)
    packed = [o or (0.0, 0.0, 0.0) for o in out]
    xs = [x - r for x, _y, r in packed] + [x + r for x, _y, r in packed]
    ys = [y - r for _x, y, r in packed] + [y + r for _x, y, r in packed]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    reach = max(max(xs) - min(xs), max(ys) - min(ys)) / 2 or 1.0
    scale = 1.0 / reach
    return [((x - cx) * scale, (y - cy) * scale, r * scale) for x, y, r in packed]


@_chart("pairplot")
def _pairplot(plt, df, p):
    """散点矩阵：多个指标两两散点，对角线放密度，快速筛查共线与混杂。"""
    cols = [c for c in (p.get("cols") or []) if c]
    if len(cols) < 2:
        raise ValueError("散点矩阵至少需要 2 个数值列")
    cols = cols[:6]
    require_columns(df, cols, "散点矩阵")
    mat = df[cols].apply(pd.to_numeric, errors="coerce").dropna()
    k = len(cols)
    fig, axes = plt.subplots(k, k, figsize=(1.85 * k + .6, 1.75 * k + .5), squeeze=False)
    colors = _colors(k)
    for i in range(k):
        for j in range(k):
            ax = axes[i][j]
            if i == j:
                grid = np.linspace(mat[cols[i]].min(), mat[cols[i]].max(), 120)
                ax.fill_between(grid, _kde(mat[cols[i]].to_numpy(), grid), color=colors[i], alpha=.55)
                ax.set_yticks([])
            elif i > j:
                ax.scatter(mat[cols[j]], mat[cols[i]], s=7, alpha=.55, color="#5b6472",
                           edgecolors="none")
            else:
                ax.axis("off")
            if i == k - 1:
                ax.set_xlabel(cols[j], fontsize=7.6)
            else:
                ax.set_xticklabels([])
            if j == 0 and i != j:
                ax.set_ylabel(cols[i], fontsize=7.6)
            elif i != j:
                ax.set_yticklabels([])
            ax.tick_params(labelsize=6.4)
            ax.grid(color="#f0f2f7", linewidth=.5)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
    fig.suptitle(f"散点矩阵（下三角，n={len(mat)}）", fontsize=10)
    fig.tight_layout()
    return fig, f"{k} 个指标的两两散点矩阵，对角线为密度曲线；完整样本 n={len(mat)}。"


# ---------------------------------------------------------------------------
# 统一入口
# ---------------------------------------------------------------------------
def gallery(
    data: pd.DataFrame,
    kind: str = "sunburst",
    x: str | None = None,
    y: str | None = None,
    by: str | None = None,
    cols: list[str] | None = None,
    label: str | None = None,
    value: str | None = None,
    size: str | None = None,
    top: int = 12,
    bins: int = 24,
    title: str = "",
    fmt: str = "png",
):
    """基础分析图库统一入口：``kind`` 决定画哪种图，其余为列映射。

    参数刻意做得"宽"（x/y/by/cols/label/value/size 都接受），因为一张图只用得上
    其中两三个；具体用哪几个写在 :data:`KIND_NAMES` 对应的图库条目里，
    前端只渲染那几个字段。
    """
    kind = (kind or "").strip().lower()
    handler = _HANDLERS.get(kind)
    if handler is None:
        raise ValueError(f"未知图形类型：{kind!r}；可选 {', '.join(KINDS)}")
    if data is None or len(data) == 0:
        raise ValueError("数据为空，先上传 CSV/Excel 或选择示例数据")
    p = {"x": x, "y": y, "by": by, "cols": cols or [], "label": label,
         "value": value, "size": size, "top": top, "bins": bins}
    plt = _plt()
    fig, note = handler(plt, data.copy(), p)
    if title:
        fig.suptitle(title, fontsize=11)
    return _finish(fig, kind, note, key=f"gallery.{kind}", n=int(len(data)))
