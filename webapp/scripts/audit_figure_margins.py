"""量一下工具卡导出图的留白：非白像素的外接框相对画布占多少。

肉眼过 82 张图不现实，但「大片空白」在像素上是客观的：
把 PNG 压成灰度、取非白外接框，四个方向的留白比例和内容覆盖率一算就出来了。

判据（经验值，期刊单图）：
    单边留白 > 22%   → 图形偏居一角，视觉上「小图漂在大白板里」
    覆盖率   < 40%   → 内容太稀
    文本越界          → 文字被裁（另用 pymupdf 取文字 bbox 与页面比）

用法：python webapp/scripts/audit_figure_margins.py
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import pymupdf
from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[2]
# 第一个参数可指定要扫的目录（默认工具卡），第二个参数指定输出 CSV
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "figures" / "工具卡四件套"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "figures" / "工具卡留白审计.csv"


def margins(png: Path) -> dict:
    im = Image.open(png).convert("L")
    # 只看有内容的像素：>250 视为白底（抗锯齿灰边不算内容）
    mask = im.point(lambda v: 255 if v < 250 else 0)
    bbox = mask.getbbox()
    w, h = im.size
    if not bbox:
        return {"覆盖率": 0, "左": 100, "右": 100, "上": 100, "下": 100}
    x0, y0, x1, y1 = bbox
    hist = mask.histogram()
    ink = sum(hist[1:])  # 非 0 像素数
    return {
        "覆盖率": round(ink / (w * h) * 100, 1),
        "左": round(x0 / w * 100, 1),
        "右": round((w - x1) / w * 100, 1),
        "上": round(y0 / h * 100, 1),
        "下": round((h - y1) / h * 100, 1),
        "内容宽占比": round((x1 - x0) / w * 100, 1),
        "内容高占比": round((y1 - y0) / h * 100, 1),
    }


def page_mm(pdf: Path):
    """PDF 页面的物理尺寸（mm）。投稿常卡单栏 85 / 双栏 170，先量出来。"""
    try:
        r = pymupdf.open(str(pdf))[0].rect
        return round(r.width / 72 * 25.4, 1), round(r.height / 72 * 25.4, 1)
    except Exception:
        return None, None


def text_overflow(pdf: Path) -> str:
    """文字右/下边界超出页面的量（pt）。>2pt 说明标签被裁。"""
    try:
        doc = pymupdf.open(str(pdf))
        page = doc[0]
        r = page.rect
        over_r = over_b = 0.0
        for b in page.get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                for sp in ln.get("spans", []):
                    bx = pymupdf.Rect(sp["bbox"])
                    over_r = max(over_r, bx.x1 - r.x1)
                    over_b = max(over_b, bx.y1 - r.y1)
        worst = max(over_r, over_b)
        return f"{worst:.1f}" if worst > 2 else ""
    except Exception as e:
        return f"ERR {type(e).__name__}"


def main() -> None:
    rows = []
    for d in sorted(p for p in SRC.iterdir() if p.is_dir()):
        # 一张卡片可能出多张图（多面板卡），每张单独统计
        pngs = sorted(d.glob("*.png"))
        if not pngs:
            continue
        for png in pngs:
            pdf = png.with_suffix(".pdf")
            m = margins(png)
            m["name"] = d.name
            m["file"] = png.stem
            m["文字越界pt"] = text_overflow(pdf) if pdf.exists() else ""
            wmm, hmm = page_mm(pdf) if pdf.exists() else (None, None)
            m["宽mm"] = wmm
            m["高mm"] = hmm
            rows.append(m)

    keys = ["name", "file", "宽mm", "高mm", "覆盖率", "左", "右", "上", "下",
            "内容宽占比", "内容高占比", "文字越界pt"]
    with OUT.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)

    def flag(r):
        """只看两件客观的事：内容有没有撑满画布、标签有没有被裁。
        覆盖率（非白像素占比）不能当判据——散点/折线图天生只有 1–3%。"""
        bad = []
        for k in ("左", "右", "上", "下"):
            if r[k] > 22:
                bad.append(f"{k}{r[k]}%")
        if min(r["内容宽占比"], r["内容高占比"]) < 70:
            bad.append(f"内容{r['内容宽占比']}×{r['内容高占比']}%")
        if r["文字越界pt"]:
            bad.append(f"文字越界{r['文字越界pt']}")
        return "；".join(bad)

    scored = sorted(rows, key=lambda r: min(r["内容宽占比"], r["内容高占比"]))
    print(f"{len(rows)} 张，来自 {SRC}，写入 {OUT.name}\n")
    print("内容占画布比例最低 15 张：")
    for r in scored[:12]:
        print(f"  {r['name'][:16]:<18} 覆盖{r['覆盖率']:>5}%  边距 L{r['左']:>5} R{r['右']:>5} "
              f"T{r['上']:>5} B{r['下']:>5}  {flag(r)}")
    bad = [r for r in rows if flag(r)]
    print(f"\n需要看的有 {len(bad)} 张：")
    for r in bad:
        print(f"  {r['name'][:16]:<18} {flag(r)}")

    sized = [r for r in rows if r.get("宽mm")]
    if sized:
        wide = sorted(sized, key=lambda r: -r["宽mm"])
        print(f"\n物理宽度最大的 8 张（A4 双栏上限 170mm、单栏 85mm）：")
        for r in wide[:8]:
            print(f"  {r['name'][:16]:<18} {r['宽mm']:>6} × {r['高mm']:>5} mm")
        over = [r for r in sized if r["宽mm"] > 170]
        print(f"超过 170mm 的 {len(over)} 张" + ("" if not over else "：" + "、".join(r["name"] for r in over[:12])))


if __name__ == "__main__":
    main()
