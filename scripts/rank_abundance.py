# -*- coding: utf-8 -*-
"""
丰度等级曲线（rank abundance curve）
x = OTU 按丰度降序的秩次，y = 相对丰度（对数轴）
曲线越宽丰富度越高，越平缓均匀度越高
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, LogLocator

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.facecolor"] = "white"
plt.rcParams["axes.facecolor"] = "white"
plt.rcParams["axes.edgecolor"] = "#B8C4CE"
plt.rcParams["axes.labelcolor"] = "#1F2D3A"
plt.rcParams["text.color"] = "#1F2D3A"
plt.rcParams["xtick.color"] = "#4A5A6A"
plt.rcParams["ytick.color"] = "#4A5A6A"
plt.rcParams["savefig.dpi"] = 300
plt.rcParams["savefig.bbox"] = "tight"

SRC = Path(__file__).resolve().parents[1] / "data/microbiome/丰富等级曲线.xlsx"
OUT = Path(r"D:\kunai\data\丰富等级曲线_output")

COLORS = ["#D96A6A", "#4C8FC4", "#3B5C8A", "#4E9E6B", "#8E6BA8", "#E0A03C"]


def chao1(counts: np.ndarray) -> float:
    n1 = int((counts == 1).sum())
    n2 = int((counts == 2).sum())
    S = int((counts > 0).sum())
    if n2 == 0:
        return float(S + n1 * (n1 - 1) / 2)
    return float(S + n1 * (n1 - 1) / (2 * (n2 + 1)))


def metrics(mat: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for s in mat.columns:
        v = mat[s].to_numpy()
        v = v[v > 0]
        v = np.sort(v)[::-1]
        rel = v / v.sum()
        S = len(v)
        shannon = float(-(rel * np.log(rel)).sum())
        simpson = float(1 - (rel ** 2).sum())
        rows.append({
            "sample": s,
            "reads": int(v.sum()),
            "richness": S,
            "chao1": round(chao1(v), 1),
            "shannon": round(shannon, 3),
            "simpson": round(simpson, 4),
            "pielou": round(shannon / np.log(S), 4),
            "top1_pct": round(rel[0] * 100, 2),
            "top10_pct": round(rel[:10].sum() * 100, 2),
            "min_rel": float(rel[-1]),
        })
    return pd.DataFrame(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    d = pd.read_excel(SRC)
    d = d.dropna(how="all")
    d = d[d.iloc[:, 0].notna()].reset_index(drop=True)
    d.columns = [str(c).strip() for c in d.columns]
    d = d.rename(columns={d.columns[0]: "OTU"}).drop_duplicates("OTU").set_index("OTU")
    mat = d.apply(pd.to_numeric, errors="coerce").fillna(0).round().astype(np.int64)

    m = metrics(mat)
    m.to_csv(OUT / "rank_abundance_metrics.csv", index=False, encoding="utf-8-sig")

    fig, ax = plt.subplots(figsize=(7.4, 6.2))
    for i, s in enumerate(mat.columns):
        v = mat[s].to_numpy()
        v = np.sort(v[v > 0])[::-1] / v[v > 0].sum()
        ax.step(np.arange(1, len(v) + 1), v, where="post", color=COLORS[i % len(COLORS)],
                lw=1.5, label=s, alpha=0.95)

    ax.set_yscale("log")
    lo = min(r for r in m["min_rel"])
    ax.set_ylim(lo * 0.75, 0.45)
    ax.set_xlim(0, m["richness"].max() * 1.04)

    ax.yaxis.set_major_locator(LogLocator(base=10, numticks=8))
    ax.yaxis.set_major_formatter(FuncFormatter(
        lambda y, _: f"{y:g}" if y >= 1 else f"{y:.0e}".replace("e-0", "e-").replace("e-", "e-")))
    ax.grid(True, which="major", color="#E6ECF2", lw=0.9)
    ax.grid(True, which="minor", color="#F2F6FA", lw=0.6)
    ax.set_axisbelow(True)

    ax.set_xlabel("OTU rank（按丰度降序）", fontsize=12)
    ax.set_ylabel("相对丰度（对数刻度）", fontsize=12)
    ax.set_title("丰度等级曲线：6 个样本的 OTU 丰富度与均匀度", loc="left",
                 fontsize=13.5, fontweight="bold", pad=14)
    ax.legend(frameon=False, fontsize=9.5, loc="upper right")
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)

    steep = m.loc[m["top1_pct"].idxmax()]
    even = m.loc[m["pielou"].idxmax()]
    ax.text(0.02, 0.06,
            f"{steep['sample']} 优势度最高（Top1 {steep['top1_pct']:.1f}%，曲线最陡）\n"
            f"{even['sample']} 最均匀（Pielou {even['pielou']:.3f}，曲线最平缓）\n"
            f"6 个样本丰富度均为 {int(m['richness'].max())}，差异全部来自均匀度",
            transform=ax.transAxes, ha="left", va="bottom", fontsize=8.4,
            color="#5A6B7B", linespacing=1.55)
    fig.savefig(OUT / "fig1_rank_abundance.png")
    plt.close(fig)

    summary = pd.DataFrame({
        "指标": ["样本数", "OTU 数（表内）", "丰富度范围", "总 reads 范围",
                 "Shannon 范围", "Pielou 范围", "Top1 占比范围"],
        "数值": [len(mat.columns), len(mat),
                 f'{m.richness.min()}–{m.richness.max()}',
                 f'{m.reads.min():,}–{m.reads.max():,}',
                 f'{m.shannon.min():.3f}–{m.shannon.max():.3f}',
                 f'{m.pielou.min():.4f}–{m.pielou.max():.4f}',
                 f'{m.top1_pct.min():.1f}%–{m.top1_pct.max():.1f}%'],
    })
    with pd.ExcelWriter(OUT / "rank_abundance_result.xlsx", engine="openpyxl") as w:
        summary.to_excel(w, sheet_name="summary", index=False)
        m.to_excel(w, sheet_name="alpha_diversity", index=False)

    print(summary.to_string(index=False))
    print()
    print(m.to_string(index=False))
    print("\n输出:", OUT)


if __name__ == "__main__":
    main()
