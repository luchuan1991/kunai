"""圆环图与极坐标柱图族 —— 降序玫瑰 / 标准玫瑰 / 堆叠玫瑰 / 桥式半圆玫瑰 / 半环饼图。

四型的区别在「哪个通道编码数值」，混用会出错，所以拆成三个入口：

============  ==============  ==========================  ==========================
入口          径向映射          角度                         用途
============  ==============  ==========================  ==========================
``make_rose_chart`` ``√值``   等角，降序或保序                单序列比大小 / 看构成
``make_stacked_rose`` ``线性``  等角，多序列堆叠                分量 + 总量同时看
``make_bridge_rose`` ``线性``  半圆 180°，等角或按值分配        趋势（增减）
============  ==============  ==========================  ==========================

为什么单序列用 √ 而堆叠用线性：单序列极坐标柱的扇区面积 ∝ 半径²，只有 r ∝ √值 才能让
面积真的正比于数值；堆叠图若也开 √，中间分段的厚度会变成 √累计 的差，不再等于它自己的
数值，堆叠结构失去可加性。两者不可统一。

所有函数都只往调用方给的 Axes 上画，数据坐标是以原点为心的单位圆，配合
``finalize_figure`` 导出。示例见 ``references/rose-charts.md``。
"""

from __future__ import annotations

import colorsys
from collections.abc import Sequence
from typing import Any

import numpy as np
from matplotlib import colormaps
from matplotlib.axes import Axes
from matplotlib.patches import Circle, Ellipse, Patch, Polygon, Rectangle, Wedge
from matplotlib.transforms import Affine2D

ROSE_CATEGORICAL: tuple[str, ...] = (
    "#4E79A7", "#F28E2B", "#59A14F", "#E15759", "#76B7B2",
    "#B07AA1", "#9C755F", "#BAB0AC", "#EDC948", "#8CD17D",
)
#: 桥式玫瑰图（半圆）默认配色，取自常见 BI 卡片的珊瑚/天蓝/青绿/石板蓝/蜜桃
ROSE_BRIDGE: tuple[str, ...] = ("#EC705D", "#71CADE", "#2FB4A0", "#6377A1", "#F5B09A")
#: 3D 甜甜圈默认配色：低饱和，避免三维挤出把高饱和色放大到刺眼
ROSE_DONUT3D: tuple[str, ...] = (
    "#E8674F", "#5BB7D4", "#2E9E8F", "#8E9BD6", "#4A5A7A", "#8C6F63",
)

_ROSE_DOC_TAIL = """
Returns:
    传入的 ``Axes``，便于链式追加参考线或图例。
"""


# --------------------------------------------------------------------------- #
# 内部工具
# --------------------------------------------------------------------------- #
def _as_series(labels: Sequence[str], values: Any) -> tuple[list[str], np.ndarray]:
    """校验标签与数值：等长、非空、有限、非负、不全为零。"""
    vals = np.asarray(values, dtype=float).ravel()
    names = [str(item) for item in labels]
    if vals.size == 0:
        raise ValueError("values 不能为空")
    if len(names) != vals.size:
        raise ValueError(f"labels 有 {len(names)} 项，values 有 {vals.size} 项，长度必须一致")
    if not np.all(np.isfinite(vals)):
        raise ValueError("values 含 NaN/inf，请先清洗数据")
    if np.any(vals < 0):
        raise ValueError("玫瑰图的半径不接受负值，请把负值改为 0 或换用发散型图表")
    if vals.max() <= 0:
        raise ValueError("values 全为 0，无法确定半径上限")
    return names, vals


def _soften(color: Any, saturation: float = 0.78) -> str:
    """压低饱和度，让彩虹色在印刷与投影下都不刺眼。"""
    r, g, b = color[:3]
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    r, g, b = colorsys.hsv_to_rgb(h, min(s, saturation), min(v * 0.99, 1.0))
    return f"#{int(r * 255):02X}{int(g * 255):02X}{int(b * 255):02X}"


def _rank_ramp(n: int, cmap: str = "turbo", saturation: float = 0.78) -> list[str]:
    """按秩取色：秩最高（数值最大）取暖端，保证颜色也能读出大小。"""
    mapper = colormaps[cmap]
    if n == 1:
        return [_soften(mapper(0.93), saturation)]
    return [_soften(mapper(0.93 - 0.87 * i / (n - 1)), saturation) for i in range(n)]


def _resolve_colors(n: int, colors: Sequence[str] | None, sort: bool,
                    cmap: str, saturation: float) -> list[str]:
    if colors is not None:
        picked = [str(c) for c in colors]
        if len(picked) < n:
            raise ValueError(f"colors 只有 {len(picked)} 项，少于类别数 {n}")
        return picked[:n]
    if sort:
        return _rank_ramp(n, cmap, saturation)
    return [ROSE_CATEGORICAL[i % len(ROSE_CATEGORICAL)] for i in range(n)]


def _points_per_unit(ax: Axes) -> float:
    """当前 Axes 上 1 个数据单位折合多少 pt，用于把字号换算成弧长占位。"""
    fig = ax.figure
    fig.canvas.draw()
    box = ax.get_window_extent()
    span = ax.get_xlim()[1] - ax.get_xlim()[0]
    return box.width / span / fig.dpi * 72.0


def _text_extent(text: str, fontsize: float) -> tuple[float, float]:
    """估算单行文本的宽高（pt）：汉字按 1.0 em，数字/字母/标点按 0.55 em。"""
    width = sum(1.0 if ord(ch) > 0x2E80 else 0.55 for ch in text)
    return width * fontsize, fontsize * 1.18


def _relax_angles(target: np.ndarray, need_arc: np.ndarray, radius: float,
                  iters: int = 900, pull: float = 0.02) -> np.ndarray:
    """沿圆周推开相邻标签，避免小扇区标签堆叠。

    ``need_arc`` 是每个标签在弧向上需要的最小占位（数据单位），``pull`` 是每轮回拉到原位
    的力度，保证标签不会飘离自己的扇区太远。
    """
    ang = target.copy()
    for _ in range(iters):
        moved = ang.copy()
        for i in range(len(ang)):
            j = (i + 1) % len(ang)
            sep = (moved[j] - moved[i]) % (2 * np.pi)
            need = (need_arc[i] + need_arc[j]) / 2 / radius
            if sep < need:
                push = (need - sep) / 2
                moved[i] -= push
                moved[j] += push
        ang = moved + pull * (target - moved)
    return ang


def _draw_wedge(ax: Axes, r_out: float, r_in: float, theta_mid: float, sweep: float,
                color: str, edge: float = 0.0) -> None:
    ax.add_patch(
        Wedge((0, 0), r_out, theta_mid - sweep / 2, theta_mid + sweep / 2,
              width=r_out - r_in, facecolor=color,
              edgecolor="white" if edge else "none", linewidth=edge, zorder=3)
    )


def _finish_axes(ax: Axes, limit: float, aspect_ylim: tuple[float, float] | None = None) -> Axes:
    """关掉坐标轴、锁定等比例，并把可视范围收到内容附近。"""
    ax.set_aspect("equal")
    ax.axis("off")
    if aspect_ylim is None:
        ax.set_xlim(-limit, limit)
        ax.set_ylim(-limit, limit)
    else:
        ax.set_xlim(-limit, limit)
        ax.set_ylim(*aspect_ylim)
    return ax


# --------------------------------------------------------------------------- #
# 单序列玫瑰：降序（彩虹）与保序（标准）
# --------------------------------------------------------------------------- #
def make_rose_chart(
    ax: Axes,
    labels: Sequence[str],
    values: Any,
    *,
    sort: bool = True,
    radial: str = "sqrt",
    colors: Sequence[str] | None = None,
    cmap: str = "turbo",
    saturation: float = 0.78,
    inner: float = 0.12,
    gap_deg: float = 1.6,
    start_deg: float = 90.0,
    label_layout: str = "auto",
    ring: float | None = None,
    label_fmt: str = "{:.1f}",
    fontsize: float = 8.6,
    dotted_ring: bool = True,
    limit: float | None = None,
) -> Axes:
    """单序列极坐标柱图（玫瑰图），降序即「彩虹玫瑰图」，保序即「标准玫瑰图」。

    Args:
        ax: 目标 Axes。
        labels: 类别名，长度与 ``values`` 一致。
        values: 数值，非负、不全为零。
        sort: True 按数值降序重排（从 12 点顺时针递减）；False 保持传入顺序。
        radial: ``"sqrt"``（默认，扇区面积正比于数值）或 ``"linear"``。
        colors: 逐扇区颜色；为 None 时按 ``sort`` 自动选（降序走彩虹渐变，保序走定性板）。
        cmap: 降序渐变所用 colormap。
        saturation: 虹色压饱和比例，1.0 表示不压。
        inner: 内圈半径占比（空心）。0 表示实心。
        gap_deg: 扇区间白隙角度。
        start_deg: 第一个扇区的中心角，90 为 12 点方向。
        label_layout: ``"radial"``（径向两行外引，自动避让）、``"ring"``（环外单行）或
            ``"auto"``（降序用 radial，保序用 ring）。
        ring: 标签环半径；None 时按布局自动取值。
        label_fmt: 数值格式。
        fontsize: 标签字号（pt）。
        dotted_ring: 是否画最外圈的浅灰虚线刻度环。
        limit: 坐标范围；None 时按标签布局自动留白。

    Returns:
        传入的 ``Axes``。
    """
    names, vals = _as_series(labels, values)
    if radial not in {"sqrt", "linear"}:
        raise ValueError(f"radial 只能是 'sqrt' 或 'linear'，收到 {radial!r}")

    order = np.argsort(-vals, kind="stable") if sort else np.arange(vals.size)
    names = [names[i] for i in order]
    vals = vals[order]
    n = vals.size
    step = 360.0 / n
    norm = np.sqrt(vals / vals.max()) if radial == "sqrt" else vals / vals.max()
    outers = inner + norm * (1.0 - inner)

    layout = ("radial" if sort else "ring") if label_layout == "auto" else label_layout
    if layout not in {"radial", "ring"}:
        raise ValueError(f"label_layout 只能是 'radial'/'ring'/'auto'，收到 {label_layout!r}")
    ring = (1.16 if layout == "radial" else 1.105) if ring is None else ring

    palette = _resolve_colors(n, colors, sort, cmap, saturation)
    centers = np.array([start_deg - i * step for i in range(n)])
    sweep = step - gap_deg

    for i in range(n):
        _draw_wedge(ax, outers[i], inner, centers[i], sweep, palette[i])

    if dotted_ring:
        ax.add_patch(Circle((0, 0), 1.012, fill=False, linestyle=(0, (1.0, 2.2)),
                            linewidth=0.7, edgecolor="#C4C4C4", zorder=2))

    texts = [f"{names[i]}\n{label_fmt.format(vals[i])}" if layout == "radial"
             else f"{names[i]} {label_fmt.format(vals[i])}" for i in range(n)]

    if layout == "radial":
        pts = _points_per_unit(ax)
        heights = np.array([_text_extent(t, fontsize)[1] for t in texts]) / pts
        widths = np.array([max(_text_extent(t.split("\n")[0], fontsize)[0],
                               _text_extent(t.split("\n")[1], fontsize)[0]) for t in texts]) / pts
        tgt = np.radians(centers)
        eff = np.abs(np.sin(tgt)) * heights + np.abs(np.cos(tgt)) * widths
        ang = _relax_angles(tgt, eff + 3.0 / pts, ring)
        for i in range(n):
            cos_a, sin_a = np.cos(ang[i]), np.sin(ang[i])
            ax.plot([outers[i] * np.cos(tgt[i]), (ring - 0.02) * cos_a],
                    [outers[i] * np.sin(tgt[i]), (ring - 0.02) * sin_a],
                    color="#8A8A8A", linewidth=0.45, solid_capstyle="round", zorder=1)
            ax.text(ring * cos_a, ring * sin_a, texts[i], ha="center", va="center",
                    fontsize=fontsize, color="#1A1A1A", linespacing=1.28, zorder=4)
    else:
        for i in range(n):
            a = np.radians(centers[i])
            cos_a, sin_a = np.cos(a), np.sin(a)
            ha = "left" if cos_a > 0.25 else ("right" if cos_a < -0.25 else "center")
            x, y = ring * cos_a, ring * sin_a
            ax.plot([outers[i] * cos_a, (ring - 0.012) * cos_a],
                    [outers[i] * sin_a, (ring - 0.012) * sin_a],
                    color="#9A9A9A", linewidth=0.4, solid_capstyle="round", zorder=1)
            ax.text(x, y, texts[i], ha=ha, va="center",
                    fontsize=fontsize, color="#1A1A1A", zorder=4)

    limit = (ring + 0.16) if limit is None else limit
    return _finish_axes(ax, limit)


# --------------------------------------------------------------------------- #
# 堆叠玫瑰
# --------------------------------------------------------------------------- #
def make_stacked_rose(
    ax: Axes,
    labels: Sequence[str],
    matrix: Any,
    series_names: Sequence[str],
    *,
    colors: Sequence[str] | None = None,
    inner: float = 0.10,
    gap_deg: float = 2.0,
    start_deg: float = 90.0,
    ring: float = 1.115,
    label_fmt: str = "{:.1f}",
    fontsize: float = 8.4,
    legend: bool = True,
    legend_fontsize: float = 8.2,
    legend_loc: str = "upper center",
    dotted_ring: bool = True,
    limit: float | None = None,
) -> Axes:
    """多序列堆叠玫瑰图（极坐标堆叠柱图）。

    半径**线性**映射到累计值：每段的径向厚度正比于该段数值，顶点半径等于总和。
    这是与 :func:`make_rose_chart` 的关键差异，堆叠图不能沿用 √ 映射。

    Args:
        ax: 目标 Axes。
        labels: 每个花瓣的名称，长度 = 行数。
        matrix: ``(n_labels, n_series)``，行是花瓣、列是堆叠分量（从内到外）。
        series_names: 分量名，长度 = 列数，用于图例。
        colors: 分量配色，长度 = 列数。
        inner: 内圈半径占比。
        gap_deg: 花瓣间白隙角度。
        start_deg: 第一个花瓣的中心角。
        ring: 标签环半径。
        label_fmt: 合计数值格式。
        fontsize: 标签字号。
        legend: 是否画底部图例。
        legend_fontsize: 图例字号。
        legend_loc: 图例位置；多行气泡网格建议放 ``"lower center"`` + ``legend_anchor=(0.5, 1.01)``
            挪到轴外顶部，否则会和末行的 n 标注抢位置。
        legend_anchor: 图例锚点（Axes 坐标）。
        legend_ncol: 图例列数；None 时最多 4 列。
        legend_loc: 图例锚点（透传给 ``Axes.legend``）。
        dotted_ring: 是否画外圈虚线刻度环。
        limit: 坐标范围；None 时自动留白。

    Returns:
        传入的 ``Axes``。
    """
    names, _ = _as_series(labels, np.ones(len(labels)))
    data = np.asarray(matrix, dtype=float)
    if data.ndim != 2:
        raise ValueError(f"matrix 需为二维 (花瓣×分量)，收到 {data.ndim} 维")
    if data.shape[0] != len(names):
        raise ValueError(f"matrix 有 {data.shape[0]} 行，labels 有 {len(names)} 项，必须一致")
    if data.shape[1] != len(series_names):
        raise ValueError(f"matrix 有 {data.shape[1]} 列，series_names 有 {len(series_names)} 项")
    if not np.all(np.isfinite(data)):
        raise ValueError("matrix 含 NaN/inf，请先清洗数据")
    if np.any(data < 0):
        raise ValueError("堆叠玫瑰不接受负值分量，请把负值归零或改用发散型图表")
    totals = data.sum(axis=1)
    if totals.max() <= 0:
        raise ValueError("每行合计都为 0，无法确定半径上限")

    palette = [str(c) for c in (colors or ROSE_CATEGORICAL[:data.shape[1]])]
    if len(palette) < data.shape[1]:
        raise ValueError(f"colors 只有 {len(palette)} 项，少于分量数 {data.shape[1]}")

    n = len(names)
    step = 360.0 / n
    sweep = step - gap_deg
    cum = np.cumsum(data, axis=1)
    scale = totals.max()

    for i in range(n):
        theta = start_deg - i * step
        r_in = inner
        for k in range(data.shape[1]):
            r_out = inner + cum[i, k] / scale * (1.0 - inner)
            ax.add_patch(Wedge((0, 0), r_out, theta - sweep / 2, theta + sweep / 2,
                               width=r_out - r_in, facecolor=palette[k],
                               edgecolor="white", linewidth=0.45, zorder=3))
            r_in = r_out

        a = np.radians(theta)
        cos_a, sin_a = np.cos(a), np.sin(a)
        tip = inner + totals[i] / scale * (1.0 - inner)
        ax.plot([tip * cos_a, (ring - 0.05) * cos_a],
                [tip * sin_a, (ring - 0.05) * sin_a],
                color="#9A9A9A", linewidth=0.4, solid_capstyle="round", zorder=1)
        ha = "left" if cos_a > 0.25 else ("right" if cos_a < -0.25 else "center")
        ax.text(ring * cos_a, ring * sin_a, f"{names[i]} {label_fmt.format(totals[i])}",
                ha=ha, va="center", fontsize=fontsize, color="#1A1A1A", zorder=4)

    if dotted_ring:
        ax.add_patch(Circle((0, 0), 1.012, fill=False, linestyle=(0, (1.0, 2.2)),
                            linewidth=0.7, edgecolor="#C4C4C4", zorder=2))

    if legend:
        handles = [Patch(facecolor=palette[k], edgecolor="none", label=str(series_names[k]))
                   for k in range(data.shape[1])]
        ax.legend(handles=handles, loc=legend_loc, bbox_to_anchor=(0.5, 0.02),
                  ncol=min(3, data.shape[1]), frameon=False, fontsize=legend_fontsize,
                  handlelength=1.1, handleheight=0.85, columnspacing=1.6, handletextpad=0.5)

    limit = (ring + 0.19) if limit is None else limit
    return _finish_axes(ax, limit)


# --------------------------------------------------------------------------- #
# 桥式（半圆）玫瑰
# --------------------------------------------------------------------------- #
def make_bridge_rose(
    ax: Axes,
    labels: Sequence[str],
    values: Any,
    *,
    colors: Sequence[str] | None = None,
    angle: str = "equal",
    inner: float = 0.20,
    share: bool = True,
    value_prefix: str = "n=",
    share_fmt: str = "{:.1f}%",
    fontsize: float = 8.5,
    limit: float | None = None,
    ylim: tuple[float, float] | None = None,
) -> Axes:
    """桥式玫瑰图：半圆（180°）极坐标柱图，从左向右按传入顺序排列。

    Args:
        ax: 目标 Axes。
        labels: 类别名。
        values: 数值，非负。
        colors: 逐扇区颜色；None 用 :data:`ROSE_BRIDGE` 循环。
        angle: ``"equal"`` 每个扇区等分 180°（推荐：长度是唯一编码通道，可直接比长短）；
            ``"value"`` 按数值分配角度，复刻部分 BI 卡片的角度+半径双通道画法 —— 此时扇区
            面积按数值的三次方放大，仅用于复现卡片外观，慎用于正式论文。
        inner: 内圈半径占比。
        share: 标签是否附带「占合计百分比」。
        value_prefix: 标签里数值的前缀。
        share_fmt: 占比格式。
        fontsize: 标签字号。
        limit: 横轴范围；None 时自动。
        ylim: 纵轴范围；None 时自动（半圆只占上半部分）。

    Returns:
        传入的 ``Axes``。
    """
    names, vals = _as_series(labels, values)
    if angle not in {"equal", "value"}:
        raise ValueError(f"angle 只能是 'equal' 或 'value'，收到 {angle!r}")
    n = vals.size
    total = vals.sum()
    palette = [str(c) for c in (colors or ROSE_BRIDGE)]
    if len(palette) < n:
        palette = [palette[i % len(palette)] for i in range(n)]

    sweeps = np.full(n, 180.0 / n) if angle == "equal" else 180.0 * vals / total
    edges = 180.0 - np.concatenate([[0.0], np.cumsum(sweeps)])

    for i in range(n):
        t_hi, t_lo = edges[i], edges[i + 1]
        r = inner + vals[i] / vals.max() * (1.0 - inner)
        ax.add_patch(Wedge((0, 0), r, t_lo, t_hi, width=r - inner,
                           facecolor=palette[i], edgecolor="white", linewidth=0.5, zorder=3))

        a = np.radians((t_hi + t_lo) / 2)
        cos_a, sin_a = np.cos(a), np.sin(a)
        r_lab = r + 0.085
        ha = "left" if cos_a > 0.15 else ("right" if cos_a < -0.15 else "center")
        ax.plot([(r + 0.008) * cos_a, (r_lab - 0.035) * cos_a],
                [(r + 0.008) * sin_a, (r_lab - 0.035) * sin_a],
                color="#9A9A9A", linewidth=0.45, solid_capstyle="round", zorder=2)
        text = (f"{names[i]} ({value_prefix}{vals[i]:.10g}, "
                f"{share_fmt.format(vals[i] / total * 100)})") if share \
            else f"{names[i]} ({value_prefix}{vals[i]:.10g})"
        ax.text(r_lab * cos_a, r_lab * sin_a, text, ha=ha, va="center",
                fontsize=fontsize, color="#1A1A1A", zorder=4)

    limit = 1.55 if limit is None else limit
    ylim = (-0.10, 0.92) if ylim is None else ylim
    return _finish_axes(ax, limit, ylim)


# --------------------------------------------------------------------------- #
# 半环饼图（角度编码，与上面三个的半径编码相反）
# --------------------------------------------------------------------------- #
def make_half_donut(
    ax: Axes,
    labels: Sequence[str],
    values: Any,
    *,
    colors: Sequence[str] | None = None,
    inner: float = 0.49,
    gap_deg: float = 0.6,
    start_deg: float = 180.0,
    ring: float = 1.16,
    show_value: bool = True,
    show_pct: bool = True,
    fontsize: float = 8.5,
    legend: bool = False,
    legend_fontsize: float = 8.2,
    limit: float | None = None,
    ylim: tuple[float, float] | None = None,
) -> Axes:
    """半环饼图：180° 半圆环，半径恒定、**角度正比于数值**。

    与 :func:`make_bridge_rose` 的区别：桥式玫瑰是「等角 + 变半径」，这里是「变角 + 等半径」。
    饼图族的正确通道只有角度，半径一旦变化就变成了面积编码，两者不能混。

    Args:
        ax: 目标 Axes。
        labels: 类别名。
        values: 数值，非负。
        colors: 逐段配色；None 用 :data:`ROSE_CATEGORICAL`。
        inner: 内圈半径占比（环的厚度）。
        gap_deg: 相邻段之间的白隙角度。
        start_deg: 起始角，180 表示从左侧水平开始顺时针铺到右侧。
        ring: 标签环半径。
        show_value: 标签是否带绝对值。
        show_pct: 标签是否带占合计百分比。
        fontsize: 标签字号。
        legend: 是否画底部图例。
        legend_fontsize: 图例字号。
        legend_loc: 图例位置；多行气泡网格建议放 ``"lower center"`` + ``legend_anchor=(0.5, 1.01)``
            挪到轴外顶部，否则会和末行的 n 标注抢位置。
        legend_anchor: 图例锚点（Axes 坐标）。
        legend_ncol: 图例列数；None 时最多 4 列。
        limit: 横轴范围；None 时自动。
        ylim: 纵轴范围；None 时自动。

    Returns:
        传入的 ``Axes``。
    """
    names, vals = _as_series(labels, values)
    n = vals.size
    total = vals.sum()
    palette = [str(c) for c in (colors or ROSE_CATEGORICAL)]
    if len(palette) < n:
        palette = [palette[i % len(palette)] for i in range(n)]

    sweeps = 180.0 * vals / total
    edges = start_deg - np.concatenate([[0.0], np.cumsum(sweeps)])

    texts = []
    for i in range(n):
        t_hi, t_lo = edges[i], edges[i + 1]
        ax.add_patch(Wedge((0, 0), 1.0, t_lo + gap_deg / 2, t_hi - gap_deg / 2,
                           width=1.0 - inner, facecolor=palette[i],
                           edgecolor="white", linewidth=0.6, zorder=3))
        piece = [names[i]]
        if show_value:
            piece.append(f"{vals[i]:.10g}")   # %g 默认只留 6 位有效数字，会截断 36717.39
        if show_pct:
            piece.append(f"({vals[i] / total * 100:.1f}%)")
        texts.append(" ".join(piece))

    centers = (edges[:-1] + edges[1:]) / 2   # 每段中角

    pts = _points_per_unit(ax)
    heights = np.array([_text_extent(t, fontsize)[1] for t in texts]) / pts
    widths = np.array([_text_extent(t, fontsize)[0] for t in texts]) / pts
    tgt = np.radians(centers)
    eff = np.abs(np.sin(tgt)) * heights + np.abs(np.cos(tgt)) * widths
    ang = _relax_angles(tgt, eff + 3.0 / pts, ring)

    for i in range(n):
        cos_a, sin_a = np.cos(ang[i]), np.sin(ang[i])
        ax.plot([np.cos(tgt[i]), (ring - 0.02) * cos_a],
                [np.sin(tgt[i]), (ring - 0.02) * sin_a],
                color="#9A9A9A", linewidth=0.45, solid_capstyle="round", zorder=1)
        ha = "left" if cos_a > 0.15 else ("right" if cos_a < -0.15 else "center")
        ax.text(ring * cos_a, ring * sin_a, texts[i], ha=ha, va="center",
                fontsize=fontsize, color="#1A1A1A", zorder=4)

    if legend:
        handles = [Patch(facecolor=palette[i], edgecolor="none", label=str(names[i]))
                   for i in range(n)]
        ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 0.02),
                  ncol=min(4, n), frameon=False, fontsize=legend_fontsize,
                  handlelength=1.1, handleheight=0.85, columnspacing=1.6,
                  handletextpad=0.5)

    limit = 1.42 if limit is None else limit
    ylim = (-0.04, 1.27) if ylim is None else ylim
    return _finish_axes(ax, limit, ylim)


# --------------------------------------------------------------------------- #
# 3D 甜甜圈（伪三维：椭圆投影 + 挤出侧壁）
# --------------------------------------------------------------------------- #
def _darken(color: str, factor: float = 0.72) -> tuple[float, float, float]:
    from matplotlib.colors import to_rgb

    r, g, b = to_rgb(color)
    return (r * factor, g * factor, b * factor)


def _sector_poly(r_in: float, r_out: float, a0: float, a1: float,
                 squash: float, dy: float = 0.0, steps: int = 96) -> np.ndarray:
    """椭圆投影下的圆环扇区多边形（外弧 + 内弧反向闭合）。"""
    th = np.linspace(np.radians(a0), np.radians(a1), steps)
    xs = np.concatenate([r_out * np.cos(th), r_in * np.cos(th[::-1])])
    ys = np.concatenate([r_out * np.sin(th), r_in * np.sin(th[::-1])]) * squash + dy
    return np.column_stack([xs, ys])


def make_donut_3d(
    ax: Axes,
    labels: Sequence[str],
    values: Any,
    *,
    colors: Sequence[str] | None = None,
    inner: float = 0.22,
    squash: float = 0.55,
    depth: float = 0.10,
    gap_deg: float = 0.8,
    start_deg: float = 90.0,
    ring: float = 1.26,
    show_value: bool = True,
    show_pct: bool = True,
    value_prefix: str = "n=",
    fontsize: float = 8.4,
    limit: float | None = None,
    ylim: tuple[float, float] | None = None,
) -> Axes:
    """3D 甜甜圈图：椭圆透视 + 挤出侧壁的伪三维环形饼图。

    .. warning::
       三维透视会系统性地放大靠近观察者的扇区、压缩远端扇区，读者无法靠面积或角度
       准确比较比例；正式论文建议用 :func:`make_half_donut` 或把 ``depth`` 设为 0、
       ``squash`` 设为 1 出平面版。这里保留三维形态，是为了复现 BI 卡片外观。

    Args:
        ax: 目标 Axes。
        labels: 类别名。
        values: 数值，非负。
        colors: 逐段配色；None 用 :data:`ROSE_CATEGORICAL`。
        inner: 内圈半径占比（环的厚度）。
        squash: 纵向压缩系数，1.0 为俯视正圆，0.5–0.6 接近常见卡片视角。
        depth: 挤出厚度（相对外半径）；0 则不留侧壁。
        gap_deg: 段间白隙角度。
        start_deg: 起始角，90 表示从 12 点开始顺时针。
        ring: 标签环半径。
        show_value: 标签是否带绝对值。
        show_pct: 标签是否带占比。
        value_prefix: 数值前缀。
        fontsize: 标签字号。
        limit: 横轴范围；None 时自动。
        ylim: 纵轴范围；None 时自动。

    Returns:
        传入的 ``Axes``。
    """
    names, vals = _as_series(labels, values)
    n = vals.size
    total = vals.sum()
    palette = [str(c) for c in (colors or ROSE_DONUT3D)]
    if len(palette) < n:
        palette = [palette[i % len(palette)] for i in range(n)]

    sweeps = 360.0 * vals / total
    edges = start_deg - np.concatenate([[0.0], np.cumsum(sweeps)])

    # 1) 侧壁：整体下沉 depth 的同一形状，露出的下缘即为挤出厚度
    if depth > 0:
        for i in range(n):
            ax.add_patch(Polygon(_sector_poly(inner, 1.0, edges[i + 1], edges[i], squash, -depth),
                                 closed=True, facecolor=_darken(palette[i]), edgecolor="none",
                                 zorder=2))

    # 2) 顶面
    for i in range(n):
        ax.add_patch(Polygon(_sector_poly(inner, 1.0, edges[i + 1] + gap_deg / 2,
                                          edges[i] - gap_deg / 2, squash),
                             closed=True, facecolor=palette[i], edgecolor="white",
                             linewidth=0.6, zorder=3))

    # 3) 中心孔：远侧内壁在孔上方只露一道窄暗弧，白面略下移后裁到孔内
    hole = Ellipse((0, 0), 2 * inner, 2 * inner * squash,
                   facecolor="#6E5F59", edgecolor="none", zorder=4)
    ax.add_patch(hole)
    # depth=0 时这层白面正好填满孔洞；有厚度时下移，只在孔上方留一道暗弧
    bottom = Ellipse((0, -depth * 0.35), 2 * inner, 2 * inner * squash,
                     facecolor="white", edgecolor="none", zorder=5)
    bottom.set_clip_path(hole)
    ax.add_patch(bottom)

    # 4) 标签：沿压缩后的椭圆向外放，文字保持水平
    for i in range(n):
        mid = (edges[i] + edges[i + 1]) / 2
        a = np.radians(mid)
        ax.plot([np.cos(a), ring * 0.94 * np.cos(a)],
                [np.sin(a) * squash, ring * 0.94 * np.sin(a) * squash],
                color="#9A9A9A", linewidth=0.45, solid_capstyle="round", zorder=1)
        bits = []
        if show_value:
            bits.append(f"{value_prefix}{vals[i]:.10g}")
        if show_pct:
            bits.append(f"{vals[i] / total * 100:.1f}%")
        text = f"{names[i]} ({', '.join(bits)})" if bits else str(names[i])
        cos_a, sin_a = np.cos(a), np.sin(a)
        ha = "left" if cos_a > 0.15 else ("right" if cos_a < -0.15 else "center")
        ax.text(ring * cos_a, ring * squash * sin_a, text, ha=ha, va="center",
                fontsize=fontsize, color="#1A1A1A", zorder=6)

    limit = 1.55 if limit is None else limit
    ylim = (-0.62, 0.62) if ylim is None else ylim
    return _finish_axes(ax, limit, ylim)


# --------------------------------------------------------------------------- #
# 多组比例气泡（小多组饼图，面积编码总量）
# --------------------------------------------------------------------------- #
def make_pie_bubbles(
    ax: Axes,
    labels: Sequence[str],
    matrix: Any,
    series_names: Sequence[str],
    *,
    colors: Sequence[str] | None = None,
    ncols: int = 5,
    max_radius: float = 0.44,
    scale: str = "sqrt",
    gap_deg: float = 0.8,
    start_deg: float = 90.0,
    show_total: bool = False,
    fontsize: float = 8.5,
    legend: bool = True,
    legend_fontsize: float = 8.2,
    legend_loc: str = "lower center",
    legend_anchor: tuple[float, float] = (0.5, 0.012),
    legend_ncol: int | None = None,
    label_pad: float = 0.10,
    row_gap: float = 1.40,
) -> Axes:
    """多组比例气泡图：每个分组一个小饼，**面积**编码总量、角度编码组内占比。

    用途是看「比例随条件怎么变」+「总量怎么变」，两者必须分开编码：半径按 √总量
    取值，气泡面积才真的正比于总量；若半径直接按总量线性取值，面积会按平方放大。

    Args:
        ax: 目标 Axes。
        labels: 每个气泡的标签（时间点/状态），长度 = 列数。
        matrix: ``(n_series, n_bubbles)``，行是构成项、列是各个气泡。
        series_names: 构成项名称，长度 = 行数，用于图例。
        colors: 构成项配色。
        ncols: 每行放几个气泡。
        max_radius: 最大气泡的半径（格子边长为 1）。
        scale: ``"sqrt"``（面积 ∝ 总量，推荐）、``"linear"``（半径 ∝ 总量）或 ``"equal"``
            （半径恒定，只比占比不比总量 —— 等价于并排的一组饼图）。
        gap_deg: 饼内扇区白隙。
        start_deg: 起始角，90 为 12 点方向。
        show_total: 是否在气泡下方标出总量。
        fontsize: 标签字号。
        legend: 是否画底部图例。
        legend_fontsize: 图例字号。
        legend_loc: 图例位置；多行气泡网格建议放 ``"lower center"`` + ``legend_anchor=(0.5, 1.01)``
            挪到轴外顶部，否则会和末行的 n 标注抢位置。
        legend_anchor: 图例锚点（Axes 坐标）。
        legend_ncol: 图例列数；None 时最多 4 列。
        label_pad: 标签与气泡顶端的间距。
        row_gap: 行间距（格子高度），需留够上方标签与下方总量的位置。

    Returns:
        传入的 ``Axes``。
    """
    data = np.asarray(matrix, dtype=float)
    if data.ndim != 2:
        raise ValueError(f"matrix 需为二维 (构成项×气泡)，收到 {data.ndim} 维")
    if data.shape[1] != len(labels):
        raise ValueError(f"matrix 有 {data.shape[1]} 列，labels 有 {len(labels)} 项，必须一致")
    if data.shape[0] != len(series_names):
        raise ValueError(f"matrix 有 {data.shape[0]} 行，series_names 有 {len(series_names)} 项")
    if not np.all(np.isfinite(data)):
        raise ValueError("matrix 含 NaN/inf，请先清洗数据")
    if np.any(data < 0):
        raise ValueError("比例气泡图不接受负值，请把负值归零")
    totals = data.sum(axis=0)
    if totals.max() <= 0:
        raise ValueError("每个气泡的合计都为 0，无法确定半径")

    if scale not in {"sqrt", "linear", "equal"}:
        raise ValueError(f"scale 只能是 'sqrt'/'linear'/'equal'，收到 {scale!r}")
    alpha = {"sqrt": 0.5, "linear": 1.0, "equal": 0.0}[scale]   # equal 时半径恒定

    palette = [str(c) for c in (colors or ROSE_CATEGORICAL)]
    if len(palette) < data.shape[0]:
        raise ValueError(f"colors 只有 {len(palette)} 项，少于构成项数 {data.shape[0]}")

    n = len(labels)
    radii = max_radius * (totals / totals.max()) ** alpha
    nrows = int(np.ceil(n / ncols))

    for i in range(n):
        cx, cy = i % ncols, -(i // ncols) * row_gap
        props = data[:, i] / totals[i]
        angle = start_deg
        for k in range(data.shape[0]):
            sweep = 360.0 * props[k]
            if sweep <= 0:
                continue
            ax.add_patch(Wedge((cx, cy), radii[i], angle - sweep + gap_deg / 2,
                               angle - gap_deg / 2, facecolor=palette[k],
                               edgecolor="white", linewidth=0.5, zorder=3))
            angle -= sweep

        top = cy + max_radius + label_pad
        ax.text(cx, top, str(labels[i]), ha="center", va="bottom",
                fontsize=fontsize, color="#1A1A1A", zorder=4)
        if show_total:
            ax.text(cx, cy - radii[i] - 0.08, f"n={totals[i]:g}", ha="center", va="top",
                    fontsize=fontsize - 0.6, color="#5A5A5A", zorder=4)

    if legend:
        handles = [Patch(facecolor=palette[k], edgecolor="none", label=str(series_names[k]))
                   for k in range(data.shape[0])]
        # 图例放在坐标区内的底部，避免被挤到轴外后 tight bbox 多出一块空白
        ax.legend(handles=handles, loc=legend_loc,
                  bbox_to_anchor=legend_anchor,
                  ncol=legend_ncol or min(4, data.shape[0]), frameon=False,
                  fontsize=legend_fontsize, handlelength=1.1, handleheight=0.85,
                  columnspacing=1.6, handletextpad=0.5)

    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_xlim(-0.6, ncols - 0.4)
    ax.set_ylim(-(nrows - 1) * row_gap - (0.80 if show_total else 0.62), 0.62)
    return ax


# --------------------------------------------------------------------------- #
# 多环旭日图
# --------------------------------------------------------------------------- #
def _shade(color: str, factor: float) -> tuple[float, float, float]:
    """factor>1 提亮，<1 压暗。"""
    from matplotlib.colors import to_rgb

    r, g, b = to_rgb(color)
    if factor >= 1:
        r, g, b = (c + (1 - c) * (factor - 1) for c in (r, g, b))
    else:
        r, g, b = (c * factor for c in (r, g, b))
    return (r, g, b)


def build_hierarchy(
    edges: Sequence[tuple[str, str | None, float]],
    aggregate: str = "max",
) -> tuple[dict[str, dict[str, Any]], list[str], int]:
    """由 ``(id, parent, value)`` 列表构建层级。

    ``aggregate="max"``：节点总量取「自身值」与「子节点总量之和」的较大者 —— 保证父环
    始终能容纳子环，同时不会把自身值重复加到子节点上。``"sum"`` 则直接累加（父环 =
    自身 + 全部后代），适用于"自身值代表未细分的余量"的场景。

    同一个 id 可以出现在不同父节点下（如两个 "Cousin Jenny"）：内部键会自动加后缀
    ``#2`` 区分，显示名仍保留在 ``node["id"]``。

    Returns:
        (nodes, roots, max_depth)。nodes 以内部键索引，含 id/parent/children/value/total/depth。
    """
    if aggregate not in {"max", "sum"}:
        raise ValueError(f"aggregate 只能是 'max' 或 'sum'，收到 {aggregate!r}")

    nodes: dict[str, dict[str, Any]] = {}
    by_label: dict[str, list[str]] = {}
    for raw_id, raw_parent, raw_value in edges:
        label = str(raw_id)
        value = float(raw_value)
        if not np.isfinite(value) or value < 0:
            raise ValueError(f"节点 {label!r} 的数值非法：{raw_value!r}")
        key = label if label not in nodes else f"{label}#{len(by_label[label]) + 1}"
        nodes[key] = {
            "id": label,                       # 显示名，允许重名
            "parent": str(raw_parent) if raw_parent not in (None, "", "None") else None,
            "children": [],
            "value": value,
            "total": value,
            "depth": 0,
        }
        by_label.setdefault(label, []).append(key)

    def key_of(parent_label: str) -> str:
        keys = by_label.get(parent_label, [])
        if len(keys) > 1:
            raise ValueError(
                f"父节点 {parent_label!r} 在表里对应多个节点（{', '.join(keys)}），"
                "无法判断该挂到哪一个；请给重名节点加不同后缀")
        if keys:
            return keys[0]
        nodes[parent_label] = {"id": parent_label, "parent": None, "children": [],
                               "value": 0.0, "total": 0.0, "depth": 0}
        by_label[parent_label] = [parent_label]
        return parent_label

    for node_id, node in list(nodes.items()):     # 隐式根会在循环里新增，先取快照
        parent = node["parent"]
        if parent is None:
            continue
        nodes[key_of(parent)]["children"].append(node_id)

    roots = [nid for nid, n in nodes.items() if n["parent"] is None]
    if not roots:
        raise ValueError("层级里找不到根节点（父节点成环？）")

    def resolve(node_id: str, depth: int, stack: tuple[str, ...]) -> float:
        if node_id in stack:
            raise ValueError(f"层级里存在环：{' → '.join(stack + (node_id,))}")
        node = nodes[node_id]
        node["depth"] = depth
        child_total = sum(resolve(c, depth + 1, stack + (node_id,)) for c in node["children"])
        node["total"] = node["value"] + child_total if aggregate == "sum" else max(node["value"], child_total)
        return node["total"]

    for root in roots:
        resolve(root, 0, ())
    max_depth = max(n["depth"] for n in nodes.values()) + 1
    return nodes, roots, max_depth


def make_sunburst(
    ax: Axes,
    edges: Sequence[tuple[str, str | None, float]],
    *,
    colors: Sequence[str] | None = None,
    inner: float = 0.0,
    gap_deg: float = 0.6,
    start_deg: float = 90.0,
    depth_shade: float = 0.10,
    fontsize: float = 8.0,
    min_label_deg: float = 8.0,
    label_rotation: str = "tangential",
    child_fill: str = "fill",
    aggregate: str = "max",
    show_roots: bool = True,
) -> Axes:
    """多环旭日图：层级用同心环表示，角度按节点总量分配。

    每个节点的弧长 = 节点总量 / 总量 × 360°，子节点在父弧内按各自总量再分割。
    ``aggregate`` 决定父节点总量怎么算，见 :func:`build_hierarchy`。

    注意：若每个父节点都只有一个子节点，子节点会继承父弧的全部角度，此时**各环角度完全相同**，
    环深只代表层级、不再携带数据 —— 这种数据不适合用旭日图。

    Args:
        ax: 目标 Axes。
        edges: ``[(id, parent, value), ...]``，parent 为 None 的是根。
        colors: 按根节点顺序的配色；None 用 :data:`ROSE_CATEGORICAL`。
        inner: 内圈半径占比。
        gap_deg: 相邻扇区白隙角度。
        start_deg: 起始角，90 为 12 点方向。
        depth_shade: 每深一层的提亮量（0 则整条链同色）。
        fontsize: 标签字号。
        min_label_deg: 弧宽小于该角度时不标标签（扇区太窄，字放不下）。
        label_rotation: ``"tangential"``（沿弧旋转，旭日图常规做法）、``"radial"``（沿半径）、
            ``"auto"``（沿弧优先，放不下改沿半径）、``"horizontal"`` 或 ``"none"``。
            中文标签旋转后会竖排叠字，中文数据建议用 ``"horizontal"``。
        child_fill: ``"fill"``（默认）子节点在父弧内按比例铺满，父弧不会留白；
            ``"proportional"`` 子节点按「自身总量 / 父节点总量」占位，子节点之和小于父节点时
            会留出缺口 —— 更忠实，但环上会出现空档。
        aggregate: ``"max"`` 或 ``"sum"``。
        show_roots: 是否给根节点（如 a / aa / aaa）也标标签。

    Returns:
        传入的 ``Axes``。
    """
    nodes, roots, max_depth = build_hierarchy(edges, aggregate=aggregate)
    total_all = sum(nodes[r]["total"] for r in roots)
    if total_all <= 0:
        raise ValueError("所有节点总量为 0，无法确定角度")

    palette = [str(c) for c in (colors or ROSE_CATEGORICAL)]
    if len(palette) < len(roots):
        palette = [palette[i % len(palette)] for i in range(len(roots))]
    ring_w = (1.0 - inner) / max_depth
    # 先把坐标范围定死：pts 依赖 xlim，放到最后设会让字宽换算偏一大截
    _finish_axes(ax, 1.06)
    pts = _points_per_unit(ax)

    def place(node_id: str, a0: float, span: float, color: str) -> None:
        node = nodes[node_id]
        sweep = a0 - span                      # 弧宽由父节点传入，子节点再按比例细分
        depth = node["depth"]
        r_in = inner + depth * ring_w
        r_out = r_in + ring_w
        if sweep < a0 and node["total"] > 0:
            face = _shade(color, 1 + depth * depth_shade)
            ax.add_patch(Wedge((0, 0), r_out, sweep + gap_deg / 2, a0 - gap_deg / 2,
                               width=ring_w, facecolor=face, edgecolor="white",
                               linewidth=0.6, zorder=3))
            arc = a0 - sweep
            is_root = node["parent"] is None
            label = node.get("id", node_id)
            r_mid = (r_in + r_out) / 2
            arc_units = np.radians(arc) * r_mid
            need = _text_extent(label, fontsize)[0] / pts
            rot_mode = label_rotation
            if rot_mode == "auto":
                # 先试沿弧；放不下就改成沿半径（环的径向厚度通常比弧长富余）
                rot_mode = "tangential" if need + 0.015 <= arc_units else "radial"
            fits = need + 0.015 <= (arc_units if rot_mode == "tangential" else ring_w)
            if arc >= min_label_deg and fits and (show_roots or not is_root):
                mid_deg = (a0 + sweep) / 2
                mid = np.radians(mid_deg)
                rot = 0.0
                if rot_mode == "tangential":
                    rot = mid_deg - 90.0
                elif rot_mode == "radial":
                    rot = mid_deg
                if rot_mode != "horizontal":
                    while rot <= -90.0:
                        rot += 180.0
                    while rot > 90.0:
                        rot -= 180.0
                if label_rotation != "none":
                    ax.text(r_mid * np.cos(mid), r_mid * np.sin(mid),
                            label, ha="center", va="center",
                            rotation=rot, rotation_mode="anchor", fontsize=fontsize,
                            color="#1A1A1A", zorder=4)
        children = node["children"]
        if not children:
            return
        child_total = sum(nodes[c]["total"] for c in children)
        if child_fill == "proportional":
            denom = node["total"]
        elif child_fill == "fill":
            denom = child_total
        else:
            raise ValueError(f"child_fill 只能是 'fill' 或 'proportional'，收到 {child_fill!r}")
        cursor = a0
        for child in children:
            child_span = span * (nodes[child]["total"] / denom if denom else 0)
            place(child, cursor, child_span, color)
            cursor -= child_span

    cursor = start_deg
    for i, root in enumerate(roots):
        root_span = 360.0 * nodes[root]["total"] / total_all
        place(root, cursor, root_span, palette[i])
        cursor -= root_span

    return _finish_axes(ax, 1.06)


# --------------------------------------------------------------------------- #
# 坐标饼图（散点饼图）
# --------------------------------------------------------------------------- #
def make_scatter_pie(
    ax: Axes,
    xs: Sequence[float],
    ys: Sequence[float],
    matrix: Any,
    series_names: Sequence[str],
    *,
    radius_pt: float = 8.0,
    size_by_total: bool = False,
    colors: Sequence[str] | None = None,
    gap_deg: float = 0.0,
    edge_width: float = 0.5,
    legend: bool = True,
    legend_fontsize: float = 8.0,
    legend_loc: str = "center left",
    legend_anchor: tuple[float, float] = (1.01, 0.5),
) -> Axes:
    """坐标饼图：在每个 (x, y) 位置画一个小饼，角度表示该点的构成比例。

    半径以**物理长度**（pt）给出，与数据坐标的纵横比无关 —— 坐标轴不必是等比例的，
    饼仍然是正圆。``size_by_total=True`` 时半径改按 √合计 缩放，面积才正比于合计。

    .. warning::
       点一多，单个饼就只剩几毫米，扇区角度根本无法比较；相邻点还会互相遮挡。
       点数超过约 12 个时，改用「构成本身铺在 x 轴上」的 100% 堆叠柱更可读。

    Args:
        ax: 目标 Axes（先用 set_xlim/set_ylim 定好范围，半径按当时的坐标系换算）。
        xs: 各点的 x 坐标。
        ys: 各点的 y 坐标。
        matrix: ``(n_series, n_points)``，行是构成项、列是各个点。
        series_names: 构成项名称，长度 = 行数。
        radius_pt: 饼的半径（pt）。不必填，按点间距估一个即可。
        size_by_total: 是否用半径（√合计）额外编码该点的合计。
        colors: 构成项配色。
        gap_deg: 扇区间白隙。
        edge_width: 扇区描边宽度（pt）。
        legend: 是否画图例。
        legend_fontsize: 图例字号。
        legend_loc: 图例位置。
        legend_anchor: 图例锚点（Axes 坐标）。

    Returns:
        传入的 ``Axes``。
    """
    from matplotlib.patches import Patch

    data = np.asarray(matrix, dtype=float)
    xv = np.asarray(xs, dtype=float).ravel()
    yv = np.asarray(ys, dtype=float).ravel()
    if data.ndim != 2:
        raise ValueError(f"matrix 需为二维 (构成项×点)，收到 {data.ndim} 维")
    if data.shape[1] != xv.size or xv.size != yv.size:
        raise ValueError("matrix 的列数必须与 xs / ys 的长度一致")
    if data.shape[0] != len(series_names):
        raise ValueError(f"matrix 有 {data.shape[0]} 行，series_names 有 {len(series_names)} 项")
    if not np.all(np.isfinite(data)) or not np.all(np.isfinite(xv)) or not np.all(np.isfinite(yv)):
        raise ValueError("数据含 NaN/inf，请先清洗")
    if np.any(data < 0):
        raise ValueError("饼图不接受负值，请把负值归零")
    totals = data.sum(axis=0)
    if np.any(totals <= 0):
        raise ValueError("存在合计为 0 的点，无法确定扇区")

    palette = [str(c) for c in (colors or ROSE_CATEGORICAL)]
    if len(palette) < data.shape[0]:
        raise ValueError(f"colors 只有 {len(palette)} 项，少于构成项数 {data.shape[0]}")

    # 数据单位 → 英寸，x / y 各算一次，才能把圆画成正圆
    fig = ax.figure
    fig.canvas.draw()
    box = ax.get_window_extent()
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    sx = box.width / fig.dpi / (x1 - x0)
    sy = box.height / fig.dpi / (y1 - y0)

    base_r = radius_pt / 72.0
    for i in range(xv.size):
        r_in = base_r * (np.sqrt(totals[i] / totals.max()) if size_by_total else 1.0)
        rx, ry = r_in / sx, r_in / sy
        angle = 90.0
        for k in range(data.shape[0]):
            share = data[k, i] / totals[i]
            if share <= 0:
                continue
            sweep = 360.0 * share
            wedge = Wedge((0, 0), 1.0, angle - sweep + gap_deg / 2, angle - gap_deg / 2,
                          facecolor=palette[k], edgecolor="white", linewidth=edge_width)
            wedge.set_transform(Affine2D().scale(rx, ry).translate(xv[i], yv[i]) + ax.transData)
            ax.add_patch(wedge)
            angle -= sweep

    if legend:
        handles = [Patch(facecolor=palette[k], edgecolor="none", label=str(series_names[k]))
                   for k in range(data.shape[0])]
        ax.legend(handles=handles, loc=legend_loc, bbox_to_anchor=legend_anchor,
                  frameon=False, fontsize=legend_fontsize, handlelength=1.1,
                  handleheight=0.85, handletextpad=0.5)
    return ax


# --------------------------------------------------------------------------- #
# 分裂饼图（炸开的伪三维饼）
# --------------------------------------------------------------------------- #
def make_exploded_pie(
    ax: Axes,
    labels: Sequence[str],
    values: Any,
    *,
    explode: float = 0.055,
    depth: float = 0.05,
    colors: Sequence[str] | None = None,
    start_deg: float = 90.0,
    gap_deg: float = 1.2,
    depth_shade: float = 0.68,
    labels_out: bool = True,
    label_fmt: str = "{name} {pct}%",
    fontsize: float = 8.6,
    legend: bool = False,
    legend_fontsize: float = 8.2,
    limit: float | None = None,
) -> Axes:
    """分裂饼图：各扇区沿半径方向炸开，并带一层挤出厚度模拟立体。

    .. warning::
       炸开只是装饰，不编码任何数据，却会给被炸开的扇区额外的视觉权重；再叠加挤出厚度，
       面积与角度都不再可信。六个类别时人眼本就难以比较角度，**排好序的条形图更合适**
       （见 :func:`fig4sci.make_rank_bar`）。这里保留卡片形态，是为了复现外观。

    Args:
        ax: 目标 Axes。
        labels: 类别名。
        values: 数值，非负。
        explode: 炸开距离（相对外半径）。
        depth: 挤出厚度（相对外半径）；0 则退化为平面分裂饼。
        colors: 逐扇区配色。
        start_deg: 起始角，90 为 12 点方向，顺时针。
        gap_deg: 扇区间白隙角度。
        depth_shade: 侧壁压暗系数。
        labels_out: 是否在外圈标注名称与占比。
        label_fmt: 标签模板，可用 ``{name}``/``{value}``/``{pct}``。
        fontsize: 标签字号。
        legend: 是否画图例（默认关，外圈已标名称）。
        legend_fontsize: 图例字号。
        limit: 坐标范围；None 时自动留白。

    Returns:
        传入的 ``Axes``。
    """
    names, vals = _as_series(labels, values)
    n = vals.size
    total = vals.sum()
    palette = [str(c) for c in (colors or ROSE_CATEGORICAL)]
    if len(palette) < n:
        palette = [palette[i % len(palette)] for i in range(n)]

    sweeps = 360.0 * vals / total
    edges = start_deg - np.concatenate([[0.0], np.cumsum(sweeps)])
    mids = (edges[:-1] + edges[1:]) / 2

    offsets = [(explode * np.cos(np.radians(m)), explode * np.sin(np.radians(m))) for m in mids]

    # 先画所有侧壁（整体下移 depth），再盖顶面 —— 这样每片的下缘露出厚度
    if depth > 0:
        # 侧壁只沿外弧挤出（一条月牙），整块楔形下移会在圆心聚成一团黑
        th = np.linspace(0.0, 1.0, 72)
        for i in range(n):
            dx, dy = offsets[i]
            a0 = np.radians(edges[i + 1] + gap_deg / 2)
            a1 = np.radians(edges[i] - gap_deg / 2)
            ang = a0 + (a1 - a0) * th
            xs_ = np.concatenate([dx + np.cos(ang), (dx + np.cos(ang[::-1]))])
            ys_ = np.concatenate([dy + np.sin(ang), (dy - depth + np.sin(ang[::-1]))])
            ax.add_patch(Polygon(np.column_stack([xs_, ys_]), closed=True,
                                 facecolor=_darken(palette[i], depth_shade),
                                 edgecolor="none", zorder=2))
    for i in range(n):
        dx, dy = offsets[i]
        ax.add_patch(Wedge((dx, dy), 1.0, edges[i + 1] + gap_deg / 2, edges[i] - gap_deg / 2,
                           facecolor=palette[i], edgecolor="none", linewidth=0, zorder=3))

    if labels_out:
        for i in range(n):
            a = np.radians(mids[i])
            cos_a, sin_a = np.cos(a), np.sin(a)
            x, y = offsets[i][0] + 1.10 * cos_a, offsets[i][1] + 1.10 * sin_a
            ax.plot([offsets[i][0] + 1.02 * cos_a, x - 0.03 * cos_a],
                    [offsets[i][1] + 1.02 * sin_a, y - 0.03 * sin_a],
                    color="#9A9A9A", linewidth=0.45, solid_capstyle="round", zorder=1)
            ha = "left" if cos_a > 0.15 else ("right" if cos_a < -0.15 else "center")
            ax.text(x, y, label_fmt.format(name=names[i], value=f"{vals[i]:.10g}",
                                           pct=f"{vals[i] / total * 100:.1f}"),
                    ha=ha, va="center", fontsize=fontsize, color="#1A1A1A", zorder=4)

    if legend:
        handles = [Patch(facecolor=palette[i], edgecolor="none", label=str(names[i]))
                   for i in range(n)]
        ax.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 0.01),
                  ncol=min(4, n), frameon=False, fontsize=legend_fontsize,
                  handlelength=1.1, columnspacing=1.6, handletextpad=0.5)

    limit = 1.34 if limit is None else limit
    return _finish_axes(ax, limit)


# --------------------------------------------------------------------------- #
# 3D 饼图（实心，椭圆透视 + 挤出侧壁）
# --------------------------------------------------------------------------- #
def make_pie_3d(
    ax: Axes,
    labels: Sequence[str],
    values: Any,
    *,
    sort: bool = False,
    squash: float = 0.52,
    depth: float = 0.12,
    colors: Sequence[str] | None = None,
    start_deg: float = 90.0,
    gap_deg: float = 1.0,
    depth_shade: float = 0.72,
    label_fmt: str = "{name} (n={value}, {pct}%)",
    pct_fmt: str = "{:.1f}",
    fontsize: float = 8.6,
    legend: bool = False,
    legend_fontsize: float = 8.2,
    limit: float | None = None,
    ylim: tuple[float, float] | None = None,
) -> Axes:
    """3D 饼图：椭圆透视 + 挤出侧壁的实心饼。

    .. warning::
       三维透视把靠近观察者的扇区拉长、远端压缩，面积不再可信；饼图本身在类别多于 4 个
       或数值接近时也难读。正式论文建议用 :func:`fig4sci.make_rank_bar`。

    Args:
        ax: 目标 Axes。
        labels: 类别名。
        values: 数值，非负。
        sort: 是否按数值降序重排。排好序后扇形会沿一个方向单调变大/变小，节奏更好读。
        squash: 纵向压缩系数，1.0 为俯视正圆，0.5 左右接近常见卡片视角。
        depth: 挤出厚度（相对外半径）。
        colors: 逐扇区配色。
        start_deg: 起始角，90 为 12 点方向，顺时针。
        gap_deg: 扇区间白隙角度。
        depth_shade: 侧壁压暗系数。
        label_fmt: 外圈标签模板，可用 ``{name}``/``{value}``/``{pct}``。
        pct_fmt: 占比格式。
        fontsize: 标签字号。
        legend: 是否画图例（外圈已标名称时通常不需要）。
        legend_fontsize: 图例字号。
        limit: 横轴范围；None 时自动。
        ylim: 纵轴范围；None 时自动。

    Returns:
        传入的 ``Axes``。
    """
    names, vals = _as_series(labels, values)
    if sort:
        order = np.argsort(-vals, kind="stable")
        names = [names[i] for i in order]
        vals = vals[order]
    n = vals.size
    total = vals.sum()
    palette = [str(c) for c in (colors or ROSE_CATEGORICAL)]
    if len(palette) < n:
        palette = [palette[i % len(palette)] for i in range(n)]

    sweeps = 360.0 * vals / total
    edges = start_deg - np.concatenate([[0.0], np.cumsum(sweeps)])

    # 实心饼的侧壁就是整块扇形下沉一份，被顶面挡住上半，露出的是下缘厚度
    for i in range(n):
        ax.add_patch(Polygon(_sector_poly(0.0, 1.0, edges[i + 1] + gap_deg / 2,
                                          edges[i] - gap_deg / 2, squash, -depth),
                             closed=True, facecolor=_darken(palette[i], depth_shade),
                             edgecolor="none", zorder=2))
    for i in range(n):
        ax.add_patch(Polygon(_sector_poly(0.0, 1.0, edges[i + 1] + gap_deg / 2,
                                          edges[i] - gap_deg / 2, squash),
                             closed=True, facecolor=palette[i],
                             edgecolor="white", linewidth=0.7, zorder=3))

    for i in range(n):
        a = np.radians((edges[i] + edges[i + 1]) / 2)
        # 标签沿椭圆半径外推：y 方向同样乘 squash，否则底部标签会飘到很远
        ca, sa = np.cos(a), np.sin(a) * squash
        # 朝下的标签要额外让开侧壁（壁厚 depth），否则会压在深色侧面上
        drop = (depth + 0.06) * max(0.0, -np.sin(a))
        ax.plot([ca, 1.12 * ca], [sa, 1.12 * sa - drop],
                color="#9A9A9A", linewidth=0.45, solid_capstyle="round", zorder=1)
        cos_a, sin_a = ca, sa
        ax.text(1.16 * cos_a, 1.16 * sin_a - drop,
                label_fmt.format(name=names[i], value=f"{vals[i]:.10g}",
                                 pct=pct_fmt.format(vals[i] / total * 100)),
                ha="left" if cos_a > 0.12 else ("right" if cos_a < -0.12 else "center"),
                va="center", fontsize=fontsize, color="#1A1A1A", zorder=4)

    if legend:
        handles = [Patch(facecolor=palette[i], edgecolor="none", label=str(names[i]))
                   for i in range(n)]
        ax.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 0.01),
                  ncol=min(4, n), frameon=False, fontsize=legend_fontsize,
                  handlelength=1.1, columnspacing=1.6, handletextpad=0.5)

    limit = 1.30 if limit is None else limit
    ylim = (-0.86, 0.78) if ylim is None else ylim
    return _finish_axes(ax, limit, ylim)


# --------------------------------------------------------------------------- #
# 双层圆环饼图（小多组：内圈饼 + 外圈环）
# --------------------------------------------------------------------------- #
def make_double_donut_grid(
    ax: Axes,
    labels: Sequence[str],
    counts: Any,
    inner: Any,
    inner_names: Sequence[str],
    outer: Any,
    outer_names: Sequence[str],
    *,
    ncols: int = 4,
    inner_colors: Sequence[str] | None = None,
    outer_colors: Sequence[str] | None = None,
    radius: float = 0.46,
    inner_ratio: float = 0.74,
    ring_ratio: float = 0.045,
    gap_deg: float = 0.5,
    name_fontsize: float = 7.4,
    wrap_at: int = 12,
    count_fontsize: float = 8.4,
    legend: bool = True,
    legend_fontsize: float = 7.4,
) -> Axes:
    """双层圆环饼图：每个分组画一个「内圈饼 + 外圈环」的小图，网格排布。

    内圈用扇区表示组内构成（如门水平占比），外圈单独归一化后用环表示另一维度
    （如 lysogen / nonlysogen）。两圈各自铺满 360°，互不叠算。

    Args:
        ax: 目标 Axes。
        labels: 每个小图的名称，长度 = 分组数。
        counts: 每个小图标注的总量。
        inner: ``(n_inner, n_group)``，内圈各项占比（不必归一到 1，内部会归一）。
        inner_names: 内圈类别名，长度 = 行数。
        outer: ``(n_outer, n_group)``，外圈各项占比。
        outer_names: 外圈类别名，长度 = 行数。
        ncols: 每行几个小图。
        inner_colors: 内圈配色。
        outer_colors: 外圈配色。
        radius: 小图外半径（格子边长为 1）。
        inner_ratio: 内圈饼半径占外半径的比例。
        ring_ratio: 外圈环的厚度（相对外半径）。
        gap_deg: 扇区白隙角度。
        name_fontsize: 小图名称字号。
        wrap_at: 名称字符数超过该值时在空格处折成两行。
        count_fontsize: 总量字号。
        legend: 是否在右侧画两段图例。
        legend_fontsize: 图例字号。

    Returns:
        传入的 ``Axes``。
    """
    import matplotlib.patheffects as pe

    inner = np.asarray(inner, dtype=float)
    outer = np.asarray(outer, dtype=float)
    if inner.ndim != 2 or outer.ndim != 2:
        raise ValueError("inner / outer 都需为二维 (类别×分组)")
    n = len(labels)
    if inner.shape[1] != n or outer.shape[1] != n:
        raise ValueError(f"inner/outer 的列数必须等于分组数 {n}")
    if inner.shape[0] != len(inner_names):
        raise ValueError(f"inner 有 {inner.shape[0]} 行，inner_names 有 {len(inner_names)} 项")
    if outer.shape[0] != len(outer_names):
        raise ValueError(f"outer 有 {outer.shape[0]} 行，outer_names 有 {len(outer_names)} 项")
    for name, arr in (("inner", inner), ("outer", outer)):
        if not np.all(np.isfinite(arr)) or np.any(arr < 0):
            raise ValueError(f"{name} 含 NaN/inf 或负值")
    if np.any(inner.sum(0) <= 0) or np.any(outer.sum(0) <= 0):
        raise ValueError("存在整组为 0 的列，无法确定扇区")

    in_pal = list(inner_colors or ROSE_CATEGORICAL)
    out_pal = list(outer_colors or ["#7FBF7F", "#F2A1A1"])
    if len(in_pal) < inner.shape[0] or len(out_pal) < outer.shape[0]:
        raise ValueError("配色数量少于类别数")

    r_out = radius
    r_in = radius * inner_ratio
    ring_lo = r_out - radius * ring_ratio
    nrows = int(np.ceil(n / ncols))

    for i in range(n):
        cx, cy = i % ncols, -(i // ncols)
        # 内圈：实心饼
        angle = 90.0
        for k in range(inner.shape[0]):
            share = inner[k, i] / inner[:, i].sum()
            if share <= 0:
                continue
            sweep = 360.0 * share
            ax.add_patch(Wedge((cx, cy), r_in, angle - sweep + gap_deg / 2,
                               angle - gap_deg / 2, facecolor=in_pal[k],
                               edgecolor="white", linewidth=0.35, zorder=3))
            angle -= sweep
        # 外圈：环
        angle = 90.0
        for k in range(outer.shape[0]):
            share = outer[k, i] / outer[:, i].sum()
            if share <= 0:
                continue
            sweep = 360.0 * share
            ax.add_patch(Wedge((cx, cy), r_out, angle - sweep + gap_deg / 2,
                               angle - gap_deg / 2, width=r_out - ring_lo,
                               facecolor=out_pal[k], edgecolor="white",
                               linewidth=0.35, zorder=3))
            angle -= sweep

        halo = [pe.withStroke(linewidth=2.0, foreground="white")]
        name = str(labels[i])
        if len(name) > wrap_at and " " in name:      # 长名称折成两行，免得压到外环
            cut = name.rfind(" ", 0, wrap_at + 1)
            cut = cut if cut > 0 else name.find(" ")
            name = f"{name[:cut]}\n{name[cut + 1:]}"
        ax.text(cx, cy + 0.10, name, ha="center", va="center", linespacing=1.15,
                fontsize=name_fontsize, color="#1A1A1A", zorder=4, path_effects=halo)
        ax.text(cx, cy - 0.115, f"{counts[i]:,.0f}", ha="center", va="center",
                fontsize=count_fontsize, color="#1A1A1A", zorder=4, path_effects=halo)

    if legend:
        h_in = [Patch(facecolor=in_pal[k], edgecolor="none", label=str(inner_names[k]))
                for k in range(inner.shape[0])]
        h_out = [Patch(facecolor=out_pal[k], edgecolor="none", label=str(outer_names[k]))
                 for k in range(outer.shape[0])]
        # 图例放进坐标区右侧的预留空档（用数据坐标定位），否则会被画布边缘截断
        leg1 = ax.legend(handles=h_in, title="内圈", loc="upper left",
                         bbox_to_anchor=(ncols - 0.28, 0.62), bbox_transform=ax.transData,
                         frameon=False,
                         fontsize=legend_fontsize, title_fontsize=legend_fontsize + 1,
                         handlelength=0.9, handleheight=0.8, labelspacing=0.32,
                         borderaxespad=0.0)
        ax.add_artist(leg1)
        ax.legend(handles=h_out, title="外圈", loc="upper left",
                  bbox_to_anchor=(ncols - 0.28, -1.45), bbox_transform=ax.transData,
                  frameon=False,
                  fontsize=legend_fontsize, title_fontsize=legend_fontsize + 1,
                  handlelength=0.9, handleheight=0.8, labelspacing=0.32,
                  borderaxespad=0.0)

    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_xlim(-0.60, ncols + 1.05)
    ax.set_ylim(-(nrows - 1) - 0.62, 0.62)
    return ax


# --------------------------------------------------------------------------- #
# 月亮饼图（饼形矩阵）
# --------------------------------------------------------------------------- #
def make_moon_matrix(
    ax: Axes,
    row_labels: Sequence[str],
    col_labels: Sequence[str],
    matrix: Any,
    *,
    full: float | None = None,
    radius: float = 0.40,
    color: str = "#1A1A1A",
    track_color: str = "#D9D9D9",
    start_deg: float = 90.0,
    row_fontsize: float = 8.6,
    col_fontsize: float = 8.6,
    legend: bool = True,
    legend_steps: Sequence[float] = (0, 25, 50, 75, 100),
    legend_fontsize: float = 8.0,
    legend_title: str = "占满月",
) -> Axes:
    """月亮饼图（饼形矩阵）：每个格子一个圆，用**黑扇区的角度**表示 ``值/满月值``。

    行是分组、列是变量，适合「多组 × 多指标」同时看大小。数值超过满月值时按满月封顶。

    .. note::
       角度是饼图的通道，25 个格子互相比较角度并不精确；要精确读数值请配热图或
       直接在格子里标数字。

    Args:
        ax: 目标 Axes。
        row_labels: 行标签。
        col_labels: 列标签。
        matrix: ``(n_rows, n_cols)``，非负。
        full: 满月数值；None 时取矩阵最大值。
        radius: 圆的半径（格子边长为 1）。
        color: 黑扇区颜色。
        track_color: 底圈（未填充部分）的描边颜色。
        start_deg: 扇区起始角，90 为 12 点方向，顺时针填充。
        row_fontsize: 行标签字号。
        col_fontsize: 列标签字号。
        legend: 是否在右侧画刻度图例。
        legend_steps: 图例的百分比刻度。
        legend_fontsize: 图例字号。
        legend_title: 图例标题。

    Returns:
        传入的 ``Axes``。
    """
    data = np.asarray(matrix, dtype=float)
    if data.ndim != 2:
        raise ValueError(f"matrix 需为二维 (行×列)，收到 {data.ndim} 维")
    if data.shape != (len(row_labels), len(col_labels)):
        raise ValueError(f"matrix 形状 {data.shape} 与标签数 ({len(row_labels)}, {len(col_labels)}) 不一致")
    if not np.all(np.isfinite(data)) or np.any(data < 0):
        raise ValueError("matrix 含 NaN/inf 或负值")
    full_val = float(data.max() if full is None else full)
    if full_val <= 0:
        raise ValueError("满月数值必须为正")

    nrows, ncols = data.shape
    for r in range(nrows):
        for c in range(ncols):
            share = min(data[r, c] / full_val, 1.0)      # 超过满月值按满月封顶
            cx, cy = c, -r
            ax.add_patch(Circle((cx, cy), radius, facecolor="white",
                                edgecolor=track_color, linewidth=0.8, zorder=2))
            if share > 0:
                ax.add_patch(Wedge((cx, cy), radius, start_deg - 360.0 * share, start_deg,
                                   facecolor=color, edgecolor="none", zorder=3))

    for r, label in enumerate(row_labels):
        ax.text(-radius - 0.22, -r, str(label), ha="right", va="center",
                fontsize=row_fontsize, color="#1A1A1A")
    for c, label in enumerate(col_labels):
        ax.text(c, radius + 0.16, str(label), ha="center", va="bottom",
                fontsize=col_fontsize, color="#1A1A1A")

    x_right = ncols - 1 + radius + 0.55
    if legend:
        top = 0.0
        step = 0.92
        ax.text(x_right + radius + 0.30, top + 0.62, legend_title, ha="center",
                va="bottom", fontsize=legend_fontsize + 0.6, color="#1A1A1A")
        for i, pct in enumerate(legend_steps):
            cy = top - i * step
            ax.add_patch(Circle((x_right, cy), radius * 0.62, facecolor="white",
                                edgecolor=track_color, linewidth=0.8, zorder=2))
            if pct > 0:
                ax.add_patch(Wedge((x_right, cy), radius * 0.62,
                                   start_deg - 360.0 * min(pct, 100) / 100.0, start_deg,
                                   facecolor=color, edgecolor="none", zorder=3))
            ax.text(x_right + radius * 0.62 + 0.18, cy, f"{pct:g}%", ha="left", va="center",
                    fontsize=legend_fontsize, color="#1A1A1A")
        x_right = x_right + radius * 0.62 + 1.05

    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_xlim(-1.05, x_right)
    ax.set_ylim(-(nrows - 1) - 0.55, 0.78)
    return ax


# --------------------------------------------------------------------------- #
# 两组子母图（父级枢纽饼 + 子级外挂条）
# --------------------------------------------------------------------------- #
def make_parent_child(
    ax: Axes,
    parents: Sequence[tuple[str, float]],
    children: dict[str, Sequence[tuple[str, float]]],
    *,
    colors: Sequence[str] | None = None,
    hub_radius: float = 0.90,
    bar_x: float = 2.35,
    bar_width: float = 1.05,
    bar_gap: float = 0.42,
    curve_alpha: float = 0.45,
    fontsize: float = 8.2,
    pct_fmt: str = "{:.1f}%",
) -> Axes:
    """两组子母图：中间一个父级饼，左右各挂一组的子级条形，用贝塞尔曲线连回父级扇区。

    父级饼只画**一份**（各类占比），左右两组的子级分别挂在父级扇区的对应一侧。
    部分 BI 卡片会把同一个父级饼画两遍、左右各一份，纯属重复，这里不照搬。

    Args:
        ax: 目标 Axes。
        parents: ``[(父级名, 数值), ...]``，本函数按左、右各一组处理，最多 2 个。
        children: ``{父级名: [(子级名, 数值), ...]}``。
        colors: 父级配色，长度 = 父级数。
        hub_radius: 父级饼半径。
        bar_x: 子级条形靠父级那一端的横坐标（绝对值）。
        bar_width: 条形长度所对应的数值范围由最大值自动换算，此参数是条形的总宽。
        bar_gap: 子级条形之间的纵向间隔。
        curve_alpha: 连接曲线的透明度。
        fontsize: 标签字号。
        pct_fmt: 百分比格式。

    Returns:
        传入的 ``Axes``。
    """
    from matplotlib.patches import PathPatch
    from matplotlib.path import Path as MPath

    if not 1 <= len(parents) <= 2:
        raise ValueError("parents 只支持 1 或 2 个（左、右各一组）")
    names = [p[0] for p in parents]
    values = np.array([float(p[1]) for p in parents])
    if np.any(values <= 0):
        raise ValueError("父级数值必须为正")
    for name in names:
        if name not in children or not children[name]:
            raise ValueError(f"父级 {name!r} 没有对应的子级数据")
        child_vals = np.array([v for _, v in children[name]], dtype=float)
        if np.any(child_vals < 0) or not np.all(np.isfinite(child_vals)):
            raise ValueError(f"{name!r} 的子级数值含负值或 NaN")

    palette = [str(c) for c in (colors or ROSE_CATEGORICAL)]
    total = values.sum()
    sweeps = 360.0 * values / total
    edges = 90.0 - np.concatenate([[0.0], np.cumsum(sweeps)])
    mids = (edges[:-1] + edges[1:]) / 2

    # 父级饼：一份，不重复画
    for i, name in enumerate(names):
        ax.add_patch(Wedge((0, 0), hub_radius, edges[i + 1], edges[i],
                           facecolor=palette[i % len(palette)],
                           edgecolor="white", linewidth=0.8, zorder=3))
        a = np.radians(mids[i])
        # 白字一旦溢出扇区就落在白底上、等于消失，所以标签短、位置靠里
        ax.text(0.46 * hub_radius * np.cos(a), 0.46 * hub_radius * np.sin(a),
                f"{name}\n{values[i]:,.0f} ({pct_fmt.format(values[i] / total * 100)})",
                ha="center", va="center", fontsize=fontsize - 0.2, color="white",
                linespacing=1.3, zorder=4)

    max_child = max(max(v for _, v in children[n]) for n in names)
    for i, name in enumerate(names):
        side = -1 if i == 0 else 1          # 第一组在左，第二组在右
        kids = children[name]
        kid_total = float(sum(v for _, v in kids)) or 1.0
        heights = bar_gap * (len(kids) - 1) / 2
        a = np.radians(mids[i])
        ax_pt = (hub_radius * np.cos(a), hub_radius * np.sin(a))
        for k, (kid, kval) in enumerate(kids):
            y = heights - k * bar_gap
            length = bar_width * float(kval) / max_child
            x0 = side * bar_x
            x1 = x0 + side * length
            ax.plot([min(x0, x1), max(x0, x1)], [y, y], color=palette[i % len(palette)],
                    linewidth=3.4, solid_capstyle="round", zorder=3)
            # 贝塞尔连回父级扇区外缘
            cx0, cy0 = ax_pt
            cx1, cy1 = x0, y
            verts = [(cx0, cy0),
                     (cx0 + side * abs(cx1 - cx0) * 0.45, cy0),
                     (cx1 - side * abs(cx1 - cx0) * 0.45, cy1),
                     (cx1, cy1)]
            ax.add_patch(PathPatch(MPath(verts, [MPath.MOVETO, MPath.CURVE4,
                                                 MPath.CURVE4, MPath.CURVE4]),
                                   facecolor="none", edgecolor="#9A9A9A",
                                   linewidth=0.6, alpha=curve_alpha, zorder=1))
            ax.text(x1 + side * 0.10, y,
                    f"{kid}  n={kval:g} ({pct_fmt.format(kval / kid_total * 100)})",
                    ha="left" if side > 0 else "right", va="center",
                    fontsize=fontsize, color="#1A1A1A", zorder=4)

    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_xlim(-bar_x - bar_width - 1.25, bar_x + bar_width + 1.25)
    ax.set_ylim(-max(1.35, bar_gap * (max(len(children[n]) for n in names) - 1) / 2 + 0.55),
                max(1.35, bar_gap * (max(len(children[n]) for n in names) - 1) / 2 + 0.55))
    return ax



# --------------------------------------------------------------------------- #
# 华夫饼图
# --------------------------------------------------------------------------- #
def make_waffle(
    ax: Axes,
    labels: Sequence[str],
    values: Any,
    *,
    rows: int = 10,
    cols: int = 10,
    colors: Sequence[str] | None = None,
    gap: float = 0.08,
    empty_color: str = "#E9E9E9",
    legend: bool = True,
    legend_fontsize: float = 8.2,
    legend_show_pct: bool = True,
    fontsize: float = 8.4,
) -> Axes:
    """华夫饼图：把整体切成 ``rows × cols`` 个格子，按比例上色。

    格子数固定（默认 100），所以**每格代表总量的 1/100**，而不是 1 个单位。
    各段的格子数用「最大余额法」取整，保证合计正好等于格子总数 —— 直接四舍五入
    会多出或少于 100 格，最后一格就空在那里，很显眼。

    Args:
        ax: 目标 Axes。
        labels: 类别名。
        values: 数值，非负。
        rows: 行数。
        cols: 列数。
        colors: 逐类别配色。
        gap: 格子之间的间隙（占格子边长的比例）。
        empty_color: 未填满时剩余格子的颜色。
        legend: 是否在右侧画图例。
        legend_fontsize: 图例字号。
        legend_show_pct: 图例是否附带百分比。
        fontsize: 图例数值字号。

    Returns:
        传入的 ``Axes``。
    """
    names, vals = _as_series(labels, values)
    total = vals.sum()
    cells = rows * cols
    palette = [str(c) for c in (colors or ROSE_CATEGORICAL)]
    if len(palette) < vals.size:
        palette = [palette[i % len(palette)] for i in range(vals.size)]

    raw = vals / total * cells
    counts = np.floor(raw).astype(int)
    short = cells - int(counts.sum())
    if short > 0:                                  # 最大余额法补齐余数
        order = np.argsort(-(raw - counts))
        counts[order[:short]] += 1

    order_idx = np.repeat(np.arange(vals.size), counts)
    for pos in range(cells):
        row, col = divmod(pos, cols)
        k = order_idx[pos] if pos < order_idx.size else -1
        face = palette[k] if k >= 0 else empty_color
        ax.add_patch(Rectangle((col + gap / 2, row + gap / 2), 1 - gap, 1 - gap,
                               facecolor=face, edgecolor="white", linewidth=0.6, zorder=3))

    if legend:
        handles = []
        for i, name in enumerate(names):
            text = f"{name}  {vals[i]:g}"
            if legend_show_pct:
                text += f" ({vals[i] / total * 100:.1f}%)"
            handles.append(Patch(facecolor=palette[i], edgecolor="none", label=text))
        ax.legend(handles=handles, loc="center left",
                  bbox_to_anchor=(cols + 0.30, rows / 2), bbox_transform=ax.transData,
                  frameon=False, fontsize=legend_fontsize, handlelength=1.1,
                  handleheight=0.85, labelspacing=0.6, handletextpad=0.6,
                  borderaxespad=0.0)

    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_xlim(-0.4, cols + 2.4)
    ax.set_ylim(-0.4, rows + 0.4)
    return ax


# --------------------------------------------------------------------------- #
# 靶心玫瑰图（角度 + 半径双通道）
# --------------------------------------------------------------------------- #
def make_bullseye_rose(
    ax: Axes,
    labels: Sequence[str],
    values: Any,
    *,
    colors: Sequence[str] | None = None,
    inner: float = 0.16,
    gap_deg: float = 1.4,
    rings: Sequence[float] = (0.25, 0.5, 0.75),
    fontsize: float = 8.2,
    label_fmt: str = "{name} {value:g}",
    guides: bool = True,
    limit: float | None = None,
) -> Axes:
    """靶心玫瑰图：``360°`` 整圈，**角度与半径同时正比于数值**。

    .. warning::
       双通道编码会把扇区面积按数值的三次方放大（角度 × 半径²）。数值差 2 倍时面积
       差 8 倍，读者容易高估大项的权重。数值全部标注在标签里，可缓解但不能消除。

    Args:
        ax: 目标 Axes。
        labels: 类别名。
        values: 整数数值，非负。
        colors: 逐扇区配色。
        inner: 内圈半径占比。
        gap_deg: 扇区白隙角度。
        rings: 参考圈的位置（相对最大半径），用于目测半径刻度。
        fontsize: 标签字号。
        label_fmt: 标签模板，可用 ``{name}``/``{value}``/``{pct}``。
        guides: 是否画同心参考圈。
        limit: 坐标范围；None 时自动留白。

    Returns:
        传入的 ``Axes``。
    """
    names, vals = _as_series(labels, values)
    n = vals.size
    total = vals.sum()
    palette = [str(c) for c in (colors or ROSE_CATEGORICAL)]
    if len(palette) < n:
        palette = [palette[i % len(palette)] for i in range(n)]

    sweeps = 360.0 * vals / total
    edges = 90.0 - np.concatenate([[0.0], np.cumsum(sweeps)])

    if guides:
        for frac in rings:
            ax.add_patch(Circle((0, 0), frac, fill=False, linestyle=(0, (2.0, 3.0)),
                                linewidth=0.6, edgecolor="#CBD5E1", zorder=1))
    ax.add_patch(Circle((0, 0), 1.0, fill=False, linestyle=(0, (2.0, 3.0)),
                        linewidth=0.6, edgecolor="#CBD5E1", zorder=1))

    for i in range(n):
        r = inner + (1.0 - inner) * vals[i] / vals.max()
        ax.add_patch(Wedge((0, 0), r, edges[i + 1] + gap_deg / 2, edges[i] - gap_deg / 2,
                           width=r - inner, facecolor=palette[i],
                           edgecolor="white", linewidth=0.8, zorder=3))
        mid = np.radians((edges[i] + edges[i + 1]) / 2)
        ax.plot([r * np.cos(mid), 1.10 * np.cos(mid)],
                [r * np.sin(mid), 1.10 * np.sin(mid)],
                color="#9A9A9A", linewidth=0.45, solid_capstyle="round", zorder=2)
        ax.text(1.14 * np.cos(mid), 1.14 * np.sin(mid),
                label_fmt.format(name=names[i], value=vals[i],
                                 pct=f"{vals[i] / total * 100:.1f}"),
                ha="left" if np.cos(mid) > 0.12 else
                ("right" if np.cos(mid) < -0.12 else "center"),
                va="center", fontsize=fontsize, color="#1A1A1A", zorder=4)

    limit = 1.30 if limit is None else limit
    return _finish_axes(ax, limit)


# --------------------------------------------------------------------------- #
# 矩阵饼图（行列网格上的小饼）
# --------------------------------------------------------------------------- #
def make_pie_matrix(
    ax: Axes,
    row_labels: Sequence[str],
    col_labels: Sequence[str],
    matrix: Any,
    series_names: Sequence[str],
    *,
    radius: float = 0.38,
    colors: Sequence[str] | None = None,
    gap_deg: float = 0.0,
    edge_width: float = 0.4,
    row_fontsize: float = 8.4,
    col_fontsize: float = 8.4,
    legend: bool = True,
    legend_fontsize: float = 8.0,
) -> Axes:
    """矩阵饼图：行列网格上每格一个饼，角度表示该格的构成比例。

    Args:
        ax: 目标 Axes。
        row_labels: 行标签（自上而下）。
        col_labels: 列标签（自左向右）。
        matrix: ``(n_row, n_col, n_series)``。
        series_names: 构成项名称。
        radius: 饼的半径（格子边长为 1）。
        colors: 构成项配色。
        gap_deg: 扇区白隙角度。
        edge_width: 扇区描边宽度。
        row_fontsize: 行标签字号。
        col_fontsize: 列标签字号。
        legend: 是否在右侧画图例。
        legend_fontsize: 图例字号。

    Returns:
        传入的 ``Axes``。
    """
    data = np.asarray(matrix, dtype=float)
    if data.ndim != 3:
        raise ValueError(f"matrix 需为三维 (行×列×构成项)，收到 {data.ndim} 维")
    if data.shape[:2] != (len(row_labels), len(col_labels)):
        raise ValueError(f"matrix 前两维 {data.shape[:2]} 与标签数 "
                         f"({len(row_labels)}, {len(col_labels)}) 不一致")
    if data.shape[2] != len(series_names):
        raise ValueError(f"matrix 第三维 {data.shape[2]} 与 series_names 数目不一致")
    if not np.all(np.isfinite(data)) or np.any(data < 0):
        raise ValueError("matrix 含 NaN/inf 或负值")
    if np.any(data.sum(axis=2) <= 0):
        raise ValueError("存在全为 0 的格子，无法确定扇区")

    palette = [str(c) for c in (colors or ROSE_CATEGORICAL)]
    if len(palette) < data.shape[2]:
        raise ValueError(f"colors 只有 {len(palette)} 项，少于构成项数 {data.shape[2]}")

    nrows, ncols = data.shape[:2]
    for r in range(nrows):
        for c in range(ncols):
            total = data[r, c].sum()
            angle = 90.0
            for k in range(data.shape[2]):
                share = data[r, c, k] / total
                if share <= 0:
                    continue
                sweep = 360.0 * share
                ax.add_patch(Wedge((c, -r), radius, angle - sweep + gap_deg / 2,
                                   angle - gap_deg / 2, facecolor=palette[k],
                                   edgecolor="white", linewidth=edge_width, zorder=3))
                angle -= sweep

    for r, label in enumerate(row_labels):
        ax.text(-radius - 0.16, -r, str(label), ha="right", va="center",
                fontsize=row_fontsize, color="#1A1A1A")
    for c, label in enumerate(col_labels):
        ax.text(c, -(nrows - 1) - radius - 0.16, str(label), ha="center", va="top",
                fontsize=col_fontsize, color="#1A1A1A")

    if legend:
        handles = [Patch(facecolor=palette[k], edgecolor="none", label=str(series_names[k]))
                   for k in range(data.shape[2])]
        ax.legend(handles=handles, loc="center left",
                  bbox_to_anchor=(ncols - 0.55, -(nrows - 1) / 2),
                  bbox_transform=ax.transData, frameon=False, fontsize=legend_fontsize,
                  handlelength=1.1, handleheight=0.85, labelspacing=0.6,
                  handletextpad=0.6, borderaxespad=0.0)

    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_xlim(-0.95, ncols + 1.05)
    ax.set_ylim(-(nrows - 1) - 0.62, 0.55)
    return ax


# --------------------------------------------------------------------------- #
# 子母饼图（主饼 + 展开的副饼）
# --------------------------------------------------------------------------- #
def make_sub_pie(
    ax: Axes,
    labels: Sequence[str],
    values: Any,
    focus: str,
    sub_labels: Sequence[str],
    sub_values: Any,
    *,
    colors: Sequence[str] | None = None,
    sub_colors: Sequence[str] | None = None,
    main_radius: float = 1.0,
    sub_radius: float = 0.50,
    sub_center: tuple[float, float] = (2.15, 0.0),
    gap_deg: float = 0.8,
    fontsize: float = 8.2,
    sub_fontsize: float = 7.0,
    pct_fmt: str = "{:.1f}%",
) -> Axes:
    """子母饼图：左侧主饼里的一块切出来，用虚线接到右侧的副饼再细分。

    ``focus`` 指定的那一块会在主饼里高亮描边，虚线从它的两条边引到副饼。
    副饼按自己的合计独立归一化 —— 注意副饼各项之和**不一定**等于主饼该块的值，
    对不上时应回到数据源核对，而不是让图去凑。

    Args:
        ax: 目标 Axes。
        labels: 主饼类别名。
        values: 主饼数值，非负。
        focus: 需要展开的那一块（必须是 ``labels`` 里的名字）。
        sub_labels: 副饼类别名。
        sub_values: 副饼数值，非负。
        colors: 主饼配色。
        sub_colors: 副饼配色。
        main_radius: 主饼半径。
        sub_radius: 副饼半径。
        sub_center: 副饼圆心坐标。
        gap_deg: 扇区白隙角度。
        fontsize: 主饼标签字号。
        sub_fontsize: 副饼标签字号。
        pct_fmt: 百分比格式。

    Returns:
        传入的 ``Axes``。
    """
    names, vals = _as_series(labels, values)
    sub_names, sub_vals = _as_series(sub_labels, sub_values)
    if focus not in names:
        raise ValueError(f"focus={focus!r} 不在主饼类别里")
    f = names.index(focus)

    palette = [str(c) for c in (colors or ROSE_CATEGORICAL)]
    if len(palette) < vals.size:
        palette = [palette[i % len(palette)] for i in range(vals.size)]
    sub_pal = [str(c) for c in (sub_colors or ROSE_CATEGORICAL)]
    if len(sub_pal) < sub_vals.size:
        sub_pal = [sub_pal[i % len(sub_pal)] for i in range(sub_vals.size)]

    total = vals.sum()
    sweeps = 360.0 * vals / total
    edges = 90.0 - np.concatenate([[0.0], np.cumsum(sweeps)])

    for i in range(vals.size):
        ax.add_patch(Wedge((0, 0), main_radius, edges[i + 1] + gap_deg / 2,
                           edges[i] - gap_deg / 2, facecolor=palette[i],
                           edgecolor="white", linewidth=0.8, zorder=3))
        mid = np.radians((edges[i] + edges[i + 1]) / 2)
        ax.plot([main_radius * np.cos(mid), 1.10 * np.cos(mid)],
                [main_radius * np.sin(mid), 1.10 * np.sin(mid)],
                color="#9A9A9A", linewidth=0.4, solid_capstyle="round", zorder=2)
        ax.text(1.14 * np.cos(mid), 1.14 * np.sin(mid),
                f"{names[i]} {vals[i]:g} ({pct_fmt.format(vals[i] / total * 100)})",
                ha="left" if np.cos(mid) > 0.15 else
                ("right" if np.cos(mid) < -0.15 else "center"),
                va="center", fontsize=fontsize, color="#1A1A1A", zorder=4)

    # 副饼
    cx, cy = sub_center
    sub_total = sub_vals.sum()
    sub_sweeps = 360.0 * sub_vals / sub_total
    sub_edges = 90.0 - np.concatenate([[0.0], np.cumsum(sub_sweeps)])
    for k in range(sub_vals.size):
        ax.add_patch(Wedge((cx, cy), sub_radius, sub_edges[k + 1] + gap_deg / 2,
                           sub_edges[k] - gap_deg / 2, facecolor=sub_pal[k],
                           edgecolor="white", linewidth=0.6, zorder=3))
        if sub_vals[k] <= 0:            # 0 值扇区不画标签，否则会挤在相邻扇区上
            continue
        mid = np.radians((sub_edges[k] + sub_edges[k + 1]) / 2)
        ax.text(cx + 0.62 * sub_radius * np.cos(mid), cy + 0.62 * sub_radius * np.sin(mid),
                f"{sub_names[k]}", ha="center", va="center",
                fontsize=sub_fontsize, color="white", zorder=4)

    # 虚线：从主饼那一块的两条边引到副饼的上下切点
    for ang, dy in ((edges[f], +1), (edges[f + 1], -1)):
        a = np.radians(ang)
        ax.plot([main_radius * np.cos(a), cx],
                [main_radius * np.sin(a), cy + dy * sub_radius],
                color="#8A8A8A", linewidth=0.7, linestyle=(0, (3.0, 3.0)),
                zorder=1)

    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_xlim(-1.35, cx + sub_radius + 0.55)
    ax.set_ylim(-1.30, 1.30)
    return ax
