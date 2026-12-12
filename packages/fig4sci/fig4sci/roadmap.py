"""基金申请书技术路线图引擎（fig4sci.roadmap）。

与统计图不同，技术路线图是「分层泳道 + 方框 + 箭头 + 分组标题 + 全中文」的流程图。
本模块提供声明式 API：用 (row, col, colspan) 放节点，引擎负责排版与连线。

排版原则（v2 内核）
------------------
1. **文字驱动尺寸**：先用 Agg renderer 量出每段文字的包围盒（pt），再定列宽行高，
   方框必然装得下文字，不会出现「字挤出框」或「框大得夸张」。
2. **严格网格**：所有框的左右边界落在同一组竖参考线上，同行框同高。整齐感来自共线，
   而不是来自把画布切成等分格。
3. **正交路由**：箭头一律横平竖直（HVH / VHV 折线），水平段落在行间隙、垂直段落在
   目标框的 x 范围内，因此不会斜穿方框。
4. **母线（bus）**：一对多分叉共用一条水平干线，替代扇状斜线。
5. **克制配色**：淡填充 + 细边框 + 深灰字，黑白打印仍可区分层级。

典型用法
--------
>>> from fig4sci import Roadmap
>>> rm = Roadmap(title="技术路线图", rows=4, cols=3)
>>> rm.add_band(0, 0, "研究队列")
>>> rm.add_node("q", "本地队列\\n(500 例)", row=0, col=0, colspan=2, kind="data")
>>> rm.add_node("m", "特征建模", row=1, col=0, colspan=2, kind="model")
>>> rm.add_node("o", "风险分层", row=2, col=0, colspan=2, kind="output")
>>> rm.link("q", "m", "病例入组").link("m", "o")
>>> rm.finalize("out/fig1", formats=["png", "pdf"])
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import matplotlib

matplotlib.use("Agg", force=True)

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402
from matplotlib.path import Path as MplPath  # noqa: E402

from .plots import finalize_figure  # noqa: E402

#: 墨色与线条
INK = "#1B2733"
MUTED = "#5B6B7B"
ARROW_COLOR = "#7C8B9A"
BAND_EDGE = "#D3DBE3"

#: 节点类型 → 填充/边框/文字/线宽。淡填充 + 细边，打印与投影都不刺眼。
NODE_STYLES: dict[str, dict[str, Any]] = {
    "data": {"face": "#EAF2FA", "edge": "#9BB9D6", "text": "#173855", "lw": 0.9},
    "process": {"face": "#FFFFFF", "edge": "#A9BBCC", "text": "#1B2733", "lw": 0.9},
    "model": {"face": "#D8E5F2", "edge": "#456F99", "text": "#12314F", "lw": 1.2},
    "output": {"face": "#E4EFE1", "edge": "#8CA87F", "text": "#22401C", "lw": 0.9},
    "decision": {"face": "#F7E9E8", "edge": "#BC8D88", "text": "#5A2A26", "lw": 0.9},
    "note": {"face": "none", "edge": "none", "text": "#657686", "lw": 0.0},
}

#: 泳道底色（极淡，仅用于分区，不抢节点）
BAND_COLORS: tuple[str, ...] = (
    "#F7FAFD",
    "#FAFBF8",
    "#F8FAFC",
    "#FBF9F7",
    "#F7F9FB",
    "#FAFAF7",
)

#: 中文字体候选（按优先级；跨平台）
CJK_FONTS: tuple[str, ...] = (
    "Microsoft YaHei",
    "SimHei",
    "Noto Sans CJK SC",
    "Source Han Sans SC",
    "PingFang SC",
    "WenQuanYi Micro Hei",
    "Arial Unicode MS",
    "SimSun",
)

#: from_spec 重建时允许透传给构造函数/方法的键（防止旧 spec 多字段炸掉）
_ALLOWED_NODE_KEYS = {
    "node_id",
    "label",
    "row",
    "col",
    "colspan",
    "kind",
    "fontsize",
    "bold",
    "align",
}
_ALLOWED_EDGE_KEYS = {
    "source",
    "target",
    "label",
    "color",
    "lw",
    "rad",
    "style",
    "fontsize",
    "route",
}
_ALLOWED_BAND_KEYS = {"label", "row_start", "row_end", "color", "fontsize"}


def setup_cjk_font(candidates: tuple[str, ...] = CJK_FONTS) -> str:
    """把第一个已安装的中文字体设为 rcParams 首选，返回字体名。

    找不到任何中文字体时回退到 DejaVu Sans 并返回 ``"DejaVu Sans"``（此时中文会缺字，
    由 ``doctor`` / ``roadmap --demo`` 输出提示）。同时关闭 unicode minus，避免负号变方框。
    """
    from matplotlib import font_manager  # noqa: PLC0415

    installed = {f.name for f in font_manager.fontManager.ttflist}
    chosen = next((name for name in candidates if name in installed), "DejaVu Sans")
    sans = [chosen, "DejaVu Sans", "Liberation Sans", "sans-serif"]
    matplotlib.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": sans,
            "axes.unicode_minus": False,
            "svg.fonttype": "none",
            "pdf.fonttype": 42,
        }
    )
    return chosen


@dataclass
class Node:
    """一个方框节点。位置用 grid 单元 (row, col) + 横跨列数 colspan 描述。"""

    id: str
    label: str
    row: int
    col: int
    colspan: int = 1
    kind: Literal["data", "process", "model", "output", "decision", "note"] = "process"
    fontsize: float = 10.5
    bold: bool | None = None
    align: str | None = None
    style: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.colspan < 1:
            raise ValueError(f"节点 {self.id} 的 colspan 必须 >= 1")
        if self.kind not in NODE_STYLES:
            raise ValueError(f"节点 {self.id} 类型 {self.kind!r} 非法，可选 {list(NODE_STYLES)}")


@dataclass
class Edge:
    """一条箭头连接。

    route 取值：``auto``（按相对位置自动选边与折向）、``vh``（强制竖直优先）、
    ``hv``（强制水平优先）、``bus``（一对多母线，水平干线 + 各支下垂）、
    ``right``（绕画布右侧通道，用于跨泳道的长距离连接）。
    """

    source: str
    target: str
    label: str = ""
    color: str = ARROW_COLOR
    lw: float = 1.0
    rad: float = 0.0
    style: str = "-|>"
    fontsize: float = 8.5
    route: str = "auto"


@dataclass
class Band:
    """横向泳道分组（含左上角标题）。row_start/row_end 为 grid 行号。"""

    label: str
    row_start: int
    row_end: int
    color: str = ""
    fontsize: float = 11.0


class Roadmap:
    """声明式技术路线图画布。

    Args:
        title: 图标题，None 不画。
        rows: grid 行数。
        cols: grid 列数。
        figsize: 显式画布尺寸（英寸）；None 时按内容实测尺寸自动定，**推荐 None**。
        fontsize: 泳道标题字号。
        node_fontsize: 节点默认字号。
        col_gap: 列间距（pt）；间距越大箭头越长。
        row_gap: 行间距（pt）。
        pad_x / pad_y: 框内文字留白（pt）。
        min_col_w / min_row_h: 列宽与行高的下限（pt），防止短标签把格子压得太小。
    """

    def __init__(
        self,
        title: str | None = None,
        rows: int = 6,
        cols: int = 5,
        figsize: tuple[float, float] | None = None,
        fontsize: float = 11.0,
        node_fontsize: float = 10.5,
        col_gap: float = 22.0,
        row_gap: float = 22.0,
        pad_x: float = 10.0,
        pad_y: float = 7.0,
        min_col_w: float = 88.0,
        min_row_h: float = 40.0,
        margin: float = 14.0,
        line_spacing: float = 1.5,
    ) -> None:
        if rows < 1 or cols < 1:
            raise ValueError("rows/cols 必须 >= 1")
        self.title = title
        self.rows = rows
        self.cols = cols
        self.fontsize = fontsize
        self.node_fontsize = node_fontsize
        self.col_gap = col_gap
        self.row_gap = row_gap
        self.pad_x = pad_x
        self.pad_y = pad_y
        self.min_col_w = min_col_w
        self.min_row_h = min_row_h
        self.margin = margin
        self.line_spacing = line_spacing
        self.font_used = setup_cjk_font()

        self.nodes: dict[str, Node] = {}
        self.edges: list[Edge] = []
        self.bands: list[Band] = []

        self.fig, self.ax = plt.subplots(figsize=figsize or (7.0, 7.0))
        self.fig.patch.set_facecolor("white")
        self._figsize_fixed = figsize is not None
        self._renderer = None
        self._boxes: dict[str, tuple[float, float, float, float]] = {}
        self._band_rects: list[tuple[float, float, float, float, Band]] = []

    # ------------------------------------------------------------------ #
    # 声明式构建
    # ------------------------------------------------------------------ #
    def add_node(
        self,
        node_id: str,
        label: str,
        row: int,
        col: int,
        colspan: int = 1,
        kind: str = "process",
        fontsize: float | None = None,
        bold: bool | None = None,
        align: str | None = None,
        face: str | None = None,
        edge: str | None = None,
        text_color: str | None = None,
    ) -> Roadmap:
        """注册节点。重复 id 覆盖（便于迭代修改）。

        ``bold=None`` 时按语义自动决定（model/output 加粗）；``align=None`` 时
        note 类左对齐、其余居中。
        """
        node = Node(
            id=node_id,
            label=label,
            row=row,
            col=col,
            colspan=colspan,
            kind=kind,  # type: ignore[arg-type]
            fontsize=fontsize or self.node_fontsize,
            bold=bold,
            align=align,
        )
        if face:
            node.style["face"] = face
        if edge:
            node.style["edge"] = edge
        if text_color:
            node.style["text"] = text_color
        self.nodes[node_id] = node
        return self

    def link(
        self,
        source: str,
        target: str,
        label: str = "",
        color: str = ARROW_COLOR,
        lw: float = 1.0,
        rad: float = 0.0,
        style: str = "-|>",
        fontsize: float = 8.5,
        route: str = "auto",
    ) -> Roadmap:
        """连接两个节点；来源/目标 id 必须在 add_node 时已注册（校验延后到 draw）。"""
        self.edges.append(Edge(source, target, label, color, lw, rad, style, fontsize, route))
        return self

    def add_band(
        self,
        row_start: int,
        row_end: int,
        label: str,
        color: str = "",
        fontsize: float | None = None,
    ) -> Roadmap:
        """添加横向泳道背景 + 左上角标题。row_start/row_end 含两端。"""
        self.bands.append(Band(label, row_start, row_end, color, fontsize or self.fontsize))
        return self

    # ------------------------------------------------------------------ #
    # 排版：量文字 → 定行列 → 算框
    # ------------------------------------------------------------------ #
    def _ensure_renderer(self) -> None:
        self.fig.canvas.draw()
        self._renderer = self.fig.canvas.get_renderer()

    def _text_size(self, label: str, fontsize: float, bold: bool) -> tuple[float, float]:
        """返回文字包围盒的 (宽, 高)，单位 pt。"""
        if not label:
            return 0.0, 0.0
        if self._renderer is None:
            self._ensure_renderer()
        t = self.ax.text(
            0.0,
            0.0,
            label,
            fontsize=fontsize,
            fontweight="bold" if bold else "normal",
            linespacing=self.line_spacing,
        )
        bb = t.get_window_extent(renderer=self._renderer)
        t.remove()
        k = 72.0 / self.fig.dpi
        return bb.width * k, bb.height * k

    def _node_bold(self, node: Node) -> bool:
        return node.bold if node.bold is not None else node.kind in ("model", "output")

    def _node_align(self, node: Node) -> str:
        if node.align:
            return node.align
        return "left" if node.kind == "note" else "center"

    def _layout(self) -> tuple[list[float], list[float]]:
        """计算网格边界并写入 self._boxes / self._band_rects，返回 (宽, 高)。"""
        self._ensure_renderer()

        col_w = [self.min_col_w] * self.cols
        row_h = [self.min_row_h] * self.rows

        sizes: dict[str, tuple[float, float]] = {}
        for node in self.nodes.values():
            if not (0 <= node.row < self.rows):
                raise ValueError(f"节点 {node.id!r} 位置 row={node.row} 超出 {self.rows} 行网格")
            if node.col < 0 or node.col + node.colspan > self.cols:
                raise ValueError(
                    f"节点 {node.id!r} 位置 col={node.col} colspan={node.colspan} "
                    f"超出 {self.cols} 列网格"
                )
            tw, th = self._text_size(node.label, node.fontsize, self._node_bold(node))
            sizes[node.id] = (tw, th)
            per_col = (tw + 2 * self.pad_x) / node.colspan
            for j in range(node.col, node.col + node.colspan):
                col_w[j] = max(col_w[j], per_col)
            row_h[node.row] = max(row_h[node.row], th + 2 * self.pad_y)

        # 泳道标题占用的高度：只加在该泳道首行的上方
        band_top_pad = [0.0] * self.rows
        band_bot_pad = [0.0] * self.rows
        label_h = 16.0
        for band in self.bands:
            if band.row_start < 0 or band.row_end >= self.rows or band.row_start > band.row_end:
                raise ValueError(
                    f"泳道 {band.label!r} 行号 {band.row_start}-{band.row_end} "
                    f"超出 rows={self.rows}"
                )
            band_top_pad[band.row_start] = label_h + 7.0
            band_bot_pad[band.row_end] = 13.0

        x_starts: list[float] = []
        x = self.margin
        for j in range(self.cols):
            x_starts.append(x)
            x += col_w[j] + self.col_gap
        x_end = x_starts[-1] + col_w[-1]

        title_h = 26.0 if self.title else 0.0
        y_starts: list[float] = []
        y = self.margin + title_h
        for i in range(self.rows):
            y += band_top_pad[i]
            y_starts.append(y)
            y += row_h[i] + self.row_gap + band_bot_pad[i]

        self._x_starts = x_starts
        self._col_w = col_w
        self._y_starts = y_starts
        self._row_h = row_h
        self.width = x_end + self.margin
        self.height = y_starts[-1] + row_h[-1] + self.margin

        self._boxes = {}
        for node in self.nodes.values():
            x0 = x_starts[node.col]
            x1 = x_starts[node.col + node.colspan - 1] + col_w[node.col + node.colspan - 1]
            self._boxes[node.id] = (x0, y_starts[node.row], x1 - x0, row_h[node.row])

        band_l, band_r = self.margin * 0.4, x_end + self.margin * 0.4
        self._band_rects = []
        for band in self.bands:
            top = y_starts[band.row_start] - (label_h + 6.0 if band.label else 5.0)
            bottom = y_starts[band.row_end] + row_h[band.row_end] + band_bot_pad[band.row_end]
            self._band_rects.append((band_l, top, band_r - band_l, bottom - top, band))
        return self.width, self.height

    # ------------------------------------------------------------------ #
    # 连线：正交路由
    # ------------------------------------------------------------------ #
    def _row_gap_above(self, row: int) -> float:
        """第 row 行上方那条水平通道的 y（行间隙中线）。"""
        if row == 0:
            return self._y_starts[0] - self.row_gap * 0.5
        prev_bottom = self._y_starts[row - 1] + self._row_h[row - 1]
        return (prev_bottom + self._y_starts[row]) / 2

    def _route_points(
        self, a: tuple[float, float, float, float], b: tuple[float, float, float, float], route: str
    ) -> list[tuple[float, float]]:
        ax0, ay0, aw, ah = a
        bx0, by0, bw, bh = b
        acx, acy = ax0 + aw / 2, ay0 + ah / 2
        bcx = bx0 + bw / 2
        a_bot, a_top, a_right, a_left = ay0 + ah, ay0, ax0 + aw, ax0
        b_bot, b_top, b_right, b_left = by0 + bh, by0, bx0 + bw, bx0
        g = 1.5  # 与框边留出的空隙，避免箭头压线

        if route == "bus":
            bus_y = a_bot + (b_top - a_bot) * 0.45 if b_top > a_bot else acy
            return _dedupe([(acx, a_bot + g), (acx, bus_y), (bcx, bus_y), (bcx, b_top - g)])

        if route == "right":
            # 沿最后一列中线下行；末列在源与目标之间须留空，否则会压框。
            # 起点取源框底边靠右，先落到本行下方的行间隙再横移，避免看起来像方框的延伸条。
            ch_x = self._x_starts[-1] + self._col_w[-1] / 2
            out_y = a_bot + self.row_gap * 0.5
            ch_y = self._row_gap_above(self._row_of(b))
            x_entry = a_right - 24
            pts = [(x_entry, a_bot + g), (x_entry, out_y), (ch_x, out_y), (ch_x, ch_y)]
            if b_left + 6 <= ch_x <= b_right - 6:
                # 目标够宽：直接垂下进入其顶边，少一段横穿
                pts.append((ch_x, b_top - g))
            else:
                pts += [(bcx, ch_y), (bcx, b_top - g)]
            return _dedupe(pts)

        below = b_top >= a_bot - 0.5
        above = b_bot <= a_top + 0.5
        overlap_y = min(a_bot, b_bot) - max(a_top, b_top)

        if route == "vh":
            below, above = True, False
        if route == "hv":
            below = above = False

        if below or above:
            lo, hi = bx0 + min(10.0, bw * 0.2), b_right - min(10.0, bw * 0.2)
            x = min(max(acx, lo), hi)
            if abs(x - acx) < 0.8:
                if below:
                    return [(acx, a_bot + g), (acx, b_top - g)]
                return [(acx, a_top - g), (acx, b_bot + g)]
            mid = (a_bot + b_top) / 2 if below else (a_top + b_bot) / 2
            if below:
                return [(acx, a_bot + g), (acx, mid), (x, mid), (x, b_top - g)]
            return [(acx, a_top - g), (acx, mid), (x, mid), (x, b_bot + g)]

        # 横向关系
        to_right = b_left >= a_right - 0.5 or (overlap_y > 0 and bcx >= acx)
        if overlap_y > 0:
            lo, hi = by0 + min(10.0, bh * 0.2), b_bot - min(10.0, bh * 0.2)
            y = min(max(acy, lo), hi)
            if to_right:
                if abs(y - acy) < 0.8:
                    return [(a_right + g, acy), (b_left - g, acy)]
                mid = (a_right + b_left) / 2
                return [(a_right + g, acy), (mid, acy), (mid, y), (b_left - g, y)]
            if abs(y - acy) < 0.8:
                return [(a_left - g, acy), (b_right + g, acy)]
            mid = (a_left + b_right) / 2
            return [(a_left - g, acy), (mid, acy), (mid, y), (b_right + g, y)]

        # 既错行又错列：HVH 折线，拐点走列间隙中线
        mid_x = (a_right + b_left) / 2 if to_right else (a_left + b_right) / 2
        lo, hi = by0 + min(10.0, bh * 0.2), b_bot - min(10.0, bh * 0.2)
        y = min(max(acy, lo), hi)
        if to_right:
            return [(a_right + g, acy), (mid_x, acy), (mid_x, y), (b_left - g, y)]
        return [(a_left - g, acy), (mid_x, acy), (mid_x, y), (b_right + g, y)]

    def _row_of(self, box: tuple[float, float, float, float]) -> int:
        y = box[1]
        return min(range(self.rows), key=lambda i: abs(self._y_starts[i] - y))

    # ------------------------------------------------------------------ #
    # 绘制
    # ------------------------------------------------------------------ #
    def _draw_bands(self) -> None:
        for idx, (x, y, w, h, band) in enumerate(self._band_rects):
            color = band.color or BAND_COLORS[idx % len(BAND_COLORS)]
            self.ax.add_patch(
                FancyBboxPatch(
                    (x, y),
                    w,
                    h,
                    boxstyle="round,pad=0,rounding_size=4",
                    linewidth=0.8,
                    edgecolor=BAND_EDGE,
                    facecolor=color,
                    zorder=0,
                )
            )
            if band.label:
                self.ax.text(
                    x + 9,
                    y + 11,
                    band.label,
                    ha="left",
                    va="center",
                    fontsize=band.fontsize,
                    color="#33475B",
                    fontweight="bold",
                    zorder=1,
                )

    def _draw_nodes(self) -> None:
        for node in self.nodes.values():
            x, y, w, h = self._boxes[node.id]
            s = {**NODE_STYLES[node.kind], **node.style}
            align = self._node_align(node)
            if node.kind == "note":
                self.ax.text(
                    x + 2,
                    y + h / 2,
                    node.label,
                    ha="left",
                    va="center",
                    fontsize=node.fontsize,
                    color=s["text"],
                    zorder=5,
                    linespacing=self.line_spacing,
                )
                continue
            self.ax.add_patch(
                FancyBboxPatch(
                    (x, y),
                    w,
                    h,
                    boxstyle="round,pad=0,rounding_size=2.5",
                    linewidth=float(s["lw"]),
                    edgecolor=s["edge"],
                    facecolor=s["face"],
                    zorder=4,
                )
            )
            pad = 8 if align == "center" else 10
            tx = x + w / 2 if align == "center" else x + 9
            self.ax.text(
                tx,
                y + h / 2,
                node.label,
                ha=align if align in ("left", "center", "right") else "center",
                va="center",
                fontsize=node.fontsize,
                color=s["text"],
                zorder=5,
                linespacing=self.line_spacing,
                fontweight="bold" if self._node_bold(node) else "normal",
            )
            _ = pad

    def _draw_edges(self) -> None:
        missing = {
            name for e in self.edges for name in (e.source, e.target) if name not in self.nodes
        }
        if missing:
            raise ValueError(f"箭头引用了未注册节点：{sorted(missing)}")
        for edge in self.edges:
            pts = self._route_points(self._boxes[edge.source], self._boxes[edge.target], edge.route)
            if len(pts) < 2:
                continue
            codes = [MplPath.MOVETO] + [MplPath.LINETO] * (len(pts) - 1)
            self.ax.add_patch(
                FancyArrowPatch(
                    path=MplPath(pts, codes),
                    arrowstyle=edge.style,
                    mutation_scale=9,
                    linewidth=edge.lw,
                    color=edge.color,
                    shrinkA=0,
                    shrinkB=0,
                    joinstyle="miter",
                    capstyle="butt",
                    zorder=2,
                )
            )
            if edge.label:
                seg = _longest_segment(pts)
                mx, my = (seg[0][0] + seg[1][0]) / 2, (seg[0][1] + seg[1][1]) / 2
                horizontal = abs(seg[1][0] - seg[0][0]) >= abs(seg[1][1] - seg[0][1])
                self.ax.text(
                    mx,
                    my + (-1.8 if horizontal else 0),
                    edge.label,
                    ha="center",
                    va="bottom" if horizontal else "center",
                    fontsize=edge.fontsize,
                    color=MUTED,
                    zorder=6,
                    bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.9),
                )

    def draw(self) -> None:
        """执行绘制（幂等：重复调用清空重画）。"""
        self.ax.clear()
        self.ax.axis("off")
        self._layout()
        if not self._figsize_fixed:
            self.fig.set_size_inches(self.width / 72.0, self.height / 72.0, forward=False)
        self.ax.set_xlim(0, self.width)
        self.ax.set_ylim(self.height, 0)
        self.ax.set_aspect("equal")
        self.ax.set_position([0, 0, 1, 1])
        self._draw_bands()
        self._draw_edges()
        self._draw_nodes()
        if self.title:
            self.ax.text(
                self.width / 2,
                self.margin * 0.55,
                self.title,
                ha="center",
                va="top",
                fontsize=self.fontsize + 3.0,
                color=INK,
                fontweight="bold",
                zorder=7,
            )

    # ------------------------------------------------------------------ #
    # 导出与序列化
    # ------------------------------------------------------------------ #
    def finalize(
        self,
        out_path: str | Path,
        formats: list[str] | None = None,
        dpi: int = 600,
        close: bool = True,
    ) -> list[Path]:
        """绘制并导出。默认 png + pdf，文字可编辑。"""
        self.draw()
        return finalize_figure(
            self.fig,
            out_path,
            formats=formats or ["png", "pdf"],
            dpi=dpi,
            pad=0.3,
            bbox_inches="tight",
            close=close,
        )

    def to_spec(self) -> dict[str, Any]:
        """导出声明式 spec（可存 JSON、可 diff）。"""
        return {
            "title": self.title,
            "rows": self.rows,
            "cols": self.cols,
            "bands": [b.__dict__ for b in self.bands],
            "nodes": [n.__dict__ for n in self.nodes.values()],
            "edges": [e.__dict__ for e in self.edges],
        }

    @classmethod
    def from_spec(cls, spec: dict[str, Any]) -> Roadmap:
        """从 spec 还原画布（未知字段自动忽略，兼容旧版 spec）。"""
        rm = cls(
            title=spec.get("title"),
            rows=int(spec.get("rows", 6)),
            cols=int(spec.get("cols", 5)),
            fontsize=float(spec.get("fontsize", 11)),
            node_fontsize=float(spec.get("node_fontsize", 10.5)),
        )
        for band in spec.get("bands", []):
            rm.add_band(**{k: v for k, v in band.items() if k in _ALLOWED_BAND_KEYS})
        for node in spec.get("nodes", []):
            n = dict(node)
            # Node 用 id 作字段名，add_node 的参数名是 node_id
            if "id" in n:
                n["node_id"] = n.pop("id")
            style = n.pop("style", {}) or {}
            if style:
                n["face"] = style.get("face")
                n["edge"] = style.get("edge")
                n["text_color"] = style.get("text")
            n = {k: v for k, v in n.items() if k in _ALLOWED_NODE_KEYS or v is not None}
            keep = _ALLOWED_NODE_KEYS | {"face", "edge", "text_color"}
            rm.add_node(**{k: v for k, v in n.items() if k in keep})
        for edge in spec.get("edges", []):
            rm.link(**{k: v for k, v in edge.items() if k in _ALLOWED_EDGE_KEYS})
        return rm


def _dedupe(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """去掉相邻重合点（母线在正下方时会有零长段）。"""
    out: list[tuple[float, float]] = []
    for p in pts:
        if not out or abs(p[0] - out[-1][0]) > 0.3 or abs(p[1] - out[-1][1]) > 0.3:
            out.append(p)
    return out


def _longest_segment(
    pts: list[tuple[float, float]],
) -> tuple[tuple[float, float], tuple[float, float]]:
    best = (pts[0], pts[min(1, len(pts) - 1)])
    best_len = -1.0
    for p, q in zip(pts, pts[1:], strict=False):
        length = abs(q[0] - p[0]) + abs(q[1] - p[1])
        if length > best_len:
            best_len, best = length, (p, q)
    return best


def draw_roadmap(
    spec: dict[str, Any] | str | Path, out_path: str | Path, **kwargs: Any
) -> list[Path]:
    """高层函数：接受 dict / JSON 文件路径 / JSON 字符串，直接出图。"""
    if isinstance(spec, (str, Path)):
        text = Path(spec).read_text(encoding="utf-8") if Path(spec).is_file() else str(spec)
        spec = json.loads(text)
    return Roadmap.from_spec(spec).finalize(out_path, **kwargs)


# --------------------------------------------------------------------------- #
# 内置预设：周武广东省自然科学基金 V5 图1（特发性膜性肾病 IMN 技术路线）
# --------------------------------------------------------------------------- #
def imn_roadmap() -> Roadmap:
    """按申请书 V5 图1结构复刻的 IMN 技术路线图（队列 → 三研究内容 → 结局）。

    版式要点（v2）
    --------------
    - 5 列严格对齐：所有方框的左右边界落在同一组竖参考线上。
    - 每个研究内容泳道内部是「输入支 → 处理 → 输出条」的三行推进，
      输出条左对齐且同宽，形成台阶感而不是一堆散框。
    - 内容一的输出条靠右列留空形成垂直通道（route="right"）下行到融合层，
      避免长竖线穿过内容二的方框。
    - 结局层用一条母线（route="bus"）从分层结果分叉到四种转归，不用扇状斜线。
    """
    rm = Roadmap(
        title="基于跨模态深度学习的特发性膜性肾病风险分层与证候分类技术路线",
        rows=11,
        cols=5,
        node_fontsize=10.5,
        fontsize=10.5,
        col_gap=22,
        row_gap=24,
    )

    # ---------------- 泳道 ----------------
    rm.add_band(0, 0, "研究队列")
    rm.add_band(1, 3, "研究内容一　证候 · 理化指标 · 舌面象关联分析")
    rm.add_band(4, 6, "研究内容二　病理视觉特征分析（多实例弱监督）")
    rm.add_band(7, 8, "研究内容三　多模态融合与多任务建模")
    rm.add_band(9, 10, "结局与输出")

    # ---------------- 研究队列 ----------------
    rm.add_node("q1", "本地 IMN 人群队列\n500 例 · 随访 ≥ 12 个月", 0, 0, 2, kind="data")
    rm.add_node(
        "ethics",
        "伦理审批与数据治理　知情同意 · 脱敏编码 · 多中心质控\n训练 / 内部验证 7:3，与公开队列互为外部验证",
        0,
        2,
        3,
        kind="process",
        fontsize=9.5,
    )

    # ---------------- 研究内容一 ----------------
    rm.add_node(
        "clin", "临床与实验室指标\n血常规 · 尿蛋白定量\n生化 · 抗 PLA2R 抗体", 1, 0, kind="data"
    )
    rm.add_node("tongue", "舌象与面象\n颜色 · 形态深度特征", 1, 1, kind="data")
    rm.add_node("tcm", "中医证候\n气虚 · 血瘀 · 湿浊", 1, 2, kind="data")
    rm.add_node(
        "clean", "数据治理与特征筛选\n缺失填补 · 标准化\nLasso / 逻辑回归", 2, 0, 2, kind="process"
    )
    rm.add_node(
        "attn1", "证候—理化关联建模\nFeedForward + Self-Attention\nSHAP 归因", 2, 2, kind="process"
    )
    rm.add_node("risk1", "风险分层与证候量化结果　高/低风险 × 兼夹证候", 3, 0, 3, kind="output")

    # ---------------- 研究内容二 ----------------
    rm.add_node("path", "病理图像\n肾活检 HE / 银染 WSI", 4, 0, kind="data")
    rm.add_node("patches", "Patch 切分\n多实例包构建", 4, 1, kind="process")
    rm.add_node("cnn", "CNN 特征提取\nResNet 迁移学习", 4, 2, kind="process")
    rm.add_node("q2", "病理公开数据集\n约 2000 例", 4, 3, kind="data", fontsize=9.5)
    rm.add_node("mil", "MIL Attention 弱监督聚合\n实例权重学习 · 包级预测", 5, 0, 2, kind="model")
    rm.add_node("interp", "可解释性分析\n注意力热图定位", 5, 3, kind="process")
    rm.add_node("pfeat", "病理视觉特征谱　与证候、蛋白尿转归的关联", 6, 0, 3, kind="output")

    # ---------------- 研究内容三 ----------------
    rm.add_node(
        "fuse",
        "多模态表征与融合　病理 + 舌面象 + 临床 + 证候（跨模态注意力对齐）",
        7,
        0,
        5,
        kind="model",
    )
    rm.add_node(
        "mtl",
        "多任务学习　风险分层 + 证候分类（共享编码器 · 任务门控）",
        8,
        0,
        5,
        kind="model",
    )

    # ---------------- 结局与输出 ----------------
    rm.add_node("diag", "IMN 确诊分层与医疗干预决策", 9, 0, 2, kind="decision")
    rm.add_node("db", "随访数据库与\n临床决策支持系统", 9, 3, 2, kind="output")
    rm.add_node("out1", "自发缓解", 10, 0, kind="output")
    rm.add_node("out2", "持续性蛋白尿", 10, 1, kind="output")
    rm.add_node("out3", "肾功能下降", 10, 2, kind="output")
    rm.add_node("out4", "ESRD", 10, 3, kind="output")
    rm.add_node(
        "note1",
        "转归定义\n完全缓解：24h 尿蛋白 < 0.3 g\n部分缓解：下降 ≥ 50%",
        10,
        4,
        kind="note",
        fontsize=9.0,
    )

    # ---------------- 连线 ----------------
    rm.link("q1", "clin", "病例入组")
    rm.link("clin", "clean")
    rm.link("tongue", "clean")
    rm.link("tcm", "clean")
    rm.link("clean", "attn1")
    rm.link("attn1", "risk1")
    rm.link("risk1", "fuse", "分层结果", route="right")
    rm.link("path", "patches")
    rm.link("patches", "cnn")
    rm.link("cnn", "mil")
    rm.link("q2", "mil", "外部验证")
    rm.link("mil", "interp")
    rm.link("mil", "pfeat")
    rm.link("pfeat", "fuse", "特征谱")
    rm.link("fuse", "mtl")
    rm.link("mtl", "diag", "风险概率")
    rm.link("mtl", "db")
    for out in ("out1", "out2", "out3", "out4"):
        rm.link("diag", out, route="bus")
    return rm
