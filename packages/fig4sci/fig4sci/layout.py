"""版式原语：卡片容器与面板标号。

对应改造项 R3（``panel_card``）与 R4（``panel_label``）。设计取向来自 91 张顶刊/顶会
配图的实测：卡片 = 圆角容器 + 淡填充 + 0.6 pt 细边 + 顶部居中加粗小标题；线型即层级
（实线主流程、虚线补充/放大）；面板标号全图只用一种锚点，且不得压住面板标题。
"""

from __future__ import annotations

from typing import Any

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from matplotlib.text import Text

from .style import PASTEL_SEMANTIC

#: 面板标号允许的锚点；``"custom"`` 表示调用方自己给 x/y（不参与一致性锁定）
PANEL_ANCHORS: tuple[str, ...] = ("left-top", "bottom-center", "custom")

#: 每个 figure 已登记的锚点：id(fig) -> anchor。用 id 而非弱引用，
#: 因为 matplotlib 的 Figure 生命周期由 pyplot 管理，登记表只需保证同图一致。
_ANCHOR_REGISTRY: dict[int, str] = {}


def _register_anchor(fig: Any, anchor: str) -> None:
    """登记并锁定某张图的面板标号锚点；同图换锚点直接报错。"""
    key = id(fig)
    known = _ANCHOR_REGISTRY.get(key)
    if known is None:
        _ANCHOR_REGISTRY[key] = anchor
    elif known != anchor:
        raise ValueError(
            f"同一张图必须统一面板标号锚点：已用 {known!r}，本次传入 {anchor!r}。"
            "混用会让 a/b/c 在不同面板上跳动，交付前务必统一。"
        )


def panel_anchor(fig: Any) -> str | None:
    """查询某张图已登记的面板标号锚点（未登记返回 None）。"""
    return _ANCHOR_REGISTRY.get(id(fig))


def reset_panel_anchor(fig: Any | None = None) -> None:
    """清除锚点登记。``fig=None`` 清空全部，测试与交互式改图时用。"""
    if fig is None:
        _ANCHOR_REGISTRY.clear()
    else:
        _ANCHOR_REGISTRY.pop(id(fig), None)


def panel_card(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    fill: str | None = None,
    title: str | None = None,
    style: str = "solid",
    edgecolor: str | None = None,
    linewidth: float = 0.6,
    rounding: float | None = None,
    title_size: float | None = None,
    title_pad_frac: float = 0.05,
    zorder: float = 1.0,
    transform: Any = None,
) -> tuple[FancyBboxPatch, Text | None]:
    """画一个卡片容器，可选带顶部居中加粗标题。

    Args:
        ax: 目标 Axes。
        x, y, w, h: 左下角与宽高（默认数据坐标，与 ``ax.set_xlim/set_ylim`` 同一坐标系）。
        fill: 填充色；None 取 :data:`fig4sci.style.PASTEL_SEMANTIC` 的 ``"data"``。
        title: 标题文字；None 不画。
        style: ``"solid"``（主流程）或 ``"dashed"``（补充/放大层级）。线型即层级，不得混用。
        edgecolor: 描边色；None 取 ``PASTEL_SEMANTIC["edge"]``。
        linewidth: 描边线宽，纸感图 0.6、大图 1.0。
        rounding: 圆角半径；None 取短边的 10%。
        title_size: 标题字号；None 取 rcParams 的 ``axes.titlesize``。
        title_pad_frac: 标题距上边界的内缩，按卡片高度的比例给。
        zorder: 卡片层级；标题自动取 ``zorder + 6``。
        transform: 坐标变换；None 用 ``ax.transData``。

    Returns:
        ``(patch, title_artist)``；无标题时第二项为 None。

    Examples:
        >>> fig, ax = plt.subplots()
        >>> ax.set_xlim(0, 10); ax.set_ylim(0, 10)
        >>> card, txt = panel_card(ax, 1, 1, 4, 3, title="Encoder")
    """
    if style not in ("solid", "dashed"):
        raise ValueError(f"style 只接受 'solid' 或 'dashed'，收到 {style!r}")
    if w <= 0 or h <= 0:
        raise ValueError(f"卡片宽高必须为正数，收到 w={w}, h={h}")
    if not 0 < title_pad_frac < 0.5:
        raise ValueError(f"title_pad_frac 应落在 (0, 0.5)，收到 {title_pad_frac}")

    fill = fill or PASTEL_SEMANTIC["data"]
    edgecolor = edgecolor or PASTEL_SEMANTIC["edge"]
    rounding = min(w, h) * 0.10 if rounding is None else rounding
    title_size = mpl.rcParams["axes.titlesize"] if title_size is None else title_size

    patch = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle=f"round,pad=0,rounding_size={rounding}",
        linewidth=linewidth,
        edgecolor=edgecolor,
        facecolor=fill,
        linestyle=(0, (3, 2)) if style == "dashed" else "solid",
        transform=transform if transform is not None else ax.transData,
        zorder=zorder,
        mutation_aspect=1.0,
    )
    ax.add_patch(patch)

    text = None
    if title:
        text = ax.text(
            x + w / 2,
            y + h - h * title_pad_frac,
            title,
            ha="center",
            va="top",
            fontsize=title_size,
            fontweight="bold",
            color=mpl.rcParams["text.color"],
            transform=transform if transform is not None else ax.transData,
            zorder=zorder + 6,
        )
    return patch, text


def _title_left_edge(ax: plt.Axes) -> float | None:
    """取 axes 标题最左侧的坐标（axes 分数），无标题返回 None。"""
    fig = ax.figure
    fig.canvas.draw()  # 需要 renderer 才能量 bbox
    renderer = fig.canvas.get_renderer()
    lefts = []
    for loc in ("left", "center", "right"):
        title = (
            ax._left_title
            if loc == "left"
            # noqa: SLF001
            else (
                ax.title if loc == "center" else ax._right_title  # noqa: SLF001
            )
        )
        if not title.get_text().strip():
            continue
        lefts.append(title.get_window_extent(renderer).x0)
    if not lefts:
        return None
    return float(ax.transAxes.inverted().transform((min(lefts), 0))[0])


def _clamp_to_canvas(ax: plt.Axes, px: float, ha: str, edge_margin: float = 0.004) -> float:
    """把标号横坐标夹回画布内，避免满宽 Axes 把标号推到图外被裁掉。

    Args:
        ax: 目标 Axes。
        px: 候选 x（axes 分数）。
        ha: 水平对齐方式，决定标号朝哪边伸出。
        edge_margin: 画布左侧保留的白边（figure 宽度比例）。

    Returns:
        修正后的 x（axes 分数）。
    """
    fig = ax.figure
    fig_w = fig.get_size_inches()[0] * fig.dpi
    left_margin = edge_margin * fig_w
    display_x, _ = ax.transAxes.transform((px, 1.0))
    # ha="right" 时标号朝左伸出，需要额外让出自身宽度；交给文本 bbox 太贵，
    # 这里按 4 个字符宽（约 0.02 figure 宽）保守预留
    reserve = 0.02 * fig_w if ha == "right" else 0.0
    if display_x - reserve >= left_margin:
        return px
    target = left_margin + reserve
    return float(ax.transAxes.inverted().transform((target, 0))[0])


def _clamp_top(
    ax: plt.Axes, py: float, fontsize: float, va: str, edge_margin: float = 0.004
) -> float:
    """把标号纵坐标夹回画布内，避免贴近顶边的面板把标号顶出画布。"""
    if va != "bottom":
        return py
    fig = ax.figure
    fig_h_in = fig.get_size_inches()[1]
    label_h = fontsize * 1.5 / 72.0 / fig_h_in  # 字高换算成 figure 比例
    fig_top = 1.0 - edge_margin - label_h
    y0_disp = ax.get_position().y0
    h_disp = ax.get_position().height
    py_max = (fig_top - y0_disp) / h_disp
    return min(py, py_max)


def panel_label(
    ax: plt.Axes,
    label: str,
    anchor: str | None = None,
    fontsize: float | None = None,
    color: str | None = None,
    fontweight: str = "bold",
    x: float | None = None,
    y: float | None = None,
    avoid_title: bool = True,
    gap: float = 0.02,
    edge_margin: float = 0.004,
) -> Text:
    """在面板上加 a/b/c 标号，同图锚点强制统一并避开面板标题。

    Args:
        ax: 目标 Axes。
        label: 标号文字，如 ``"a"``。
        anchor: ``"left-top"``（Nature 系，标题左侧）、``"bottom-center"``（工程系，
            面板下缘居中）或 ``"custom"``（自己给 x/y）。None 表示沿用本图已登记的锚点，
            首次调用时默认 ``"left-top"``。同图混用两个具名锚点会抛 ``ValueError``。
        fontsize: 字号；None 取 ``axes.titlesize``（纸感图 7 pt）。
        color: 墨色；None 取 ``text.color``。
        fontweight: 字重，默认加粗。
        x, y: 自定义坐标（axes 分数）；给出即视为 ``anchor="custom"``。
        avoid_title: ``left-top`` 锚点下自动左移，保证不压住 left 对齐的面板标题。
        gap: 标号与标题之间的气口（axes 分数）。
        edge_margin: 画布左侧保留的白边（figure 宽度比例），防止满宽面板的标号被裁掉。

    Returns:
        标号 ``Text`` 对象。

    Examples:
        >>> fig, axes = plt.subplots(1, 2)
        >>> _ = panel_label(axes[0], "a")
        >>> _ = panel_label(axes[1], "b")
    """
    if x is not None or y is not None:
        anchor = "custom"
    if anchor is None:
        anchor = panel_anchor(ax.figure) or "left-top"
    if anchor not in PANEL_ANCHORS:
        raise ValueError(f"anchor 只接受 {', '.join(PANEL_ANCHORS)}，收到 {anchor!r}")
    if anchor != "custom":
        _register_anchor(ax.figure, anchor)

    fontsize = mpl.rcParams["axes.titlesize"] if fontsize is None else fontsize
    # rcParams 允许相对字号（'large'/'small'），换算成 pt 才能参与画布夹取
    fontsize = mpl.font_manager.FontProperties(size=fontsize).get_size_in_points()
    color = mpl.rcParams["text.color"] if color is None else color

    if anchor == "custom":
        px = -0.06 if x is None else x
        py = 1.02 if y is None else y
        ha, va = "left", "bottom"
    elif anchor == "bottom-center":
        # 有 xlabel 时标号要让到轴标签下方，否则会压住轴标签
        px = 0.5
        py = -0.32 if ax.get_xlabel().strip() else -0.26
        ha, va = "center", "top"
    else:  # left-top
        px, py, ha, va = -0.06, 1.02, "left", "bottom"
        if avoid_title:
            left_edge = _title_left_edge(ax)
            if left_edge is not None:
                px, ha = left_edge - gap, "right"
                py = 1.02
        # 贴着画布左缘的 Axes（如满宽顶带）会把 -0.06 推到画布外，标号被裁掉
        px = _clamp_to_canvas(ax, px, ha, edge_margin)

    # 具名锚点自动夹回画布；custom 保持调用方给的坐标不动（深色图版要精确落位）
    if anchor != "custom":
        py = _clamp_top(ax, py, fontsize, va, edge_margin)

    return ax.text(
        px,
        py,
        label,
        transform=ax.transAxes,
        fontsize=fontsize,
        fontweight=fontweight,
        color=color,
        ha=ha,
        va=va,
        clip_on=False,
    )
