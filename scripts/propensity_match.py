# -*- coding: utf-8 -*-
"""倾向性评分匹配（Propensity score matching）

复现平台卡片：首列样本名、第二列二分类处理（1/0）、其余列为协变量。
计算 PS 后做匹配，输出「匹配前后协变量平衡表 + love plot（绝对标准化差异图）」。

默认：广义线性模型（logit GLM） + 最邻近匹配。
可选距离模型：logistic回归 / 广义线性模型 / lasso / ridge / randomforest。
可选匹配：最邻近 / 精确 / 全局最优（Hungarian，最小总距离）。

输出：output/倾向性匹配/倾向性匹配.{png,pdf,svg,tif,xlsx,csv}
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from scipy.optimize import linear_sum_assignment
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

DATA_FILE = Path(__file__).resolve().parents[1] / "data/prediction_model/倾向性匹配.xlsx"
OUT_DIR = Path(r"D:/kunai/output/倾向性匹配")

METHOD = "glm"        # logistic / glm / lasso / ridge / randomforest
MATCH = "nearest"     # nearest / exact / optimal

TABLE_VARS = ["black", "age", "educ", "nodegree", "re74", "re75", "hispan", "married", "re78"]
PS_VARS = ["age", "educ", "black", "hispan", "married", "nodegree", "re74", "re75"]

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def load():
    df = pd.read_excel(DATA_FILE)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns={df.columns[0]: "name", df.columns[1]: "treat"})
    ns = df.columns[2]
    df = df.rename(columns={ns: "age"})
    df["black"] = (df["race"].astype(str).str.lower() == "black").astype(int)
    df["hispan"] = (df["race"].astype(str).str.lower() == "hispan").astype(int)
    for c in TABLE_VARS:
        if c not in df.columns:
            df[c] = 0.0
    return df


def fit_ps(df):
    X = df[PS_VARS].to_numpy(float)
    y = df["treat"].to_numpy(int)
    Xs = StandardScaler().fit_transform(X)
    if METHOD == "logistic":
        ps = LogisticRegression(C=1e6, max_iter=5000).fit(Xs, y).predict_proba(Xs)[:, 1]
    elif METHOD == "lasso":
        ps = LogisticRegression(penalty="l1", C=0.5, solver="liblinear", max_iter=5000).fit(Xs, y).predict_proba(Xs)[:, 1]
    elif METHOD == "ridge":
        ps = LogisticRegression(penalty="l2", C=0.2, max_iter=5000).fit(Xs, y).predict_proba(Xs)[:, 1]
    elif METHOD == "randomforest":
        ps = RandomForestClassifier(n_estimators=300, max_depth=6, min_samples_leaf=4,
                                    random_state=0, n_jobs=-1).fit(X, y).predict_proba(X)[:, 1]
    else:  # glm (logit), 与 statsmodels GLM Binomial 一致
        ps = sm.GLM(y, sm.add_constant(Xs), family=sm.families.Binomial()).fit().predict(sm.add_constant(Xs))
    return np.clip(np.asarray(ps, float), 1e-8, 1 - 1e-8)


def do_match(df, ps):
    treated = np.where(df["treat"].to_numpy() == 1)[0]
    controls = np.where(df["treat"].to_numpy() == 0)[0]
    pairs = []
    if MATCH == "exact":
        keys = ["age", "educ", "black", "hispan", "married", "nodegree"]
        avail = list(controls)
        for t in treated:
            cand = [c for c in avail if np.all(df.loc[t, keys].to_numpy() == df.loc[c, keys].to_numpy())]
            if not cand:
                continue
            c = min(cand, key=lambda z: abs(ps[t] - ps[z]))
            pairs.append((t, c)); avail.remove(c)
    elif MATCH == "optimal":
        cost = np.abs(ps[treated][:, None] - ps[controls][None, :])
        ri, ci = linear_sum_assignment(cost)
        pairs = [(int(treated[i]), int(controls[j])) for i, j in zip(ri, ci)]
    else:
        avail = set(controls)
        for t in sorted(treated, key=lambda z: -ps[z]):
            if not avail:
                break
            c = min(avail, key=lambda z: abs(ps[t] - ps[z]))
            pairs.append((t, c)); avail.remove(c)
    return pairs


def smd(a, b):
    sa, sb = np.std(a, ddof=1), np.std(b, ddof=1)
    den = np.sqrt((sa ** 2 + sb ** 2) / 2)
    return abs(np.mean(a) - np.mean(b)) / den if den > 0 else 0.0


def summarize(df, idx_t, idx_c, var):
    a = pd.to_numeric(df.loc[idx_t, var], errors="coerce").dropna().to_numpy(float)
    b = pd.to_numeric(df.loc[idx_c, var], errors="coerce").dropna().to_numpy(float)
    p = stats.ttest_ind(a, b, equal_var=False).pvalue if len(a) > 1 and len(b) > 1 else np.nan
    return {"nt": len(a), "nc": len(b),
            "mean_t": a.mean(), "sd_t": a.std(ddof=1),
            "mean_c": b.mean(), "sd_c": b.std(ddof=1),
            "med_t": np.median(a), "min_t": a.min(), "max_t": a.max(),
            "med_c": np.median(b), "min_c": b.min(), "max_c": b.max(),
            "smd": smd(a, b), "p": p}


def fmt3(v):
    if not np.isfinite(v):
        return "NA"
    if v == 0:
        return "0.00"
    dec = max(0, 2 - int(np.floor(np.log10(abs(v)))))
    return f"{v:.{dec}f}"


def main():
    df = load()
    n_t = int((df.treat == 1).sum()); n_c = int((df.treat == 0).sum())
    ps = fit_ps(df)
    pairs = do_match(df, ps)
    idx_t = np.array([p[0] for p in pairs]); idx_c = np.array([p[1] for p in pairs])
    print(f"数据 {len(df)} 行（处理 {n_t} / 对照 {n_c}）；模型 {METHOD}；匹配 {MATCH}；匹配成功 {len(pairs)} 对")

    rows = []
    for var in TABLE_VARS:
        before = summarize(df, np.where(df.treat == 1)[0], np.where(df.treat == 0)[0], var)
        after = summarize(df, idx_t, idx_c, var)
        rows.append({"var": var, "before": before, "after": after})

    # 平衡表 xlsx/csv
    flat = []
    for r in rows:
        flat.append({
            "Variable": r["var"],
            "Before_Treated_N": r["before"]["nt"], "Before_Control_N": r["before"]["nc"],
            "Before_Treated_MeanSD": f"{fmt3(r['before']['mean_t'])} ({fmt3(r['before']['sd_t'])})",
            "Before_Control_MeanSD": f"{fmt3(r['before']['mean_c'])} ({fmt3(r['before']['sd_c'])})",
            "Before_p": r["before"]["p"], "Before_ASMD": r["before"]["smd"],
            "After_Treated_N": r["after"]["nt"], "After_Control_N": r["after"]["nc"],
            "After_Treated_MeanSD": f"{fmt3(r['after']['mean_t'])} ({fmt3(r['after']['sd_t'])})",
            "After_Control_MeanSD": f"{fmt3(r['after']['mean_c'])} ({fmt3(r['after']['sd_c'])})",
            "After_p": r["after"]["p"], "After_ASMD": r["after"]["smd"],
        })
    out = pd.DataFrame(flat)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT_DIR / "倾向性匹配_平衡表.csv", index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(OUT_DIR / "倾向性匹配_平衡表.xlsx", engine="openpyxl") as w:
        out.to_excel(w, sheet_name="平衡表", index=False)
        pd.DataFrame({"name": df.name, "treat": df.treat, "ps": ps}).to_excel(
            w, sheet_name="倾向性评分", index=False)

    # 图：左 love plot，右三线表
    fig = plt.figure(figsize=(12.6, 6.4), facecolor="white")
    gs = fig.add_gridspec(1, 2, width_ratios=[1.0, 1.25], wspace=0.34,
                          left=0.07, right=0.98, bottom=0.11, top=0.95)
    ax = fig.add_subplot(gs[0, 0])
    ys = np.arange(len(rows))
    ax.axvline(0, color="#888888", linewidth=0.7)
    for k in np.arange(0, 2.51, 0.5):
        ax.axvline(k, color="#E3E3E3", linewidth=0.7, linestyle="--", zorder=0)
    for i, r in enumerate(rows):
        ax.plot(r["before"]["smd"], i, "o", color="black", markersize=4.5, zorder=3)
        ax.plot(r["after"]["smd"], i, "o", markerfacecolor="white",
                markeredgecolor="black", markersize=4.5, zorder=3)
    ax.set_yticks(ys)
    ax.set_yticklabels([r["var"] for r in rows], fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("Absolute Standardized Mean Difference", fontsize=9)
    ax.set_xlim(-0.03, max(2.5, max(max(r["before"]["smd"], r["after"]["smd"]) for r in rows) * 1.08))
    ax.tick_params(axis="x", labelsize=8)
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_linewidth(0.9); sp.set_color("#333333")
    ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)

    # 右侧表（手绘三线表）
    at = fig.add_subplot(gs[0, 1]); at.axis("off")
    at.set_xlim(0, 1); at.set_ylim(0, 1)
    xs = [0.02, 0.03, 0.38, 0.60, 0.85]
    at.text(xs[0], 0.97, "", fontsize=1)
    at.text(0.5, 0.99, "", fontsize=1)
    y_top, y_bot = 0.95, 0.06
    y_head = 0.90
    at.plot([0.02, 0.98], [y_top, y_top], color="black", lw=1.2)
    at.plot([0.02, 0.98], [y_head, y_head], color="black", lw=0.6)
    at.plot([0.02, 0.98], [y_bot, y_bot], color="black", lw=1.2)
    for x, txt in [(0.04, "Variable"), (0.42, f"Before (n={n_t}/{n_c})"),
                   (0.68, f"After (n={len(pairs)}/{len(pairs)})"), (0.92, "P value")]:
        at.text(x, (y_top + y_head) / 2, txt, ha="left" if x < 0.1 else "center",
                va="center", fontsize=8, fontweight="bold")
    y = y_head - 0.028
    step = (y_head - y_bot - 0.02) / (len(rows) * 3)
    for r in rows:
        at.text(0.04, y, r["var"], fontsize=7.5, va="center", fontweight="bold")
        y -= step
        for lbl, key in [("Mean (SD)", "mean"), ("Median [Min, Max]", "med")]:
            if key == "mean":
                b = f"{fmt3(r['before']['mean_t'])} ({fmt3(r['before']['sd_t'])})"
                a = f"{fmt3(r['after']['mean_t'])} ({fmt3(r['after']['sd_t'])})"
            else:
                b = f"{fmt3(r['before']['med_t'])} [{fmt3(r['before']['min_t'])}, {fmt3(r['before']['max_t'])}]"
                a = f"{fmt3(r['after']['med_t'])} [{fmt3(r['after']['min_t'])}, {fmt3(r['after']['max_t'])}]"
            at.text(0.04, y, "  " + lbl, fontsize=7.2, va="center", color="#555555")
            at.text(0.42, y, b, fontsize=7.2, va="center", ha="center")
            at.text(0.68, y, a, fontsize=7.2, va="center", ha="center")
            y -= step
        pv = r["after"]["p"]
        at.text(0.92, y + step, f"{pv:.3f}" if np.isfinite(pv) else "NA",
                fontsize=7.2, va="center", ha="center")
        y -= step * 0.3

    stem = "倾向性匹配"
    png = OUT_DIR / f"{stem}.png"
    fig.savefig(png, dpi=300, facecolor="white")
    fig.savefig(OUT_DIR / f"{stem}.pdf", facecolor="white")
    fig.savefig(OUT_DIR / f"{stem}.svg", facecolor="white")
    plt.close(fig)
    from PIL import Image
    with Image.open(png) as im:
        rgb = im.convert("RGB")
        rgb.save(png, dpi=(300, 300))
        rgb.save(OUT_DIR / f"{stem}.tif", dpi=(300, 300), compression="tiff_lzw")

    print(out[["Variable", "Before_ASMD", "After_ASMD", "Before_p", "After_p"]].to_string(index=False))
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
