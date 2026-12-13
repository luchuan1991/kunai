# -*- coding: utf-8 -*-
"""中介效应分析（ACME / ADE / Total Effect 森林图）

复现平台卡片「中介效应分析」：
  一行一个效应量（ACME 间接效应、ADE 直接效应、Total Effect 总效应），
  点为估计值、横线为 bootstrap 95% 置信区间、虚线圈出 0 参考线。

模型（Imai-Keele-Tingley 反事实框架，statsmodels.stats.mediation.Mediation）
  中介模型  M ~ X + 协变量
  结局模型  Y ~ X + M + 协变量
  ACME = 间接效应（X→M→Y）；ADE = 控制 M 后 X→Y；Total = ACME + ADE
  置信区间由 n_rep 次参数化模拟（蒙特卡洛）得到，取 2.5/97.5 分位

默认变量（JOBS II 经典设定）
  X = treat（干预组 vs 对照组） M = job_seek（求职行为） Y = depress2（随访抑郁）
  协变量 = depress1（基线抑郁）+ econ_hard + sex + age + occp + marital + nonwhite
           + educ + income

输出：output/中介效应分析/
  中介效应分析.{png,pdf,svg,tif}
  中介效应分析结果.xlsx（效应量 / 路径系数）
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.stats.mediation import Mediation

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

DATA_FILE = Path(__file__).resolve().parents[1] / "data/regression/中介效应分析.xlsx"
OUT_DIR = Path(r"D:/kunai/output/中介效应分析")

TREAT = "treat"
MEDIATOR = "job_seek"
OUTCOME = "depress2"
COVARS = ["depress1", "econ_hard", "sex", "age", "occp", "marital", "nonwhite",
          "educ", "income"]
CAT_COVARS = ["occp", "marital", "nonwhite", "educ", "income"]
N_REP = 1000        # 卡片默认 50，偏少；模拟次数越多 CI 越稳
SEED = 2026
FS = 9

plt.rcParams.update({
    "font.family": ["Arial", "Microsoft YaHei"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    use = [TREAT, MEDIATOR, OUTCOME] + COVARS
    d = df[use].copy()
    D = pd.get_dummies(d, columns=CAT_COVARS, drop_first=True, dtype=float)
    print(f"n = {len(D)}；X = {TREAT}；M = {MEDIATOR}；Y = {OUTCOME}；"
          f"协变量 {len(D.columns) - 3} 项（含哑变量）")

    y = D[OUTCOME]
    X_out = sm.add_constant(D.drop(columns=[OUTCOME]))
    X_med = sm.add_constant(D.drop(columns=[OUTCOME, MEDIATOR]))
    om, mm = sm.OLS(y, X_out), sm.OLS(D[MEDIATOR], X_med)
    res_o, res_m = om.fit(), mm.fit()

    rng = np.random.default_rng(SEED)
    med = Mediation(om, mm, exposure=TREAT, mediator=MEDIATOR).fit(
        n_rep=N_REP, rng=rng)
    tab = med.summary().reset_index().rename(columns={"index": "term"})
    tab = tab[tab["term"].isin(["ACME (average)", "ADE (average)", "Total effect",
                                "Prop. mediated (average)"])]
    print(tab.to_string(index=False))

    # 路径系数
    a = float(res_m.params[TREAT])
    b = float(res_o.params[MEDIATOR])
    c_prime = float(res_o.params[TREAT])
    se_a = float(res_m.bse[TREAT])
    se_b = float(res_o.bse[MEDIATOR])
    sobel_se = float(np.sqrt(b ** 2 * se_a ** 2 + a ** 2 * se_b ** 2))
    sobel_z = (a * b) / sobel_se
    from scipy import stats as st
    paths = pd.DataFrame([
        {"路径": "a: X → M", "系数": round(a, 4), "SE": round(se_a, 4),
         "P": round(float(res_m.pvalues[TREAT]), 4)},
        {"路径": "b: M → Y (控制 X)", "系数": round(b, 4), "SE": round(se_b, 4),
         "P": round(float(res_o.pvalues[MEDIATOR]), 4)},
        {"路径": "c': X → Y (直接效应)", "系数": round(c_prime, 4),
         "SE": round(float(res_o.bse[TREAT]), 4),
         "P": round(float(res_o.pvalues[TREAT]), 4)},
        {"路径": "a×b（间接效应）", "系数": round(a * b, 4), "SE": round(sobel_se, 4),
         "P": round(float(2 * st.norm.sf(abs(sobel_z))), 4)},
    ])
    print(paths.to_string(index=False))

    # ---------------- 森林图
    order = ["ACME (average)", "ADE (average)", "Total effect"]
    labels = ["ACME", "ADE", "Total Effect"]
    est = [float(tab[tab["term"] == k]["Estimate"].iloc[0]) for k in order]
    lo = [float(tab[tab["term"] == k]["Lower CI bound"].iloc[0]) for k in order]
    hi = [float(tab[tab["term"] == k]["Upper CI bound"].iloc[0]) for k in order]
    pv = [float(tab[tab["term"] == k]["P-value"].iloc[0]) for k in order]

    fig, ax = plt.subplots(figsize=(4.7, 3.4), facecolor="white")
    ys = np.arange(len(order))[::-1]
    ax.axvline(0, color="#2B2B2B", lw=0.9, ls=(0, (3, 2.4)), zorder=1)
    for yi, e, l, h in zip(ys, est, lo, hi):
        ax.plot([l, h], [yi, yi], color="#2B2B2B", lw=1.1, zorder=2,
                solid_capstyle="butt")
        ax.plot([l, l], [yi - 0.055, yi + 0.055], color="#2B2B2B", lw=1.1, zorder=2)
        ax.plot([h, h], [yi - 0.055, yi + 0.055], color="#2B2B2B", lw=1.1, zorder=2)
        ax.plot([e], [yi], "o", ms=6, mfc="#1A1A1A", mec="#1A1A1A", zorder=3)

    ax.set_yticks(ys)
    ax.set_yticklabels([f"{lb}\nP = {p:.3f}" for lb, p in zip(labels, pv)],
                       fontsize=FS - 0.5)
    ax.set_ylim(-0.6, len(order) - 0.4)
    ax.set_xlim(min(lo) - 0.018, max(hi) + 0.018)
    ax.set_xlabel("Estimate (95% CI)", fontsize=FS, labelpad=6)
    ax.grid(True, axis="x", color="#EFEFEF", lw=0.6, zorder=0)
    ax.set_axisbelow(True)
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.spines["bottom"].set_linewidth(0.9)
    ax.spines["bottom"].set_color("#3A3A3A")
    ax.tick_params(axis="y", length=0, pad=6)
    ax.tick_params(axis="x", labelsize=FS - 1, length=2.5, width=0.7, color="#3A3A3A")

    # 估计值标在点上方
    for yi, e in zip(ys, est):
        ax.text(e, yi + 0.20, f"{e:+.3f}", fontsize=FS - 1.5, ha="center",
                va="bottom", color="#1A1A1A")

    fig.subplots_adjust(left=0.235, right=0.975, top=0.945, bottom=0.30)
    prop = float(tab[tab["term"] == "Prop. mediated (average)"]["Estimate"].iloc[0])
    fig.text(0.012, 0.155,
             f"{TREAT} \u2192 {MEDIATOR} \u2192 {OUTCOME}; n = {len(D)}; "
             f"proportion mediated = {prop:.2f}",
             fontsize=6.2, color="#404040", ha="left")
    fig.text(0.012, 0.098,
             f"ACME = indirect effect, ADE = direct effect; 95% CI from {N_REP:,} "
             "Monte-Carlo draws",
             fontsize=6.2, color="#404040", ha="left")
    fig.text(0.012, 0.041,
             "Covariates: baseline depression, sex, age, education, income, "
             "occupation, marital status, race",
             fontsize=6.2, color="#404040", ha="left")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = OUT_DIR / "中介效应分析"
    fig.savefig(stem.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(stem.with_suffix(".pdf"), facecolor="white")
    fig.savefig(stem.with_suffix(".svg"), facecolor="white")
    plt.close(fig)

    from PIL import Image
    with Image.open(stem.with_suffix(".png")) as im:
        rgb = im.convert("RGB")
        rgb.save(stem.with_suffix(".png"), dpi=(300, 300))
        rgb.save(stem.with_suffix(".tif"), dpi=(300, 300), compression="tiff_lzw")

    with pd.ExcelWriter(OUT_DIR / "中介效应分析结果.xlsx", engine="openpyxl") as w:
        tab.to_excel(w, sheet_name="效应量", index=False)
        paths.to_excel(w, sheet_name="路径系数", index=False)
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
