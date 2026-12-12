"""把工具页卡片（浏览器端 SVG 渲染的那 88 张）导出四件套：SVG / PDF / PNG(300dpi) / TIFF(LZW)。

与 export_figures.py 的分工：
  export_figures.py       走 matplotlib 内核（图库 100+ 张），临时接管 Figure.savefig；
  本脚本                  走 Edge headless：--dump-dom 拿到渲染后的 DOM，取出 #tk-plot 里的
                          那张 <svg>，再用 pymupdf 同时生成矢量 PDF 与 300dpi 位图。

为什么不用截图代替取 SVG：截图带页面 UI、分辨率依赖窗口，投稿不能用；
SVG 本身是前端画出来的矢量源，pymupdf 能直接把它转成带文字层的 PDF。

用法：
    python webapp/scripts/export_tool_figures.py            # 全部工具卡
    python webapp/scripts/export_tool_figures.py km lasso   # 只导指定卡片
"""
from __future__ import annotations

import re
import subprocess
import sys
import time
from pathlib import Path

import pymupdf
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "webapp"))

from app import chart_catalog as cc  # noqa: E402

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
BASE = "http://127.0.0.1:8000/#/figure/"
OUT = ROOT / "figures" / "工具卡四件套"

# 出表类卡片（卡方、Fisher、三线表…）没有图可导，单独列出来跳过
TABLE_ONLY = {
    "gene_id_convert", "gene_symbol_dedup", "chi_square", "fisher_exact",
    "two_way_anova", "rmse_perm",
}

SVG_RE = re.compile(r"<svg[\s\S]*?</svg>")


def safe(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", name).strip() or "未命名"



# pymupdf（mupdf）不认 fill="url(#grad)"，整条色标会渲染成纯黑。
# 这里把线性渐变展开成 24 条插值色带，视觉上与浏览器一致，且转 PDF/位图都不会丢。
_LG = re.compile(r"<linearGradient id=\"([^\"]+)\"[^>]*>(.*?)</linearGradient>", re.S)
_STOP = re.compile(r"<stop[^>]*?offset=\"([\d.]+)%?\"[^>]*?stop-color=\"([^\"]+)\"")
_RECT = re.compile(r"<rect\b([^>]*)>(?:</rect>)?")
_URL = re.compile(r'fill="url\(#([^)]+)\)"')


def _rgb(c: str):
    c = c.strip()
    m = re.match(r"rgba?\(([^)]+)\)", c)
    if m:
        parts = [p.strip() for p in m.group(1).replace("/", ",").split(",")]
        try:
            return tuple(int(float(p)) for p in parts[:3])
        except Exception:
            return (128, 128, 128)
    if c.startswith("#"):
        h = c[1:]
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        try:
            return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        except Exception:
            return (128, 128, 128)
    return (128, 128, 128)


def _mix(stops, t):
    """按 offset 插值，返回 hex。"""
    if t <= stops[0][0]:
        return stops[0][1]
    if t >= stops[-1][0]:
        return stops[-1][1]
    for i in range(len(stops) - 1):
        o0, c0 = stops[i]
        o1, c1 = stops[i + 1]
        if o0 <= t <= o1:
            k = 0 if o1 == o0 else (t - o0) / (o1 - o0)
            a, b = _rgb(c0), _rgb(c1)
            return "#%02x%02x%02x" % tuple(round(a[j] + (b[j] - a[j]) * k) for j in range(3))
    return stops[-1][1]


def flatten_gradients(svg: str) -> str:
    grads = {}
    for gid, body in _LG.findall(svg):
        # offset 有的写 0/0.5/1，有的写 0%/50%/100%，统一归一到 0–1
        stops = [(float(o) / (100.0 if float(o) > 1 else 1.0), c)
                 for o, c in _STOP.findall(body)]
        if len(stops) >= 2:
            grads[gid] = sorted(stops)
    if not grads:
        return svg

    def repl(m):
        tag = m.group(0)
        mm = _URL.search(tag)
        if not mm or mm.group(1) not in grads:
            return tag
        d = dict(re.findall(r'([\w-]+)="([^"]*)"', m.group(1)))
        try:
            x, y = float(d.get("x", 0)), float(d.get("y", 0))
            w, h = float(d["width"]), float(d["height"])
        except Exception:
            return tag
        stops = grads[mm.group(1)]
        n = 64
        step = h / n
        bars = []
        for i in range(n):
            t = (i + 0.5) / n
            # 渐变定义是 y1=1 → y2=0，即 offset 0 在底、1 在顶
            yy = y + h * (1 - (i + 1) / n)
            bars.append(f'<rect x="{x:.2f}" y="{yy:.2f}" width="{w:.2f}" '
                        f'height="{step + 0.6:.2f}" fill="{_mix(stops, t)}"/>')
        return "".join(bars)

    return _RECT.sub(repl, svg)

def dump_dom(url: str, budget: int = 6000) -> str:
    cmd = [EDGE, "--headless=new", "--disable-gpu",
           f"--virtual-time-budget={budget}", "--dump-dom", url]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=60)
        return r.stdout.decode("utf-8", errors="ignore")
    except Exception as e:
        return f"__FAIL__ {e}"


def pick_svg(html: str) -> str:
    """页面里有多张小图标 SVG（按钮、问号徽标），图表那张永远最长。

    fit_scatter_group / quad_regression 两张卡把图放进 <img src="data:image/svg+xml,...">，
    DOM 里没有内联 <svg>，这里顺带把 data URI 解回来。
    """
    blocks = SVG_RE.findall(html)
    cand = max(blocks, key=len) if blocks else ""
    if len(cand) <= 1500:
        m = re.search(r"data:image/svg\+xml[^,\"']*,(%3Csvg[\s\S]*?)(?:\"|')", html)
        if m:
            from urllib.parse import unquote
            cand = unquote(m.group(1))
    # 图标级 SVG 一般 < 1 kB；小于这个值说明图根本没画出来
    return cand if len(cand) > 1500 else ""


def to_rgb(path: Path) -> None:
    im = Image.open(path).convert("RGB")
    im.save(path, dpi=(300, 300))


def main() -> None:
    only = set(sys.argv[1:])
    charts = [c for c in cc.CHARTS if c.get("tool")]
    if only:
        charts = [c for c in charts if c["id"] in only]
    todo = [c for c in charts if c["id"] not in TABLE_ONLY]
    OUT.mkdir(parents=True, exist_ok=True)

    ok, fail = 0, []
    t0 = time.time()
    for i, c in enumerate(todo, 1):
        html = dump_dom(BASE + c["id"])
        svg = pick_svg(html)
        if not svg:
            fail.append((c["id"], "未取到 SVG"))
            print(f"[{i}/{len(todo)}] {c['id']:<24} 失败：未取到 SVG", flush=True)
            continue
        if "xmlns=" not in svg:
            svg = svg.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)
        svg = flatten_gradients(svg)

        d = OUT / safe(c["name"])
        d.mkdir(parents=True, exist_ok=True)
        stem = safe(c["name"])
        svg_path = d / f"{stem}.svg"
        svg_path.write_text('<?xml version="1.0" encoding="UTF-8"?>\n' + svg, encoding="utf-8")

        try:
            doc = pymupdf.open(str(svg_path))
            page = doc[0]
            (d / f"{stem}.pdf").write_bytes(doc.convert_to_pdf())
            png_path = d / f"{stem}.png"
            page.get_pixmap(dpi=300).save(str(png_path))
            to_rgb(png_path)
            im = Image.open(png_path)
            im.save(d / f"{stem}.tif", format="TIFF", compression="tiff_lzw", dpi=(300, 300))
            ok += 1
            print(f"[{i}/{len(todo)}] {c['id']:<24} ok  {len(svg)//1024}kB svg  "
                  f"{im.size[0]}x{im.size[1]}", flush=True)
        except Exception as e:
            fail.append((c["id"], f"{type(e).__name__}: {e}"))
            print(f"[{i}/{len(todo)}] {c['id']:<24} 失败：{type(e).__name__}", flush=True)

    print(f"\n完成 {ok}/{len(todo)}，用时 {time.time() - t0:.0f}s")
    if fail:
        print("失败清单：")
        for cid, why in fail:
            print(f"  {cid}: {why}")


if __name__ == "__main__":
    main()
