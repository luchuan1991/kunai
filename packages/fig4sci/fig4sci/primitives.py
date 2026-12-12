"""版式图元：张量块、图例盒、分段标尺、母线箭头。

对应改造项 R10 / R6 / R5 / R9。与 ``layout.panel_card`` 同一套设计契约：

- 颜色只取 :data:`fig4sci.style.PASTEL_SEMANTIC`，不传真彩色；
- 描边统一 0.5–0.8 pt，靠线重与线型表达层级，不用阴影；
- 图例/标尺的尺寸跟**图的物理尺寸**走（点值换算成 axes 比例），不跟数据坐标走，
  否则换一个 ``xlim`` 图例就变形了。
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from matplotlib.path import Path
from matplotlib.text import Text

from .style import PASTEL_SEMANTIC

#: 图元描边默认宽度（pt）
EDGE_WIDTH = 0.55

#: 图例盒默认内边距（相对行高的倍数）
LEGEND_PAD = 0.30


def _default_edge(linewidth: float | None = None) -> float:
    return EDGE_WIDTH if linewidth is None else linewidth


def _font_size(size: float | None, level: float = 1.0) -> float:
    """把 None 解析成当前样式的基准字号（可乘层级系数）。"""
    base = mpl.rcParams["font.size"]
    return float(base) * level if size is None else float(size)


# --------------------------------------------------------------------------- #
# R10 张量块
# --------------------------------------------------------------------------- #
def tensor_block(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    n: int = 3,
    depth_x: float | None = None,
    depth_y: float | None = None,
    fill: str = "#FFFFFF",
    edgecolor: str | None = None,
    linewidth: float | None = None,
    dims: str | None = None,
    dims_size: float | None = None,
    dims_offset: float = 0.10,
    zorder: float = 3.0,
    transform: Any = None,
) -> list[FancyBboxPatch]:
    """画叠片张量块（特征图 / 权重堆），后片先画。

    顶刊配图里「叠片」是特征图的标准形状，读者学一次就能全图复用；斜向偏移量固定，
    不同面板的张量块看起来才是同一类东西。

    Args:
        ax: 目标 Axes。
        x, y: 最前一片（正面）的左下角。
        w, h: 单片的宽高。
        n: 片数，1 表示单块。
        depth_x, depth_y: 相邻两片的水平/垂直偏移；None 取 ``0.16*w`` / ``0.14*h``。
        fill: 片的填充色，默认白（内嵌在彩色卡片里最干净）。
        edgecolor: 描边色；None 取 ``PASTEL_SEMANTIC["edge"]``。
        linewidth: 描边线宽；None 取 0.55 pt。
        dims: 维度标注（如 ``"H × W × C"``），画在正面下缘之外。
        dims_size: 标注字号；None 取基准字号的 0.75。
        dims_offset: 标注距正面下缘的比例（按 ``h`` 折算）。
        zorder: 最前一片的层级，后片依次递减。
        transform: 坐标变换；None 用 ``ax.transData``。

    Returns:
        从后到前的 patch 列表（末位是最前面的那片，后续连线应对它取边）。

    Examples:
        >>> fig, ax = plt.subplots()
        >>> ax.set_xlim(0, 10); ax.set_ylim(0, 10)
        >>> faces = tensor_block(ax, 1, 3, 3, 4, n=3, dims="H × W × C")
        >>> len(faces)
        3
    """
    if n < 1:
        raise ValueError(f"n 至少为 1，收到 {n}")
    if w <= 0 or h <= 0:
        raise ValueError(f"张量块宽高必须为正数，收到 w={w}, h={h}")

    edgecolor = edgecolor or PASTEL_SEMANTIC["edge"]
    linewidth = _default_edge(linewidth)
    depth_x = 0.16 * w if depth_x is None else depth_x
    depth_y = 0.14 * h if depth_y is None else depth_y
    tf = transform if transform is not None else ax.transData

    faces: list[FancyBboxPatch] = []
    for i in range(n - 1, -1, -1):
        patch = FancyBboxPatch(
            (x + i * depth_x, y + i * depth_y),
            w,
            h,
            boxstyle="round,pad=0,rounding_size=" + f"{min(w, h) * 0.06:.4g}",
            linewidth=linewidth,
            edgecolor=edgecolor,
            facecolor=fill,
            transform=tf,
            zorder=zorder + (n - 1 - i),
            mutation_aspect=1.0,
        )
        ax.add_patch(patch)
        faces.append(patch)

    if dims:
        ax.text(
            x,
            y - h * dims_offset,
            dims,
            ha="left",
            va="top",
            fontsize=_font_size(dims_size, 0.75),
            color=mpl.rcParams["text.color"],
            transform=tf,
            zorder=zorder + n + 1,
        )
    return faces


# --------------------------------------------------------------------------- #
# R6 图例盒 / 符号表
# --------------------------------------------------------------------------- #
def legend_box(
    ax: plt.Axes,
    items: Sequence[tuple[str, str]],
    *,
    loc: str = "lower right",
    x: float | None = None,
    y: float | None = None,
    width: float = 0.34,
    cols: int = 1,
    fontsize: float | None = None,
    glyph_size: float | None = None,
    title: str | None = None,
    fill: str | None = None,
    edgecolor: str | None = None,
    linewidth: float | None = None,
    column_gap: float = 0.05,
    box_pad: float = 0.006,
    zorder: float = 6.0,
) -> tuple[FancyBboxPatch, list[Text]]:
    """画图内图例盒：一行「符号 + 释义」，自动按行高撑开容器。

    这是让图**脱离正文可读**的关键件——算符（⊕/⊗）、状态（冻结/可训练）、
    模块色卡、线型含义都放这里，而不是塞进数据面板。

    尺寸按**点值**换算成 axes 比例，所以换 ``xlim`` 不会把图例拉变形。

    Args:
        ax: 目标 Axes。
        items: ``[(符号, 释义), ...]``；符号可以是 ``"$\\oplus$"`` 这类 mathtext。
        loc: ``"lower right"`` / ``"lower left"`` / ``"upper right"`` / ``"upper left"`` /
            ``"lower center"`` / ``"upper center"``；给了 ``x``/``y`` 时忽略。
        x, y: 容器左下角（axes 比例），显式给定时优先于 ``loc``。
        width: 容器宽度（axes 比例）。
        cols: 列数；多列时按列优先排布。
        fontsize: 释义字号；None 取基准字号的 0.75。
        glyph_size: 符号字号；None 取 ``fontsize * 1.2``。
        title: 容器顶部标题；None 不画。
        fill: 容器填充；None 取 ``PASTEL_SEMANTIC["paper"]``。
        edgecolor: 描边色；None 取 ``PASTEL_SEMANTIC["edge"]``。
        linewidth: 描边线宽；None 取 0.5 pt。
        column_gap: 列间距（axes 比例，按容器宽度折算）。
        box_pad: 容器距 axes 边缘的留白（axes 比例）。
        zorder: 容器层级，文字自动取 ``zorder + 1``。

    Returns:
        ``(patch, texts)``，``texts`` 为 ``[符号1, 释义1, 符号2, 释义2, ...]``。

    Examples:
        >>> fig, ax = plt.subplots()
        >>> box, texts = legend_box(ax, [(r"$\\oplus$", "add"), ("---", "95% CI")])
        >>> len(texts)
        4
    """
    if not items:
        raise ValueError("items 不能为空")
    if cols < 1:
        raise ValueError(f"cols 至少为 1，收到 {cols}")
    if not 0.05 <= width <= 1.0:
        raise ValueError(f"width 应在 (0.05, 1.0]，收到 {width}")

    fontsize = _font_size(fontsize, 0.75)
    glyph_size = fontsize * 1.2 if glyph_size is None else glyph_size
    fill = fill or PASTEL_SEMANTIC["paper"]
    edgecolor = edgecolor or PASTEL_SEMANTIC["edge"]
    linewidth = _default_edge(linewidth) if linewidth is None else linewidth

    # 行高按点值换算成 axes 高度比例；再换算成宽度比例要用到 axes 的物理宽高比
    fig = ax.figure
    bbox = ax.get_position()
    ax_w_in = bbox.width * fig.get_size_inches()[0]
    ax_h_in = bbox.height * fig.get_size_inches()[1]
    row_h_frac = fontsize * 1.7 / 72.0 / ax_h_in  # 行高（axes 高度比例）

    rows = math.ceil(len(items) / cols)
    extra_rows = 1 if title else 0
    height = (rows + extra_rows) * row_h_frac + 2 * LEGEND_PAD * row_h_frac
    if height > 0.95:
        raise ValueError(
            f"图例盒需要 {height:.2f} 的 axes 高度（{rows + extra_rows} 行），超过 0.95 会溢出去压住相邻面板。"
            "请加高承载它的 axes、减少 cols，或把图例单独放到一条底部窄 axes 上。"
        )

    if x is None or y is None:
        vertical, horizontal = loc.split()
        y0 = box_pad if vertical == "lower" else 1 - height - box_pad
        if horizontal == "left":
            x0 = box_pad
        elif horizontal == "right":
            x0 = 1 - width - box_pad
        else:
            x0 = (1 - width) / 2
    else:
        x0, y0 = x, y

    patch = FancyBboxPatch(
        (x0, y0),
        width,
        height,
        boxstyle=f"round,pad=0,rounding_size={row_h_frac * 0.8:.4g}",
        linewidth=linewidth,
        edgecolor=edgecolor,
        facecolor=fill,
        transform=ax.transAxes,
        zorder=zorder,
        mutation_aspect=1.0,
        clip_on=False,
    )
    ax.add_patch(patch)

    texts: list[Text] = []
    inner_pad = box_pad + LEGEND_PAD * row_h_frac
    col_w = (width - 2 * inner_pad - (cols - 1) * column_gap) / cols
    glyph_w = min(col_w * 0.34, glyph_size * 1.6 / 72.0 / ax_w_in)

    top = y0 + height - inner_pad
    if title:
        texts.append(
            ax.text(
                x0 + inner_pad,
                top,
                title,
                ha="left",
                va="top",
                fontsize=fontsize,
                fontweight="bold",
                transform=ax.transAxes,
                zorder=zorder + 1,
                clip_on=False,
            )
        )
        top -= row_h_frac

    for index, (glyph, meaning) in enumerate(items):
        col = index // rows
        row = index % rows
        cx = x0 + inner_pad + col * (col_w + column_gap)
        cy = top - (row + 0.5) * row_h_frac
        texts.append(
            ax.text(
                cx + glyph_w / 2,
                cy,
                glyph,
                ha="center",
                va="center",
                fontsize=glyph_size,
                transform=ax.transAxes,
                zorder=zorder + 1,
                clip_on=False,
            )
        )
        texts.append(
            ax.text(
                cx + glyph_w * 1.15,
                cy,
                meaning,
                ha="left",
                va="center",
                fontsize=fontsize,
                color=PASTEL_SEMANTIC["ink_muted"],
                transform=ax.transAxes,
                zorder=zorder + 1,
                clip_on=False,
            )
        )
    return patch, texts


def symbol_table(
    ax: plt.Axes,
    rows: Sequence[tuple[str, str]],
    *,
    title: str = "Symbols",
    **kwargs: Any,
) -> tuple[FancyBboxPatch, list[Text]]:
    """图内符号表：:func:`legend_box` 带标题的语义化别名。"""
    kwargs.setdefault("width", 0.42)
    return legend_box(ax, rows, title=title, **kwargs)


# --------------------------------------------------------------------------- #
# R5 分段标尺
# --------------------------------------------------------------------------- #
def stage_ruler(
    ax: plt.Axes,
    segments: Sequence[tuple[float, float, str]],
    y: float = 0.0,
    *,
    tick: float | None = None,
    label_gap: float | None = None,
    label_size: float | None = None,
    color: str | None = None,
    linewidth: float = 0.8,
    zorder: float = 5.0,
    transform: Any = None,
) -> dict[str, list[Any]]:
    """底部分段标尺：把阶段名从方框里搬到图外。

    主干因此能画大——这是「底部分段标尺」的全部价值，不是装饰。

    Args:
        ax: 目标 Axes。
        segments: ``[(x0, x1, 名称), ...]``，按顺序铺满，段间边界自动打刻点。
        y: 基准线高度（数据坐标）。
        tick: 刻点半高；None 取全宽的 0.7%。
        label_gap: 段名距基准线的距离；None 取全高的 1.6%。
        label_size: 段名字号；None 取基准字号的 0.77。
        color: 线与字颜色；None 取 ``PASTEL_SEMANTIC["ink"]``。
        linewidth: 基准线宽。
        zorder: 艺术家层级。
        transform: 坐标变换；None 用 ``ax.transData``。

    Returns:
        ``{"line": [...], "ticks": [...], "labels": [...]}``。

    Examples:
        >>> fig, ax = plt.subplots()
        >>> ax.set_xlim(0, 100); ax.set_ylim(0, 50)
        >>> ruler = stage_ruler(ax, [(0, 40, "Pre"), (40, 100, "Model")])
        >>> len(ruler["labels"])
        2
    """
    if not segments:
        raise ValueError("segments 不能为空")
    x_lo = min(seg[0] for seg in segments)
    x_hi = max(seg[1] for seg in segments)
    y_lo, y_hi = ax.get_ylim()
    span_x, span_y = x_hi - x_lo, y_hi - y_lo
    tick = 0.007 * span_x if tick is None else tick
    label_gap = 0.016 * span_y if label_gap is None else label_gap
    label_size = _font_size(label_size, 0.77)
    color = color or PASTEL_SEMANTIC["ink"]
    tf = transform if transform is not None else ax.transData

    line = ax.plot(
        [x_lo, x_hi],
        [y, y],
        color=color,
        lw=linewidth,
        zorder=zorder,
        transform=tf,
        solid_capstyle="butt",
    )

    bounds = [segments[0][0]] + [seg[1] for seg in segments]
    ticks = [
        ax.plot(
            [xb, xb],
            [y - tick, y + tick],
            color=color,
            lw=linewidth,
            zorder=zorder,
            transform=tf,
            solid_capstyle="butt",
        )[0]
        for xb in bounds
    ]
    labels = [
        ax.text(
            (x0 + x1) / 2,
            y - label_gap,
            name,
            ha="center",
            va="top",
            fontsize=label_size,
            color=PASTEL_SEMANTIC["ink_muted"],
            transform=tf,
            zorder=zorder + 1,
        )
        for x0, x1, name in segments
    ]
    return {"line": line, "ticks": ticks, "labels": labels}


# --------------------------------------------------------------------------- #
# R9 母线箭头
# --------------------------------------------------------------------------- #
def bus_arrow(
    ax: plt.Axes,
    start: tuple[float, float],
    end: tuple[float, float],
    *,
    rad: float = -0.22,
    color: str | None = None,
    linewidth: float = 1.5,
    mutation_scale: float = 7.5,
    label: str | None = None,
    label_size: float | None = None,
    label_offset: float = 0.02,
    zorder: float = 7.0,
    transform: Any = None,
) -> FancyArrowPatch:
    """跨面板母线：一条粗箭头把一列连到另一列，替代每框之间的细连线。

    Args:
        ax: 目标 Axes。
        start, end: 起点与终点（数据坐标）。
        rad: 弧的弯曲度，负值向上绕行（默认 -0.22，走卡片上方通道）。
        color: 箭头颜色；None 取 ``PASTEL_SEMANTIC["ours"]``（主干用强调色）。
        linewidth: 线宽，默认 1.5（明显粗于流程细箭头 0.9）。
        mutation_scale: 箭头头部大小。
        label: 母线标注（如 ``"shared embedding"``）。
        label_size: 标注字号；None 取基准字号的 0.75（0.71 在 7 pt 基准下会掉到 4.97 pt）。
        label_offset: 标注相对中点的纵向偏移（数据坐标）。
        zorder: 层级。
        transform: 坐标变换；None 用 ``ax.transData``。

    Returns:
        箭头 patch。

    Examples:
        >>> fig, ax = plt.subplots()
        >>> ax.set_xlim(0, 100); ax.set_ylim(0, 50)
        >>> arrow = bus_arrow(ax, (10, 40), (90, 40), label="shared")
    """
    tf = transform if transform is not None else ax.transData
    color = color or PASTEL_SEMANTIC["ours"]
    patch = FancyArrowPatch(
        start,
        end,
        arrowstyle="-|>",
        mutation_scale=mutation_scale,
        linewidth=linewidth,
        color=color,
        connectionstyle=f"arc3,rad={rad}",
        shrinkA=0,
        shrinkB=0,
        transform=tf,
        zorder=zorder,
    )
    ax.add_patch(patch)

    if label:
        y_lo, y_hi = ax.get_ylim()
        chord = math.hypot(end[0] - start[0], end[1] - start[1])
        apex = (start[1] + end[1]) / 2 + abs(rad) * chord * 0.5  # 弧顶高度
        mx = (start[0] + end[0]) / 2
        my = apex + label_offset * (y_hi - y_lo) + label_offset
        ax.text(
            mx,
            my,
            label,
            ha="center",
            va="bottom",
            fontsize=_font_size(label_size, 0.75),
            color=color,
            transform=tf,
            zorder=zorder + 1,
        )
    return patch


# --------------------------------------------------------------------------- #
# R7 胶囊标签与语义注释
# --------------------------------------------------------------------------- #
#: 失败标记（叉）与成立标记（勾）的路径；用 Path 而不是字形，
#: 因为 Arial 缺 ✓/✗ 这类符号，换机器就会掉字形。
_MARK_PATHS = {
    "fail": Path(
        [[0.0, 0.0], [1.0, 1.0], [0.0, 1.0], [1.0, 0.0]],
        [Path.MOVETO, Path.LINETO, Path.MOVETO, Path.LINETO],
    ),
    "ok": Path(
        [[0.05, 0.55], [0.38, 0.10], [1.0, 1.05]],
        [Path.MOVETO, Path.LINETO, Path.LINETO],
    ),
}


#: 语气 → (填充, 描边, 文字)
def _tone_colors(tone: str) -> tuple[str, str, str]:
    tones = {
        "neutral": (PASTEL_SEMANTIC["container"], PASTEL_SEMANTIC["edge"], PASTEL_SEMANTIC["ink"]),
        "ours": (PASTEL_SEMANTIC["data"], PASTEL_SEMANTIC["ours"], PASTEL_SEMANTIC["ours"]),
        "warn": (PASTEL_SEMANTIC["paper"], PASTEL_SEMANTIC["warn"], PASTEL_SEMANTIC["warn"]),
        "ok": (PASTEL_SEMANTIC["paper"], PASTEL_SEMANTIC["ok"], PASTEL_SEMANTIC["ok"]),
    }
    if tone not in tones:
        raise ValueError(f"tone 只接受 {', '.join(tones)}，收到 {tone!r}")
    return tones[tone]


def pill_badge(
    ax: plt.Axes,
    x: float,
    y: float,
    text: str,
    *,
    tone: str = "neutral",
    fontsize: float | None = None,
    pad_x: float = 1.22,
    pad_y: float = 1.55,
    linewidth: float = 0.5,
    ha: str = "center",
    va: str = "center",
    zorder: float = 11.0,
    transform: Any = None,
) -> tuple[FancyBboxPatch, Text]:
    """胶囊标签：把一句结论词放进浅色圆角胶囊，比裸文字更容易扫到。

    胶囊尺寸由文字实测 bbox × 内边距得来，所以换字号、换语言都不会露边或撑爆。

    Args:
        ax: 目标 Axes。
        x, y: 文字锚点。
        text: 标签文字，如 ``"AUROC 0.93"``、``"supported"``。
        tone: ``"neutral"`` / ``"ours"`` / ``"warn"`` / ``"ok"``，决定填充与文字色。
        fontsize: 字号；None 取基准字号。
        pad_x, pad_y: 相对文字 bbox 的内边距倍数。
        linewidth: 描边线宽。
        ha, va: 文字对齐；胶囊始终按 bbox 居中包住。
        zorder: 胶囊层级，文字自动取 ``zorder + 1``。
        transform: 坐标变换；None 用 ``ax.transData``。

    Returns:
        ``(patch, text)``。

    Examples:
        >>> fig, ax = plt.subplots()
        >>> badge, label = pill_badge(ax, 0.5, 0.5, "supported", tone="ok")
        >>> label.get_text()
        'supported'
    """
    fill, edge, ink = _tone_colors(tone)
    tf = transform if transform is not None else ax.transData
    size = _font_size(fontsize)

    label = ax.text(
        x, y, text, ha=ha, va=va, fontsize=size, color=ink, transform=tf, zorder=zorder + 1
    )
    fig = ax.figure
    if not hasattr(fig.canvas, "get_renderer"):
        fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    bbox = label.get_window_extent(renderer).transformed(tf.inverted())
    w, h = bbox.width * pad_x, bbox.height * pad_y
    cx, cy = (bbox.x0 + bbox.x1) / 2, (bbox.y0 + bbox.y1) / 2

    patch = FancyBboxPatch(
        (cx - w / 2, cy - h / 2),
        w,
        h,
        boxstyle=f"round,pad=0,rounding_size={h * 0.42:.4g}",
        linewidth=linewidth,
        edgecolor=edge,
        facecolor=fill,
        transform=tf,
        zorder=zorder,
        mutation_aspect=1.0,
    )
    ax.add_patch(patch)
    return patch, label


def ink_annotation(
    ax: plt.Axes,
    xy: tuple[float, float],
    text: str,
    *,
    kind: str = "fail",
    marker: bool = True,
    fontsize: float | None = None,
    marker_size: float | None = None,
    text_offset: float = 4.5,
    arrow_from: tuple[float, float] | None = None,
    arrow_rad: float = 0.0,
    linewidth: float = 0.9,
    ha: str = "left",
    zorder: float = 9.0,
    transform: Any = None,
) -> dict[str, Any]:
    """语义注释：红=失败/拒绝、绿=成立/通过，配同一色的标记与箭头。

    颜色只能来自 ``PASTEL_SEMANTIC["warn"/"ok"]``，不接受任意色值——否则"红色"
    在不同图里含义不同，正是语料里刻意避免的事。

    Args:
        ax: 目标 Axes。
        xy: 标记位置（数据坐标）。``marker=False`` 时作为文字起点。
        text: 注释文字，如 ``"stale lesion"``、``"n.s."``。
        kind: ``"fail"`` 或 ``"ok"``。
        marker: 是否画叉/勾标记。
        fontsize: 文字字号；None 取基准字号的 0.75。
        marker_size: 标记大小（pt）；None 取字号 × 0.9。
        text_offset: 文字相对标记的偏移（pt）。
        arrow_from: 给定则从该点向 ``xy`` 画同色箭头。
        arrow_rad: 箭头弯曲度。
        linewidth: 箭头线宽。
        ha: 文字水平对齐。
        zorder: 层级。
        transform: 坐标变换；None 用 ``ax.transData``。

    Returns:
        ``{"marker": 艺术家或 None, "text": Text, "arrow": patch 或 None}``。

    Examples:
        >>> fig, ax = plt.subplots()
        >>> parts = ink_annotation(ax, (1, 1), "rejected", kind="fail")
        >>> parts["text"].get_text()
        'rejected'
    """
    if kind not in ("fail", "ok"):
        raise ValueError(f"kind 只接受 'fail' 或 'ok'，收到 {kind!r}")
    color = PASTEL_SEMANTIC["warn"] if kind == "fail" else PASTEL_SEMANTIC["ok"]
    tf = transform if transform is not None else ax.transData
    size = _font_size(fontsize, 0.75)
    marker_size = size * 0.9 if marker_size is None else marker_size

    marker_artist = None
    if marker:
        marker_artist = ax.plot(
            [xy[0]],
            [xy[1]],
            marker=_MARK_PATHS[kind],
            markersize=marker_size,
            markeredgewidth=linewidth,
            color=color,
            linestyle="none",
            transform=tf,
            zorder=zorder,
        )[0]

    text_artist = ax.annotate(
        text,
        xy=xy,
        xytext=(text_offset if marker else 0.0, 0.0),
        textcoords="offset points",
        ha=ha,
        va="center",
        fontsize=size,
        color=color,
        annotation_clip=False,
        zorder=zorder + 1,
    )
    if marker is False and transform is not None:  # 非数据坐标时 annotate 需同一变换
        text_artist.set_transform(tf)

    arrow = None
    if arrow_from is not None:
        arrow = FancyArrowPatch(
            arrow_from,
            xy,
            arrowstyle="-|>",
            mutation_scale=6.0,
            linewidth=linewidth,
            color=color,
            connectionstyle=f"arc3,rad={arrow_rad}",
            shrinkA=0,
            shrinkB=0,
            transform=tf,
            zorder=zorder - 1,
        )
        ax.add_patch(arrow)

    return {"marker": marker_artist, "text": text_artist, "arrow": arrow}


# --------------------------------------------------------------------------- #
# R8 缩放框
# --------------------------------------------------------------------------- #
def _rect_edge_point(
    rect: tuple[float, float, float, float], toward: tuple[float, float]
) -> tuple[float, float]:
    """取矩形朝向目标点时该走的边中点（左右为主，其次上下）。"""
    x, y, w, h = rect
    cx, cy = x + w / 2, y + h / 2
    dx, dy = toward[0] - cx, toward[1] - cy
    if abs(dx) * h >= abs(dy) * w:
        return (x + w, cy) if dx > 0 else (x, cy)
    return (cx, y + h) if dy > 0 else (cx, y)


def zoom_callout(
    ax: plt.Axes,
    src: tuple[float, float, float, float],
    dst: tuple[float, float, float, float],
    *,
    frames: bool | str | tuple[str, ...] = True,
    color: str | None = None,
    linewidth: float = 0.8,
    dashes: tuple[float, float] = (3.0, 2.0),
    expand: float = 0.0,
    zorder: float = 6.0,
    transform: Any = None,
) -> dict[str, Any]:
    """缩放框：虚线框住主体里的局部，再用虚线牵到旁边的放大卡片。

    对应语料里的固定动作——主干只画骨架，细节靠虚线框引到边角，避免主干拥挤。

    Args:
        ax: 目标 Axes。
        src, dst: ``(x, y, w, h)``，源区域与放大卡片的矩形（数据坐标）。
        frames: 给哪些矩形加虚线边框：``True``（两个）、``False``（都不加）、
            ``"src"`` / ``"dst"`` / ``("src", "dst")``。放大卡片本身用
            ``panel_card(style="dashed")`` 画过边框时传 ``"src"``，避免双框。
        color: 线色；None 取 ``PASTEL_SEMANTIC["edge"]``。
        linewidth: 线宽。
        dashes: 虚线节距。
        expand: 边框向外扩张量（数据单位），0 表示贴边。
        zorder: 层级。
        transform: 坐标变换；None 用 ``ax.transData``。

    Returns:
        ``{"connector": patch, "frames": [patch, patch]}``。

    Examples:
        >>> fig, ax = plt.subplots()
        >>> ax.set_xlim(0, 10); ax.set_ylim(0, 10)
        >>> parts = zoom_callout(ax, (1, 1, 2, 2), (5, 5, 3, 3))
        >>> len(parts["frames"])
        2
    """
    if src[2] <= 0 or src[3] <= 0 or dst[2] <= 0 or dst[3] <= 0:
        raise ValueError(f"缩放框宽高必须为正数，收到 src={src}, dst={dst}")
    color = color or PASTEL_SEMANTIC["edge"]
    tf = transform if transform is not None else ax.transData

    src_center = (src[0] + src[2] / 2, src[1] + src[3] / 2)
    dst_center = (dst[0] + dst[2] / 2, dst[1] + dst[3] / 2)
    start = _rect_edge_point(src, dst_center)
    end = _rect_edge_point(dst, src_center)

    connector = FancyArrowPatch(
        start,
        end,
        arrowstyle="-",
        linewidth=linewidth,
        color=color,
        linestyle=(0, dashes),
        shrinkA=0,
        shrinkB=0,
        transform=tf,
        zorder=zorder,
        clip_on=False,          # 连接线常跨出本 axes（缩放卡片可能在另一块画布上）
    )
    ax.add_patch(connector)

    if isinstance(frames, bool):
        wanted = {"src", "dst"} if frames else set()
    elif isinstance(frames, str):
        wanted = {frames}
    else:
        wanted = set(frames)
    unknown = wanted - {"src", "dst"}
    if unknown:
        raise ValueError(f"frames 只接受 True/False/'src'/'dst'，收到 {sorted(unknown)}")

    boxes: list[FancyBboxPatch] = []
    for name, rect in (("src", src), ("dst", dst)):
        if name in wanted:
            x, y, w, h = rect
            patch = FancyBboxPatch(
                (x - expand, y - expand),
                w + 2 * expand,
                h + 2 * expand,
                boxstyle=f"round,pad=0,rounding_size={min(w, h) * 0.08:.4g}",
                linewidth=linewidth,
                edgecolor=color,
                facecolor="none",
                linestyle=(0, dashes),
                transform=tf,
                zorder=zorder,
                clip_on=False,
            )
            ax.add_patch(patch)
            boxes.append(patch)
    return {"connector": connector, "frames": boxes}
