# -*- coding: utf-8 -*-
"""ROC 曲线（单指标 + 多指标逻辑回归联合）

复现平台卡片「ROC」：
  单指标 ROC   每个标记物一条曲线，标注 AUC 与 DeLong 95%CI、约登切点处敏感度/特异度
  多指标联合   4 个标记物 log10 + z-score 后进逻辑回归，以预测概率作联合 score

统计口径
  AUC 与 95%CI     DeLong 法（kunai_std.stats.diagnostic.roc_delong，非 Hanley 近似）
  切点             约登指数（Sens+Spec-1 最大），2×2 表按「≥ cutoff 判阳性」
  敏感度/特异度/PPV/NPV 均在该切点计算；PPV/NPV 依患病率而变，病例对照设计不可外推
  联合模型         表观 AUC 会偏乐观，另给 5 折 ×10 次重复交叉验证的 out-of-fold AUC
  模型比较         配对 DeLong 检验（联合 vs 单个最优）

输出：output/ROC/
  ROC_单指标曲线.{png,pdf,svg,tif}
  ROC_联合模型曲线.{png,pdf,svg,tif}
  ROC结果.xlsx（单指标 / 联合模型 / 交叉验证 / 样本预测概率）
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, roc_curve
from sklearn.model_selection import RepeatedStratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kunai_std.stats.diagnostic import compare_auc_paired, roc_delong  # noqa: E402

DATA_FILE = Path(__file__).resolve().parents[1] / "data/prediction_model/ROC.xlsx"
OUT_DIR = Path(r"D:/kunai/output/ROC")

POS_LABEL = "B"      # 阳性类（本例 B 组表达量显著更高，按 B 为阳性 AUC 才 > 0.5）
FEATURES = ["gene1", "gene2", "gene3", "gene4"]
COLORS = {"gene1": "#2E5F8A", "gene2": "#C1443F", "gene3": "#2E8B57", "gene4": "#D9A038"}
COMBINED_COLOR = "#1A1A1A"
SEED = 2026
FS = 9

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})


# --------------------------------------------------------------------------- 指标
def op_point(y: np.ndarray, s: np.ndarray) -> dict:
    """约登指数最优切点及 2×2 表全套指标。"""
    fpr, tpr, thr = roc_curve(y, s)
    j = tpr - fpr
    k = int(np.argmax(j))
    cut, sens, spec = float(thr[k]), float(tpr[k]), float(1 - fpr[k])
    m, n = int(y.sum()), int((1 - y).sum())
    tp, fp = sens * m, (1 - spec) * n
    tn, fn = spec * n, (1 - sens) * m
    ppv = tp / (tp + fp) if (tp + fp) else np.nan
    npv = tn / (tn + fn) if (tn + fn) else np.nan
    return {"cutoff": cut, "sensitivity": sens, "specificity": spec,
            "ppv": ppv, "npv": npv,
            "accuracy": (tp + tn) / (m + n), "youden": float(j[k]),
            "lr_pos": sens / (1 - spec) if spec < 1 else np.inf,
            "lr_neg": (1 - sens) / spec if spec > 0 else np.inf}


def fmt_ci(d: dict) -> str:
    return f"{d['auc']:.3f} ({d['ci_low']:.3f}\u2013{d['ci_high']:.3f})"


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    gcol = df.columns[0]
    y = (df[gcol].astype(str).str.strip() == POS_LABEL).astype(int).to_numpy()
    m, n = int(y.sum()), int((1 - y).sum())
    print(f"阳性（{POS_LABEL}）{m} 例，阴性 {n} 例；标记物 {FEATURES}")

    # ---------------- 单指标
    single, curves = {}, {}
    for g in FEATURES:
        s = df[g].to_numpy(float)
        d = roc_delong(y, s)
        op = op_point(y, s)
        u, p_mwu = stats.mannwhitneyu(s[y == 1], s[y == 0], alternative="two-sided")
        single[g] = {**d, **op, "p_vs_050": float(p_mwu)}
        curves[g] = roc_curve(y, s)
        print(f"{g}: AUC {fmt_ci(d)}  cut={op['cutoff']:.4g}  "
              f"Sens {op['sensitivity']:.3f} Spec {op['specificity']:.3f}  p={p_mwu:.2e}")

    # ---------------- 联合模型（log10 → z-score → 逻辑回归）
    X = np.log10(df[FEATURES].to_numpy(float) + 1.0)
    pipe = make_pipeline(StandardScaler(),
                         LogisticRegression(max_iter=2000, solver="lbfgs"))
    pipe.fit(X, y)
    score = pipe.predict_proba(X)[:, 1]
    d_all = {**roc_delong(y, score), **op_point(y, score)}
    op_all = d_all
    curves["Combined"] = roc_curve(y, score)
    coefs = dict(zip(FEATURES, pipe[-1].coef_[0]))
    print("联合模型系数（标准化后）：" + ", ".join(f"{k}={v:+.3f}" for k, v in coefs.items()))
    print(f"联合: AUC {fmt_ci(d_all)}（表观）")

    # 交叉验证（out-of-fold）
    rskf = RepeatedStratifiedKFold(n_splits=5, n_repeats=10, random_state=SEED)
    aucs = []
    for tr, te in rskf.split(X, y):
        mdl = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000))
        mdl.fit(X[tr], y[tr])
        aucs.append(roc_auc_score(y[te], mdl.predict_proba(X[te])[:, 1]))
    aucs = np.array(aucs)
    print(f"5 折 ×10 次 CV AUC = {aucs.mean():.3f} ± {aucs.std():.3f}")

    best_single = max(FEATURES, key=lambda g: single[g]["auc"])
    cmp = compare_auc_paired(y, score, df[best_single].to_numpy(float))
    print(f"联合 vs {best_single}: ΔAUC={cmp['diff']:+.3f}, DeLong p={cmp['p']:.3f}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # ---------------- 图 1：单指标 1×4
    fig, axes = plt.subplots(1, len(FEATURES), figsize=(8.6, 2.85), facecolor="white")
    for ax, g in zip(axes, FEATURES):
        fpr, tpr, _ = curves[g]
        ax.plot([0, 1], [0, 1], ls=(0, (4, 3)), color="#9A9A9A", lw=0.8, zorder=1)
        ax.plot(fpr, tpr, color=COLORS[g], lw=1.4, zorder=3, solid_joinstyle="round")
        o = single[g]
        ax.plot(1 - o["specificity"], o["sensitivity"], "o", ms=3.6, mfc="white",
                mec=COLORS[g], mew=1.0, zorder=4)
        ax.set_xlim(-0.02, 1.02)
        ax.set_ylim(-0.02, 1.02)
        ax.set_aspect("equal")
        ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
        ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
        ax.set_xticklabels(["0", "0.25", "0.5", "0.75", "1"], fontsize=FS - 1.5)
        ax.set_yticklabels(["0", "0.25", "0.5", "0.75", "1"], fontsize=FS - 1.5)
        ax.set_xlabel("1 - Specificity", fontsize=FS - 0.5, labelpad=3)
        ax.set_ylabel("Sensitivity", fontsize=FS - 0.5, labelpad=3)
        ax.set_title(g, fontsize=FS + 0.5, pad=5, fontweight="bold")
        ax.text(0.96, 0.055,
                f"AUC = {o['auc']:.3f}\n95%CI {o['ci_low']:.3f}\u2013{o['ci_high']:.3f}\n"
                f"Sens {o['sensitivity']*100:.1f}%\nSpec {o['specificity']*100:.1f}%",
                transform=ax.transAxes, fontsize=FS - 2, color="#333333", va="bottom",
                ha="right", linespacing=1.45)
        ax.grid(True, color="#EFEFEF", lw=0.6, zorder=0)
        ax.set_axisbelow(True)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        for sp in ("left", "bottom"):
            ax.spines[sp].set_linewidth(0.8)
            ax.spines[sp].set_color("#3A3A3A")
        ax.tick_params(length=2, width=0.6, color="#3A3A3A")
    fig.subplots_adjust(left=0.055, right=0.995, top=0.88, bottom=0.185, wspace=0.30)
    fig.text(0.055, 0.035,
             f"Positivity defined as {POS_LABEL}; n = {len(y)} ({m} positive / {n} negative). "
             "AUC with DeLong 95% CI; open circle = Youden-optimal cut-off.",
             fontsize=6.6, color="#404040", ha="left")
    stem1 = OUT_DIR / "ROC_单指标曲线"
    fig.savefig(stem1.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(stem1.with_suffix(".pdf"), facecolor="white")
    fig.savefig(stem1.with_suffix(".svg"), facecolor="white")
    plt.close(fig)

    # ---------------- 图 2：联合模型
    fig, ax = plt.subplots(figsize=(4.7, 4.55), facecolor="white")
    ax.plot([0, 1], [0, 1], ls=(0, (4, 3)), color="#9A9A9A", lw=0.8, zorder=1)
    for g in FEATURES:
        fpr, tpr, _ = curves[g]
        ax.plot(fpr, tpr, color=COLORS[g], lw=1.0, alpha=0.85, zorder=2,
                label=f"{g}   {single[g]['auc']:.3f} ({single[g]['ci_low']:.3f}\u2013"
                      f"{single[g]['ci_high']:.3f})")
    fpr, tpr, _ = curves["Combined"]
    ax.plot(fpr, tpr, color=COMBINED_COLOR, lw=1.9, zorder=4,
            label=f"Combined   {d_all['auc']:.3f} ({d_all['ci_low']:.3f}\u2013"
                  f"{d_all['ci_high']:.3f})")
    ax.plot(1 - op_all["specificity"], op_all["sensitivity"], "o", ms=4.2, mfc="white",
            mec=COMBINED_COLOR, mew=1.2, zorder=5)
    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(-0.02, 1.02)
    ax.set_aspect("equal")
    ax.set_xticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.set_xticklabels(["0", "0.2", "0.4", "0.6", "0.8", "1"], fontsize=FS - 1)
    ax.set_yticklabels(["0", "0.2", "0.4", "0.6", "0.8", "1"], fontsize=FS - 1)
    ax.set_xlabel("1 - Specificity", fontsize=FS + 0.5, labelpad=4)
    ax.set_ylabel("Sensitivity", fontsize=FS + 0.5, labelpad=4)
    ax.grid(True, color="#EFEFEF", lw=0.6, zorder=0)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_linewidth(0.9)
        ax.spines[sp].set_color("#3A3A3A")
    ax.tick_params(length=2.5, width=0.7, color="#3A3A3A")
    ax.legend(frameon=False, fontsize=FS - 2, loc="lower right", bbox_to_anchor=(1.02, 0.06),
              handlelength=1.5, labelspacing=0.45, borderaxespad=0.0,
              title="AUC (95% CI)", title_fontsize=FS - 2)
    fig.subplots_adjust(left=0.135, right=0.965, top=0.965, bottom=0.285)
    fig.text(0.012, 0.145,
             f"Combined logistic model (log$_{10}$-standardised markers): "
             f"Sens {op_all['sensitivity']*100:.1f}%, Spec {op_all['specificity']*100:.1f}%,",
             fontsize=6.4, color="#404040", ha="left")
    fig.text(0.012, 0.093,
             f"PPV {op_all['ppv']*100:.1f}%, NPV {op_all['npv']*100:.1f}% "
             f"(Youden cut-off {op_all['cutoff']:.3f}); apparent AUC {d_all['auc']:.3f}",
             fontsize=6.4, color="#404040", ha="left")
    fig.text(0.012, 0.041,
             f"5-fold x 10-repeat CV AUC {aucs.mean():.3f} ± {aucs.std():.3f}; "
             f"vs {best_single} DeLong p = {cmp['p']:.3f}; n = {len(y)} ({m}/{n})",
             fontsize=6.4, color="#404040", ha="left")
    stem2 = OUT_DIR / "ROC_联合模型曲线"
    fig.savefig(stem2.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(stem2.with_suffix(".pdf"), facecolor="white")
    fig.savefig(stem2.with_suffix(".svg"), facecolor="white")
    plt.close(fig)

    from PIL import Image
    for stem in (stem1, stem2):
        with Image.open(stem.with_suffix(".png")) as im:
            rgb = im.convert("RGB")
            rgb.save(stem.with_suffix(".png"), dpi=(300, 300))
            rgb.save(stem.with_suffix(".tif"), dpi=(300, 300), compression="tiff_lzw")

    # ---------------- 结果表
    rows = []
    for g in FEATURES + ["Combined"]:
        d = d_all if g == "Combined" else single[g]
        rows.append({
            "model": g, "AUC": round(d["auc"], 4), "se": round(d["se"], 4),
            "ci_low": round(d["ci_low"], 4), "ci_high": round(d["ci_high"], 4),
            "cutoff": round(d["cutoff"], 6) if g == "Combined" else round(d["cutoff"], 4),
            "sensitivity": round(d["sensitivity"], 4), "specificity": round(d["specificity"], 4),
            "ppv": round(d["ppv"], 4), "npv": round(d["npv"], 4),
            "accuracy": round(d["accuracy"], 4), "youden": round(d["youden"], 4),
            "lr_pos": round(d["lr_pos"], 3), "lr_neg": round(d["lr_neg"], 3),
            "p_vs_050": None if g == "Combined" else single[g]["p_vs_050"],
        })
    res = pd.DataFrame(rows)
    cv = pd.DataFrame({"repeat": np.arange(1, len(aucs) + 1), "oof_auc": aucs,
                       "scheme": "5-fold stratified, 10 repeats"})
    pred = pd.DataFrame({"group": df[gcol].astype(str), "y": y, "combined_score": score})
    for g in FEATURES:
        pred[f"z_{g}"] = (X[:, FEATURES.index(g)] - X[:, FEATURES.index(g)].mean()) / \
                         X[:, FEATURES.index(g)].std(ddof=0)
    coef_tab = pd.DataFrame({"feature": list(coefs), "beta_standardised": list(coefs.values()),
                             "odds_ratio": [float(np.exp(v)) for v in coefs.values()]})

    with pd.ExcelWriter(OUT_DIR / "ROC结果.xlsx", engine="openpyxl") as w:
        res.to_excel(w, sheet_name="单指标与联合", index=False)
        coef_tab.to_excel(w, sheet_name="联合模型系数", index=False)
        cv.to_excel(w, sheet_name="交叉验证AUC", index=False)
        pred.to_excel(w, sheet_name="样本预测概率", index=False)
    res.to_csv(OUT_DIR / "ROC结果.csv", index=False, encoding="utf-8-sig")

    pd.set_option("display.width", 220)
    print(res.to_string(index=False))
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
