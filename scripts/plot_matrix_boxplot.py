# -*- coding: utf-8 -*-
"""矩阵差异箱线图（分面矩阵 + 组间差异标注）

复现平台卡片「矩阵差异箱线图」：
  行分面 = 第 1 列纵向分组（RMSE / MAE / R2 / KGE）
  列分面 = 第 2 列横向分组（Rice / Wheat / Maize）
  颜色分组 = 第 3 列起每一列的列名（模型 RF / XGB / SVM / MLR / ANN / BTCH）
  每个小图内按颜色分组画箱线，并标注组间 T 检验结果

两种标注方式（同一份检验结果，两个输出）
  brackets 卡片原样：两两连线 + 星号（6 组 = 每图 15 条，密集）
  cld      紧凑字母标识：共享字母即 p>=0.05，投稿常用

统计口径
  箱体 Q1–Q3，中位线，须线 1.5×IQR，离群点不画，空心点 = 均值
  两两比较 Student t 检验（equal_var=True，与卡片「T检验」一致）
  星号 *** p<0.001, ** p<0.01, * p<0.05, ns p>=0.05 —— 均为未校正 P
  结果表另给 BH-FDR 校正 q（本图 175 次比较，正文引用需说明口径）

输出：output/矩阵差异箱线图/
  矩阵差异箱线图.{png,pdf,svg,tif}            卡片原样（括号 + 星号）
  矩阵差异箱线图_字母标识.{png,pdf,svg,tif}    同一检验的紧凑字母版
  矩阵箱线图结果.xlsx（描述统计 / 两两检验 / 字母标识）
"""

from __future__ import annotations

from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

DATA_FILE = Path(__file__).resolve().parents[1] / "data/group_compare/矩阵差异箱线图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/矩阵差异箱线图")

BOX_W = 0.62
FS = 8
SHOW_NS = True          # 括号版是否画 ns 比较
PALETTE = ["#C0392B", "#6A3D9A", "#2E5F8A", "#E377C2", "#2CA089", "#E08A2E", "#7F7F7F"]

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})


def stars(p: float) -> str:
    if not np.isfinite(p):
        return "ns"
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def bh_fdr(p: np.ndarray) -> np.ndarray:
    p = np.asarray(p, float)
    q = np.full_like(p, np.nan)
    ok = np.isfinite(p)
    pv, order, m = p[ok], np.argsort(p[ok]), int(ok.sum())
    ranked = pv[order] * m / np.arange(1, m + 1)
    ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty(m)
    out[order] = np.clip(ranked, 0, 1)
    q[ok] = out
    return q


def whisker_bounds(v: np.ndarray) -> tuple[float, float]:
    q1, q3 = np.percentile(v, [25, 75])
    iqr = q3 - q1
    return float(v[v >= q1 - 1.5 * iqr].min()), float(v[v <= q3 + 1.5 * iqr].max())


def letters_from_tests(groups: list[str], pmat: dict[tuple[str, str], float]) -> dict[str, str]:
    """由两两检验 P 矩阵生成紧凑字母标识（穷举极大团 + 贪心覆盖，组数 ≤7 足够）。"""
    def same(a: str, b: str) -> bool:
        if a == b:
            return True
        p = pmat.get((a, b), pmat.get((b, a), 0.0))
        return bool(np.isfinite(p) and p >= 0.05)

    cliques = []
    for mask in range(1, 1 << len(groups)):
        sub = [g for i, g in enumerate(groups) if mask >> i & 1]
        if all(same(a, b) for a, b in combinations(sub, 2)):
            cliques.append(sub)
    cliques.sort(key=len, reverse=True)

    chosen, uncovered = [], set(groups)
    while uncovered:
        cand = [cl for cl in cliques if uncovered & set(cl)]
        if not cand:
            break
        best = max(cand, key=lambda cl: (len(uncovered & set(cl)), len(cl)))
        chosen.append(best)
        uncovered -= set(best)

    labels = "abcdefghij"
    out = {g: "" for g in groups}
    for i, cl in enumerate(chosen):
        for g in cl:
            out[g] += labels[i]
    return {g: "".join(sorted(v)) for g, v in out.items()}


def build_panels(df, row_col, col_col, models):
    panel, desc, tests = {}, [], []
    for r in list(dict.fromkeys(df[row_col])):
        for c in list(dict.fromkeys(df[col_col])):
            sub = df[(df[row_col] == r) & (df[col_col] == c)]
            data = {}
            for m in models:
                v = sub[m].dropna().to_numpy(float)
                if len(v) >= 3:
                    data[m] = v
                    desc.append({"行分面": r, "列分面": c, "分组": m, "n": len(v),
                                 "mean": round(float(v.mean()), 3),
                                 "sd": round(float(v.std(ddof=1)), 3),
                                 "median": round(float(np.median(v)), 3),
                                 "q1": round(float(np.percentile(v, 25)), 3),
                                 "q3": round(float(np.percentile(v, 75)), 3),
                                 "min": round(float(v.min()), 3),
                                 "max": round(float(v.max()), 3)})
            tt, pmat = [], {}
            for a, b in combinations(list(data), 2):
                t, p = stats.ttest_ind(data[a], data[b], equal_var=True)
                sp = np.sqrt(((len(data[a]) - 1) * data[a].var(ddof=1) +
                              (len(data[b]) - 1) * data[b].var(ddof=1)) /
                             (len(data[a]) + len(data[b]) - 2))
                d = (data[b].mean() - data[a].mean()) / sp if sp > 0 else np.nan
                pmat[(a, b)] = float(p)
                tt.append({"行分面": r, "列分面": c, "group1": a, "group2": b,
                           "n1": len(data[a]), "n2": len(data[b]),
                           "mean1": round(float(data[a].mean()), 3),
                           "mean2": round(float(data[b].mean()), 3),
                           "t": round(float(t), 4), "p": float(p),
                           "cohens_d": round(float(d), 3), "significance": stars(p)})
            tests.extend(tt)
            panel[(r, c)] = {"data": data, "tests": tt, "pmat": pmat,
                             "letters": letters_from_tests(list(data), pmat)}
    return panel, pd.DataFrame(desc), pd.DataFrame(tests)


def draw(rows, cols, models, panel, mode: str, stem: Path, steps_scale: float) -> None:
    color_of = {m: PALETTE[i % len(PALETTE)] for i, m in enumerate(models)}
    limits, steps, starts = {}, {}, {}
    for r in rows:
        vals = []
        for c in cols:
            for v in panel[(r, c)]["data"].values():
                vals += list(whisker_bounds(v))
        ylo, yhi = min(vals), max(vals)
        span = yhi - ylo if yhi > ylo else 1.0
        if mode == "brackets":
            n_max = max(len(panel[(r, c)]["tests"]) for c in cols)
            step = span * steps_scale
            starts[r], steps[r] = yhi + span * 0.05, step
            limits[r] = (ylo - span * 0.06, starts[r] + step * (n_max + 0.3))
        else:
            starts[r] = yhi + span * 0.065          # 字母统一基线
            limits[r] = (ylo - span * 0.06, yhi + span * 0.17)

    nr, nc = len(rows), len(cols)
    fig, axes = plt.subplots(nr, nc, figsize=(2.5 * nc + 1.4, 2.25 * nr + 1.2),
                             facecolor="white", squeeze=False)
    for i, r in enumerate(rows):
        for j, c in enumerate(cols):
            ax = axes[i][j]
            p = panel[(r, c)]
            data = p["data"]
            for k, m in enumerate(models):
                if m not in data:
                    continue
                v = data[m]
                bp = ax.boxplot(
                    v, positions=[k], widths=BOX_W, patch_artist=True,
                    showfliers=False, manage_ticks=False, zorder=3,
                    medianprops=dict(color="#1A1A1A", lw=1.0),
                    whiskerprops=dict(color="#4A4A4A", lw=0.7),
                    capprops=dict(color="#4A4A4A", lw=0.7),
                    boxprops=dict(edgecolor="#3A3A3A", lw=0.7, facecolor=color_of[m]),
                )
                bp["boxes"][0].set_facecolor(color_of[m])
                ax.plot([k], [v.mean()], marker="o", ms=2.6, mfc="white", mec="#1A1A1A",
                        mew=0.6, zorder=5)

            if mode == "brackets":
                for q, tt in enumerate(p["tests"]):
                    if not SHOW_NS and tt["p"] >= 0.05:
                        continue
                    x1, x2 = models.index(tt["group1"]), models.index(tt["group2"])
                    h = starts[r] + q * steps[r]
                    ax.plot([x1, x1, x2, x2],
                            [h, h + steps[r] * 0.18, h + steps[r] * 0.18, h],
                            color="#4A4A4A", lw=0.5, zorder=4, clip_on=False)
                    ax.text((x1 + x2) / 2, h + steps[r] * 0.22, tt["significance"],
                            ha="center", va="bottom", fontsize=FS - 4.0,
                            color="#B3121F" if tt["p"] < 0.05 else "#6E6E6E", zorder=6,
                            fontweight="bold" if tt["p"] < 0.05 else "normal")
            else:
                for k, m in enumerate(models):
                    if m not in data:
                        continue
                    ax.text(k, starts[r], p["letters"][m], ha="center", va="bottom",
                            fontsize=FS - 1.5, fontweight="bold", color="#1A1A1A",
                            zorder=6)

            ax.set_xlim(-0.65, len(models) - 0.35)
            ax.set_ylim(*limits[r])
            ax.set_xticks(range(len(models)))
            if i == nr - 1:
                ax.set_xticklabels(models, fontsize=FS - 1.5, rotation=45, ha="right",
                                   rotation_mode="anchor")
                ax.set_xlabel(c, fontsize=FS + 0.5, fontweight="bold", labelpad=3)
            else:
                ax.set_xticklabels([])
            if j == 0:
                ax.set_ylabel(r, fontsize=FS - 0.5, labelpad=4)
                ax.tick_params(axis="y", labelsize=FS - 2, length=2, width=0.6,
                               color="#3A3A3A")
            else:
                ax.tick_params(axis="y", labelleft=False, left=False)
            ax.tick_params(axis="x", length=0)
            ax.grid(True, axis="y", color="#EDEDED", lw=0.6, zorder=0)
            ax.set_axisbelow(True)
            for sp in ax.spines.values():
                sp.set_linewidth(0.7)
                sp.set_color("#9A9A9A")

    handles = [Patch(facecolor=color_of[m], edgecolor="#3A3A3A", lw=0.6, label=m)
               for m in models]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 0.975),
               ncol=len(models), frameon=False, fontsize=FS - 0.5, handlelength=1.0,
               handleheight=0.8, columnspacing=1.2, handletextpad=0.45)
    fig.subplots_adjust(left=0.075, right=0.985, top=0.935, bottom=0.125,
                        wspace=0.10, hspace=0.13)
    note = ("Boxes: Q1\u2013Q3 with median line; whiskers 1.5\u00d7IQR; open dot = mean; "
            "outliers not drawn.")
    if mode == "brackets":
        n_all = sum(len(panel[(r, c)]["tests"]) for r in rows for c in cols)
        note2 = ("Brackets: pairwise Student t-test, unadjusted P (* p<0.05, ** p<0.01, "
                 f"*** p<0.001; ns p\u22650.05); all {n_all} comparisons shown; "
                 "BH-adjusted q in the result table.")
    else:
        note2 = ("Letters: compact letter display from the same pairwise t-tests; "
                 "groups sharing a letter do not differ at p<0.05 (unadjusted); "
                 "BH-adjusted q in the result table.")
    fig.text(0.012, 0.068, note, fontsize=6.6, color="#404040", ha="left")
    fig.text(0.012, 0.035, note2, fontsize=6.6, color="#404040", ha="left")

    fig.savefig(stem.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(stem.with_suffix(".pdf"), facecolor="white")
    fig.savefig(stem.with_suffix(".svg"), facecolor="white")
    plt.close(fig)
    from PIL import Image
    with Image.open(stem.with_suffix(".png")) as im:
        rgb = im.convert("RGB")
        rgb.save(stem.with_suffix(".png"), dpi=(300, 300))
        rgb.save(stem.with_suffix(".tif"), dpi=(300, 300), compression="tiff_lzw")


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    row_col, col_col = df.columns[0], df.columns[1]
    models = [c for c in df.columns[2:] if df[c].notna().any()]
    for c in (row_col, col_col):
        df[c] = df[c].astype(str).str.strip()
    for m in models:
        df[m] = pd.to_numeric(df[m], errors="coerce")
    rows, cols = list(dict.fromkeys(df[row_col])), list(dict.fromkeys(df[col_col]))
    print(f"行分面 {rows}；列分面 {cols}；颜色分组 {models}（{len(models)} 个）")

    panel, desc, test = build_panels(df, row_col, col_col, models)
    test["q_bh"] = np.round(bh_fdr(test["p"].to_numpy()), 6)
    test["significance_q"] = test["q_bh"].map(stars)
    print(f"两两比较 {len(test)} 次；未校正 p<0.05 {int((test['p'] < 0.05).sum())} 次；"
          f"BH-FDR q<0.05 {int((test['q_bh'] < 0.05).sum())} 次")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    draw(rows, cols, models, panel, "brackets", OUT_DIR / "矩阵差异箱线图", 0.040)
    draw(rows, cols, models, panel, "cld", OUT_DIR / "矩阵差异箱线图_字母标识", 0.040)

    with pd.ExcelWriter(OUT_DIR / "矩阵箱线图结果.xlsx", engine="openpyxl") as w:
        desc.to_excel(w, sheet_name="描述统计", index=False)
        test.to_excel(w, sheet_name="两两检验", index=False)
        pd.DataFrame([{"行分面": r, "列分面": c,
                       "字母标识": "; ".join(
                           f"{m}={panel[(r, c)]['letters'][m]}"
                           for m in panel[(r, c)]["data"])}
                      for r in rows for c in cols]).to_excel(
            w, sheet_name="字母标识", index=False)
    test.to_csv(OUT_DIR / "两两检验.csv", index=False, encoding="utf-8-sig")
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
