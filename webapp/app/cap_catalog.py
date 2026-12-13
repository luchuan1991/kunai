"""能力目录（前端表单 schema）：把 193 个命令的签名翻译成「医生能填的表单」。

三层处理
--------
1. **来源**：``python -m kunai_std.cap_dump`` 在有 torch 的解释器里导出签名（含适配器），
   结果缓存到 ``var/cap_dump.json``；registry 文件变更时自动重建。
2. **语义化**：函数签名里 ``by``/``outcome`` 这类名字医生看不懂，这里加中文标签、
   下拉选项与分组（基础 / 进阶），并识别「数据路径 / 列名 / 多列」三种角色。
3. **纠偏**：``coerce`` 把前端字符串转成函数注解要求的类型，并夹紧上下限。

刻意不做的事：不猜业务含义。没有登记标签的参数用原名显示，宁丑不错。
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

from .stats_examples import STATS_EXAMPLES

# 每条能力线从同一份目录选择一个可以直接打开的本地示例。
LINE_EXAMPLES = {
    "kunai_std.ml.split:split_cohort": {
        "data": "data/stats/临床统计示例队列.csv", "params": {"outcome": "金标准", "seed": 42}},
    "kunai_std.longitudinal:lmm": {
        "data": "data/stats/重复测量示例.csv",
        "params": {"subject": "编号", "time": "时点", "y": "测量值", "random_slope": False}},
    "kunai_std.dynamic:build_patient_visit": {
        "data": "data/stats/计数过程示例.csv",
        "params": {"id": "编号", "time": "终止月", "features": ["炎症指数", "用药"], "outcome": "事件"}},
    "kunai_std.causal:evalue_result": {"params": {"estimate": 1.8, "ci_low": 1.2, "ci_high": 2.7}},
    "kunai_std.uncertainty:ece": {
        "data": "data/stats/验证集示例.csv", "params": {"y": "金标准", "prob": "预测概率"}},
    "kunai_std.dl.segmentation:case_metrics": {
        "params": {"pred": "data/_derived/imaging/nii/mask_01.nii.gz",
                   "gt": "data/_derived/imaging/nii_mask/img_01.nii.gz"},
        "label": "同一掩膜的一致性自检"},
    "kunai_std.llm.guard:check_outbound": {"params": {"text": "汇总模拟队列的随访次数与平均年龄。"}},
    "kunai_std.agent.skills:list_skills": {"params": {"keyword": "clinical"}},
    "kunai_std.kg.paperkit:build_graph_ui": {"params": {"source": "_data/demo/market_triples.csv"}},
    "kunai_std.radiomics.datasets:read_nifti": {"params": {"path": "data/_derived/imaging/nii/img_01.nii.gz"}},
    "kunai_std.omics:ora": {"params": {"genes": "TP53,EGFR,MYC,AKT1,CDK4,CDK6", "gene_sets": "hallmark"}},
    "kunai_std.spectra:cielab_from_rgb": {"params": {"rgb": "220,80,60"}},
    "kunai_std.drug:fingerprint": {"params": {"smiles": "CCO"}},
    "kunai_std.tcm:syndrome_score": {
        "data": "data/stats/量表条目示例.csv", "params": {"items": ["Q1", "Q2", "Q3", "Q4"]}},
    "kunai_std.solutions.catalog:list_templates": {"params": {}, "label": "列出本地方案模板"},
    "kunai_std.serving.repro:env_snapshot": {"params": {"seed": 42}, "label": "生成环境快照"},
}

WEBAPP_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = WEBAPP_DIR.parent
CACHE = WEBAPP_DIR / "var" / "cap_dump.json"
TTL = 86400

#: 数据/文件类参数：渲染成「路径 / 上传」输入
DATA_PARAMS = {
    "data", "data_dir", "data_path", "file", "csv", "path", "root", "image", "mask",
    "checkpoint", "model_path", "triples", "clinical", "signature", "bulk", "src", "dst",
    "out", "out_dir", "out_csv", "out_png", "val_dir", "cases", "split", "labels", "tree",
    "pairs", "traces", "index_dir", "images", "masks", "genome", "annotation", "db",
}
#: 单列参数：从上传数据的列名里选
COLUMN_PARAMS = {
    "by", "group", "time", "event", "outcome", "label", "treat", "exposure", "center",
    "cluster", "test_center", "by_center", "strata", "subject", "id_col", "time_col",
    "event_col", "group_col", "y", "x", "target", "status", "endpoint", "visit", "arm",
    "score", "pred", "pred_col", "risk", "marker", "cut", "mediator", "instrument",
}
#: 入口级类型覆盖：同名参数在不同命令里类型不同（missing 在 describe 是填补方式字符串，
#: 在 batch/quant 是"是否报告缺失"的布尔），全局 ENUMS 会把布尔渲染成填补方式下拉，
#: 选什么都变成 False —— 必须按入口改类型
ENTRY_TYPES: dict[tuple[str, str], str] = {
    ("kunai_std.stats.logistic_reg:logistic_regression", "export"): "text",
    # offset 是"用哪一列做暴露量"，不是自由文本；当文本框会让人手打列名
    ("kunai_std.stats.poisson:poisson_regression", "offset"): "column",
    ("kunai_std.stats.predflow:cox_prediction_flow", "times"): "text",
    ("kunai_std.stats.ph:cox_counting", "start"): "column",
    ("kunai_std.stats.ph:cox_counting", "stop"): "column",
    ("kunai_std.stats.ph:cox_counting", "id_col"): "column",
    # cases 在多数命令里是"病例表路径"，但率标准化里是"病例数列"，必须按入口改回列
    ("kunai_std.stats.standardize:rate_standardization", "cases"): "column",
    ("kunai_std.stats.standardize:rate_standardization", "population"): "column",
    ("kunai_std.stats.trial:change_analysis", "baseline"): "columns",
    ("kunai_std.stats.trial:prepost_analysis", "baseline"): "columns",
    ("kunai_std.stats.trial:prepost_analysis", "followup"): "columns",
    ("kunai_std.stats.rates:one_proportion_ci", "var"): "column",
    # level 是"只算哪个水平"（如 Cured TB），不是数值，按 int 渲染根本填不进去
    ("kunai_std.stats.rates:one_proportion_ci", "level"): "text",
    ("kunai_std.stats.compare:batch_compare", "missing"): "bool",
    ("kunai_std.stats.compare:quant_compare", "missing"): "bool",
    # km 的 colors 是十六进制颜色表，不是"按哪一列分组上色"。全局 COLUMNS_PARAMS
    # 里有 colors，不覆盖就会渲染成数据列多选，选完颜色直接变成列名报错
    ("kunai_std.stats.km:km_analysis", "colors"): "text",
    # 诊断试验的 gold（金标准列）与 test（检验指标列）都是数据列。test 尤其危险：
    # 全局 ENUMS["test"] 是统计检验方法（t/mw/chi2…），不覆盖就渲染成那个下拉，
    # 选完必然报"列不存在"，这个入口等于点不通
    ("kunai_std.stats.diagnostic:diagnostic_test", "gold"): "column",
    ("kunai_std.stats.diagnostic:diagnostic_test", "test"): "column",
    # AUC 比较的 models 是"要比较的几列"，但全局 RAW_TEXT_PARAMS 里有 models
    # （多模型策略的嵌套写法），不覆盖会变成自由文本框
    ("kunai_std.stats.diagnostic:auc_compare", "models"): "columns",
    ("kunai_std.stats.diagnostic:auc_compare", "reference"): "column",
    ("kunai_std.stats.diagnostic:auc_compare", "outcome"): "column",
    # 校准度的 p 是"预测概率列"。参数名只有一个字母，全局不登记就被渲染成
    # 自由文本框，医生得手打列名，打错就是"列不存在"
    ("kunai_std.stats.calibration:calibration_binary", "p"): "column",
    ("kunai_std.stats.calibration:calibration_binary", "y"): "column",
    ("kunai_std.stats.prediction:dca", "models"): "columns",
    ("kunai_std.stats.prediction:dca", "outcome"): "column",
    # knots 允许 "auto"；按 int 渲染时前端只让填数字，选不了自动
    ("kunai_std.stats.trend:rcs_analysis", "knots"): "text",
    # breakpoints 是候选切点（如 3,4,5），全局 COLUMNS_PARAMS 会把 breakpoints 当数据列
    ("kunai_std.stats.threshold:threshold_analysis", "breakpoints"): "text",
    # NRI 的两个预测概率列原来按 text 渲染，医生要手打列名；而且函数只吃数列，
    # 网页传列名必报 "could not convert string to float"
    ("kunai_std.stats.nri_idi:nri_idi", "p_old"): "column",
    # limits 是"两个分位点"，不是数据列；按 tuple 渲染会被当成数据列多选
    ("kunai_std.stats.missing:winsorize_report", "limits"): "text",
    ("kunai_std.stats.nri_idi:nri_idi", "p_new"): "column",
    # scores 是"各水平的得分数字串"（1,2,3），不是数据列
    ("kunai_std.stats.trend:linear_trend", "scores"): "text",
    ("kunai_std.stats.prediction:nomogram", "y"): "column",
    ("kunai_std.stats.psm:psm", "treat"): "column",
    ("kunai_std.causal:iptw_result", "treat"): "column",
    ("kunai_std.causal:iptw_result", "outcome"): "column",
    # E-value 的 label 只是图注里的说明文字，不是数据列；不覆盖会被渲染成
    # 数据列下拉，还会把整页变成"必须上传数据"
    ("kunai_std.causal:evalue_result", "label"): "text",
    # ---- 数据操作（dataops）：一个入口 12 种动作，参数语义随动作变 ----
    # action 原本按文本框渲染且必填，医生不知道该往里写什么，这个入口等于点不通
    ("kunai_std.stats.dataops:dataops", "action"): "select",
    ("kunai_std.stats.dataops:dataops", "method"): "select",
    ("kunai_std.stats.dataops:dataops", "percent"): "select",
    # col / names_from / values_from 都是"哪一列"，必须是数据列下拉
    ("kunai_std.stats.dataops:dataops", "col"): "column",
    ("kunai_std.stats.dataops:dataops", "names_from"): "column",
    ("kunai_std.stats.dataops:dataops", "values_from"): "column",
    # 这三个注解是 list/tuple，会被判成"数据列多选"，医生只能在列名里挑数字
    ("kunai_std.stats.dataops:dataops", "bins"): "text",
    ("kunai_std.stats.dataops:dataops", "labels"): "text",
    ("kunai_std.stats.dataops:dataops", "funcs"): "text",
    # ---- 语义是"哪一列"、但注解不是 str 的参数（前端必须给下拉） ----
    # 这些入口签名收的是 Series / ndarray，前端只能选列名；cap_driver 会把
    # 列名换成该列数据。不覆盖就渲染成文本框，医生得手打列名，打错即报错。
    ("kunai_std.stats.prediction:prediction_model", "prob"): "column",
    # 模型验证要两份**同构数据**：train/valid 填的是文件路径，不是数据列。
    # test 更是第三份外部数据——此前被全局 ENUMS["test"]（检验方法列表）接管，
    # 下拉里是 auto/t/welch…，选中就把 "auto" 当文件名去读队列，报错也看不懂
    ("kunai_std.stats.predflow:validate_prediction", "train"): "data",
    ("kunai_std.stats.predflow:validate_prediction", "valid"): "data",
    ("kunai_std.stats.predflow:validate_prediction", "test"): "data",
    ("kunai_std.ml.evaluate:evaluate_binary", "y_true"): "column",
    ("kunai_std.ml.evaluate:evaluate_binary", "prob"): "column",
    ("kunai_std.ml.fusion:fuse_views", "y_ref"): "column",
    # 融合的两个打分矩阵是 CSV 文件：原来按文本渲染，用户填路径后函数只会把它
    # 当矩阵去 float()，报 "could not convert string to float: 'data/…csv'"
    ("kunai_std.ml.fusion:fuse_views", "scores_ref"): "data",
    ("kunai_std.ml.fusion:fuse_views", "scores_test"): "data",
    # 按时间段拆分：by_time 是时间列名，不是自由文本
    ("kunai_std.ml.split:split_cohort", "by_time"): "column",
    # 分割评价：两个掩膜都是文件
    ("kunai_std.dl.segmentation:case_metrics", "pred"): "data",
    ("kunai_std.dl.segmentation:case_metrics", "gt"): "data",
    ("kunai_std.causal.mr:multivariable_ivw", "bx"): "column",
    ("kunai_std.causal.mr:multivariable_ivw", "sx"): "column",
    ("kunai_std.causal.mr:multivariable_ivw", "sy"): "column",
    ("kunai_std.uncertainty:ece", "prob"): "column",
    ("kunai_std.uncertainty:split_conformal", "y_cal"): "column",
    ("kunai_std.uncertainty:split_conformal", "prob_cal"): "column",
    ("kunai_std.uncertainty:split_conformal", "prob_test"): "column",
    ("kunai_std.uncertainty:temperature_scale", "logits"): "column",
    ("kunai_std.uncertainty:risk_coverage", "prob"): "column",
    # 注解是 str、函数内部 df[列名] 的（本来就该给下拉，之前按文本框渲染）
    ("kunai_std.stats.survey:survey_regression", "weight"): "column",
    # 配对检验的前后列是数据列，按文本框渲染要手打列名
    ("kunai_std.stats.hypothesis:hypothesis_test", "before"): "column",
    ("kunai_std.stats.hypothesis:hypothesis_test", "after"): "column",
    ("kunai_std.stats.diagnostic:agreement", "test1"): "column",
    ("kunai_std.stats.diagnostic:agreement", "test2"): "column",
    ("kunai_std.causal:did", "post"): "column",
    ("kunai_std.causal:mediation", "m"): "column",
    ("kunai_std.dynamic:build_patient_visit", "id"): "column",
    ("kunai_std.dynamic:dynamic_eval", "id"): "column",
    ("kunai_std.dynamic:multi_definition", "id"): "column",
    ("kunai_std.dynamic:joint_model", "id"): "column",
    ("kunai_std.dynamic:joint_model", "time_long"): "column",
    ("kunai_std.dynamic:joint_model", "time_surv"): "column",
    ("kunai_std.viz.shapes:barh", "value"): "column",
    ("kunai_std.viz.shapes:matrix_stack", "stack"): "column",
    ("kunai_std.viz.shapes:matrix_stack", "xgroup"): "column",
    ("kunai_std.viz.shapes:facet_stack_line", "series"): "column",
    ("kunai_std.viz.shapes:facet_stack_line", "panel"): "column",
    ("kunai_std.viz.shapes:facet_stack_line", "value"): "column",
    ("kunai_std.viz.shapes:lollipop", "value"): "column",
    # Meta 分析：研究标签与效应量都是列名，之前渲染成文本框（要手打列名）；
    # measure 是枚举（OR/RR/HR…），不改成 select 会被当自由文本
    ("kunai_std.stats.meta:meta_analysis", "study"): "column",
    ("kunai_std.stats.meta:meta_analysis", "effect"): "column",
    ("kunai_std.stats.meta:meta_analysis", "se"): "column",
    ("kunai_std.stats.meta:meta_analysis", "ci_low"): "column",
    ("kunai_std.stats.meta:meta_analysis", "ci_high"): "column",
    ("kunai_std.stats.meta:meta_analysis", "measure"): "select",
    ("kunai_std.stats.meta_bias:meta_bias", "study"): "column",
    ("kunai_std.stats.meta_bias:meta_bias", "effect"): "column",
    ("kunai_std.stats.meta_bias:meta_bias", "se"): "column",
    ("kunai_std.stats.meta_bias:meta_bias", "ci_low"): "column",
    ("kunai_std.stats.meta_bias:meta_bias", "ci_high"): "column",
    ("kunai_std.stats.meta_bias:meta_bias", "measure"): "select",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "study"): "column",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "effect"): "column",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "se"): "column",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "ci_low"): "column",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "ci_high"): "column",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "subgroup"): "column",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "measure"): "select",
    ("kunai_std.stats.nma:network_meta", "study"): "column",
    ("kunai_std.stats.nma:network_meta", "treat1"): "column",
    ("kunai_std.stats.nma:network_meta", "treat2"): "column",
    ("kunai_std.stats.nma:network_meta", "effect"): "column",
    ("kunai_std.stats.nma:network_meta", "se"): "column",
    ("kunai_std.stats.nma:network_meta", "ci_low"): "column",
    ("kunai_std.stats.nma:network_meta", "ci_high"): "column",
    ("kunai_std.stats.nma:network_meta", "measure"): "select",
    # LLM 评测：文档写的是"模型输出列与参考答案列"，确实都是列名。
    # 按文本渲染时医生要手打列名，打错就是 KeyError
    ("kunai_std.llm.evaluate:evaluate_llm", "output"): "column",
    ("kunai_std.llm.evaluate:evaluate_llm", "reference"): "column",
    ("kunai_std.llm.evaluate:evaluate_llm", "model"): "column",
    ("kunai_std.llm.evaluate:evaluate_llm", "case"): "column",
    ("kunai_std.llm.evaluate:evaluate_llm", "score"): "column",
    ("kunai_std.llm.evaluate:evaluate_llm", "task"): "select",
    # 光谱 PLS：X 是所有波长列，y 是待预测的理化指标列
    ("kunai_std.spectra:plsr", "X"): "columns",
    ("kunai_std.spectra:plsr", "y"): "column",
    # ---- 图谱与组学：这些参数要的是"文件路径"，不是数据列 ----
    # graph 是 graph.jsonl，ranks 是两列排序表；渲染成数据列下拉就完全选不出来
    ("kunai_std.kg.query:query", "graph"): "data",
    ("kunai_std.kg.graphrag:graph_answer", "graph"): "data",
    ("kunai_std.omics:gsea_preranked", "ranks"): "data",
    # target 是"终点实体名"（字符串），被推断成数据列后会渲染成列下拉，选不出实体
    ("kunai_std.kg.query:query", "target"): "text",
    # ---- 临床统计：注解是 list/tuple，但语义不是"数据列多选" ----
    # 轨迹模型的 k_range 是"候选组数区间 2,4"；渲染成列多选后只能在列名里挑，
    # 选什么都变成"候选组数不是整数"，这个入口等于点不通
    ("kunai_std.stats.trajectory:trajectory_lcga", "k_range"): "text",
    # split_dataset 的 labels 是"已给定的划分标签"（一列或列表），不是要分析的变量
    ("kunai_std.stats.predflow:split_dataset", "labels"): "text",
    # 评价时点：12,36,60（月），不是数据列
    ("kunai_std.stats.predflow:fit_cox_prediction", "times"): "text",
    ("kunai_std.stats.nomogram_plus:nomogram_cox", "times"): "text",
    ("kunai_std.adapters:cox_pred_val", "times"): "text",
    # 森林图：rows 是一份"结果表"（csv/xlsx，含 label/est/lo/hi），
    # label 是输出文件名、marker 是点形状，三者都不是数据列
    ("kunai_std.stats.forest:forest_plot_report", "rows"): "data",
    ("kunai_std.stats.forest:forest_plot_report", "label"): "text",
    ("kunai_std.stats.forest:forest_plot_report", "marker"): "text",
    # PSM 后回归/生存吃的是"上一步导出的匹配数据"（文件），不是当前表的列
    ("kunai_std.stats.psm_flow:psm_regression", "matched"): "data",
    ("kunai_std.stats.psm_flow:psm_survival", "matched"): "data",
    # 复杂抽样（R survey）：weight / psu 收的是"列名"，但注解是 str，
    # 不覆盖就渲染成文本框，医生得手打列名，打错即报"列不存在"
    ("kunai_std.stats.r_advanced:r_survey_describe", "weight"): "column",
    ("kunai_std.stats.r_advanced:r_survey_describe", "psu"): "column",
    ("kunai_std.stats.r_advanced:r_survey_glm", "weight"): "column",
    ("kunai_std.stats.r_advanced:r_survey_glm", "psu"): "column",
    # metafor 的 yi/vi/se/study 都是列名；不覆盖会渲染成文本框，且整个页面
    # 因为"没有列角色参数"而不显示数据选择栏，用户根本选不到表
    ("kunai_std.stats.r_advanced:r_meta", "yi"): "column",
    ("kunai_std.stats.r_advanced:r_meta", "vi"): "column",
    ("kunai_std.stats.r_advanced:r_meta", "se"): "column",
    ("kunai_std.stats.r_advanced:r_meta", "study"): "column",
    # DCA 的 thresholds 是"起始/终止/步长"三个数，不是数据列
    ("kunai_std.stats.r_advanced:r_dca", "thresholds"): "text",
}

#: 语义是"一对数字/一串数字"的参数（轴范围、P 值坐标、风险表时点）。
#: 它们的注解是 tuple[float, float] / list[float]，会被下面按 list/tuple 判成
#: 数据列多选 —— 医生只能在列名里挑，填不进 0.02,0.06 这种坐标。
NUMERIC_LIST_PARAMS = {"xlim", "ylim", "p_xy", "risk_breaks", "xticks", "yticks",
                       "vlines", "hlines", "cuts"}

#: 少数入口的 ``models`` 真的是"要选几列"（不是模型名清单），必须放行到表单里
MODELS_AS_COLUMNS = {"kunai_std.stats.multimodel:multi_model_strategy",
                     "kunai_std.stats.diagnostic:auc_compare",
                     "kunai_std.stats.prediction:dca"}

#: 输入框示例（占位符）：格式特殊的参数，光有说明不如直接把示例填在框里。
#: 键可以是参数名（全局），也可以是 ``(entry, 参数名)``（仅该入口生效）——
#: 同一个参数名在不同入口含义不同时必须用后者：``bins`` 在数据操作里是
#: 分箱边界（0,18,45,60），在校准曲线里却是"分几组"（10），共用一条示例必误导。
PLACEHOLDERS: dict[str | tuple[str, str], str] = {
    "models": "如 blood_Mn | blood_Mn,blood_V",
    "plots": "如 hist,box,qq",
    "formats": "如 docx,html,csv",
    "export": "如 word,excel",
    "on": "如 受访者编码,year",
    "std_pop": '如 {"0-14":3000,"15-64":20000}',
    "param_grid": '如 {"C":[0.1,1],"n_estimators":[200]}',
    "p_xy": "如 0.02,0.06",
    "risk_breaks": "如 0,12,24,36,48（留空自动取整刻度）",
    "xlim": "如 0,48",
    "ylim": "如 0,1.02",
    "colors": "如 #3B6FD4,#D4537E,#2FA39A",
}

#: 数据操作（dataops）是"一个入口 12 种动作"，同一个参数在不同动作下含义完全不同。
#: 一屏摆 14 个输入框、其中 9 个与本动作无关，医生根本不知道该填哪几个，
#: 所以按动作只显示相关参数（action 本身永远显示）。
_DATAOPS_SHOW_FOR: dict[str, list[str] | None] = {
    "action": None,                      # 永远显示
    "col": ["freq", "crosstab", "recode", "cut"],
    "by": ["freq", "crosstab", "aggregate", "sort"],
    "vars": ["profile", "aggregate", "reshape_long", "standardize", "duplicates"],
    "percent": ["freq", "crosstab"],
    "id_vars": ["reshape_long", "reshape_wide"],
    "names_from": ["reshape_wide"],
    "values_from": ["reshape_wide"],
    "bins": ["cut"],
    "labels": ["cut"],
    "mapping": ["recode"],
    "funcs": ["aggregate"],
    "method": ["standardize"],
    "expr": ["filter"],
}

#: 数据操作入口：归一化的动作名（前端 select 选项由 ENUM_BY_ENTRY 提供）
DATAOPS_ENTRY = "kunai_std.stats.dataops:dataops"
SAMPLESIZE_ENTRY = "kunai_std.stats.samplesize:sample_size"

#: 样本量计算：14 种设计共用一组参数框，按 kind 只显示相关的几个
_SAMPLESIZE_SHOW_FOR: dict[str, list[str] | None] = {
    "kind": None,
    "p1": ["proportions", "noninferiority"],
    "p2": ["proportions", "noninferiority"],
    "p": ["one_proportion"],
    "delta": ["means"],
    "sd": ["means"],
    "hr": ["survival", "cox_total"],
    "ratio": ["proportions", "means"],
    "sensitivity": ["diagnostic"],
    "specificity": ["diagnostic"],
    "precision": ["one_proportion", "one_mean", "diagnostic"],
    "power": None,          # 多数设计都要，始终显示
    "alpha": None,
    "params": None,         # JSON 兜底，始终显示
}

#: 假设检验：不同 kind 要填的列完全不同（两组比较用 y+group、配对用 before+after、
#: 卡方用 x+group）。全摆出来时医生常把 y 填进卡方，报错也不说清该填哪个。
_HYPOTHESIS_SHOW_FOR: dict[str, list[str] | None] = {
    "kind": None,
    "y": ["t1", "t2", "mw", "variance", "anova"],
    "group": ["t2", "mw", "variance", "anova", "chi2"],
    "x": ["chi2"],
    "before": ["paired", "wilcoxon", "mcnemar"],
    "after": ["paired", "wilcoxon", "mcnemar"],
    "mu": ["t1"],
    "method": None,
    "alpha": None,
    "alternative": None,
    "digits": None,
    "equal_var": ["t2"],
    "exact": None,
    "margin": None,
    "posthoc_method": ["anova"],
    "p_adjust": None,
    "plot": None,
    "export": None,
}

SHOW_FOR_BY_ENTRY: dict[str, dict[str, list[str] | None]] = {
    DATAOPS_ENTRY: _DATAOPS_SHOW_FOR,
    SAMPLESIZE_ENTRY: _SAMPLESIZE_SHOW_FOR,
    "kunai_std.stats.hypothesis:hypothesis_test": _HYPOTHESIS_SHOW_FOR,
}

PLACEHOLDERS.update({
    (DATAOPS_ENTRY, "bins"): "如 0,18,45,60,200",
    (DATAOPS_ENTRY, "labels"): "如 <18,18-44,45-59,60+",
    (DATAOPS_ENTRY, "funcs"): "如 mean,std,median",
    (DATAOPS_ENTRY, "mapping"): "如 1=男,2=女（也可写 {\"1\":\"男\",\"2\":\"女\"}）",
    (DATAOPS_ENTRY, "expr"): "如 年龄 >= 18 and 性别 == '男'",
    (DATAOPS_ENTRY, "id_vars"): "重复测量时选患者 ID",
    ("kunai_std.ml.fusion:fuse_views", "scores_ref"): "如 data/ml_demo/views_ref.csv",
    ("kunai_std.ml.fusion:fuse_views", "scores_test"): "如 data/ml_demo/views_test.csv（可留空）",
    ("kunai_std.adapters:dl_gradcam", "mask"): "如 data/dl_demo/cam_eval/masks/case01.png（可留空）",
    ("kunai_std.adapters:dl_gradcam", "size"): "如 224（64 时特征图只有 2×2，无法定位）",
    ("kunai_std.dl.segmentation:case_metrics", "pred"): "如 _outputs/分割/case01_pred.nii.gz",
    ("kunai_std.dl.segmentation:case_metrics", "gt"): "如 data/dl_demo/seg/masks/case01.nii.gz",
    ("kunai_std.dl.segmentation:case_metrics", "spacing"): "如 1,1,2.5（层厚不均时必填）",
    ("kunai_std.ml.workflow:run_ml_workflow", "positive"): "如 1（留空自动取较大的那类）",
    ("kunai_std.stats.predflow:validate_prediction", "train"): "如 data/pred_demo/train.csv",
    ("kunai_std.stats.predflow:validate_prediction", "valid"): "如 data/pred_demo/valid.csv",
    ("kunai_std.stats.predflow:validate_prediction", "test"): "如 data/pred_demo/external.csv（可留空）",
    (SAMPLESIZE_ENTRY, "params"): '如 {"r":0.3} 或 {"p0":0.2,"odds_ratio":2.0}',
    # ---- 文件与结构化输入：示例直接写在框里，省得猜格式 ----
    ("kunai_std.kg.query:query", "graph"): "如 data/kg_demo/graph.jsonl",
    ("kunai_std.kg.graphrag:graph_answer", "graph"): "如 data/kg_demo/graph.jsonl",
    ("kunai_std.omics:gsea_preranked", "ranks"): "如 data/omics_demo/ranks.csv（两列：基因, logFC）",
    ("kunai_std.omics:ora", "genes"): "如 data/omics_demo/deg_genes.txt 或 TP53,EGFR,MYC",
    ("kunai_std.omics:ora", "gene_sets"): "如 hallmark（或 kegg / go_bp / 自定义 xxx.gmt）",
    ("kunai_std.omics:gsea_preranked", "gene_sets"): "如 hallmark（或 kegg / go_bp / 自定义 xxx.gmt）",
    ("kunai_std.omics:ssgsea_lite", "gene_sets"): "如 hallmark（或 kegg / go_bp / 自定义 xxx.gmt）",
    ("kunai_std.stats.r_advanced:r_cfa_ordinal", "structure"): '如 {"F1":["q1","q2","q3"],"F2":["q4","q5"]}',
    ("kunai_std.radiomics.roi:multi_region", "spacing"): "如 1,1,1（mm）",
    ("kunai_std.spectra:cielab_from_rgb", "rgb"): "如 220,80,60",
    ("kunai_std.tcm:pulse_features", "wave"): "如 0.1,0.4,0.7,0.5（等间隔采样点）",
})

#: 下拉选项的中文显示名（value 仍是英文 key，提交不变）：
#: 数据操作的动作名是程序标识，直接摆 "profile/freq/crosstab" 给临床医生等于没写说明
CHOICE_LABELS: dict[tuple[str, str, str], str] = {
    (DATAOPS_ENTRY, "action", "profile"): "变量概览（类型/缺失/偏度）",
    (DATAOPS_ENTRY, "action", "freq"): "频数表（计数+构成比）",
    (DATAOPS_ENTRY, "action", "crosstab"): "行列联表（交叉构成）",
    (DATAOPS_ENTRY, "action", "aggregate"): "分组汇总（均值/中位数）",
    (DATAOPS_ENTRY, "action", "reshape_long"): "宽转长（重复测量整理）",
    (DATAOPS_ENTRY, "action", "reshape_wide"): "长转宽（一个时点一列）",
    (DATAOPS_ENTRY, "action", "recode"): "重编码（1/2 → 男/女）",
    (DATAOPS_ENTRY, "action", "cut"): "连续变量分箱（年龄→年龄段）",
    (DATAOPS_ENTRY, "action", "standardize"): "标准化（z / min-max / robust）",
    (DATAOPS_ENTRY, "action", "filter"): "条件筛选（按表达式取子集）",
    (DATAOPS_ENTRY, "action", "duplicates"): "查重（重复入组核查）",
    (DATAOPS_ENTRY, "action", "sort"): "排序",
    (DATAOPS_ENTRY, "method", "z"): "z 分数（减均值除标准差）",
    (DATAOPS_ENTRY, "method", "minmax"): "min-max（压到 0–1）",
    (DATAOPS_ENTRY, "method", "robust"): "robust（减中位数除 IQR）",
    (DATAOPS_ENTRY, "percent", "column"): "按列（组内构成）",
    (DATAOPS_ENTRY, "percent", "row"): "按行（各水平的组间分布）",
    (DATAOPS_ENTRY, "percent", "total"): "占总合计",
    ("kunai_std.stats.correlation:corr_matrix", "method", "pearson"): "Pearson（线性相关）",
    ("kunai_std.stats.correlation:corr_matrix", "method", "spearman"): "Spearman（秩相关）",
    ("kunai_std.stats.correlation:corr_matrix", "method", "kendall"): "Kendall τ",
    ("kunai_std.stats.correlation:scatter_correlation", "method", "pearson"): "Pearson（线性相关）",
    ("kunai_std.stats.correlation:scatter_correlation", "method", "spearman"): "Spearman（秩相关）",
    ("kunai_std.stats.correlation:scatter_correlation", "method", "kendall"): "Kendall τ",
    ("kunai_std.stats.cluster:cluster_analysis", "method", "kmeans"): "K-means",
    ("kunai_std.stats.cluster:cluster_analysis", "method", "hclust"): "层次聚类（Ward）",
    ("kunai_std.stats.cluster:cluster_analysis", "method", "pam"): "PAM（对离群值稳健）",
    ("kunai_std.stats.discriminant:discriminant_analysis", "method", "lda"): "线性判别 LDA",
    ("kunai_std.stats.discriminant:discriminant_analysis", "method", "qda"): "二次判别 QDA",
    ("kunai_std.stats.discriminant:discriminant_analysis", "method", "nb"): "朴素贝叶斯",
}

#: Meta 族共用同一组合义（4 个入口 × 6 种测量 × 2 种模型），逐个手写容易漏
_META_ENTRIES = ("kunai_std.stats.meta:meta_analysis",
                 "kunai_std.stats.meta_bias:meta_bias",
                 "kunai_std.stats.meta_bias:meta_sensitivity",
                 "kunai_std.stats.nma:network_meta")
for _e in _META_ENTRIES:
    CHOICE_LABELS.update({
        (_e, "measure", "OR"): "OR（比值比，对数合并）",
        (_e, "measure", "RR"): "RR（相对危险度，对数合并）",
        (_e, "measure", "HR"): "HR（风险比，对数合并）",
        (_e, "measure", "IRR"): "IRR（发生率比，对数合并）",
        (_e, "measure", "MD"): "MD（均数差，原尺度）",
        (_e, "measure", "SMD"): "SMD（标准化均数差，原尺度）",
        (_e, "model", "random"): "随机效应（推荐）",
        (_e, "model", "fixed"): "固定效应",
    })

CHOICE_LABELS.update({
    (SAMPLESIZE_ENTRY, "kind", "proportions"): "两组率比较",
    (SAMPLESIZE_ENTRY, "kind", "means"): "两组均数比较",
    (SAMPLESIZE_ENTRY, "kind", "one_proportion"): "单组率估计（横断面）",
    (SAMPLESIZE_ENTRY, "kind", "one_mean"): "单组均数估计",
    (SAMPLESIZE_ENTRY, "kind", "correlation"): "相关系数（r）",
    (SAMPLESIZE_ENTRY, "kind", "case_control"): "病例对照（OR）",
    (SAMPLESIZE_ENTRY, "kind", "noninferiority"): "非劣效试验",
    (SAMPLESIZE_ENTRY, "kind", "survival"): "生存分析（事件数）",
    (SAMPLESIZE_ENTRY, "kind", "diagnostic"): "诊断准确性",
    (SAMPLESIZE_ENTRY, "kind", "one_proportion_test"): "单组率检验",
    (SAMPLESIZE_ENTRY, "kind", "one_mean_test"): "单组均数检验",
    (SAMPLESIZE_ENTRY, "kind", "cox_total"): "生存分析（总样本量）",
    (SAMPLESIZE_ENTRY, "kind", "prediction"): "预测模型（Riley 法）",
    (SAMPLESIZE_ENTRY, "kind", "epv"): "EPV 经验法则",
})

#: 逐步回归方向（全流程 / 训练集筛选 / Cox 全流程三处共用同一组合义）
for _e in ("kunai_std.stats.predflow:prediction_flow",
           "kunai_std.stats.predflow:cox_prediction_flow",
           "kunai_std.stats.predflow:train_screen",
           "kunai_std.stats.logistic_reg:logistic_regression"):
    CHOICE_LABELS.update({
        (_e, "stepwise", "none"): "不逐步（仅按单因素 P 值入选）",
        (_e, "stepwise", "forward"): "前进法",
        (_e, "stepwise", "backward"): "后退法",
        (_e, "stepwise", "both"): "双向逐步",
        (_e, "stepwise", "p"): "按 AIC 逐步",
    })

#: 需要"第二份数据"的入口：前端要渲染第二个上传位，否则命令永远缺参数
SECOND_DATA_ENTRIES = {"kunai_std.adapters:stats_merge",
                       "kunai_std.adapters:cox_pred_val"}

#: 看起来是 list[str]、但语义是"固定选项集合"的参数：
#: 前端必须给成文本框（逗号分隔），不能渲染成数据列多选
LIST_TEXT_PARAMS = {"plots", "formats"}

#: 原样交给函数的文本参数（函数自己解析分隔符）：
#: 嵌套列表如多模型策略的分层协变量，按逗号拆会破坏 "A,B | C,D" 的分层结构
RAW_TEXT_PARAMS = {"models"}

#: 多列参数：多选
COLUMNS_PARAMS = {
    "features", "covariates", "vars", "nonnormal", "categorical", "items", "columns",
    "adjust", "confounders", "mediators", "exposures", "fixed", "random", "outcomes",
    "xs", "x_vars", "y_vars", "labels", "levels", "colors",
}
#: 参数中文名（没有登记的显示原名）
LABELS = {
    "by": "分组变量", "vars": "分析变量", "nonnormal": "按非正态处理的变量",
    "group": "分组变量", "outcome": "结局变量", "features": "特征/自变量", "time": "随访时间", "event": "事件指示",
    "covariates": "协变量", "categorical": "分类变量", "test_size": "验证集比例",
    "cv": "交叉验证折数", "missing": "缺失值处理", "model": "模型", "digits": "保留小数位",
    "alpha": "显著性水平", "p1": "组1率/值", "p2": "组2率/值", "power": "把握度",
    "ratio": "组间比例", "delta": "预期差值", "sd": "标准差", "margin": "非劣效界值",
    "r": "预期相关系数", "hr": "预期风险比", "auc": "预期 AUC", "prevalence": "患病率",
    "sensitivity": "灵敏度", "specificity": "特异度", "precision": "精度(半宽)",
    "n_boot": "Bootstrap 次数", "seed": "随机种子", "device": "运行设备",
    "top_k": "三法保留特征数", "positive": "阳性取值（结局里的事件类）",
    "plots": "出图类型（hist / box / qq，逗号分隔）",
    "from_run": "从运行记录取表（填 run_id，留空则用上传的数据）",
    "table_key": "取哪张表（如 table1，留空自动优先 table1）",
    "basename": "输出文件名（不含扩展名）",
    "note": "表注（缩略语 / 检验方法 / P 值记号）",
    "font_size_pt": "字号（pt，默认 10.5）",
    "title": "表题（表上方那一行）",
    "out_dir": "输出目录（留空=运行目录/tables）",
    "before": "前测列（配对检验用）", "after": "后测列（配对检验用）",
    "equal_var": "假定方差齐（勾选=等方差 t 检验）",
    "exact": "精确检验（小样本，二分类/秩和）",
    "posthoc_method": "事后比较方法（tukey / bonf / dunn）",
    "p_adjust": "多重比较校正（none / holm / bh）",
    "alpha": "显著性水平", "alternative": "单双侧", "digits": "保留小数位",
    "margin": "非劣效界值",
    "epochs": "训练轮数", "batch_size": "批大小", "lr": "学习率", "size": "图像边长",
    "backbone": "主干网络", "pretrained": "使用预训练权重", "amp": "混合精度",
    "patience": "早停耐心", "in_channels": "输入通道数", "workers": "数据加载进程",
    "attn": "注意力模块", "conv": "卷积模块", "stn": "空间变换", "augment": "增强策略",
    "data_dir": "数据目录", "val_dir": "验证集目录", "checkpoint": "模型权重",
    "root": "数据根目录", "images": "影像子目录", "masks": "掩膜子目录",
    "clinical": "临床表", "engine": "引擎", "task": "任务类型", "label": "阳性标签值",
    "max_features": "最大特征数", "normalize": "归一化", "bin_width": "灰度箱宽",
    "crop_margin": "裁剪边界(mm)", "save_preprocessed": "保存预处理结果",
    "test": "检验方法", "method": "方法", "kind": "类型", "alternative": "单双侧",
    "estimand": "估计目标", "direction": "方向", "format": "输出格式", "lang": "语言",
    "level": "置信水平", "decimals": "小数位", "k": "组数/邻居数", "q": "分位数",
    "cut": "切点", "threshold": "阈值", "strategy": "策略", "n": "样本量",
    "class_idx": "类别索引", "patch_size": "切块尺寸", "base_channels": "基础通道数",
    "depth": "网络深度", "procs": "并行进程数", "rounds": "轮数", "steps": "步数",
    "procs_num": "进程数", "holdout_node_frac": "留出新节点比例", "target_relation": "目标关系",
    "n_subject": "受试者例数", "n_case": "病例数", "bootstrap": "Bootstrap 次数",
    "looks": "中期分析次数", "half_width": "CI 半宽", "delta_event": "事件率绝对差",
    "y": "因变量", "xs": "自变量（可多选）", "x": "自变量", "plot": "出图",
    "export": "导出文件", "title": "图标题", "xlabel": "X 轴标签", "ylabel": "Y 轴标签",
    "family": "分布族", "stepwise": "逐步回归", "p_enter": "入选 P 值", "p_remove": "剔除 P 值",
    "r_code": "附 R 代码", "demo": "使用演示数据", "strata": "分层变量", "score": "评分/概率列",
    "pred": "预测值列", "dpi": "图分辨率", "n_boot": "Bootstrap 次数", "colors": "配色",
    "labels": "标签列", "levels": "水平顺序", "n_perm": "置换次数", "n_sim": "模拟次数",
    "dropout": "脱落率", "clients": "中心数", "algo": "聚合算法", "mu": "近端项系数",
    "personal_steps": "个性化步数", "softmax_steps": "softmax 优化步数",
    "irls_iters": "IRLS 轮数", "em": "字向量维度", "emb": "字向量维度", "hidden": "隐藏层维度",
    "layers": "层数", "dim": "隐层维度", "temperature": "对比温度", "ema": "EMA 动量",
    "n_local": "局部裁剪数", "steps_per_epoch": "每轮步数", "timesteps": "扩散步数",
    "base": "基础通道", "n_synth": "合成样本数", "freeze_encoder": "冻结视觉主干",
    "trainable": "可训练", "pairs": "图文对表", "traces": "轨迹表", "tree": "标签树",
    # 智能体评测三件套：列名参数一律给中文名，表单里不该出现 task_col 这种字样
    "task_col": "任务编号列", "success_col": "成功标记列", "config_col": "配置列（组别）",
    "steps_col": "步数列", "tool_ok_col": "工具调用合法列", "cost_col": "成本列",
    "error_col": "失败类型列", "category_col": "类别列", "split_col": "数据划分列",
    "reference_col": "参考答案列", "min_tasks": "最少任务数", "min_n": "最小组样本量",
    "baseline": "对照组配置名", "variant": "实验组配置名",
    "question": "任务 / 问题", "max_steps": "最大步数", "dry_run": "离线试跑（不调模型）",
    "keyword": "筛选关键词",
    "runs_dir": "运行目录（留空=最近几次）", "recent": "最近运行数",
    "limit": "每类显示上限",
    "min_dpi": "最低 dpi", "single_mm": "单栏宽(mm)", "double_mm": "双栏宽(mm)",
    "paper_title": "论文标题", "authors": "作者", "data_note": "数据可用性说明",
    "max_mb": "包体上限(MB)", "data_dir": "数据目录", "static_dir": "前端静态目录",
    "host": "监听地址", "port": "端口",
    "paths": "图片路径（逗号分隔）", "formats": "输出格式", "prefix": "文件名前缀",
    "target_dir": "输出目录（留空=运行目录/export）",
    "template": "研究设计模板", "plan": "方案文件路径", "plan_id": "方案编号（留空=用模板名）",
    "head": "头实体列", "relation": "关系列", "tail": "尾实体列", "top_n": "展示前 N 个",
    "source": "三元组表（或直接选数据文件）", "graph": "图谱文件（graph.jsonl）",
    "entity": "起始实体", "hops": "跳数", "max_triples": "最多三元组数",
    "target": "查询类型", "question_col": "问题列",
    "gold": "金标准答案列", "answer": "模型答案列", "evidence": "检索证据列",
    "gold_evidence": "金标准证据列",
    "force": "强制重跑（不用续跑）", "solution_id": "方案编号", "data": "数据文件",
}
#: 命令的展示标题。短名（eval / ablate / run）做页面 H1 时看不出是什么，
#: 只给需要的几条补中文，其余继续用短名（split、lasso 这类本身可读）。
CAP_TITLE = {
    "kunai_std.agent.loop:run_agent": "智能体会话",
    "kunai_std.agent.skills:list_skills": "技能清单",
    "kunai_std.agent.bench:trace_template": "轨迹字段模板",
    "kunai_std.agent.bench:audit_tasks": "任务集体检",
    "kunai_std.agent.bench:eval_traces": "轨迹评测",
    "kunai_std.agent.bench:ablate_test": "配对消融",
    "kunai_std.agent.train:train_router": "路由训练与归因",
    "kunai_std.serving.repro:env_snapshot": "环境与版本快照",
    "kunai_std.serving.repro:inventory": "产物清单与编号",
    "kunai_std.serving.repro:precheck": "投稿素材体检",
    "kunai_std.serving.repro:bundle": "复现包",
    "kunai_std.viz.export:export_figures": "投稿格式导出",
    "kunai_std.kg.paperkit:audit_triples": "图谱体检",
    "kunai_std.kg.paperkit:qa_eval": "问答评测",
}

#: 常用枚举（没登记的走自由文本）
ENUMS = {
    "model": ["logit_np", "logit", "rf", "gbdt", "xgb", "lgbm", "svm", "extratrees", "knn"],
    "test": ["auto", "t", "welch", "mannwhitney", "chi2", "fisher", "anova", "kruskal", "mcnemar"],
    "method": ["auto", "normal", "skew", "nonparam", "nnls", "poisson", "softmax"],
    "engine": ["auto", "numpy", "pyradiomics", "simpleitk", "nnunet", "python", "r"],
    "task": ["auto", "binary", "survival", "multiclass", "synth", "sr"],
    "kind": ["auto", "linear", "logistic", "cox", "proportions", "means", "survival", "diagnostic"],
    "algo": ["fedavg", "feddg", "grace"],
    "missing": ["median", "mean", "drop", "mode", "ffill"],
    "normalize": ["zscore", "minmax", "none"],
    "direction": ["two-sided", "greater", "less"],
    "format": ["csv", "xlsx", "docx", "html", "png", "pdf"],
    "lang": ["zh", "en"],
    "backbone": ["resnet18", "resnet50", "vit_b16", "efficientnet_b0", "densenet121"],
    "target_relation": ["作用于", "主治", "表现为", "可见"],
    "alternative": ["two-sided", "greater", "less"],
    "family": ["gaussian", "binomial", "poisson", "cox"],
    "strategy": ["none", "forward", "backward", "both"],
    # 作图专用（viz.shapes）
    "agg": ["mean", "median", "sum"],
    "err": ["se", "sd", "ci", "none"],
    "scale": ["max", "minmax", "raw"],
    # 韦恩/UpSet 的"集合定义"：高于中位数 / 非空非零
    "rule": ["gt_median", "nonzero"],
}

#: 同名参数在不同命令里含义不同，不能共用一份枚举。
#: 踩过的坑：``stats.viz`` 的 ``kind`` 是图形类型（hist/box/…），
#: 而全局 ``ENUMS["kind"]`` 是回归类型（auto/linear/cox/…），
#: 结果医生在作图页拉下拉只能看到 linear/cox，选哪个都画不出来。
ENUM_BY_ENTRY: dict[str, dict[str, list[str]]] = {
    "kunai_std.stats.competing:competing_ph": {"transform": ["km", "rank", "identity", "log"]},
    "kunai_std.stats.ph:cox_timevarying": {"tt": ["log", "identity", "sqrt"]},
    "kunai_std.stats.psm_flow:psm_km": {
        "dataset": ["both", "before", "after"],
        "median_method": ["log", "log-log", "plain", "logit", "arcsin"],
        "fmt": ["png", "pdf"],
    },
    "kunai_std.stats.km:km_analysis": {
        "median_method": ["log", "log-log", "plain", "logit", "arcsin"],
        "fmt": ["png", "pdf"],
    },
    "kunai_std.stats.competing:competing_risk": {
        "fmt": ["png", "pdf"],
    },
    "kunai_std.stats.diagnostic:diagnostic_test": {
        "rule": ["youden", "closest", "fixed"],
        "direction": ["greater", "less"],
        "fmt": ["png", "pdf"],
    },
    "kunai_std.stats.calibration:calibration_binary": {
        "fmt": ["png", "pdf"],
    },
    "kunai_std.stats.prediction:dca": {
        "fmt": ["png", "pdf"],
    },
    "kunai_std.stats.prediction:nomogram": {
        "fmt": ["png", "pdf"],
    },
    "kunai_std.stats.psm:psm": {
        "fmt": ["png", "pdf"],
    },
    "kunai_std.causal:iptw_result": {
        "estimand": ["ATE", "ATT", "ATO"],
        "fmt": ["png", "pdf"],
        # auto：有 R 用 WeightIt + svyglm，没有才回退 Python
        "engine": ["auto", "r", "python"],
    },
    "kunai_std.causal:evalue_result": {
        "measure": ["RR", "OR", "HR"],
        "fmt": ["png", "pdf"],
    },
    "kunai_std.causal:iv_result": {
        "fmt": ["png", "pdf"],
    },
    "kunai_std.stats.survpred:survival_prediction": {
        "fmt": ["png", "pdf"],
    },
    # 全局 ENUMS["family"] 是 glm 的 gaussian/binomial/poisson/cox，
    # 中介分析只认 linear/logistic，不覆盖会选中 gaussian 直接报错
    # 亚组分析的 family 只认 logistic/cox/linear；全局 ENUMS["family"] 是 glm 的
    # gaussian/binomial/poisson/cox，选中 gaussian 会掉进线性分支然后报错
    # 趋势/RCS 只认 linear/logistic/cox；全局 ENUMS["family"] 是 glm 的
    # gaussian/binomial/poisson/cox，选 gaussian 会走进"非线性"分支并 KeyError
    "kunai_std.stats.trend:rcs_analysis": {
        "family": ["linear", "logistic", "cox"],
        "criterion": ["aic", "bic"],
        "fmt": ["png", "pdf"],
    },
    "kunai_std.stats.trend:linear_trend": {
        "family": ["linear", "logistic", "cox"],
        "fmt": ["png", "pdf"],
    },
    "kunai_std.stats.threshold:threshold_analysis": {
        "family": ["linear", "logistic", "cox"],
        "fmt": ["png", "pdf"],
    },
    # 变量筛选的 family 只认 logistic/linear/cox（内部按 logistic 走 coerce_binary），
    # 选 gaussian/binomial 会掉进线性分支或直接 KeyError；direction 是逐步法方向
    # （both/forward/backward），不是"单双侧"，全局 ENUMS["direction"] 那组值进来必然
    # 一个分支都不命中，最后给出"没选出变量"的空结果
    "kunai_std.stats.variable_selection:variable_selection": {
        "family": ["logistic", "linear", "cox"],
        "direction": ["both", "forward", "backward"],
    },
    # 惩罚回归只实现 binomial/gaussian/cox，没有 poisson
    "kunai_std.stats.penalized:penalized_regression": {
        "family": ["binomial", "gaussian", "cox"],
        "engine": ["auto", "python", "r"],
    },
    # 混合模型：有 R 用 lmerTest 的 Kenward-Roger 自由度，没有才用 Python 的保守 df
    "kunai_std.stats.mixed:mixed_model": {
        "engine": ["auto", "r", "python"],
    },
    # Meta 分析：有 R 用 metafor::rma（random 仍是 DL，口径与 Python 版一致）
    "kunai_std.stats.meta:meta_analysis": {
        "engine": ["auto", "r", "python"],
    },
    # 发表偏倚：有 R 用 metafor 的 regtest/ranktest/trimfill
    "kunai_std.stats.meta_bias:meta_bias": {
        "engine": ["auto", "r", "python"],
    },
    # 敏感性/亚组：有 R 用 metafor 的 leave1out 与 rma(mods)
    "kunai_std.stats.meta_bias:meta_sensitivity": {
        "engine": ["auto", "r", "python"],
    },
    # 这三处只认 auto/r/python；全局 ENUMS["engine"] 里混着 numpy/pyradiomics/nnunet
    # 这些影像后端的值，选中必然报"engine 只能是 auto/python/r"
    "kunai_std.stats.survey:survey_regression": {
        "engine": ["auto", "r", "python"],
    },
    "kunai_std.stats.competing:competing_risk": {
        "engine": ["auto", "python", "r"],
    },
    # R 方法集的 family 与全局 GLM 枚举不同：survey::svyglm / mice 用 linear|logistic，
    # glmer 用 binomial|poisson。选 gaussian 会掉进 else 分支静默算成 poisson
    "kunai_std.stats.r_advanced:r_survey_glm": {
        "family": ["linear", "logistic"],
    },
    "kunai_std.stats.r_advanced:r_mice_pool": {
        "family": ["linear", "logistic"],
    },
    "kunai_std.stats.r_advanced:r_glmm": {
        "family": ["binomial", "poisson"],
    },
    # MatchIt 的匹配方法：写错（如 "psm"）会在 R 侧报 method 不支持
    "kunai_std.stats.r_advanced:r_psm": {
        "method": ["nearest", "optimal", "full"],
    },
    "kunai_std.stats.nri_idi:nri_idi": {
        "fmt": ["png", "pdf"],
    },
    "kunai_std.stats.missing:impute_and_pool": {
        "family": ["binomial", "gaussian"],
        "method": ["pmm", "norm"],
        "engine": ["auto", "python", "r"],
        "fmt": ["png", "pdf"],
    },
    "kunai_std.stats.missing:missing_report": {
        "fmt": ["png", "pdf"],
    },
    "kunai_std.stats.missing:detect_outliers": {
        "method": ["boxplot", "z", "mad", "mahalanobis"],
        "fmt": ["png", "pdf"],
    },
    "kunai_std.stats.missing:winsorize_report": {
        "fmt": ["png", "pdf"],
    },
    "kunai_std.stats.subgroup:subgroup_analysis": {
        "family": ["logistic", "cox", "linear"],
        "exposure_type": ["auto", "binary", "continuous"],
        "fmt": ["png", "pdf"],
    },
    "kunai_std.stats.mediation:mediation_analysis": {
        "family": ["linear", "logistic"],
        "fmt": ["png", "pdf"],
    },
    "kunai_std.stats.diagnostic:auc_compare": {
        "correct": ["fdr", "bonferroni", "none"],
        "fmt": ["png", "pdf"],
    },
    "kunai_std.stats.predflow:cox_prediction_flow": {
        "stepwise": ["none", "forward", "backward", "both", "p"],
    },
    # 全流程与 train_screen 共用同一套逐步法取值；不登记时前端渲染成自由文本框，
    # 医生不知道能填什么，填 "逐步" 直接报 stepwise 只能是 none/forward/...
    "kunai_std.stats.predflow:prediction_flow": {
        "stepwise": ["none", "forward", "backward", "both", "p"],
    },
    "kunai_std.stats.poisson:poisson_regression": {
        # 全库 ENUMS["family"] 是 glm 的 gaussian/binomial/poisson/cox，
        # 而这个命令只认 poisson/nb；不覆盖会让下拉出现选不了的 gaussian
        "family": ["poisson", "nb"],
    },
    "kunai_std.stats.viz:viz": {
        "kind": ["hist", "box", "violin", "bar", "scatter", "line", "corr", "qq", "ecdf", "paired"],
    },
    # 基础分析图库的 kind 与上面的 stats.viz 完全不同，必须单独登记：
    # 全局 ENUMS["kind"] 是回归类型，混用会让下拉框只剩 linear/cox。
    # 复合柱饼图的汇总方式只有这三档；不登记就是自由文本框，医生不知道能填什么
    "kunai_std.viz.shapes:bar_pie": {
        "agg": ["sum", "mean", "median"],
    },
    "kunai_std.viz.gallery:gallery": {
        "kind": ["sunburst", "donut_nested", "rose", "half_donut", "ring_bar", "polar_bar",
                 "polar_scatter", "polar_heatmap", "pie_3d", "funnel", "pyramid", "bar_percent",
                 "bar_diverging", "bar_3d", "bar_dot", "area_percent", "streamgraph", "step",
                 "slope", "dumbbell", "scatter_3d", "hexbin", "scatter_jitter", "ridgeline",
                 "beeswarm", "box_jitter", "bubble_pack", "pairplot"],
    },
    "kunai_std.omics:deg": {"method": ["t", "wilcoxon"]},
    # feature task 的全局并集含 synth / sr（合成数据、符号回归），
    # 本命令只做二分类/生存/多分类筛选，选到那两个必然报错
    "kunai_std.ml.features:select_features": {
        "task": ["auto", "binary", "survival", "multiclass"],
    },
    # 即插即用模块清单：family 是模块类别（注意力/动态卷积…），
    # 全局 ENUMS["family"] 却是 GLM 分布族（gaussian/binomial/poisson/cox），选哪个都筛不出东西
    "kunai_std.adapters:dl_list_modules": {
        "family": ["全部", "注意力", "动态卷积", "多尺度融合", "空间变换",
                   "域泛化", "数据增强", "训练策略"],
    },
    # 装配入口：原来 model 下拉是 rf/xgb/lgbm（表格模型），而这里要的是视觉骨干
    "kunai_std.adapters:dl_enhance": {
        "backbone": ["resnet18", "resnet34", "resnet50", "densenet121", "efficientnet_b0"],
        "attn": ["", "se", "gam", "ca", "simam", "triplet", "fan"],
        "conv": ["", "odconv"],
    },
    # 统一检验入口的 kind 是检验族（t1/t2/mw…），与全局 ENUMS["kind"]（回归类型）
    # 完全无关；不单独登记，医生在差异检验页会只看到 linear/cox 这些选项
    "kunai_std.stats.standardize:rate_standardization": {
        "method": ["both", "direct", "indirect"],
    },
    "kunai_std.stats.rates:one_proportion_ci": {
        "method": ["wilson", "exact", "wald", "agresti", "jeffreys"],
    },
    "kunai_std.stats.trial:change_analysis": {
        "better": ["lower", "upper"],
    },
    "kunai_std.stats.adjust:linear_adjusted": {"exposure_scale": ["raw", "iqr", "sd"]},
    "kunai_std.stats.adjust:logistic_adjusted": {"exposure_scale": ["raw", "iqr", "sd"]},
    "kunai_std.stats.adjust:cox_adjusted": {"exposure_scale": ["raw", "iqr", "sd"]},
    "kunai_std.stats.predflow:train_screen": {
        "stepwise": ["none", "forward", "backward", "both", "p"],
    },
    "kunai_std.stats.logistic_reg:logistic_regression": {
        "regression_type": ["binary", "multinomial", "ordinal"],
        "stepwise": ["none", "forward", "backward", "both", "p"],
        "export": ["word", "excel"],
    },
    "kunai_std.stats.adjust:adjust_covariates": {
        "family": ["logistic", "linear", "cox"],
    },
    "kunai_std.stats.multimodel:multi_model_strategy": {
        "family": ["linear", "logistic", "cox"],
    },
    "kunai_std.stats.uni:uni_multivar": {
        "family": ["logistic", "linear", "cox"],
        "stepwise": ["none", "forward", "backward", "both"],
    },
    "kunai_std.stats.trial:prepost_analysis": {
        "normality": ["auto", "normal", "skewed"],
        "posthoc": ["tukey", "lsd", "bonferroni", "scheffe", "dunnett", "dunn", "wilcoxon"],
        "transpose": ["row", "col"],
    },
    "kunai_std.stats.ranks:multi_rank_test": {
        "posthoc_method": ["dunn", "wilcoxon", "none"],
        "p_adjust": ["holm", "bonferroni", "fdr_bh", "none"],
    },
    "kunai_std.stats.compare:quant_compare": {
        "normality": ["test", "skewed", "normal"],
        "correct": ["fdr", "holm", "bonferroni", "none"],
        "export": ["word", "excel"],
        "report": ["full", "simple"],
    },
    "kunai_std.stats.compare:batch_compare": {
        "correct": ["fdr", "holm", "bonferroni", "none"],
        "export": ["word", "excel"],
        "report": ["full", "simple"],
    },
    "kunai_std.adapters:stats_merge": {
        "how": ["concat", "left", "inner", "outer", "right"],
        "keep": ["first", "last"],
    },
    "kunai_std.stats.hypothesis:hypothesis_test": {
        "kind": ["t1", "t2", "mw", "paired", "wilcoxon", "chi2", "mcnemar", "variance", "anova"],
        "method": ["auto", "t", "wilcoxon"],
    },
    "kunai_std.viz.advanced:advanced": {
        "kind": ["venn", "upset", "dendrogram", "split_violin", "beanplot", "corr_bubble",
                 "corr_tri", "calendar_heat", "rcs", "roc_multi", "importance", "confusion",
                 "pca_3d", "pca_biplot", "enrich_bubble", "dot_plot", "missing_map", "box_sig",
                 "loess", "par_coord", "tsne"],
        "rule": ["gt_median", "nonzero"],
    },
    "kunai_std.viz.extra:extra": {
        "kind": ["wordcloud", "china_map", "world_map", "chord", "ternary", "animate"],
    },
    # 数据操作：动作清单必须给全，缺一个就有一类清洗做不了
    "kunai_std.stats.dataops:dataops": {
        "action": ["profile", "freq", "crosstab", "aggregate", "reshape_long",
                   "reshape_wide", "recode", "cut", "standardize", "filter",
                   "duplicates", "sort"],
        "method": ["z", "minmax", "robust"],
        "percent": ["column", "row", "total"],
    },
    # ---- 同名参数含义不同：全局 ENUMS 是"并集"，直接套会让人选到函数不认的值 ----
    # 相关分析的 method 实际取值是 pearson/spearman/kendall；全局 method 里
    # 是 auto/normal/skew/nnls…（正态性判定与回归族的方法名），选完必然报错
    "kunai_std.stats.correlation:corr_matrix": {
        "method": ["pearson", "spearman", "kendall"],
    },
    "kunai_std.stats.correlation:scatter_correlation": {
        "method": ["pearson", "spearman", "kendall"],
    },
    "kunai_std.stats.cluster:cluster_analysis": {
        "method": ["kmeans", "hclust", "pam"],
    },
    "kunai_std.stats.discriminant:discriminant_analysis": {
        "method": ["lda", "qda", "nb"],
    },
    # Meta 分析的 model 是 random/fixed，不是机器学习模型名（rf/xgb/lgbm…）
    "kunai_std.stats.meta:meta_analysis": {
        "model": ["random", "fixed"],
        "measure": ["OR", "RR", "HR", "IRR", "MD", "SMD"],
    },
    "kunai_std.stats.meta_bias:meta_bias": {
        "model": ["random", "fixed"],
        "measure": ["OR", "RR", "HR", "IRR", "MD", "SMD"],
    },
    "kunai_std.stats.meta_bias:meta_sensitivity": {
        "model": ["random", "fixed"],
        "measure": ["OR", "RR", "HR", "IRR", "MD", "SMD"],
    },
    "kunai_std.stats.nma:network_meta": {
        "model": ["random", "fixed"],
        "measure": ["OR", "RR", "HR", "IRR", "MD", "SMD"],
    },
    # PSM 后的回归：kind 是"用哪种模型"，取值与 PSM 无关的全局 kind 混在一起
    "kunai_std.stats.psm_flow:psm_regression": {
        "kind": ["linear", "logistic", "clogit"],
    },
    "kunai_std.stats.psm_flow:psm_survival": {
        "kind": ["cox", "strata", "robust", "frailty"],
    },
    "kunai_std.stats.samplesize:sample_size": {
        "kind": ["proportions", "means", "one_proportion", "one_mean", "correlation",
                 "case_control", "noninferiority", "survival", "diagnostic",
                 "one_proportion_test", "one_mean_test", "cox_total",
                 "prediction", "epv"],
    },
    # LLM 评测的 task 只有生成/分类两种，全局 task 里混着 synth/sr 等无关项
    "kunai_std.llm.evaluate:evaluate_llm": {
        "task": ["generation", "classification"],
    },
}


def _gap_python() -> str:
    from .gap_service import gap_python

    return gap_python()[0]


def _newest_py(root: Path) -> float:
    """``kunai_std`` 下最新一次 .py 修改时间。

    只看 registry.py 是不够的：给已有命令**改函数签名**（换参数名、加默认值）时
    registry 一行都没动，缓存却已经过期 —— 页面会继续显示旧参数名，
    表现为"代码改了但表单没变"。实测踩过一次，故按整包最新 mtime 判断。
    """
    latest = 0.0
    try:
        for f in root.rglob("*.py"):
            m = f.stat().st_mtime
            if m > latest:
                latest = m
    except OSError:
        return 0.0
    return latest


def ensure_dump(force: bool = False) -> dict:
    """确保签名缓存存在且不过期；``kunai_std`` 有 .py 改动就重建。"""
    reg = REPO_ROOT / "kunai_std" / "core" / "registry.py"
    stale = force or not CACHE.exists() or (time.time() - CACHE.stat().st_mtime) > TTL
    if not stale and reg.exists() and reg.stat().st_mtime > CACHE.stat().st_mtime:
        stale = True
    if not stale and _newest_py(REPO_ROOT / "kunai_std") > CACHE.stat().st_mtime:
        stale = True
    if stale:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        py = _gap_python()
        env_path = str(REPO_ROOT)
        import os

        env = os.environ.copy()
        env["PYTHONPATH"] = env_path + os.pathsep + env.get("PYTHONPATH", "")
        try:
            subprocess.run([py, "-m", "kunai_std.cap_dump", "--out", str(CACHE)],
                           cwd=str(REPO_ROOT), env=env, timeout=180,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        except Exception:
            pass
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"lines": {}, "caps": []}


def _role(name: str, ann: str) -> str:
    if name in COLUMN_PARAMS:
        return "column"
    if name in COLUMNS_PARAMS:
        return "columns"
    if name in DATA_PARAMS:
        return "data"
    if "DataFrame" in ann:
        return "frame"
    return "value"


def _type(name: str, ann: str, default, entry: str = "") -> str:
    a = (ann or "").replace(" ", "")
    # 入口级枚举（如 merge 的 how=concat/left/inner、test 的 kind=t2/mw）优先：
    # 这些参数注解是 str，不借用入口枚举就只能是自由文本，医生填错才报错
    if entry and (entry, name) in ENTRY_TYPES:
        return ENTRY_TYPES[(entry, name)]
    if entry and name in ENUM_BY_ENTRY.get(entry, {}):
        return "select"
    if name in NUMERIC_LIST_PARAMS:
        return "text"
    # bool 必须排在"选项型列表"之前：plots 在 describe 是 hist/box/qq 列表，
    # 在 ranks 里却是"是否出图"的布尔，顺序错了会把开关渲染成文本框
    if "bool" in a:
        return "bool"
    if name in LIST_TEXT_PARAMS or name in RAW_TEXT_PARAMS:
        return "text"
    if name in ENUMS:
        return "select"
    if a.startswith("list[") or a.startswith("tuple["):
        return "columns"
    if "int" in a:
        return "int"
    if "float" in a:
        return "float"
    if _role(name, a) in ("column", "columns", "data"):
        return _role(name, a)
    return "text"


#: 参数说明（悬停显示）：一句话说清"填什么、可选值、留空算什么"
HELP: dict[str, str] = {
    "by": "按哪一列分组比较。两水平的列做两组比较，三水平及以上做方差分析/卡方。",
    "group": "分组变量：把数据分成两组的列（如 组别、诊断、有无并发症）。",
    "vars": "要分析的变量，可多选。留空则自动取除 ID/分组外的全部数值列。",
    "y": "因变量：要被检验或预测的那一列（只能是数值列）。",
    "x": "自变量：解释变量，通常与 y 一起用于相关/回归。",
    "before": "前测列：同一批对象第一次测量的值（配对检验用）。",
    "after": "后测列：同一批对象第二次测量的值，与 before 成对。",
    "kind": "方法类型，按下拉选项选。默认 auto 会按数据特征自动判断。",
    "method": "算法；auto = 按正态性自动在 t 检验与秩和检验之间选择，推荐保留 auto。",
    "normal": "明确按正态处理的变量（mean±SD + t 检验）；留空由 Shapiro-Wilk 自动判定。",
    "skewed": "明确按偏态处理的变量（median(IQR) + 秩和检验）；已知偏态的指标建议手动列出。",
    "categorical": "分类变量：按 n(%) 描述并用卡方/Fisher 比较。",
    "percent": "百分比分母：column=组内构成（默认）/ row=各水平在组间分布 / total=占总合计。",
    "missing": "缺失处理：report=显示缺失数（默认）/ exclude=不显示 / as_level=缺失作为分类的一个水平。",
    "digits": "保留小数位数，连续变量与百分比共用。",
    "p_value": "是否计算 P 值。表很大、只想导出描述时可关掉以加速。",
    "correct": "多重比较校正：none=不校正（须注明探索性）/ holm=控制族错误率（首选）/ fdr_bh=控制假发现率 / bonferroni=最保守。",
    "report": "full=给出检验方法、统计量与校正后 P / simple=只保留 P 值的精简表。",
    "export": "导出格式：word 出三线表 docx，excel 出 xlsx；可逗号多选，如 word,excel。",
    "title": "表题：写在表格上方那一行（如「表 1 两组患者基线比较」）。",
    "note": "表注：写缩略语、检验方法与 P 值记号，如「*P<0.05，**P<0.01，***P<0.001」。",
    "alpha": "显著性水平，默认 0.05；做非劣效/期中分析时按方案改。",
    "alternative": "单双侧：two-sided 双侧（默认）/ less / greater。",
    "equal_var": "勾选=假定方差齐（Student t 检验）；不勾=Welch 校正（方差不齐时更稳）。",
    "exact": "精确检验：小样本（n<40 或期望频数<5）时用 Fisher/精确秩和。",
    "posthoc_method": "方差分析事后比较：tukey（默认，两两全比）/ bonf / dunn（非参数）。",
    "p_adjust": "事后比较的多重校正：none / holm / bh。",
    "strata": "分层变量：按该列分层后再检验（如按中心分层）。",
    "margin": "非劣效/等效界值；做优效检验时留 0。",
    "plot": "是否同时出图（直方图/箱式图/QQ 图等）。",
    "max_plots": "最多覆盖几个变量（每张图 4 格）。100 列变量全画会刷出几十张图。",
    "plots": "出图类型：hist 直方图 / box 箱式图 / qq QQ 图；逗号分隔，如 hist,box,qq。",
    "n_sim": "Lilliefors 检验的模拟次数，默认 500；大表可设 0 跳过以加速。",
    "from_run": "从已有运行记录取表：填 run_id（如 20261123-181554-基线表-Table-1-4f07）。留空则用本次上传的数据。",
    "table_key": "取哪一张表：如 table1；留空自动优先取 table1.csv。",
    "basename": "输出文件名（不含扩展名）；留空自动命名。",
    "formats": "导出格式：docx（Word 三线表）/ html / csv，逗号分隔。",
    "font_size_pt": "字号（pt），默认 10.5，与正文字号一致最稳妥。",
    "out_dir": "输出目录；留空落在本次运行目录的 tables/ 下。",
    "on": "连接键：两张表共有的列名，多个键用逗号分隔（如 受访者编码,year）。纵向追加时留空。",
    "how": "合并方式：concat=纵向追加（同结构多中心）/ left=保留主表全部 / inner=只留两边都有的 / outer=全保留 / right。",
    "dedup_on": "去重键：通常是患者 ID；留空不去重。",
    "keep": "重复记录保留哪条：first=首次（基线）/ last=末次（最新随访）。",
    "normality": "分布判定：test=逐指标做 Shapiro 后决定（默认）/ skewed=全部按偏态（median+IQR，秩和检验）/ normal=全部按正态（mean±SD，t 或方差分析）。",
    "english": "是否同时导出英文描述段（Results 用的套话，指标名需自行替换）。",
    "xs": "自变量（可多选）：连续变量按「每增加 1 单位」解释 β；分类变量请同时在「分类变量」里勾选，会自动独热编码。",
    "model": "模型：logit_np 为零依赖基线；样本量小时优先线性模型，树模型易过拟合。",
    "test_size": "测试集比例，0.2–0.3；样本 <200 时不要低于 0.2。",
    "cv": "交叉验证折数，通常 5 或 10；只在训练集内部做。",
    "seed": "随机种子：同一种子可复现同样的划分与结果。",
    "features": "参与建模的变量，可多选；建议先做特征筛选再入模。",
    "outcome": "结局变量：二分类（0/1 或 是/否）或多分类的标签列。",
    "plot_width": "图宽（英寸），单栏 3.5、双栏 7.0 是期刊常用值。",
}

#: 入口级参数标签（条目优先于全局 LABELS）
ENTRY_LABELS: dict[tuple[str, str], str] = {
    # ---- 出版图表 -------------------------------------------------------------
    # 全局 LABELS 把 x 叫「自变量」，在复合柱饼图里它是行标签（年龄段、分期），
    # 沿用会让医生以为要填一列连续变量
    ("kunai_std.viz.shapes:bar_pie", "x"): "类目列（横轴）",
    ("kunai_std.viz.shapes:bar_pie", "cols"): "数值列（可多选，最多 7 列）",
    ("kunai_std.viz.shapes:bar_pie", "agg"): "同一类目多行时的汇总方式",
    ("kunai_std.viz.shapes:bar_pie", "swap"): "横纵互换（柱内换成类目、横轴换成变量）",
    ("kunai_std.viz.shapes:bar_pie", "ylabel"): "纵轴标题（默认按汇总方式生成）",
    ("kunai_std.viz.shapes:facet_stack_line", "series"): "系列列（一个画折线，其余堆叠）",
    ("kunai_std.viz.shapes:facet_stack_line", "time"): "横轴列（如 3/4/6 月）",
    ("kunai_std.viz.shapes:facet_stack_line", "panel"): "面板列（如 Apoc1/Ldlr1）",
    ("kunai_std.viz.shapes:facet_stack_line", "value"): "数值列",
    ("kunai_std.viz.shapes:facet_stack_line", "line"): "画折线的系列名（留空取第一个）",
    ("kunai_std.viz.shapes:facet_stack_line", "ncol"): "每行放几个面板（默认 2）",
    ("kunai_std.viz.shapes:bar_3d_group_stack", "label"): "分类列（柱内的层）",
    ("kunai_std.viz.shapes:bar_3d_group_stack", "group"): "分组列（沿纵深排）",
    ("kunai_std.viz.shapes:bar_3d_group_stack", "cols"): "横轴列（列名即刻度）",
    ("kunai_std.viz.shapes:bar_3d_group_stack", "elev"): "俯仰角（越小越平视）",
    ("kunai_std.viz.shapes:bar_3d_group_stack", "azim"): "方位角（默认 -60）",
    ("kunai_std.viz.shapes:bar_3d_group_stack", "zlabel"): "纵轴标题（默认「数值」）",
    ("kunai_std.viz.shapes:bar_stack_break", "label"): "分类名列（第一列）",
    ("kunai_std.viz.shapes:bar_stack_break", "cols"): "样本列（列名即横轴）",
    ("kunai_std.viz.shapes:bar_stack_break", "cut_low"): "剪掉区间下界",
    ("kunai_std.viz.shapes:bar_stack_break", "cut_high"): "剪掉区间上界（也是放大窗口下界）",
    ("kunai_std.viz.shapes:bar_stack_break", "zoom"): "放大窗口倍数（1=只剪不放大）",
    ("kunai_std.viz.shapes:matrix_stack", "stack"): "堆叠项列（如 WD/Rev）",
    ("kunai_std.viz.shapes:matrix_stack", "xgroup"): "面板内横轴列（如 3/4/6 月）",
    ("kunai_std.viz.shapes:matrix_stack", "cols"): "指标列（每个画一个小面板）",
    ("kunai_std.viz.shapes:matrix_stack", "ncol"): "每行放几个面板（默认 4）",
    ("kunai_std.viz.shapes:bar_count_stack", "label"): "变量名列（第一列）",
    ("kunai_std.viz.shapes:bar_count_stack", "cols"): "分组列（可多选，列名即横轴）",
    ("kunai_std.viz.shapes:bar_count_stack", "show_total"): "柱顶标合计",
    ("kunai_std.viz.shapes:bar_count_stack", "show_pct"): "段内标占比",
    ("kunai_std.viz.shapes:bar_count_stack", "min_pct"): "低于该占比（%）的段不标字",
    ("kunai_std.viz.shapes:river_origami", "label"): "变量名列（第一列）",
    ("kunai_std.viz.shapes:river_origami", "cols"): "分组列（可多选，列名即横轴）",
    ("kunai_std.viz.shapes:river_origami", "polar"): "同时画右侧极坐标环",
    ("kunai_std.viz.shapes:river_origami", "sort_share"): "按合计占比排序（关=按表内行序）",
    ("kunai_std.viz.shapes:river_origami", "big_top"): "排序时大占比放顶部",
    ("kunai_std.viz.shapes:pie_collection", "label"): "类别名列（每行一个饼）",
    ("kunai_std.viz.shapes:pie_collection", "cols"): "构成项列（2–4 个）",
    ("kunai_std.viz.shapes:pie_collection", "ncol"): "每行放几个饼（0=自适应）",
    ("kunai_std.viz.shapes:bar_pct", "label"): "变量名列（第一列）",
    ("kunai_std.viz.shapes:bar_pct", "cols"): "分组列（可多选，列名即横轴）",
    ("kunai_std.viz.shapes:bar_pct", "sort_share"): "按合计占比排序（关=按表内行序）",
    ("kunai_std.viz.shapes:bar_pct", "big_top"): "排序时大占比放顶部",
    ("kunai_std.viz.shapes:bar_pct", "ramp"): "单色渐变（关=多色区分）",
    ("kunai_std.viz.shapes:bar_pct_cut", "label"): "变量名列（第一列）",
    ("kunai_std.viz.shapes:bar_pct_cut", "cols"): "分组列（可多选，列名即横轴）",
    ("kunai_std.viz.shapes:bar_pct_cut", "cut_low"): "截断下界 %（0=自动，-1=不截断）",
    ("kunai_std.viz.shapes:bar_pct_cut", "cut_high"): "截断上界 %（0=自动）",
    ("kunai_std.viz.shapes:bar_pct_cut", "sort_share"): "按合计占比排序（大占比放顶部）",
    ("kunai_std.viz.shapes:bar_pct_cut", "big_top"): "排序时大占比放顶部（截断需要）",
    ("kunai_std.viz.shapes:bar_pct_cut", "ramp"): "单色渐变（关=多色区分）",
    # ---- 预测模型与验证 -------------------------------------------------------
    ("kunai_std.stats.prediction:prediction_model", "y"): "结局列（0/1）",
    ("kunai_std.stats.prediction:prediction_model", "prob"): "预测概率列",
    ("kunai_std.stats.prediction:prediction_model", "n_bins"): "分组数（校准用）",
    ("kunai_std.stats.predflow:prediction_flow", "y"): "结局列（0/1）",
    ("kunai_std.stats.predflow:prediction_flow", "xs"): "候选自变量",
    ("kunai_std.stats.predflow:prediction_flow", "ratio"): "训练集比例（0.7=70% 训练）",
    ("kunai_std.stats.predflow:prediction_flow", "test_ratio"): "测试集比例（0=只用训练+验证）",
    ("kunai_std.stats.predflow:prediction_flow", "seed"): "随机种子（拆分可复现）",
    ("kunai_std.stats.predflow:prediction_flow", "strata"): "分层拆分依据（按结局分层）",
    ("kunai_std.stats.predflow:prediction_flow", "split_col"): "划分列名（留空用 split_value）",
    ("kunai_std.stats.predflow:prediction_flow", "p_enter"): "单因素入选阈值",
    ("kunai_std.stats.predflow:prediction_flow", "stepwise"): "逐步回归方向",
    ("kunai_std.stats.predflow:prediction_flow", "categorical"): "其中哪些是分类变量",
    ("kunai_std.stats.predflow:prediction_flow", "digits"): "保留小数位",
    ("kunai_std.stats.predflow:prediction_flow", "n_bins"): "校准分组数",
    ("kunai_std.stats.predflow:validate_prediction", "y"): "结局列（0/1）",
    ("kunai_std.stats.predflow:validate_prediction", "train"): "训练集文件（必填）",
    ("kunai_std.stats.predflow:validate_prediction", "valid"): "验证集文件（必填）",
    ("kunai_std.stats.predflow:validate_prediction", "test"): "外部测试集文件（可选）",
    ("kunai_std.stats.predflow:validate_prediction", "xs"): "自变量（与两份数据同名）",
    ("kunai_std.stats.predflow:validate_prediction", "categorical"): "分类变量",
    ("kunai_std.stats.predflow:validate_prediction", "digits"): "保留小数位",
    ("kunai_std.stats.predflow:validate_prediction", "n_bins"): "校准分组数",
    # ---- 机器学习线 -----------------------------------------------------------
    ("kunai_std.ml.fusion:fuse_views", "y_ref"): "参考集结局列",
    ("kunai_std.ml.fusion:fuse_views", "scores_ref"): "参考集打分矩阵（CSV）",
    ("kunai_std.ml.fusion:fuse_views", "scores_test"): "测试集打分矩阵（CSV，可选）",
    ("kunai_std.ml.fusion:fuse_views", "y_test"): "测试集结局列（可留空）",
    ("kunai_std.ml.fusion:fuse_views", "temperature"): "温度（越小越偏向最强视图）",
    ("kunai_std.ml.split:split_cohort", "by_time"): "按时间列拆分（时间点列名）",
    ("kunai_std.ml.workflow:run_ml_workflow", "positive"): "阳性类别取值（如 1 / 是）",
    ("kunai_std.gaps:g5", "device"): "设备（cpu / cuda）",
    ("kunai_std.ml.split:split_cohort", "by_center"): "按中心拆分（作为训练的中心列）",
    ("kunai_std.ml.split:split_cohort", "test_center"): "留作测试的中心（如 中心C）",
    # 全局标签里 test_size 被写成"验证集比例"：这里它是**测试集**比例，填错会把
    # 外部验证变成内部拆分
    ("kunai_std.ml.split:split_cohort", "test_size"): "测试集比例",
    ("kunai_std.ml.split:split_cohort", "val_size"): "验证集比例（0=不单独分验证集）",
    ("kunai_std.ml.features:select_features", "corr_threshold"): "相关性阈值（高于此值去冗余）",
    ("kunai_std.ml.evaluate:evaluate_binary", "y_true"): "真实结局列（0/1）",
    ("kunai_std.ml.evaluate:evaluate_binary", "prob"): "预测概率列",
    # ---- 深度学习线 -----------------------------------------------------------
    ("kunai_std.adapters:dl_list_modules", "family"): "模块类别",
    ("kunai_std.adapters:dl_enhance", "backbone"): "骨干网络",
    ("kunai_std.adapters:dl_enhance", "attn"): "注意力模块（可选）",
    ("kunai_std.adapters:dl_enhance", "conv"): "动态卷积（可选）",
    ("kunai_std.adapters:dl_enhance", "stn"): "前置空间变换 STN",
    ("kunai_std.adapters:dl_enhance", "num_classes"): "分类类别数",
    ("kunai_std.adapters:dl_enhance", "in_channels"): "输入通道数",
    ("kunai_std.adapters:dl_gradcam", "checkpoint"): "模型权重（best.pth）",
    ("kunai_std.adapters:dl_gradcam", "image"): "待解释图像",
    ("kunai_std.adapters:dl_gradcam", "class_idx"): "解释哪一类（留空=预测类）",
    ("kunai_std.adapters:dl_gradcam", "device"): "运行设备",
    ("kunai_std.adapters:dl_gradcam", "mask"): "病灶掩膜（可选，给了才算定位指标）",
    ("kunai_std.adapters:dl_gradcam", "top_frac"): "取热力最高的比例（默认 0.1）",
    ("kunai_std.adapters:dl_gradcam", "size"): "输入尺寸（留空用训练尺寸）",
    # 分割评价要两个掩膜文件，不是"一列数据 + 一段文字"
    ("kunai_std.dl.segmentation:case_metrics", "pred"): "预测掩膜文件",
    ("kunai_std.dl.segmentation:case_metrics", "gt"): "金标准掩膜文件",
    ("kunai_std.dl.segmentation:case_metrics", "spacing"): "体素间距（mm，可留空）",
    ("kunai_std.stats.competing:competing_ph", "cause"): "目标事件编码（其余非 0 视为竞争事件）",
    ("kunai_std.stats.competing:competing_ph", "transform"): "时间变换",
    ("kunai_std.stats.competing:competing_ph", "event"): "事件编码列（0=删失，1=目标事件，2=竞争事件）",
    ("kunai_std.adapters:cox_pred_val", "time"): "随访时间",
    ("kunai_std.adapters:cox_pred_val", "event"): "事件指示",
    ("kunai_std.adapters:cox_pred_val", "xs"): "自变量（模型里保留的）",
    ("kunai_std.adapters:cox_pred_val", "split_ratio"): "验证集比例（0.3=30% 作验证集）",
    ("kunai_std.adapters:cox_pred_val", "times"): "评价时点（逗号分隔，留空按分位取）",
    ("kunai_std.adapters:cox_pred_val", "n_boot"): "Bootstrap 次数（C-index 的 CI）",
    ("kunai_std.adapters:cox_pred_val", "categorical"): "分类变量",
    ("kunai_std.adapters:cox_pred_val", "seed"): "随机种子（拆分可复现）",
    ("kunai_std.stats.ph:cox_counting", "start"): "时段起点",
    ("kunai_std.stats.ph:cox_counting", "stop"): "时段终点",
    ("kunai_std.stats.ph:cox_counting", "id_col"): "受试者 ID（可选）",
    ("kunai_std.stats.ph:cox_counting", "event"): "事件指示（该段末是否发生）",
    ("kunai_std.stats.ph:cox_timevarying", "tt"): "时间函数 g(t)",
    ("kunai_std.stats.psm_flow:psm_km", "treat"): "处理变量（分组：1/0 或 两水平）",
    ("kunai_std.stats.psm_flow:psm_km", "dataset"): "画哪个数据集",
    ("kunai_std.stats.psm_flow:psm_km", "caliper"): "卡钳值（logit 的 SD 倍数）",
    ("kunai_std.stats.psm_flow:psm_km", "median_method"): "中位生存 CI 方法",
    ("kunai_std.stats.psm_flow:psm_km", "fmt"): "图格式",
    ("kunai_std.stats.psm_flow:psm_km", "dpi"): "图分辨率",
    ("kunai_std.stats.km:km_analysis", "median_method"): "中位生存 CI 变换",
    ("kunai_std.stats.km:km_analysis", "conf_int"): "画 95%CI 置信带",
    ("kunai_std.stats.km:km_analysis", "censor"): "标删失（+ 号）",
    ("kunai_std.stats.km:km_analysis", "p_value"): "图上标 Log-rank P",
    ("kunai_std.stats.km:km_analysis", "p_xy"): "P 值位置（x,y 轴比例）",
    ("kunai_std.stats.km:km_analysis", "risk_table"): "风险人数表",
    ("kunai_std.stats.km:km_analysis", "risk_breaks"): "风险表时点",
    ("kunai_std.stats.km:km_analysis", "lw"): "曲线线宽",
    ("kunai_std.stats.km:km_analysis", "xlim"): "横轴范围",
    ("kunai_std.stats.km:km_analysis", "ylim"): "纵轴范围",
    ("kunai_std.stats.km:km_analysis", "breaks"): "横轴刻度数",
    ("kunai_std.stats.km:km_analysis", "fmt"): "图格式",
    ("kunai_std.stats.km:km_analysis", "dpi"): "图分辨率",
    ("kunai_std.stats.competing:competing_risk", "status"): "状态编码列（0=删失）",
    ("kunai_std.stats.competing:competing_risk", "cause"): "目标事件编码",
    ("kunai_std.stats.competing:competing_risk", "horizon"): "关心时点（如 24）",
    ("kunai_std.stats.competing:competing_risk", "risk_table"): "风险人数表",
    ("kunai_std.stats.competing:competing_risk", "risk_breaks"): "风险表时点",
    ("kunai_std.stats.competing:competing_risk", "show_competing"): "叠加竞争事件（虚线）",
    ("kunai_std.stats.competing:competing_risk", "p_xy"): "P 值位置（x,y 轴比例）",
    ("kunai_std.stats.competing:competing_risk", "lw"): "曲线线宽",
    ("kunai_std.stats.competing:competing_risk", "fmt"): "图格式",
    ("kunai_std.stats.competing:competing_risk", "dpi"): "图分辨率",
    ("kunai_std.stats.competing:competing_risk", "export"): "导出文件",
    ("kunai_std.stats.diagnostic:diagnostic_test", "gold"): "金标准列（0/1）",
    ("kunai_std.stats.diagnostic:diagnostic_test", "test"): "检验指标列",
    ("kunai_std.stats.diagnostic:diagnostic_test", "cutoff"): "预设切点（留空自动找）",
    ("kunai_std.stats.diagnostic:diagnostic_test", "rule"): "切点规则",
    ("kunai_std.stats.diagnostic:diagnostic_test", "direction"): "指标方向",
    ("kunai_std.stats.diagnostic:diagnostic_test", "export"): "导出文件",
    ("kunai_std.stats.diagnostic:diagnostic_test", "fmt"): "图格式",
    ("kunai_std.stats.diagnostic:diagnostic_test", "dpi"): "图分辨率",
    ("kunai_std.stats.diagnostic:auc_compare", "outcome"): "结局列（0/1）",
    ("kunai_std.stats.diagnostic:auc_compare", "models"): "待比较的指标/概率列",
    ("kunai_std.stats.diagnostic:auc_compare", "reference"): "参考模型列（算 NRI 用）",
    ("kunai_std.stats.diagnostic:auc_compare", "correct"): "多重比较校正",
    ("kunai_std.stats.diagnostic:auc_compare", "nri"): "同时算 NRI / IDI",
    ("kunai_std.stats.diagnostic:auc_compare", "cuts"): "风险分层切点",
    ("kunai_std.stats.diagnostic:auc_compare", "n_boot"): "Bootstrap 次数（NRI 的 CI）",
    ("kunai_std.stats.diagnostic:auc_compare", "fmt"): "图格式",
    ("kunai_std.stats.diagnostic:auc_compare", "dpi"): "图分辨率",
    ("kunai_std.stats.diagnostic:auc_compare", "export"): "导出文件",
    ("kunai_std.stats.calibration:calibration_binary", "y"): "结局列（0/1）",
    ("kunai_std.stats.calibration:calibration_binary", "p"): "预测概率列",
    ("kunai_std.stats.calibration:calibration_binary", "g"): "分组数（默认 10）",
    ("kunai_std.stats.calibration:calibration_binary", "n_boot"): "Bootstrap 次数",
    ("kunai_std.stats.calibration:calibration_binary", "fmt"): "图格式",
    ("kunai_std.stats.calibration:calibration_binary", "dpi"): "图分辨率",
    ("kunai_std.stats.calibration:calibration_binary", "export"): "导出文件",
    ("kunai_std.stats.prediction:dca", "outcome"): "结局列（0/1）",
    ("kunai_std.stats.prediction:dca", "models"): "预测概率列（可多选）",
    ("kunai_std.stats.prediction:dca", "t_min"): "阈值下限",
    ("kunai_std.stats.prediction:dca", "t_max"): "阈值上限",
    ("kunai_std.stats.prediction:dca", "n_points"): "阈值扫描点数",
    ("kunai_std.stats.prediction:dca", "n_boot"): "Bootstrap 次数（置信带）",
    ("kunai_std.stats.prediction:dca", "fmt"): "图格式",
    ("kunai_std.stats.prediction:dca", "dpi"): "图分辨率",
    ("kunai_std.stats.prediction:dca", "export"): "导出文件",
    ("kunai_std.stats.prediction:nomogram", "y"): "结局列（0/1）",
    ("kunai_std.stats.prediction:nomogram", "xs"): "自变量（含分类变量）",
    ("kunai_std.stats.prediction:nomogram", "categorical"): "其中哪些是分类变量",
    ("kunai_std.stats.prediction:nomogram", "fmt"): "图格式",
    ("kunai_std.stats.prediction:nomogram", "dpi"): "图分辨率",
    ("kunai_std.stats.prediction:nomogram", "export"): "导出文件",
    ("kunai_std.stats.psm:psm", "treat"): "处理/暴露变量（0/1 或两水平）",
    ("kunai_std.stats.psm:psm", "covariates"): "用于算倾向评分的协变量",
    ("kunai_std.stats.psm:psm", "caliper"): "卡钳（logit PS 的 SD 倍数）",
    ("kunai_std.stats.psm:psm", "ratio"): "匹配比（1 = 1:1）",
    ("kunai_std.stats.psm:psm", "fmt"): "图格式",
    ("kunai_std.stats.psm:psm", "dpi"): "图分辨率",
    ("kunai_std.stats.psm:psm", "export"): "导出文件",
    ("kunai_std.causal:iptw_result", "treat"): "处理/暴露变量（0/1 或两水平）",
    ("kunai_std.causal:iptw_result", "outcome"): "结局变量（连续或 0/1）",
    ("kunai_std.causal:iptw_result", "covariates"): "用于算倾向评分的协变量",
    ("kunai_std.causal:iptw_result", "estimand"): "估计目标",
    ("kunai_std.causal:iptw_result", "trim"): "权重截尾分位数",
    ("kunai_std.causal:iptw_result", "fmt"): "图格式",
    ("kunai_std.causal:iptw_result", "dpi"): "图分辨率",
    ("kunai_std.causal:iptw_result", "export"): "导出文件",
    ("kunai_std.causal:evalue_result", "estimate"): "效应值（OR/HR/RR）",
    ("kunai_std.causal:evalue_result", "ci_low"): "95%CI 下限",
    ("kunai_std.causal:evalue_result", "ci_high"): "95%CI 上限",
    ("kunai_std.causal:evalue_result", "measure"): "效应量类型",
    ("kunai_std.causal:evalue_result", "label"): "图注说明（可选）",
    ("kunai_std.causal:evalue_result", "fmt"): "图格式",
    ("kunai_std.causal:evalue_result", "dpi"): "图分辨率",
    ("kunai_std.causal:evalue_result", "export"): "导出文件",
    ("kunai_std.causal:iv_result", "outcome"): "结局变量（连续）",
    ("kunai_std.causal:iv_result", "treat"): "内生处理变量（连续）",
    ("kunai_std.causal:iv_result", "instruments"): "工具变量（可多选）",
    ("kunai_std.causal:iv_result", "covariates"): "外生协变量（可留空）",
    ("kunai_std.causal:iv_result", "fmt"): "图格式",
    ("kunai_std.causal:iv_result", "dpi"): "图分辨率",
    ("kunai_std.causal:iv_result", "export"): "导出文件",
    ("kunai_std.stats.survpred:survival_prediction", "risk"): "风险评分列（越大越危险）",
    ("kunai_std.stats.survpred:survival_prediction", "horizon"): "评价时点（如 24）",
    ("kunai_std.stats.survpred:survival_prediction", "n_boot"): "Bootstrap 次数（C-index CI）",
    ("kunai_std.stats.survpred:survival_prediction", "fmt"): "图格式",
    ("kunai_std.stats.survpred:survival_prediction", "dpi"): "图分辨率",
    ("kunai_std.stats.survpred:survival_prediction", "export"): "导出文件",
    ("kunai_std.stats.missing:detect_outliers", "cols"): "要检查的变量",
    ("kunai_std.stats.missing:detect_outliers", "method"): "识别方法",
    ("kunai_std.stats.missing:detect_outliers", "threshold"): "阈值倍数（留空用默认）",
    ("kunai_std.stats.missing:detect_outliers", "fmt"): "图格式",
    ("kunai_std.stats.missing:detect_outliers", "dpi"): "图分辨率",
    ("kunai_std.stats.missing:detect_outliers", "export"): "导出文件",
    ("kunai_std.stats.missing:winsorize_report", "cols"): "要缩尾的变量",
    ("kunai_std.stats.missing:winsorize_report", "limits"): "缩尾分位点",
    ("kunai_std.stats.missing:winsorize_report", "fmt"): "图格式",
    ("kunai_std.stats.missing:winsorize_report", "dpi"): "图分辨率",
    ("kunai_std.stats.missing:winsorize_report", "export"): "导出文件",
    ("kunai_std.stats.missing:missing_report", "cols"): "要检查的变量（留空=全部）",
    ("kunai_std.stats.missing:missing_report", "fmt"): "图格式",
    ("kunai_std.stats.missing:missing_report", "dpi"): "图分辨率",
    ("kunai_std.stats.missing:missing_report", "export"): "导出文件",
    ("kunai_std.stats.missing:impute_and_pool", "y"): "结局变量",
    ("kunai_std.stats.missing:impute_and_pool", "xs"): "自变量（含需插补的变量）",
    ("kunai_std.stats.missing:impute_and_pool", "m"): "插补份数 m",
    ("kunai_std.stats.missing:impute_and_pool", "max_iter"): "迭代轮数",
    ("kunai_std.stats.missing:impute_and_pool", "method"): "数值变量插补方法",
    ("kunai_std.stats.missing:impute_and_pool", "family"): "结局分布",
    ("kunai_std.stats.missing:impute_and_pool", "categorical"): "其中哪些是分类变量",
    ("kunai_std.stats.missing:impute_and_pool", "seed"): "随机种子",
    ("kunai_std.stats.missing:impute_and_pool", "fmt"): "图格式",
    ("kunai_std.stats.missing:impute_and_pool", "dpi"): "图分辨率",
    ("kunai_std.stats.missing:impute_and_pool", "export"): "导出文件",
    ("kunai_std.stats.nri_idi:nri_idi", "y"): "结局列（0/1）",
    ("kunai_std.stats.nri_idi:nri_idi", "p_old"): "旧模型预测概率列",
    ("kunai_std.stats.nri_idi:nri_idi", "p_new"): "新模型预测概率列",
    ("kunai_std.stats.nri_idi:nri_idi", "t0"): "评价时点（生存结局用）",
    ("kunai_std.stats.nri_idi:nri_idi", "cuts"): "风险分层切点",
    ("kunai_std.stats.nri_idi:nri_idi", "n_boot"): "Bootstrap 次数",
    ("kunai_std.stats.nri_idi:nri_idi", "fmt"): "图格式",
    ("kunai_std.stats.nri_idi:nri_idi", "dpi"): "图分辨率",
    ("kunai_std.stats.nri_idi:nri_idi", "export"): "导出文件",
    ("kunai_std.stats.threshold:threshold_analysis", "outcome"): "结局变量",
    ("kunai_std.stats.threshold:threshold_analysis", "exposure"): "暴露变量（连续）",
    ("kunai_std.stats.threshold:threshold_analysis", "covariates"): "校正协变量",
    ("kunai_std.stats.threshold:threshold_analysis", "breakpoints"): "候选切点（可选）",
    ("kunai_std.stats.threshold:threshold_analysis", "n_grid"): "切点搜索网格数",
    ("kunai_std.stats.threshold:threshold_analysis", "n_boot"): "Bootstrap 次数（切点 CI）",
    ("kunai_std.stats.threshold:threshold_analysis", "smooth"): "叠加平滑曲线",
    ("kunai_std.stats.threshold:threshold_analysis", "smooth_span"): "平滑带宽",
    ("kunai_std.stats.threshold:threshold_analysis", "categorical"): "其中哪些是分类变量",
    ("kunai_std.stats.threshold:threshold_analysis", "threshold_color"): "切点线颜色",
    ("kunai_std.stats.threshold:threshold_analysis", "band_color"): "曲线颜色",
    ("kunai_std.stats.threshold:threshold_analysis", "ref_color"): "参考线颜色",
    ("kunai_std.stats.threshold:threshold_analysis", "digits"): "保留小数位",
    ("kunai_std.stats.threshold:threshold_analysis", "dpi"): "图分辨率",
    ("kunai_std.stats.threshold:threshold_analysis", "fmt"): "图格式",
    ("kunai_std.stats.threshold:threshold_analysis", "export"): "导出文件",
    ("kunai_std.stats.trend:linear_trend", "outcome"): "结局变量",
    ("kunai_std.stats.trend:linear_trend", "exposure"): "暴露变量（等级/连续）",
    ("kunai_std.stats.trend:linear_trend", "covariates"): "校正协变量",
    ("kunai_std.stats.trend:linear_trend", "scores"): "各水平得分（可选）",
    ("kunai_std.stats.trend:linear_trend", "categorical"): "其中哪些是分类变量",
    ("kunai_std.stats.trend:linear_trend", "digits"): "保留小数位",
    ("kunai_std.stats.trend:linear_trend", "fmt"): "图格式",
    ("kunai_std.stats.trend:linear_trend", "dpi"): "图分辨率",
    ("kunai_std.stats.trend:linear_trend", "export"): "导出文件",
    ("kunai_std.stats.trend:rcs_analysis", "outcome"): "结局变量",
    ("kunai_std.stats.trend:rcs_analysis", "exposure"): "暴露变量（连续）",
    ("kunai_std.stats.trend:rcs_analysis", "knots"): "节点数",
    ("kunai_std.stats.trend:rcs_analysis", "criterion"): "节点数选择依据",
    ("kunai_std.stats.trend:rcs_analysis", "ref"): "参考值",
    ("kunai_std.stats.trend:rcs_analysis", "covariates"): "校正协变量",
    ("kunai_std.stats.trend:rcs_analysis", "categorical"): "其中哪些是分类变量",
    ("kunai_std.stats.trend:rcs_analysis", "color"): "曲线颜色",
    ("kunai_std.stats.trend:rcs_analysis", "alpha"): "置信带透明度",
    ("kunai_std.stats.trend:rcs_analysis", "n_grid"): "曲线网格点数",
    ("kunai_std.stats.trend:rcs_analysis", "digits"): "保留小数位",
    ("kunai_std.stats.trend:rcs_analysis", "fmt"): "图格式",
    ("kunai_std.stats.trend:rcs_analysis", "dpi"): "图分辨率",
    ("kunai_std.stats.trend:rcs_analysis", "export"): "导出文件",
    ("kunai_std.stats.subgroup:subgroup_analysis", "outcome"): "结局变量",
    ("kunai_std.stats.subgroup:subgroup_analysis", "exposure"): "主要暴露变量",
    ("kunai_std.stats.subgroup:subgroup_analysis", "subgroups"): "亚组变量（可多选）",
    ("kunai_std.stats.subgroup:subgroup_analysis", "adjust"): "校正协变量",
    ("kunai_std.stats.subgroup:subgroup_analysis", "family"): "模型类型",
    ("kunai_std.stats.subgroup:subgroup_analysis", "exposure_type"): "暴露类型",
    ("kunai_std.stats.subgroup:subgroup_analysis", "min_n"): "亚组最小样本量",
    ("kunai_std.stats.subgroup:subgroup_analysis", "min_events"): "亚组最小事件数",
    ("kunai_std.stats.subgroup:subgroup_analysis", "categorical"): "其中哪些是分类变量",
    ("kunai_std.stats.subgroup:subgroup_analysis", "forest_title"): "森林图标题",
    ("kunai_std.stats.subgroup:subgroup_analysis", "forest_colors"): "森林图配色",
    ("kunai_std.stats.subgroup:subgroup_analysis", "fmt"): "图格式",
    ("kunai_std.stats.subgroup:subgroup_analysis", "dpi"): "图分辨率",
    ("kunai_std.stats.subgroup:subgroup_analysis", "export"): "导出文件",
    ("kunai_std.stats.mediation:mediation_analysis", "exposure"): "暴露变量",
    ("kunai_std.stats.mediation:mediation_analysis", "mediator"): "中介变量",
    ("kunai_std.stats.mediation:mediation_analysis", "outcome"): "结局变量",
    ("kunai_std.stats.mediation:mediation_analysis", "family"): "结局分布",
    ("kunai_std.stats.mediation:mediation_analysis", "exposure_level"): "暴露参照水平（可选）",
    ("kunai_std.stats.mediation:mediation_analysis", "fmt"): "图格式",
    ("kunai_std.stats.mediation:mediation_analysis", "dpi"): "图分辨率",
    ("kunai_std.stats.mediation:mediation_analysis", "export"): "导出文件",
    ("kunai_std.stats.poisson:poisson_regression", "offset"): "暴露量列（随访人年 / 住院日，可留空）",
    ("kunai_std.stats.poisson:poisson_regression", "family"): "分布（poisson / nb 负二项）",
    ("kunai_std.stats.predflow:cox_prediction_flow", "ratio"): "训练集比例",
    ("kunai_std.stats.predflow:cox_prediction_flow", "test_ratio"): "测试集比例（0=只用训练+验证）",
    ("kunai_std.stats.predflow:cox_prediction_flow", "split_col"): "已有拆分列（留空则随机拆分）",
    ("kunai_std.stats.predflow:cox_prediction_flow", "times"): "评价时点（逗号分隔，留空用 12/36/60）",
    ("kunai_std.stats.predflow:cox_prediction_flow", "stepwise"): "逐步回归",
    ("kunai_std.stats.predflow:cox_prediction_flow", "p_enter"): "单因素入选阈值",
    ("kunai_std.stats.poisson:poisson_regression", "y"): "计数结局（非负整数）",
    ("kunai_std.stats:multinom", "reference"): "参考类别（留空取样本量最大的类）",
    ("kunai_std.stats.predflow:train_screen", "y"): "结局列（二分类）",
    ("kunai_std.stats.predflow:train_screen", "xs"): "候选自变量",
    ("kunai_std.stats.predflow:train_screen", "forced"): "强制纳入的变量",
    ("kunai_std.stats.predflow:train_screen", "stepwise"): "逐步回归",
    ("kunai_std.stats.predflow:train_screen", "p_step"): "逐步法阈值",
    ("kunai_std.stats.predflow:train_screen", "export"): "导出三线表（word / excel）",
    ("kunai_std.stats.predflow:train_screen", "r_code"): "附 R 代码",
    ("kunai_std.stats.adjust:cox_adjusted", "exposure_scale"): "暴露单位（raw / iqr / sd）",
    ("kunai_std.stats.adjust:cox_adjusted", "exposure"): "焦点暴露",
    ("kunai_std.stats.adjust:cox_adjusted", "confounders"): "需要校正的混杂因素",
    ("kunai_std.stats.adjust:cox_adjusted", "trend"): "计算 P for trend",
    ("kunai_std.stats.adjust:logistic_adjusted", "exposure_scale"): "暴露单位（raw / iqr / sd）",
    ("kunai_std.stats.adjust:logistic_adjusted", "exposure"): "焦点暴露",
    ("kunai_std.stats.adjust:logistic_adjusted", "confounders"): "需要校正的混杂因素",
    ("kunai_std.stats.adjust:logistic_adjusted", "trend"): "计算 P for trend",
    ("kunai_std.stats.adjust:linear_adjusted", "exposure_scale"): "暴露单位（raw / iqr / sd）",
    ("kunai_std.stats.adjust:linear_adjusted", "exposure"): "焦点暴露",
    ("kunai_std.stats.adjust:linear_adjusted", "confounders"): "需要校正的混杂因素",
    ("kunai_std.stats.adjust:linear_adjusted", "trend"): "计算 P for trend",
    ("kunai_std.stats.logistic_reg:logistic_regression", "y"): "因变量（结局列）",
    ("kunai_std.stats.logistic_reg:logistic_regression", "candidates"): "候选自变量",
    ("kunai_std.stats.logistic_reg:logistic_regression", "regression_type"): "回归类型",
    ("kunai_std.stats.logistic_reg:logistic_regression", "level_order"): "结局水平顺序",
    ("kunai_std.stats.logistic_reg:logistic_regression", "stepwise"): "逐步回归",
    ("kunai_std.stats.logistic_reg:logistic_regression", "p_step"): "逐步法阈值",
    ("kunai_std.stats.logistic_reg:logistic_regression", "export"): "导出文件",
    ("kunai_std.stats.logistic_reg:logistic_regression", "r_code"): "附 R 代码",
    ("kunai_std.stats.hypothesis:hypothesis_test", "kind"):
        "检验类型（t1单样本 / t2成组t / mw秩和 / paired配对t / wilcoxon配对秩和 / chi2卡方 / anova方差）",
    ("kunai_std.stats.adjust:adjust_covariates", "y"): "结局列",
    ("kunai_std.stats.adjust:adjust_covariates", "exposure"): "焦点暴露（方案里写明的那一个）",
    ("kunai_std.stats.adjust:adjust_covariates", "covariates"): "需要调整的协变量（按临床先验选）",
    ("kunai_std.stats.adjust:adjust_covariates", "family"): "模型族（logistic / linear / cox）",
    ("kunai_std.stats.adjust:adjust_covariates", "export"): "导出格式（word / excel，可逗号多选）",
    ("kunai_std.stats.adjust:adjust_covariates", "r_code"): "同时导出 R 代码",
    ("kunai_std.stats.multimodel:multi_model_strategy", "models"):
        "各层协变量（竖线分层、逗号分变量）",
    ("kunai_std.stats.multimodel:multi_model_strategy", "exposure"):
        "焦点暴露（研究问题围绕的那一个变量）",
    ("kunai_std.stats.multimodel:multi_model_strategy", "family"):
        "模型族（linear / logistic / cox）",
    ("kunai_std.stats.multimodel:multi_model_strategy", "export"):
        "导出格式（word / excel，可逗号多选）",
    ("kunai_std.stats.uni:uni_multivar", "y"): "结局列（logistic 用二分类；cox 用时间/事件）",
    ("kunai_std.stats.uni:uni_multivar", "candidates"): "候选自变量（临床先验选定的）",
    ("kunai_std.stats.uni:uni_multivar", "family"): "模型族（linear / logistic / cox）",
    ("kunai_std.stats.uni:uni_multivar", "p_enter"): "单因素入选阈值（常用 0.1）",
    ("kunai_std.stats.uni:uni_multivar", "forced"): "强制纳入的变量（如年龄、性别）",
    ("kunai_std.stats.uni:uni_multivar", "max_terms"): "多因素最多纳入几个（控 EPV）",
    ("kunai_std.stats.uni:uni_multivar", "stepwise"): "逐步法（none 不用 / forward / backward / both）",
    ("kunai_std.stats.uni:uni_multivar", "p_step"): "逐步法保留阈值",
    ("kunai_std.stats.uni:uni_multivar", "r_code"): "同时导出 R 代码（analysis.R）",
    ("kunai_std.stats.uni:uni_multivar", "export"): "导出格式（word / excel，可逗号多选）",
    ("kunai_std.stats.trial:prepost_analysis", "baseline"): "基线列（干预前）",
    ("kunai_std.stats.trial:prepost_analysis", "followup"): "随访列（干预后）",
    ("kunai_std.stats.trial:prepost_analysis", "normality"): "分布判定（auto / normal / skewed）",
    ("kunai_std.stats.trial:prepost_analysis", "posthoc"): "两两比较方法（≥3 组时生效）",
    ("kunai_std.stats.trial:prepost_analysis", "transpose"): "表格方向（row 指标为行 / col 指标为列）",
    ("kunai_std.stats.trial:prepost_analysis", "export"): "导出格式（word / excel，可逗号多选）",
    ("kunai_std.stats.trial:change_analysis", "baseline"): "基线列（治疗前）",
    ("kunai_std.stats.trial:change_analysis", "endpoint"): "终点列（治疗后）",
    ("kunai_std.stats.trial:change_analysis", "better"): "变化方向（lower 下降为优 / upper 上升为优）",
    ("kunai_std.stats.trial:change_analysis", "responder"): "反应阈值（|Δ|≥ 该值算有效）",
    ("kunai_std.stats.ranks:multi_rank_test", "posthoc_method"): "事后比较（dunn / wilcoxon / none）",
    ("kunai_std.stats.ranks:multi_rank_test", "p_adjust"): "事后多重校正（holm / bonferroni / fdr_bh / none）",
    ("kunai_std.stats.ranks:multi_rank_test", "plots"): "是否逐个变量出分组直方图",
    ("kunai_std.stats.ranks:multi_rank_test", "explore"): "输出数据探索表（描述/正态性/方差齐性）",
    ("kunai_std.stats.ranks:multi_rank_test", "export"): "导出格式（word / excel，可逗号多选）",
    ("kunai_std.stats.rates:one_proportion_ci", "var"): "分类变量（默认每个水平都出率）",
    ("kunai_std.stats.rates:one_proportion_ci", "level"): "只算该水平（可选）",
    ("kunai_std.stats.rates:one_proportion_ci", "successes"): "阳性数（直接给计数时填）",
    ("kunai_std.stats.rates:one_proportion_ci", "n"): "总数（配合阳性数）",
    ("kunai_std.stats.rates:one_proportion_ci", "method"): "区间方法",
    ("kunai_std.stats.rates:one_proportion_ci", "export"): "导出格式（word / excel）",
    ("kunai_std.stats.standardize:rate_standardization", "cases"): "病例数列",
    ("kunai_std.stats.standardize:rate_standardization", "population"): "人口数列",
    ("kunai_std.stats.standardize:rate_standardization", "std_pop"): "标准人口构成（留空=内标化）",
    ("kunai_std.stats.standardize:rate_standardization", "std_rate"): "外部标准率（留空=总体粗率）",
    ("kunai_std.stats.standardize:rate_standardization", "method"): "标化方法",
    ("kunai_std.stats.standardize:rate_standardization", "per"): "率的单位（每 N 人）",
    ("kunai_std.stats.standardize:rate_standardization", "year"): "年份列（可选，用来看率的时间趋势）",
    ("kunai_std.stats.compare:batch_compare", "missing"):
        "报告缺失数（勾选=表里加一列缺失例数）",
    ("kunai_std.stats.compare:quant_compare", "missing"):
        "报告缺失数（勾选=表里加一列缺失例数）",
    ("kunai_std.stats.compare:quant_compare", "normality"):
        "分布判定（test=逐指标做正态性检验后决定 / skewed=全部按偏态 / normal=全部按正态）",
    ("kunai_std.stats.compare:quant_compare", "correct"):
        "多重比较校正（holm 控制族错误率 / fdr 控制假发现率 / none 不校正但须注明探索性）",
    ("kunai_std.adapters:stats_merge", "on"):
        "连接键（如 受访者编码,year；纵向追加可留空）",
    ("kunai_std.adapters:stats_merge", "how"):
        "合并方式（concat 纵向追加 / left 左连接 / inner 交集 / outer / right）",
    ("kunai_std.adapters:stats_merge", "dedup_on"):
        "去重键（如患者 ID；留空不去重）",
    ("kunai_std.adapters:stats_merge", "keep"):
        "重复时保留（first 首次 / last 末次）",
    ("kunai_std.stats.compare:batch_compare", "export"):
        "导出格式（word / excel，可逗号多选）",
    ("kunai_std.stats.hypothesis:hypothesis_test", "method"):
        "算法（auto=按正态性自动选 t 或秩和）",
    # ---- 数据操作 -----------------------------------------------------------------
    ("kunai_std.stats.dataops:dataops", "action"): "操作类型",
    ("kunai_std.stats.dataops:dataops", "col"): "目标列（要统计或转换的那一列）",
    ("kunai_std.stats.dataops:dataops", "by"): "分组变量（交叉表的行 / 汇总与排序的键）",
    ("kunai_std.stats.dataops:dataops", "vars"): "涉及变量（多选；查重时选 ID 列）",
    ("kunai_std.stats.dataops:dataops", "percent"): "百分比分母",
    ("kunai_std.stats.dataops:dataops", "id_vars"): "保留不变的 ID 列（如患者编号）",
    ("kunai_std.stats.dataops:dataops", "names_from"): "列名来源列（时点/指标名）",
    ("kunai_std.stats.dataops:dataops", "values_from"): "数值来源列（测量值）",
    ("kunai_std.stats.dataops:dataops", "bins"): "分箱边界（逗号分隔，升序）",
    ("kunai_std.stats.dataops:dataops", "labels"): "各段标签（可留空，自动成区间）",
    ("kunai_std.stats.dataops:dataops", "mapping"): "重编码映射（原值=新值）",
    ("kunai_std.stats.dataops:dataops", "funcs"): "汇总统计量（mean,std,median,count）",
    ("kunai_std.stats.dataops:dataops", "method"): "标准化方法",
    ("kunai_std.stats.dataops:dataops", "expr"): "筛选条件（pandas 表达式）",
    # ---- 内部验证（Bootstrap 乐观度校正） --------------------------------------
    ("kunai_std.stats.internal_validation:bootstrap_optimism", "y"):
        "结局列（0/1，logistic 用；做 Cox 时留空）",
    ("kunai_std.stats.internal_validation:bootstrap_optimism", "time"):
        "随访时间（Cox 用；logistic 留空）",
    ("kunai_std.stats.internal_validation:bootstrap_optimism", "event"):
        "事件指示（1=失功/死亡，0=删失）",
    ("kunai_std.stats.internal_validation:bootstrap_optimism", "xs"):
        "预测变量（模型里最终保留的那几个）",
    ("kunai_std.stats.internal_validation:bootstrap_optimism", "n_boot"):
        "Bootstrap 轮数（200 起，论文常用 500）",
    ("kunai_std.stats.internal_validation:bootstrap_optimism", "categorical"):
        "分类变量（性别/糖尿病等）",
    ("kunai_std.stats.internal_validation:bootstrap_optimism", "seed"):
        "随机种子（结果可复现）",
    # ---- Meta 分析族 -----------------------------------------------------------
    ("kunai_std.stats.meta:meta_analysis", "study"): "研究标签列（作者+年份）",
    ("kunai_std.stats.meta:meta_analysis", "effect"): "效应量列（OR/RR/HR 或 MD）",
    ("kunai_std.stats.meta:meta_analysis", "se"): "标准误列（与 95%CI 二选一）",
    ("kunai_std.stats.meta:meta_analysis", "ci_low"): "95%CI 下限",
    ("kunai_std.stats.meta:meta_analysis", "ci_high"): "95%CI 上限",
    ("kunai_std.stats.meta:meta_analysis", "measure"): "效应量类型",
    ("kunai_std.stats.meta:meta_analysis", "model"): "合并模型",
    ("kunai_std.stats.meta_bias:meta_bias", "study"): "研究标签列",
    ("kunai_std.stats.meta_bias:meta_bias", "effect"): "效应量列",
    ("kunai_std.stats.meta_bias:meta_bias", "se"): "标准误列",
    ("kunai_std.stats.meta_bias:meta_bias", "ci_low"): "95%CI 下限",
    ("kunai_std.stats.meta_bias:meta_bias", "ci_high"): "95%CI 上限",
    ("kunai_std.stats.meta_bias:meta_bias", "measure"): "效应量类型",
    ("kunai_std.stats.meta_bias:meta_bias", "model"): "合并模型",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "study"): "研究标签列",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "effect"): "效应量列",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "se"): "标准误列",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "ci_low"): "95%CI 下限",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "ci_high"): "95%CI 上限",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "subgroup"): "亚组列（敏感性分析用）",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "measure"): "效应量类型",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "model"): "合并模型",
    ("kunai_std.stats.nma:network_meta", "study"): "研究标签列",
    ("kunai_std.stats.nma:network_meta", "treat1"): "干预 A 列（如 药物名）",
    ("kunai_std.stats.nma:network_meta", "treat2"): "干预 B 列（对照或另一种）",
    ("kunai_std.stats.nma:network_meta", "effect"): "效应量列",
    ("kunai_std.stats.nma:network_meta", "se"): "标准误列",
    ("kunai_std.stats.nma:network_meta", "ci_low"): "95%CI 下限",
    ("kunai_std.stats.nma:network_meta", "ci_high"): "95%CI 上限",
    ("kunai_std.stats.nma:network_meta", "measure"): "效应量类型",
    ("kunai_std.stats.nma:network_meta", "reference"): "参照干预（留空取第一个）",
    ("kunai_std.stats.nma:network_meta", "model"): "合并模型",
    # ---- 样本量计算 -----------------------------------------------------------
    ("kunai_std.stats.samplesize:sample_size", "kind"): "研究设计（决定公式）",
    ("kunai_std.stats.samplesize:sample_size", "p1"): "对照组率 p1（0–1）",
    ("kunai_std.stats.samplesize:sample_size", "p2"): "试验组率 p2（0–1）",
    ("kunai_std.stats.samplesize:sample_size", "p"): "预期率 p（单组，0–1）",
    ("kunai_std.stats.samplesize:sample_size", "delta"): "预期差值（绝对值）",
    ("kunai_std.stats.samplesize:sample_size", "sd"): "标准差（共同 SD）",
    ("kunai_std.stats.samplesize:sample_size", "hr"): "预期 HR（如 0.7）",
    ("kunai_std.stats.samplesize:sample_size", "power"): "把握度（1−β，常 0.8/0.9）",
    ("kunai_std.stats.samplesize:sample_size", "alpha"): "显著性水平 α（常 0.05）",
    ("kunai_std.stats.samplesize:sample_size", "ratio"): "两组例数比（1=等分配）",
    ("kunai_std.stats.samplesize:sample_size", "sensitivity"): "预期灵敏度",
    ("kunai_std.stats.samplesize:sample_size", "specificity"): "预期特异度",
    ("kunai_std.stats.samplesize:sample_size", "precision"): "允许误差（±精度）",
    ("kunai_std.stats.samplesize:sample_size", "params"): "其余参数（JSON，按设计填）",
    # ---- LLM 评测 -------------------------------------------------------------
    ("kunai_std.llm.evaluate:evaluate_llm", "output"): "模型输出列",
    ("kunai_std.llm.evaluate:evaluate_llm", "reference"): "参考答案列（金标准）",
    ("kunai_std.llm.evaluate:evaluate_llm", "model"): "模型名列（留空=单模型）",
    ("kunai_std.llm.evaluate:evaluate_llm", "case"): "病例 ID 列（配对比较必填）",
    ("kunai_std.llm.evaluate:evaluate_llm", "score"): "人工评分列（可选）",
    ("kunai_std.llm.evaluate:evaluate_llm", "task"): "任务类型",
    ("kunai_std.spectra:plsr", "X"): "光谱列（所有波长列）",
    ("kunai_std.spectra:plsr", "y"): "待预测指标列",
    # ---- 图谱 / 组学 / 结构化输入 ---------------------------------------------
    ("kunai_std.kg.query:query", "graph"): "图谱文件（graph.jsonl）",
    ("kunai_std.kg.query:query", "entity"): "起点实体（如 糖尿病肾病）",
    ("kunai_std.kg.query:query", "target"): "终点实体（找路径时填，可留空）",
    ("kunai_std.kg.query:query", "hops"): "跳数（1=邻居，2=两跳）",
    ("kunai_std.kg.graphrag:graph_answer", "graph"): "图谱文件（graph.jsonl）",
    ("kunai_std.kg.graphrag:graph_answer", "question"): "问题（针对图谱内容提问）",
    ("kunai_std.omics:ora", "genes"): "基因列表（文件路径或逗号串）",
    ("kunai_std.omics:ora", "gene_sets"): "基因集库（内置名或 gmt 路径）",
    ("kunai_std.omics:ora", "universe"): "背景基因（留空=通路并集）",
    ("kunai_std.omics:ssgsea_lite", "expr"): "表达矩阵文件（行=基因，列=样本）",
    ("kunai_std.omics:gsea_preranked", "ranks"): "排序表文件（基因, logFC）",
    ("kunai_std.omics:gsea_preranked", "gene_sets"): "基因集库（内置名或 gmt 路径）",
    ("kunai_std.omics:ssgsea_lite", "gene_sets"): "基因集库（内置名或 gmt 路径）",
    ("kunai_std.stats.r_advanced:r_cfa_ordinal", "structure"): "因子结构（JSON）",
    ("kunai_std.radiomics.roi:multi_region", "spacing"): "体素间距（mm，如 1,1,1）",
    ("kunai_std.spectra:cielab_from_rgb", "rgb"): "RGB 值（0–255）",
    ("kunai_std.tcm:pulse_features", "wave"): "波形采样点（逗号分隔）",
}


#: 入口级参数说明（同一参数在不同命令里含义不同时用）
ENTRY_HELP: dict[tuple[str, str], str] = {
    # ---- 预测模型与验证 -------------------------------------------------------
    ("kunai_std.stats.prediction:prediction_model", "y"):
        "真实结局（0/1）。这一列只用来算 AUC、校准与 NRI，不参与建模——"
        "所以本入口评价的是「别人给你的概率好不好」，不重新拟合模型。",
    ("kunai_std.stats.prediction:prediction_model", "prob"):
        "模型给出的**预测概率**（0–1 之间，不是风险评分或 logit 值）。"
        "若是评分（如 0–100 分），请先在「数据处理 → 标准化」或自行换算成概率，"
        "否则阈值与校准曲线全部失真。",
    ("kunai_std.stats.prediction:prediction_model", "n_bins"):
        "校准曲线的分组数，默认 10（十分位）。样本量小时改 5；"
        "每组例数少于 20 会让组内实际发生率很不稳。",
    ("kunai_std.stats.predflow:prediction_flow", "ratio"):
        "**训练集**比例：0.7 表示 70% 训练、30% 验证（常见做法）。"
        "填 0.3 就反过来了，模型只用三成数据拟合，AUC 会明显偏低。",
    ("kunai_std.stats.predflow:prediction_flow", "test_ratio"):
        "三集拆分时才用：0 表示只分训练+验证（推荐，样本量不大时别拆三份）；"
        "填 0.15 表示另留 15% 作测试集，此时训练比例按剩余部分再分。",
    ("kunai_std.stats.predflow:prediction_flow", "stepwise"):
        "none=只做单因素筛选（P<阈值者进多因素，最常用）；forward/backward/both=在单因素"
        "入选基础上再做逐步回归；p=按 AIC 逐步。**筛选会带来乐观偏倚**，变量少时优先 none。",
    ("kunai_std.stats.predflow:prediction_flow", "p_enter"):
        "单因素筛选的入选阈值，默认 0.05。临床预测模型常放宽到 0.10 或 0.20，"
        "以免漏掉单因素不显著但多因素有意义的变量——放宽后必须在方法学里写明。",
    ("kunai_std.stats.predflow:prediction_flow", "categorical"):
        "把性别、糖尿病这类分类变量勾上，否则会被当连续变量算（性别 男/女 → 无意义斜率）。",
    ("kunai_std.stats.predflow:prediction_flow", "split_col"):
        "已有划分列时填列名（如外部给的数据集标签），留空则按比例随机拆分。",
    ("kunai_std.stats.predflow:validate_prediction", "y"):
        "结局列（0/1）。两份（或三份）数据里必须**同名同编码**，否则验证集的事件会被判成缺失。",
    ("kunai_std.stats.predflow:validate_prediction", "train"):
        "训练集文件的服务器路径（如 data/pred_demo/train.csv）。**这份数据用来拟合模型**，"
        "上面选的「数据」只用于列出列名。",
    ("kunai_std.stats.predflow:validate_prediction", "valid"):
        "验证集文件路径，列结构必须与训练集一致。"
        "**不能把训练集再填一遍**——那样得到的是表观性能，报出来等于自欺。",
    ("kunai_std.stats.predflow:validate_prediction", "test"):
        "可选：真正的**外部**测试集（另一家医院/另一时间段）。留空则只报训练集与验证集。"
        "外部集的区分度通常低于内部验证，校准斜率更会明显偏离 1，这是正常现象。",
    ("kunai_std.stats.predflow:validate_prediction", "xs"):
        "最终模型里的自变量，两份数据都要有这些列。分类变量记得在下面单独勾选。",
    # ---- 机器学习线 -----------------------------------------------------------
    ("kunai_std.ml.fusion:fuse_views", "scores_ref"):
        "**一行一个样本、一列一个视图**的 CSV（如「临床」「影像」「组学」各一列预测概率）。"
        "表里若带「结局」列会自动当作参考集结局，比另外指定列更不容易错位。",
    ("kunai_std.ml.fusion:fuse_views", "scores_test"):
        "另一个队列的同结构矩阵（列名要和参考集一致）。留空则只给权重与参考集 AUC。",
    ("kunai_std.ml.fusion:fuse_views", "y_test"):
        "测试集矩阵自带「结局」列时这一项会被忽略；不自带才需要按上面选的那个数据表指定。",
    ("kunai_std.ml.fusion:fuse_views", "temperature"):
        "softmax 温度：0.05 时参考 AUC 差 0.02 约对应 1.5 倍权重；调到 1 以上接近等权平均。"
        "样本量小时权重本身不稳，别把小数位当精度。",
    ("kunai_std.ml.split:split_cohort", "by_time"):
        "按时间点做**时间外验证**时填这一列（如「入院年份」），配合 test_center 也能做"
        "「中心+时间」双重外部验证。留空则按 by_center 或随机拆分。",
    ("kunai_std.ml.workflow:run_ml_workflow", "positive"):
        "结局里哪个取值算「阳性」。0/1 编码填 1；是/否编码填「是」。"
        "填错会让 AUC 变成 1−AUC（0.3 会被当成「很差」，其实反过来才是好）。",
    ("kunai_std.gaps:g5", "device"):
        "cpu 最稳；cuda 需要本机有可用 GPU，否则会回退或报错。",
    ("kunai_std.adapters:dl_list_modules", "family"):
        "按类别筛选即插即用模块（注意力/动态卷积/多尺度融合/空间变换/域泛化/数据增强/训练策略）。"
        "选「全部」列出 13 个模块，含论文出处与装配方式。",
    ("kunai_std.adapters:dl_enhance", "backbone"):
        "先按名字建骨干，再装配模块——这个入口回答的是「加这个注意力，要多少参数」。",
    ("kunai_std.adapters:dl_enhance", "attn"):
        "SE / GAM / CA / SimAM / Triplet / FAN。一次只建议开一种，否则消融实验无法归因。",
    ("kunai_std.adapters:dl_enhance", "conv"):
        "ODConv 动态卷积会替换全部卷积核，参数量变化通常比注意力大一个量级。",
    ("kunai_std.adapters:dl_enhance", "stn"):
        "前置空间变换网络，常用于配准误差较大或扫描摆位不规范的影像。",
    ("kunai_std.adapters:dl_gradcam", "mask"):
        "手上有病灶勾画（png/nii/npy）就填上，会输出峰值命中、能量占比、top-k 精确率与 IoU。"
        "没有掩膜时只能看叠加图，无法判断热力是否真的落在病灶上。",
    ("kunai_std.adapters:dl_gradcam", "size"):
        "**热力图分辨率 = 最后特征图的尺寸**。ResNet 下采样 32 倍，输入 64 时特征图只有 2×2，"
        "插值回来是四块色块；要定位病灶请填 224 左右。",
    ("kunai_std.stats.km:km_analysis", "median_method"):
        "只影响中位生存时间的 95%CI，不改变中位数本身。log-log（默认）：区间保证落在 0~1、"
        "小样本更稳，投稿首选；log：R 的默认；plain：不做变换，容易越界，仅作对照；"
        "logit / arcsin：另有方差稳定考虑时用。方法学段要写明用了哪种。",
    ("kunai_std.stats.km:km_analysis", "censor"):
        "在删失时点画「+」。有删失就必须画 —— 不给删失标记，读者无法判断曲线尾部是"
        "真没人了还是都删失了。",
    ("kunai_std.stats.km:km_analysis", "risk_breaks"):
        "风险表每个时点下方的人数。留空自动按整数刻度取（如 0/10/20/30/40），"
        "并与横轴刻度对齐；手填要写成逗号分隔的数字，如 0,12,24,36,48。",
    ("kunai_std.stats.km:km_analysis", "p_xy"):
        "Log-rank P 写在图内哪个位置，按坐标轴比例给 (x,y)，默认 0.02,0.06 即左下角。"
        "曲线压到左下角时改到右上，如 0.55,0.85。",
    ("kunai_std.stats.km:km_analysis", "conf_int"):
        "画 95%CI 置信带。多组叠加时带子会互相遮挡，正式图里常改成只画带子不填充"
        "或干脆关掉，正文给中位数 CI 即可。",
    ("kunai_std.stats.km:km_analysis", "p_value"):
        "图上是否标 Log-rank P。P 只说明「曲线有差异」，不能替代各组中位数与事件数。",
    ("kunai_std.stats.km:km_analysis", "risk_table"):
        "KM 图下的 Number at risk 表。随访时间长、删失多时必给，否则曲线尾部不可信。",
    ("kunai_std.stats.km:km_analysis", "title"):
        "图内标题。期刊图通常不留图内标题（图注写在外面），留空即用默认"
        "「Kaplan-Meier 生存曲线」。",
    ("kunai_std.stats.competing:competing_risk", "status"):
        "状态编码列：0=删失，目标事件编码（默认 1）以外的非 0 值都算竞争事件。"
        "编码是 1/2/3 还是 0/1/2 都行，只要在这里把「目标事件」指对。",
    ("kunai_std.stats.competing:competing_risk", "cause"):
        "哪一码算目标事件（如 1=通路失功）。不填默认 1。填错会把竞争事件当成目标"
        "事件，结论方向会整个反过来。",
    ("kunai_std.stats.competing:competing_risk", "horizon"):
        "要报的时点（月），如 12 / 24 / 36。该时点的累积发生率与 95%CI 会单独出一张"
        "表；留空取随访时间的 75% 分位。",
    ("kunai_std.stats.competing:competing_risk", "show_competing"):
        "同图叠加竞争事件的累积发生率（虚线）。用于说明「竞争事件确实不少，不能按"
        "删失处理」。注意它和 1−KM 不是一回事。",
    ("kunai_std.stats.competing:competing_risk", "risk_table"):
        "图下 Number at risk 表，与 KM 图一致。随访长了、风险集见底时必须给。",
    ("kunai_std.stats.competing:competing_risk", "risk_breaks"):
        "风险表时点。留空自动取整刻度（如 0/10/20/30/40）并与横轴对齐；"
        "手填如 0,12,24,36,48。",
    ("kunai_std.stats.diagnostic:diagnostic_test", "gold"):
        "金标准/确诊结果列，取值 0/1（1=有病）。三分类及以上的金标准要先二分化，"
        "否则算不出敏感度、特异度。",
    ("kunai_std.stats.diagnostic:diagnostic_test", "test"):
        "被评价的检验指标列（连续或二分类都可以）。AUC 与其 95%CI 用 DeLong 法。",
    ("kunai_std.stats.diagnostic:diagnostic_test", "rule"):
        "切点怎么定：youden（约登指数最大，最常用）/ closest（离左上角最近）/ "
        "fixed（用下面填的预设切点）。由数据搜出来的切点属探索性，外推前要另找队列验证。",
    ("kunai_std.stats.diagnostic:diagnostic_test", "direction"):
        "greater：指标越大越像有病（CRP、NGAL 等）；less：越小越像有病（白蛋白、"
        "补体等）。方向选错会得到 AUC<0.5、Se=100% / Sp=0% 这种反向结果。",
    ("kunai_std.stats.diagnostic:diagnostic_test", "cutoff"):
        "预设切点（按原始单位填）。填了就按它切，配合规则选 fixed；留空则按规则自动搜索。",
    ("kunai_std.stats.missing:detect_outliers", "method"):
        "boxplot：1.5×IQR（默认，不假设分布）；z：|z|>3（受极端值影响，容易漏检）；"
        "mad：稳健 z（推荐用于偏态数据）；mahalanobis：多变量联合离群（需 ≥2 个变量）。",
    ("kunai_std.stats.missing:detect_outliers", "threshold"):
        "阈值倍数。箱线法默认 1.5（填 3 表示只看极端离群）；z 法默认 3；MAD 法默认 3.5。",
    ("kunai_std.stats.missing:winsorize_report", "limits"):
        "两个分位点，默认 0.01,0.99（把最低 1% 与最高 1% 压到分位点的值）。"
        "改动比例超过 10% 说明这已经不是处理极端值，应先查数据质量。",
    ("kunai_std.stats.missing:winsorize_report", "cols"):
        "要缩尾的连续变量。分类变量不要放进来（分位点对 0/1 没有意义）。",
    ("kunai_std.stats.missing:impute_and_pool", "xs"):
        "进入模型的自变量，其中**含缺失的变量也要放进来**——不放进来它就不会被插补。"
        "插补模型用其余所有变量（含结局）预测该变量，这是 MICE 的标准做法。",
    ("kunai_std.stats.missing:impute_and_pool", "m"):
        "插补份数，常用 5–20。缺失比例越高、FMI 越大，m 应越大；"
        "m=5 在多数临床数据足够，但要报 FMI 让人判断。",
    ("kunai_std.stats.missing:impute_and_pool", "max_iter"):
        "链式方程的迭代轮数，默认 10。一般 5–20 轮即收敛。",
    ("kunai_std.stats.missing:impute_and_pool", "method"):
        "pmm（预测均值匹配，推荐）：从观测值里找近邻，插补值不会越界；"
        "norm（正态回归）：会插出负数或超出范围的值。",
    ("kunai_std.stats.missing:impute_and_pool", "family"):
        "binomial：二分类结局（输出 OR）；gaussian：连续结局（输出 β）。",
    ("kunai_std.stats.missing:impute_and_pool", "categorical"):
        "强制按分类处理的变量（如用 1/2/3 编码的分期）。不标的话会被当连续变量插补。",
    ("kunai_std.stats.missing:impute_and_pool", "y"):
        "结局变量。结局通常也应放进插补模型（含结局是 MAR 假设下的推荐做法），"
        "本模块默认把 y 与 xs 一起插补。",
    ("kunai_std.stats.nri_idi:nri_idi", "p_old"):
        "旧（基线）模型的预测概率列，0–1。注意是概率不是风险评分；"
        "Cox 模型请先把线性预测值转成 t0 时刻事件概率。",
    ("kunai_std.stats.nri_idi:nri_idi", "p_new"):
        "新模型（加了新指标）的预测概率列，与 p_old 必须是同一批病人、同一时点。",
    ("kunai_std.stats.nri_idi:nri_idi", "cuts"):
        "风险分层切点，默认 0.2,0.4（即 <20%、20–40%、>40%）。"
        "必须与临床实际的分层一致；换一套切点 NRI 的大小甚至显著性都会变。",
    ("kunai_std.stats.nri_idi:nri_idi", "t0"):
        "生存结局的评价时点（与随访时间同单位）。给了 time 与 event 才会走生存 NRI，"
        "此时两个概率列应是该时点的事件概率。",
    ("kunai_std.stats.nri_idi:nri_idi", "n_boot"):
        "Bootstrap 次数，默认 1000。NRI/IDI 的 P 值来自 Bootstrap 分布，"
        "次数太少 P 值不稳（小于 200 基本没用）。",
    ("kunai_std.stats.threshold:threshold_analysis", "breakpoints"):
        "可选，手工指定几个候选切点（如 3,4,5）。留空则在暴露的 10%–90% 分位之间"
        "等距搜索 50 个点；真拐点可能在两端之外，此时应扩大范围或用 RCS 先看形状。",
    ("kunai_std.stats.threshold:threshold_analysis", "n_boot"):
        "切点 θ 的 Bootstrap 95%CI 次数，默认 200。θ 是估出来的，只报点值会被质疑"
        "稳定性；设为 0 则跳过（快很多，但表里 θ 的 CI 为空）。",
    ("kunai_std.stats.threshold:threshold_analysis", "n_grid"):
        "切点搜索网格点数。50 已足够精细（步长约为暴露范围的 1/50）。",
    ("kunai_std.stats.threshold:threshold_analysis", "smooth"):
        "是否额外出一张 LOESS 平滑曲线（不假设函数形式，用来先看形状）。",
    ("kunai_std.stats.threshold:threshold_analysis", "smooth_span"):
        "平滑带宽 0–1，默认 0.6。越小越灵活、越容易把噪声当成拐点。",
    ("kunai_std.stats.threshold:threshold_analysis", "family"):
        "linear：连续结局；logistic：二分类结局（曲线为预测概率）；cox：生存结局，"
        "需同时选随访时间与事件列（曲线为相对风险）。",
    ("kunai_std.stats.trend:linear_trend", "exposure"):
        "等级变量（Q1–Q4、BMI 分组、CKD 分期）或连续变量。等级会按数字感知排序后"
        "编成 1,2,3… 分；连续变量直接用原值，此时 P for trend 就是线性关联检验。",
    ("kunai_std.stats.trend:linear_trend", "scores"):
        "可选，给各水平指定得分（用组中位数更贴近真实剂量），如 1,2,3 或"
        " 22.5,25.1,28.4。留空按 1,2,3… 等距编码。",
    ("kunai_std.stats.trend:linear_trend", "family"):
        "linear：连续结局（β）；logistic：二分类结局（OR）；cox：生存结局，"
        "需同时选随访时间与事件列（HR）。",
    ("kunai_std.stats.trend:linear_trend", "covariates"):
        "校正协变量。趋势检验的 P 值对校正集敏感，报告时要写清校正了哪些。",
    ("kunai_std.stats.trend:rcs_analysis", "knots"):
        "样条节点数。填 4 最常用；填 auto 会按 AIC（或 BIC）在 3–5 之间自动选，"
        "并输出比较表。n<200 建议 3 个节点，节点越多越容易过拟合。",
    ("kunai_std.stats.trend:rcs_analysis", "ref"):
        "参考值：曲线在该点 OR/HR=1。默认取暴露的中位数；有临床参考点就填它"
        "（如 BMI=24、eGFR=60），曲线更好解读。",
    ("kunai_std.stats.trend:rcs_analysis", "criterion"):
        "自动选节点时按 AIC 还是 BIC。AIC 偏复杂（易选 5 节点），BIC 偏简洁；"
        "两者不一致时以结论方向是否改变为准。",
    ("kunai_std.stats.trend:rcs_analysis", "family"):
        "linear：连续结局（纵轴 β）；logistic：二分类结局（纵轴 OR）；"
        "cox：生存结局，需同时选随访时间与事件列（纵轴 HR）。",
    ("kunai_std.stats.trend:rcs_analysis", "alpha"):
        "置信带透明度（0–1），论文里一般 0.15–0.25。",
    ("kunai_std.stats.subgroup:subgroup_analysis", "forest_colors"):
        "可选，留空用默认蓝/粉配色。要自定义就写 JSON，如 "
        "{\"point\":\"#2f54eb\",\"overall\":\"#eb2f96\",\"ci\":\"#595959\"}，一般不需要改。",
    ("kunai_std.stats.subgroup:subgroup_analysis", "subgroups"):
        "分层变量（可多选，需为分类变量）。连续变量会按中位数二分并提示——"
        "二分会丢信息，能用原始连续变量做交互时优先用别的入口。",
    ("kunai_std.stats.subgroup:subgroup_analysis", "family"):
        "logistic：二分类结局，效应为 OR；cox：生存结局，需同时选随访时间与事件列，效应为 HR；"
        "linear：连续结局，效应为 β。",
    ("kunai_std.stats.subgroup:subgroup_analysis", "exposure_type"):
        "auto：两水平自动按 0/1 编码、否则按连续处理；binary：非 0 一律记为 1；"
        "continuous：强制当连续变量，报的是每增加 1 单位的效应。",
    ("kunai_std.stats.subgroup:subgroup_analysis", "min_events"):
        "亚组内事件数低于此值时不做估计（森林图留空）。10 例 2 个事件的 OR 置信区间"
        "宽到没有信息量，画进去反而误导读者。",
    ("kunai_std.stats.subgroup:subgroup_analysis", "min_n"):
        "亚组内样本量低于此值时不估计，只列 n。",
    ("kunai_std.stats.subgroup:subgroup_analysis", "adjust"):
        "每个亚组模型内校正的协变量。给了它就会同时输出未校正与校正两套结果，"
        "投稿以校正后为主。不要放亚组变量本身，也不要把结局的下游变量放进来。",
    ("kunai_std.stats.mediation:mediation_analysis", "exposure"):
        "暴露/自变量 X（连续或二分类）。二分类写成 0/1 或 是/否，也可直接放中文分组名。",
    ("kunai_std.stats.mediation:mediation_analysis", "mediator"):
        "中介变量 M（需为连续变量）：介于暴露与结局之间、被暴露改变的那一环，如炎症指标、心功能指标。",
    ("kunai_std.stats.mediation:mediation_analysis", "family"):
        "linear：结局为连续变量（效应可加减，中介比例有意义）；logistic：结局为二分类（ACME 在对数优势尺度，比例只作参考）。",
    ("kunai_std.stats.mediation:mediation_analysis", "exposure_level"):
        "二分类暴露时指定参照水平（如「对照」）；留空按 0/1 编码，暴露项即 1 vs 0。",
    ("kunai_std.stats.survpred:survival_prediction", "risk"):
        "风险评分列，必须「越大越危险」（Cox 线性预测值、影像组学评分、风险评分卡总分都行）。若方向相反，C-index 会小于 0.5，程序会告警。",
    ("kunai_std.stats.survpred:survival_prediction", "horizon"):
        "主评价时点（月/年，与随访时间同单位）。AUC、校准、DCA 都按这个时点算；留空取随访时间中位数。",
    ("kunai_std.stats.survpred:survival_prediction", "n_boot"):
        "C-index 的 Bootstrap 置信区间次数（Harrell 版本，无需 IPW）。",
    ("kunai_std.causal:iv_result", "instruments"):
        "工具变量：必须影响暴露、且只能通过暴露影响结局（排他性）。常用的有距离、政策实施时间、医师处方偏好、基因变异。工具越弱结论越不可靠，先看第一阶段 F。",
    ("kunai_std.causal:iv_result", "treat"):
        "内生处理变量（连续或 0/1）。若它其实是外生的，DWH 检验会告诉你用 OLS 就够。",
    ("kunai_std.causal:iv_result", "outcome"):
        "结局变量，需为连续变量（2SLS 是线性模型；二分类结局请用 2SRI 或双 probit）。",
    ("kunai_std.causal:iv_result", "covariates"):
        "外生协变量：与暴露、结局相关但不含内生变量本身。留空则只用截距。",
    ("kunai_std.causal:evalue_result", "estimate"):
        "把论文里报告的效应值原样填进来（2.1 就填 2.1，不要填 1.10）。小于 1 的保护性关联也可以填，程序会自动按倒数处理。",
    ("kunai_std.causal:evalue_result", "ci_low"):
        "95%CI 下限。填了下限和上限，程序会额外给出「把 CI 推到跨 1 所需的强度」。",
    ("kunai_std.causal:evalue_result", "ci_high"): "95%CI 上限。",
    ("kunai_std.causal:evalue_result", "measure"):
        "效应量类型：RR 直接用；OR 用 sqrt 近似转换（罕见结局才接近 RR）；HR 用 0.5 次幂近似。这一步是近似，方法学段要写明。",
    ("kunai_std.causal:evalue_result", "label"):
        "可选的说明文字，如「CVC vs AVF 的通路失功风险」，只影响图注与结果文本。",
    ("kunai_std.causal:iptw_result", "estimand"):
        "ATE：回答「如果所有人都接受处理」，权重 1/ps 与 1/(1−ps)，极端权重最多；"
        "ATT：回答「对实际接受处理的人」，对照用 ps/(1−ps)，更稳；"
        "ATO（重叠权重）：正性假设最弱、极端权重最少，近年推荐用于有正性问题的数据。",
    ("kunai_std.causal:iptw_result", "trim"):
        "把最大的那部分权重压到指定分位数（默认 0.99，即压掉最大 1%）。"
        "填 0 关闭。不截尾时少数极端权重会主导结果，ESS 会明显下降。",
    ("kunai_std.causal:iptw_result", "outcome"):
        "结局变量，连续或 0/1 均可；0/1 时效应是风险差（边际）。",
    ("kunai_std.causal:iptw_result", "covariates"):
        "进入倾向评分模型的混杂因素，与 PSM 同一套要求：只放真正的混杂，别放结局的下游变量。",
    ("kunai_std.stats.psm:psm", "treat"):
        "暴露/处理变量：0/1 或任意两水平（如 AVF/CVC），两水平会按出现顺序编码为 0/1，"
        "报告时会还原原始标签。三分类及以上请先合并或改用多组方法。",
    ("kunai_std.stats.psm:psm", "covariates"):
        "进入倾向评分模型的混杂因素。只放「匹配前确实不平衡或临床认为必须校正」的变量；"
        "把结果变量或其下游变量放进来会引入过度校正偏倚。",
    ("kunai_std.stats.psm:psm", "caliper"):
        "卡钳宽度，单位是 logit(PS) 的标准差倍数，0.2 为 Rosenbaum 惯例。卡钳越小越严格，但丢弃的样本越多。",
    ("kunai_std.stats.psm:psm", "ratio"):
        "1:k 匹配比。提高比例能多留处理组，但会引入更差的匹配质量，需同时看 SMD。",
    ("kunai_std.stats.prediction:nomogram", "xs"):
        "参与建模的自变量。分类变量（性别、分级等）也要放进来，再在下面那一栏标注"
        "哪些是分类；只填在「分类变量」里不会进模型。",
    ("kunai_std.stats.prediction:nomogram", "categorical"):
        "xs 里哪几列按分类处理（哑变量，取第一个水平为参照）。"
        "不标的话数值编码会被当成连续变量，每增加 1 单位算一次。",
    ("kunai_std.stats.prediction:nomogram", "y"):
        "结局列（0/1，1=发生事件）。列线图只支持线性可加的 logistic 模型。",
    ("kunai_std.stats.prediction:dca", "models"):
        "要比较的预测概率列（0–1，可多列）。给的是原始指标值（如 NGAL 138）会直接报错："
        "阈值概率对原始指标值没有意义。",
    ("kunai_std.stats.prediction:dca", "t_min"):
        "阈值扫描下限，默认 0.01。临床上关心的是 10%–50%，把范围缩小图会更好读。",
    ("kunai_std.stats.prediction:dca", "t_max"):
        "阈值扫描上限，默认 0.99。低于 1 是必须的（pₜ=1 时净收益公式分母为 0）。",
    ("kunai_std.stats.prediction:dca", "n_points"):
        "阈值扫描点数，默认 99（步长约 1%）。点太少曲线会呈折线。",
    ("kunai_std.stats.prediction:dca", "n_boot"):
        "净收益的 Bootstrap 置信带次数，默认 200。曲线密集时可关掉（填 0）免得糊成一片。",
    ("kunai_std.stats.calibration:calibration_binary", "p"):
        "模型输出的预测概率列（0–1）。注意不是风险评分、也不是原始指标值；"
        "超出 0–1 会直接报错提示。",
    ("kunai_std.stats.calibration:calibration_binary", "y"):
        "实际结局列（0/1，1=发生事件）。",
    ("kunai_std.stats.calibration:calibration_binary", "g"):
        "Hosmer-Lemeshow 的分箱数，默认 10（十分位）。样本小时会自动减少组数；"
        "分箱太少会掩盖校准偏差，太多则每箱人数不足。",
    ("kunai_std.stats.calibration:calibration_binary", "n_boot"):
        "校准斜率、截距、Brier 的 95%CI 用 Bootstrap 估计，默认 200 次。",
    ("kunai_std.stats.diagnostic:auc_compare", "models"):
        "要比较的几个指标或模型输出列（至少两列）。两两之间做配对 DeLong 检验，"
        "同一批病人、同一结局，不能是不同数据集的结果。",
    ("kunai_std.stats.diagnostic:auc_compare", "reference"):
        "作为参照的旧模型列。填了它才会算 NRI 与 IDI（其余各列分别 vs 它）。"
        "NRI/IDI 要求列里是 0–1 的预测概率，原始指标值算不了。",
    ("kunai_std.stats.diagnostic:auc_compare", "correct"):
        "两两比较的次数多，必须校正：fdr（BH，推荐）/ bonferroni（保守）/ none（只报 P）。"
        "论文里报 q 值，只报 P 会被审稿人点出来。",
    ("kunai_std.stats.diagnostic:auc_compare", "cuts"):
        "分类 NRI 的风险分层切点，默认 0.2,0.4（即 <20%、20–40%、>40%）。"
        "要与临床实际的风险分层一致，不能为了好看而挑。",
    ("kunai_std.stats.diagnostic:auc_compare", "nri"):
        "是否算 NRI/IDI。AUC 对中间风险人群的重分类不敏感，AUC 没变也可能有临床价值，"
        "这部分收益要看 NRI。",
    ("kunai_std.stats.diagnostic:diagnostic_test", "title"):
        "图内标题。期刊图一般不留图内标题（图注写在外面），留空即用默认「ROC 曲线」。",
    ("kunai_std.stats.competing:competing_ph", "cause"):
        "哪一码算目标事件（如 1=通路失功）。其他非 0 值自动视为竞争事件（如 2=死亡）。",
    ("kunai_std.stats.competing:competing_ph", "transform"):
        "Schoenfeld 残差的时间变换：km（默认，Kaplan-Meier 变换）/ rank（秩）/ identity（原始时间）/ log。"
        "四个都试、只报最显著的那个等于挑选结论，方法学段要写明选的是哪个。",
    ("kunai_std.stats.competing:competing_ph", "event"):
        "事件编码列：0=删失、1=目标事件、2=竞争事件（编码不同时用上面的「目标事件编码」指定）。",
    ("kunai_std.adapters:cox_pred_val", "xs"):
        "最终模型保留的自变量。模型本身在训练集上拟合，验证集只用来评价 —— "
        "验证集参与挑变量会让 C-index 虚高。",
    ("kunai_std.adapters:cox_pred_val", "split_ratio"):
        "没有独立验证集时按此比例随机拆分；上传第二份数据后本项失效。常用 0.3。",
    ("kunai_std.adapters:cox_pred_val", "times"):
        "算时间依赖 AUC 与校准的时点（与随访时间同单位）。留空时自动取随访时间的"
        "25%/50%/75% 分位 —— 写死 12/36/60 在随访较短的队列里会算出空风险集。",
    ("kunai_std.adapters:cox_pred_val", "n_boot"):
        "Bootstrap 重采样次数，用于 C-index 的 95%CI；300–1000 足够，越大越慢。",
    ("kunai_std.adapters:cox_pred_val", "categorical"):
        "分类自变量（如 糖尿病 有/无），会先哑变量化再进模型。",
    ("kunai_std.stats.ph:cox_counting", "start"):
        "每个时段的起点。一个人的随访被拆成多行，就是靠 start/stop 首尾相接表达"
        "（如 0–3、3–6、6–9），风险集按 (start, stop] 计算。",
    ("kunai_std.stats.ph:cox_counting", "stop"):
        "每个时段的终点。事件只记在发生事件的那一行（该行末 event=1），同一人的其他行 event=0。",
    ("kunai_std.stats.ph:cox_counting", "id_col"):
        "受试者编号列（如 P001）。用于报告实际人数，并避免把同一人的多段记录误当独立样本。",
    ("kunai_std.stats.ph:cox_counting", "xs"):
        "自变量；其中有随时间变化的（如每段复查的 CRP、用药剂量），这正是本模型相对普通 Cox 的价值。",
    ("kunai_std.stats.ph:cox_timevarying", "tt"):
        "交互项用的时间变换：log(t)（默认，相当于效应按对数时间线性变化）/ identity 即 t 本身 / sqrt(t)。"
        "三者都试一遍、挑交互最不显著的那个，等于替模型找了一个更好看的结论（多重比较），"
        "应在方法学段写明为何选它。",
    ("kunai_std.stats.ph:cox_timevarying", "xs"):
        "要检验「效应是否随时间变化」的变量（可多选）。每行输出主效应与时间交互两项。",
    ("kunai_std.stats.ph:cox_timevarying", "event"):
        "事件指示（1=事件，0=删失）。",
    ("kunai_std.stats.psm_flow:psm_km", "treat"):
        "处理/暴露变量：两水平（如 导管/内瘘、用药/未用药）。软件按其中一类为 1 做倾向评分。",
    ("kunai_std.stats.psm_flow:psm_km", "dataset"):
        "both 画匹配前后两幅（推荐，审稿人要看对比）；before 只看匹配前；after 只看匹配后。",
    ("kunai_std.stats.psm_flow:psm_km", "caliper"):
        "卡钳：以 logit(PS) 的标准差为单位，0.2 是惯例；匹配对数太少时放宽到 0.25–0.3，"
        "但要在方法学段写明。",
    ("kunai_std.stats.psm_flow:psm_km", "ratio"):
        "匹配比例：1 = 1:1，2 = 1:2；比例越高样本越多但偏差也更大。",
    ("kunai_std.stats.psm_flow:psm_km", "median_method"):
        "中位生存时间 CI 的变换：log（默认）/ log-log / plain / logit / arcsin。中位数本身不变。",
    ("kunai_std.stats.psm_flow:psm_km", "fmt"):
        "png 用于预览与 PPT；pdf 是矢量图，投稿排版更清晰。",
    ("kunai_std.stats.predflow:cox_prediction_flow", "ratio"):
        "训练集占比，常用 0.7。拆分时按事件分层，保证两集事件率接近。",
    ("kunai_std.stats.predflow:cox_prediction_flow", "test_ratio"):
        "若要三集（训练/测试/验证），填测试集占比（如 0.15），train 与 test 用于选变量、valid 只评一次。"
        "留 0 表示只拆两集。",
    ("kunai_std.stats.predflow:cox_prediction_flow", "split_col"):
        "如果数据里已经有拆分标记列（取值如 训练集/验证集），填列名即可复用它，不再随机拆分；"
        "留空则按比例随机拆分。",
    ("kunai_std.stats.predflow:cox_prediction_flow", "times"):
        "算时间依赖 AUC、校准与列线图的时点（与随访时间同单位，默认 12/36/60 月）。"
        "超出随访范围的点会被自动剔除，只保留有足够事件的时点。",
    ("kunai_std.stats.poisson:poisson_regression", "y"):
        "计数结局：非负整数（住院次数、发作次数、并发症数）。连续变量请用线性或 logistic 回归。",
    ("kunai_std.stats.poisson:poisson_regression", "offset"):
        "暴露量/观察时长（如随访人年、住院日），模型自动取对数。填了它，IRR 表示"
        "「发生率之比」而非次数之比；随访时长不一致时必须填，否则随访久的人次数天然更多。",
    ("kunai_std.stats.poisson:poisson_regression", "family"):
        "poisson：方差=均值的假设；nb：负二项，允许过离散。先跑 poisson 看诊断表的"
        "Pearson χ²/df 与 CT 检验，>1.5 或 P<0.05 就改 nb。选 nb 时会顺带给出两者的似然比检验。",
    ("kunai_std.stats:multinom", "reference"):
        "以哪一类作为参照。留空时取样本量最大的类（估计最稳）；"
        "临床报告常指定「正常/对照」为参考，换掉之后所有 RRR 的解释方向随之改变。",
    ("kunai_std.stats:multinom", "y"):
        "多分类结局列（3 类及以上，无序）：如腺癌/鳞癌/其他。有等级顺序请改用有序 logistic。",
    ("kunai_std.stats:multinom", "xs"):
        "自变量（可多选）；分类自变量自动哑变量化，参考水平取排序第一个。",
    ("kunai_std.stats:multinom", "plot"):
        "出混淆矩阵热图（训练集自身表现，不是验证集结果）。",
    ("kunai_std.stats.predflow:train_screen", "y"):
        "二分类结局列：0/1、是/否，或两个分组名（如 TB / Cured TB）。"
        "筛选必须只在训练集里做，验证集不参与，否则 AUC 会虚高。",
    ("kunai_std.stats.predflow:train_screen", "xs"):
        "候选自变量（可多选）。每个变量先单独算单因素 OR，P 小于入选标准才进多因素模型。",
    ("kunai_std.stats.predflow:train_screen", "p_enter"):
        "单因素入选标准：0.05 常用、0.10 较宽松（少漏混杂）、留空=全部进入。"
        "这一步只是筛变量，不是最终结论。",
    ("kunai_std.stats.predflow:train_screen", "forced"):
        "无论单因素 P 多少都强制进模型的变量（年龄、性别这类公认混杂）。",
    ("kunai_std.stats.predflow:train_screen", "stepwise"):
        "none 不做逐步（推荐）/ forward 向前 / backward 向后 / both 双向 / p 按 P 值双向。",
    ("kunai_std.stats.predflow:train_screen", "p_step"):
        "逐步回归的进出阈值，默认 0.05。",
    ("kunai_std.stats.predflow:train_screen", "plot"):
        "出单因素与多因素两张森林图。",
    ("kunai_std.stats.predflow:train_screen", "export"):
        "导出 Table 2 的三线表：word 出 docx、excel 出 xlsx，可逗号多选（如 word,excel）。",
    ("kunai_std.stats.adjust:cox_adjusted", "exposure"):
        "焦点暴露：方案里预先写定的主要暴露，模型围绕它逐层校正，看效应是否稳定。",
    ("kunai_std.stats.adjust:cox_adjusted", "confounders"):
        "需要校正的混杂因素：按临床先验指定（年龄、性别、合并症），不要按 P 值挑。",
    ("kunai_std.stats.adjust:cox_adjusted", "exposure_scale"):
        "连续暴露的单位：raw 原始单位（默认）/ iqr 每 1 个四分位间距 / sd 每 1 个标准差。"
        "原始单位的 β 常是「每升高 1 个单位」这种没有临床含义的数字，按 IQR 缩放才能写进论文。",
    ("kunai_std.stats.adjust:cox_adjusted", "trend"):
        "是否给 P for trend。连续暴露会先按四分位分成 Q1–Q4、以组中位数为得分，"
        "与主模型的 P 不是同一个数；暴露本身已是等级变量时按水平顺序赋 1…k。",
    ("kunai_std.stats.adjust:logistic_adjusted", "exposure"):
        "焦点暴露：方案里预先写定的主要暴露，模型围绕它逐层校正，看效应是否稳定。",
    ("kunai_std.stats.adjust:logistic_adjusted", "confounders"):
        "需要校正的混杂因素：按临床先验指定（年龄、性别、合并症），不要按 P 值挑。",
    ("kunai_std.stats.adjust:logistic_adjusted", "exposure_scale"):
        "连续暴露的单位：raw 原始单位（默认）/ iqr 每 1 个四分位间距 / sd 每 1 个标准差。"
        "原始单位的 β 常是「每升高 1 个单位」这种没有临床含义的数字，按 IQR 缩放才能写进论文。",
    ("kunai_std.stats.adjust:logistic_adjusted", "trend"):
        "是否给 P for trend。连续暴露会先按四分位分成 Q1–Q4、以组中位数为得分，"
        "与主模型的 P 不是同一个数；暴露本身已是等级变量时按水平顺序赋 1…k。",
    ("kunai_std.stats.adjust:linear_adjusted", "y"):
        "连续结局列（数值型）：如血压、评分、生化指标。效应值报 β。",
    ("kunai_std.stats.adjust:logistic_adjusted", "y"):
        "二分类结局列：0/1、是/否、阳性/阴性，或两个分组名（如 病例/对照）。效应值报 OR。",
    ("kunai_std.stats.adjust:cox_adjusted", "time"):
        "随访时间列（数值，单位在方法学段写明：月/年）；删失按事件列 0/1 处理。",
    ("kunai_std.stats.adjust:cox_adjusted", "event"):
        "事件指示列：1=发生终点事件，0=删失。",
    ("kunai_std.stats.adjust:linear_adjusted", "exposure"):
        "焦点暴露：方案里预先写定的主要暴露，模型围绕它逐层校正，看效应是否稳定。",
    ("kunai_std.stats.adjust:linear_adjusted", "confounders"):
        "需要校正的混杂因素：按临床先验指定（年龄、性别、合并症），不要按 P 值挑。",
    ("kunai_std.stats.adjust:linear_adjusted", "exposure_scale"):
        "连续暴露的单位：raw 原始单位（默认）/ iqr 每 1 个四分位间距 / sd 每 1 个标准差。"
        "原始单位的 β 常是「每升高 1 个单位」这种没有临床含义的数字，按 IQR 缩放才能写进论文。",
    ("kunai_std.stats.adjust:linear_adjusted", "trend"):
        "是否给 P for trend。连续暴露会先按四分位分成 Q1–Q4、以组中位数为得分，"
        "与主模型的 P 不是同一个数；暴露本身已是等级变量时按水平顺序赋 1…k。",
    ("kunai_std.stats.logistic_reg:logistic_regression", "regression_type"):
        "binary 二元（OR）/ multinomial 无序多分类（RRR，不是 OR）/ ordinal 有序多分类（比例优势 OR）。"
        "结局只有两个水平选 binary；三个及以上且有序（轻/中/重、I/II/III）选 ordinal。",
    ("kunai_std.stats.logistic_reg:logistic_regression", "level_order"):
        "结局各水平的先后顺序，逗号分隔，如 轻度,中度,重度。有序结局必填：顺序反了 OR 的方向就反了。"
        "留空时按「数值大小 → 常见有序词表 → 字符编码」自动判断，并会在结果里写明依据。",
    ("kunai_std.stats.logistic_reg:logistic_regression", "candidates"):
        "候选自变量（可多选）：先各自算单因素，P 小于入选标准的才进多因素模型。",
    ("kunai_std.stats.logistic_reg:logistic_regression", "y"):
        "结局列。二元：0/1、是/否、两个分组名；多分类：三个及以上水平的分组名（不要手动编码成数字）。",
    ("kunai_std.stats.logistic_reg:logistic_regression", "stepwise"):
        "none 不做逐步（推荐：按临床先验保留变量）/ forward 向前 / backward 向后 / both 双向 / p 按 P 值双向。",
    ("kunai_std.stats.logistic_reg:logistic_regression", "p_step"):
        "逐步回归的进出阈值，默认 0.05；探索性放宽到 0.1 时要在方法学段写明。",
    ("kunai_std.stats.logistic_reg:logistic_regression", "p_enter"):
        "单因素入选多因素的标准，常用 0.1（写 0.05 更保守）；留空=不限制、全部候选进入。",
    ("kunai_std.stats.logistic_reg:logistic_regression", "r_code"):
        "同时导出 R 复现代码（analysis.R），含 ordered/factor 的水平设定，换机也能跑出同一结果。",
    ("kunai_std.stats.hypothesis:hypothesis_test", "kind"):
        "t2=成组 t（两组独立）/ mw=秩和（偏态或小样本）/ paired 配对 t / "
        "wilcoxon 配对秩和 / t1 单样本 / chi2 卡方或 Fisher / variance 方差齐性 / anova 多组。",
    ("kunai_std.stats.hypothesis:hypothesis_test", "method"):
        "auto（推荐）：先做正态性判断，偏态自动改用秩和；t：强制 t 检验；wilcoxon：强制秩和。",
    ("kunai_std.adapters:stats_merge", "how"):
        "concat：两张表结构相同，纵向拼起来（多中心/多批次）；left：保留主表全部行；"
        "inner：只保留两张表都有的键；outer：全部保留。",
    ("kunai_std.stats.trial:prepost_analysis", "baseline"):
        "干预前基线值列。多指标时选多列，与随访列一一对应。",
    ("kunai_std.stats.trial:prepost_analysis", "followup"):
        "干预后随访值列。多指标时与基线列等长配对。",
    ("kunai_std.stats.trial:prepost_analysis", "normality"):
        "auto=按差值正态性逐组判定（推荐）；normal/skewed=强制正态/偏态。",
    ("kunai_std.stats.trial:prepost_analysis", "posthoc"):
        "多组时的事后两两比较：tukey（默认）/ lsd / bonferroni / scheffe / "
        "dunnett（以第一组为对照）/ dunn / wilcoxon；只有 2 组时不生成此表。",
    ("kunai_std.stats.trial:prepost_analysis", "transpose"):
        "row=指标为行、组别为列（默认，适合指标多）；col=指标为列（适合指标少、组别多）。",
    ("kunai_std.stats.trial:change_analysis", "baseline"):
        "基线列（治疗前）。多指标时选多列，与终点列一一对应；只选一个基线列可配多个终点。",
    ("kunai_std.stats.trial:change_analysis", "endpoint"):
        "终点列（治疗后或末次随访）。",
    ("kunai_std.stats.trial:change_analysis", "better"):
        "数值下降为优选 lower（血压、CRP、评分越低越好）；上升为优选 upper（LVEF、血红蛋白）。",
    ("kunai_std.stats.trial:change_analysis", "responder"):
        "反应阈值：变化量绝对值 ≥ 该值判为有效，用来算两组反应率；留空则不算反应率。",
    ("kunai_std.stats.adjust:adjust_covariates", "exposure"):
        "焦点暴露：方案里预先写定的那一变量。与探索式的单/多因素不同，这里协变量不是按 P 值挑的。",
    ("kunai_std.stats.adjust:adjust_covariates", "covariates"):
        "需要调整的协变量（临床先验确定，如年龄、性别、合并症）；留空等价于单因素模型。",
    ("kunai_std.stats.adjust:adjust_covariates", "family"):
        "logistic（OR）/ linear（β）/ cox（HR，需配随访时间与事件）。",
    ("kunai_std.stats.multimodel:multi_model_strategy", "models"):
        "分层协变量，用竖线分组、逗号分变量：如「blood_Mn | blood_Mn,blood_V」会生成 "
        "Model 1（未校正）、Model 2（+Mn）、Model 3（+Mn+V），自动在最前面加未校正模型。",
    ("kunai_std.stats.multimodel:multi_model_strategy", "exposure"):
        "焦点暴露：研究问题围绕的那一个变量（如血锌），模型会对它逐层校正并给出效应变化。",
    ("kunai_std.stats.multimodel:multi_model_strategy", "family"):
        "linear=连续因变量（β）；logistic=二分类（OR）；cox=生存（HR，需配时间与事件）。",
    ("kunai_std.stats.uni:uni_multivar", "y"):
        "结局列。logistic：二分类（0/1、是/否、两个分组名）；linear：连续因变量；cox：需同时填随访时间与事件指示。",
    ("kunai_std.stats.uni:uni_multivar", "p_enter"):
        "单因素 P 小于该值才进入多因素（常用 0.1；写 0.05 更保守）。这一步只用于筛变量，不是最终结论。",
    ("kunai_std.stats.uni:uni_multivar", "max_terms"):
        "多因素模型最多纳入多少个变量（按单因素 P 从小到大），用来把 EPV 控制在 10 以上。留空不限制。",
    ("kunai_std.stats.uni:uni_multivar", "forced"):
        "无论单因素 P 多少都强制进模型的变量（年龄、性别等公认混杂）。",
    ("kunai_std.stats.uni:uni_multivar", "family"):
        "linear=线性回归（β）；logistic=Logistic（OR）；cox=Cox 比例风险（HR，需配时间与事件列）。",
    ("kunai_std.stats.logistic:logit", "y"):
        "结局列：二分类，0/1、是/否、阳性/阴性、或两个水平的分组名都可（如 TB / Cured TB）。"
        "运行结果会写明哪一类被编成事件（=1），OR>1 表示增加该类风险。",
    ("kunai_std.stats.logistic:logit", "plot"):
        "出 OR 森林图（对数刻度、参考线 1），与系数表一一对应。",
    ("kunai_std.stats.logistic:logit", "categorical"):
        "哪些自变量是分类变量：勾选后自动独热编码，参考水平取排序第一个。",
    ("kunai_std.stats.linear:ols", "plot"):
        "同时出两张图：森林图（β 与 95%CI）与残差诊断（残差 vs 拟合值、Q-Q 图）——后者用来检查线性、等方差、正态三条假设。",
    ("kunai_std.stats.linear:ols", "categorical"):
        "哪些自变量是分类变量：勾选后自动独热编码，参考水平取排序后的第一个，表里会注明。",
    ("kunai_std.stats.ranks:multi_rank_test", "posthoc_method"):
        "整体 H 显著后才知道哪两组不同：dunn=全体秩的两两比较（默认，适合不等样本）；"
        "wilcoxon=两两 Mann-Whitney（更敏感但需更多校正）；none=不做。",
    ("kunai_std.stats.ranks:multi_rank_test", "p_adjust"):
        "事后 P 校正：holm（默认，控制族错误率）/ bonferroni（最保守）/ fdr_bh（探索性）/ none。",
    ("kunai_std.stats.ranks:multi_rank_test", "explore"):
        "是否同时输出描述统计、正态性、方差齐性表 —— 写在方法学段需要的那些数。",
    ("kunai_std.stats.ranks:multi_rank_test", "plots"):
        "是否对每个变量出一张分组直方图；变量多时会出很多张，可用下面的导出挑表。",
    ("kunai_std.stats.rates:one_proportion_ci", "method"):
        "wilson（默认，推荐）/ exact 精确法（小样本或率接近 0/1）/ wald 正态近似 / "
        "agresti 校正 / jeffreys 贝叶斯。",
    ("kunai_std.stats.rates:one_proportion_ci", "var"):
        "分类变量：给一列（如 diagnosis、性别），软件对每个水平都算一遍率与 95%CI。",
    ("kunai_std.stats.rates:one_proportion_ci", "level"):
        "只算某一个水平（如 Cured TB）；留空则所有水平都算。",
    ("kunai_std.stats.rates:one_proportion_ci", "successes"):
        "手上已有计数时直接填阳性例数（如 15），配合总数 n 使用，不需要上传数据。",
    ("kunai_std.stats.rates:one_proportion_ci", "n"):
        "总数（配合阳性数使用，如 50）。",
    ("kunai_std.stats.standardize:rate_standardization", "cases"):
        "病例数列：每一层的发生数（发病、死亡或阳性人数）。数据要一行一层，不是个体表。",
    ("kunai_std.stats.standardize:rate_standardization", "population"):
        "人口数列：该层的人口数或人年（随访研究用人年）。",
    ("kunai_std.stats.standardize:rate_standardization", "std_pop"):
        "标准人口构成，如 {\"0-14\":3000,\"15-64\":20000}；留空则用本数据合计人口做内标化（比较多中心时常用）。",
    ("kunai_std.stats.standardize:rate_standardization", "std_rate"):
        "外部标准率（每 per 人的率）；留空则用本数据总体粗率，用于间接标化算 SMR。",
    ("kunai_std.stats.standardize:rate_standardization", "method"):
        "both=直接法（标化率）+ 间接法（SMR）一次算齐；direct / indirect 只算一种。",
    ("kunai_std.stats.standardize:rate_standardization", "per"):
        "率的单位：每 1000 人即 ‰（默认），每 100000 人即 1/10 万。",
    # ---- 数据操作：每个动作要点明"填哪几个框、结果表怎么读" ------------------------
    (DATAOPS_ENTRY, "action"):
        "profile 变量概览（看类型/缺失率/偏度，做分析前的第一步）；freq 频数表（含分组）；"
        "crosstab 行列联表；aggregate 分组汇总；reshape_long 宽转长（重复测量整理成一行一次）；"
        "reshape_wide 长转宽；recode 重编码（1/2 变男/女）；cut 连续变量分箱（年龄→年龄段）；"
        "standardize 标准化；filter 条件筛选；duplicates 查重；sort 排序。选完只显示该动作要填的框。",
    (DATAOPS_ENTRY, "col"):
        "要处理的那一列。频数表填要统计的变量；列联表填「列」变量（分组变量在上一格）；"
        "重编码与分箱填要做转换的列。",
    (DATAOPS_ENTRY, "by"):
        "分组变量。频数表填了它就给组内构成比；列联表里它是行、col 是列；"
        "分组汇总按它分组；排序按它排序。",
    (DATAOPS_ENTRY, "vars"):
        "概览/汇总/标准化要看哪些变量，可多选；概览留空则全部变量。"
        "宽转长时这里选「要变成长表的那几列测量值」。查重时选查重键（如患者 ID），留空整行比对。",
    (DATAOPS_ENTRY, "percent"):
        "column=组内构成（每列加起来 100%，看各组内部构成）；row=每行加起来 100%（看同一类在各组的分布）；"
        "total=占全部合计。论文里描述基线多用 column。",
    (DATAOPS_ENTRY, "id_vars"):
        "整形时保持不动的标识列，通常选患者编号（同一患者多次测量要能被认出来）。"
        "宽转长必须选，否则转换后不知道哪一行属于谁。",
    (DATAOPS_ENTRY, "names_from"):
        "长转宽：哪一列的值将变成新的列名（如「时点」列的 基线/3月/6月）。",
    (DATAOPS_ENTRY, "values_from"):
        "长转宽：哪一列是真正的测量值（如收缩压）。重复时按均值聚合。",
    (DATAOPS_ENTRY, "bins"):
        "分箱边界，升序、逗号分隔，首尾要盖住最小值与最大值，如 0,18,45,60,200 得到"
        "「0–18、18–45、45–60、60–200」四段（左闭右开，符合临床写法）。边界外的值会变成缺失。",
    (DATAOPS_ENTRY, "labels"):
        "各段的名字，个数必须等于边界数减 1；留空则自动生成「(0, 18]」这种区间名。"
        "投稿表格里建议自己命名，如 <18、18-44、45-59、≥60。",
    (DATAOPS_ENTRY, "mapping"):
        "原值=新值，逗号分隔，如 1=男,2=女；也可写 JSON。没列到的取值原样保留。"
        "键会自动按列类型对齐（列里是数字 1，写 \"1\" 也能命中）。",
    (DATAOPS_ENTRY, "funcs"):
        "要算哪些汇总统计量，逗号分隔，可选 mean、std、median、min、max、count、sum；"
        "留空默认 mean,std,count。",
    (DATAOPS_ENTRY, "method"):
        "z：减均值除标准差（回归/聚类前常用）；minmax：压到 0–1；robust：减中位数除 IQR（有离群值时更稳）。"
        "标准化只影响数值尺度，不改变分布形状。",
    (DATAOPS_ENTRY, "expr"):
        "pandas 查询表达式，如 年龄 >= 18 and 性别 == '男'；列名含空格或中文时用反引号包起来。"
        "筛选只影响本次输出表，不改原数据。",
    # ---- 内部验证 ---------------------------------------------------------------
    ("kunai_std.stats.internal_validation:bootstrap_optimism", "y"):
        "logistic 的结局列（0/1 或两水平文字）。做生存模型时这一格留空，改填「随访时间」+「事件指示」。"
        "两个都填会按 Cox 处理。",
    ("kunai_std.stats.internal_validation:bootstrap_optimism", "time"):
        "随访时间（月/年均可，单位在方法学里写明）。只有生存数据才填。",
    ("kunai_std.stats.internal_validation:bootstrap_optimism", "event"):
        "事件指示：1=发生目标事件，0=删失。删失比例过高时 C-index 会有偏，"
        "报告时要同时给事件数与随访时间中位数。",
    ("kunai_std.stats.internal_validation:bootstrap_optimism", "xs"):
        "模型里最终保留的预测变量（不是候选变量）。乐观度校正的对象就是这个模型，"
        "所以变量筛选若也在同一批数据上做过，严格说还要把筛选步骤一起放进 bootstrap；"
        "本入口校正的是系数估计的乐观度，这一步的乐观度会额外提示。",
    ("kunai_std.stats.internal_validation:bootstrap_optimism", "n_boot"):
        "有放回重抽样并重新拟合的轮数。200 是下限（乐观度自身 SE ≈ 0.002~0.005），"
        "论文常用 500，变量少时可 1000。Cox 每轮要遍历全部事件时间，"
        "n≈400 时 200 轮约 40 秒、500 轮约 1.5 分钟；logistic 快得多（秒级）。",
    ("kunai_std.stats.internal_validation:bootstrap_optimism", "categorical"):
        "需要按分类处理的列（会转成哑变量，自动取第一水平为参照）。不填也能自动识别文字列。",
    ("kunai_std.stats.internal_validation:bootstrap_optimism", "seed"):
        "固定种子后重跑结果一致，便于复现与答复审稿人。",
    # ---- Meta 分析族 -----------------------------------------------------------
    ("kunai_std.stats.meta:meta_analysis", "study"):
        "数据要**一行一个研究**（不是一行一个病人）。这一列是研究名，会显示在森林图左侧。",
    ("kunai_std.stats.meta:meta_analysis", "effect"):
        "各研究报告的效应量。OR/RR/HR 会给正值（内部取对数合并），MD/SMD 可直接为负。",
    ("kunai_std.stats.meta:meta_analysis", "se"):
        "标准误列。有 SE 就填这一列；只有 95%CI 时把 SE 留空、填下面两列。",
    ("kunai_std.stats.meta:meta_analysis", "ci_low"):
        "95%CI 下限；与 ci_high 一起填，程序据此反算 SE（有 SE 时忽略）。",
    ("kunai_std.stats.meta:meta_analysis", "ci_high"):
        "95%CI 上限。",
    ("kunai_std.stats.meta:meta_analysis", "measure"):
        "OR/RR/HR/IRR 按对数尺度合并（合并后取指数还原）；MD/SMD 在原尺度合并。"
        "这一项决定纵轴标签与是否做对数变换，选错会让合并值量级不对。",
    ("kunai_std.stats.meta:meta_analysis", "model"):
        "随机效应（DerSimonian-Laird，临床上绝大多数情况用它）；固定效应仅在研究间"
        "同质、或作为敏感性分析时用。两者都报是常规做法。",
    ("kunai_std.stats.meta_bias:meta_bias", "study"):
        "一行一个研究；研究名用于漏斗图标注。",
    ("kunai_std.stats.meta_bias:meta_bias", "effect"):
        "效应量列（与主分析保持一致）。",
    ("kunai_std.stats.meta_bias:meta_bias", "se"):
        "标准误列；只有 CI 时留空并填下面两列。",
    ("kunai_std.stats.meta_bias:meta_bias", "ci_low"):
        "95%CI 下限。",
    ("kunai_std.stats.meta_bias:meta_bias", "ci_high"):
        "95%CI 上限。",
    ("kunai_std.stats.meta_bias:meta_bias", "measure"):
        "效应量类型，需与主分析一致，否则漏斗图横轴与检验方向会不一致。",
    ("kunai_std.stats.meta_bias:meta_bias", "model"):
        "合并模型；发表偏倚检验（Egger/Begg）与剪补法都基于此模型的残差。",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "study"):
        "一行一个研究。",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "effect"):
        "效应量列。",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "se"):
        "标准误列。",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "ci_low"):
        "95%CI 下限。",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "ci_high"):
        "95%CI 上限。",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "subgroup"):
        "亚组列（如 地区/设计/剂量）。给了就做亚组间差异检验（Q_between），"
        "这是解释异质性来源最直接的一步。",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "measure"):
        "效应量类型，与主分析一致。",
    ("kunai_std.stats.meta_bias:meta_sensitivity", "model"):
        "合并模型；留一法（leave-one-out）会逐个剔除研究重估，仍用同一模型。",
    ("kunai_std.stats.nma:network_meta", "study"):
        "一行一个**对照比较**（同一研究的多臂可拆成多行），不是一行一个病人。",
    ("kunai_std.stats.nma:network_meta", "treat1"):
        "干预 A（如 药物名/方案名），文字列即可。",
    ("kunai_std.stats.nma:network_meta", "treat2"):
        "干预 B；与 treat1 共同构成网络的一条边。",
    ("kunai_std.stats.nma:network_meta", "effect"):
        "该比较的效应量（A vs B）。",
    ("kunai_std.stats.nma:network_meta", "se"):
        "标准误；只有 CI 时留空填下面两列。",
    ("kunai_std.stats.nma:network_meta", "ci_low"):
        "95%CI 下限。",
    ("kunai_std.stats.nma:network_meta", "ci_high"):
        "95%CI 上限。",
    ("kunai_std.stats.nma:network_meta", "measure"):
        "效应量类型；网络 Meta 多为 OR/RR/HR/IRR。",
    ("kunai_std.stats.nma:network_meta", "reference"):
        "参照干预的名字（必须与 treat1/treat2 里的写法完全一致）；留空则取出现最多的那个。",
    ("kunai_std.stats.nma:network_meta", "model"):
        "随机效应更常见；固定效应用于检查一致性。",
    # ---- 样本量计算 -----------------------------------------------------------
    ("kunai_std.stats.samplesize:sample_size", "kind"):
        "选哪种设计就按对应公式算。两组率/两组均数/生存/诊断四类覆盖绝大多数临床研究；"
        "预测模型（Riley）与 EPV 用于建模类研究。选完只显示该设计要填的参数。",
    ("kunai_std.stats.samplesize:sample_size", "p1"):
        "对照组（或标准治疗组）的预期发生率，写小数（0.30 而不是 30%）。要有依据："
        "文献既往数据或预试验，方案里必须写明来源。",
    ("kunai_std.stats.samplesize:sample_size", "p2"):
        "试验组的预期发生率。p1−p2 就是临床上认为有意义的最小差值，不能为了省样本量"
        "把差值放大到不现实。",
    ("kunai_std.stats.samplesize:sample_size", "p"):
        "单组率估计/检验的预期率，如患病率 0.2。",
    ("kunai_std.stats.samplesize:sample_size", "delta"):
        "两组均数比较的预期差值（取绝对值），如评分差 5 分。",
    ("kunai_std.stats.samplesize:sample_size", "sd"):
        "共同标准差。两组 SD 差别大时应取较大者（保守）。",
    ("kunai_std.stats.samplesize:sample_size", "hr"):
        "预期风险比。0.7 表示干预把风险降 30%；HR 越接近 1 所需事件数越多。",
    ("kunai_std.stats.samplesize:sample_size", "power"):
        "把握度 1−β，常规 0.8；确证性试验多要求 0.9。填 0.8 表示 80% 概率检出真实差异。",
    ("kunai_std.stats.samplesize:sample_size", "alpha"):
        "双侧显著性水平，常规 0.05。多重比较要事先校正（0.05/比较次数）。",
    ("kunai_std.stats.samplesize:sample_size", "ratio"):
        "两组例数比，等分配填 1；1:2 分配填 2（表示试验组是对照组的 2 倍）时请核对公式方向。",
    ("kunai_std.stats.samplesize:sample_size", "sensitivity"):
        "诊断试验的预期灵敏度，用于按精度估计样本量。",
    ("kunai_std.stats.samplesize:sample_size", "specificity"):
        "诊断试验的预期特异度；灵敏度与特异度都要给，样本量取两者中较大者。",
    ("kunai_std.stats.samplesize:sample_size", "precision"):
        "允许的估计误差（±），如 0.05 表示 95%CI 半宽不超过 5 个百分点。",
    ("kunai_std.stats.samplesize:sample_size", "params"):
        "这个设计还需要的不常用参数，写成 JSON，如相关分析 {\"r\":0.3}、"
        "病例对照 {\"p0\":0.2,\"odds_ratio\":2.0}、非劣效 {\"margin\":0.07}、"
        "单组均数 {\"mean\":50,\"sd\":12}。留空即不用。",
    # ---- LLM 评测 -------------------------------------------------------------
    ("kunai_std.llm.evaluate:evaluate_llm", "output"):
        "数据要**一行一个（模型×病例）**。这一列是大模型给出的答案文本。",
    ("kunai_std.llm.evaluate:evaluate_llm", "reference"):
        "金标准答案列。生成任务会算 ROUGE/BLEU/相似度，分类任务会算准确率与 Kappa。",
    ("kunai_std.llm.evaluate:evaluate_llm", "model"):
        "多个模型一起评时填模型名列，会做配对比较（同一病例上比），否则只能汇总。",
    ("kunai_std.llm.evaluate:evaluate_llm", "case"):
        "病例 ID 列。配对比较必须给，否则不同模型的分数会被当成独立样本，检验偏乐观。",
    ("kunai_std.llm.evaluate:evaluate_llm", "score"):
        "人工评分列（如 1–5 分或 0–100）。给了才能回答「自动指标能不能替代人工评分」。",
    ("kunai_std.llm.evaluate:evaluate_llm", "task"):
        "generation=生成类（摘要、回答）；classification=分类类（是/否、分级）。"
        "留空按参考答案自动判断，但明确指定更稳。",
    ("kunai_std.spectra:plsr", "X"):
        "所有波长/波数列（多选）。行是样本、列是波长点，缺失值会先剔除该样本。",
    ("kunai_std.spectra:plsr", "y"):
        "要预测的理化指标列（如蛋白含量、水分）。",
    # ---- 图谱 / 组学 / 结构化输入 ---------------------------------------------
    ("kunai_std.kg.query:query", "graph"):
        "先到「图谱与知识 → 建图」把三元组 CSV 建成 graph.jsonl，再在这里填那个文件路径"
        "（示例：data/kg_demo/graph.jsonl）。",
    ("kunai_std.kg.query:query", "entity"):
        "从哪个实体出发。必须与图谱里的写法完全一致（「糖尿病肾病」不等于「DN」）。",
    ("kunai_std.kg.query:query", "hops"):
        "扩展几跳。1 跳只拿直接关系，2 跳能拿到「药物-靶点-疾病」这种间接关联，但边数会明显变多。",
    ("kunai_std.kg.graphrag:graph_answer", "question"):
        "用自然语言就图谱内容提问，例如「哪些药物作用于糖尿病肾病相关的基因」。"
        "回答会附带检索到的三元组作为证据。",
    ("kunai_std.omics:ora", "genes"):
        "差异基因列表。可以选一个一行一个基因的 txt（示例 data/omics_demo/deg_genes.txt），"
        "也可以直接粘「TP53,EGFR,MYC」。基因符号要与基因集一致（人类用 HGNC symbol，全大写）。",
    ("kunai_std.omics:ora", "gene_sets"):
        "决定用什么通路库做检验。内置：hallmark（50 条精选通路，最常用）、kegg、go_bp、go_mf、"
        "go_cc、reactome；要自备就填 .gmt 文件路径。写错库名会直接报错并列出可用项。",
    ("kunai_std.omics:gsea_preranked", "ranks"):
        "两列 CSV：第一列基因、第二列排序值（常用 logFC 或 -log10(P)×方向），"
        "示例 data/omics_demo/ranks.csv。至少 100 个基因，否则无法做置换检验。",
    ("kunai_std.omics:gsea_preranked", "gene_sets"):
        "同 ORA：内置库名或 .gmt 路径。hallmark 通路的假阳性率最低，适合做首轮筛查。",
    ("kunai_std.omics:ssgsea_lite", "gene_sets"):
        "对每个样本给每条通路打分（免疫浸润、通路活性常用）。库名写法同上。",
    ("kunai_std.stats.r_advanced:r_cfa_ordinal", "structure"):
        "因子结构，JSON 写法：{\"F1\":[\"q1\",\"q2\",\"q3\"],\"F2\":[\"q4\",\"q5\"]}，"
        "键是潜变量名、值是条目列名。需 R 环境（engine=r）。",
    ("kunai_std.radiomics.roi:multi_region", "spacing"):
        "体素间距（毫米），三个数用逗号分隔，如 1,1,1；各向异性数据要照 CT/MR 的 header 填。",
    ("kunai_std.spectra:cielab_from_rgb", "rgb"):
        "三个 0–255 的整数，逗号分隔。",
    ("kunai_std.tcm:pulse_features", "wave"):
        "一个脉搏周期的波形采样点（等间隔），逗号分隔；采样率不同要先重采样。",
    ("kunai_std.adapters:cox_pred_val", "split_ratio"):
        "**填的是验证集比例，不是训练集**：0.3 表示 30% 留作验证、70% 训练（默认）；"
        "填 0.7 就反过来了，训练集只剩三成，C-index 会明显不稳。",
    ("kunai_std.adapters:cox_pred_val", "times"):
        "要评价的几个时点（月，逗号分隔）。留空按随访时间的三分位自动取——"
        "写死 12/36/60 在随访只有 6–48 月的数据上会取不到值。",
}


def _default_value(default: dict):
    if not isinstance(default, dict):
        return None
    return default.get("value") if default.get("kind") == "value" else None


#: 缺口线在能力台里的入口前缀：``kunai_std.gaps:g7``。api/caps.run 见到这个前缀
#: 会改走 gap_service.start_job(kind="gap")，参数按 gap_catalog 的类型/范围校验，
#: 而不是交给 cap_driver 按函数签名挑参数（否则用户填的轮数会被悄悄忽略）。
GAP_ENTRY_PREFIX = "kunai_std.gaps:"

#: 缺口线的历史分组名。**不再单独成行**：13 个实验横跨深度学习、组学、中医…
#: 捆在「缺口复现」一条线里，医生在自己的研究里根本不会去那里找。
GAP_LINE = "gap"
GAP_LINE_CN = "缺口复现（G1–G13）"

#: 每条缺口实验按「方法属于哪个领域」并入既有线路（键必须存在于 dump 的 lines）。
#: 单独一条「缺口复现」是把 13 个不同领域的东西捆在一起，用户在自己的研究流程里找不到；
#: 拆到对应领域后，它们会出现在该领域的线路页与首页分组里，按需被看到。
GAP_HOME: dict[str, tuple[str, str, str]] = {
    # id: (线路 key, 线路中文, 组内小类)
    "g1": ("dl", "深度学习", "自监督预训练"),
    "g2": ("dl", "深度学习", "生成与增广"),
    "g3": ("dl", "深度学习", "生成与增广"),
    "g4": ("kg", "知识图谱", "图学习"),
    "g5": ("ml", "机器学习", "联邦学习"),
    "g6": ("omics", "组学", "反卷积"),
    "g7": ("drug", "药物", "分子图"),
    "g8": ("llm", "大模型", "大模型与智能体"),
    "g9": ("tcm", "中医客观化", "中医证候"),
    "g10": ("tcm", "中医客观化", "中医证候"),
    "g11": ("radiomics", "影像组学", "分割"),
    "g12": ("dl", "深度学习", "训练设施"),
    # 前瞻验证是「样本量 + 序贯边界」，属于试验设计，落在临床统计线
    "g13": ("stats", "临床统计", "试验设计"),
}


def _gap_caps() -> list[dict]:
    """把缺口线 G1–G13 也列进能力台。

    13 个实验按 ``GAP_HOME`` 并入各自领域线路（深度学习 / 组学 / 中医客观化…），
    参数表单的字段名/类型/默认值直接复用同一份目录，避免两处定义漂移。
    """
    from . import gap_catalog as _gap      # 局部 import：cap_catalog ↔ gap_catalog 互不依赖

    out: list[dict] = []
    for item in _gap.CATALOG:
        params: list[dict] = []
        for p in item.get("params", []):
            ptype = p.get("type", "text")
            if ptype not in ("int", "float", "bool", "select"):
                ptype = "text"
            entry = {
                "name": p["key"],
                "label": p.get("label", p["key"]),
                "type": ptype,
                "role": "value",
                "required": False,
                "default": p.get("default"),
                "help": p.get("help", ""),
                "placeholder": "",
            }
            if ptype == "select":
                entry["choices"] = list(p.get("choices") or [])
            if ptype == "int":
                entry["step"] = "1"
            elif ptype == "float":
                entry["step"] = "any"
            params.append(entry)
        home_line, home_cn, home_group = GAP_HOME.get(item["id"], (GAP_LINE, GAP_LINE_CN, "复现实验"))
        out.append({
            "entry": f"{GAP_ENTRY_PREFIX}{item['id']}",
            # 小类保留原语义（自监督预训练 / 联邦学习 / 试验设计…）：
            # 在「全部命令」表里比再写一遍线路名有用
            "group": home_group,
            # 名字不再带 G 编号：并入领域线路后，「G1 自监督预训练」会让人以为缺了上下文
            "name": item["title"],
            "title": item.get("accept", ""),
            "line": home_line,
            "line_cn": home_cn,
            "desc": item.get("desc", ""),
            "needs": [item["needs"]] if item.get("needs") else [],
            "error": None,
            "adapter": False,
            "params": params,
            "needs_data": False,
            "needs_frame": False,
            "needs_data2": False,
            "example": STATS_EXAMPLES.get(f"{GAP_ENTRY_PREFIX}{item['id']}"),
        })
    return out


def build() -> dict:
    raw = ensure_dump()
    caps = []
    raw_caps = raw.get("caps", [])
    # 被适配器替换的原始入口不再单列（否则同一动作出现两次，一次参数填不了）
    replaced = {c["entry"] for c in raw_caps if c.get("flat_entry")}
    by_entry = {c["entry"]: c for c in raw_caps}
    for c in raw_caps:
        if c["entry"] in replaced:
            continue
        # 缺口实验在 dump 里有一份「按函数名反射」的版本（g1_ssl…），参数表单填了也会被忽略；
        # 真正可用的是 _gap_caps() 里按 gap_catalog 生成的那份。两份并存会让同一个 entry
        # 在能力台出现两次，所以这里直接跳过反射版。
        if c["entry"].startswith(GAP_ENTRY_PREFIX):
            continue
        params = []
        for p in c.get("params", []):
            name = p["name"]
            if name in ("df", "df1", "df2", "cfg", "run"):
                continue                      # 由驱动注入，前端不显示
            if name == "models" and c.get("entry") not in MODELS_AS_COLUMNS:
                # 模型名列表不是列名：放进表单会被渲染成"多选列"，与实际含义冲突；
                # 图库模板用 preset 指定，向导页自带模型下拉，统一隐藏。
                # 例外：多模型策略的 models 是"分层协变量"，是这功能的必填项，必须放行
                continue
            ann = p.get("annotation", "")
            ptype = _type(name, ann, p.get("default"), c.get("entry", ""))
            item = {
                "name": name,
                "label": ENTRY_LABELS.get((c.get("entry", ""), name)) or LABELS.get(name, name),
                "type": ptype,
                # role 决定"要不出数据栏"和排序，必须跟着实际渲染类型走：
                # 一个按多选列渲染的参数若 role 还是 value，页面上没有数据栏可选
                # role 决定"要不要数据栏"：入口级类型覆盖成 text/float 时，
                # 不能再按参数名回推（label 这类重名参数会被判成数据列，
                # 整页变成"必须上传数据"）
                "role": ("columns" if ptype == "columns" else
                         "column" if ptype == "column" else
                         "value" if (c.get("entry", ""), name) in ENTRY_TYPES
                         else _role(name, ann)),
                "required": bool(p.get("required")),
                "default": _default_value(p.get("default")),
                "help": (ENTRY_HELP.get((c.get("entry", ""), name))
                         or HELP.get(name, "")),
                "placeholder": (PLACEHOLDERS.get((c.get("entry", ""), name))
                                or PLACEHOLDERS.get(name, "")),
            }
            _show = SHOW_FOR_BY_ENTRY.get(c.get("entry", ""), {})
            if name in _show:
                # 该动作/该类型用不到的参数在前端隐藏，避免十几个框一起摆着没人知道填哪个
                item["show_for"] = _show[name]
            if ptype == "select":
                item["choices"] = (ENUM_BY_ENTRY.get(c.get("entry", ""), {}).get(name)
                                   or ENUMS.get(name, []))
                labs = {ch: CHOICE_LABELS[(c.get("entry", ""), name, ch)]
                        for ch in item["choices"]
                        if (c.get("entry", ""), name, ch) in CHOICE_LABELS}
                if labs:
                    item["choice_labels"] = labs
            if ptype in ("int", "float") and isinstance(item["default"], (int, float)):
                item["step"] = "any" if ptype == "float" else "1"
            params.append(item)
        # 必需参数排前面，避免医生一进来看到一片空白
        params.sort(key=lambda x: (not x["required"], x["role"] != "column"))
        orig = by_entry.get(c.get("replaces")) if c.get("replaces") else None
        caps.append({
            "entry": c["entry"],
            "group": group_of(c["name"], c.get("line", ""), c.get("desc", "")),
            "name": orig["name"] if orig else c["name"],
            "title": CAP_TITLE.get(c["entry"], ""),
            "line": c["line"],
            "line_cn": c.get("line_cn", c["line"]),
            "desc": (orig or c).get("desc", ""),
            "needs": c.get("needs", []),
            "error": c.get("error"),
            "adapter": bool(c.get("adapter")),
            "params": params,
            # 需要第二份数据的入口（合并类）第一份也必须可选：
            # stats_merge 的参数全是文本/下拉，没有列角色，若只按 role 判断
            # needs_data 会变成 False，页面只渲染"第二份数据"，主表永远传不进去
            "needs_data": (any(p["role"] in ("column", "columns") for p in params)
                           or c.get("entry") in SECOND_DATA_ENTRIES),
            "needs_frame": any(p["name"] in ("df", "df1", "df2") for p in c.get("params", [])),
            "needs_data2": c.get("entry") in SECOND_DATA_ENTRIES,
            # 示例数据 + 默认参数：前端据此"点开即用"，避免一排空白下拉
            "example": STATS_EXAMPLES.get(c["entry"]) or LINE_EXAMPLES.get(c["entry"]),
        })
    # 缺口线 G1–G13 也进能力台：dump 的 lines 里声明了「缺口复现」这一行，但行内若没有
    # 任何 cap，下面的 count 过滤会把整行丢掉（前端就少一条线）。这里补上 13 张卡。
    caps.extend(_gap_caps())
    line_map = dict(raw.get("lines", {}))
    # 不再 setdefault("gap")：13 条已经并入各自领域，这一行没有 cap，会被下面的
    # count 过滤自动移除 —— 首页就不会再出现「缺口复现」这张卡。
    lines = [{"key": k, "cn": v, "count": sum(1 for c in caps if c["line"] == k)}
             for k, v in line_map.items()]
    lines = [l for l in lines if l["count"] and l["key"] not in HIDDEN_LINES]
    return {"lines": lines, "caps": caps, "generated": time.strftime("%Y-%m-%d %H:%M")}


_CACHE: dict | None = None


def catalog(refresh: bool = False) -> dict:
    global _CACHE
    if _CACHE is None or refresh:
        _CACHE = build()
    return _CACHE


def find(entry: str) -> dict | None:
    for c in catalog()["caps"]:
        if c["entry"] == entry:
            return c
    return None


def coerce(cap: dict, raw: dict) -> dict:
    """按 schema 转类型；``__data__``/``__data2__`` 原样透传给驱动。"""
    out: dict = {}
    spec = {p["name"]: p for p in cap["params"]}
    for key, val in (raw or {}).items():
        if key.startswith("__"):
            out[key] = val
            continue
        p = spec.get(key)
        if p is None:
            continue
        if val in (None, ""):
            continue
        try:
            if key in RAW_TEXT_PARAMS:
                out[key] = val            # 交给函数按 "|" 自己分层
            elif key in LIST_TEXT_PARAMS and isinstance(val, str):
                # "hist,box,qq" → ["hist","box","qq"]；直接转字符串会让后端按字符迭代
                out[key] = [x.strip() for x in val.replace("，", ",").split(",") if x.strip()]
            elif p["type"] in ("int", "columns"):
                if p["type"] == "columns":
                    out[key] = ([x for x in val if x] if isinstance(val, list)
                                else [x.strip() for x in str(val).replace("，", ",").split(",") if x.strip()])
                else:
                    out[key] = int(float(val))
            elif p["type"] == "float":
                out[key] = float(val)
            elif p["type"] == "bool":
                out[key] = val if isinstance(val, bool) else str(val).lower() in ("1", "true", "yes", "on")
            else:
                out[key] = val if isinstance(val, str) else str(val)
        except (TypeError, ValueError):
            out[key] = p.get("default")
    return out

#: 命令名关键词 → 功能分组。OneKey 的做法是「一条能力线内按功能分 tab」，
#: 而不是把 12 个命令平铺成一张卡列表；分组名面向临床医生，不用英文动作名。
GROUP_HINTS = [
    (("split", "partition", "fold"), "数据划分"),
    (("feature", "select", "vif", "lasso", "mrmr", "extract"), "特征工程"),
    (("grid", "tune", "search", "optuna"), "超参搜索"),
    (("train", "fit"), "模型训练"),
    (("eval", "metric", "roc", "auc", "calib"), "评价与验证"),
    (("predict", "infer", "score"), "预测推理"),
    (("explain", "shap", "gradcam", "importance", "attribut"), "可解释性"),
    (("fusion", "multimodal", "stack", "ensemble"), "多模态融合"),
    (("seg",), "分割"),
    (("pretrain", "ssl", "contrast"), "自监督预训练"),
    (("deconv", "cell", "bulk"), "反卷积"),
    (("diffus", "generate", "synth", "augment"), "生成与增广"),
    (("graph", "gnn", "kg", "triple", "path"), "图与知识"),
    (("fed", "federat"), "联邦学习"),
    (("survival", "cox", "km", "competing"), "生存分析"),
    (("table", "describe", "compare", "test", "corr"), "描述与检验"),
    (("logistic", "linear", "ols", "regress", "poisson", "multinom"), "回归模型"),
    (("psm", "propensity", "match"), "倾向性评分"),
    (("nomogram", "predict", "dca", "nri"), "预测模型"),
    (("trend", "rcs", "threshold", "subgroup"), "效应修饰"),
    (("reliab", "scale", "pca", "cluster", "discrimin"), "量表与降维"),
    (("meta", "nma"), "Meta 分析"),
    (("sample", "power"), "样本量"),
    (("agent", "router", "llm", "rag", "ask"), "大模型与智能体"),
    (("tcm", "tongue", "syndrome", "herb"), "中医证候"),
]


#: 少数命令名与说明都不含分组关键词，靠正则必然落到「其他」。这里点名覆盖，
#: 不为了几条改 GROUP_HINTS 的关键词（那会连带影响几十条命令）。
GROUP_OVERRIDE = {
    "g2_report": "生成与报告",
    # "diffusion" 里含子串 "fusion"，会被「多模态融合」先截胡 —— 子串匹配的经典坑
    "g3_diffusion": "生成与增广",
    "g7_molgraph": "分子图",
    "g12_ddp": "训练设施",
    "g13_rct": "试验设计",
    "stats_merge": "数据处理",
}


#: 按「线 + 命令名」覆盖。同名命令在不同线上含义不同 —— ``run`` 在 agent 线是
#: 「跑一条轨迹」，在 dl 线是「跑一次训练」，用全局名覆盖会互相污染。
GROUP_OVERRIDE_BY_LINE = {
    # 临床统计里有 25 条命令的子串谁都匹配不上，全落进「其他」，页面像没做完。
    # 这里按线点名归组：只影响卡片分组，不动任何计算逻辑。
    ("stats", "batch"): "差异检验",
    ("stats", "quant"): "差异检验",
    ("stats", "change"): "差异检验",
    ("stats", "prepost"): "差异检验",
    ("stats", "sets_cmp"): "差异检验",
    ("stats", "agreement"): "差异检验",
    ("stats", "three_line"): "描述与检验",
    ("stats", "adjust_cov"): "回归模型",
    ("stats", "multimodel"): "回归模型",
    ("stats", "zph"): "生存分析",
    ("stats", "mediation"): "中介与亚组",
    ("stats", "trajectory"): "纵向与轨迹",
    ("stats", "mixed"): "纵向与轨迹",
    ("stats", "pred_flow"): "预测模型",
    ("stats", "forest"): "统计图",
    ("stats", "scatter"): "统计图",
    ("stats", "viz"): "统计图",
    ("stats", "rates"): "率与标准化",
    ("stats", "standardize"): "率与标准化",
    ("stats", "survey"): "率与标准化",
    ("stats", "gbd"): "疾病负担",
    ("stats", "missing"): "数据处理",
    ("stats", "outlier"): "数据处理",
    ("stats", "dataops"): "数据处理",
    ("stats", "merge"): "数据处理",
    ("stats", "mi"): "数据处理",
    ("stats", "winsor"): "数据处理",
    ("stats", "missing"): "数据处理",
    # stats_merge 走的是全局 GROUP_OVERRIDE（line 实际是 stats），这里不再重复登记；
    # 登记了却匹配不到入口的键会被 test_catalog_groups 判为死键
    # CFA 属于测量模型，跟量表/降维放一起；单独开「R 高级方法」组只剩一张卡，
    # 用户在左树里看着像没做完
    ("stats", "radv"): "量表与降维",
    # R 方法集里有 5 条子串谁都匹配不上，落进「其他」；按**短名**点名归位
    # （组名用的是 registry 的 action 名：rsurvey / rmice / rfinegray / riptw / rglmm）
    ("stats", "rsurvey"): "率与标准化",
    ("stats", "rmice"): "数据处理",
    ("stats", "rfinegray"): "生存分析",
    ("stats", "riptw"): "倾向性评分",
    ("stats", "rglmm"): "纵向与轨迹",
    # 因果线几乎全靠子串匹配，结果散进了「其他」「评价与验证」「样本量」：
    # evalue 撞 "eval"、mr_onesample 撞 "sample"、iv/iptw/did 谁都不撞。
    # 这里按线点名归类，不动全局关键词（一改会牵连几十条命令）
    ("causal", "evalue"): "因果推断",
    ("causal", "iv"): "因果推断",
    ("causal", "iptw"): "因果推断",
    ("causal", "did"): "因果推断",
    ("causal", "mediation"): "因果推断",
    ("causal", "mr"): "孟德尔随机化",
    ("causal", "mr_harmonize"): "孟德尔随机化",
    ("causal", "mr_methods"): "孟德尔随机化",
    ("causal", "mr_egger"): "孟德尔随机化",
    ("causal", "mr_wm"): "孟德尔随机化",
    ("causal", "mr_mvmr"): "孟德尔随机化",
    ("causal", "mr_onesample"): "孟德尔随机化",
    ("agent", "run"): "轨迹采集",
    ("agent", "skills"): "工具与技能",
    ("agent", "template"): "任务集与基准",
    ("agent", "audit"): "任务集与基准",
    ("agent", "eval"): "评测指标",
    ("agent", "ablate"): "消融与对照",
    ("agent", "train"): "路由与归因",
    ("serving", "env"): "环境与版本",
    ("serving", "inventory"): "清单与编号",
    ("serving", "precheck"): "素材体检",
    ("serving", "bundle"): "复现包",
    ("serving", "本地服务"): "交付与服务",
    ("solutions", "方案模板"): "设计模板",
    ("solutions", "方案编排"): "方案规格",
    ("solutions", "体检"): "方案体检",
    ("solutions", "执行"): "逐步执行",
    ("solutions", "汇总"): "结果与成稿",
    ("kg", "build"): "建图与本体",
    ("kg", "audit"): "图谱体检",
    ("kg", "query"): "查询与子图",
    ("kg", "graphrag"): "GraphRAG 问答",
    ("kg", "qa_eval"): "问答评测",
    ("kg", "g4_gnn"): "图学习",
    # ---- 第 56 轮：清理「其他」与明显错分 -------------------------------------
    # 预测模型评价落在「预测推理」、数据集拆分落在「数据划分」，都是从名字推出来的
    # 误判：医生找"预测模型"时看不到它们。
    ("stats", "prediction"): "预测模型",
    ("stats", "pred_split"): "预测模型",
    ("stats", "sets_cmp"): "预测模型",
    ("stats", "gbd"): "数据处理",
    ("stats", "mediation"): "效应修饰",
    # ml：超参搜索与全流程训练都归「模型训练」，多模型对比归「评价与验证」
    ("ml", "workflow"): "模型训练",
    ("ml", "grid"): "模型训练",
    ("ml", "compare"): "评价与验证",
    # dl：装模块 / 模块全集 / 模块清单是同一件事（模型结构）
    ("dl", "enhance"): "模型结构",
    ("dl", "zoo"): "模型结构",
    ("dl", "catalog"): "模型结构",
    ("llm", "guard"): "大模型安全",
    ("radiomics", "io"): "影像读写",
    ("radiomics", "roi"): "影像分区",
    ("radiomics", "model"): "影像建模",
    ("radiomics", "report"): "影像交付",
    ("radiomics", "parity"): "影像交付",
    ("radiomics", "pipeline"): "影像交付",
    ("uncertainty", "ece"): "不确定性量化",
    ("uncertainty", "conformal"): "不确定性量化",
    ("uncertainty", "temperature"): "不确定性量化",
    ("uncertainty", "risk_coverage"): "不确定性量化",
    ("longitudinal", "lmm"): "纵向与轨迹",
    ("longitudinal", "gee"): "纵向与轨迹",
    ("longitudinal", "trajectory"): "纵向与轨迹",
    ("longitudinal", "its"): "纵向与轨迹",
    ("dynamic", "panel"): "动态预测",
    ("dynamic", "joint"): "动态预测",
    ("spectra", "pretreat"): "光谱分析",
    ("spectra", "plsr"): "光谱分析",
    ("spectra", "color"): "光谱分析",
    ("drug", "fingerprint"): "药物设计",
    ("drug", "qsar"): "药物设计",
    ("drug", "network"): "网络药理",
    ("drug", "compat"): "配伍核查",
    ("tcm", "pulse"): "中医客观化",
    ("tcm", "constitution"): "中医体质",
    ("omics", "deg"): "组学差异",
    ("omics", "ssgsea"): "组学富集",
    ("omics", "gsea"): "组学富集",
    ("omics", "enrich"): "组学富集",
    ("omics", "wgcna"): "组学网络",
    ("agent", "ablate"): "任务集与基准",
    # adapters 入口的 name 是原始函数名（radiomics_run），显示名才是替换后的
    # "pipeline"；点名必须用原始名，否则永远匹配不上、只能落到兜底组
    ("radiomics", "radiomics_run"): "影像交付",
    ("radiomics", "preprocess"): "影像预处理",
    ("radiomics", "table"): "影像特征",
    ("radiomics", "extract"): "影像特征",
    ("radiomics", "select"): "影像特征",
    # kg：体检与问答评测都是"查质量问题"，合到一起
    ("kg", "audit"): "图谱质检",
    ("kg", "qa_eval"): "图谱质检",
    ("dl", "g2_report"): "生成与增广",
}

#: 线级兜底：关键词与点名都没命中时的分组。没有它，这些入口一律掉进「其他」，
#: 左侧导航里连个线索都没有（实测曾有 32 个入口如此）。
#: 只写"线 → 默认组"，不参与关键词排序，所以不会把已细分的入口拉回粗组。
FALLBACK_BY_LINE = {
    "radiomics": "影像组学",
    "spectra": "光谱分析",
    "drug": "药物研究",
    "tcm": "中医客观化",
    "omics": "组学分析",
    "uncertainty": "不确定性量化",
    "longitudinal": "纵向与轨迹",
    "dynamic": "动态预测",
    "llm": "大模型与智能体",
    "dl": "深度学习",
    "kg": "图表与知识",
    "agent": "智能体评测",
    "ml": "机器学习流程",
}


#: 出版图表线（已并入科研作图页）的分组。原来 17 条挤在「其他」，
#: 与作图无关的词（如 bar_stacked 里的 stack）还会被全局关键词截胡。
VIZ_GROUPS = [
    ({"panel", "export", "save"}, "组图与导出"),
    ({"sankey", "waterfall", "network", "heatmap", "raincloud"}, "关系与矩阵"),
    ({"km_risk"}, "生存曲线"),
    ({"gallery", "advanced", "extra"}, "图库合集"),
]

#: 不单独出现在侧栏的能力线：viz 已并入「科研作图」，gap 已拆进各技术线。
#: 命令本身还在（`#/figures` 的「全部命令」里能跑到），只是不再占一个入口。
HIDDEN_LINES = {"viz"}


def group_of(name: str, line: str, desc: str = "") -> str:
    """先按命令名归组，再看说明。

    必须分两轮：只看拼接文本会让 ``fusion`` 因说明里的 "AUC-softmax" 被分到
    「评价与验证」，而它本质是多模态融合（实测踩过）。
    """
    low = name.lower()
    if line == "viz":
        for names, label in VIZ_GROUPS:
            if low in names:
                return label
        return "基础图形"
    if (line, low) in GROUP_OVERRIDE_BY_LINE:
        return GROUP_OVERRIDE_BY_LINE[(line, low)]
    if low in GROUP_OVERRIDE:
        return GROUP_OVERRIDE[low]
    for keys, label in GROUP_HINTS:
        if any(k in low for k in keys):
            return label
    low = (desc or "").lower()
    for keys, label in GROUP_HINTS:
        if any(k in low for k in keys):
            return label
    # 说明文字也没命中：给该线一个默认组，别再落到「其他」——用户在那里找不到东西
    return FALLBACK_BY_LINE.get(line, "其他")
