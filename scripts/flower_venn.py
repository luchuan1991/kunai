# -*- coding: utf-8 -*-
"""
Flower 韦恩图（5 组花瓣式韦恩图）
输入：OTU 丰度表（首列 OTU，其余为各组）
参数：统计阈值（丰度 > 10 记为"存在"）
输出：花瓣式 5 集韦恩图 + 全区域计数表
"""
from __future__ import annotations
from pathlib import Path
from itertools import combinations
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
from matplotlib.patches import Ellipse

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.facecolor"] = "white"
plt.rcParams["axes.facecolor"] = "white"
plt.rcParams["text.color"] = "#1F2D3A"
plt.rcParams["savefig.dpi"] = 300
plt.rcParams["savefig.bbox"] = "tight"

SRC = Path(__file__).resolve().parents[1] / "data/venn/Flower韦恩图.xlsx"
OUT = Path(r"D:\kunai\data\Flower韦恩图_output")
THRESH = 10

PALETTE = ["#F2B8CE", "#9E8FC4", "#EFA3BE", "#DF7F9E", "#F0A868"]
EDGE = {"#F2B8CE": "#D98CA8", "#9E8FC4": "#7A6BA3", "#EFA3BE": "#D2768F",
        "#DF7F9E": "#C25C7C", "#F0A868": "#D2843F"}


def region_counts(mat: pd.DataFrame) -> pd.DataFrame:
    """枚举全部非空组合，返回恰好只在这些组出现的 OTU 数。"""
    cols = list(mat.columns)
    rows = []
    for k in range(1, len(cols) + 1):
        for combo in combinations(cols, k):
            mask = mat[list(combo)].all(axis=1)
            rest = [c for c in cols if c not in combo]
            if rest:
                mask &= ~mat[rest].any(axis=1)
            n = int(mask.sum())
            rows.append({"groups": " & ".join(combo), "n_sets": k, "count": n})
    return pd.DataFrame(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    d = pd.read_excel(SRC)
    d = d.dropna(how="all")
    d = d[d.iloc[:, 0].notna()].reset_index(drop=True)
    d.columns = [str(c).strip() for c in d.columns]
    d = d.rename(columns={d.columns[0]: "OTU"}).drop_duplicates("OTU").set_index("OTU")
    mat_all = d.apply(pd.to_numeric, errors="coerce").fillna(0)
    present = mat_all > THRESH
    cols = list(present.columns)

    rc = region_counts(present)
    rc = rc.sort_values(["n_sets", "count"], ascending=[False, False]).reset_index(drop=True)
    rc.to_csv(OUT / "flower_regions.csv", index=False, encoding="utf-8-sig")

    def count_of(group_names):
        m = rc[rc.groups == " & ".join(group_names)]
        return int(m["count"].iloc[0]) if len(m) else 0

    # —— 几何布局（网格采样定位每个交叠区域）——
    n = len(cols)
    ang = [90 - 360 / n * i for i in range(n)]
    theta = np.radians(ang)
    D, A, B = 0.58, 0.86, 0.44
    centers = [(D * np.cos(theta[i]), D * np.sin(theta[i])) for i in range(n)]

    g = np.linspace(-1.95, 1.95, 420)
    X, Y = np.meshgrid(g, g)
    masks = []
    for i in range(n):
        cx, cy = centers[i]
        a = np.radians(ang[i] - 90)
        dx, dy = X - cx, Y - cy
        u = dx * np.cos(a) + dy * np.sin(a)
        v = -dx * np.sin(a) + dy * np.cos(a)
        masks.append(((u / B) ** 2 + (v / A) ** 2) <= 1.0)
    weight = (2 ** np.arange(n)).reshape(n, 1, 1)
    sid = (np.stack(masks) * weight).sum(axis=0).astype(int)
    inside_total = int((sid > 0).sum())

    regions = {}
    for k in np.unique(sid):
        if k == 0:
            continue
        members = tuple(i for i in range(n) if k >> i & 1)
        ys, xs = np.where(sid == k)
        regions[members] = (float(X[ys, xs].mean()), float(Y[ys, xs].mean()),
                            len(xs) / inside_total)

    fig, ax = plt.subplots(figsize=(7.8, 7.8))
    ax.set_aspect("equal")
    ax.axis("off")

    for i, c in enumerate(cols):
        cx, cy = centers[i]
        ax.add_patch(Ellipse((cx, cy), width=2 * B, height=2 * A, angle=ang[i] - 90,
                             facecolor=PALETTE[i % len(PALETTE)],
                             edgecolor=EDGE[PALETTE[i % len(PALETTE)]],
                             alpha=0.5, lw=1.6, zorder=2))
        lx, ly = (D + A + 0.18) * np.cos(theta[i]), (D + A + 0.18) * np.sin(theta[i])
        ax.text(lx, ly, c, ha="center", va="center", fontsize=10.5, color="#33404C",
                fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.8))

    # 标注：只标几何上真实存在且有面积的区域
    for members, (cx, cy, pct) in regions.items():
        names = [cols[i] for i in members]
        if len(members) == n:
            ax.text(cx, cy, str(count_of(names)), ha="center", va="center",
                    fontsize=18, fontweight="bold", color="white", zorder=8)
            continue
        if len(members) >= 4:          # 四组区域面积 < 0.05%，放不下数字
            continue
        v = count_of(names)
        if pct < 0.004:                # 面积过小（<0.4%），数字会溢出
            continue
        fs = 12 if len(members) == 1 else (10.5 if len(members) == 2 else 9.5)
        ax.text(cx, cy, str(v), ha="center", va="center", fontsize=fs,
                fontweight="bold" if len(members) <= 2 else "normal",
                color="#1F2D3A" if v > 0 else "#7E8C99", zorder=7,
                path_effects=[pe.withStroke(linewidth=2.6, foreground="white")])

    total_shared = int(mat_all.gt(THRESH).all(axis=1).sum())
    lim = 1.72
    ax.set_xlim(-lim, lim)
    ax.set_ylim(-lim - 0.12, lim)

    only = {c: count_of([c]) for c in cols}
    ax.set_title("Flower 韦恩图：5 个分组 >10 的 OTU 共有情况", fontsize=14.5,
                 fontweight="bold", pad=14)
    ax.text(0, -lim * 1.02,
            f"OTU 总数 {len(mat_all)} · 阈值 丰度 > {THRESH} · 中心 {total_shared} 个为 5 组共有"
            f" · 仅展示相邻集合的 16 个区域；4 组交集 37 个 OTU 见附表",
            ha="center", va="top", fontsize=9.0, color="#6A7A88")
    fig.savefig(OUT / "fig1_flower_venn.png")
    plt.close(fig)

    # —— 统计表 ——
    summary = pd.DataFrame({
        "指标": ["OTU 总数", "阈值（丰度 >）", "分组数", "任意组出现的 OTU",
                 "5 组共有", "仅 4 组共有", "仅 3 组共有", "仅 2 组共有", "仅 1 组特有",
                 "任何组都不足阈值的 OTU"],
        "数值": [len(mat_all), THRESH, n, int(present.any(axis=1).sum()),
                 int(rc[rc.n_sets == 5]["count"].sum()), int(rc[rc.n_sets == 4]["count"].sum()),
                 int(rc[rc.n_sets == 3]["count"].sum()), int(rc[rc.n_sets == 2]["count"].sum()),
                 int(rc[rc.n_sets == 1]["count"].sum()), int((~present.any(axis=1)).sum())],
    })
    summary.to_csv(OUT / "flower_summary.csv", index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(OUT / "flower_venn_result.xlsx", engine="openpyxl") as w:
        summary.to_excel(w, sheet_name="summary", index=False)
        rc.to_excel(w, sheet_name="regions", index=False)
        present.astype(int).reset_index().to_excel(w, sheet_name="presence_matrix", index=False)

    print(summary.to_string(index=False))
    print()
    for k in [1, 2, 3, 4]:
        sub = rc[rc.n_sets == k]
        nz = sub[sub["count"] > 0]
        print(f'{k} 组交集: 组合 {len(sub)} 个，非零 {len(nz)} 个，合计 {sub["count"].sum()} OTU')
        if k <= 2:
            print(nz.to_string(index=False))
    print("\n输出:", OUT)


if __name__ == "__main__":
    main()
