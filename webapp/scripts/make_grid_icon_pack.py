"""把 4x4 BioRender 风格图标网格切成单图并矢量化。

输入：var/ai_grid/batch_01 .. batch_72 中各一张 1024x1024 网格图。
输出：static/draw/ai_grid/{schematic,contrast}/<id>.svg + draw_assets_ai_grid.js

第二套高对比风格由描摹后的 SVG 程序化换色生成，不额外消耗图像 credits。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import vtracer
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "webapp"
GRID = WEB / "var" / "ai_grid"
BATCHES = json.loads((WEB / "var" / "grid_batches.json").read_text(encoding="utf-8"))
OUT = WEB / "static" / "draw" / "ai_grid"
CATALOG = WEB / "static" / "assets" / "draw_assets_ai_grid.js"


def find_grid(batch_no: int) -> Path | None:
    d = GRID / f"batch_{batch_no:02d}"
    if not d.exists():
        return None
    for p in sorted(d.iterdir()):
        if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
            return p
    return None


def alpha_from_white(im: Image.Image) -> Image.Image:
    rgb = np.asarray(im.convert("RGB")).astype(np.float32)
    h, w = rgb.shape[:2]
    # 图像模型偶尔在格子左上角画出序号；统一抹掉这一小块。
    rgb[:int(h * 0.22), :int(w * 0.28)] = 255.0
    # 距白色的最小通道差。阈值 20 去掉近白底，保留淡彩纹理。
    d = 255.0 - np.minimum.reduce([rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]])
    a = np.where(d < 20.0, 0, np.clip((d - 20.0) * 8.0, 0, 255)).astype(np.uint8)
    out = np.dstack([rgb.astype(np.uint8), a])
    return Image.fromarray(out, "RGBA")


def trim_square(im: Image.Image, size: int = 288) -> Image.Image:
    a = im.getchannel("A")
    box = a.getbbox()
    if not box:
        return Image.new("RGBA", (size, size), (255, 255, 255, 0))
    im = im.crop(box)
    w, h = im.size
    side = max(w, h)
    canvas = Image.new("RGBA", (side, side), (255, 255, 255, 0))
    canvas.paste(im, ((side - w) // 2, (side - h) // 2))
    canvas = canvas.resize((size, size), Image.LANCZOS)
    return canvas


def trace(im: Image.Image, path: Path) -> None:
    im.save(path.with_suffix(".png"))
    vtracer.convert_image_to_svg_py(
        str(path.with_suffix(".png")), str(path),
        colormode="color", hierarchical="stacked", mode="spline",
        filter_speckle=5, color_precision=6, layer_difference=36,
        corner_threshold=60, length_threshold=3.5, max_iterations=10,
        splice_threshold=45, path_precision=1,
    )


def contrast_palette(svg: str) -> str:
    import colorsys
    palette = [
        (0.00, "#D97A63"),  # 红粉
        (0.09, "#C78A3C"),  # 赭黄
        (0.33, "#5E8C78"),  # 青绿
        (0.55, "#6C8DA3"),  # 灰蓝
        (0.78, "#9B7BA6"),  # 紫
    ]

    def shade(hex_color: str, factor: float) -> str:
        rgb = [int(hex_color[i:i + 2], 16) for i in (1, 3, 5)]
        return "#" + "".join(f"{min(255, max(0, int(c * factor))):02X}" for c in rgb)

    def conv(m: re.Match) -> str:
        h = m.group(1)
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
        hue, sat, val = colorsys.rgb_to_hsv(r, g, b)
        if sat < 0.08:
            return "#F7F1E3" if val > 0.82 else "#173B33"
        dist = lambda target: min(abs(hue - target), 1 - abs(hue - target))
        base = min(palette, key=lambda p: dist(p[0]))
        return shade(base[1], 0.70 + val * 0.50)
    return re.sub(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b", conv, svg)


def main() -> None:
    (OUT / "schematic").mkdir(parents=True, exist_ok=True)
    (OUT / "contrast").mkdir(parents=True, exist_ok=True)
    rows = []
    missing = []
    for batch in BATCHES:
        src = find_grid(batch["index"])
        if not src:
            missing.append(batch["index"])
            continue
        im = Image.open(src).convert("RGB")
        w, h = im.size
        a = np.array(im)
        # 右下角水印：用白覆盖后再切格
        a[int(h * 0.94):, int(w * 0.78):] = 255
        im = Image.fromarray(a)
        cell_w, cell_h = w // 4, h // 4
        for k, item in enumerate(batch["items"]):
            r, c = divmod(k, 4)
            cell = im.crop((c * cell_w, r * cell_h, (c + 1) * cell_w, (r + 1) * cell_h))
            icon = trim_square(alpha_from_white(cell))
            base = item["id"]
            p1 = OUT / "schematic" / (base + ".svg")
            trace(icon, p1)
            svg1 = p1.read_text(encoding="utf-8")
            p2 = OUT / "contrast" / (base + ".svg")
            p2.write_text(contrast_palette(svg1), encoding="utf-8")
            for style, p in (("schematic", p1), ("contrast", p2)):
                rows.append({
                    "id": f"aig_{style}_{base}", "cat": item["cat"],
                    "zh": item["zh"], "en": item.get("en") or item["zh"],
                    "tags": (item.get("tags") or "") + (" 淡彩 生物医学示意" if style == "schematic" else " 高对比 生物医学示意"),
                    "file": f"draw/ai_grid/{style}/{p.name}", "style": style,
                })
        print(f"batch {batch['index']:02d}/72  {len(batch['items'])} icons", flush=True)

    payload = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    body = (
        "/* 自动生成：python scripts/make_grid_icon_pack.py\n"
        f" * {len(rows)} 张 BioRender 风格矢量图标，两色系。 */\n"
        "(function(){\n"
        "  if (typeof DrawAssets === 'undefined') return;\n"
        "  DrawAssets.items = DrawAssets.items.filter(function(a){\n"
        "    return a.style !== 'schematic' && a.style !== 'contrast';\n"
        "  });\n"
        "  var rows = " + payload + ";\n"
        "  var ids = {}; DrawAssets.items.forEach(function(a){ ids[a.id] = 1; });\n"
        "  rows.forEach(function(a){ if (!ids[a.id]) { DrawAssets.items.push(a); ids[a.id] = 1; } });\n"
        "  DrawAssets.styles = [{id:'line',zh:'线稿'},{id:'schematic',zh:'淡彩示意'},{id:'contrast',zh:'高对比示意'}];\n"
        "  DrawAssets.aiGrid = { items: rows.length };\n"
        "})();\n"
    )
    CATALOG.write_text(body, encoding="utf-8")
    # 中间 PNG 只用于描摹，不随成品交付。
    for p in OUT.rglob("*.png"):
        p.unlink()
    print(f"done {len(rows)} rows, missing batches={missing}")


if __name__ == "__main__":
    main()
