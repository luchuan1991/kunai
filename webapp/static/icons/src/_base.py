"""图标几何基础库：形状构造、三套 skin 渲染、几何断言、路径包围盒。

每个图标只写几何（形状 + 角色），颜色与线宽全部由 render() 按 skin 决定。
零依赖：只用标准库拼字符串，不引入 svgwrite / cairosvg / Pillow。

角色（role）决定各 skin 下的填充：
    body  主体轮廓        line 不填 / tint 分类色 12% / bold 不填
    part  需要强调的部件  line 不填 / tint 分类色 12% / bold 实色
    line  开放线条        三套都不填
    dot   实心小点        三套都实色（核仁、穴位中心这类本来就是点）
bold 不把 body 也填实：单色图标里 body 一旦填满，画在里面的结构（核、网格）
就和底色同色，整张图只剩一块剪影。
"""
from __future__ import annotations

import math
import re

VIEWBOX = "0 0 24 24"
SAFE = (2.0, 22.0)
RX = 2
STROKE = {"line": 1.5, "tint": 1.5, "bold": 2.0}
SKINS = ("line", "tint", "bold")
TINT_OPACITY = "0.12"

# 分类 → (中文名, 淡彩主题色)。三套 skin 都从这一处取色。
CATS = {
    "cell": ("细胞与组织", "#2C6FB5"),
    "molecule": ("分子与通路", "#2A9D8F"),
    "lab": ("实验器材", "#6B7280"),
    "dl": ("深度学习算子", "#C2454D"),
    "flow": ("研究流程", "#8B6BB1"),
    "tcm": ("中医图示", "#B8860B"),
    "renal": ("肾脏与透析", "#2A7F8E"),
    "ml": ("机器学习", "#3C6E71"),
    "llm": ("大模型与智能体", "#5B4B8A"),
    "biomed": ("生物医学总览", "#1B2A41"),
    "celltype": ("细胞类型", "#C2454D"),
    "herb": ("中药图鉴", "#8C6A3F"),
}


# ------------------------------------------------------------------ 数字
def fmt(v: float) -> str:
    """一位小数，去掉多余的 .0，避免出现 -0。"""
    s = f"{v:.1f}"
    if s.endswith(".0"):
        s = s[:-2]
    return "0" if s in ("-0", "-0.0") else s


def on_grid(v: float) -> bool:
    return abs(v * 2 - round(v * 2)) < 1e-6


# ------------------------------------------------------------------ 形状
def circle(cx, cy, r, role="body"):
    return {"k": "circle", "cx": cx, "cy": cy, "r": r, "role": role}


def rect(x, y, w, h, role="body"):
    return {"k": "rect", "x": x, "y": y, "w": w, "h": h, "role": role}


def line(x1, y1, x2, y2):
    return {"k": "line", "x1": x1, "y1": y1, "x2": x2, "y2": y2, "role": "line"}


def path(d, role="line"):
    return {"k": "path", "d": d, "role": role}


def arc(cx, cy, r, a0, a1, role="line"):
    """圆弧，角度按 SVG 屏幕坐标（0° 向右，90° 向下），从 a0 顺时针画到 a1。"""
    p0 = (cx + r * math.cos(math.radians(a0)), cy + r * math.sin(math.radians(a0)))
    p1 = (cx + r * math.cos(math.radians(a1)), cy + r * math.sin(math.radians(a1)))
    large = 1 if (a1 - a0) % 360 > 180 else 0
    d = f"M{fmt(p0[0])} {fmt(p0[1])}A{fmt(r)} {fmt(r)} 0 {large} 1 {fmt(p1[0])} {fmt(p1[1])}"
    return path(d, role)


# ------------------------------------------------------------------ 路径采样
_TOK = re.compile(r"[MLHVCSQTAZmlhvcsqtaz]|-?\d*\.?\d+(?:e-?\d+)?")


def _arc_points(x1, y1, rx, ry, phi, fa, fs, x2, y2, n=24):
    """SVG 端点式圆弧 → 中心式，再均匀采样（W3C SVG 附录 F.6.5）。"""
    if rx == 0 or ry == 0:
        return [(x2, y2)]
    cp, sp = math.cos(math.radians(phi)), math.sin(math.radians(phi))
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    x1p, y1p = cp * dx + sp * dy, -sp * dx + cp * dy
    lam = (x1p ** 2) / rx ** 2 + (y1p ** 2) / ry ** 2
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num = rx ** 2 * ry ** 2 - rx ** 2 * y1p ** 2 - ry ** 2 * x1p ** 2
    den = rx ** 2 * y1p ** 2 + ry ** 2 * x1p ** 2
    k = math.sqrt(max(0.0, num / den)) if den else 0.0
    if fa == fs:
        k = -k
    cxp, cyp = k * rx * y1p / ry, -k * ry * x1p / rx
    cx = cp * cxp - sp * cyp + (x1 + x2) / 2
    cy = sp * cxp + cp * cyp + (y1 + y2) / 2

    def ang(ux, uy, vx, vy):
        a = math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
        return a

    t1 = ang(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dt = ang((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if not fs and dt > 0:
        dt -= 2 * math.pi
    elif fs and dt < 0:
        dt += 2 * math.pi
    pts = []
    for i in range(1, n + 1):
        t = t1 + dt * i / n
        pts.append((cx + rx * math.cos(t) * cp - ry * math.sin(t) * sp,
                    cy + rx * math.cos(t) * sp + ry * math.sin(t) * cp))
    return pts


def path_points(d: str):
    """只支持绝对坐标命令（M L H V C S Q A Z），生成器里也只写绝对坐标。"""
    toks = _TOK.findall(d)
    pts, i, cmd = [], 0, None
    x = y = sx = sy = 0.0
    last_c2 = None

    def num():
        nonlocal i
        v = float(toks[i]); i += 1
        return v

    def bez(p0, p1, p2, p3, n=16):
        out = []
        for j in range(1, n + 1):
            t = j / n
            mt = 1 - t
            out.append((mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t ** 3 * p3[0],
                        mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t ** 3 * p3[1]))
        return out

    while i < len(toks):
        if re.fullmatch(r"[A-Za-z]", toks[i]):
            cmd = toks[i]; i += 1
            if cmd.islower():
                raise ValueError("只允许绝对坐标命令：" + d)
            if cmd == "Z":
                pts.append((sx, sy)); x, y = sx, sy; last_c2 = None
                continue
        if cmd == "M":
            x, y = num(), num(); sx, sy = x, y; pts.append((x, y)); cmd = "L"; last_c2 = None
        elif cmd == "L":
            x, y = num(), num(); pts.append((x, y)); last_c2 = None
        elif cmd == "H":
            x = num(); pts.append((x, y)); last_c2 = None
        elif cmd == "V":
            y = num(); pts.append((x, y)); last_c2 = None
        elif cmd == "C":
            c1 = (num(), num()); c2 = (num(), num()); p = (num(), num())
            pts += bez((x, y), c1, c2, p); x, y = p; last_c2 = c2
        elif cmd == "S":
            c1 = (2 * x - last_c2[0], 2 * y - last_c2[1]) if last_c2 else (x, y)
            c2 = (num(), num()); p = (num(), num())
            pts += bez((x, y), c1, c2, p); x, y = p; last_c2 = c2
        elif cmd == "Q":
            q = (num(), num()); p = (num(), num())
            c1 = (x + 2 / 3 * (q[0] - x), y + 2 / 3 * (q[1] - y))
            c2 = (p[0] + 2 / 3 * (q[0] - p[0]), p[1] + 2 / 3 * (q[1] - p[1]))
            pts += bez((x, y), c1, c2, p); x, y = p; last_c2 = None
        elif cmd == "A":
            rx, ry, phi = num(), num(), num()
            fa, fs = int(num()), int(num())
            nx, ny = num(), num()
            pts += _arc_points(x, y, rx, ry, phi, fa, fs, nx, ny); x, y = nx, ny; last_c2 = None
        else:
            raise ValueError(f"不支持的路径命令 {cmd}：{d}")
    return pts


def shape_points(s):
    k = s["k"]
    if k == "circle":
        return [(s["cx"] + s["r"] * math.cos(t / 16 * math.pi), s["cy"] + s["r"] * math.sin(t / 16 * math.pi))
                for t in range(32)]
    if k == "rect":
        return [(s["x"], s["y"]), (s["x"] + s["w"], s["y"] + s["h"])]
    if k == "line":
        return [(s["x1"], s["y1"]), (s["x2"], s["y2"])]
    return path_points(s["d"])


def bbox(shapes):
    pts = [p for s in shapes for p in shape_points(s)]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


# ------------------------------------------------------------------ 断言
def assert_geometry(icon_id, icon):
    errs = []
    if not re.fullmatch(r"[a-z][a-z0-9_]*", icon_id):
        errs.append("命名不合规")
    x0, y0, x1, y1 = bbox(icon["shapes"])
    if x0 < SAFE[0] - 1e-6 or y0 < SAFE[0] - 1e-6 or x1 > SAFE[1] + 1e-6 or y1 > SAFE[1] + 1e-6:
        errs.append(f"超出安全区 bbox=({x0:.2f},{y0:.2f},{x1:.2f},{y1:.2f})")
    for s in icon["shapes"]:
        if s["k"] == "circle" and not (on_grid(s["cx"]) and on_grid(s["cy"])):
            errs.append(f"圆心不在 0.5 网格：{s}")
        if s["k"] == "line" and not all(on_grid(s[a]) for a in ("x1", "y1", "x2", "y2")):
            errs.append(f"直线端点不在 0.5 网格：{s}")
        if s["k"] == "rect" and not all(on_grid(s[a]) for a in ("x", "y", "w", "h")):
            errs.append(f"矩形不在 0.5 网格：{s}")
    if errs:
        raise AssertionError(icon_id + "：" + "；".join(errs))


# ------------------------------------------------------------------ 渲染
def _fill_attr(role, skin, color):
    if role == "dot":
        return ' fill="currentColor" stroke="none"'
    if skin == "tint" and role in ("body", "part"):
        return f' fill="{color}" fill-opacity="{TINT_OPACITY}"'
    if skin == "bold" and role == "part":
        return ' fill="currentColor"'
    return ""


def _el(s, skin, color):
    f = _fill_attr(s["role"], skin, color)
    k = s["k"]
    if k == "circle":
        return f'<circle cx="{fmt(s["cx"])}" cy="{fmt(s["cy"])}" r="{fmt(s["r"])}"{f}/>'
    if k == "rect":
        return (f'<rect x="{fmt(s["x"])}" y="{fmt(s["y"])}" width="{fmt(s["w"])}" '
                f'height="{fmt(s["h"])}" rx="{RX}"{f}/>')
    if k == "line":
        return f'<line x1="{fmt(s["x1"])}" y1="{fmt(s["y1"])}" x2="{fmt(s["x2"])}" y2="{fmt(s["y2"])}"/>'
    return f'<path d="{s["d"]}"{f}/>'


def render(icon, skin):
    color = CATS[icon["cat"]][1]
    body = "".join(_el(s, skin, color) for s in icon["shapes"])
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{VIEWBOX}" width="24" height="24" '
            f'fill="none" stroke="currentColor" stroke-width="{STROKE[skin]}" '
            f'stroke-linecap="round" stroke-linejoin="round">{body}</svg>\n')
