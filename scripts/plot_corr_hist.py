# -*- coding: utf-8 -*-
"""相关性柱状图 (distribution of pairwise correlation coefficients).

复现平台卡片「关联分析 > 相关性柱状图」:
    原始矩阵(首行样本 ID, 首列物质 ID) -> 物质两两相关 -> R 值频数直方图
    x = 相关系数分箱, y = 落入该箱的 R 值个数; 颜色按 R 从蓝经紫、浅粉到深红过渡

输出: PNG(300dpi, RGB) / PDF / SVG / TIFF(300dpi, LZW) + 相关系数表
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.ticker import FuncFormatter, MultipleLocator

# ---------------------------------------------------------------- 作图参数
DATA_FILE = Path(__file__).resolve().parents[1] / "data/correlation_network/相关性柱状图.xlsx"
OUT_DIR = Path(r"D:/kunai/data/相关性柱状图_output")
STEM = "相关性柱状图"

METHOD = "pearson"           # pearson / spearman
BIN_WIDTH = 0.1              # 组距: -1 ~ 1 共 20 箱 (与卡片一致)
BAR_RATIO = 0.97             # 柱宽 / 组距
X_LABEL, Y_LABEL = "Correlation", "Counts"

# R 值 -> 颜色: -1 深蓝 .. 0 浅粉 .. +1 深红 (按 (R+1)/2 定位)
CMAP_STOPS = [
    (0.00, "#24439A"),
    (0.15, "#3F62C4"),
    (0.30, "#8B6EBE"),
    (0.44, "#D2B2CD"),
    (0.50, "#F4DFE2"),
    (0.58, "#E8756C"),
    (0.72, "#D22C22"),
    (1.00, "#8B0D0D"),
]

FS_TICK = 8.5
FS_AXIS = 9.5

plt.rcParams.update({
    "font.family": "Arial",
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})


def nice_step(vmax: float, n: int = 5) -> float:
    """取一个读起来整齐的主刻度间隔."""
    raw = vmax / n
    mag = 10 ** np.floor(np.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


def load_matrix(path: Path):
    df = pd.read_excel(path, header=0)
    samples = [str(c).strip() for c in df.columns[1:]]
    ids = [str(v).strip() for v in df.iloc[:, 0]]
    mat = df.iloc[:, 1:].apply(pd.to_numeric, errors="coerce").to_numpy(float)
    if len(samples) < 5:
        raise SystemExit(f"样本数至少 5 个, 当前 {len(samples)} 个")
    keep = np.isfinite(mat).any(axis=1) & (np.nansum(np.abs(mat), axis=1) > 0)
    dropped = [ids[i] for i in np.where(~keep)[0]]
    if dropped:
        print(f"[warn] 全零/全空物质已剔除: {dropped}")
    return [s for s, k in zip(ids, keep) if k], samples, mat[keep]


def pairwise(mat: np.ndarray, method: str):
    """物质两两相关, 返回 (i, j, r, p)."""
    if method == "spearman":
        res = stats.spearmanr(mat, axis=1)
        corr, pval = np.asarray(res.correlation), np.asarray(res.pvalue)
    else:
        corr = np.corrcoef(mat)
        n = mat.shape[1]
        with np.errstate(invalid="ignore", divide="ignore"):
            t = corr * np.sqrt((n - 2) / (1 - corr ** 2))
        pval = 2 * stats.t.sf(np.abs(t), n - 2)
    iu = np.triu_indices(len(mat), 1)
    return iu[0], iu[1], corr[iu], pval[iu]


def main() -> None:
    ids, samples, mat = load_matrix(DATA_FILE)
    i, j, r, p = pairwise(mat, METHOD)
    ok = np.isfinite(r)
    i, j, r, p = i[ok], j[ok], r[ok], p[ok]

    edges = np.arange(-1.0, 1.0 + BIN_WIDTH / 2, BIN_WIDTH)
    counts, _ = np.histogram(r, bins=edges)
    centers = (edges[:-1] + edges[1:]) / 2

    cmap = LinearSegmentedColormap.from_list("corr_div", CMAP_STOPS)
    colors = cmap((np.clip(centers, -1, 1) + 1) / 2)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(7.0, 4.3), facecolor="white")
    ax.set_axisbelow(True)
    ax.grid(True, axis="y", color="#E6E6E6", linewidth=0.7)
    ax.bar(centers, counts, width=BIN_WIDTH * BAR_RATIO, color=colors,
           edgecolor="none", align="center", zorder=3)

    ax.set_xlim(-1.035, 1.035)
    ax.set_ylim(0, counts.max() * 1.14)
    ax.set_xticks(np.arange(-1.0, 1.01, 0.1))
    ax.xaxis.set_major_formatter(FuncFormatter(
        lambda v, _: "0.0" if abs(v) < 1e-9 else f"{v:.1f}"))
    step = nice_step(counts.max() * 1.14, 5)
    ax.yaxis.set_major_locator(MultipleLocator(step))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{int(v)}"))
    ax.set_xlabel(X_LABEL, fontsize=FS_AXIS, labelpad=6)
    ax.set_ylabel(Y_LABEL, fontsize=FS_AXIS, labelpad=6)
    ax.tick_params(axis="both", which="both", labelsize=FS_TICK,
                   length=3, width=0.8, colors="#333333")
    for sp in ax.spines.values():
        sp.set_linewidth(0.8)
        sp.set_color("#8A8A8A")

    fig.subplots_adjust(left=0.105, right=0.975, bottom=0.135, top=0.965)
    for ext, kw in (("png", dict(dpi=300)), ("pdf", {}), ("svg", {}),
                    ("tiff", dict(dpi=300, pil_kwargs={"compression": "tiff_lzw"}))):
        fig.savefig(f"{OUT_DIR}/{STEM}.{ext}", facecolor="white", **kw)
    fig.savefig(f"{OUT_DIR}/{STEM}_preview.png", dpi=120, facecolor="white")
    plt.close(fig)

    from PIL import Image
    for ext in ("png", "tiff"):
        path = f"{OUT_DIR}/{STEM}.{ext}"
        im = Image.open(path)
        if im.mode != "RGB":
            kwargs = {"dpi": (300, 300)}
            if ext == "tiff":
                kwargs["compression"] = "tiff_lzw"
            im.convert("RGB").save(path, **kwargs)

    tab = pd.DataFrame({"ID1": [ids[k] for k in i], "ID2": [ids[k] for k in j],
                        "r": r, "p": p})
    tab.to_csv(f"{OUT_DIR}/相关系数表.csv", index=False, encoding="utf-8-sig",
               float_format="%.6g")
    pd.DataFrame({"bin_left": edges[:-1].round(3), "bin_right": edges[1:].round(3),
                  "count": counts, "prop": (counts / counts.sum()).round(4)}
                 ).to_csv(f"{OUT_DIR}/R值频数分布.csv", index=False, encoding="utf-8-sig")

    print(f"物质 {len(mat)} x 样本 {len(samples)}; 方法 {METHOD}; R 值 {len(r)} 个")
    print(f"bins {len(counts)} 组距 {BIN_WIDTH} 峰值 {counts.max()} | "
          f"r 中位 {np.median(r):+.3f} 均值 {r.mean():+.3f} 极值 [{r.min():+.3f}, {r.max():+.3f}]")
    print(f"|r|>0.5 占比 {np.mean(np.abs(r) > 0.5):.1%}; p<0.05 占比 {np.mean(p < 0.05):.1%}")
    print(f"[ok] {OUT_DIR}")


if __name__ == "__main__":
    main()
