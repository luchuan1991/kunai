# -*- coding: utf-8 -*-
"""A4 拼版：把多张成品图排到 210×297 mm 的版面上，加面板标号，导出 TIFF / PDF。

对应平台「拼图工具」卡片：A4 画布 + 网格 + TIFF/PDF 下载。
面板可任意增删：改 PANELS 列表即可（path + 标号）。

输出：TIFF(300dpi, LZW, RGB) / PDF(A4, 字体嵌入) / PNG(300dpi 预览)
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import matplotlib as mpl
import matplotlib.pyplot as plt
from PIL import Image, ImageChops

OUT = Path("D:/kunai/output/拼图工具")
STEM = "A4整版"

MM = 1 / 25.4
PAGE_W, PAGE_H = 210 * MM, 297 * MM      # A4
MARGIN_L = MARGIN_R = 14 * MM
MARGIN_T = 13 * MM
MARGIN_B = 12 * MM
GAP_X, GAP_Y = 5 * MM, 6 * MM
N_COL, N_ROW = 2, 3
LETTER_MM = 3.2                            # 标号与图片的间距

PANELS = [
    ("D:/kunai/output/矩阵差异柱状图/矩阵差异柱状图.png", "A"),
    ("D:/kunai/output/多组字母标识柱状图/多组字母标识柱状图.png", "B"),
    ("D:/kunai/output/单因素ANOVA/单因素ANOVA_小提琴图.png", "C"),
    ("D:/kunai/output/分组火山图/分组火山图.png", "D"),
    ("D:/kunai/output/相关性差异网络图/相关性差异网络图.png", "E"),
    ("D:/kunai/output/曼哈顿图/曼哈顿图.png", "F"),
]


def autocrop(path: Path, pad: int = 6):
    """裁掉图片四周的白边，让面板在版面里占得更满。"""
    im = Image.open(path).convert("RGB")
    bg = Image.new("RGB", im.size, (255, 255, 255))
    diff = ImageChops.difference(im, bg).convert("L").point(lambda v: 255 if v > 8 else 0)
    box = diff.getbbox()
    if not box:
        return np.asarray(im)
    l, t, r, b = box
    l, t = max(l - pad, 0), max(t - pad, 0)
    r, b = min(r + pad, im.width), min(b + pad, im.height)
    return np.asarray(im.crop((l, t, r, b)))


def _compose(fig, _cache={}):
    # 单元格与图片位置只算一次，缓存下来避免重复裁白
    if "boxes" not in _cache:
        boxes = []
        cw = (PAGE_W - MARGIN_L - MARGIN_R - GAP_X * (N_COL - 1)) / N_COL
        ch = (PAGE_H - MARGIN_T - MARGIN_B - GAP_Y * (N_ROW - 1)) / N_ROW
        for k, (path, letter) in enumerate(PANELS):
            r, c = divmod(k, N_COL)
            x0 = MARGIN_L + c * (cw + GAP_X)
            y0 = PAGE_H - MARGIN_T - (r + 1) * ch - r * GAP_Y
            img = autocrop(Path(path))
            h, w = img.shape[:2]
            scale = min(cw / w, ch / h)
            iw, ih = w * scale, h * scale
            boxes.append((img, x0 + (cw - iw) / 2, y0 + (ch - ih) / 2, iw, ih,
                          x0, y0, ch, letter))
        _cache["boxes"] = boxes
    for img, X, Y, iw, ih, x0, y0, ch, letter in _cache["boxes"]:
        ax = fig.add_axes([X / PAGE_W, Y / PAGE_H, iw / PAGE_W, ih / PAGE_H])
        ax.imshow(img, interpolation="lanczos")
        ax.axis("off")
        fig.text((x0 - 1.0 * MM) / PAGE_W, (y0 + ch + 1.2 * MM) / PAGE_H, letter,
                 fontsize=11, fontweight="bold", ha="left", va="bottom")


def main():
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 9,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })
    fig = plt.figure(figsize=(PAGE_W, PAGE_H))
    fig.patch.set_facecolor("white")

    _compose(fig)

    OUT.mkdir(parents=True, exist_ok=True)

    fig.savefig(OUT / f"{STEM}.pdf", facecolor="white")
    fig.savefig(OUT / f"{STEM}.png", dpi=300, facecolor="white")
    plt.close(fig)

    # 由 300dpi 预览转 TIFF（RGB、LZW）
    im = Image.open(OUT / f"{STEM}.png")
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, "white")
        bg.paste(im, mask=im.split()[-1])
        im = bg
    else:
        im = im.convert("RGB")
    im.save(OUT / f"{STEM}.tiff", dpi=(300, 300), compression="tiff_lzw")

    # 期刊常要求组合图 600 dpi：按 600 dpi 重新渲染，而非放大 300 dpi
    fig3 = plt.figure(figsize=(PAGE_W, PAGE_H))
    fig3.patch.set_facecolor("white")
    _compose(fig3)
    fig3.savefig(OUT / f"{STEM}_600.png", dpi=600, facecolor="white")
    plt.close(fig3)
    im2 = Image.open(OUT / f"{STEM}_600.png").convert("RGB")
    im2.save(OUT / f"{STEM}_600dpi.tiff", dpi=(600, 600), compression="tiff_lzw")
    (OUT / f"{STEM}_600.png").unlink()

    print(f"版面 {PAGE_W/MM:.0f}×{PAGE_H/MM:.0f} mm | {N_COL}×{N_ROW} 面板 | {len(PANELS)} 张图")
    cw = (PAGE_W - MARGIN_L - MARGIN_R - GAP_X * (N_COL - 1)) / N_COL
    ch = (PAGE_H - MARGIN_T - MARGIN_B - GAP_Y * (N_ROW - 1)) / N_ROW
    print(f"单元格 {cw/MM:.1f}×{ch/MM:.1f} mm")
    for p, l in PANELS:
        print(f"  {l}: {Path(p).name}")
    print("saved ->", OUT)


if __name__ == "__main__":
    main()
