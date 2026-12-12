"""彩色分区技术路线图（fig4sci.scheme）。

``roadmap.py`` 提供的是「等宽网格 + 正交箭头」的规整流程图，适合评审要看清逻辑层级的场合。
但基金申请书里更常见的版式是另一种：**彩色分区 + 标题色条 + 示意图元素（神经网络、
病理切片、舌象）+ 分支流程**——信息密度更高、视觉分区更强，也就是 PPT 里手绘那种。

本模块服务于后一种。坐标单位为 pt，原点在左上角，y 轴向下（与 PPT 一致），
图元自由摆放，不做自动排版。

典型用法
--------
>>> from fig4sci import Scheme
>>> s = Scheme(width=1040, height=680, title="图1 拟定的技术路线图")
>>> s.pill(26, 14, 560, 32, "队列 1：本地人群 IMN 队列（500 例）", fill=RED)
>>> s.zone(80, 100, 520, 246, title="研究内容 1：证候 / 理化 / 舌面象关联", fill="#FFFFFF")
>>> s.net(790, 140, 150, 220, layers=(5, 7, 3))
>>> s.legend([("高风险", RED), ("低风险", BLUE)], 886, 150)
>>> s.save("figs/route", formats=["png", "pdf"])

图元一览：``text`` / ``dot`` / ``pill`` / ``zone`` / ``box`` / ``vbar`` / ``arrow`` /
``chain`` / ``net`` / ``legend`` / ``deco``（示意图占位）。
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg", force=True)

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Circle, Ellipse, FancyArrowPatch, FancyBboxPatch, Rectangle  # noqa: E402
from matplotlib.path import Path as MplPath  # noqa: E402

from .plots import finalize_figure  # noqa: E402
from .roadmap import INK, MUTED, setup_cjk_font  # noqa: E402

# --------------------------------------------------------------------------- #
# 配色：取自申请书常用色板，略微降饱和，投影与彩色打印都不刺眼
# --------------------------------------------------------------------------- #
RED = "#B4231F"
RED_L = "#F6DEDC"
GREEN = "#5C9A4E"
GREEN_L = "#DDEDD6"
GREEN_M = "#A9CE96"
YELLOW = "#E8B93B"
YELLOW_L = "#FDF3D3"
BLUE = "#4E79B5"
BLUE_L = "#DCE6F5"
BLUE_M = "#9DB8DC"
PURPLE = "#7C6BA8"
PURPLE_L = "#E3DDF1"
GRAY = "#8A8F96"
LINE = "#3D4450"
WHITE = "#FFFFFF"


@dataclass
class LegendItem:
    """图例条目：``dot`` 圆点、``square`` 方块、``ring`` 空心圆、``line`` 短横线。"""

    label: str
    color: str
    kind: str = "dot"


def mix(c1: str, c2: str, t: float) -> str:
    """把颜色 c1 向 c2 混合 t（0~1），用于生成卡片淡底。"""
    from matplotlib.colors import to_hex, to_rgb  # noqa: PLC0415

    a, b = np.array(to_rgb(c1)), np.array(to_rgb(c2))
    return to_hex(a * (1 - t) + b * t)


class Scheme:
    """彩色分区示意图画布（自由坐标，单位 pt，原点左上）。

    Args:
        width / height: 画布尺寸（pt）。
        title: 图题，画在画布最下方（申请书里通常写作「图1 拟定的技术路线图」）。
        fontsize: 正文默认字号。
    """

    def __init__(
        self,
        width: float = 1040.0,
        height: float = 680.0,
        title: str | None = None,
        fontsize: float = 10.5,
        bg: str = WHITE,
    ) -> None:
        self.width = float(width)
        self.height = float(height)
        self.title = title
        self.fontsize = fontsize
        self.bg = bg
        self.font_used = setup_cjk_font()
        self.fig, self.ax = plt.subplots(figsize=(width / 72.0, height / 72.0))
        self.fig.patch.set_facecolor(bg)
        self.ax.set_facecolor(bg)
        self.ax.axis("off")
        self.ax.set_xlim(0, self.width)
        self.ax.set_ylim(self.height, 0)
        self.ax.set_aspect("equal")
        self.ax.set_position([0, 0, 1, 1])

    # ------------------------------------------------------------------ #
    # 基础图元
    # ------------------------------------------------------------------ #
    def text(
        self,
        x: float,
        y: float,
        s: str,
        size: float | None = None,
        color: str = INK,
        bold: bool = False,
        ha: str = "left",
        va: str = "center",
        rotation: float = 0.0,
        bg: str | None = None,
        linespacing: float = 1.45,
        zorder: int = 6,
    ) -> Scheme:
        """写字。``bg`` 给了就加同色底（盖住背后的连线）。"""
        kw: dict[str, Any] = {}
        if bg:
            kw["bbox"] = dict(boxstyle="round,pad=0.22", fc=bg, ec="none")
        self.ax.text(
            x,
            y,
            s,
            fontsize=size or self.fontsize,
            color=color,
            fontweight="bold" if bold else "normal",
            ha=ha,
            va=va,
            rotation=rotation,
            rotation_mode="anchor",
            linespacing=linespacing,
            zorder=zorder,
            **kw,
        )
        return self

    def vtext(
        self,
        x: float,
        y: float,
        s: str,
        size: float | None = None,
        color: str = INK,
        bold: bool = True,
        zorder: int = 6,
    ) -> Scheme:
        """竖排文字（每个字符一行），用于左侧窄色条。"""
        chars = "\n".join(list(s))
        return self.text(x, y, chars, size=size, color=color, bold=bold, ha="center", zorder=zorder)

    def dot(
        self, x: float, y: float, r: float = 4.0, fill: str = WHITE, edge: str = LINE
    ) -> Scheme:
        """分支小圆点（流程图里的「○」）。"""
        self.ax.add_patch(Circle((x, y), r, facecolor=fill, edgecolor=edge, lw=1.0, zorder=5))
        return self

    def pill(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        s: str,
        fill: str = RED,
        color: str = WHITE,
        size: float = 11.0,
        bold: bool = True,
        edge: str | None = None,
    ) -> Scheme:
        """圆角实心标题条（顶部「队列1 / 队列2」那种）。"""
        self.ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                h,
                boxstyle=f"round,pad=0,rounding_size={min(h / 2, 8)}",
                facecolor=fill,
                edgecolor=edge or fill,
                lw=0.8,
                zorder=3,
            )
        )
        self.text(x + w / 2, y + h / 2, s, size=size, color=color, bold=bold, ha="center")
        return self

    def zone(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        title: str = "",
        fill: str = WHITE,
        edge: str = "#C9CDD3",
        dashed: bool = False,
        title_pos: str = "left",
        title_size: float = 10.5,
        title_color: str | None = None,
        rounding: float = 8.0,
        lw: float = 1.0,
    ) -> Scheme:
        """分区大色块，标题贴在框内上沿。"""
        self.ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                h,
                boxstyle=f"round,pad=0,rounding_size={rounding}",
                facecolor=fill,
                edgecolor=edge,
                lw=lw,
                linestyle=(0, (4, 3)) if dashed else "solid",
                zorder=1,
            )
        )
        if title:
            if title_pos == "left":
                tx, ha = x + 12, "left"
            elif title_pos == "right":
                tx, ha = x + w - 12, "right"
            else:
                tx, ha = x + w / 2, "center"
            self.text(
                tx,
                y + 15,
                title,
                size=title_size,
                color=title_color or INK,
                bold=True,
                ha=ha,
                zorder=4,
            )
        return self

    def box(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        s: str = "",
        fill: str = WHITE,
        edge: str = GRAY,
        color: str = INK,
        size: float = 10.0,
        bold: bool = False,
        dashed: bool = True,
        rounding: float = 3.0,
        lw: float = 1.0,
        zorder: int = 4,
    ) -> Scheme:
        """小方框（流程节点 / 模块）。"""
        self.ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                h,
                boxstyle=f"round,pad=0,rounding_size={rounding}",
                facecolor=fill,
                edgecolor=edge,
                lw=lw,
                linestyle=(0, (3, 2.5)) if dashed else "solid",
                zorder=zorder,
            )
        )
        if s:
            self.text(x + w / 2, y + h / 2, s, size=size, color=color, bold=bold, ha="center")
        return self

    def vbar(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        s: str,
        fill: str = BLUE,
        color: str = WHITE,
        size: float = 11.0,
    ) -> Scheme:
        """窄竖条 + 竖排文字（原图里「临床」「舌面象」那两条）。"""
        self.ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                h,
                boxstyle="round,pad=0,rounding_size=3",
                facecolor=fill,
                edgecolor=fill,
                lw=0.8,
                zorder=3,
            )
        )
        self.vtext(x + w / 2, y + h / 2, s, size=size, color=color, bold=True)
        return self

    # ------------------------------------------------------------------ #
    # 连线
    # ------------------------------------------------------------------ #
    def arrow(
        self,
        start: tuple[float, float],
        end: tuple[float, float],
        color: str = LINE,
        lw: float = 1.2,
        style: str = "-|>",
        dashed: bool = False,
        head: float = 9.0,
        zorder: int = 2,
    ) -> Scheme:
        """直线箭头。"""
        self.ax.add_patch(
            FancyArrowPatch(
                start,
                end,
                arrowstyle=style,
                mutation_scale=head,
                color=color,
                lw=lw,
                linestyle=(0, (4, 3)) if dashed else "solid",
                shrinkA=0,
                shrinkB=0,
                zorder=zorder,
            )
        )
        return self

    def chain(
        self,
        points: Sequence[tuple[float, float]],
        color: str = LINE,
        lw: float = 1.2,
        style: str = "-|>",
        dashed: bool = False,
        head: float = 9.0,
        zorder: int = 2,
    ) -> Scheme:
        """折线箭头（正交折角），最后一段带箭头。"""
        pts = list(points)
        if len(pts) < 2:
            return self
        codes = [MplPath.MOVETO] + [MplPath.LINETO] * (len(pts) - 1)
        self.ax.add_patch(
            FancyArrowPatch(
                path=MplPath(pts, codes),
                arrowstyle=style,
                mutation_scale=head,
                color=color,
                lw=lw,
                linestyle=(0, (4, 3)) if dashed else "solid",
                shrinkA=0,
                shrinkB=0,
                joinstyle="miter",
                zorder=zorder,
            )
        )
        return self

    # ------------------------------------------------------------------ #
    # 示意图元素
    # ------------------------------------------------------------------ #
    def net(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        layers: Sequence[int] = (5, 7, 3),
        node_r: float = 4.2,
        node_fill: str = BLUE_M,
        out_fill: str = RED,
        link_color: str = "#9AA6B4",
        link_lw: float = 0.45,
        highlight: Sequence[int] = (),
    ) -> Scheme:
        """小型神经网络示意图（层节点 + 全连接细线）。

        ``highlight`` 指定输出层哪些节点用 ``out_fill`` 着色（如「高风险」节点）。
        """
        n = len(layers)
        xs = [x + w * (i + 0.5) / n for i in range(n)]
        coords: list[list[tuple[float, float]]] = []
        for li, cnt in enumerate(layers):
            ys = [y + h * (j + 1) / (cnt + 1) for j in range(cnt)]
            coords.append([(xs[li], yy) for yy in ys])
        for li in range(n - 1):
            for p in coords[li]:
                for q in coords[li + 1]:
                    self.ax.plot(
                        [p[0], q[0]],
                        [p[1], q[1]],
                        color=link_color,
                        lw=link_lw,
                        alpha=0.6,
                        zorder=2,
                        solid_capstyle="round",
                    )
        for li, layer in enumerate(coords):
            for j, (px, py) in enumerate(layer):
                last = li == n - 1
                face = out_fill if (last and j in highlight) else (BLUE_M if not last else BLUE)
                self.ax.add_patch(
                    Circle((px, py), node_r, facecolor=face, edgecolor=WHITE, lw=0.9, zorder=3)
                )
        return self

    def legend(
        self,
        items: Iterable[tuple[str, str] | LegendItem],
        x: float,
        y: float,
        gap: float = 17.0,
        size: float = 9.5,
        kind: str = "dot",
        bg: str | None = None,
    ) -> Scheme:
        """图例：色块 + 标签，纵向排列。"""
        parsed: list[LegendItem] = []
        for it in items:
            parsed.append(it if isinstance(it, LegendItem) else LegendItem(it[0], it[1], kind))
        if bg:
            self.ax.add_patch(
                Rectangle((x - 6, y - 12), 100, gap * len(parsed) + 6, fc=bg, ec="none", zorder=2)
            )
        for i, item in enumerate(parsed):
            yy = y + i * gap
            if item.kind == "dot":
                self.ax.add_patch(
                    Circle((x, yy), 4.2, facecolor=item.color, edgecolor=WHITE, lw=0.8, zorder=5)
                )
            elif item.kind == "square":
                self.ax.add_patch(
                    Rectangle(
                        (x - 4, yy - 4),
                        8,
                        8,
                        facecolor=item.color,
                        edgecolor=WHITE,
                        lw=0.8,
                        zorder=5,
                    )
                )
            elif item.kind == "ring":
                self.ax.add_patch(
                    Circle((x, yy), 4.2, facecolor="none", edgecolor=item.color, lw=1.4, zorder=5)
                )
            else:
                self.ax.plot([x - 7, x + 7], [yy, yy], color=item.color, lw=1.6, zorder=5)
            self.text(x + 11, yy, item.label, size=size, color=INK)
        return self

    def deco(
        self,
        kind: str,
        x: float,
        y: float,
        w: float,
        h: float,
        seed: int = 7,
        frame: bool = True,
    ) -> Scheme:
        """示意图占位：``tongue`` 舌象、``slide`` 病理切片、``grid`` 特征图网格、``texture`` 组织纹理。"""
        if frame:
            self.ax.add_patch(
                Rectangle((x, y), w, h, facecolor=WHITE, edgecolor="#C9CDD3", lw=0.8, zorder=3)
            )
        rng = np.random.default_rng(seed)
        if kind == "tongue":
            self.ax.add_patch(
                Ellipse(
                    (x + w / 2, y + h / 2 + 2),
                    w * 0.74,
                    h * 0.72,
                    facecolor="#E88C8C",
                    edgecolor="#B85B5B",
                    lw=0.8,
                    zorder=4,
                )
            )
            self.ax.plot(
                [x + w / 2, x + w / 2],
                [y + h * 0.24, y + h * 0.76],
                color="#B85B5B",
                lw=0.7,
                zorder=5,
            )
            self.ax.add_patch(
                Ellipse(
                    (x + w / 2, y + h * 0.62),
                    w * 0.34,
                    h * 0.22,
                    facecolor="#F2C9C0",
                    edgecolor="none",
                    alpha=0.85,
                    zorder=5,
                )
            )
        elif kind == "slide":
            base = rng.random((14, 18))
            self.ax.imshow(
                base,
                extent=(x, x + w, y + h, y),
                cmap="Purples",
                alpha=0.85,
                aspect="auto",
                zorder=3.5,
            )
            for _ in range(9):
                cx, cy = rng.uniform(x + 4, x + w - 10), rng.uniform(y + 4, y + h - 10)
                self.ax.add_patch(
                    Ellipse(
                        (cx, cy),
                        rng.uniform(4, 11),
                        rng.uniform(3, 8),
                        facecolor="#6B4E8E",
                        edgecolor="none",
                        alpha=0.55,
                        zorder=4,
                    )
                )
        elif kind == "grid":
            n, m = 4, 5
            cw, ch = w / m, h / n
            for i in range(n):
                for j in range(m):
                    v = rng.uniform(0.08, 0.78)
                    self.ax.add_patch(
                        Rectangle(
                            (x + j * cw + 1.2, y + i * ch + 1.2),
                            cw - 2.4,
                            ch - 2.4,
                            facecolor=plt.cm.Blues(v),
                            edgecolor="none",
                            zorder=4,
                        )
                    )
        elif kind == "texture":
            for _ in range(26):
                cx, cy = rng.uniform(x + 3, x + w - 6), rng.uniform(y + 3, y + h - 6)
                self.ax.add_patch(
                    Ellipse(
                        (cx, cy),
                        rng.uniform(5, 13),
                        rng.uniform(4, 9),
                        facecolor="#9C7CB8",
                        edgecolor="none",
                        alpha=0.45,
                        zorder=4,
                    )
                )
        return self

    # ------------------------------------------------------------------ #
    # 卡片式版元（现代看板风：横幅 / 卡片 / 内嵌小图）
    # ------------------------------------------------------------------ #
    def banner(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        title: str,
        meta: str = "",
        fill: str = "#1B3A5C",
        color: str = WHITE,
        size: float = 13.0,
        meta_size: float = 8.5,
        rounding: float = 9.0,
    ) -> Scheme:
        """顶部深色横幅：左侧标题、右侧小字指标。"""
        self.ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                h,
                boxstyle=f"round,pad=0,rounding_size={rounding}",
                facecolor=fill,
                edgecolor="none",
                zorder=2,
            )
        )
        self.text(x + 18, y + h / 2, title, size=size, color=color, bold=True, zorder=6)
        if meta:
            self.text(
                x + w - 18, y + h / 2, meta, size=meta_size, color=color, ha="right", zorder=6
            )
        return self

    def card(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        title: str = "",
        badge: str = "",
        body: str = "",
        accent: str = BLUE,
        fill: str | None = None,
        dashed: bool = False,
        title_size: float = 10.5,
        body_size: float = 8.6,
        badge_size: float = 7.6,
        rounding: float = 7.0,
    ) -> Scheme:
        """卡片：淡色底 + 同色系细边 + 左上编号徽章 + 标题 + 正文要点。"""
        bg = fill if fill is not None else mix(accent, WHITE, 0.92)
        edge = mix(accent, WHITE, 0.60)
        self.ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                h,
                boxstyle=f"round,pad=0,rounding_size={rounding}",
                facecolor=bg,
                edgecolor=edge,
                lw=1.0,
                linestyle=(0, (4, 3)) if dashed else "solid",
                zorder=2,
            )
        )
        tx = x + 14
        if badge:
            bw = max(58.0, len(badge) * 5.4 + 14)
            self.ax.add_patch(
                FancyBboxPatch(
                    (x + 13, y + 11),
                    bw,
                    17,
                    boxstyle="round,pad=0,rounding_size=3",
                    facecolor=accent,
                    edgecolor="none",
                    zorder=3,
                )
            )
            self.text(
                x + 13 + bw / 2,
                y + 19.5,
                badge,
                size=badge_size,
                color=WHITE,
                bold=True,
                ha="center",
            )
            tx = x + 13 + bw + 9
        self.text(tx, y + 19.5, title, size=title_size, color=INK, bold=True)
        if body:
            self.text(
                x + 14, y + 36, body, size=body_size, color="#414C59", va="top", linespacing=1.6
            )
        return self

    def spark(
        self,
        kind: str,
        x: float,
        y: float,
        w: float,
        h: float,
        accent: str = BLUE,
        seed: int = 1,
        labels: Sequence[str] = (),
    ) -> Scheme:
        """卡片内嵌小图：``area`` 面积曲线、``sigmoid`` 风险曲线、``bars`` 关联强度、
        ``heat`` 注意力热图、``blocks`` 级联块、``km`` 两条生存阶梯、``net`` 网络。"""
        rng = np.random.default_rng(seed)
        edge = mix(accent, WHITE, 0.55)
        self.ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                h,
                boxstyle="round,pad=0,rounding_size=5",
                facecolor=WHITE,
                edgecolor=edge,
                lw=0.8,
                zorder=3,
            )
        )
        if kind == "net":
            self.net(x + 10, y + 8, w - 20, h - 16, layers=(4, 6, 3), node_r=2.8, link_lw=0.35)
            return self

        pad = 10.0
        ix, iy, iw, ih = x + pad, y + pad + 4, w - 2 * pad, h - 2 * pad - 6
        self.ax.plot([ix, ix + iw], [iy + ih, iy + ih], color=edge, lw=0.7, zorder=4)

        if kind == "area":
            for g in (0.33, 0.66):
                self.ax.plot(
                    [ix, ix + iw],
                    [iy + ih * g, iy + ih * g],
                    color=mix(accent, WHITE, 0.86),
                    lw=0.6,
                    zorder=4,
                )
            t = np.linspace(0, 1, 60)
            v = 0.28 + 0.55 * np.exp(-((t - 0.6) ** 2) / 0.06)
            pts = np.vstack([ix + t * iw, iy + ih - v * ih])
            self.ax.fill_between(
                pts[0], pts[1], iy + ih, color=mix(accent, WHITE, 0.72), zorder=4, linewidth=0
            )
            self.ax.plot(pts[0], pts[1], color=accent, lw=1.1, zorder=5)
        elif kind == "sigmoid":
            t = np.linspace(0, 1, 80)
            for col, shift in ((accent, 0.0), (RED, 0.16)):
                v = 1 / (1 + np.exp(-(t - 0.5 - shift) * 12))
                self.ax.plot(ix + t * iw, iy + ih - v * ih, color=col, lw=1.1, zorder=5)
            self.ax.plot(
                [ix, ix + iw],
                [iy + ih * 0.5, iy + ih * 0.5],
                color=GRAY,
                lw=0.6,
                ls=(0, (3, 3)),
                zorder=4,
            )
        elif kind == "bars":
            self.ax.plot([ix, ix], [iy, iy + ih], color=mix(accent, WHITE, 0.55), lw=0.7, zorder=4)
            vals = np.array([0.86, 0.66, 0.51, 0.33, 0.19])
            for i, v in enumerate(vals):
                yy = iy + ih * (i + 0.5) / len(vals)
                self.ax.plot(
                    [ix, ix + iw], [yy, yy], color=mix(accent, WHITE, 0.85), lw=5.5, zorder=4
                )
                self.ax.plot(
                    [ix, ix + iw * v],
                    [yy, yy],
                    color=accent,
                    lw=5.5,
                    alpha=0.85,
                    zorder=5,
                    solid_capstyle="butt",
                )
        elif kind == "heat":
            m = rng.random((9, 24)) ** 1.6
            self.ax.imshow(
                m,
                extent=(ix, ix + iw, iy + ih, iy),
                cmap="YlOrRd",
                aspect="auto",
                alpha=0.62,
                zorder=4,
                interpolation="nearest",
            )
        elif kind == "blocks":
            n = 4
            bw = (iw - (n - 1) * 6) / n
            for i in range(n):
                bx = ix + i * (bw + 6)
                bh = ih * (0.45 + 0.14 * i)
                self.ax.add_patch(
                    Rectangle(
                        (bx, iy + ih - bh),
                        bw,
                        bh,
                        facecolor=mix(accent, WHITE, 0.72 - i * 0.12),
                        edgecolor=accent,
                        lw=0.8,
                        zorder=4,
                    )
                )
        elif kind == "km":
            t = np.linspace(0, 1, 13)
            hi = np.clip(1 - 0.92 * (t**1.5), 0.08, 1)
            lo = np.clip(1 - 0.34 * (t**1.2), 0.6, 1)
            for v, col in ((lo, accent), (hi, RED)):
                self.ax.step(
                    ix + t * iw, iy + ih - v * ih, color=col, lw=1.3, zorder=5, where="post"
                )
            for i in (4, 7, 10):
                self.ax.plot(
                    [ix + t[i] * iw] * 2,
                    [iy + ih - lo[i] * ih, iy + ih - hi[i] * ih],
                    color=GRAY,
                    lw=0.5,
                    ls=(0, (2, 2)),
                    zorder=4,
                )
        for i, lab in enumerate(labels):
            self.text(
                ix + i * (iw / max(len(labels) - 1, 1)),
                y + h - 6,
                lab,
                size=6.8,
                color=MUTED,
                ha="center",
            )
        return self

    # ------------------------------------------------------------------ #
    # 导出
    # ------------------------------------------------------------------ #
    def draw(self) -> None:
        """画图题（其余图元在调用时已即时绘制）。"""
        if self.title:
            self.text(
                self.width / 2,
                self.height - 12,
                self.title,
                size=self.fontsize + 3.5,
                color=INK,
                bold=True,
                ha="center",
                va="bottom",
            )

    def save(
        self,
        out_path: str | Path,
        formats: list[str] | None = None,
        dpi: int = 600,
        close: bool = True,
    ) -> list[Path]:
        """导出 png / pdf / svg。"""
        self.draw()
        return finalize_figure(
            self.fig,
            out_path,
            formats=formats or ["png", "pdf"],
            dpi=dpi,
            pad=0.2,
            bbox_inches="tight",
            close=close,
        )


# --------------------------------------------------------------------------- #
# 内置预设：IMN 技术路线图（卡片看板版）
# --------------------------------------------------------------------------- #
ORANGE = "#C8862E"
NAVY = "#1B3A5C"
INK2 = "#414C59"


def imn_board() -> Scheme:
    """IMN 技术路线图的卡片看板版：横幅 + 数据源卡 + 四条研究内容卡（内嵌小图）+ 目标卡 + 创新点条。

    适合申请书「研究方案」首页或答辩 PPT 首屏。结构照搬自省自然申请书 V5 的图1，
    但改为卡片化版式，信息层级靠「编号徽章 + 主题色 + 内嵌小图」区分。
    """
    s = Scheme(width=1060, height=660, title="图 1　技术路线图", fontsize=9.5)

    s.banner(
        0,
        0,
        1060,
        46,
        "基于跨模态深度学习的特发性膜性肾病风险分层与证候分类",
        meta="多中心 IMN 队列　回顾 500 例 · 前瞻 200 例 · 随访 ≥ 12 个月",
        fill=NAVY,
        size=13.0,
    )

    # ---------------- 左列：数据来源 ----------------
    sources = [
        ("临床与实验室", "血常规 · 尿蛋白定量\n生化 · 抗 PLA2R 抗体"),
        ("舌象与面象", "颜色 · 形态 · 苔质\n标准化采集与深度特征"),
        ("中医证候", "气虚 · 血瘀 · 湿浊\n要素赋分与证候分型"),
        ("病理 WSI", "肾活检 HE / 银染\n全切片扫描与质控"),
    ]
    for i, (title, body) in enumerate(sources):
        y = 62 + i * 106
        s.card(24, y, 162, 94, title=title, body=body, accent=BLUE, body_size=8.3)
        s.arrow((188, y + 47), (210, y + 47), color=mix(BLUE, WHITE, 0.30), lw=1.0, style="-|>")

    # ---------------- 中部：四条研究内容 ----------------
    contents = [
        (
            "研究内容 1",
            "多模态动态数据集构建",
            "临床 12 项 + 舌面象 24 维 + 证候 6 要素 + 病理 WSI\n统一入组、随访与标注流程，按 7:3 划分训练 / 内部验证",
            "area",
            BLUE,
        ),
        (
            "研究内容 2",
            "证候—理化关联建模",
            "自注意力刻画证候与理化指标的非线性关联\nSHAP 归因量化各证候要素对风险的贡献方向",
            "bars",
            GREEN,
        ),
        (
            "研究内容 3",
            "病理 MIL 弱监督建模",
            "WSI → Patch 多实例包 → ResNet 特征\nMIL Attention 聚合，注意力热图定位关键肾小球",
            "heat",
            ORANGE,
        ),
        (
            "研究内容 4",
            "多模态融合与多任务预测",
            "跨模态注意力对齐，共享编码器 + 任务门控\n同步输出风险概率与证候分型，Kaplan-Meier 分层验证",
            "km",
            PURPLE,
        ),
    ]
    for i, (badge, title, body, kind, accent) in enumerate(contents):
        y = 62 + i * 124
        s.card(212, y, 560, 112, title=title, badge=badge, body=body, accent=accent)
        s.spark(kind, 568, y + 15, 190, 82, accent=accent, seed=17 + i)

    # ---------------- 右列：研究目标 ----------------
    goals = [
        (
            "风险分层模型",
            "C-index ≥ 0.78，外部队列验证\n论文 1 · 软件著作权 1",
            RED,
            "考核：C-index · 校准曲线",
        ),
        (
            "可解释证候图谱",
            "证候—理化—病理三向映射\n论文 1 · 发明专利 1",
            ORANGE,
            "考核：图谱覆盖率 · 一致性",
        ),
        (
            "临床决策支持",
            "分层—干预—随访闭环管理\n论文 1 · 系统 1",
            BLUE,
            "考核：预警提前量 · 使用率",
        ),
    ]
    for i, (title, body, accent, kpi) in enumerate(goals):
        y = 62 + i * 158
        s.card(788, y, 248, 126, title=title, body=body, accent=accent, fill=WHITE)
        s.ax.add_patch(
            Rectangle((788.6, y + 12), 3.4, 102, facecolor=accent, edgecolor="none", zorder=3)
        )
        s.ax.plot(
            [802, 1022],
            [y + 88, y + 88],
            color=mix(accent, WHITE, 0.68),
            lw=0.7,
            ls=(0, (3, 3)),
            zorder=3,
        )
        s.text(806, y + 103, kpi, size=7.2, color=mix(accent, INK, 0.40))

    # ---------------- 底部：创新点 ----------------
    s.ax.add_patch(
        FancyBboxPatch(
            (24, 562),
            1012,
            52,
            boxstyle="round,pad=0,rounding_size=6",
            facecolor="#F4F6F9",
            edgecolor="#DDE3EA",
            lw=0.8,
            zorder=1,
        )
    )
    s.text(40, 588, "创新点", size=9.5, color=NAVY, bold=True)
    points = [
        "首次将舌面象与病理 WSI 纳入同一预后模型",
        "证候要素的可计算化与可解释归因",
        "弱监督 MIL 破解病理标注稀缺",
    ]
    for i, p in enumerate(points):
        cx = 118 + i * 302
        s.dot(cx, 588, r=5.2, fill=NAVY, edge=NAVY)
        s.text(cx, 588, f"{i + 1}", size=7.4, color=WHITE, bold=True, ha="center")
        s.text(cx + 13, 588, p, size=8.6, color=INK2)

    return s
