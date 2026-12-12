# -*- coding: utf-8 -*-
"""数值核对：平台算出来的数，和"独立实现"算的是不是同一件事。

为什么需要这一步
----------------
``audit_stats_caps.py`` 只能证明"跑通了"，不能证明"算对了"。临床统计最怕的是
静默算错：参数绑错列、权重没用上、时间被当成了普通变量——任务照样 succeeded，
数字却不能用。

这里挑 15 个"有权威对照"的方法，用 scipy / statsmodels / scikit-learn / lifelines
独立重算，与平台结果逐项比对（给出容差）。R 侧的方法用"R vs Python"同题互算，
两者点估计应一致（方差口径不同，只比系数）。

用法：python webapp/scripts/verify_stats_numbers.py
输出：webapp/var/stats_numbers_check.csv
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sps

WEBAPP = Path(__file__).resolve().parents[1]
REPO = WEBAPP.parent
sys.path.insert(0, str(WEBAPP))
sys.path.insert(0, str(REPO))

DATA = REPO / "data" / "stats"
OUT = WEBAPP / "var" / "stats_numbers_check.csv"

rows: list[dict] = []


def check(name: str, item: str, mine, ref, tol: float, how: str = "relerr") -> None:
    if mine is None or ref is None:
        rows.append({"方法": name, "指标": item, "平台": mine, "对照": ref,
                     "误差": "", "容差": tol, "结论": "缺值"})
        return
    if how == "abs":
        err = abs(float(mine) - float(ref))
    else:
        denom = abs(float(ref)) if abs(float(ref)) > 1e-12 else 1.0
        err = abs(float(mine) - float(ref)) / denom
    ok = err <= tol
    rows.append({"方法": name, "指标": item,
                 "平台": round(float(mine), 6), "对照": round(float(ref), 6),
                 "误差": f"{err:.2e}", "容差": tol, "结论": "OK" if ok else "不一致"})


def main() -> int:
    df = pd.read_csv(DATA / "临床统计示例队列.csv", encoding="utf-8-sig")

    # ---------- 1. 两样本 t 检验 ----------
    from kunai_std.stats.hypothesis import hypothesis_test

    r = hypothesis_test(df, kind="t2", y="收缩压", group="组别", plot=False)
    g1 = df.loc[df["组别"] == "对照", "收缩压"].dropna()
    g0 = df.loc[df["组别"] == "干预", "收缩压"].dropna()
    p_ref = sps.ttest_ind(g1, g0, equal_var=True).pvalue
    check("t 检验", "P 值", float(r.metrics["p"]), p_ref, 1e-3, "abs")
    # metrics 里 diff 保留 3 位小数，比对用绝对容差 1e-3
    check("t 检验", "t 统计量", float(r.tables[list(r.tables)[0]]["统计量"].iloc[0]),
          float(sps.ttest_ind(g1, g0, equal_var=True).statistic), 5e-3, "abs")
    check("t 检验", "均数差", float(r.metrics["diff"]), g1.mean() - g0.mean(), 1e-3, "abs")

    # ---------- 2. 线性回归 ----------
    import statsmodels.api as sm

    from kunai_std.stats.linear import ols

    r = ols(df, y="收缩压", xs=["年龄", "BMI", "C反应蛋白"], plot=False)
    tab = r.tables["coef"]
    sub = df[["收缩压", "年龄", "BMI", "C反应蛋白"]].dropna()
    fit = sm.OLS(sub["收缩压"], sm.add_constant(sub[["年龄", "BMI", "C反应蛋白"]])).fit()
    for var in ("年龄", "BMI", "C反应蛋白"):
        mine = float(tab.loc[tab["变量"] == var, "β"].iloc[0])
        # 结果表保留 4 位小数：绝对误差上限 5e-5
        check("线性回归", f"β({var})", mine, float(fit.params[var]), 5e-5, "abs")

    # ---------- 3. Logistic 回归 ----------
    from kunai_std.stats.logistic import logit

    r = logit(df, y="事件", xs=["年龄", "BMI"], plot=False)
    tab = r.tables["coef"]
    sub = df[["事件", "年龄", "BMI"]].dropna()
    lg = sm.Logit(sub["事件"], sm.add_constant(sub[["年龄", "BMI"]])).fit(disp=0)
    for var in ("年龄", "BMI"):
        mine = float(tab.loc[tab["变量"] == var, "OR"].iloc[0])
        check("Logistic", f"OR({var})", mine, float(np.exp(lg.params[var])), 5e-5, "abs")

    # ---------- 4. 诊断试验 AUC / 灵敏度 / 特异度 ----------
    from sklearn.metrics import roc_auc_score

    from kunai_std.stats.diagnostic import diagnostic_test

    r = diagnostic_test(df, gold="金标准", test="检验指标", plot=False)
    y = df["金标准"].to_numpy()
    x = df["检验指标"].to_numpy()
    check("诊断试验", "AUC", float(r.metrics["auc"]), roc_auc_score(y, x), 1e-6)
    cut = float(r.metrics["cutoff"])
    pos, neg = x[y == 1], x[y == 0]
    check("诊断试验", "灵敏度", float(r.metrics["sensitivity"]), float((pos >= cut).mean()), 1e-6)
    check("诊断试验", "特异度", float(r.metrics["specificity"]), float((neg < cut).mean()), 1e-6)

    # ---------- 5. 生存分析：log-rank 与中位生存 ----------
    from lifelines import KaplanMeierFitter
    from lifelines.statistics import logrank_test

    from kunai_std.stats.survival import survival_analysis

    r = survival_analysis(df, time="随访月", event="事件", group="组别", plot=False)
    a = df[df["组别"] == "对照"]
    b = df[df["组别"] == "干预"]
    lr = logrank_test(a["随访月"], b["随访月"], a["事件"], b["事件"])
    p_txt = str(r.metrics["logrank_p"])
    p_plat = 1e-9 if p_txt.startswith("<") else float(p_txt)
    check("生存分析", "log-rank P", p_plat, lr.p_value, 5e-3, "abs")
    kmf = KaplanMeierFitter().fit(a["随访月"], a["事件"])
    med_ref = float(kmf.median_survival_time_)
    check("生存分析", "中位生存（对照）", float(r.metrics["median_对照"]), med_ref, 5e-2)
    check("生存分析", "事件数", float(r.metrics["events"]), float(df["事件"].sum()), 1e-9)

    # ---------- 6. Poisson 回归 ----------
    from kunai_std.stats.poisson import poisson_regression

    r = poisson_regression(df, y="发作次数", xs=["年龄", "组别"], offset="随访月", plot=False)
    tab = r.tables["coef"]
    sub = df[["发作次数", "年龄", "组别", "随访月"]].dropna().copy()
    sub["组别_干预"] = (sub["组别"] == "干预").astype(float)
    glm = sm.GLM(sub["发作次数"], sm.add_constant(sub[["年龄", "组别_干预"]]),
                 family=sm.families.Poisson(), offset=np.log(sub["随访月"])).fit()
    # IRR 列已经是 exp(β)，不要再取一次指数；分类变量在表里写作 "组别=干预"
    for var, col in (("年龄", "年龄"), ("组别=干预", "组别_干预")):
        mine = float(tab.loc[tab["变量"] == var, "IRR"].iloc[0])
        check("Poisson", f"IRR({var})", mine, float(np.exp(glm.params[col])), 5e-5, "abs")

    # ---------- 7. 校准度 Brier ----------
    from sklearn.metrics import brier_score_loss

    from kunai_std.stats.calibration import calibration_binary

    r = calibration_binary(y="事件", p="预测概率", df=df, n_boot=0, plot=False)
    sub = df[["事件", "预测概率"]].dropna()
    check("校准度", "Brier", float(r.metrics["brier"]),
          brier_score_loss(sub["事件"].astype(int), sub["预测概率"]), 1e-5)

    # ---------- 8. 倾向性评分：匹配后 SMD 是否真的降到 0.1 以下 ----------
    from kunai_std.stats.psm_flow import match_ps

    out = match_ps(df, "用药", ["年龄", "BMI", "C反应蛋白"], caliper=0.05, ratio=1, seed=42)
    matched = out["matched"]
    for var in ("年龄", "BMI", "C反应蛋白"):
        t = matched.loc[matched["用药"] == 1, var]
        c = matched.loc[matched["用药"] == 0, var]
        smd = (t.mean() - c.mean()) / np.sqrt((t.var(ddof=1) + c.var(ddof=1)) / 2)
        rows.append({"方法": "倾向性评分", "指标": f"匹配后 SMD({var})",
                     "平台": round(float(smd), 4), "对照": "<0.1 视为均衡",
                     "误差": "", "容差": "", "结论": "OK" if abs(smd) < 0.1 else "未达均衡"})
    rows.append({"方法": "倾向性评分", "指标": "匹配对数",
                 "平台": len(out["pairs"]), "对照": "≤ 治疗组例数",
                 "误差": "", "容差": "", "结论": "OK" if 0 < len(out["pairs"]) <= out["n_treated"] else "异常"})

    # ---------- 9. R 与 Python 同题互算：加权回归的点估计应一致 ----------
    sv = pd.read_csv(DATA / "复杂抽样示例.csv", encoding="utf-8-sig")
    from kunai_std.rbridge import r_status
    from kunai_std.stats.survey import survey_regression

    if r_status().available:
        # digits=6：默认 3 位小数会把 0.0101 与 0.0104 抹成同一个数，比对就没意义了
        r_r = survey_regression(sv, y="结局", xs=["年龄", "BMI"], weight="抽样权重",
                                strata="分层", psu="PSU", family="linear", engine="r", digits=6)
        r_py = survey_regression(sv, y="结局", xs=["年龄", "BMI"], weight="抽样权重",
                                 strata="分层", psu="PSU", family="linear", engine="python", digits=6)
        tr = r_r.tables["weighted_model"].set_index("变量")["β"]
        tp = r_py.tables["weighted_model"].set_index("变量")["β"]
        for var in ("年龄", "BMI"):
            check("加权回归（R vs Python）", f"β({var})", float(tr[var]), float(tp[var]), 2e-3)
    else:
        rows.append({"方法": "加权回归（R vs Python）", "指标": "R 引擎", "平台": "未安装 R",
                     "对照": "-", "误差": "", "容差": "", "结论": "跳过"})

    # ---------- 10. Cronbach α：按定义重算（反向条目先 6-x） ----------
    from kunai_std.stats.reliability import reliability

    sc = pd.read_csv(DATA / "量表条目示例.csv", encoding="utf-8-sig")
    items = [f"Q{i}" for i in range(1, 13)]
    rev = ["Q6", "Q11"]
    X = sc[items].astype(float).copy()
    for c in rev:
        X[c] = 6 - X[c]
    k = X.shape[1]
    alpha_ref = k / (k - 1) * (1 - X.var(ddof=1).sum() / X.sum(axis=1).var(ddof=1))
    r = reliability(sc, items=items, reverse=rev, plot=False)
    check("信度", "Cronbach α", float(r.metrics["cronbach_alpha"]), alpha_ref, 5e-4, "abs")

    # ---------- 11. Cox 回归：HR 与 lifelines 比对 ----------
    from lifelines import CoxPHFitter

    r = survival_analysis(df, time="随访月", event="事件", covariates=["年龄"], plot=False)
    beta_plat = float(r.tables["cox"].loc[r.tables["cox"]["变量"] == "年龄", "β"].iloc[0])
    sub = df[["随访月", "事件", "年龄"]].dropna()
    cph = CoxPHFitter().fit(sub, "随访月", "事件")
    # 平台与 lifelines 的 ties 处理不同（Breslow vs Efron），β 会差 1% 量级，
    # 这里只做"同一量级、同一方向"的核对，精确口径以 R survival 为准（r_cox_regression）
    check("Cox 回归", "β(年龄)", beta_plat, float(cph.params_["年龄"]), 2e-2)

    # ---------- 12. Meta 固定效应：逆方差合并 ----------
    from kunai_std.stats.meta import meta_analysis

    m = pd.read_csv(DATA / "Meta分析示例.csv", encoding="utf-8-sig")
    rf = meta_analysis(m, study="研究", effect="效应量", se="标准误",
                       measure="OR", model="fixed", plot=False)
    w = 1 / m["标准误"] ** 2
    pooled_ref = float(np.exp((w * np.log(m["效应量"])).sum() / w.sum()))
    check("Meta 分析（固定效应）", "合并 OR", float(rf.metrics["pooled"]), pooled_ref, 1e-6)
    q = float((w * (np.log(m["效应量"]) - np.log(pooled_ref)) ** 2).sum())
    i2_ref = max(0.0, (q - (len(m) - 1)) / q) if q > 0 else 0.0
    # 指标键是 i2、值是 "30.7%"；Q 也一并核对（异质性检验的核心量）
    if "i2" in rf.metrics:
        check("Meta 分析（固定效应）", "I²", float(str(rf.metrics["i2"]).rstrip("%")) / 100,
              i2_ref, 5e-3, "abs")
    if "q" in rf.metrics:
        check("Meta 分析（固定效应）", "Cochran Q", float(rf.metrics["q"]), q, 1e-3)

    # ---------- 13. 样本量：两组率比较的经典公式 ----------
    from kunai_std.stats.samplesize import sample_size

    p1, p2, alpha, power = 0.30, 0.50, 0.05, 0.80
    res = sample_size(kind="proportions", p1=p1, p2=p2, alpha=alpha, power=power)
    zb, zp = sps.norm.ppf(1 - alpha / 2), sps.norm.ppf(power)
    pb = (p1 + p2) / 2
    n_ref = int(np.ceil((zb * np.sqrt(2 * pb * (1 - pb))
                         + zp * np.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2 / (p1 - p2) ** 2))
    check("样本量", "每组 n", float(res.metrics["主要结果"]["每组样本量"]), float(n_ref), 0.0, "abs")

    # ---------- 14. 亚组交互 P：logistic 交互项 ----------
    from kunai_std.stats.subgroup import subgroup_analysis

    sg = subgroup_analysis(df, outcome="事件", exposure="组别", subgroups=["性别"],
                           family="logistic", plot=False)
    p_plat = float(sg.tables["interaction"]["交互P"].iloc[0])
    sub = df[["事件", "组别", "性别"]].dropna().copy()
    sub["exp"] = (sub["组别"] == "干预").astype(int)
    sub["male"] = (sub["性别"] == "男").astype(int)
    X = sm.add_constant(pd.DataFrame({"exp": sub["exp"], "male": sub["male"],
                                      "inter": sub["exp"] * sub["male"]}))
    fit_sg = sm.Logit(sub["事件"], X).fit(disp=0)
    check("亚组分析", "交互 P（性别）", p_plat, float(fit_sg.pvalues["inter"]), 5e-4, "abs")

    # ---------- 15. 校准斜率：logit(p) 对 y 的回归系数 ----------
    cal = calibration_binary(y="事件", p="预测概率", df=df, plot=False, n_boot=0)
    sub2 = df[["事件", "预测概率"]].dropna()
    lp = np.log(sub2["预测概率"] / (1 - sub2["预测概率"]))
    fit_cal = sm.Logit(sub2["事件"], sm.add_constant(lp)).fit(disp=0)
    check("校准度", "校准斜率", float(cal.metrics["calibration_slope"]),
          float(fit_cal.params.iloc[1]), 1e-3)

    rows_df = pd.DataFrame(rows)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows_df.to_csv(OUT, index=False, encoding="utf-8-sig")
    print(rows_df.to_string(index=False))
    bad = rows_df[rows_df["结论"].isin(["不一致", "缺值", "异常", "未达均衡"])]
    skipped = rows_df[rows_df["结论"] == "跳过"]
    print(f"\n共 {len(rows_df)} 项，问题 {len(bad)} 项"
          + (f"，跳过 {len(skipped)} 项（无 R）" if len(skipped) else "")
          + f" → {OUT}")
    return 0 if bad.empty else 1


if __name__ == "__main__":
    sys.exit(main())
