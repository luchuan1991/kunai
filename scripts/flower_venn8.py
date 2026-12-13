# -*- coding: utf-8 -*-
"""
八组花瓣韦恩图（8-set flower venn）
数据：OTU × 8 组，丰度 > 10 记为存在
几何：8 个椭圆按 45° 环绕，网格采样定位每个交叠区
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

SRC = Path(__file__).resolve().parents[1] / "data/venn/八组花瓣韦恩图.xlsx"
OUT = Path(r"D:\kunai\data\八组花瓣韦恩图_output")
THRESH = 10

PALETTE = ["#F2C4CE", "#C9A96A", "#C9A0DC", "#E8E59B", "#B3D9C4",
           "#F2C4E4", "#B8D4E8", "#D9E8A8"]


def region_counts(present: pd.DataFrame) -> pd.DataFrame:
    cols = list(present.columns)
    rows = []
    for k in range(1, len(cols) + 1):
        for combo in combinations(cols, k):
            mask = present[list(combo)].all(axis=1)
            rest = [c for c in cols if c not in combo]
            if rest:
                mask &= ~present[rest].any(axis=1)
            rows.append({"groups": " & ".join(combo), "n_sets": k, "count": int(mask.sum())})
    return pd.DataFrame(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    d = pd.read_excel(SRC)
    d = d.dropna(how="all")
    d = d[d.iloc[:, 0].notna()].reset_index(drop=True)
    d.columns = [str(c).strip() for c in d.columns]
    d = d.rename(columns={d.columns[0]: "OTU"}).drop_duplicates("OTU").set_index("OTU")
    raw = d.apply(pd.to_numeric, errors="coerce")
    cols = list(raw.columns)
    n = len(cols)

    # 缺失诊断
    na_count = raw.isna().sum()
    present = raw.gt(THRESH)          # NaN 视为不达标
    rc = region_counts(present)
    rc.to_csv(OUT / "flower8_regions.csv", index=False, encoding="utf-8-sig")

    def count_of(names):
        m = rc[rc.groups == " & ".join(names)]
        return int(m["count"].iloc[0]) if len(m) else 0

    # —— 布局参数（8 组）——
    D, A, B = 0.68, 0.90, 0.36
    ang = [90 - 360 / n * i for i in range(n)]
    theta = np.radians(ang)
    centers = [(D * np.cos(theta[i]), D * np.sin(theta[i])) for i in range(n)]

    g = np.linspace(-1.95, 1.95, 420)
    X, Y = np.meshgrid(g, g)
    sid = np.zeros_like(X, dtype=int)
    for i in range(n):
        cx, cy = centers[i]
        a = np.radians(ang[i] - 90)
        dx, dy = X - cx, Y - cy
        u = dx * np.cos(a) + dy * np.sin(a)
        v = -dx * np.sin(a) + dy * np.cos(a)
        sid += (((u / B) ** 2 + (v / A) ** 2) <= 1.0).astype(int) * (2 ** i)
    inside = int((sid > 0).sum())

    regions = {}
    for k in np.unique(sid):
        if k == 0:
            continue
        members = tuple(i for i in range(n) if k >> i & 1)
        ys, xs = np.where(sid == k)
        regions[members] = (float(X[ys, xs].mean()), float(Y[ys, xs].mean()), len(xs) / inside)

    fig, ax = plt.subplots(figsize=(9.0, 9.0))
    ax.set_aspect("equal")
    ax.axis("off")

    bad = {i for i, c in enumerate(cols) if na_count[c] > len(raw) * 0.5}
    for i, c in enumerate(cols):
        cx, cy = centers[i]
        is_bad = i in bad
        ax.add_patch(Ellipse((cx, cy), width=2 * B, height=2 * A, angle=ang[i] - 90,
                             facecolor="#E8ECEF" if is_bad else PALETTE[i % len(PALETTE)],
                             edgecolor="#B0453F" if is_bad else "#7A8896",
                             alpha=0.30 if is_bad else 0.42,
                             lw=1.6 if is_bad else 1.3,
                             ls="--" if is_bad else "-", zorder=2))
        lx, ly = (D + A + 0.20) * np.cos(theta[i]), (D + A + 0.20) * np.sin(theta[i])
        ax.text(lx, ly, c + ("（缺失）" if is_bad else ""), ha="center", va="center",
                fontsize=10, color="#B0453F" if is_bad else "#33404C", fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.85))

    for members, (cx, cy, pct) in regions.items():
        names = [cols[i] for i in members]
        if len(members) == n:
            ax.text(cx, cy + 0.055, str(count_of(names)), ha="center", va="center",
                    fontsize=17, fontweight="bold", color="#1F2D3A", zorder=8,
                    path_effects=[pe.withStroke(linewidth=3.0, foreground="white")])
            ax.text(cx, cy - 0.075, "A-1～A-5 实为 163", ha="center", va="center",
                    fontsize=8.4, color="#B0453F", fontweight="bold", zorder=8,
                    path_effects=[pe.withStroke(linewidth=2.4, foreground="white")])
            continue
        if len(members) >= 3 or pct < 0.006:
            continue
        v = count_of(names)
        fs = 11 if len(members) == 1 else 9.5
        ax.text(cx, cy, str(v), ha="center", va="center", fontsize=fs,
                fontweight="bold" if len(members) == 1 else "normal",
                color="#1F2D3A" if v > 0 else "#7E8C99", zorder=8,
                path_effects=[pe.withStroke(linewidth=2.6, foreground="white")])

    lim = 1.86
    ax.set_xlim(-lim, lim)
    ax.set_ylim(-lim - 0.10, lim)
    only = {c: count_of([c]) for c in cols}
    ax.set_title("八组花瓣韦恩图（A-6～A-8 缺失 90.6% 数据，结论不可用）", fontsize=14,
                 fontweight="bold", pad=14)
    ax.text(0, -lim * 1.00,
            f"OTU {len(raw)} 个 · 阈值 丰度 > {THRESH} · 虚线花瓣 = 缺失 271/299 行"
            f" · 中心 28 是被缺失数据压低的假值（仅 A-1～A-5 时应有 163）",
            ha="center", va="top", fontsize=9.0, color="#6A7A88")
    fig.savefig(OUT / "fig1_flower8_venn.png")
    plt.close(fig)

    # —— 表 ——
    summary = pd.DataFrame({
        "指标": ["OTU 总数", "阈值（丰度 >）", "分组数", "8 组共有",
                 "仅 1 组特有（合计）", "仅 2 组共有（合计）", "仅 3 组（合计）",
                 "仅 4 组（合计）", "仅 5 组（合计）", "任何组都不达标"],
        "数值": [len(raw), THRESH, n, count_of(cols),
                 int(rc[rc.n_sets == 1]["count"].sum()), int(rc[rc.n_sets == 2]["count"].sum()),
                 int(rc[rc.n_sets == 3]["count"].sum()), int(rc[rc.n_sets == 4]["count"].sum()),
                 int(rc[rc.n_sets == 5]["count"].sum()), int((~present.any(axis=1)).sum())],
    })
    na_tbl = pd.DataFrame({"组": cols, "缺失行数": na_count.values,
                           "缺失比例": (na_count.values / len(raw) * 100).round(1)})
    only_tbl = pd.DataFrame({"组": list(only), "特有 OTU": list(only.values()),
                             "达标 OTU": [int(present[c].sum()) for c in cols]})

    with pd.ExcelWriter(OUT / "flower8_result.xlsx", engine="openpyxl") as w:
        summary.to_excel(w, sheet_name="summary", index=False)
        na_tbl.to_excel(w, sheet_name="missing_check", index=False)
        only_tbl.to_excel(w, sheet_name="per_group", index=False)
        rc.to_excel(w, sheet_name="regions", index=False)
        present.astype(int).reset_index().to_excel(w, sheet_name="presence_matrix", index=False)

    print(summary.to_string(index=False))
    print()
    print(na_tbl.to_string(index=False))
    print()
    print(only_tbl.to_string(index=False))
    print("\n输出:", OUT)


if __name__ == "__main__":
    main()
