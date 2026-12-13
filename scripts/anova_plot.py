# -*- coding: utf-8 -*-
"""单因素 ANOVA 三视图：柱状图 / 箱线图 / 小提琴图。

数据：宽表，每列一组（A-F），等长。
统计：
- 经典 one-way ANOVA（与平台 F=5.942, p=5.737e-05 对齐）
- Welch ANOVA + Games-Howell 事后（方差齐性不成立时更稳妥，本项目主用）
- Kruskal-Wallis（非参稳健性）
字母标记采用 compact letter display，基于事后检验的 p 矩阵。

输出：三张图各 PNG(300dpi,RGB)/PDF/SVG/TIFF + ANOVA 与事后检验结果表
"""

from __future__ import annotations

from itertools import combinations
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

DATA_XLSX = Path(__file__).resolve().parents[1] / "data/group_compare/单因素anova.xlsx"
OUT_DIR = Path("D:/kunai/output/单因素ANOVA")

# 柱状图配色 / 箱线与小提琴配色（分别对齐平台三个标签页）
COL_BAR = ["#5B9BD5", "#B5D334", "#F0A030", "#4DBDBD", "#4A5AC8", "#4DA673"]
COL_BOX = ["#C89B7B", "#9B3FBF", "#6A5ACD", "#F5C6CB", "#7FB3B3", "#E8501F"]


# ------------------------------------------------------------------ 统计
def welch_anova(groups):
    k = len(groups)
    n = np.array([len(g) for g in groups], float)
    m = np.array([g.mean() for g in groups])
    v = np.array([g.var(ddof=1) for g in groups])
    w = n / v
    sw = w.sum()
    mw = (w * m).sum() / sw
    A = (w * (m - mw) ** 2).sum() / (k - 1)
    lam = (3 * ((1 - w / sw) ** 2 / (n - 1)).sum()) / (k ** 2 - 1)
    F = A / (1 + 2 * (k - 2) * lam / 3)
    df2 = (k ** 2 - 1) / (3 * lam)
    return F, df2, stats.f.sf(F, k - 1, df2)


def games_howell(groups, names):
    rows = []
    for i, j in combinations(range(len(groups)), 2):
        a, b = groups[i], groups[j]
        ni, nj = len(a), len(b)
        vi, vj = a.var(ddof=1), b.var(ddof=1)
        d = a.mean() - b.mean()
        se = np.sqrt(vi / ni + vj / nj)
        df = (vi / ni + vj / nj) ** 2 / ((vi / ni) ** 2 / (ni - 1) + (vj / nj) ** 2 / (nj - 1))
        q = abs(d) / se * np.sqrt(2)
        p = stats.studentized_range.sf(q, len(groups), df)
        rows.append({"g1": names[i], "g2": names[j], "diff": d, "se": se,
                     "df": df, "q": q, "p": p})
    return pd.DataFrame(rows)


def tukey_hsd(groups, names):
    k = len(groups)
    n = np.array([len(g) for g in groups], float)
    m = np.array([g.mean() for g in groups])
    sse = sum(((g - g.mean()) ** 2).sum() for g in groups)
    dfe = n.sum() - k
    mse = sse / dfe
    rows = []
    for i, j in combinations(range(k), 2):
        se = np.sqrt(mse / 2 * (1 / n[i] + 1 / n[j]))
        q = abs(m[i] - m[j]) / se
        p = stats.studentized_range.sf(q, k, dfe)
        rows.append({"g1": names[i], "g2": names[j], "diff": m[i] - m[j],
                     "q": q, "p": p})
    return pd.DataFrame(rows)


def cld(pmat: pd.DataFrame, labels: list[str], means: np.ndarray, alpha=0.05) -> dict:
    """compact letter display：把「互不显著」的最大团各赋一个字母。"""
    n = len(labels)
    arr = pmat.to_numpy()
    nonsig = arr >= alpha
    cliques = []
    for r in range(n, 0, -1):
        for combo in combinations(range(n), r):
            if all(nonsig[i, j] for i, j in combinations(combo, 2)):
                if not any(set(combo) <= set(c) for c in cliques):
                    cliques.append(combo)
    cliques.sort(key=lambda c: -np.mean([means[i] for i in c]))

    cover = {i: set() for i in range(n)}
    for idx, cl in enumerate(cliques):
        for i in cl:
            cover[i].add(idx)
    # 未覆盖的组单独成团
    for i in range(n):
        if not cover[i]:
            cliques.append((i,))
            cover[i].add(len(cliques) - 1)

    letters = "abcdefghij"
    out = {labels[i]: "".join(letters[x] for x in sorted(cover[i])) for i in range(n)}
    return out, cliques


# ------------------------------------------------------------------ 绘图
def _style():
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 9,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
        "axes.linewidth": 1.0,
    })


def _decorate(ax, names, letters, stats_txt, ymax):
    ax.set_xticks(range(len(names)))
    ax.set_xticklabels(names, fontsize=10)
    ax.set_ylabel("Value", fontsize=10.5)
    ax.set_ylim(0, ymax)
    ax.set_xlim(-0.65, len(names) - 0.35)
    ax.tick_params(axis="both", labelsize=9)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.text(0.985, 0.985, stats_txt, transform=ax.transAxes,
            ha="right", va="top", fontsize=7.4, color="#333333", linespacing=1.65)


def draw_bars(groups, names, letters, stats_txt):
    fig, ax = plt.subplots(figsize=(6.2, 4.9))
    fig.subplots_adjust(left=0.115, right=0.975, top=0.965, bottom=0.115)
    rng = np.random.default_rng(7)
    means = [g.mean() for g in groups]
    sds = [g.std(ddof=1) for g in groups]

    ax.bar(range(len(groups)), means, width=0.66, color=COL_BAR,
           edgecolor="#1A1A1A", linewidth=1.0, zorder=2)
    ax.errorbar(range(len(groups)), means, yerr=sds, fmt="none",
                ecolor="#1A1A1A", elinewidth=1.1, capsize=4.5, capthick=1.1, zorder=3)
    for i, g in enumerate(groups):
        jx = i + rng.uniform(-0.16, 0.16, len(g))
        ax.scatter(jx, g, s=17, facecolor=COL_BAR[i], edgecolor="#1A1A1A",
                   linewidth=0.55, alpha=0.95, zorder=4)

    ymax = max(max(g.max() for g in groups), max(means)) * 1.14
    for i, (m, s) in enumerate(zip(means, sds)):
        ytop = max(m + s, groups[i].max())
        ax.text(i, ytop + ymax * 0.022, letters[names[i]], ha="center", va="bottom",
                fontsize=11, fontweight="bold", color="#1A1A1A", zorder=6)
    ax.set_ylim(0, ymax)
    _decorate(ax, names, letters, stats_txt, ymax)
    return fig


def draw_boxes(groups, names, letters, stats_txt):
    fig, ax = plt.subplots(figsize=(6.2, 4.9))
    fig.subplots_adjust(left=0.115, right=0.975, top=0.965, bottom=0.115)
    rng = np.random.default_rng(7)

    bp = ax.boxplot(groups, positions=range(len(groups)), widths=0.62,
                    patch_artist=True, showfliers=False,
                    medianprops=dict(color="#1A1A1A", linewidth=1.6),
                    boxprops=dict(linewidth=1.0, edgecolor="#1A1A1A"),
                    whiskerprops=dict(color="#1A1A1A", linewidth=1.0),
                    capprops=dict(color="#1A1A1A", linewidth=1.0))
    for patch, c in zip(bp["boxes"], COL_BOX):
        patch.set_facecolor(c)
        patch.set_alpha(0.92)

    for i, g in enumerate(groups):
        jx = i + rng.uniform(-0.15, 0.15, len(g))
        ax.scatter(jx, g, s=15, facecolor="white", edgecolor="#2B2B2B",
                   linewidth=0.7, alpha=0.85, zorder=4)

    upper = [np.percentile(g, 75) + 1.5 * (np.percentile(g, 75) - np.percentile(g, 25))
             for g in groups]
    top = max(min(u, g.max()) for u, g in zip(upper, groups))
    ymax = max(g.max() for g in groups) * 1.16
    for i, g in enumerate(groups):
        y = max(min(upper[i], g.max()), g.max())
        ax.text(i, y + ymax * 0.028, letters[names[i]], ha="center", va="bottom",
                fontsize=11, fontweight="bold", color="#1A1A1A", zorder=6)
    ax.set_ylim(0, ymax)
    _decorate(ax, names, letters, stats_txt, ymax)
    return fig


def draw_violin(groups, names, letters, stats_txt):
    fig, ax = plt.subplots(figsize=(6.2, 4.9))
    fig.subplots_adjust(left=0.115, right=0.975, top=0.965, bottom=0.115)
    rng = np.random.default_rng(7)

    # 手动 KDE：带宽用 Scott 规则，并按带宽（而非全程）自适应延展尾部
    from scipy.stats import gaussian_kde
    tops = []
    for i, g in enumerate(groups):
        kde = gaussian_kde(g, bw_method=0.5)
        bw = float(np.sqrt(kde.covariance[0, 0]))
        lo = max(0.0, g.min() - 2.2 * bw)
        hi = g.max() + 2.2 * bw
        tops.append(hi)
        ys = np.linspace(lo, hi, 300)
        dens = kde(ys)
        dens = dens / dens.max() * 0.40
        ax.fill_betweenx(ys, i - dens, i + dens, facecolor=COL_BOX[i],
                         edgecolor="#1A1A1A", linewidth=1.0, alpha=0.78, zorder=2)

    # 内部窄箱 + 中位数白点
    for i, g in enumerate(groups):
        q1, med, q3 = np.percentile(g, [25, 50, 75])
        ax.plot([i, i], [q1, q3], color="#1A1A1A", linewidth=3.2,
                solid_capstyle="butt", zorder=5)
        ax.plot([i], [med], marker="o", markersize=5.0, markerfacecolor="white",
                markeredgecolor="#1A1A1A", markeredgewidth=1.0, zorder=6)

    for i, g in enumerate(groups):
        jx = i + rng.uniform(-0.13, 0.13, len(g))
        ax.scatter(jx, g, s=14, facecolor="white", edgecolor="#2B2B2B",
                   linewidth=0.65, alpha=0.8, zorder=4)

    ymax = max(tops) * 1.10
    for i, g in enumerate(groups):
        ax.text(i, tops[i] + ymax * 0.012, letters[names[i]], ha="center", va="bottom",
                fontsize=11, fontweight="bold", color="#1A1A1A", zorder=6)
    ax.set_ylim(0, ymax)
    ax.set_xticks(range(len(groups)))
    _decorate(ax, names, letters, stats_txt, ymax)
    return fig


def save(fig, base: Path, stem: str):
    for ext, kw in (("png", {"dpi": 300}), ("pdf", {}), ("svg", {}),
                    ("tiff", {"dpi": 300, "pil_kwargs": {"compression": "tiff_lzw"}})):
        fig.savefig(base / f"{stem}.{ext}", facecolor="white", **kw)
    # 位图压平为 RGB（去 alpha 通道）
    from PIL import Image
    for ext, kw in (("png", {}), ("tiff", {"compression": "tiff_lzw"})):
        fp = base / f"{stem}.{ext}"
        im = Image.open(fp)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im, mask=im.split()[-1])
            im = bg
        elif im.mode != "RGB":
            im = im.convert("RGB")
        im.save(fp, dpi=(300, 300), **kw)


def main():
    _style()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_excel(DATA_XLSX)
    df.columns = [str(c).strip() for c in df.columns]
    names = list(df.columns)
    groups = [df[c].dropna().to_numpy(float) for c in names]
    means = np.array([g.mean() for g in groups])

    F, p = stats.f_oneway(*groups)
    Fw, df2, pw = welch_anova(groups)
    H, pk = stats.kruskal(*groups)
    lev = stats.levene(*groups)
    k = len(groups)
    dfe = sum(len(g) for g in groups) - k

    gh = games_howell(groups, names)
    tk = tukey_hsd(groups, names)

    pmat_gh = pd.DataFrame(1.0, index=names, columns=names)
    for _, r in gh.iterrows():
        pmat_gh.loc[r["g1"], r["g2"]] = pmat_gh.loc[r["g2"], r["g1"]] = r["p"]
    letters, _ = cld(pmat_gh, names, means)

    stats_txt = (f"ANOVA  F({k-1}, {dfe}) = {F:.2f},  p = {p:.2e}\n"
                 f"Welch  F({k-1}, {df2:.0f}) = {Fw:.2f},  p = {pw:.1e}\n"
                 f"Letters: Games-Howell, alpha = 0.05")

    for fn, stem in ((draw_bars, "单因素ANOVA_柱状图"),
                     (draw_boxes, "单因素ANOVA_箱线图"),
                     (draw_violin, "单因素ANOVA_小提琴图")):
        fig = fn(groups, names, letters, stats_txt)
        save(fig, OUT_DIR, stem)
        plt.close(fig)

    # 结果表
    pd.DataFrame({
        "group": names,
        "n": [len(g) for g in groups],
        "mean": means,
        "sd": [g.std(ddof=1) for g in groups],
        "sem": [g.std(ddof=1) / np.sqrt(len(g)) for g in groups],
        "median": [np.median(g) for g in groups],
        "min": [g.min() for g in groups],
        "max": [g.max() for g in groups],
        "letter": [letters[n] for n in names],
    }).to_csv(OUT_DIR / "单因素ANOVA_描述统计.csv", index=False, encoding="utf-8-sig")

    pd.DataFrame([
        {"test": "One-way ANOVA", "stat": F, "df1": k - 1, "df2": dfe, "p": p},
        {"test": "Welch ANOVA", "stat": Fw, "df1": k - 1, "df2": df2, "p": pw},
        {"test": "Kruskal-Wallis", "stat": H, "df1": k - 1, "df2": np.nan, "p": pk},
        {"test": "Levene (homogeneity)", "stat": lev.statistic, "df1": k - 1,
         "df2": lev.df[1] if hasattr(lev, "df") else np.nan, "p": lev.pvalue},
    ]).to_csv(OUT_DIR / "单因素ANOVA_总体检验.csv", index=False, encoding="utf-8-sig")

    gh.merge(tk[["g1", "g2", "p"]].rename(columns={"p": "p_tukey"}), on=["g1", "g2"]) \
        .to_csv(OUT_DIR / "单因素ANOVA_两两比较.csv", index=False, encoding="utf-8-sig")

    print(f"ANOVA F({k-1},{dfe})={F:.4f} p={p:.6g} | Welch F={Fw:.4f} df2={df2:.2f} p={pw:.6g}"
          f" | KW H={H:.4f} p={pk:.6g} | Levene p={lev.pvalue:.4g}")
    print("letters:", letters)
    print("saved ->", OUT_DIR)


if __name__ == "__main__":
    main()
