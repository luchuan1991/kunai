"""用 DeepSeek 批量生成两套彩色矢量图标。

风格：
  realistic  写实立体：多层渐变、高光、暗部、柔和投影、材质细节
  flat       扁平彩色：饱和色块、几何分层、柔和阴影，与写实版明显不同

每张图单独保存为 static/draw/ai/<style>/<id>.svg，并增量维护
static/assets/draw_assets_ai.js，平台素材库可按 style 切换。

用法：
  python scripts/make_ai_icon_pack.py --style realistic --limit 24 --workers 4
  python scripts/make_ai_icon_pack.py --style flat --workers 8
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

import pymupdf
import sys

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "webapp"
ITEMS = WEB / "var" / "ai_icon_items.json"
MANIFEST = WEB / "var" / "ai_icon_manifest.json"
CATALOG = WEB / "static" / "assets" / "draw_assets_ai.js"
OUT = WEB / "static" / "draw" / "ai"
sys.path.insert(0, str(WEB))
from app import llm_config
from kunai_std.llm import vault

STYLE_PROMPT = {
    "schematic": (
        "BioRender 风格科研示意插画：淡彩扁平矢量，浅粉/米白/浅蓝/淡紫为主，"
        "局部饱和色强调；细而清晰的深灰描边（约 1.2–1.8 单位）；形状分层叠加；"
        "必须真实示意：按对象的真实解剖结构、器材结构或分子形态组织层次，比例正确，"
        "主要特征不能省略，一眼能认出；允许很轻的渐变表现体积；"
        "不要照片、不要 3D 渲染、不要高光投影、不要材质纹理、不要抽象符号、不要卡通表情。"
    ),
    "contrast": (
        "高对比科研示意插画：米白底、深墨绿/砖红/赭黄/灰蓝的有限色板；"
        "比淡彩版更粗的深色描边（约 2–2.4 单位）；大色块分层、少量排线或点状纹理；"
        "同样按真实结构示意，解剖/器材/分子的主要组成与比例要正确；"
        "整体像期刊综述里的机制示意图；不要照片、不要 3D 渲染、不要抽象符号、不要卡通表情。"
    ),
}

BATCH_PROMPT = """你是科研插图矢量美术师。为下列名词各画一个独立 SVG 图标：
{rows}

统一风格：{style}

每个 SVG 必须：
- viewBox="0 0 100 100"，图形主体落在 8–92 范围内，不能超出画布；
- 只用内联 fill/stroke/linearGradient/radialGradient/filter；
- 不得包含 <script>、外链、<image>、<text>、<!-- 注释 -->；
- 背景透明，不要外框、不要阴影方块。

只返回 JSON：{{"items":[{{"zh":"名称","svg":"<svg ...>...</svg>"}}]}}，不要 markdown，不要解释。"""


def load_cfg() -> dict:
    return llm_config.connection()


def call_deepseek(cfg: dict, prompt: str) -> str:
    body = json.dumps({
        "model": cfg.get("model") or "deepseek-flash",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.8,
        "max_tokens": 14000,
        "stream": False,
        "thinking": {"type": "disabled"},
    }).encode("utf-8")
    req = urllib.request.Request(
        cfg["base_url"].rstrip("/") + "/chat/completions", data=body, method="POST",
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + cfg["api_key"]})
    with vault.open_model(req, timeout=600) as resp:
        data = json.loads(resp.read().decode("utf-8", "replace"))
    return data["choices"][0]["message"].get("content") or ""


def parse_json(text: str) -> dict:
    s = text.strip()
    s = re.sub(r"^```(?:json)?\s*", "", s)
    s = re.sub(r"\s*```$", "", s)
    start, end = s.find("{"), s.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("no JSON object")
    return json.loads(s[start:end + 1])


def fit_svg(body: str) -> str:
    """用 MuPDF 渲染取几何包围盒，再等比缩放居中到 6–94。

    MuPDF 对渐变支持不好，但几何边界是准的；这里只用 alpha 通道算 bbox，
    不看颜色，所以不会把渐变误判成黑块。
    """
    probe = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
             + body + "</svg>")
    try:
        doc = pymupdf.open(stream=probe.encode("utf-8"), filetype="svg")
        pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(4, 4), alpha=True)
        xs, ys = [], []
        for y in range(0, pix.height, 2):
            for x in range(0, pix.width, 2):
                if pix.pixel(x, y)[3] > 8:
                    xs.append(x)
                    ys.append(y)
        if not xs:
            return body
        x0, x1 = min(xs) / 4.0, (max(xs) + 1) / 4.0
        y0, y1 = min(ys) / 4.0, (max(ys) + 1) / 4.0
        bw, bh = max(1.0, x1 - x0), max(1.0, y1 - y0)
        k = min(88.0 / bw, 88.0 / bh, 1.6)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        return ('<g transform="translate(50 50) scale(' + f"{k:.4f}" + ') translate(' +
                f"{-cx:.3f} {-cy:.3f}" + ')">' + body + "</g>")
    except Exception:  # noqa: BLE001
        return body


def clean_svg(raw: str) -> str | None:
    if not raw or "<svg" not in raw:
        return None
    raw = re.sub(r"<script[\s\S]*?</script>", "", raw, flags=re.I)
    raw = re.sub(r"<text[\s\S]*?</text>", "", raw, flags=re.I)
    raw = re.sub(r"<image[\s\S]*?/?>", "", raw, flags=re.I)
    raw = re.sub(r"<foreignObject[\s\S]*?</foreignObject>", "", raw, flags=re.I)
    raw = re.sub(r"\son\w+\s*=\s*\"[^\"]*\"", "", raw, flags=re.I)
    raw = re.sub(r"""\s(?:xlink:)?href\s*=\s*["'](?!#)[^"']*["']""", "", raw, flags=re.I)
    m = re.search(r"<svg[^>]*>([\s\S]*?)</svg>", raw, flags=re.I)
    if not m:
        return None
    body = m.group(1)
    if len(body) < 300:
        return None
    # 模型经常把图形画到 100 以外；按实际几何包围盒等比缩放居中。
    body = fit_svg(body)
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
            + body + "</svg>")


def safe_id(s: str) -> str:
    return re.sub(r"[^\w\u4e00-\u9fff-]+", "_", s).strip("_")[:80]


def generate_batch(cfg: dict, style: str, batch: list[dict], cat_label: dict[str, str]) -> list[dict]:
    rows = "\n".join(f"- {x['zh']}（{cat_label.get(x['cat'], x['cat'])}）" for x in batch)
    prompt = BATCH_PROMPT.format(rows=rows, style=STYLE_PROMPT[style])
    last = None
    for attempt in range(3):
        try:
            text = call_deepseek(cfg, prompt)
            data = parse_json(text)
            got = data.get("items") or []
            out = []
            for i, x in enumerate(batch):
                item = got[i] if i < len(got) else {}
                svg = clean_svg(item.get("svg") or "")
                if not svg:
                    continue
                out.append({"base": x, "svg": svg})
            if len(out) >= max(1, len(batch) - 2):
                return out
            last = f"only {len(out)}/{len(batch)}"
        except Exception as exc:  # noqa: BLE001
            last = f"{type(exc).__name__}: {exc}"
        time.sleep(1.5 * (attempt + 1))
    print(f"  batch failed ({last})", flush=True)
    return []


def save_style(style: str, results: list[dict]) -> list[dict]:
    directory = OUT / style
    directory.mkdir(parents=True, exist_ok=True)
    rows = []
    for r in results:
        b = r["base"]
        name = safe_id(b["id"]) + ".svg"
        (directory / name).write_text(r["svg"], encoding="utf-8")
        rows.append({
            "id": f"ai_{style}_{b['id']}",
            "cat": b["cat"],
            "zh": b["zh"],
            "en": b.get("en") or b["zh"],
            "tags": (b.get("tags") or "") + (" 淡彩 示意 BioRender" if style == "schematic" else " 高对比 深色 示意"),
            "file": f"draw/ai/{style}/{name}",
            "style": style,
        })
    return rows


def write_catalog() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    all_rows = []
    for style in ("schematic", "contrast"):
        all_rows.extend(manifest.get(style, {}).get("rows", []))
    payload = json.dumps(all_rows, ensure_ascii=False, separators=(",", ":"))
    body = (
        "/* 自动生成，请勿手改：python scripts/make_ai_icon_pack.py\n"
        f" * 当前 {len(all_rows)} 张 AI 矢量图标，两套风格。 */\n"
        "(function(){\n"
        "  if (typeof DrawAssets === 'undefined') return;\n"
        "  var rows = " + payload + ";\n"
        "  var ids = {}; DrawAssets.items.forEach(function(a){ ids[a.id] = 1; });\n"
        "  rows.forEach(function(a){ if (!ids[a.id]) { DrawAssets.items.push(a); ids[a.id] = 1; } });\n"
        "  DrawAssets.styles = [{id:'line',zh:'线稿'},{id:'schematic',zh:'淡彩示意'},{id:'contrast',zh:'高对比示意'}];\n"
        "  DrawAssets.ai = { items: rows.length };\n"
        "})();\n"
    )
    CATALOG.write_text(body, encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--style", choices=["schematic", "contrast", "both"], default="schematic")
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 个，用于试样")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--force", action="store_true", help="忽略已生成记录，重跑")
    args = ap.parse_args()

    cfg = load_cfg()
    items = json.loads(ITEMS.read_text(encoding="utf-8"))
    if args.limit:
        items = items[:args.limit]
    import re as _re
    cats_src = (WEB / "static" / "assets" / "draw_assets.js").read_text(encoding="utf-8")
    cat_label = dict(_re.findall(r"\{ id: '([^']+)', zh: '([^']+)' \}", cats_src))
    for extra in ("draw_assets_ext.js", "draw_assets_ext2.js"):
        cat_label.update(dict(_re.findall(r"\{ id: '([^']+)', zh: '([^']+)' \}",
                                          (WEB / "static" / "assets" / extra).read_text(encoding="utf-8"))))
    cat_label.update({"tcmherb": "中药", "tcmalias": "中药别名", "surgery": "手术器械",
                      "hospgear": "医院装备", "diagdevice": "诊断设备"})

    styles = ["schematic", "contrast"] if args.style == "both" else [args.style]
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    for style in styles:
        if args.force:
            manifest.pop(style, None)
        done = {r["id"] for r in manifest.get(style, {}).get("rows", [])}
        todo = [x for x in items if f"ai_{style}_{x['id']}" not in done]
        print(f"[{style}] todo {len(todo)} / {len(items)}", flush=True)
        batches = [todo[i:i + args.batch] for i in range(0, len(todo), args.batch)]
        rows = list(manifest.get(style, {}).get("rows", []))
        with cf.ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
            futs = {ex.submit(generate_batch, cfg, style, b, cat_label): b for b in batches}
            for k, fut in enumerate(cf.as_completed(futs), 1):
                got = fut.result()
                rows.extend(save_style(style, got))
                manifest[style] = {"rows": rows}
                MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
                write_catalog()
                print(f"  {k}/{len(batches)} batches, {len(rows)} items", flush=True)
        print(f"[{style}] done {len(rows)}", flush=True)

    write_catalog()


if __name__ == "__main__":
    main()
