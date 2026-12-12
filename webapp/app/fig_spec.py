"""投稿图表体检：尺寸换算、字号在最终印刷尺寸下的实际大小、配色可辨性、导出图实测。

只做**两件**「投出去之前必须过一遍、但没人替你算」的事：

1. **尺寸与字号缩水**：期刊单栏 89 mm、双栏 183 mm、300 dpi，画布该给多少像素；
   以及在 3000 px 画布上写 12 pt，缩到 89 mm 后印出来只剩 4.2 pt —— 这张图会被要求重做。
2. **配色可辨性**：8% 男性有红绿色盲；红绿两条线在 deuteranopia 下会变成同一条橄榄色。
   用 Machado(2009) 矩阵模拟三种色盲，再算 CIELAB 的 ΔE 与灰度亮度差。

**刻意不做**：读图片文件的 dpi/像素/命名/标识符 —— 那是「投稿交付 · 投稿素材体检」
（`kunai_std.serving.repro:precheck`）已经实现的批量扫描，重复实现只会让两处结论打架。

出处：《科研可视化 —— Nature 级顶刊图表从入门到精通指南》第 8 章（配色）与第 10 章
（发表级图片输出、期刊尺寸标准表）。
"""

from __future__ import annotations

import math

JOURNALS = {
    "nature": {"cn": "Nature", "single": 89, "double": 183, "max_h": 247,
               "fmt": "EPS/PDF", "dpi": "300–600"},
    "science": {"cn": "Science", "single": 55, "double": 178, "max_h": 227,
                "fmt": "EPS/PDF", "dpi": "300–600"},
    "cell": {"cn": "Cell", "single": 85, "double": 174, "max_h": 225,
             "fmt": "TIFF/EPS", "dpi": "300–600"},
    "nejm": {"cn": "NEJM", "single": 85, "double": 170, "max_h": 225,
             "fmt": "TIFF/EPS", "dpi": "300"},
    "lancet": {"cn": "Lancet", "single": 90, "double": 180, "max_h": 230,
               "fmt": "TIFF/PDF", "dpi": "300–600"},
    "jama": {"cn": "JAMA", "single": 88, "double": 178, "max_h": 230,
             "fmt": "TIFF/EPS", "dpi": "300"},
    "bmj": {"cn": "BMJ", "single": 88, "double": 178, "max_h": 230,
            "fmt": "TIFF/EPS", "dpi": "300"},
    "plos": {"cn": "PLoS ONE", "single": 175, "double": 175, "max_h": 210,
             "fmt": "TIFF/EPS", "dpi": "300–600"},
}

PALETTES = {
    "nature8": ["#7F3C8D", "#11A579", "#3969AC", "#F2B701",
                "#E73F74", "#80BA5A", "#E68310", "#008695"],
    "viridis6": ["#440154", "#414487", "#2A788E", "#22A884", "#7AD151", "#FDE725"],
    "gray5": ["#1A1A1A", "#4D4D4D", "#808080", "#B3B3B3", "#E6E6E6"],
    "redgreen": ["#D62728", "#2CA02C"],
}


# ---------------------------------------------------------------- 颜色数学
def _hex_rgb(s: str) -> tuple[float, float, float]:
    t = str(s).strip().lstrip("#")
    if len(t) == 3:
        t = "".join(c * 2 for c in t)
    if len(t) != 6:
        raise ValueError(f"颜色「{s}」不是合法的十六进制（要 #RRGGBB）")
    try:
        return tuple(int(t[i:i + 2], 16) / 255.0 for i in (0, 2, 4))   # type: ignore[return-value]
    except ValueError as exc:
        raise ValueError(f"颜色「{s}」里有非十六进制字符") from exc


def _to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _to_srgb(c: float) -> float:
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def _rgb2lab(rgb: tuple[float, float, float]) -> tuple[float, float, float]:
    r, g, b = (_to_linear(x) for x in rgb)
    X = 0.4124564 * r + 0.3575761 * g + 0.1804375 * b
    Y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    Z = 0.0193339 * r + 0.1191920 * g + 0.9503041 * b
    xr, yr, zr = X / 0.95047, Y / 1.0, Z / 1.08883

    def f(t: float) -> float:
        return t ** (1 / 3) if t > 216 / 24389 else (841 / 108) * t + 4 / 29

    fx, fy, fz = f(xr), f(yr), f(zr)
    return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))


def _de76(a, b) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


# Machado et al. (2009) 的 3×3 矩阵，severity=1.0，作用在**线性** RGB 上
CVD = {
    "protan": ((0.152286, 1.052583, -0.204868),
               (0.114503, 0.786281, 0.099216),
               (-0.003882, -0.048116, 1.051998)),
    "deutan": ((0.367322, 0.860646, -0.227968),
               (0.280085, 0.672501, 0.047413),
               (-0.011820, 0.042940, 0.968881)),
    "tritan": ((1.255528, -0.076749, -0.178779),
               (-0.078411, 0.930809, 0.147602),
               (0.004733, 0.691367, 0.303900)),
}
CVD_CN = {"protan": "红色盲", "deutan": "绿色盲", "tritan": "蓝色盲"}


def _simulate(rgb: tuple[float, float, float], kind: str) -> tuple[float, float, float]:
    lin = [_to_linear(x) for x in rgb]
    M = CVD[kind]
    out = [sum(M[i][j] * lin[j] for j in range(3)) for i in range(3)]
    return tuple(_to_srgb(x) for x in out)     # type: ignore[return-value]


def _luminance(rgb: tuple[float, float, float]) -> float:
    r, g, b = (_to_linear(x) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(l1: float, l2: float) -> float:
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


# ---------------------------------------------------------------- ① 规格换算
def convert(payload: dict) -> dict:
    key = str(payload.get("journal") or "nature").lower()
    if key not in JOURNALS:
        raise ValueError(f"未知期刊：{key}")
    j = JOURNALS[key]
    col = str(payload.get("column") or "single")
    width = payload.get("width_mm")
    if width in (None, "", 0):
        width = j["single"] if col == "single" else j["double"]
    width = float(width)
    if not 30 <= width <= 400:
        raise ValueError("图宽应在 30–400 mm 之间")
    dpi = float(payload.get("dpi") or 300)
    if not 72 <= dpi <= 1200:
        raise ValueError("dpi 应在 72–1200 之间")
    canvas_px = float(payload.get("canvas_px") or 0)
    font_pt = float(payload.get("font_pt") or 0)
    line_pt = float(payload.get("line_pt") or 0)
    height_mm = payload.get("height_mm")

    need_px = int(round(width / 25.4 * dpi))
    out = {
        "journal": j["cn"],
        "column": col,
        "width_mm": round(width, 1),
        "height_mm": None if height_mm in (None, "", 0) else round(float(height_mm), 1),
        "dpi": dpi,
        "need_px": need_px,
        "need_px_600": int(round(width / 25.4 * 600)),
        "width_in": round(width / 25.4, 3),
        "format": j["fmt"],
        "dpi_note": j["dpi"],
        "max_h": j["max_h"],
        "checks": [],
    }
    checks = out["checks"]

    if out["height_mm"] and out["height_mm"] > j["max_h"]:
        checks.append({"key": "height", "ok": False,
                       "msg": f"高度 {out['height_mm']} mm 超过 {j['cn']} 的上限 {j['max_h']} mm"})
    elif out["height_mm"]:
        checks.append({"key": "height", "ok": True,
                       "msg": f"高度 {out['height_mm']} mm，在 {j['cn']} 的 {j['max_h']} mm 以内"})

    if col in ("single", "double"):
        want = j["single"] if col == "single" else j["double"]
        if abs(width - want) <= 2:
            checks.append({"key": "width", "ok": True,
                           "msg": f"{'单' if col == 'single' else '双'}栏 {want} mm，宽度匹配"})
        else:
            checks.append({"key": "width", "ok": False,
                           "msg": f"{j['cn']} {'单' if col == 'single' else '双'}栏标准是 {want} mm，"
                                  f"当前 {width:g} mm 会被缩放到栏宽，比例会变"})

    if dpi < 300:
        checks.append({"key": "dpi", "ok": False,
                       "msg": f"{dpi:g} dpi 低于多数期刊要求的 300 dpi"})
    elif dpi < 600 and j["dpi"].endswith("600"):
        checks.append({"key": "dpi", "ok": True,
                       "msg": f"{dpi:g} dpi 达标；含细线或半色调时建议 600 dpi"})
    else:
        checks.append({"key": "dpi", "ok": True, "msg": f"{dpi:g} dpi 达标"})

    # 字号缩水：画布 px 在 dpi 下的物理宽度 → 缩到目标栏宽的因子
    if canvas_px > 0 and font_pt > 0:
        phys_mm = canvas_px / dpi * 25.4
        scale = width / phys_mm
        eff = font_pt * scale
        out["font"] = {
            "canvas_px": int(canvas_px),
            "canvas_mm": round(phys_mm, 2),
            "scale": round(scale, 4),
            "src_pt": font_pt,
            "eff_pt": round(eff, 2),
            "min_pt": 5.0,
        }
        if eff < 5:
            checks.append({"key": "font", "ok": False,
                           "msg": f"字号缩水严重：{font_pt:g} pt 印出来只有 {eff:.1f} pt"
                                  "（下限 5 pt），审稿人一定会要求重做"})
        elif eff < 7:
            checks.append({"key": "font", "ok": True,
                           "msg": f"有效字号 {eff:.1f} pt：过线但偏小，正文标签建议 ≥ 7 pt"})
        else:
            checks.append({"key": "font", "ok": True, "msg": f"有效字号 {eff:.1f} pt，合适"})
        if line_pt > 0:
            eff_l = line_pt * scale
            out["line"] = {"src_pt": line_pt, "eff_pt": round(eff_l, 2), "min_pt": 0.25}
            checks.append({"key": "line", "ok": eff_l >= 0.25,
                           "msg": f"有效线宽 {eff_l:.2f} pt"
                                  + ("（低于 0.25 pt，印刷会断线）" if eff_l < 0.25 else "")})
        # 把画布按目标宽度重画需要多少像素
        out["advice"] = {
            "redraw_px": need_px,
            "font_pt_at_canvas": round(7.0 / scale, 1) if scale > 0 else None,
        }

    bad = [c for c in checks if not c["ok"]]
    out["passed"] = not bad
    out["verdict"] = ("全部通过" if not bad else f"{len(bad)} 项需要改：" + "；".join(c["msg"] for c in bad[:3]))
    return out


# ---------------------------------------------------------------- ② 配色可辨性
def palette(payload: dict) -> dict:
    raw = payload.get("colors")
    if isinstance(raw, str):
        raw = [x for x in raw.replace("，", ",").split(",") if x.strip()]
    colors = [str(x).strip() for x in (raw or []) if str(x).strip()]
    if len(colors) < 2:
        raise ValueError("至少给两个颜色")
    if len(colors) > 12:
        raise ValueError("超过 12 种颜色，分类色板已经不可读了；建议合并类别或改用分面")
    rgbs = [_hex_rgb(c) for c in colors]
    labs = [_rgb2lab(c) for c in rgbs]
    lums = [_luminance(c) for c in rgbs]
    sims = {k: [_simulate(c, k) for c in rgbs] for k in CVD}
    sim_labs = {k: [_rgb2lab(c) for c in v] for k, v in sims.items()}

    pairs = []
    worst = {"normal": (1e9, None), "deutan": (1e9, None), "protan": (1e9, None),
             "tritan": (1e9, None), "gray": (1e9, None)}
    for i in range(len(colors)):
        for j in range(i + 1, len(colors)):
            d = _de76(labs[i], labs[j])
            dd = _de76(sim_labs["deutan"][i], sim_labs["deutan"][j])
            dp = _de76(sim_labs["protan"][i], sim_labs["protan"][j])
            dt = _de76(sim_labs["tritan"][i], sim_labs["tritan"][j])
            dl = abs(lums[i] - lums[j]) * 100
            pairs.append({"a": i + 1, "b": j + 1,
                          "dE": round(d, 1), "deutan": round(dd, 1),
                          "protan": round(dp, 1), "tritan": round(dt, 1),
                          "dlum": round(dl, 1)})
            for k, v in (("normal", d), ("deutan", dd), ("protan", dp),
                         ("tritan", dt), ("gray", dl)):
                if v < worst[k][0]:
                    worst[k] = (v, (i + 1, j + 1))

    min_de = min(p["dE"] for p in pairs)
    min_cvd = min(min(p["deutan"], p["protan"], p["tritan"]) for p in pairs)
    min_gray = min(p["dlum"] for p in pairs)
    contrast = [round(_contrast(l, 1.0), 2) for l in lums]

    checks = []
    checks.append({"key": "normal", "ok": min_de >= 15,
                   "msg": f"正常视觉最小 ΔE={min_de:.1f}"
                          + ("" if min_de >= 15 else "（<15，两色容易被看成同一色）")})
    checks.append({"key": "cvd", "ok": min_cvd >= 10,
                   "msg": f"色盲模拟后最小 ΔE={min_cvd:.1f}"
                          + ("" if min_cvd >= 10 else "（<10，色盲读者分不开，需换色或加形状/线型区分）")})
    checks.append({"key": "gray", "ok": min_gray >= 8,
                   "msg": f"灰度亮度差最小 {min_gray:.1f}"
                          + ("" if min_gray >= 8 else "（<8，黑白打印会糊成一片）")})

    return {
        "colors": colors,
        "lab": [{"L": round(l[0], 1), "a": round(l[1], 1), "b": round(l[2], 1)} for l in labs],
        "lum": [round(x * 100, 1) for x in lums],
        "contrast_white": contrast,
        "pairs": pairs,
        "worst": {k: {"value": round(v[0], 1) if k != "gray" else round(v[0], 1),
                      "pair": v[1]} for k, v in worst.items()},
        "min_de": round(min_de, 1),
        "min_de_cvd": round(min_cvd, 1),
        "min_dlum": round(min_gray, 1),
        "checks": checks,
        "passed": all(c["ok"] for c in checks),
        "simulated": {k: ["#%02X%02X%02X" % tuple(int(round(x * 255)) for x in v)
                          for v in sims[k]] for k in CVD},
        "caveat": "ΔE 用 CIE76（够判断「是否可辨」，不做精细色差评价）；色盲模拟用 Machado 2009 "
                  "severity=1.0，是「完全色盲」的极端情形 —— 通过它说明不是靠颜色硬分，"
                  "但正式投稿建议同时用线型、形状、直接标注把组别区分开。",
    }


MANIFEST = {
    "journals": [{"key": k, "cn": v["cn"], "single": v["single"], "double": v["double"],
                  "max_h": v["max_h"], "fmt": v["fmt"], "dpi": v["dpi"]}
                 for k, v in JOURNALS.items()],
    "palettes": PALETTES,
}


def demo(part: str) -> dict:
    if part == "convert":
        # 3000 px 宽是「10 英寸 @300 dpi」的常见导出尺寸；缩到 89 mm 后 12 pt 只剩 4.2 pt，
        # 这正是投稿被打回的典型情形，所以拿它当示例。
        return {"journal": "nature", "column": "single", "dpi": 300,
                "canvas_px": 3000, "font_pt": 12, "line_pt": 0.75, "height_mm": 120,
                "note": "3000 px 的画布、12 pt 字，缩到 Nature 单栏 89 mm 后只剩 4 pt 出头 —— "
                        "投稿被打回的典型情形。"}
    if part == "palette":
        return {"colors": PALETTES["nature8"],
                "note": "Nature 官方 8 色；再试 redgreen（#D62728 / #2CA02C）看色盲模拟会怎样。"}
    raise ValueError(f"未知部分：{part}")
