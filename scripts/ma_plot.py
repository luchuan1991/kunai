# -*- coding: utf-8 -*-
"""MA 火山图（Bland–Altman）：M = log2(R/G)，A = (log2R + log2G)/2。

颜色来自数据自带的 significant 列（up / down / no），不由阈值重新判定。

输出：PNG(300dpi,RGB) / PDF / SVG / TIFF + 计算表
"""

from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle

DATA_XLSX = Path(__file__).resolve().parents[1] / "data/differential/MA火山图.xlsx"
OUT_DIR = Path("D:/kunai/output/MA火山图")
STEM = "MA火山图"

M_CUT = 1.0
C_UP, C_DN, C_NS = "#E8402A", "#2B5FD9", "#9E9E9E"


def load() -> pd.DataFrame:
    df = pd.read_excel(DATA_XLSX)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns={df.columns[0]: "gene", df.columns[1]: "R",
                            df.columns[2]: "G", df.columns[3]: "sig",
                            df.columns[4]: "label"})
    for c in ("R", "G"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["label"] = pd.to_numeric(df["label"], errors="coerce").fillna(0).astype(int)
    df["sig"] = df["sig"].astype(str).str.strip().str.lower()
    df = df.dropna(subset=["R", "G"])
    df = df[(df["R"] > 0) & (df["G"] > 0)]
    df["M"] = np.log2(df["R"] / df["G"])
    df["A"] = (np.log2(df["R"]) + np.log2(df["G"])) / 2
    return df


def draw(df: pd.DataFrame) -> plt.Figure:
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 9,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })
    fig, ax = plt.subplots(figsize=(6.6, 5.4))
    fig.subplots_adjust(left=0.10, right=0.975, top=0.915, bottom=0.115)

    xmin, xmax = -10.5, 15.0
    ymax = max(abs(df["M"]).max(), 15.0)

    # 上下底色：M>0 上调区（粉），M<0 下调区（绿）
    ax.add_patch(Rectangle((xmin, 0), xmax - xmin, ymax, facecolor="#F9DCE9",
                           edgecolor="none", zorder=0))
    ax.add_patch(Rectangle((xmin, -ymax), xmax - xmin, ymax, facecolor="#D9F0E2",
                           edgecolor="none", zorder=0))

    style = {"up": (C_UP, 13, 0.9, 3), "down": (C_DN, 13, 0.9, 3),
             "no": (C_NS, 8, 0.45, 2)}
    for key in ("no", "down", "up"):
        sub = df[df["sig"] == key]
        if sub.empty:
            continue
        c, s, a, z = style[key]
        ax.scatter(sub["A"], sub["M"], s=s, c=c, alpha=a,
                   linewidths=0.25, edgecolors="white" if key != "no" else "none",
                   zorder=z)

    # 参考线
    ax.axhline(0, color="#1A1A1A", linewidth=1.1, zorder=4)
    for yv in (M_CUT, -M_CUT):
        ax.axhline(yv, color="#1A1A1A", linewidth=0.9, linestyle=(0, (4, 3)), zorder=4)

    # 标签
    placed = []
    lab = df[df["label"] == 1].sort_values("A")
    for k, (_, r) in enumerate(lab.iterrows()):
        x0, y0 = float(r["A"]), float(r["M"])
        up = y0 >= 0
        dy = 0.62 if up else -0.62
        cands = []
        for step in range(1, 6):
            cands.append((x0, y0 + dy * step))
            cands.append((x0 + 1.6, y0 + dy * step))
            cands.append((x0 - 1.6, y0 + dy * step))
        cands.append((x0 + 3.0, y0 + dy * 2))
        cands.append((x0 - 3.0, y0 + dy * 2))
        xx, yy = x0, y0 + dy
        for cx, cy in cands:
            if not any(abs(cx - px) < 1.75 and abs(cy - py) < 1.30 for px, py in placed):
                xx, yy = cx, cy
                break
        placed.append((xx, yy))
        far = abs(xx - x0) > 0.9 or abs(yy - y0) > 1.0
        ax.annotate(r["gene"], xy=(x0, y0), xytext=(xx, yy),
                    ha="center", va="bottom" if up else "top",
                    fontsize=5.0, color="#3A3A3A", zorder=6,
                    arrowprops=dict(arrowstyle="-", color="#8A8A8A", lw=0.45,
                                    shrinkA=0, shrinkB=3) if far else None,
                    path_effects=[pe.withStroke(linewidth=1.6, foreground="white")])

    ax.set_xlim(xmin, xmax)
    ax.set_ylim(-ymax, ymax)
    ax.set_xticks([-10, -5, 0, 5, 10, 15])
    ax.set_yticks([-15, -10, -5, 0, 5, 10, 15])
    ax.set_xlabel("A", fontsize=11)
    ax.set_ylabel("M", fontsize=11)
    ax.set_title("MA Plot", fontsize=11.5, pad=8)
    ax.tick_params(axis="both", labelsize=8.5)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)

    n_up = int((df["sig"] == "up").sum())
    n_dn = int((df["sig"] == "down").sum())
    n_ns = int((df["sig"] == "no").sum())
    ax.legend(handles=[
        Line2D([], [], marker="o", linestyle="", markersize=5,
               markerfacecolor=C_UP, markeredgecolor="white", label=f"UP ({n_up})"),
        Line2D([], [], marker="o", linestyle="", markersize=5,
               markerfacecolor=C_NS, markeredgecolor="none", label=f"NO ({n_ns})"),
        Line2D([], [], marker="o", linestyle="", markersize=5,
               markerfacecolor=C_DN, markeredgecolor="white", label=f"DOWN ({n_dn})"),
    ], loc="upper right", bbox_to_anchor=(0.995, 0.995), frameon=True,
        facecolor="white", edgecolor="#DDDDDD", framealpha=0.95,
        fontsize=7.6, handletextpad=0.5, labelspacing=0.55, borderpad=0.5)
    return fig


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = load()
    df[["gene", "R", "G", "M", "A", "sig", "label"]].to_csv(
        OUT_DIR / f"{STEM}_计算表.csv", index=False, encoding="utf-8-sig")

    fig = draw(df)
    for ext, kw in (("png", {"dpi": 300}), ("pdf", {}), ("svg", {}),
                    ("tiff", {"dpi": 300, "pil_kwargs": {"compression": "tiff_lzw"}})):
        fig.savefig(OUT_DIR / f"{STEM}.{ext}", facecolor="white", **kw)
    plt.close(fig)

    from PIL import Image
    for ext, kw in (("png", {}), ("tiff", {"compression": "tiff_lzw"})):
        fp = OUT_DIR / f"{STEM}.{ext}"
        im = Image.open(fp)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im, mask=im.split()[-1])
            im = bg
        elif im.mode != "RGB":
            im = im.convert("RGB")
        im.save(fp, dpi=(300, 300), **kw)

    print(f"n={len(df)}")
    print(df["sig"].value_counts().to_string())
    print(f"M 范围 {df['M'].min():.2f} ~ {df['M'].max():.2f} | "
          f"A 范围 {df['A'].min():.2f} ~ {df['A'].max():.2f}")
    # 与 sig 列的一致性核查
    up_by_M = (df["M"] > M_CUT).sum()
    dn_by_M = (df["M"] < -M_CUT).sum()
    cross = pd.crosstab(df["sig"], np.where(df["M"] > M_CUT, "M>1",
                         np.where(df["M"] < -M_CUT, "M<-1", "|M|<=1")))
    print("\nsig 列与 |M| 阈值的一致性：\n", cross.to_string())
    print("saved ->", OUT_DIR)


if __name__ == "__main__":
    main()
