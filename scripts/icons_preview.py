"""图标预览：把 icons.js 里的 32 个图标画成一张对照图，人工核对形状。

为什么不用浏览器截图
--------------------
这里只需要判断「图形对不对」，不需要样式与字体。用 matplotlib 直接解析
SVG 的 path/circle/rect 更快，也不依赖 cairo 之类的本地库。
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, PathPatch, Rectangle  # noqa: E402
from matplotlib.path import Path as MPath  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "_outputs" / "icon_paths.json"
OUT = ROOT / "_outputs" / "icons_preview.png"

NUM = re.compile(r"-?\d*\.?\d+(?:e-?\d+)?")


def _path_from_d(d: str) -> MPath:
    """把 SVG path 的 d 属性转成 matplotlib Path（支持 M/L/H/V/C/Z 及其相对形式）。"""
    tokens = re.findall(r"[MmLlHhVvCcSsZz]|-?\d*\.?\d+", d)
    verts: list[tuple[float, float]] = []
    codes: list[int] = []
    x = y = 0.0
    start = (0.0, 0.0)
    last_c2: tuple[float, float] | None = None
    i = 0
    cmd = "M"
    while i < len(tokens):
        tok = tokens[i]
        if tok.isalpha():
            cmd = tok
            i += 1
            if cmd in "Zz":
                verts.append(start)
                codes.append(MPath.CLOSEPOLY)
                x, y = start
                continue
        rel = cmd.islower()
        c = cmd.upper()
        if c in ("M", "L"):
            nx, ny = float(tokens[i]), float(tokens[i + 1])
            i += 2
            if rel:
                nx, ny = x + nx, y + ny
            x, y = nx, ny
            verts.append((x, y))
            codes.append(MPath.MOVETO if c == "M" else MPath.LINETO)
            if c == "M":
                start = (x, y)
                cmd = "l" if rel else "L"      # 后续坐标按 lineto 处理
        elif c == "H":
            nx = float(tokens[i]); i += 1
            x = x + nx if rel else nx
            verts.append((x, y)); codes.append(MPath.LINETO)
        elif c == "V":
            ny = float(tokens[i]); i += 1
            y = y + ny if rel else ny
            verts.append((x, y)); codes.append(MPath.LINETO)
        elif c == "C":
            vals = [float(t) for t in tokens[i:i + 6]]
            i += 6
            pts = [(vals[0], vals[1]), (vals[2], vals[3]), (vals[4], vals[5])]
            if rel:
                pts = [(x + px, y + py) for px, py in pts]
            for px, py in pts:
                verts.append((px, py)); codes.append(MPath.CURVE4)
            x, y = pts[-1]
            last_c2 = pts[1]
        elif c == "S":
            # 平滑三次贝塞尔：第一个控制点由上一段控制点反射得到
            vals = [float(t) for t in tokens[i:i + 4]]
            i += 4
            c2 = (vals[0], vals[1]); end = (vals[2], vals[3])
            if rel:
                c2 = (x + c2[0], y + c2[1]); end = (x + end[0], y + end[1])
            c1 = (2 * x - last_c2[0], 2 * y - last_c2[1]) if last_c2 else (x, y)
            for pt in (c1, c2, end):
                verts.append(pt); codes.append(MPath.CURVE4)
            x, y = end
            last_c2 = c2
        else:
            i += 1
    return MPath(verts, codes)


def _draw(ax, frag: str) -> None:
    root = ET.fromstring("<g>" + frag + "</g>")
    for el in root:
        tag = el.tag.split("}")[-1]
        # 与浏览器一致的线框：不填充、只描边
        st = dict(fill=False, facecolor="none", edgecolor="#2f6bff", lw=1.7,
                  capstyle="round", joinstyle="round", zorder=2)
        if tag == "path":
            ax.add_patch(PathPatch(_path_from_d(el.get("d", "")), **st))
        elif tag == "circle":
            ax.add_patch(Circle((float(el.get("cx", 0)), float(el.get("cy", 0))),
                                float(el.get("r", 0)), **st))
        elif tag == "rect":
            ax.add_patch(Rectangle((float(el.get("x", 0)), float(el.get("y", 0))),
                                   float(el.get("width", 0)), float(el.get("height", 0)),
                                   **st))
        elif tag == "line":
            ax.plot([float(el.get("x1", 0)), float(el.get("x2", 0))],
                    [float(el.get("y1", 0)), float(el.get("y2", 0))],
                    color="#2f6bff", lw=1.7, solid_capstyle="round")


def main() -> int:
    data = json.loads(SRC.read_text(encoding="utf-8"))
    names = list(data)
    cols = 8
    rows = (len(names) + cols - 1) // cols
    fig, axes = plt.subplots(rows, cols, figsize=(cols * 1.35, rows * 1.5))
    for k, name in enumerate(names):
        ax = axes[k // cols][k % cols]
        _draw(ax, data[name])
        ax.set_xlim(-1, 25); ax.set_ylim(25, -1)     # y 轴翻转，与 SVG 一致
        ax.set_aspect("equal"); ax.axis("off")
        ax.set_title(name, fontsize=8, color="#475569")
        ax.add_patch(Rectangle((0.5, 0.5), 23, 23, fill=False,
                               edgecolor="#e6e9f0", lw=0.8, zorder=1))
    for k in range(len(names), rows * cols):
        axes[k // cols][k % cols].axis("off")
    fig.tight_layout()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=150, facecolor="white")
    print(f"已渲染 {OUT}（{len(names)} 个）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
