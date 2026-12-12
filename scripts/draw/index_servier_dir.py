"""把 assets/servier/ 里的图片登记进 index.json。

文件名约定：`<分类slug>__<原文件名>`，例如 `heart__Coeur_A.png`。
分类 slug 决定中文分类名，原文件名保留英文（Servier 是法文/英文混合，硬翻译会出错，
不如保留原名让用户按英文搜；中文靠 tags 里的分类词命中）。

用法：python scripts/draw/index_servier_dir.py --out webapp/static/draw
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from PIL import Image

CAT_ZH = {
    "heart": "心脏", "liver": "肝脏", "membrane": "细胞膜",
    "organelle": "细胞器", "receptor": "受体", "channel": "通道",
    "blood": "血液", "kidney": "肾脏", "brain": "脑", "lung": "肺",
    "artery": "动脉", "vein": "静脉", "bone": "骨", "muscle": "肌肉",
    "tissue": "组织", "drug": "药物", "device": "器械", "lab": "实验室器材",
}
EXT = {".png", ".jpg", ".jpeg", ".webp"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-width", type=int, default=1200)
    args = ap.parse_args()

    root = Path(args.out)
    src = root / "assets" / "servier"
    files = sorted(p for p in src.glob("*") if p.suffix.lower() in EXT)
    items = []
    for f in files:
        stem = f.stem
        slug, _, name = stem.partition("__")
        if not name:
            slug, name = "misc", stem
        try:
            with Image.open(f) as im:
                w, h = im.size
        except Exception:
            continue
        if w < 80 or h < 80:
            continue
        zh = CAT_ZH.get(slug, slug)
        items.append({
            "id": "svr-" + re.sub(r"[^a-z0-9]+", "-", stem.lower())[:44],
            "cat": "svr",
            "zh": name.replace("_", " ")[:26],
            "en": name.replace("_", " "),
            "file": f"draw/assets/servier/{f.name}",
            "w": w, "h": h,
            "pack": "servier",
            "license": "CC BY 3.0",
            "source": "Servier Medical Art",
            "section": slug,
            "tags": zh + " " + slug,
        })

    idx = root / "index.json"
    data = {"packs": [], "items": [], "pages": []}
    if idx.exists():
        try:
            data = json.loads(idx.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    data["items"] = [it for it in data.get("items", []) if it.get("pack") != "servier"] + items
    packs = {p["id"]: p for p in data.get("packs", [])}
    packs["servier"] = {
        "id": "servier", "name": "Servier Medical Art", "license": "CC BY 3.0",
        "credit": "The Figure was partly generated using Servier Medical Art, provided by Servier, "
                  "licensed under a Creative Commons Attribution 3.0 unported license.",
        "count": len(items),
    }
    data["packs"] = list(packs.values())
    idx.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Servier 素材 {len(items)} 个，索引 {idx}")
    per = {}
    for it in items:
        per[it["section"]] = per.get(it["section"], 0) + 1
    for k, v in sorted(per.items(), key=lambda x: -x[1]):
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
