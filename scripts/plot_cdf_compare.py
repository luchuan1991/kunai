# -*- coding: utf-8 -*-
"""累积分布函数（CDF）对比图

三列长表：基因名 / 数值（Log2FC 或其他分布数据）/ 组别名。
按组画经验累积分布曲线（排序值 vs i/n 折线），并对前两组做 t 或
Mann-Whitney U 检验，P 值标注在右下角。

输出：output/累积分布函数(cdf)对比图/
      PNG(300dpi, RGB) / PDF / SVG / TIFF + 检验结果.xlsx
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter
from scipy import stats

plt.rcParams["font.family"] = "Arial"
plt.rcParams["pdf.fonttype"] = 42
plt.rcParams["svg.fonttype"] = "none"
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "charts" / "box_violin" / "累积分布函数(cdf)对比图.xlsx"
NAME = "累积分布函数(cdf)对比图"
OUT_DIR = ROOT / "output" / NAME
OUT_DIR.mkdir(parents=True, exist_ok=True)

TEST = "mannwhitney"          # ttest / mannwhitney
PAIRED = False
LOG2 = False                  # 数据已是 log2FC，不再转换
COLORS = ["#000000", "#ED1C24", "#1F6FEB", "#F5A623"]
X_TITLE = "Expressed genes average"
Y_TITLE = "Cumulative distribution"


def ecdf(v):
    """经验累积分布：排序值与 i/n 一一对应（与平台一致的折线画法）。"""
    v = np.sort(np.asarray(v, dtype=float))
    n = v.size
    return v, np.arange(1, n + 1) / n


def p_text(p):
    if not np.isfinite(p):
        return "p = NA"
    if p < 1e-4:
        return "p = {:.2e}".format(p)
    return "p = {:.6f}".format(p)


def main():
    df = pd.read_excel(DATA)
    df.columns = ["Gene", "Value", "Group"]
    groups = list(dict.fromkeys(df["Group"].astype(str)))
    if len(groups) < 2:
        raise SystemExit("分组数不足 2 组")

    data = {}
    for g in groups:
        v = pd.to_numeric(df.loc[df["Group"].astype(str) == g, "Value"], errors="coerce").dropna()
        v = v.to_numpy(dtype=float)
        if LOG2:
            v = v[v > 0]
            v = np.log2(v)
        data[g] = v

    a, b = data[groups[0]], data[groups[1]]
    if TEST == "mannwhitney":
        if PAIRED:
            res = stats.wilcoxon(a, b)
            stat_name, stat = "W", float(res.statistic)
        else:
            res = stats.mannwhitneyu(a, b, alternative="two-sided")
            stat_name, stat = "U", float(res.statistic)
    else:
        if PAIRED:
            res = stats.ttest_rel(a, b)
            stat_name, stat = "t", float(res.statistic)
        else:
            res = stats.ttest_ind(a, b, equal_var=False)
            stat_name, stat = "t", float(res.statistic)
    p = float(res.pvalue)

    # ---------------- 绘图 ----------------
    fig = plt.figure(figsize=(5.55, 4.28), facecolor="white")
    ax = fig.add_axes([0.145, 0.170, 0.605, 0.785])
    ax.set_facecolor("white")

    for i, g in enumerate(groups):
        x, y = ecdf(data[g])
        ax.plot(x, y, color=COLORS[i % len(COLORS)], lw=1.05,
                solid_capstyle="round", zorder=3 + i, label=g)

    ax.set_xlim(-2, 2)
    ax.set_ylim(0, 1)
    ax.set_xticks([-2, -1, 0, 1, 2])
    ax.set_yticks(np.arange(0, 1.01, 0.2))
    ax.yaxis.set_major_formatter(FuncFormatter(
        lambda v, _: ("%g" % v)))
    ax.set_xlabel(X_TITLE, fontsize=8, fontweight="bold", labelpad=6)
    ax.set_ylabel(Y_TITLE, fontsize=8, fontweight="bold", labelpad=6)
    ax.tick_params(axis="both", which="major", labelsize=7, width=0.8,
                   length=3, pad=2.5, colors="black")
    for s in ax.spines.values():
        s.set_linewidth(0.8)
        s.set_color("black")

    ax.text(0.925, 0.115, p_text(p), transform=ax.transAxes,
            ha="right", va="bottom", fontsize=6.6, color="black")

    leg = ax.legend(loc="center left", bbox_to_anchor=(1.055, 0.45),
                    frameon=False, fontsize=6.6, handlelength=1.7,
                    labelspacing=0.85, borderaxespad=0.0)
    for t in leg.get_texts():
        t.set_color("black")

    # ---------------- 保存 ----------------
    for ext in ("png", "pdf", "svg", "tif"):
        fig.savefig(OUT_DIR / "{}.{}".format(NAME, ext), dpi=300,
                    facecolor="white", bbox_inches=None)
    plt.close(fig)

    # 期刊要求 RGB、白底、无 alpha
    from PIL import Image as _Img
    for e in ("png", "tif"):
        pth = OUT_DIR / "{}.{}".format(NAME, e)
        im = _Img.open(pth)
        if im.mode != "RGBA":
            im.close()
            continue
        bg = _Img.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[-1])
        im.close()
        tmp = pth.with_name(pth.stem + "_conv" + pth.suffix)
        bg.save(tmp, dpi=(300, 300),
                **({"compression": "tiff_lzw"} if e == "tif" else {}))
        bg.close()
        tmp.replace(pth)

    # ---------------- 结果表 ----------------
    rows = []
    for g in groups:
        v = data[g]
        rows.append({
            "分组": g, "n": int(v.size), "均值": round(float(v.mean()), 4),
            "标准差": round(float(v.std(ddof=1)), 4),
            "中位数": round(float(np.median(v)), 4),
            "最小值": round(float(v.min()), 4), "最大值": round(float(v.max()), 4),
        })
    desc = pd.DataFrame(rows)

    ks = stats.ks_2samp(a, b)
    test_df = pd.DataFrame([{
        "比较": "{} vs {}".format(groups[1], groups[0]),
        "检验": ("Mann-Whitney U" if TEST == "mannwhitney" else "Welch t") + ("（配对）" if PAIRED else ""),
        "统计量": round(stat, 4), "P值": float("{:.6e}".format(p)),
        "KS D": round(float(ks.statistic), 4),
        "KS P": float("{:.6e}".format(float(ks.pvalue))),
    }])

    with pd.ExcelWriter(OUT_DIR / "检验结果.xlsx") as w:
        desc.to_excel(w, sheet_name="描述统计", index=False)
        test_df.to_excel(w, sheet_name="检验结果", index=False)

    print(desc.to_string(index=False))
    print(test_df.to_string(index=False))
    print("groups:", groups, "| p =", p)


if __name__ == "__main__":
    main()
