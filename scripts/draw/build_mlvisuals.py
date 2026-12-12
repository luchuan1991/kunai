"""把 ML Visuals 的 130 页渲染图切成可复用的素材块。

为什么要切，而不是整页当素材
--------------------------
整页图拖进画布只能当背景参考，改不了、配不齐风格。切成元件才能和内置素材混排。

切法：递归 XY-cut
-----------------
ML Visuals 的页面是按网格排的，空白行/列就是天然分隔线：先按全白行切横带，
每条横带内再按全白列切块，递归一层足够。相比连通域，XY-cut 不会把一根穿过
多个图元的箭头切碎，代价是"靠得很近的两个图元会被并成一块" —— 对素材用途可接受。

标签从哪来
----------
切出来的块没有语义。用同目录 slides.md 里已解析出的文字坐标（960×540 页面坐标），
给每个块找中心最近的文字当名字；找不到就叫「p94-3」。这样至少 Conv / LSTM 这类
块能被搜到，而不是一千个「组件 N」。

用法：
    python scripts/draw/build_mlvisuals.py \
        --png static/draw/_raw/mlvisuals \
        --slides tmp/figplan/sp23/slides.md \
        --out static/draw/assets/mlvisuals \
        --index static/draw/index.json
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image

PAGE_W, PAGE_H = 960, 540          # slides.md 的坐标系
MIN_SIDE = 48                      # 小于这个尺寸的块多半是标点、箭头头
MIN_INK = 0.012                    # 有效像素占比下限，滤掉几乎空白的小块
MAX_AREA = 0.82                    # 超过整页 82% 的块是背景，丢掉
MAX_INK = 0.995                    # 只挡整块纯色；填充型组件 ink 占比也能到 0.95
MIN_EDGE = 0.005                   # 强边缘像素占比下限：色板是平滑渐变，没有边缘
MAX_RATIO = 9.0                    # 长宽比超过 9 的是分隔线或色条

# 页码 → 分类。区间与 ML Visuals 的章节一致（见 docs/illustration-PLAN.md 6.2）
SECTIONS = [
    (1, 1, "mlv", "封面", "cover"),
    (2, 10, "mlv", "基础组件", "basic"),
    (11, 51, "mlv", "网络架构", "arch"),
    (52, 83, "mlv", "机器学习概念", "concept"),
    (84, 92, "mlv", "抽象背景", "bg"),
    (93, 112, "mlh", "医学机器学习", "health"),
    (113, 128, "mlv", "其他", "misc"),
    (129, 130, "mlv", "系统设计", "system"),
]


def section_of(page: int) -> tuple[str, str, str]:
    for lo, hi, cat, zh, slug in SECTIONS:
        if lo <= page <= hi:
            return cat, zh, slug
    return "mlv", "其他", "misc"


def parse_slides(md_path: Path) -> dict[int, list[tuple[float, float, str]]]:
    """返回 {页码: [(cx, cy, 文本), ...]}，坐标换算成页面中心的相对值。"""
    if not md_path.exists():
        return {}
    text = md_path.read_text(encoding="utf-8")
    pages: dict[int, list[tuple[float, float, str]]] = {}
    cur = None
    pending = None
    for line in text.splitlines():
        m = re.match(r"^## 第 (\d+) 页", line)
        if m:
            cur = int(m.group(1))
            pages.setdefault(cur, [])
            continue
        if cur is None:
            continue
        m = re.search(r"\*\*c\d+\*\*（左上 (\d+),(\d+)；右下 (\d+),(\d+)）", line)
        if m:
            x1, y1, x2, y2 = (float(v) for v in m.groups())
            pending = ((x1 + x2) / 2, (y1 + y2) / 2)
            continue
        s = line.strip()
        if pending and s and not s.startswith(("#", "*", "（", "###")):
            pages[cur].append((pending[0], pending[1], s))
            pending = None
    return pages


def cut_regions(ink: np.ndarray) -> list[tuple[int, int, int, int]]:
    """连通域切分。

    试过递归 XY-cut：ML Visuals 的页面上，箭头和连线常横穿整页，导致「整行都有内容」，
    切不开，会把一列元素串成一条 66×653 的竖条。连通域没有这个问题：先闭运算把
    同一图元的断笔连上，再膨胀两像素让贴着的部件合并，最后每个连通域取包围盒。
    """
    from scipy import ndimage

    closed = ndimage.binary_closing(ink, structure=np.ones((3, 3), bool), iterations=2)
    grown = ndimage.binary_dilation(closed, structure=np.ones((5, 5), bool), iterations=1)
    lab, _ = ndimage.label(grown)
    boxes = []
    for sl in ndimage.find_objects(lab):
        if sl is None:
            continue
        y0, y1 = sl[0].start, sl[0].stop
        x0, x1 = sl[1].start, sl[1].stop
        # 收回到真实墨迹边界，别把膨胀出来的空白当内容
        sub = ink[y0:y1, x0:x1]
        rows = np.where(sub.any(axis=1))[0]
        cols = np.where(sub.any(axis=0))[0]
        if rows.size == 0 or cols.size == 0:
            continue
        boxes.append((x0 + cols[0], y0 + rows[0], x0 + cols[-1] + 1, y0 + rows[-1] + 1))
    return merge_boxes(boxes)


def merge_boxes(boxes: list[tuple[int, int, int, int]], gap: int = 6) -> list[tuple[int, int, int, int]]:
    """只合并「真正贴着」的碎块（图标与紧贴的标签）。

    阈值必须小：松到 24px 时，一行三个并排的操作块会被粘成一条 635×166 的长条，
    拖进画布完全没法用。宁可把一个图元拆成两块，也不要粘两个图元。
    """
    boxes = sorted(boxes, key=lambda b: (b[1], b[0]))
    merged: list[list[int]] = []
    for b in boxes:
        placed = False
        for m in merged:
            h_b, h_m = b[3] - b[1], m[3] - m[1]
            same_row = abs((b[1] + b[3]) / 2 - (m[1] + m[3]) / 2) < 12
            similar_h = abs(h_b - h_m) < max(8, 0.25 * max(h_b, h_m))
            if same_row and similar_h and 0 <= b[0] - m[2] <= gap:
                m[2] = max(m[2], b[2])
                m[3] = max(m[3], b[3])
                m[1] = min(m[1], b[1])
                placed = True
                break
        if not placed:
            merged.append([b[0], b[1], b[2], b[3]])
    return [tuple(m) for m in merged]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--png", required=True)
    ap.add_argument("--slides", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--index", required=True)
    ap.add_argument("--max-width", type=int, default=720)
    args = ap.parse_args()

    png_dir = Path(args.png)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    labels = parse_slides(Path(args.slides)) if args.slides else {}

    files = sorted(png_dir.glob("p*.png"))
    if not files:
        raise SystemExit(f"没有找到页面图：{png_dir}")

    ref_dir = out_dir.parent / "_pages"
    ref_dir.mkdir(parents=True, exist_ok=True)
    items, refs = [], []
    for f in files:
        page = int(re.search(r"p(\d+)", f.stem).group(1))
        cat, sec_zh, slug = section_of(page)
        img = Image.open(f).convert("RGB")
        W, H = img.size
        arr = np.asarray(img).astype(np.int16)
        gray = np.asarray(img.convert("L")).astype(np.int16)
        ink = (arr.min(axis=2) < 244)          # 近白视为空白
        # 深色背景页（渐变/插图封面）不切：切出来是整块色板，没有复用价值
        if ink.mean() > 0.55:
            continue
        ref = img.resize((1200, int(H * 1200 / W)), Image.LANCZOS)
        ref_fn = f"p{page:03d}.jpg"
        ref.save(ref_dir / ref_fn, quality=82, optimize=True)
        refs.append({"page": page, "file": f"draw/assets/_pages/{ref_fn}",
                     "zh": sec_zh, "cat": cat, "section": slug})

        regions = cut_regions(ink)
        k = 0
        for (x0, y0, x1, y1) in regions:
            w, h = x1 - x0, y1 - y0
            if w < MIN_SIDE or h < MIN_SIDE:
                continue
            if (w * h) / (W * H) > MAX_AREA:
                continue
            patch = ink[y0:y1, x0:x1]
            if patch.mean() < MIN_INK or patch.mean() > MAX_INK:
                continue
            if max(w / h, h / w) > MAX_RATIO:
                continue
            # 又窄又长的条：架构页里被箭头/连线串起来的一列，拖进画布是废块
            if (h > 0.40 * H and w < 0.15 * W) or (w > 0.40 * W and h < 0.15 * H):
                continue
            # 又窄又长的条：架构页里被箭头/连线串起来的一列，拖进画布是废块
            if (h > 0.40 * H and w < 0.15 * W) or (w > 0.40 * W and h < 0.15 * H):
                continue
            # 色板/渐变背景页：整块都是颜色，但几乎没有强边缘（相邻像素差 < 25）。
            # 用「有没有描边和字」判断比用「颜色占比」靠谱，后者会把填充型组件一起杀掉。
            if _edge_ratio(gray, x0, y0, x1, y1) < MIN_EDGE:
                continue
            # 色板/渐变背景页：整块都是颜色，但几乎没有强边缘（相邻像素差 < 25）。
            # 用「有没有描边和字」判断比用「颜色占比」靠谱，后者会把填充型组件一起杀掉。
            if _edge_ratio(gray, x0, y0, x1, y1) < MIN_EDGE:
                continue
            k += 1
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            name = _nearest(labels.get(page, []), cx / W * PAGE_W, cy / H * PAGE_H)
            if not name:
                name = f"{sec_zh} p{page}-{k}"
            crop = img.crop((x0, y0, x1, y1))
            if crop.width > args.max_width:
                ratio = args.max_width / crop.width
                crop = crop.resize((args.max_width, max(1, int(crop.height * ratio))), Image.LANCZOS)
            fn = f"p{page:03d}_{k:02d}.png"
            crop.save(out_dir / fn, optimize=True)
            items.append({
                "id": f"mlv{page:03d}{k:02d}",
                "cat": cat,
                "zh": name[:28],
                "en": "",
                "file": f"draw/assets/mlvisuals/{fn}",
                "w": crop.width,
                "h": crop.height,
                "pack": "mlvisuals",
                "license": "MIT",
                "source": "ML Visuals (dair.ai)",
                "page": page,
                "section": slug,
            })

    idx_path = Path(args.index)
    existing = {}
    if idx_path.exists():
        try:
            existing = json.loads(idx_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing = {}
    packs = {p["id"]: p for p in existing.get("packs", [])}
    packs["mlvisuals"] = {
        "id": "mlvisuals", "name": "ML Visuals", "license": "MIT",
        "credit": "Adapted from ML Visuals (dair.ai), MIT License.",
        "count": len(items),
    }
    idx_path.parent.mkdir(parents=True, exist_ok=True)
    idx_path.write_text(json.dumps({
        "packs": list(packs.values()),
        "items": items,
        "pages": refs,
        "generated": "build_mlvisuals.py",
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    per_cat = {}
    for it in items:
        per_cat[it["cat"]] = per_cat.get(it["cat"], 0) + 1
    print(f"页数 {len(files)}，切出 {len(items)} 个素材，整页参考 {len(refs)} 张")
    for c, n in sorted(per_cat.items()):
        print(f"  {c}: {n}")


def _edge_ratio(gray: np.ndarray, x0: int, y0: int, x1: int, y1: int) -> float:
    """区域内「强边缘」像素占比。描边与文字会产生大幅跳变，平滑渐变不会。"""
    sub = gray[y0:y1, x0:x1]
    if sub.shape[0] < 2 or sub.shape[1] < 2:
        return 0.0
    gx = np.abs(np.diff(sub, axis=1)) > 25
    gy = np.abs(np.diff(sub, axis=0)) > 25
    return float((gx.mean() + gy.mean()) / 2)


def _edge_ratio(gray: np.ndarray, x0: int, y0: int, x1: int, y1: int) -> float:
    """区域内「强边缘」像素占比。描边与文字会产生大幅跳变，平滑渐变不会。"""
    sub = gray[y0:y1, x0:x1]
    if sub.shape[0] < 2 or sub.shape[1] < 2:
        return 0.0
    gx = np.abs(np.diff(sub, axis=1)) > 25
    gy = np.abs(np.diff(sub, axis=0)) > 25
    return float((gx.mean() + gy.mean()) / 2)


def _nearest(labels: list[tuple[float, float, str]], cx: float, cy: float) -> str:
    best, bestd = "", 100.0
    for (lx, ly, t) in labels:
        d = ((lx - cx) ** 2 + (ly - cy) ** 2) ** 0.5
        if d < bestd:
            best, bestd = t, d
    return best


if __name__ == "__main__":
    main()
