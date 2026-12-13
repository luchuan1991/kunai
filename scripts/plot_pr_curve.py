# -*- coding: utf-8 -*-
"""PR 曲线（Precision-Recall，含 AUPRC 与 bootstrap 置信区间）

复现平台卡片「PR」：
  第一列 = 二分类结局，其余列 = 各标记物取值；每个标记物一条 PR 曲线
  x = Recall，y = Precision；同参考线为该数据的阳性率（无技能基线）

口径
  阳性类按 POS_LABEL 指定（本例 B 组表达量显著更高，取 B 为阳性；
  若取 A 为阳性，全部曲线会落在基线以下，即“比随机还差”，说明方向反了）
  曲线下面积用 AP（average precision，sklearn 定义，带阶梯加权），
  另给 trapezoid AUPRC；95%CI 用 2000 次分层 bootstrap 的 2.5/97.5 分位
  联合模型（log10 → z → 逻辑回归）的 AP 只在结果表给出，不画进图

输出：output/PR/
  PR曲线.{png,pdf,svg,tif}
  PR结果.xlsx（单指标与联合 / 最佳 F1 切点）
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (auc, average_precision_score, precision_recall_curve,
                             roc_auc_score)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

DATA_FILE = Path(__file__).resolve().parents[1] / "data/prediction_model/PR.xlsx"
OUT_DIR = Path(r"D:/kunai/output/PR")

POS_LABEL = "B"        # 阳性类
FEATURES = ["gene1", "gene2", "gene3", "gene4"]
COLORS = {"gene1": "#2E5F8A", "gene2": "#C1443F", "gene3": "#2E8B57", "gene4": "#D9A038"}
N_BOOT = 2000
SEED = 2026
FS = 9

plt.rcParams.update({
    "font.family": ["Arial", "Microsoft YaHei"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})


def boot_ci(y: np.ndarray, s: np.ndarray, n_boot: int = N_BOOT) -> tuple[float, float]:
    """分层 bootstrap 的 AP 95% 置信区间。"""
    rng = np.random.default_rng(SEED)
    pos, neg = np.where(y == 1)[0], np.where(y == 0)[0]
    vals = []
    for _ in range(n_boot):
        idx = np.concatenate([rng.choice(pos, len(pos), replace=True),
                              rng.choice(neg, len(neg), replace=True)])
        vals.append(average_precision_score(y[idx], s[idx]))
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    gcol = df.columns[0]
    y = (df[gcol].astype(str).str.strip() == POS_LABEL).astype(int).to_numpy()
    m, n = int(y.sum()), int((1 - y).sum())
    prev = m / (m + n)
    print(f"阳性（{POS_LABEL}）{m} 例 / 阴性 {n} 例；阳性率 {prev:.2f}；标记物 {FEATURES}")

    rec, curves = [], {}
    for g in FEATURES:
        s = df[g].to_numpy(float)
        prec, recal, thr = precision_recall_curve(y, s)
        ap = average_precision_score(y, s)
        ci = boot_ci(y, s)
        f1 = 2 * prec * recal / np.clip(prec + recal, 1e-9, None)
        k = int(np.nanargmax(f1[:-1]))
        curves[g] = (prec, recal)
        rec.append({"model": g, "AP": round(float(ap), 4),
                    "AP_lo": round(ci[0], 4), "AP_hi": round(ci[1], 4),
                    "AUPRC_trapz": round(float(auc(recal, prec)), 4),
                    "roc_auc": round(float(roc_auc_score(y, s)), 4),
                    "best_F1": round(float(np.nanmax(f1[:-1])), 4),
                    "cutoff": round(float(thr[k]), 4) if k < len(thr) else np.nan,
                    "precision_at_cut": round(float(prec[k]), 4),
                    "recall_at_cut": round(float(recal[k]), 4)})
        print(f"{g}: AP {ap:.3f} ({ci[0]:.3f}–{ci[1]:.3f}), "
              f"best F1 {np.nanmax(f1[:-1]):.3f}")

    # 联合模型（仅入表）
    X = np.log10(df[FEATURES].to_numpy(float) + 1.0)
    pipe = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000))
    pipe.fit(X, y)
    sc = pipe.predict_proba(X)[:, 1]
    ap_c = average_precision_score(y, sc)
    ci_c = boot_ci(y, sc)
    rec.append({"model": "Combined (LR)", "AP": round(float(ap_c), 4),
                "AP_lo": round(ci_c[0], 4), "AP_hi": round(ci_c[1], 4),
                "AUPRC_trapz": round(float(auc(*precision_recall_curve(y, sc)[:2][::-1])), 4),
                "roc_auc": round(float(roc_auc_score(y, sc)), 4),
                "best_F1": np.nan, "cutoff": np.nan,
                "precision_at_cut": np.nan, "recall_at_cut": np.nan})
    print(f"Combined: AP {ap_c:.3f} ({ci_c[0]:.3f}–{ci_c[1]:.3f})")
    res = pd.DataFrame(rec)

    # ---------------- 绘图
    fig, ax = plt.subplots(figsize=(4.9, 4.6), facecolor="white")
    # iso-F1 参考线
    for f in (0.2, 0.4, 0.6, 0.8):
        xs = np.linspace(0.01, 1.0, 200)
        ys = f * xs / (2 * xs - f)
        ok = (ys > 0) & (ys <= 1)
        ax.plot(xs[ok], ys[ok], color="#E3E3E3", lw=0.6, zorder=1)
        if ok.any():
            ax.text(xs[ok][-1], ys[ok][-1], f"F1={f}", fontsize=FS - 3.5,
                    color="#A8A8A8", ha="right", va="bottom", zorder=2,
                    bbox=dict(boxstyle="square,pad=0.12", fc="white", ec="none",
                              alpha=0.85))
    ax.axhline(prev, color="#7A7A7A", lw=0.9, ls=(0, (4, 3)), zorder=2)
    ax.text(0.52, prev - 0.055, f"no-skill baseline = prevalence ({prev:.2f})",
            fontsize=FS - 2, color="#7A7A7A", ha="center", va="top")

    for _, row in res[res["model"].isin(FEATURES)].iterrows():
        g = row["model"]
        prec, recal = curves[g]
        ax.plot(recal, prec, color=COLORS[g], lw=1.5, zorder=4,
                label=f"{g}   AP {row['AP']:.3f} ({row['AP_lo']:.3f}\u2013{row['AP_hi']:.3f})")

    ax.set_xlim(0, 1.0)
    ax.set_ylim(0, 1.02)
    ax.set_xlabel("Recall", fontsize=FS + 0.5, labelpad=4)
    ax.set_ylabel("Precision", fontsize=FS + 0.5, labelpad=4)
    ax.set_xticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.set_xticklabels(["0", "0.2", "0.4", "0.6", "0.8", "1"], fontsize=FS - 1)
    ax.set_yticklabels(["0", "0.2", "0.4", "0.6", "0.8", "1"], fontsize=FS - 1)
    ax.grid(True, color="#F0F0F0", lw=0.6, zorder=0)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_linewidth(0.9)
        ax.spines[sp].set_color("#3A3A3A")
    ax.tick_params(length=2.5, width=0.7, color="#3A3A3A")
    ax.legend(frameon=False, fontsize=FS - 2, loc="lower left", handlelength=1.6,
              labelspacing=0.45, borderaxespad=0.3, title="AP (95% CI)",
              title_fontsize=FS - 2)

    fig.subplots_adjust(left=0.135, right=0.975, top=0.965, bottom=0.245)
    fig.text(0.012, 0.115,
             f"Positive class = {POS_LABEL}; n = {m + n} ({m} positive / {n} negative), "
             f"prevalence = {prev:.2f}.",
             fontsize=6.6, color="#404040", ha="left")
    fig.text(0.012, 0.062,
             "AP = average precision; 95% CI from 2,000 stratified bootstrap resamples; "
             "grey curves are iso-F1 contours.",
             fontsize=6.6, color="#404040", ha="left")
    fig.text(0.012, 0.014,
             "PR curves reward true positives among predicted positives and are preferred "
             "over ROC when the positive class is rare.",
             fontsize=6.6, color="#404040", ha="left")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = OUT_DIR / "PR曲线"
    fig.savefig(stem.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(stem.with_suffix(".pdf"), facecolor="white")
    fig.savefig(stem.with_suffix(".svg"), facecolor="white")
    plt.close(fig)

    from PIL import Image
    with Image.open(stem.with_suffix(".png")) as im:
        rgb = im.convert("RGB")
        rgb.save(stem.with_suffix(".png"), dpi=(300, 300))
        rgb.save(stem.with_suffix(".tif"), dpi=(300, 300), compression="tiff_lzw")

    with pd.ExcelWriter(OUT_DIR / "PR结果.xlsx", engine="openpyxl") as w:
        res.to_excel(w, sheet_name="AP与最佳F1", index=False)
    print(res.to_string(index=False))
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
