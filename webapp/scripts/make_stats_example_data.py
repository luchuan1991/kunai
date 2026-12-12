# -*- coding: utf-8 -*-
"""生成「临床统计」全量示例数据（data/stats/*.csv）。

为什么单独造一套
----------------
临床统计 91 个入口对数据的要求互不相同：有的要时间-事件、有的要纵向长表、
有的要李克特条目、有的要效应量+标准误、有的要抽样设计变量。拿一张图库示例表
硬套，只能让一半入口报「缺少必需列」。这里按方法族各造一份，列名全中文、
临床含义明确，并保证每份表都能被对应方法直接吃下。

全部为**模拟数据**（固定随机种子 20261127），不含任何真实患者信息，
只用于界面联调、回归测试与教学演示，不能用于统计推断或论文。

用法：python webapp/scripts/make_stats_example_data.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 20261127
OUT = Path(__file__).resolve().parents[2] / "data" / "stats"
rng = np.random.default_rng(SEED)


def _logistic(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def cohort(n: int = 320) -> pd.DataFrame:
    """主队列：横断面 + 随访，覆盖描述/检验/回归/预测/生存/PSM/抽样。"""
    age = np.clip(rng.normal(56, 12, n), 20, 85).round(0)
    sex = rng.choice(["男", "女"], n, p=[0.54, 0.46])
    arm = rng.choice(["对照", "干预"], n, p=[0.5, 0.5])
    bmi = np.clip(rng.normal(24.4, 3.5, n), 15.5, 38).round(1)

    htn = rng.binomial(1, _logistic((age - 55) / 12), n)
    dm = rng.binomial(1, _logistic((age - 58) / 10 - 0.4), n)
    smoke = rng.binomial(1, 0.28, n)
    drink = rng.binomial(1, 0.31, n)
    drug = rng.binomial(1, _logistic((bmi - 26) / 3), n)

    sbp = (98 + 0.55 * age + 9 * htn + 0.8 * (bmi - 24) + rng.normal(0, 11, n)).round(0)
    dbp = (62 + 0.22 * age + 5 * htn + rng.normal(0, 7, n)).round(0)
    hr = np.clip(rng.normal(76, 10, n), 48, 118).round(0)

    wbc = np.clip(rng.lognormal(np.log(6.2), 0.28, n), 2.4, 15).round(2)
    hb = np.clip(rng.normal(132 - 9 * (sex == "女") - 0.12 * (age - 56), 13, n), 78, 175).round(0)
    alb = np.clip(rng.normal(40.5, 3.6, n), 26, 52).round(1)
    crp = np.clip(rng.lognormal(np.log(3.1), 0.85, n), 0.1, 60).round(2)
    egfr = np.clip(118 - 0.85 * (age - 40) - 4 * dm + rng.normal(0, 12, n), 8, 145).round(1)
    scr = np.clip(88 - 0.45 * (egfr - 90) + rng.normal(0, 12, n), 42, 620).round(1)
    ua = np.clip(rng.normal(352 + 42 * (sex == "男"), 78, n), 120, 690).round(0)
    tc = np.clip(rng.normal(4.9, 0.95, n), 2.4, 8.6).round(2)
    tg = np.clip(rng.lognormal(np.log(1.5), 0.5, n), 0.35, 8.2).round(2)
    ldl = np.clip(tc * 0.62 + rng.normal(0, 0.35, n), 1.0, 6.4).round(2)
    hdl = np.clip(rng.normal(1.25 - 0.12 * (sex == "男"), 0.28, n), 0.55, 2.6).round(2)
    glu = np.clip(rng.normal(5.6 + 1.1 * dm, 1.0, n), 3.4, 15).round(2)
    hba1c = np.clip(5.4 + 0.9 * dm + rng.normal(0, 0.5, n), 4.2, 12).round(2)

    # 中介变量：炎症指数（由 CRP 与 WBC 合成），用于中介分析
    inflam = (0.55 * np.log1p(crp) + 0.25 * (wbc - 6) + rng.normal(0, 0.25, n)).round(3)
    # 等级暴露：炎症指数的四分位（1–4），用于 P for trend
    grade = pd.qcut(inflam, 4, labels=[1, 2, 3, 4]).astype(int)

    stage = rng.choice(["I", "II", "III", "IV"], n, p=[0.34, 0.31, 0.23, 0.12])
    nyha = rng.choice([1, 2, 3, 4], n, p=[0.42, 0.33, 0.18, 0.07])
    patho = rng.choice(["A型", "B型", "C型"], n, p=[0.45, 0.35, 0.20])

    center = rng.choice([1, 2, 3], n, p=[0.4, 0.35, 0.25])
    # 复杂抽样设计：2 层 × 每层 6 个 PSU，权重与年龄相关（老年权重更高）
    strata = rng.integers(1, 3, n)
    psu = strata * 100 + rng.integers(1, 7, n)
    weight = np.clip(0.55 + (age - 40) / 45 + rng.normal(0, 0.2, n), 0.3, 3.2).round(2)

    # 随访与结局：干预组风险更低，年龄/CRP/分期升高风险
    risk = (0.045 * (age - 56) + 0.42 * np.log1p(crp) + 0.35 * (stage == "III")
            + 0.75 * (stage == "IV") - 0.45 * (arm == "干预") + rng.normal(0, 0.55, n))
    fu = np.clip(rng.exponential(26, n) * np.exp(-0.015 * (age - 56)), 0.4, 60).round(1)
    event = rng.binomial(1, _logistic(-0.9 + 0.75 * risk), n)
    death = rng.binomial(1, _logistic(-3.1 + 0.55 * risk), n)

    # 预测概率：与事件同源但加噪声，保证 ROC/校准/DCA 有意义
    lp = -0.6 + 0.55 * risk + rng.normal(0, 0.35, n)
    prob = np.clip(_logistic(lp), 0.01, 0.99).round(4)
    prob2 = np.clip(_logistic(lp + 0.35 * (stage == "IV") + rng.normal(0, 0.2, n)), 0.01, 0.99).round(4)
    risk_score = np.round(risk + rng.normal(0, 0.25, n), 3)

    # 诊断试验：金标准患病率 ~30%，检验指标在患者中整体上移
    gold = rng.binomial(1, _logistic(-1.05 + 0.5 * (age - 56) / 12), n)
    marker = np.round(rng.normal(38 + 17 * gold + 0.12 * (age - 56), 11, n), 1)
    testA = rng.binomial(1, np.where(gold == 1, 0.82, 0.14), n)
    testB = np.where(rng.random(n) < 0.78, testA, 1 - testA)

    # 前后测量：干预组下降更多
    base1 = np.round(rng.normal(142 - 4 * (arm == "干预"), 12, n), 1)
    follow1 = np.round(base1 - 9 - 7 * (arm == "干预") + rng.normal(0, 7, n), 1)
    base2 = np.round(rng.normal(88, 9, n), 1)
    follow2 = np.round(base2 - 4 - 5 * (arm == "干预") + rng.normal(0, 6, n), 1)

    counts = rng.poisson(np.exp(0.15 + 0.35 * (stage == "III") + 0.55 * (stage == "IV")
                                + 0.25 * np.log1p(crp) + 0.6 * np.log(fu / 12 + 0.2)), n)
    los = np.clip(rng.poisson(6 + 2.5 * (stage == "IV") + 0.12 * (age - 56)), 1, 60)

    df = pd.DataFrame({
        "编号": [f"PT{i:04d}" for i in range(1, n + 1)],
        "组别": arm, "性别": sex, "年龄": age, "BMI": bmi,
        "收缩压": sbp, "舒张压": dbp, "心率": hr,
        "白细胞": wbc, "血红蛋白": hb, "白蛋白": alb, "C反应蛋白": crp,
        "eGFR": egfr, "血肌酐": scr, "尿酸": ua,
        "总胆固醇": tc, "甘油三酯": tg, "LDL": ldl, "HDL": hdl,
        "空腹血糖": glu, "糖化血红蛋白": hba1c,
        "炎症指数": inflam, "等级暴露": grade,
        "肿瘤分期": stage, "心功能分级": nyha, "病理类型": patho,
        "用药": drug, "吸烟": smoke, "饮酒": drink,
        "高血压史": htn, "糖尿病史": dm,
        "发作次数": counts, "住院天数": los,
        "中心": center, "抽样权重": weight, "分层": strata, "PSU": psu,
        "随访月": fu, "事件": event, "死亡": death,
        "预测概率": prob, "预测概率2": prob2, "风险评分": risk_score,
        "金标准": gold, "检验指标": marker, "检测A": testA, "检测B": testB,
        "基线值": base1, "随访值": follow1, "基线2": base2, "随访2": follow2,
    })
    # 留一点缺失：缺失报告、多重插补、完整病例对照都要有缺口才测得出来
    for col, frac in (("白蛋白", 0.08), ("C反应蛋白", 0.05), ("尿酸", 0.12),
                      ("糖化血红蛋白", 0.06), ("基线2", 0.09)):
        idx = rng.choice(df.index, int(len(df) * frac), replace=False)
        df.loc[idx, col] = np.nan
    return df


def counting_process(co: pd.DataFrame) -> pd.DataFrame:
    """计数过程（start-stop）长表：时依协变量 Cox 用。

    每个病例拆成两段，用药状态在第二段发生改变，事件只记在末段。
    """
    rows = []
    for _, r in co.iterrows():
        mid = round(float(r["随访月"]) / 2, 1)
        if mid <= 0:
            mid = 0.1
        rows.append({"编号": r["编号"], "起始月": 0.0, "终止月": mid,
                     "事件": 0, "组别": r["组别"], "年龄": r["年龄"],
                     "用药": 0 if r["用药"] == 1 else 1,
                     "炎症指数": r["炎症指数"]})
        rows.append({"编号": r["编号"], "起始月": mid, "终止月": float(r["随访月"]),
                     "事件": int(r["事件"]), "组别": r["组别"], "年龄": r["年龄"],
                     "用药": int(r["用药"]), "炎症指数": r["炎症指数"]})
    return pd.DataFrame(rows)


def psm_matched(co: pd.DataFrame, caliper: float = 0.05) -> pd.DataFrame:
    """预生成的 1:1 倾向性评分匹配结果（供「PSM 后回归/生存」直接选用）。

    「PSM 后回归」在设计上是两步：先跑匹配并导出数据，再选这份数据做回归。
    示例数据里预先给一份匹配好的表，用户点开就能跑第二步，不必先手工导一次。
    """
    import statsmodels.api as sm

    d = co.copy()
    d["性别_男"] = (d["性别"] == "男").astype(int)
    X = sm.add_constant(d[["年龄", "BMI", "收缩压", "性别_男"]].astype(float))
    ps = sm.Logit(d["用药"].astype(int), X).fit(disp=0).predict()
    d["倾向评分"] = ps
    treated = d[d["用药"] == 1].sort_values("倾向评分")
    control = d[d["用药"] == 0].copy()
    used, pairs = set(), []
    for _, t in treated.iterrows():
        cand = control[(control["倾向评分"] - t["倾向评分"]).abs() <= caliper]
        cand = cand[~cand.index.isin(used)]
        if cand.empty:
            continue
        j = (cand["倾向评分"] - t["倾向评分"]).abs().idxmin()
        used.add(j)
        pairs.append((t.name, j))
    keep = [i for pair in pairs for i in pair]
    out = d.loc[keep].copy()
    out["_pair"] = np.repeat(np.arange(1, len(pairs) + 1), 2)
    out["匹配序号"] = out["_pair"]
    return out.drop(columns=["性别_男"]).reset_index(drop=True)


def repeated(n_sub: int = 90, visits: int = 5) -> pd.DataFrame:
    """纵向长表：混合模型 / GEE / 轨迹模型 / 重复测量。"""
    rows = []
    for i in range(1, n_sub + 1):
        arm = "对照" if i % 2 else "干预"
        sex = "男" if i % 3 else "女"
        age = int(np.clip(rng.normal(58, 11), 26, 82))
        bmi = round(float(np.clip(rng.normal(24.6, 3.4), 16.5, 37)), 1)
        center = int(rng.integers(1, 4))
        base = float(rng.normal(48 - 3 * (arm == "干预"), 7))
        slope = -1.6 - 1.5 * (arm == "干预") + float(rng.normal(0, 0.55))
        subj_eff = float(rng.normal(0, 3.2))
        for t in range(visits):
            val = base + slope * t + subj_eff + float(rng.normal(0, 1.8))
            rows.append({"编号": f"S{i:03d}", "组别": arm, "时点": t,
                         "测量值": round(val, 1), "性别": sex, "年龄": age,
                         "BMI": bmi, "中心": center})
    return pd.DataFrame(rows)


def scale_items(n: int = 200, k: int = 12) -> pd.DataFrame:
    """李克特量表：信度 / EFA / CFA / 聚类 / PCA / 判别。"""
    # 三个潜在因子，各 4 个条目；1–5 分，含 2 个反向条目（Q6、Q11）
    f = rng.normal(0, 1, (n, 3))
    load = np.zeros((3, k))
    for j in range(k):
        load[j % 3, j] = 0.78
    noise = rng.normal(0, 0.62, (n, k))
    raw = f @ load + noise
    items = np.clip(np.round(raw * 1.05 + 3), 1, 5).astype(int)
    items[:, 5] = 6 - items[:, 5]
    items[:, 10] = 6 - items[:, 10]
    df = pd.DataFrame({f"Q{j + 1}": items[:, j] for j in range(k)})
    df.insert(0, "组别", np.where(rng.random(n) < 0.5, "A", "B"))
    df.insert(0, "编号", [f"R{i:03d}" for i in range(1, n + 1)])
    return df


def meta(n: int = 14) -> pd.DataFrame:
    """Meta 分析：效应量 + 标准误 + 置信区间；含亚组与两臂名称（网状 Meta 用）。"""
    studies = [f"Study {chr(65 + i)}" for i in range(n)]
    eff = np.round(np.exp(rng.normal(np.log(0.78), 0.22, n)), 3)
    se = np.round(np.abs(rng.normal(0.18, 0.05, n)), 3)
    low = np.round(np.exp(np.log(eff) - 1.96 * se), 3)
    high = np.round(np.exp(np.log(eff) + 1.96 * se), 3)
    n1 = rng.integers(60, 420, n)
    n2 = rng.integers(60, 420, n)
    e1 = rng.binomial(n1, 0.18)
    e2 = rng.binomial(n2, 0.23)
    arms = [("A", "B"), ("A", "C"), ("B", "C"), ("A", "B"), ("B", "C")]
    t1 = [arms[i % len(arms)][0] for i in range(n)]
    t2 = [arms[i % len(arms)][1] for i in range(n)]
    return pd.DataFrame({
        "研究": studies, "效应量": eff, "标准误": se, "CI下限": low, "CI上限": high,
        "亚组": ["内科", "外科"] * (n // 2) + ["内科"] * (n % 2),
        "样本量": n1 + n2, "事件数": e1 + e2, "治疗A": t1, "治疗B": t2,
        "试验组n": n1, "对照组n": n2, "试验组事件": e1, "对照组事件": e2,
    })


def competing(n: int = 300) -> pd.DataFrame:
    """竞争风险：结局 0=删失 / 1=主事件 / 2=竞争事件。"""
    age = np.clip(rng.normal(62, 10, n), 30, 88).round(0)
    sex = rng.choice(["男", "女"], n)
    arm = rng.choice(["对照", "干预"], n, p=[0.5, 0.5])
    stage = rng.choice(["I", "II", "III"], n, p=[0.4, 0.35, 0.25])
    lp = -0.4 + 0.05 * (age - 62) + 0.5 * (stage == "III") - 0.35 * (arm == "干预")
    t_main = rng.exponential(1 / np.exp(lp) * 30, n)
    t_comp = rng.exponential(38, n)
    t_cens = rng.exponential(55, n)
    t = np.minimum(np.minimum(t_main, t_comp), t_cens).round(1)
    status = np.where(t_main <= np.minimum(t_comp, t_cens), 1,
                      np.where(t_comp <= t_cens, 2, 0))
    return pd.DataFrame({
        "编号": [f"C{i:04d}" for i in range(1, n + 1)],
        "随访月": t, "结局": status, "组别": arm, "年龄": age,
        "性别": sex, "肿瘤分期": stage,
    })


def standardized_rates() -> pd.DataFrame:
    """率的标准化：年龄组 × 分组，病例数/人口数，附标准人口与标准率。"""
    ages = ["0-14", "15-29", "30-44", "45-59", "60-74", "75+"]
    std_pop = [18000, 26000, 24000, 19000, 12000, 6000]
    std_rate = [12.0, 18.5, 42.0, 118.0, 265.0, 430.0]
    rows = []
    base = [0.0006, 0.0009, 0.0022, 0.0061, 0.0142, 0.0265]
    for grp, mult in (("甲院", 1.0), ("乙院", 1.28)):
        for i, a in enumerate(ages):
            pop = int(std_pop[i] * (0.85 + 0.3 * rng.random()))
            cases = int(max(0, round(pop * base[i] * mult * (0.9 + 0.2 * rng.random()))))
            rows.append({"年龄组": a, "分组": grp, "病例数": cases, "人口数": pop,
                         "标准人口": std_pop[i], "标准率": std_rate[i]})
    return pd.DataFrame(rows)


def survey(n: int = 400) -> pd.DataFrame:
    """复杂抽样：权重 / 分层 / PSU / 结局。"""
    strata = rng.integers(1, 5, n)
    psu = strata * 10 + rng.integers(1, 5, n)
    weight = np.round(np.clip(rng.lognormal(0, 0.45, n), 0.2, 6), 2)
    age = np.clip(rng.normal(50, 16, n), 18, 90).round(0)
    sex = rng.choice(["男", "女"], n)
    y = rng.binomial(1, _logistic(-1.1 + 0.045 * (age - 50) + 0.3 * (sex == "男")), n)
    return pd.DataFrame({
        "编号": [f"W{i:04d}" for i in range(1, n + 1)],
        "抽样权重": weight, "分层": strata, "PSU": psu,
        "结局": y, "年龄": age, "性别": sex, "BMI": np.round(rng.normal(23.8, 3.3, n), 1),
    })


def gbd(n: int = 60) -> pd.DataFrame:
    """GBD Results Tool 导出格式的最小可用样本。"""
    locs = ["中国", "中国香港", "中国澳门", "中国台湾"]
    causes = ["慢性肾脏病", "缺血性心脏病"]
    rows = []
    for loc in locs:
        for cause in causes:
            for year in (1990, 2010, 2021):
                val = float(np.round(rng.normal(180, 40), 3))
                rows.append({"location": loc, "year": year, "val": val,
                             "lower": round(val * 0.88, 3), "upper": round(val * 1.12, 3),
                             "cause": cause, "sex": "Both", "measure": "Prevalence",
                             "metric": "Rate", "age": "Age-standardized"})
    return pd.DataFrame(rows)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    co = cohort()
    co.to_csv(OUT / "临床统计示例队列.csv", index=False, encoding="utf-8-sig")

    train = co.sample(frac=0.7, random_state=SEED)
    valid = co.drop(train.index)
    train.to_csv(OUT / "训练集示例.csv", index=False, encoding="utf-8-sig")
    valid.to_csv(OUT / "验证集示例.csv", index=False, encoding="utf-8-sig")

    # 已拆分好的整表：compare_sets（训练集 vs 验证集基线比较）认「数据集」列
    split_tbl = co.copy()
    split_tbl["数据集"] = np.where(split_tbl.index.isin(train.index), "训练集", "验证集")
    split_tbl.to_csv(OUT / "拆分后示例.csv", index=False, encoding="utf-8-sig")

    extra = pd.DataFrame({
        "编号": co["编号"],
        "额外指标": np.round(rng.normal(50, 10, len(co)), 1),
        "备注": rng.choice(["常规随访", "电话随访", "门诊复查"], len(co)),
    })
    extra.to_csv(OUT / "合并表示例B.csv", index=False, encoding="utf-8-sig")

    repeated().to_csv(OUT / "重复测量示例.csv", index=False, encoding="utf-8-sig")
    scale_items().to_csv(OUT / "量表条目示例.csv", index=False, encoding="utf-8-sig")
    meta().to_csv(OUT / "Meta分析示例.csv", index=False, encoding="utf-8-sig")
    competing().to_csv(OUT / "竞争风险示例.csv", index=False, encoding="utf-8-sig")
    standardized_rates().to_csv(OUT / "率标准化示例.csv", index=False, encoding="utf-8-sig")
    survey().to_csv(OUT / "复杂抽样示例.csv", index=False, encoding="utf-8-sig")
    gbd().to_csv(OUT / "GBD示例.csv", index=False, encoding="utf-8-sig")
    counting_process(co).to_csv(OUT / "计数过程示例.csv", index=False, encoding="utf-8-sig")
    psm_matched(co).to_csv(OUT / "PSM匹配后示例.csv", index=False, encoding="utf-8-sig")

    # 森林图与三线表要的是"结果表"，不是原始病例表
    pd.DataFrame({
        "变量": ["年龄（每 +10 岁）", "男性", "BMI（每 +1）", "C反应蛋白（每 +1）",
                 "干预组", "肿瘤分期 III–IV"],
        "效应值": [1.42, 1.18, 1.06, 1.35, 0.62, 2.05],
        "CI下限": [1.12, 0.86, 0.98, 1.18, 0.45, 1.44],
        "CI上限": [1.80, 1.62, 1.15, 1.55, 0.85, 2.92],
        "P值": [0.004, 0.281, 0.121, 0.001, 0.007, 0.0002],
    }).to_csv(OUT / "森林图数据示例.csv", index=False, encoding="utf-8-sig")

    pd.DataFrame({
        "变量": ["年龄（岁）", "男性", "BMI（kg/m²）", "收缩压（mmHg）",
                 "C反应蛋白（mg/L）", "eGFR（mL/min/1.73m²）"],
        "对照组（n=160）": ["57.2 ± 11.8", "84 (52.5)", "24.3 ± 3.4", "140.1 ± 15.2",
                        "2.8 (1.6–4.9)", "92.4 ± 18.6"],
        "干预组（n=160）": ["56.4 ± 12.1", "89 (55.6)", "24.6 ± 3.6", "138.7 ± 14.8",
                        "2.7 (1.5–4.6)", "93.8 ± 17.9"],
        "P值": ["0.548", "0.617", "0.442", "0.402", "0.731", "0.489"],
    }).to_csv(OUT / "三线表数据示例.csv", index=False, encoding="utf-8-sig")

    for p in sorted(OUT.glob("*.csv")):
        d = pd.read_csv(p, encoding="utf-8-sig")
        print(f"{p.name:24s} {d.shape[0]:5d} 行 × {d.shape[1]:2d} 列")
    return 0


if __name__ == "__main__":
    sys.exit(main())
