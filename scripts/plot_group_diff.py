# -*- coding: utf-8 -*-
"""分组差异图（两组比较：均值柱 + 均值差森林图 + P 值）

数据一：首列物质 ID、首行样本 ID，其余为丰度矩阵
数据二：样本 → 分组（仅两组，每组至少 2 个重复）

三块内容共用同一行序（按数据一的行顺序自上而下）：
  左  = 两组均值横向柱状图（深灰 = 第一组，红 = 第二组）
  中  = 均值差与 95% 置信区间，虚线在 0；点落在哪侧就代表哪组更高
  右  = P 值文本（科学计数法，3 位有效数字）

输出：output/分组差异图/
  PNG(300dpi, RGB) / PDF / SVG / TIFF + 分组差异结果.xlsx
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Rectangle
from matplotlib.ticker import MaxNLocator
from scipy import stats

plt.rcParams["font.family"] = "Arial"
plt.rcParams["pdf.fonttype"] = 42
plt.rcParams["svg.fonttype"] = "none"
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(__file__).resolve().parents[1]
F_EXPR = ROOT / "data" / "group_compare" / "分组差异图1 (2).xlsx"
F_GROUP = ROOT / "data" / "group_compare" / "分组差异图1 (1).xlsx"
NAME = "分组差异图"
OUT_DIR = ROOT / "output" / NAME
OUT_DIR.mkdir(parents=True, exist_ok=True)

TEST = "t_test"            # t_test（Welch，与 R t.test 默认一致）/ wilcox_test
P_CUT = 1.0                # 展示阈值：只画 P <= P_CUT 的物质
COL_G1 = "#6B6B6B"         # 第一组（分组表里先出现的组）
COL_G2 = "#B04A46"         # 第二组
BAND = "#EFEFEF"
AXIS = "#4D4D4D"


def fmt_p(p):
    """3.44e-2 这种写法：两位小数尾数 + 去掉指数前导零"""
    if not np.isfinite(p):
        return "NA"
    m, e = ("%.2e" % p).split("e")
    return "%se%d" % (m, int(e))


def welch_ci(a, b, conf=0.95):
    """均值差 (a-b) 的 Welch 置信区间"""
    n1, n2 = len(a), len(b)
    v1, v2 = a.var(ddof=1) / n1, b.var(ddof=1) / n2
    se = np.sqrt(v1 + v2)
    df = (v1 + v2) ** 2 / (v1 ** 2 / (n1 - 1) + v2 ** 2 / (n2 - 1))
    tcrit = stats.t.ppf(0.5 + conf / 2, df)
    d = a.mean() - b.mean()
    return d - tcrit * se, d + tcrit * se


def main():
    expr = pd.read_excel(F_EXPR)
    expr.columns = [str(c).strip() for c in expr.columns]
    grp = pd.read_excel(F_GROUP, header=None)

    gmap = {}
    for _, r in grp.iterrows():
        s, g = str(r.iloc[0]).strip(), str(r.iloc[1]).strip()
        if not s or not g or s.lower() in ("sample", "sampleid", "name"):
            continue
        gmap[s] = g
    groups = list(dict.fromkeys(gmap.values()))
    if len(groups) < 2:
        raise SystemExit("分组数量不足 2 组")
    g1, g2 = groups[0], groups[1]
    samples = [c for c in expr.columns[1:] if c in gmap]
    s1 = [s for s in samples if gmap[s] == g1]
    s2 = [s for s in samples if gmap[s] == g2]
    if len(s1) < 2 or len(s2) < 2:
        raise SystemExit("每组至少要有 2 个重复")

    ids = expr.iloc[:, 0].astype(str)
    m1 = expr[s1].apply(pd.to_numeric, errors="coerce").mean(axis=1)
    m2 = expr[s2].apply(pd.to_numeric, errors="coerce").mean(axis=1)

    rows = []
    for i in range(len(expr)):
        a = pd.to_numeric(expr.loc[i, s1], errors="coerce").dropna().values.astype(float)
        b = pd.to_numeric(expr.loc[i, s2], errors="coerce").dropna().values.astype(float)
        if len(a) < 2 or len(b) < 2:
            rows.append((np.nan, np.nan, np.nan, np.nan))
            continue
        lo, hi = welch_ci(a, b)
        if TEST == "wilcox_test":
            p = stats.mannwhitneyu(a, b, alternative="two-sided").pvalue
        else:
            p = stats.ttest_ind(a, b, equal_var=False).pvalue
        rows.append((p, lo, hi, np.nan))
    df = pd.DataFrame(rows, columns=["p", "lo", "hi", "_"])
    keep = df["p"].notna() & (df["p"] <= P_CUT)

    res = pd.DataFrame({
        "物质": ids,
        "{}均值".format(g1): m1.round(6).values,
        "{}均值".format(g2): m2.round(6).values,
        "均值差({}-{})".format(g1, g2): (m1 - m2).round(6).values,
        "CI下限": df["lo"].round(6).values,
        "CI上限": df["hi"].round(6).values,
        "P值": df["p"].values,
        "显著(P<0.05)": np.where(df["p"] < 0.05, "是", "否"),
        "展示": np.where(keep, "是", "否"),
    })

    d = res[keep.values].reset_index(drop=True)
    n = len(d)
    if n == 0:
        raise SystemExit("没有 P <= %.3g 的物质" % P_CUT)

    y = np.arange(n)[::-1]                       # 第一行在最上面
    diff = d["均值差({}-{})".format(g1, g2)].values
    lo = d["CI下限"].values
    hi = d["CI上限"].values
    pv = d["P值"].values
    v1, v2 = d["{}均值".format(g1)].values, d["{}均值".format(g2)].values
    hi_grp_is_g2 = v2 > v1

    # ---------------- 版面 ----------------
    fig = plt.figure(figsize=(9.8, 6.0), facecolor="white")
    ax1 = fig.add_axes([0.125, 0.095, 0.400, 0.860])
    ax2 = fig.add_axes([0.600, 0.095, 0.260, 0.860])
    for ax in (ax1, ax2):
        ax.set_facecolor("none")
        for k in ("top", "right"):
            ax.spines[k].set_visible(False)
        for k in ("left", "bottom"):
            ax.spines[k].set_linewidth(0.8)
            ax.spines[k].set_color(AXIS)

    ax1.set_ylim(-0.65, n - 0.35)
    ax2.set_ylim(-0.65, n - 0.35)

    # 斑马底色：贯穿左右两个面板
    x0 = ax1.get_position().x0
    x1 = ax2.get_position().x1
    ylo, yhi = ax1.get_ylim()
    hFig = ax1.get_position().height
    rowFig = hFig / (yhi - ylo)
    for i in range(n):
        if i % 2 == 1:
            yb = ax1.get_position().y0 + (y[i] - 0.5 - ylo) * rowFig
            fig.add_artist(Rectangle((x0, yb), x1 - x0, rowFig, transform=fig.transFigure,
                                     facecolor=BAND, edgecolor="none", zorder=0))

    # 左：两组均值柱
    bh = 0.34
    ax1.barh(y + bh / 2 + 0.02, v1, height=bh, color=COL_G1, edgecolor="none", zorder=3)
    ax1.barh(y - bh / 2 - 0.02, v2, height=bh, color=COL_G2, edgecolor="none", zorder=3)
    ax1.set_xlim(0, max(v1.max(), v2.max()) * 1.06)
    ax1.set_ylim(-0.65, n - 0.35)
    ax1.xaxis.set_major_locator(MaxNLocator(nbins=7, integer=True))
    ax1.set_yticks(y)
    ax1.set_yticklabels(d["物质"].tolist(), fontsize=5.6, color="#1A1A1A")
    ax1.tick_params(axis="y", length=2.4, width=0.8, pad=2)
    ax1.tick_params(axis="x", labelsize=6.5, length=2.6, width=0.8, pad=2)
    ax1.set_xlabel("Mean", fontsize=7.5, fontweight="bold", labelpad=5)

    # 右：均值差 + 95% CI
    ax2.axvline(0, color="#1A1A1A", lw=0.8, ls=(0, (4.5, 2.6)), zorder=2)
    ax2.hlines(y, lo, hi, color=AXIS, lw=0.7, zorder=3)
    ax2.vlines(lo, y - 0.14, y + 0.14, color=AXIS, lw=0.7, zorder=3)
    ax2.vlines(hi, y - 0.14, y + 0.14, color=AXIS, lw=0.7, zorder=3)
    ax2.scatter(diff, y, s=9, c=np.where(hi_grp_is_g2, COL_G2, COL_G1),
                edgecolors="none", zorder=4)
    ax2.set_xlim(min(-1.0, np.floor(np.nanmin(lo)) - 0.35),
                 max(1.0, np.ceil(np.nanmax(hi)) + 0.35))
    ax2.set_ylim(-0.65, n - 0.35)
    ax2.xaxis.set_major_locator(MaxNLocator(nbins=8, integer=True))
    ax2.set_yticks([])
    ax2.tick_params(axis="x", labelsize=6.5, length=2.6, width=0.8, pad=2)
    ax2.set_xlabel("Difference in mean", fontsize=7.5, fontweight="bold", labelpad=5)
    ax2.set_title("95% confidence intervals", fontsize=7, fontweight="bold", pad=6)

    # 右侧 P 值文本列
    axp = ax2.get_yaxis_transform()
    for yy, p in zip(y, pv):
        ax2.text(1.030, yy, fmt_p(p), transform=axp, fontsize=5.6,
                 va="center", ha="left", color="#1A1A1A")
    ax2.text(1.175, 0.5, "P-value", transform=ax2.transAxes, rotation=90,
             fontsize=7, fontweight="bold", va="center", ha="center", color="#1A1A1A")

    # 图例：左下面板下方，两块色块并排、标签居中在其下
    lx, ly = 0.125, 0.050
    for k, (lab, col) in enumerate([(g1, COL_G1), (g2, COL_G2)]):
        fig.add_artist(Rectangle((lx + k * 0.030, ly), 0.017, 0.013,
                                 transform=fig.transFigure, facecolor=col,
                                 edgecolor="none"))
        fig.text(lx + k * 0.030 + 0.0085, ly - 0.008, lab, fontsize=6.5,
                 ha="center", va="top", color="#1A1A1A")

    for ext in ("png", "pdf", "svg", "tif"):
        fig.savefig(OUT_DIR / "{}.{}".format(NAME, ext), dpi=300, facecolor="white")
    plt.close(fig)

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
        bg.save(tmp, dpi=(300, 300), **({"compression": "tiff_lzw"} if e == "tif" else {}))
        bg.close()
        tmp.replace(pth)

    with pd.ExcelWriter(OUT_DIR / "分组差异结果.xlsx") as w:
        res.to_excel(w, sheet_name="逐物质结果", index=False)
        pd.DataFrame({
            "指标": ["组名", "样本数", "样本", "检验方法", "物质数", "P<0.05 数",
                     "P<0.05 占比", "均值差范围", "P 阈值"],
            "值": ["{} vs {}".format(g1, g2), "{} / {}".format(len(s1), len(s2)),
                   "{} | {}".format(",".join(s1), ",".join(s2)),
                   "Welch t" if TEST == "t_test" else "Mann-Whitney U",
                   n, int((pv < 0.05).sum()),
                   "%.1f%%" % (100 * (pv < 0.05).sum() / n),
                   "%.2f ~ %.2f" % (diff.min(), diff.max()), P_CUT],
        }).to_excel(w, sheet_name="检验信息", index=False)

    print("分组：{}={} / {}={}".format(g1, s1, g2, s2))
    print("展示 {} 个物质（P <= {}），其中 P<0.05 的 {} 个".format(n, P_CUT, int((pv < 0.05).sum())))
    print("均值差 {:.2f} ~ {:.2f}；P {:.3g} ~ {:.3g}".format(diff.min(), diff.max(), pv.min(), pv.max()))
    print("方向校验：{} 侧为 {}，另一侧为 {}".format(
        "正" if (v1 > v2).sum() > (v2 > v1).sum() else "负", g1, g2))
    for i in range(min(5, n)):
        print("  {}: {}={:.3f} {}={:.3f} diff={:.3f} CI[{:.3f},{:.3f}] P={}".format(
            d["物质"][i], g1, v1[i], g2, v2[i], diff[i], lo[i], hi[i], fmt_p(pv[i])))


if __name__ == "__main__":
    main()
