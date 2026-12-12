"""接入 Servier Medical Art（CC BY 3.0）。

流程
----
1. 下载的分类包是现成的 PPTX（每一页就是一张插图，作者本来就这么发的）；
2. 用 PowerPoint COM 逐页导出 PNG（本机没装 LibreOffice，COM 是唯一可靠路径）；
3. 裁掉四周白边，落到 static/draw/assets/servier/；
4. 合并进 static/draw/index.json。

为什么整页当一个素材、不再切
--------------------------
Servier 的插图是"一个器官/一个细胞器画完整"，切开会把解剖结构拆散。
ML Visuals 要切是因为它一页塞十几个元件，两者的排版逻辑不同。

用法：
    python scripts/draw/fetch_servier.py --src tmp/figplan/servier --out webapp/static/draw

许可：CC BY 3.0，导出时必须署名。index 里记 license，前端导出会自动带一句。
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageChops

#: pptx 文件名 → 中文分类与 slug。没列到的归「其他」。
KITS = {
    "cell-membrane": ("细胞膜", "membrane"),
    "intracellular-components": ("细胞器", "organelle"),
    "receptors-channels": ("受体与通道", "receptor"),
    "lab-apparatus": ("实验室器材", "labware"),
    "blood-immunology": ("血液与免疫", "blood"),
    "nucleic-acids": ("核酸", "nucleic"),
    "genetics": ("遗传", "genetics"),
    "tissues": ("组织", "tissue"),
    "heart-physiology": ("心脏生理", "heart"),
    "heart-pathophysiology": ("心脏病理", "heart-path"),
    "arteries-physiology": ("动脉生理", "artery"),
    "arteries-atherothrombosis": ("动脉粥样血栓", "athero"),
    "kidney": ("肾脏", "kidney"),
    "digestive-system": ("消化系统", "digest"),
    "nervous-system": ("神经系统", "nerve"),
    "bones": ("骨骼", "bone"),
    "oncology": ("肿瘤", "oncology"),
    "infectiology": ("感染", "infect"),
    "chemistry": ("化学", "chem"),
    "medical-equipment": ("医疗设备", "device"),
}


def kit_of(stem: str) -> tuple[str, str, str]:
    key = stem.replace("SMART-", "").lower()
    if key in KITS:
        zh, slug = KITS[key]
        return "svr", zh, slug
    for k, (zh, slug) in KITS.items():
        if k in key:
            return "svr", zh, slug
    return "svr", "其他", "misc"


def export_png(pptx: Path, out_dir: Path, ps1: Path, width: int = 1600, height: int = 1200) -> int:
    cmd = [
        "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1),
        "-Src", str(pptx), "-Out", str(out_dir), "-Width", str(width), "-Height", str(height),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    if r.returncode != 0:
        sys.stderr.write(f"[skip] {pptx.name}: {r.stderr.strip()[:200]}\n")
        return 0
    return len(list(out_dir.glob("p*.png")))


def trim(img: Image.Image, pad: int = 8) -> Image.Image:
    rgb = img.convert("RGB")
    bg = Image.new("RGB", rgb.size, (255, 255, 255))
    diff = ImageChops.difference(rgb, bg).convert("L").point(lambda v: 255 if v > 12 else 0)
    box = diff.getbbox()
    if not box:
        return rgb
    x0, y0, x1, y1 = box
    x0, y0 = max(0, x0 - pad), max(0, y0 - pad)
    x1, y1 = min(rgb.width, x1 + pad), min(rgb.height, y1 + pad)
    return rgb.crop((x0, y0, x1, y1))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="存放分类 pptx 的目录")
    ap.add_argument("--out", required=True, help="static/draw 所在目录")
    ap.add_argument("--ps1", default="scripts/draw/export_pptx_png.ps1")
    ap.add_argument("--max-width", type=int, default=900)
    args = ap.parse_args()

    src = Path(args.src)
    out_root = Path(args.out)
    asset_dir = out_root / "assets" / "servier"
    asset_dir.mkdir(parents=True, exist_ok=True)
    png_root = src / "_png"
    png_root.mkdir(exist_ok=True)
    ps1 = Path(args.ps1).resolve()

    pptxs = sorted(src.glob("*.pptx"))
    if not pptxs:
        raise SystemExit(f"没有找到 pptx：{src}")

    items = []
    for pptx in pptxs:
        cat, zh, slug = kit_of(pptx.stem)
        out_dir = png_root / pptx.stem
        out_dir.mkdir(exist_ok=True)
        n = export_png(pptx, out_dir, ps1)
        print(f"{pptx.stem}: {n} 页")
        for i, f in enumerate(sorted(out_dir.glob("p*.png")), start=1):
            page = int(re.search(r"p(\d+)", f.stem).group(1))
            img = trim(Image.open(f))
            if img.width < 60 or img.height < 60:
                continue
            if img.width > args.max_width:
                ratio = args.max_width / img.width
                img = img.resize((args.max_width, max(1, int(img.height * ratio))), Image.LANCZOS)
            fn = f"{slug}_{page:03d}.png"
            img.save(asset_dir / fn, optimize=True)
            items.append({
                "id": f"svr-{slug}-{page:03d}",
                "cat": cat,
                "zh": f"{zh} p{page}",
                "en": "",
                "file": f"draw/assets/servier/{fn}",
                "w": img.width,
                "h": img.height,
                "pack": "servier",
                "license": "CC BY 3.0",
                "source": "Servier Medical Art",
                "section": slug,
                "tags": zh,
            })

    idx_path = out_root / "index.json"
    data = {"packs": [], "items": [], "pages": []}
    if idx_path.exists():
        try:
            data = json.loads(idx_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    keep = [it for it in data.get("items", []) if it.get("pack") != "servier"]
    data["items"] = keep + items
    packs = {p["id"]: p for p in data.get("packs", [])}
    packs["servier"] = {
        "id": "servier", "name": "Servier Medical Art", "license": "CC BY 3.0",
        "credit": "The Figure was partly generated using Servier Medical Art, "
                  "provided by Servier, licensed under a Creative Commons Attribution 3.0 unported license.",
        "count": len(items),
    }
    data["packs"] = list(packs.values())
    idx_path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"Servier 素材 {len(items)} 个 → {asset_dir}")
    print(f"索引已更新：{idx_path}")


if __name__ == "__main__":
    main()
