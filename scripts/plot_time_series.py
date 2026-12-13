# -*- coding: utf-8 -*-
"""时间序列曲线图（Time Series Plot）

宽表：第一行样本名，第一列时刻点，格子为各样本在该时刻的数值。
分组表：样本名 → 组名（只允许两组）。
彩色曲线 = 各时刻该组均值；黑色填充带 = 均值 ± s.e.m。
P 值取最后一个时刻（3 h = 180 min）两组的差异检验：
  wilcox_test + 配对 → Wilcoxon 符号秩（精确）
  wilcox_test + 独立 → Mann-Whitney U（精确）
  t_test + 配对      → 配对 t
  t_test + 独立      → Welch t
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import MultipleLocator
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "charts" / "dynamic" / "时间序列曲线图.xlsx"
GROUP = ROOT / "data" / "charts" / "dynamic" / "时间序列曲线图1.xlsx"
OUT_DIR = ROOT / "output" / "时间序列曲线图"
NAME = "时间序列曲线图"

TEST = "wilcox_test"        # t_test / wilcox_test
PAIRED = True               # 是否配对
ERR = "sem"                 # sem / sd / ci95
Y_STEP = 5                  # y 轴主刻度间隔

COL_PV = "#2D6FBE"
COL_CV = "#EE8A2E"
INK = "#1A1A1A"


def fmt_p(p):
    if not np.isfinite(p):
        return "NA"
    if p >= 1e-4:
        return "%.4f" % p
    m, e = ("%.1e" % p).split("e")
    return "%se%s" % (m, e)


def err_of(a, kind):
    n = a.size
    s = a.std(ddof=1)
    if kind == "sd":
        return s
    if kind == "ci95":
        return stats.t.ppf(0.975, n - 1) * s / np.sqrt(n)
    return s / np.sqrt(n)


def two_group_test(a, b, kind, paired):
    if kind == "wilcox_test":
        if paired:
            return stats.wilcoxon(a, b, alternative="two-sided", method="exact")
        return stats.mannwhitneyu(a, b, alternative="two-sided", method="exact")
    if paired:
        return stats.ttest_rel(a, b)
    return stats.ttest_ind(a, b, equal_var=False)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    raw = pd.read_excel(DATA)
    grp = pd.read_excel(GROUP, header=None)
    grp.columns = ["sample", "group"]
    grp["sample"] = grp["sample"].astype(str).str.strip()
    grp["group"] = grp["group"].astype(str).str.strip()

    tcol = raw.columns[0]
    time = raw[tcol].astype(float).values
    samples = [str(c).strip() for c in raw.columns[1:]]
    mat = raw.iloc[:, 1:].astype(float).values          # time × sample

    order = []
    for g in grp["group"]:
        if g not in order:
            order.append(g)
    if len(order) < 2:
        raise SystemExit("分组表里少于两组")
    g1, g2 = order[0], order[1]

    idx = {}
    for gi, g in enumerate((g1, g2)):
        idx[g] = [samples.index(s) for s in grp.loc[grp["group"] == g, "sample"]
                  if s in samples]

    res = {}
    for g in (g1, g2):
        sub = mat[:, idx[g]]
        res[g] = dict(
            mean=sub.mean(1),
            err=np.array([err_of(sub[i], ERR) for i in range(sub.shape[0])]),
            n=sub.shape[1],
        )

    # 最后一个时刻的差异检验
    a = mat[-1, idx[g1]]
    b = mat[-1, idx[g2]]
    r = two_group_test(a, b, TEST, PAIRED)
    p = float(r.pvalue)
    stat = float(r.statistic)

    lo = min((res[g]["mean"] - res[g]["err"]).min() for g in (g1, g2))
    hi = max((res[g]["mean"] + res[g]["err"]).max() for g in (g1, g2))
    ylo = np.floor(lo / Y_STEP) * Y_STEP
    yhi = np.ceil(hi / Y_STEP) * Y_STEP

    fig = plt.figure(figsize=(3.62, 3.30))
    ax = fig.add_axes([0.155, 0.175, 0.655, 0.775])

    colors = [COL_PV, COL_CV]
    for gi, g in enumerate((g1, g2)):
        m, e = res[g]["mean"], res[g]["err"]
        ax.fill_between(time, m - e, m + e, color="black", linewidth=0, zorder=2)
    for gi, g in enumerate((g1, g2)):
        m = res[g]["mean"]
        ax.plot(time, m, color=colors[gi], lw=1.75, solid_capstyle="round",
                zorder=4 + gi * 0.1, label=g)

    ax.set_xlim(time.min(), time.max())
    ax.set_ylim(ylo, yhi)
    ax.xaxis.set_major_locator(MultipleLocator(30 if time.max() <= 200 else 60))
    ax.yaxis.set_major_locator(MultipleLocator(Y_STEP))

    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_linewidth(1.0)
        ax.spines[side].set_color(INK)
    ax.tick_params(direction="out", length=3.0, width=0.9, colors=INK,
                   labelsize=7.5, pad=2.5)
    ax.set_xlabel("Time after ablation(min)", fontsize=8, color=INK, labelpad=2)
    ax.set_ylabel("Accumulation Score", fontsize=8, color=INK, labelpad=3)

    ax.text(0.575, 0.095, "$P$ = " + fmt_p(p), transform=ax.transAxes,
            fontsize=8.5, color=INK, ha="center", va="bottom")

    ax.legend(loc="center left", bbox_to_anchor=(1.010, 0.64), frameon=False,
              fontsize=8, handlelength=1.25, handletextpad=0.45,
              labelspacing=0.35, borderaxespad=0.0)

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

    per = pd.DataFrame({"时刻(min)": time})
    for g in (g1, g2):
        per[g + "_均值"] = np.round(res[g]["mean"], 4)
        per[g + "_" + ERR] = np.round(res[g]["err"], 4)
    per[g1 + "_下界"] = np.round(res[g1]["mean"] - res[g1]["err"], 4)
    per[g1 + "_上界"] = np.round(res[g1]["mean"] + res[g1]["err"], 4)
    per[g2 + "_下界"] = np.round(res[g2]["mean"] - res[g2]["err"], 4)
    per[g2 + "_上界"] = np.round(res[g2]["mean"] + res[g2]["err"], 4)

    with pd.ExcelWriter(OUT_DIR / "时间序列结果.xlsx") as w:
        per.to_excel(w, sheet_name="逐时刻均值", index=False)
        pd.DataFrame({
            "指标": ["分组", "样本数", "样本", "时刻点数", "检验时刻", "检验方法",
                     "统计量", "P 值", "P（4 位显示）", "误差带"],
            "值": ["{} vs {}".format(g1, g2),
                   "{} / {}".format(res[g1]["n"], res[g2]["n"]),
                   "{} | {}".format(",".join(np.array(samples)[idx[g1]]),
                                    ",".join(np.array(samples)[idx[g2]])),
                   len(time), "%.1f min" % time.max(),
                   ("Wilcoxon 符号秩（精确）" if TEST == "wilcox_test" else "配对 t")
                   if PAIRED else
                   ("Mann-Whitney U（精确）" if TEST == "wilcox_test" else "Welch t"),
                   "%.4f" % stat, "%.6e" % p, fmt_p(p),
                   "s.e.m." if ERR == "sem" else ("SD" if ERR == "sd" else "95% CI")],
        }).to_excel(w, sheet_name="检验信息", index=False)

    print("分组：{} n={} / {} n={}".format(g1, res[g1]["n"], g2, res[g2]["n"]))
    print("时刻点 {} 个（{:.1f}~{:.1f}），误差带 {}".format(len(time), time.min(), time.max(), ERR))
    print("y 轴范围 {:.0f}~{:.0f}（数据带 {:.2f}~{:.2f}）".format(ylo, yhi, lo, hi))
    print("{} 检验（paired={}）：stat={:.4f}  P={:.6e} → 显示 {}".format(
        TEST, PAIRED, stat, p, fmt_p(p)))
    print("末时刻均值：{} {:.3f} / {} {:.3f}".format(
        g1, res[g1]["mean"][-1], g2, res[g2]["mean"][-1]))
    print("各检验对照（180 min，{}/{}）：".format(g1, g2))
    for name, fn in [
        ("配对 Wilcoxon 精确", lambda: stats.wilcoxon(a, b, alternative="two-sided", method="exact").pvalue),
        ("配对 t", lambda: stats.ttest_rel(a, b).pvalue),
        ("独立 MWU 精确", lambda: stats.mannwhitneyu(a, b, alternative="two-sided", method="exact").pvalue),
        ("Welch t", lambda: stats.ttest_ind(a, b, equal_var=False).pvalue),
    ]:
        print("  {:<16} P={:.6g}".format(name, fn()))


if __name__ == "__main__":
    main()
