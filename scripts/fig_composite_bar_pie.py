# -*- coding: utf-8 -*-
"""复合柱饼图（Composite grouped-bar + pie chart）平台卡片复现

版式：上 panel A 分组柱状图（横轴=类目变量，柱组内 5 个系列=另一变量），
下 panel B 与横轴类目一一对应的饼图（扇区=该类目下各系列的构成比），
底部共用图例。

输出：PNG(300 dpi, RGB) / PDF(TrueType 内嵌) / SVG(文字可编辑) / TIFF(LZW)
"""

from __future__ import annotations

import io
import pathlib

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import openpyxl
from PIL import Image

# ----------------------------------------------------------------------------
# 全局样式：列表形式才会触发逐字形回退，拉丁走 Arial，中文落到雅黑
# （雅黑有 700 字重，粗体标题才是真粗体；SimHei 只有 400）
# ----------------------------------------------------------------------------
plt.rcParams.update(
    {
        "font.family": ["Arial", "Microsoft YaHei"],
        "axes.unicode_minus": False,
        "font.size": 8,
        "axes.linewidth": 0.8,
        "axes.edgecolor": "#333333",
        "xtick.major.width": 0.8,
        "ytick.major.width": 0.8,
        "xtick.major.size": 3,
        "ytick.major.size": 3,
        "xtick.direction": "out",
        "ytick.direction": "out",
        "pdf.fonttype": 42,
        "svg.fonttype": "none",
    }
)

# 卡片的 5 色序列（紫 / 绿 / 玫红 / 灰紫 / 橙），略降饱和以适配印刷
PALETTE = ["#8B5A9E", "#3BAE72", "#D8446A", "#9A97C9", "#E9943A"]

XLSX = pathlib.Path(__file__).resolve().parents[1] / "data/charts/pie/复合柱饼图.xlsx"
OUTDIR = pathlib.Path(r"D:/kunai/figures/复合柱饼图_平台复现")

FIG_W, FIG_H = 7.2, 5.95  # inch


def load_matrix(xlsx: pathlib.Path) -> tuple[list[str], list[str], np.ndarray]:
    """读取宽表，返回 (行名, 列名, 数值矩阵)，矩阵按 [行, 列] 索引。"""
    ws = openpyxl.load_workbook(xlsx, data_only=True).worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    header, body = rows[0], [r for r in rows[1:] if r[0] is not None]
    cols = [str(c).strip() for c in header[1:] if c is not None]
    names = [str(r[0]).strip() for r in body]
    mat = np.array([[float(v) for v in r[1 : len(cols) + 1]] for r in body], dtype=float)
    return names, cols, mat


def _pct_labels(ax, wedges, values, radius: float = 0.92):
    """百分比标签：够宽的扇区内嵌，窄扇区移到饼外左右两列并加引线。

    判据用扇区角度而非百分比：13% 的扇区在 1 in 的饼上已放不下 "13.0%"。
    外置标签按左右分列后做纵向去重叠，避免相邻饼之间互相压字。
    """
    total = float(np.sum(values))
    outer: dict[int, list[tuple[float, str]]] = {-1: [], 1: []}

    for w, v in zip(wedges, values):
        pct = 100.0 * v / total
        ang = np.deg2rad(0.5 * (w.theta1 + w.theta2))
        arc_deg = abs(w.theta2 - w.theta1)
        txt = f"{pct:.1f}%"
        if arc_deg >= 43.0:  # ≈12%，与 "13.0%" 的实测字宽匹配
            ax.text(
                0.62 * radius * np.cos(ang), 0.62 * radius * np.sin(ang), txt,
                ha="center", va="center", fontsize=6.9, color="white",
                fontweight="bold", zorder=5,
            )
        else:
            side = 1 if np.cos(ang) >= 0 else -1
            outer[side].append((np.sin(ang), txt, ang))

    for side, items in outer.items():
        if not items:
            continue
        items.sort(key=lambda t: -t[0])
        ys = [t[0] for t in items]
        gap = 0.20
        placed, prev = [], None
        for y in ys:
            if prev is not None and prev - y < gap:
                y = prev - gap
            placed.append(y)
            prev = y
        shift = (sum(ys) - sum(placed)) / len(placed)
        for (_, txt, ang), y in zip(items, placed):
            y += shift
            ax.annotate(
                txt,
                xy=(radius * 0.99 * np.cos(ang), radius * 0.99 * np.sin(ang)),
                xytext=(side * 1.10, y),
                ha="left" if side > 0 else "right",
                va="center", fontsize=6.6, color="#333333",
                annotation_clip=False,
                arrowprops=dict(arrowstyle="-", color="#9E9E9E", lw=0.6,
                                shrinkA=0, shrinkB=1.5,
                                connectionstyle="arc3,rad=0"),
            )


def draw(x_cats: list[str], series: list[str], mat: np.ndarray, *, stem: str,
         y_label: str = "感染人数（例）") -> None:
    """mat[i][j] = 横轴第 i 个类目 × 第 j 个系列的取值。"""
    n_x, n_s = len(x_cats), len(series)

    fig = plt.figure(figsize=(FIG_W, FIG_H), facecolor="white")

    # ---------------- panel A：分组柱状图 ----------------
    ax = fig.add_axes([0.085, 0.450, 0.900, 0.480])
    xs = np.arange(n_x)
    group_w = 0.76
    bw = group_w / n_s
    for j in range(n_s):
        off = -group_w / 2 + bw * (j + 0.5)
        ax.bar(
            xs + off, mat[:, j], width=bw * 0.95,
            color=PALETTE[j % len(PALETTE)],
            edgecolor="white", linewidth=0.9, zorder=3, label=series[j],
        )

    ax.set_xticks(xs)
    ax.set_xticklabels(x_cats, fontsize=8.4)
    ax.set_xlim(-0.52, n_x - 0.48)
    ax.set_ylim(0, np.ceil(mat.max() / 10.0) * 10 + 8)
    ax.set_ylabel(y_label, fontsize=9, labelpad=6)
    ax.yaxis.grid(True, color="#E6E6E6", linewidth=0.6, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(axis="both", labelsize=8, colors="#333333")
    fig.text(0.045, 0.938, "A", fontsize=12, fontweight="bold",
             va="bottom", ha="left")

    # ---------------- panel B：横轴类目逐个配一个饼图 ----------------
    pie_w = 0.900 / n_x                       # 图宽占比
    pie_h = pie_w * FIG_W / FIG_H             # 折算成高度占比 → 画布内为正方形
    y0 = 0.150
    for i in range(n_x):
        sub = fig.add_axes([0.085 + i * pie_w, y0, pie_w, pie_h])
        vals = mat[i, :]
        if vals.sum() <= 0:
            sub.axis("off")
            continue
        wedges, _ = sub.pie(
            vals, startangle=90, counterclock=False,
            colors=[PALETTE[j % len(PALETTE)] for j in range(n_s)],
            wedgeprops=dict(edgecolor="white", linewidth=0.9, zorder=3),
            radius=1.0,
        )
        _pct_labels(sub, wedges, vals)
        sub.set_xlim(-1.42, 1.42)
        sub.set_ylim(-1.42, 1.42)
        sub.set_aspect("equal")
        sub.axis("off")
        sub.text(0.5, 1.50, x_cats[i], transform=sub.transData,
                 ha="center", va="bottom", fontsize=8.2,
                 fontweight="bold", color="#222222")

    fig.text(0.045, 0.392, "B", fontsize=12, fontweight="bold",
             va="bottom", ha="left")

    handles = [
        plt.Rectangle((0, 0), 1, 1, facecolor=PALETTE[j % len(PALETTE)],
                      edgecolor="none")
        for j in range(n_s)
    ]
    fig.legend(
        handles, series, loc="lower center", ncol=n_s, frameon=False,
        fontsize=7.8, handlelength=1.0, handleheight=0.85,
        columnspacing=1.4, handletextpad=0.5, bbox_to_anchor=(0.535, 0.038),
    )

    # ---------------- 导出 ----------------
    OUTDIR.mkdir(parents=True, exist_ok=True)
    # 位图走内存 buffer 交给 Pillow：避免 matplotlib 的 TIFF 写入器在本进程
    # 内留下文件句柄，导致后续同名覆盖抛 EINVAL / WinError 5
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=300, facecolor="white")
    for ext in ("pdf", "svg"):
        fig.savefig(OUTDIR / f"{stem}.{ext}", facecolor="white")
    plt.close(fig)

    with Image.open(buf) as im:
        rgb = im.convert("RGB")  # 去 alpha，投稿要求
        rgb.save(OUTDIR / f"{stem}.png", dpi=(300, 300))
        rgb.save(OUTDIR / f"{stem}.tiff", format="TIFF", dpi=(300, 300),
                 compression="tiff_lzw")
    print(f"[ok] {stem}: {OUTDIR / (stem + '.png')}")


def main() -> None:
    rows, cols, mat = load_matrix(XLSX)  # mat[年龄段][病原体]

    # 变体 1（原卡片版式）：横轴=病原体，柱组内系列=年龄段
    draw(cols, rows, mat.T, stem="复合柱饼图_病原体分组")

    # 变体 2（横纵坐标互换）：横轴=年龄段，柱组内系列=病原体
    draw(rows, cols, mat, stem="复合柱饼图_年龄段分组")


if __name__ == "__main__":
    main()
