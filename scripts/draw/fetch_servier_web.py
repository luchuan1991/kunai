"""从 Servier Medical Art 网站抓原始插图（CC BY 3.0）。

为什么不从 PPTX 里取
-------------------
分类包里的 PPTX 是"展示页"：标题、彩色装饰三角、右下 logo、底部版权行全在页面上，
渲染出来是一张带品牌的海报，不是素材。页内图片又大量复用且混着 EMF，按页提取对不上。
网站上的分类页反而是干净的原图直链（uploads/2016/10/cardiomyocyte_06.png），
去掉 WordPress 的 -209x300 尺寸后缀就是原尺寸。

流程
----
1. 抓首页导航拿到全部分类页 URL（114 个）；
2. 逐页提取 uploads 下的 png/jpg 直链，去掉尺寸后缀、按文件名去重；
3. 并发下载到 static/draw/assets/servier/<分类>/；
4. 更新 static/draw/index.json（不动 ML Visuals 那部分）。

用法：
    python scripts/draw/fetch_servier_web.py --out webapp/static/draw --limit 4000
"""
from __future__ import annotations

import argparse
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from PIL import Image

HOME = "https://smart.servier.com/"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"}

#: 分类 slug → 中文名。只列常用的，其余回落到英文 slug。
CAT_ZH = {
    "anatomy-and-the-human-body": "解剖与人体", "cardiovascular-system": "心血管系统",
    "heart": "心脏", "arteries": "动脉", "veins": "静脉", "blood": "血液",
    "red-blood-cells": "红细胞", "white-blood-cells": "白细胞", "lymphatic-system": "淋巴系统",
    "digestive-system": "消化系统", "liver": "肝脏", "intestines-and-colon": "肠道",
    "respiratory-system": "呼吸系统", "lungs": "肺", "nervous-system": "神经系统",
    "brain": "脑", "urinary-system": "泌尿系统", "kidney": "肾脏", "bladder": "膀胱",
    "reproductive-system": "生殖系统", "endocrine-system": "内分泌系统",
    "musculoskeletal-system": "肌肉骨骼", "bones": "骨骼", "muscles": "肌肉",
    "skin-and-appendages": "皮肤", "eye": "眼", "ear": "耳",
    "cellular-biology": "细胞生物学", "cell-membrane": "细胞膜",
    "intracellular-components": "细胞器", "nucleic-acids": "核酸",
    "receptors-and-channels": "受体与通道", "receptors-channels": "受体与通道",
    "medical-specialties": "医学专科", "oncology": "肿瘤", "infectiology": "感染",
    "cardiology": "心脏病学", "nephrology": "肾脏病学", "neurology": "神经病学",
    "general-items": "通用", "medical-equipment": "医疗设备", "lab-apparatus": "实验室器材",
    "chemistry": "化学", "genetics": "遗传", "tissues": "组织", "animals": "实验动物",
}


def get(url: str, **kw) -> requests.Response | None:
    for _ in range(2):
        try:
            r = requests.get(url, headers=UA, timeout=15, **kw)
            if r.status_code == 200:
                return r
        except requests.RequestException:
            time.sleep(0.8)
    return None


def category_urls() -> list[str]:
    r = get(HOME)
    if not r:
        return []
    urls = sorted(set(re.findall(r'href="(https://smart\.servier\.com/category/[^"]+)"', r.text)))
    return urls


def images_in(url: str) -> list[str]:
    r = get(url)
    if not r:
        return []
    raw = re.findall(r'(https://smart\.servier\.com/wp-content/uploads/\d{4}/\d{2}/[^"\s]+?\.(?:png|jpg|jpeg))', r.text)
    out = []
    for u in raw:
        u = re.sub(r"-\d+x\d+(?=\.(?:png|jpg|jpeg)$)", "", u)   # 去 WordPress 缩略图后缀
        if "Logo" in u or "logo" in u:
            continue
        out.append(u)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=4000)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--max-cats", type=int, default=45, help="只扫前 N 个分类页，全量约 140 页")
    args = ap.parse_args()

    out_root = Path(args.out)
    asset_root = out_root / "assets" / "servier"
    asset_root.mkdir(parents=True, exist_ok=True)

    cats = category_urls()[: args.max_cats]
    print(f"分类页 {len(cats)} 个（上限 {args.max_cats}）")

    # 抓目录（顺序请求，避免把对方服务器打急）
    # 文件名 → (完整 URL, 分类 slug)。URL 必须记下来：图的日期目录有 2016/10、2025/06 多种，
    # 按 2016/10 硬拼会 404。
    jobs: dict[str, tuple[str, str]] = {}

    def scan(cu: str):
        slug = cu.rstrip("/").split("/")[-1]
        return slug, images_in(cu)

    done = 0
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        for slug, urls in ex.map(scan, cats):
            for u in urls:
                name = u.rsplit("/", 1)[-1]
                if name not in jobs:
                    jobs[name] = (u, slug)
            done += 1
            if done % 20 == 0:
                print(f"  已扫描 {done}/{len(cats)}，累计 {len(jobs)} 张")

    names = list(jobs)[: args.limit]
    print(f"待下载 {len(names)} 张")

    items: list[dict] = []
    lock_slug = {}

    def fetch(name: str) -> None:
        url, slug = jobs[name]
        d = asset_root / slug
        d.mkdir(parents=True, exist_ok=True)
        r = get(url)
        if r is None or len(r.content) < 1500:
            return
        try:
            from io import BytesIO
            im = Image.open(BytesIO(r.content)).convert("RGBA")
        except Exception:
            return
        if im.width < 80 or im.height < 80:
            return
        (d / name).write_bytes(r.content)
        lock_slug[name] = slug
        items.append({
            "id": "svr-" + name.rsplit(".", 1)[0][:40],
            "cat": "svr",
            "zh": name.rsplit(".", 1)[0].replace("_", " ")[:28],
            "en": name.rsplit(".", 1)[0].replace("_", " "),
            "file": f"draw/assets/servier/{slug}/{name}",
            "w": im.width,
            "h": im.height,
            "pack": "servier",
            "license": "CC BY 3.0",
            "source": "Servier Medical Art",
            "section": slug,
            "tags": CAT_ZH.get(slug, slug),
        })

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        list(ex.map(fetch, names))

    idx = out_root / "index.json"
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
    print(f"下载完成 {len(items)} 张 → {asset_root}")
    print(f"索引已更新：{idx}")


if __name__ == "__main__":
    main()
