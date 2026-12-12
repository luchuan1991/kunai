"""一条命令跑完 Zstats 22 项临床统计（演示数据，约 20 秒）。

用法::

    python -m kunai_std.examples.stats22_demo
    KUNAI_OUT_DIR=./out python -m kunai_std.examples.stats22_demo

每项都会打印：功能名 → 关键指标 → 产物目录（tables/figures/summary.md）。
演示数据为固定种子模拟，无任何真实患者信息。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

import kunai_std as ks

HERE = Path(__file__).resolve().parent


def main() -> int:
    demo = ks.read_table(HERE / "clinical_demo.csv")
    trial = ks.read_table(HERE / "trial_demo.csv")
    prepost = ks.read_table(HERE / "prepost_demo.csv")
    rates = ks.read_table(HERE / "rates_demo.csv")
    scale = ks.read_table(HERE / "scale_demo.csv")
    long_df = ks.read_table(HERE / "longitudinal_demo.csv")
    trial = ks.read_table(HERE / "trial_demo.csv")
    prepost = ks.read_table(HERE / "prepost_demo.csv")

    rng = np.random.default_rng(0)
    rng_pred = demo[["结局"]].copy()
    rng_pred["风险概率"] = np.clip(
        0.10 + 0.35 * demo["结局"] + 0.015 * demo["CRP"] + rng.normal(0, 0.30, len(demo)),
        0.01, 0.99,
    )

    survey_df = demo.copy()
    survey_df["w"] = np.exp(np.random.default_rng(3).normal(0, 0.3, len(survey_df)))
    survey_df["psu"] = (np.arange(len(survey_df)) % 12).astype(str)

    meta_df = pd.DataFrame({"study": list("ABCDEF"),
                            "effect": [1.2, 0.8, 1.5, 0.9, 1.1, 0.7],
                            "se": [0.2, 0.25, 0.3, 0.15, 0.22, 0.18]})

    tasks = [
        ("1 量表信效度（EFA/CFA）", lambda: ks.stats.scale_analysis(
            scale, items=[f"Q{i}" for i in range(1, 9)],
            cfa_structure={"认知负荷": ["Q1", "Q2", "Q3", "Q4"],
                           "情绪反应": ["Q5", "Q6", "Q7", "Q8"]},
            rotation="oblimin")),
        ("2 数据集合并", lambda: ks.stats.merge_datasets(
            {"A": demo.iloc[:90], "B": demo.iloc[90:]}, dedup_on="患者编号")),
        ("3 数值变量统计描述", lambda: ks.stats.describe_data(
            demo, vars=["年龄", "CRP", "住院天数", "评分"], by="分组",
            plots=("hist", "box", "qq"), n_sim=200)),
        ("4 一键三线表", lambda: ks.stats.three_line_table(
            ks.stats.table1(demo, by="分组", vars=["年龄", "性别", "CRP"]),
            title="表1 基线特征", note="注：CRP 用中位数（P25–P75）。")),
        ("5 分组批量差异（含导出）", lambda: ks.stats.batch_compare(
            demo, by="分组", normal=["年龄", "评分", "BMI"], skewed=["CRP", "住院天数"],
            categorical=["性别", "分期", "糖尿病"], percent="column", missing="report",
            digits=2, export=("excel", "word"))),
        ("6 基本假设检验", lambda: ks.stats.hypothesis_test(
            demo, "t2", y="评分", group="分组")),
        ("7 临床试验差值分析", lambda: ks.stats.change_analysis(
            trial, group="分组", baseline="基线收缩压", endpoint="终点收缩压",
            responder=10, better="lower")),
        ("8 相关分析", lambda: ks.stats.corr_matrix(
            demo, cols=["年龄", "BMI", "CRP", "评分"])),
        ("9 线性回归", lambda: ks.stats.ols(
            demo, y="评分", xs=["年龄", "BMI", "糖尿病"], categorical=[])),
        ("10 线性回归控制混杂", lambda: ks.stats.linear_adjusted(
            demo, y="评分", exposure="CRP", confounders=["年龄", "性别", "糖尿病"])),
        ("11 logistic 回归", lambda: ks.stats.logit(
            demo, y="结局", xs=["年龄", "CRP", "性别"], categorical=["性别"])),
        ("12 logistic 控制混杂", lambda: ks.stats.logistic_adjusted(
            demo, y="结局", exposure="糖尿病", confounders=["年龄", "性别", "CRP"])),
        ("13 生存分析", lambda: ks.stats.survival_analysis(
            demo, time="随访月", event="结局", group="分组", covariates=["年龄", "CRP"])),
        ("14 Cox 控制混杂", lambda: ks.stats.cox_adjusted(
            demo, time="随访月", event="结局", exposure="糖尿病",
            confounders=["年龄", "性别", "CRP"])),
        ("15 倾向性评分匹配", lambda: ks.stats.psm(
            demo, treat="糖尿病", covariates=["年龄", "性别", "BMI", "CRP"])),
        ("16 临床预测模型（评价）", lambda: ks.stats.prediction_model(
            rng_pred["结局"], rng_pred["风险概率"])),
        ("16b 列线图", lambda: ks.stats.nomogram(
            demo, y="结局", xs=["年龄", "CRP", "糖尿病"], categorical=[])),
        ("17 亚组分析与森林图", lambda: ks.stats.subgroup_analysis(
            demo, outcome="结局", exposure="糖尿病", subgroups=["性别", "分期"],
            family="logistic", adjust=["年龄"])),
        ("18 线性趋势分析", lambda: ks.stats.linear_trend(
            demo, outcome="结局", exposure="分期", family="logistic",
            covariates=["年龄", "性别"])),
        ("18b RCS 曲线", lambda: ks.stats.rcs_analysis(
            demo, outcome="结局", exposure="BMI", family="logistic",
            knots=4, covariates=["年龄", "性别"])),
        ("19 阈值效应分析", lambda: ks.stats.threshold_analysis(
            demo, outcome="结局", exposure="CRP", family="logistic",
            covariates=["年龄"], n_boot=100)),
        ("20 中介分析", lambda: ks.stats.mediation_analysis(
            demo, exposure="糖尿病", mediator="CRP", outcome="评分",
            covariates=["年龄", "性别"], n_boot=300)),
        ("21 在线样本量计算", lambda: ks.stats.sample_size(
            "proportions", p1=0.30, p2=0.15)),
        ("22 率的标准化", lambda: ks.stats.rate_standardization(
            rates, cases="死亡数", population="人口数", strata="年龄组", group="地区")),
        ("23 meta 分析", lambda: ks.stats.meta_analysis(meta_df, measure="OR")),
        ("24 单因素+多因素回归", lambda: ks.stats.uni_multivar(
            demo, "结局", ["年龄", "性别", "BMI", "糖尿病", "CRP", "分期"],
            family="logistic", p_enter=0.1, max_terms=4)),
        ("25 混合效应模型", lambda: ks.stats.mixed_model(
            long_df, "评分", ["分组", "随访月", "年龄"], group="患者编号")),
        ("26 复杂抽样加权", lambda: ks.stats.survey_regression(
            survey_df, "评分", ["年龄", "CRP"], weight="w", psu="psu")),
        ("27 多样本秩和检验", lambda: ks.stats.multi_rank_test(
            demo, ["CRP", "住院天数"], "分期", posthoc_method="dunn", p_adjust="holm")),
        ("28 两个率的卡方检验", lambda: ks.stats.two_proportion_test(
            demo, "分组", "结局", positive=1, ci_method="wilson", rd_method="agresti")),
        ("29 多个率的卡方检验", lambda: ks.stats.multi_proportion_test(
            demo, "分期", "结局", ci_method="wilson", posthoc_method="holm")),
        ("30 前后差值差异性分析", lambda: ks.stats.prepost_analysis(
            prepost, ["基线收缩压", "基线LDL"], ["随访收缩压", "随访LDL"],
            group="干预方案", normality="auto", posthoc="tukey", digits=2)),
        ("31 相关分析散点图", lambda: ks.stats.scatter_correlation(
            demo, "年龄", "评分", method="pearson")),
        ("32 线性回归森林图", lambda: ks.stats.uni_multivar(
            demo, "评分", ["年龄", "性别", "BMI", "糖尿病", "CRP"],
            family="linear", p_enter=None, stepwise="both", digits=2)),
        ("33 线性回归多模型策略", lambda: ks.stats.multi_model_strategy(
            demo, "评分", "BMI",
            models=[["年龄", "性别"], ["年龄", "性别", "CRP", "糖尿病"]], digits=2)),
        ("34 定量批量差异（含分析方法）", lambda: ks.stats.quant_compare(
            demo, ["年龄", "CRP", "住院天数", "评分"], group="分组",
            normality="test", report="full")),
        ("35 Logistic 回归（二元）", lambda: ks.stats.logistic_regression(
            demo, "结局", ["年龄", "性别", "CRP", "糖尿病"], regression_type="binary",
            p_enter=0.1, stepwise="both", digits=2)),
        ("36 Logistic 回归（有序）", lambda: ks.stats.logistic_regression(
            demo, "分期", ["年龄", "性别", "CRP"], regression_type="ordinal",
            p_enter=None, digits=2, plot=False)),
        ("37 回归调整协变量", lambda: ks.stats.adjust_covariates(
            demo, "结局", "糖尿病", ["年龄", "性别", "BMI", "CRP"], digits=2)),
        ("38 Logistic 多模型策略", lambda: ks.stats.multi_model_strategy(
            demo, "结局", "糖尿病", models=[["年龄", "性别"], ["年龄", "性别", "BMI", "CRP"]],
            family="logistic", digits=2, plot=False)),
        ("39 LASSO（logistic，CV 选λ）", lambda: ks.stats.penalized_regression(
            demo, "结局", ["年龄", "性别", "BMI", "糖尿病", "CRP", "评分"],
            family="binomial", alpha=1.0, cv=5)),
        ("40 KM 曲线（含风险表）", lambda: ks.stats.km_analysis(
            demo, "随访月", "结局", group="分组", median_method="log-log")),
        ("41 Cox 基本方法", lambda: ks.stats.cox_regression(
            demo, "随访月", "结局", ["年龄", "性别", "CRP", "糖尿病"],
            stepwise="both", digits=2)),
        ("42 Cox 调整协变量", lambda: ks.stats.adjust_covariates(
            demo, None, "糖尿病", ["年龄", "性别"], family="cox",
            time="随访月", event="结局", digits=2)),
        ("43 Cox 多模型策略", lambda: ks.stats.multi_model_strategy(
            demo, None, "糖尿病", models=[["年龄"], ["年龄", "性别"]],
            family="cox", time="随访月", event="结局", digits=2, plot=False)),
        ("44 PH 假设检验", lambda: ks.stats.cox_zph(
            demo, "随访月", "结局", ["年龄", "性别", "CRP", "糖尿病"])),
        ("45 时依系数 Cox", lambda: ks.stats.cox_timevarying(
            demo, "随访月", "结局", ["年龄", "糖尿病"], tt="log")),
        ("46 PSM 全流程", lambda: ks.stats.psm_analysis(
            demo, "糖尿病", ["年龄", "性别", "BMI", "CRP"], digits=2)),
        ("47 PSM 后生存（分层 Cox）", lambda: ks.stats.psm_survival(
            ks.stats.psm_analysis(demo, "糖尿病", ["年龄", "性别", "BMI", "CRP"],
                                  digits=2).tables["matched_data"],
            "随访月", "结局", ["糖尿病", "年龄"], kind="strata", digits=2, plot=False)),
        # 48 预测模型全流程（Zstats「logistic回归法预测模型」五页签）
        ("48 预测模型全流程", lambda: ks.stats.prediction_flow(
            demo, y="结局", xs=["年龄", "性别", "BMI", "CRP", "评分", "高血压"],
            categorical=["性别"], strata=["结局"], ratio=0.6, test_ratio=0.2,
            seed=1234, p_enter=0.10, digits=2)),
        # 49 纵向轨迹模型（LCGA）
        ("50 纵向轨迹模型", lambda: ks.stats.trajectory_lcga(
            long_df, y="评分", time="随访月", subject="患者编号",
            k_range=(2, 3), degree=1, plot=True)),
        # 51 Cox 预测模型全流程（「Cox回归法预测模型」五页签）
        ("51 Cox预测模型全流程", lambda: ks.stats.cox_prediction_flow(
            demo, time="随访月", event="结局",
            xs=["年龄", "性别", "BMI", "CRP", "评分"],
            categorical=["性别"], strata=["结局"], ratio=0.6, test_ratio=0.2,
            seed=1234, p_enter=0.10, times=(12, 24, 36), n_boot=100, digits=2)),
    ]

    ok, fail = 0, []
    for name, fn in tasks:
        try:
            r = fn()
            metrics = {k: v for k, v in list(r.metrics.items())[:3]}
            print(f"[OK] {name:<18} {metrics}")
            print(f"     → {r.run.dir}")
            ok += 1
        except Exception as exc:  # 单项失败不阻断其余演示
            fail.append((name, type(exc).__name__, str(exc)[:120]))
            print(f"[FAIL] {name}: {type(exc).__name__}: {exc}")

    print("-" * 70)
    print(f"{ok}/{len(tasks)} 项完成")
    for name, kind, msg in fail:
        print(f"  - {name}: {kind}: {msg}")
    return 0 if not fail else 1


if __name__ == "__main__":
    raise SystemExit(main())
