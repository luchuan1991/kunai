# -*- coding: utf-8 -*-
"""
火山图（平台科研作图卡片复现）
------------------------------
平台卡片：转录组分析 / 火山图
数据：data/differential/火山图.xlsx（2000 个基因：name, log2FC, pvalue, label）

参数映射（对应平台"参数设置"面板默认值）
  * 检验阈值 = 0.05（p 值）
  * log2fc = 1（|log2FC| > 1）
  * 两条件同时满足才判为显著差异
  * label=1 的基因显示名称（共 41 个）
  * 默认标题为空；x 轴 Log2FC，y 轴 -Log10(p-value)

配色按平台渲染：Down 亮绿 / Not sig 灰 / Up 红，
左上淡紫蓝底色、右上淡粉底色，虚线标示阈值。

输出：PNG(300dpi, RGB) / PDF / SVG / TIFF
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle

ROOT = Path(__file__).resolve().parents[1]

P_CUT = 0.05
FC_CUT = 1.0

C_DOWN = "#2ECC17"
C_UP = "#FF4B4B"
C_NS = "#B4B4B4"
BG_DOWN = "#E9E9FA"
BG_UP = "#FCE9EA"
LINE_C = "#5A5A5A"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "axes.edgecolor": "#333333",
    "axes.linewidth": 0.8,
    "xtick.color": "#333333",
    "ytick.color": "#333333",
    "svg.fonttype": "none",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def load():
    df = pd.read_excel(ROOT / "data" / "differential" / "火山图.xlsx")
    df.columns = ["name", "log2FC", "pvalue", "label"]
    df = df.dropna(subset=["log2FC", "pvalue"])
    df["y"] = -np.log10(df["pvalue"].to_numpy(float))
    df["label"] = df["label"].fillna(0).astype(int)
    return df


def build(df):
    fig, ax = plt.subplots(figsize=(8.6, 6.2), dpi=300)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    y_thr = -np.log10(P_CUT)
    xmin, xmax = -6.0, 8.0
    ymax = float(np.ceil(df["y"].max()) + 0.2)   # 5.94 -> 6.2（与卡片刻度 0~6 对齐）

    # 背景色块（仅阈值线以上）
    ax.add_patch(Rectangle((xmin, y_thr), -FC_CUT - xmin, ymax - y_thr,
                           facecolor=BG_DOWN, edgecolor="none", zorder=0))
    ax.add_patch(Rectangle((FC_CUT, y_thr), xmax - FC_CUT, ymax - y_thr,
                           facecolor=BG_UP, edgecolor="none", zorder=0))

    # 阈值虚线
    ax.axhline(y_thr, color=LINE_C, lw=0.75, ls=(0, (4, 3)), zorder=2)
    ax.axvline(-FC_CUT, color=LINE_C, lw=0.75, ls=(0, (4, 3)), zorder=2)
    ax.axvline(FC_CUT, color=LINE_C, lw=0.75, ls=(0, (4, 3)), zorder=2)

    down = (df["log2FC"] < -FC_CUT) & (df["pvalue"] < P_CUT)
    up = (df["log2FC"] > FC_CUT) & (df["pvalue"] < P_CUT)
    ns = ~(down | up)

    for mask, color in [(ns, C_NS), (down, C_DOWN), (up, C_UP)]:
        ax.scatter(df.loc[mask, "log2FC"], df.loc[mask, "y"],
                   s=17, c=color, alpha=0.78, linewidths=0, zorder=3)

    # 标签（label=1）：自下而上贪心避让，最多上移 0.6 单位，保持与点的邻近关系
    lab = df[df["label"] == 1].sort_values("y", ascending=False)
    placed: list[tuple[float, float, float, float]] = []
    for _, r in lab.iterrows():
        w = 0.048 * len(str(r["name"]))
        h = 0.085
        x0 = float(r["log2FC"]) + 0.06
        y0 = float(r["y"]) + 0.02
        for _ in range(8):
            box = (x0, y0, x0 + w, y0 + h)
            if not any(not (box[2] < q[0] or box[0] > q[2] or
                            box[3] < q[1] or box[1] > q[3]) for q in placed):
                break
            y0 += 0.085
        placed.append((x0, y0, x0 + w, y0 + h))
        ax.text(x0, y0, str(r["name"]), fontsize=5.4,
                color="#202020", ha="left", va="bottom", zorder=5)

    ax.set_xlim(xmin, xmax)
    ax.set_ylim(0, ymax)
    ax.set_xticks(np.arange(-6, 9, 2))
    ax.set_yticks(np.arange(0, int(ymax) + 1, 1))
    ax.set_xlabel("Log2FC", fontsize=10.5, labelpad=6)
    ax.set_ylabel("-Log10(p-value)", fontsize=10.5, labelpad=7)
    ax.tick_params(axis="both", labelsize=8.5, length=3, width=0.7, pad=3)
    ax.grid(True, color="#E8E8E8", lw=0.6, ls="--", zorder=1)
    ax.set_axisbelow(False)

    handles = [Line2D([], [], marker="o", linestyle="none", markersize=6,
                      markerfacecolor=c, markeredgecolor=c, label=lab)
               for c, lab in [(C_DOWN, "Down"), (C_NS, "Not sig"), (C_UP, "Up")]]
    leg = ax.legend(handles=handles, title="group", loc="upper left",
                    bbox_to_anchor=(1.01, 1.0), frameon=False,
                    fontsize=9.5, title_fontsize=9.5, borderpad=0.3,
                    labelspacing=0.5, handletextpad=0.6)
    leg._legend_box.align = "left"
    leg.get_title().set_color("#333333")
    for t in leg.get_texts():
        t.set_color("#333333")

    fig.subplots_adjust(left=0.095, right=0.80, top=0.96, bottom=0.12)
    return fig, (int(down.sum()), int(ns.sum()), int(up.sum()))


def strip_alpha(paths):
    from PIL import Image
    for p in paths:
        if p.suffix.lower() in (".png", ".tif", ".tiff"):
            with Image.open(p) as im:
                if im.mode != "RGB":
                    im.convert("RGB").save(p, dpi=im.info.get("dpi", (300, 300)))


def main():
    out = ROOT / "output" / "火山图"
    out.mkdir(parents=True, exist_ok=True)
    df = load()
    fig, counts = build(df)
    stem = "火山图"
    fig.savefig(out / f"{stem}.png", dpi=300, facecolor="white")
    fig.savefig(out / f"{stem}.pdf", facecolor="white")
    fig.savefig(out / f"{stem}.svg", facecolor="white")
    fig.savefig(out / f"{stem}.tif", dpi=300, facecolor="white",
                pil_kwargs={"compression": "tiff_lzw"})
    plt.close(fig)
    strip_alpha([out / f"{stem}.png", out / f"{stem}.tif"])

    from PIL import Image
    with Image.open(out / f"{stem}.png") as im:
        print(f"PNG {im.size[0]}x{im.size[1]} px  mode={im.mode}  dpi={im.info.get('dpi')}")
    print(f"n={len(df)} 阈值 p<{P_CUT}, |log2FC|>{FC_CUT}  ->  Down/Not sig/Up = {counts}")
    print(f"显示标签基因 = {(df['label'] == 1).sum()}")
    for p in sorted(out.iterdir()):
        print(f"  {p.name}  {p.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
