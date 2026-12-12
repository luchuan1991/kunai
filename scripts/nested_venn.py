# -*- coding: utf-8 -*-
"""堆叠韦恩图（嵌套同心圆：每层是上一层的子集）平台卡片复现

数据：两列 name / value，按 value 从大到小嵌套；
      半径按面积成比例（r ∝ √value），标签放在各环带中央。
输出 PNG(300dpi,RGB) / PDF / SVG / TIF
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Circle

plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "Arial", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

XLSX = Path(r"D:/kunai/data/堆叠韦恩图.xlsx")      # 若存在则优先读取
OUTDIR = Path(r"D:/kunai/figures/堆叠韦恩图_平台复现")
BASENAME = "堆叠韦恩图_嵌套三层"
PREVIEW = False

# 截图中平台示例数据（未提供数据文件时使用）
DEMO = [("A", 100), ("B", 70), ("C", 40)]
COLORS = ["#7BBEF5", "#68D4BC", "#5E819D", "#9AB0C8", "#A8D8B9", "#B7C6DA"]
TXT = "#2B2B2B"
R_MAX = 1.0


def load_data():
    if XLSX.exists():
        df = pd.read_excel(XLSX, header=0)
        cols = list(df.columns)
        df = df.iloc[:, :2]
        df.columns = ["name", "value"]
        df["value"] = pd.to_numeric(df["value"], errors="coerce")
        df = df.dropna().sort_values("value", ascending=False)
        return [(str(n), float(v)) for n, v in zip(df["name"], df["value"])], True
    return sorted(DEMO, key=lambda t: -t[1]), False


def draw(items, stem: Path):
    n = len(items)
    vmax = max(v for _, v in items)
    radii = [R_MAX * np.sqrt(v / vmax) for _, v in items]

    fig = plt.figure(figsize=(6.4, 6.4), dpi=(110 if PREVIEW else 300), facecolor="white")
    ax = fig.add_axes([0.02, 0.02, 0.96, 0.96])
    lim = R_MAX * 1.12
    ax.set_xlim(-lim, lim)
    ax.set_ylim(-lim, lim)
    ax.set_aspect("equal")
    ax.axis("off")

    for i in range(n):
        ax.add_patch(Circle((0, 0), radii[i], facecolor=COLORS[i % len(COLORS)],
                            edgecolor="none", zorder=2 + i))

    for i, (nm, v) in enumerate(items):
        if i < n - 1:
            y = (radii[i] + radii[i + 1]) / 2
        else:
            y = 0.0
        ax.text(0, y, nm, ha="center", va="center", fontsize=14, color=TXT, zorder=20)

    OUTDIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(stem.with_suffix(".png"), dpi=(110 if PREVIEW else 300),
                facecolor="white", transparent=False)
    if not PREVIEW:
        fig.savefig(stem.with_suffix(".pdf"), facecolor="white")
        fig.savefig(stem.with_suffix(".svg"), facecolor="white")
        fig.savefig(stem.with_suffix(".tif"), dpi=300, facecolor="white",
                    pil_kwargs={"compression": "tiff_lzw"})
        from PIL import Image
        for ext, kw in ((".png", {"dpi": (300, 300)}),
                        (".tif", {"dpi": (300, 300), "compression": "tiff_lzw"})):
            f = stem.with_suffix(ext)
            Image.open(f).convert("RGB").save(f, **kw)
    plt.close(fig)


def main():
    items, from_file = load_data()
    print("数据来源:", XLSX if from_file else "截图示例值（未找到数据文件）")
    print("层级:", [(nm, v) for nm, v in items])
    OUTDIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"level": i + 1, "name": nm, "value": v} for i, (nm, v) in enumerate(items)]
                 ).to_csv(OUTDIR / f"{BASENAME}_层级.csv", index=False, encoding="utf-8-sig")
    draw(items, OUTDIR / BASENAME)
    print("saved ->", OUTDIR)


if __name__ == "__main__":
    main()
