# -*- coding: utf-8 -*-
"""分组配对检验连线图（指数比例）

第一列 = 变量（每幅小图的标题），第二列 = 颜色分组，
第三列起 = 参与配对检验的各组（同一行的多个数值两两配对）。
任一行有 NA 时，该行不参与涉及该列的那一次检验（按对完整）。

检验：配对 t / 配对秩和（Wilcoxon 符号秩，样本量小用精确分布）。
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
import matplotlib.ticker
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]

# 用法：python scripts/plot_paired_link.py [数据文件] [输出子目录名] [纵轴标题]
DATA = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "group_compare" / "分组配对检验连线图（指数比例）.xlsx"
if not DATA.is_absolute():
    DATA = ROOT / DATA
OUT_NAME = sys.argv[2] if len(sys.argv) > 2 else DATA.stem
YLABEL = sys.argv[3] if len(sys.argv) > 3 else "Index (%)"
OUT_DIR = ROOT / "output" / OUT_NAME

TEST = "t"          # t / wilcox
LOG = False          # True 则纵轴取 log10
NAME = "分组配对检验连线图" + ("_对数纵轴" if LOG else "")
STARS = [(0.001, "***"), (0.01, "**"), (0.05, "*")]


def star_of(p):
    if not np.isfinite(p):
        return ""
    for cut, s in STARS:
        if p < cut:
            return s
    return ""


def wilcox_exact(x, y):
    """Wilcoxon 符号秩：按 |差值| 取平均秩，枚举 2^n 种符号组合的精确双侧 p
    （含结时用平均秩，scipy 的 method='exact' 在有结时给的是另一套近似值）。"""
    d = np.asarray(x, float) - np.asarray(y, float)
    d = d[d != 0]
    n = d.size
    if n == 0:
        return np.nan, np.nan
    r = stats.rankdata(np.abs(d))
    W = float(r[d > 0].sum())
    mu = r.sum() / 2
    obs = abs(W - mu)
    if n <= 24:
        cnt = 0
        for signs in range(1 << n):
            s = 0.0
            for k in range(n):
                if signs >> k & 1:
                    s += r[k]
            if abs(s - mu) >= obs - 1e-9:
                cnt += 1
        return W, cnt / float(1 << n)
    rr = np.round(r * 2).astype(int)
    tot = int(rr.sum())
    ways = np.zeros(tot + 1, dtype=object)
    ways[0] = 1
    for v in rr:
        nx = ways.copy()
        nx[v:] += ways[:tot + 1 - v]
        ways = nx
    W2 = int(round(W * 2))
    lo = int(sum(ways[:W2 + 1]))
    hi = int(sum(ways[W2:]))
    return W, float(2 * min(lo, hi) / (1 << n))


def fmt_p(p):
    if not np.isfinite(p):
        return "NA"
    if p >= 1e-4:
        return "%.4f" % p
    m, e = ("%.1e" % p).split("e")
    return "%se%s" % (m, e)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    raw = pd.read_excel(DATA)
    raw.columns = [str(c).strip() for c in raw.columns]
    var_col, grp_col = raw.columns[0], raw.columns[1]
    cols = list(raw.columns[2:])
    raw[var_col] = raw[var_col].astype(str).str.strip()
    raw[grp_col] = raw[grp_col].astype(str).str.strip()
    for c in cols:
        raw[c] = pd.to_numeric(raw[c], errors="coerce")

    vars_ = sorted(raw[var_col].unique())
    groups = []
    for g in raw[grp_col]:
        if g not in groups:
            groups.append(g)

    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["Times New Roman", "DejaVu Serif"],
        "axes.unicode_minus": False,
        "mathtext.fontset": "dejavuserif",
    })

    palette = ["#FDBE39", "#1A1A1A", "#4C78A8", "#C44E52", "#55A868"]
    gcolor = {g: palette[i % len(palette)] for i, g in enumerate(groups)}

    nP = len(vars_)
    fig, axes = plt.subplots(1, nP, figsize=(2.35 * nP + 0.55, 3.05), squeeze=False)
    axes = axes[0]

    rows_out = []
    pairs = [(i, j) for i in range(len(cols)) for j in range(i + 1, len(cols))]

    for pi, v in enumerate(vars_):
        ax = axes[pi]
        dv = raw[raw[var_col] == v]
        xs = np.arange(len(cols))

        # 先算检验：显著性层数决定顶部留白
        tests = []
        for (i, j) in sorted(pairs, key=lambda q: (q[1] - q[0], q[0])):
            ca, cb = dv[cols[i]], dv[cols[j]]
            m = ca.notna() & cb.notna()
            aa, bb = ca[m].values, cb[m].values
            if len(aa) < 3:
                continue
            if TEST == "wilcox":
                if len(aa) <= 60:
                    stat, p = wilcox_exact(aa, bb)
                else:
                    r = stats.wilcoxon(aa, bb, alternative="two-sided", method="approx")
                    stat, p = float(r.statistic), float(r.pvalue)
            else:
                r = stats.ttest_rel(aa, bb)
                stat, p = float(r.statistic), float(r.pvalue)
            st = star_of(p)
            rows_out.append({
                "变量": v, "配对": "{} vs {}".format(cols[i], cols[j]),
                "n": int(m.sum()),
                "均值1": round(float(aa.mean()), 4),
                "均值2": round(float(bb.mean()), 4),
                "均值差": round(float((aa - bb).mean()), 4),
                "统计量": round(float(stat), 4),
                "P": p, "P(显示)": fmt_p(p), "显著性": st or "ns",
            })
            tests.append({"i": i, "j": j, "star": st})
        nLvl = sum(1 for t in tests if t["star"])

        ymin = min(dv[c].min() for c in cols)
        ymax = max(dv[c].max() for c in cols)
        if LOG:
            ax.set_yscale("log")
            dec = np.log10(ymax) - np.log10(ymin)
            ylo = 10 ** (np.log10(ymin) - 0.05 * dec)
            yhi = 10 ** (np.log10(ymax) + (0.22 + 0.090 * nLvl) * dec)
        else:
            if ymin >= 0:
                # 数据贴着 0 时给一点下余量，否则点会被 x 轴切掉一半
                pad = 0.035 * (ymax - ymin) if ymin < 0.02 * (ymax - ymin) else 0.0
                ylo = -pad if pad else 0.0
            else:
                ylo = ymin - 0.06 * (ymax - ymin)
            yhi = ymax + (0.205 + 0.075 * nLvl) * (ymax - ylo)
        ax.set_ylim(ylo, yhi)
        ax.set_xlim(-0.55, len(cols) - 0.45)

        # 连线：同一行跨列
        for _, r in dv.iterrows():
            ys = [r[c] for c in cols]
            if all(pd.notna(y) for y in ys):
                ax.plot(xs, ys, color="#4D4D4D", lw=0.8, zorder=1,
                        solid_capstyle="round")
        # 点：按颜色分组
        for g in groups:
            sub = dv[dv[grp_col] == g]
            for k, c in enumerate(cols):
                ax.scatter(np.full(len(sub), xs[k]), sub[c], s=34,
                           color=gcolor[g], edgecolors="none", zorder=3,
                           label=g if (k == 0) else None)

        # 显著性括号：从顶部 0.95 往下排，窄跨度在下、宽跨度在上
        tr = ax.get_xaxis_transform()
        for idx, t in enumerate([q for q in tests if q["star"]]):
            y = 0.95 - 0.079 * (nLvl - 1 - idx)
            ax.plot([xs[t["i"]], xs[t["i"]], xs[t["j"]], xs[t["j"]]],
                    [y - 0.017, y, y, y - 0.017],
                    transform=tr, color="#333333", lw=0.9,
                    solid_capstyle="butt", clip_on=False, zorder=4)
            ax.text((xs[t["i"]] + xs[t["j"]]) / 2, y + 0.009, t["star"],
                    transform=tr, ha="center", va="bottom", fontsize=8,
                    color="#1A1A1A", fontweight="bold")

        ax.set_xticks(xs)
        ax.set_xticklabels(cols, fontsize=8.5, fontweight="bold")
        ax.set_title(v, fontsize=12, fontweight="bold", pad=16)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_linewidth(0.9)
            ax.spines[side].set_color("#4D4D4D")
        ax.tick_params(direction="out", length=3, width=0.9, colors="#1A1A1A",
                       labelsize=8.5)
        for lb in ax.get_yticklabels():
            lb.set_fontweight("bold")
        if LOG:
            ax.yaxis.set_minor_locator(matplotlib.ticker.NullLocator())
            cand = [10.0 ** k for k in range(-4, 7)]
            ax.set_yticks([t for t in cand if ylo <= t <= max(ymax * 1.6, ylo * 10)])
            ax.set_yticklabels([("%g" % t) for t in ax.get_yticks()])
        if pi == 0 and YLABEL:
            ax.set_ylabel(YLABEL + (" (log10)" if LOG else ""),
                          fontsize=9.5, fontweight="bold", labelpad=4)

    handles = [Line2D([], [], marker="o", ls="none", markersize=5.5,
                      markerfacecolor=gcolor[g], markeredgecolor="none", label=g)
               for g in groups]
    axes[-1].legend(handles=handles, loc="center left", bbox_to_anchor=(1.03, 0.55),
                    frameon=False, fontsize=8.5, handletextpad=0.4, borderaxespad=0)

    fig.subplots_adjust(left=0.115, right=0.86, top=0.86, bottom=0.12, wspace=0.42)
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

    # 另一种检验的对照值（不改图，只看数）
    alt = []
    for v in vars_:
        dv = raw[raw[var_col] == v]
        for (i, j) in pairs:
            aa = dv[cols[i]].values
            bb = dv[cols[j]].values
            m = ~(pd.isna(aa) | pd.isna(bb))
            aa, bb = aa[m].astype(float), bb[m].astype(float)
            if len(aa) < 3:
                continue
            if TEST == "wilcox":
                rp = stats.ttest_rel(aa, bb).pvalue
                meth = "配对 t"
            else:
                _, rp = wilcox_exact(aa, bb)
                meth = "配对秩和（含结精确）"
            alt.append({"变量": v, "配对": "{} vs {}".format(cols[i], cols[j]),
                        "n": int(m.sum()), "对照方法": meth,
                        "P": float(rp), "显著性": star_of(float(rp)) or "ns"})

    res = pd.DataFrame(rows_out)
    with pd.ExcelWriter(OUT_DIR / "配对检验结果.xlsx") as w:
        res.to_excel(w, sheet_name="两两配对检验", index=False)
        pd.DataFrame(alt).to_excel(w, sheet_name="另一种检验对照", index=False)
        info = []
        for v in vars_:
            dv = raw[raw[var_col] == v]
            for c in cols:
                s = dv[c].dropna()
                info.append({"变量": v, "列": c, "n": len(s),
                             "均值": round(s.mean(), 4),
                             "中位数": round(s.median(), 4),
                             "SD": round(s.std(ddof=1), 4),
                             "最小": round(s.min(), 4),
                             "最大": round(s.max(), 4)})
        pd.DataFrame(info).to_excel(w, sheet_name="各列描述", index=False)
        pd.DataFrame({
            "指标": ["检验方法", "变量", "列（配对组）", "配对方式", "缺失处理",
                     "星号", "纵轴", "色组"],
            "值": ["配对秩和（Wilcoxon 符号秩，精确）" if TEST == "wilcox" else "配对 t",
                   "、".join(vars_), "、".join(cols),
                   "同一行内两两配对（ACSF-Puerarin、ACSF-Wash、Puerarin-Wash）",
                   "任一侧为 NA 时该对不参与该次检验",
                   "***P<0.001, **P<0.01, *P<0.05，不显著不标",
                   "线性（默认）与 log10（_对数纵轴 版）"
                   if LOG else "线性", "、".join(groups)],
        }).to_excel(w, sheet_name="检验信息", index=False)

    print("变量：{}；列：{}；色组：{}".format(vars_, cols, groups))
    for v in vars_:
        dv = raw[raw[var_col] == v]
        print("  {}：{} 行，各列非空 {}".format(
            v, len(dv), {c: int(dv[c].notna().sum()) for c in cols}))
    print(res[["变量", "配对", "n", "均值差", "P", "P(显示)", "显著性"]].to_string(index=False))


if __name__ == "__main__":
    main()
