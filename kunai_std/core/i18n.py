"""图表语言：同一套分析，按投稿目标出中文图或英文图。

为什么不是"中英混排字体"
------------------------
中文核心期刊要中文图（术语用"敏感度""特异度"），SCI 要英文图
（"Sensitivity""Specificity"）。一张图里中英混排两边都不合规范，
所以需要的是**整图切换语言**，而不是同一张图里塞两种文字。

实现方式
--------
不改每个绘图函数的标签，而是在图片落盘前统一做一次文本替换：

* :func:`translate_figure` 遍历标题、轴标签、刻度、图例、注释，
  把中文术语按词表换成英文；
* 词表按长度降序匹配，"预测生存率"不会被"生存率"抢先替掉；
* 全角标点（，（）) 转半角，数字单位 ``12 例`` 转 ``12 cases``。

这样全库 30 个绘图模块、170 多处标签一次覆盖，新增图表只要写中文标签，
英文版自动就有。

变量名怎么办
------------
数据列名若是中文（"收缩压"），词表无法翻译——它属于用户数据而非界面文字。
两种做法：

1. 数据用英文列名（``SBP``），最省事；
2. 给映射：``ks.set_column_labels({"收缩压": "SBP"})``，翻译时一并替换。

仍有中文残留时，:func:`translate_figure` 会返回残留项，调用方据此提示。
"""
from __future__ import annotations

import re

from .fonts import get_language

#: 中文术语 → 英文。按长度降序匹配，长词优先。
_TABLE_RAW = {
    # -- 数据集与分组 --
    "训练集": "Training set", "测试集": "Test set", "验证集": "Validation set",
    "总数据": "All data", "原始数据": "Raw data", "全队列": "Full cohort",
    "匹配前": "Before matching", "匹配后": "After matching",
    "匹配前数据": "Before matching", "匹配后数据": "After matching",
    "高危": "High risk", "低危": "Low risk", "中危": "Intermediate risk",
    "风险组": "Risk group", "干预组": "Intervention", "对照组": "Control",
    "暴露组": "Exposed", "非暴露组": "Unexposed", "病例组": "Cases",
    "对照组人群": "Controls", "总体": "Overall", "组间": "Between groups",
    "各组": "Each group", "全部": "All",

    # -- 图表类型 --
    "ROC 曲线": "ROC curve", "ROC曲线": "ROC curve",
    "校准曲线": "Calibration curve", "决策曲线": "Decision curve",
    "决策曲线分析": "Decision curve analysis", "森林图": "Forest plot",
    "列线图": "Nomogram", "竞争风险列线图": "Fine-Gray nomogram",
    "碎石图": "Scree plot", "碎石图与平行分析": "Scree plot and parallel analysis",
    "载荷矩阵": "Loading matrix", "热图": "Heatmap", "箱线图": "Boxplot",
    "直方图": "Histogram", "散点图": "Scatter plot", "火山图": "Volcano plot",
    "漏斗图": "Funnel plot", "森林图（亚组）": "Subgroup forest plot",
    "混淆矩阵": "Confusion matrix", "缺失矩阵": "Missingness matrix",
    "相关矩阵": "Correlation matrix", "相关系数矩阵": "Correlation matrix",
    "风险表": "Risk table", "累积发生率函数": "Cumulative incidence function",
    "Aalen–Johansen": "Aalen-Johansen",
    "阈值效应（分段线性拟合）": "Threshold effect (piecewise linear)",
    "逐步回归路径": "Stepwise path", "系数路径": "Coefficient path",
    "预测概率分布（检查是否集中在两端）": "Distribution of predicted probability",
    "预测 vs 观察（十分位分组）": "Predicted vs observed (deciles)",
    "重分类散点（对角线以上=风险上调）": "Reclassification (above diagonal = up)",
    "群数 k": "Number of clusters k",

    # -- 坐标轴与指标 --
    "随访时间": "Follow-up time", "随访时间（月）": "Follow-up (months)",
    "时间依赖 AUC": "Time-dependent AUC", "时间依赖ROC": "Time-dependent ROC",
    "时间依赖 ROC": "Time-dependent ROC",
    "预测概率": "Predicted probability", "预测生存率": "Predicted survival",
    "预测均值": "Predicted mean", "预测类别": "Predicted class",
    "预测": "Predicted", "观察均值": "Observed mean", "观察": "Observed",
    "实际发生率": "Observed incidence", "实际生存率": "Observed survival",
    "KM 实际生存率": "Kaplan-Meier survival", "KM实际生存率": "Kaplan-Meier survival",
    "理论": "Theoretical", "理想校准": "Ideal calibration",
    "完美校准": "Perfect calibration", "参考线": "Reference",
    "阈值概率": "Threshold probability", "阈值": "Threshold",
    "切点": "Cut-off", "净获益": "Net benefit",
    "全部干预": "Treat all", "不干预": "Treat none",
    "敏感度": "Sensitivity", "特异度": "Specificity",
    "1 - 特异度": "1 - Specificity", "1-特异度": "1 - Specificity",
    "准确率": "Accuracy", "阳性预测值": "PPV", "阴性预测值": "NPV",
    "约登指数": "Youden index", "累积发生率": "Cumulative incidence",
    "累积比例": "Cumulative proportion", "生存概率": "Survival probability",
    "生存率": "Survival probability", "发生率": "Incidence",
    "风险人数": "Number at risk", "风险": "Risk", "密度": "Density",
    "频数": "Frequency", "特征值": "Eigenvalue", "距离": "Distance",
    "测量值": "Measured value", "组内平方和": "Within-cluster SS",
    "轮廓系数（越大越好）": "Silhouette (higher is better)",
    "肘部法": "Elbow method", "判别函数 1": "Discriminant 1",
    "判别函数 2": "Discriminant 2", "标准化残差": "Standardized residual",
    "标度化残差": "Scaled residual", "残差": "Residual",
    "线性预测值": "Linear predictor", "得分": "Points", "总分": "Total points",
    "概率": "Probability", "风险评分": "Risk score", "指数": "Index",

    # -- 统计量 --
    "变量": "Variable", "参数": "Parameter", "系数": "Coefficient",
    "标准误": "SE", "自由度": "df", "置信区间": "CI", "可信区间": "CI",
    "95%可信区间": "95% CI", "95%置信区间": "95% CI",
    "均数": "Mean", "均值": "Mean", "中位数": "Median",
    "标准差": "SD", "四分位间距": "IQR", "范围": "Range",
    "最小值": "Min", "最大值": "Max", "合计": "Total",
    "事件数": "Events", "事件": "Event", "样本量": "n",
    "P值": "P value", "P 值": "P value", "检验方法": "Test",
    "统计量": "Statistic", "效应量": "Effect size", "效应": "Effect",
    "方法": "Method", "模型": "Model", "协变量": "Covariate",
    "暴露": "Exposure", "结局": "Outcome", "自变量": "Independent variable",
    "因变量": "Dependent variable", "分层": "Stratum", "亚组": "Subgroup",
    "交互作用": "Interaction", "趋势": "Trend", "线性": "Linear",
    "非线性": "Nonlinear", "对数": "Log", "平方根": "Square root",
    "标准化": "Standardized", "加权": "Weighted", "匹配": "Matching",
    "倾向性评分": "Propensity score", "拟合": "Fitted", "观测": "Observed",
    "预期": "Expected", "残差平方": "Residual squared",
    "校正": "Adjusted", "未校正": "Unadjusted", "调整后": "Adjusted",
    "原始": "Crude", "粗率": "Crude rate", "标化率": "Standardized rate",
    "比值比": "Odds ratio", "风险比": "Hazard ratio", "相对风险": "Risk ratio",
    "率差": "Rate difference", "归因危险度": "Attributable risk",

    # -- 时间与单位 --
    "随访月": "Follow-up (months)", "随访年": "Follow-up (years)",
    "时间（月）": "Time (months)", "时间（年）": "Time (years)",
    "时间": "Time", "月份": "Month", "年份": "Year",
    "岁时": "Age (years)", "年龄（岁）": "Age (years)",
    "岁": "years", "月": "months", "年": "years", "天": "days",
    "小时": "hours", "周": "weeks", "分": "min",

    # -- 中介/量表/组学 --
    "中介效应": "Mediation effect", "间接效应": "Indirect effect",
    "直接效应": "Direct effect", "总效应": "Total effect",
    "路径系数": "Path coefficient", "因子": "Factor", "项目": "Item",
    "维度": "Dimension", "信度": "Reliability", "效度": "Validity",
    "载荷": "Loading", "共同度": "Communality", "特异方差": "Uniqueness",
    "上调": "Up", "下调": "Down", "无差异": "Not significant",
    "差异表达": "Differential expression", "表达量": "Expression",
    "模块": "Module", "基因": "Gene", "通路": "Pathway",
    "富集": "Enrichment", "免疫浸润": "Immune infiltration",

    # -- 状态与提示 --
    "无事件": "No event", "删失": "Censored", "竞争事件": "Competing event",
    "目标事件": "Event of interest", "缺失": "Missing", "非缺失": "Observed",
    "显著": "Significant", "不显著": "Not significant",
    "参考水平": "Reference level", "基线": "Baseline",
    "基线风险": "Baseline hazard", "累积风险": "Cumulative hazard",
    "置信带": "Confidence band", "95% 置信带": "95% confidence band",
    "步骤": "Step", "病例（按原始顺序）": "Cases (original order)",
    "预测概率（按原始顺序）": "Predicted probability (original order)",
}

#: 单位与数量的正则替换（在词表替换之后执行）
_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"(\d+(?:\.\d+)?)\s*例"), r"\1 cases"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*人"), r"\1 subjects"),
    (re.compile(r"（\s*"), " ("),
    (re.compile(r"\s*）"), ")"),
    (re.compile(r"，"), ", "),
    (re.compile(r"、"), ", "),
    (re.compile(r"；"), "; "),
    (re.compile(r"："), ": "),
    (re.compile(r"——"), " - "),
    (re.compile(r"–"), "-"),
    (re.compile(r"\s{2,}"), " "),
]


#: 常见临床变量名（既是列名也是通用词，允许直接翻）
_TABLE_RAW.update({
    "年龄": "Age", "性别": "Sex", "身高": "Height", "体重": "Weight",
    "体质指数": "BMI", "收缩压": "SBP", "舒张压": "DBP", "心率": "Heart rate",
    "呼吸频率": "Respiratory rate", "体温": "Temperature",
    "吸烟": "Smoking", "饮酒": "Drinking", "高血压": "Hypertension",
    "糖尿病": "Diabetes", "冠心病": "CAD", "脑卒中": "Stroke",
    "高脂血症": "Hyperlipidemia", "慢性肾病": "CKD", "贫血": "Anemia",
    "白蛋白": "Albumin", "血红蛋白": "Hemoglobin", "肌酐": "Creatinine",
    "尿素氮": "BUN", "尿酸": "Uric acid", "血糖": "Glucose",
    "总胆固醇": "Total cholesterol", "甘油三酯": "Triglyceride",
    "低密度脂蛋白": "LDL-C", "高密度脂蛋白": "HDL-C", "炎症因子": "Inflammatory factor",
    "住院天数": "Length of stay", "随访": "Follow-up", "分期": "Stage",
    "分级": "Grade", "中心": "Center", "医院": "Hospital", "科室": "Department",
    "治疗": "Treatment", "手术": "Surgery", "用药": "Medication",
    "剂量": "Dose", "疗程": "Course", "并发症": "Complication",
    "复发": "Recurrence", "转移": "Metastasis", "死亡": "Death",
    "生存": "Survival", "缓解": "Remission", "评分": "Score",
    "生活质量": "Quality of life", "症状": "Symptom", "证候": "Syndrome",
    "舌象": "Tongue image", "脉象": "Pulse", "中医": "TCM",
})


#: 整句标题（长句优先匹配，避免逐词替换把语序打乱）
_TABLE_RAW.update({
    "预测模型各变量 OR": "OR of predictors",
    "Cox 预测模型各变量 HR": "HR of predictors",
    "预测模型各变量 HR": "HR of predictors",
    "ROC 曲线：训练集 / 测试集 / 验证集": "ROC curves (training / test / validation)",
    "ROC 曲线：训练集 / 验证集": "ROC curves (training vs validation)",
    "校准曲线（训练集）": "Calibration (training set)",
    "校准曲线（验证集）": "Calibration (validation set)",
    "时间依赖 AUC：训练集 vs 验证集": "Time-dependent AUC (training vs validation)",
    "决策曲线（DCA）": "Decision curve (DCA)",
    "风险分层 KM（训练集）": "KM by risk group (training set)",
    "风险分层 KM（验证集）": "KM by risk group (validation set)",
    "Logistic 列线图": "Logistic nomogram",
    "Cox 列线图": "Cox nomogram",
    "竞争风险列线图": "Fine-Gray nomogram",
    "亚组森林图": "Subgroup forest plot",
    "生存 DCA": "Survival DCA",
    "累积发生率函数（Aalen-Johansen）": "Cumulative incidence (Aalen-Johansen)",
    "累积发生率（事件": "Cumulative incidence (cause ",
    "Schoenfeld 残差（有斜率即提示 PH 不成立）": "Schoenfeld residuals (slope suggests non-PH)",
    "各变量": "each variable",
    "对数刻度": "log scale",
    "刻度": "scale",
    "训练集 vs 验证集": "training vs validation",
    "训练集 / 测试集 / 验证集": "training / test / validation",
    "匹配前后": "before vs after matching",
    "=男": "=Male", "=女": "=Female",
    "男性": "Male", "女性": "Female",
})

#: 用户自定义的列名/标签映射（中文列名 → 英文）
_COLUMN_LABELS: dict[str, str] = {}

#: 词表按长度降序，保证长词优先
_TABLE: list[tuple[str, str]] = sorted(_TABLE_RAW.items(), key=lambda kv: -len(kv[0]))


def set_column_labels(mapping: dict[str, str] | None = None) -> dict[str, str]:
    """登记数据列名的英文写法，翻译图表时一并替换。

    例：``ks.set_column_labels({"收缩压": "SBP", "舒张压": "DBP"})``。
    不登记时，中文列名会原样保留（属于数据而非界面文字，不应擅自音译）。
    """
    global _COLUMN_LABELS
    if mapping:
        _COLUMN_LABELS.update({str(k): str(v) for k, v in mapping.items()})
    return dict(_COLUMN_LABELS)


def column_labels() -> dict[str, str]:
    return dict(_COLUMN_LABELS)


def translate(text: str, lang: str | None = None) -> str:
    """把一段中文标签翻成英文；已是英文则原样返回。"""
    use = lang or get_language()
    if use != "en" or not isinstance(text, str) or not text:
        return text
    out = text
    for zh, en in sorted(_COLUMN_LABELS.items(), key=lambda kv: -len(kv[0])):
        out = out.replace(zh, en)
    for zh, en in _TABLE:
        if zh in out:
            out = out.replace(zh, en)
    for pat, rep in _PATTERNS:
        out = pat.sub(rep, out)
    return out.strip()


def has_chinese(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text or ""))


def translate_figure(fig) -> list[str]:
    """就地翻译整张图的文字，返回仍含中文的残留文本（供提示用户）。

    覆盖：总标题、各子图标题、轴标签、刻度标签、图例、annotate/文本标注。
    """
    leftovers: list[str] = []

    def _apply(obj, getter, setter, kind: str = "text"):
        try:
            raw = getter()
        except Exception:
            return
        if raw is None:
            return
        new = translate(str(raw))
        if new != str(raw):
            try:
                setter(new)
            except Exception:
                return
        if has_chinese(new):
            leftovers.append(new)

    for txt in list(getattr(fig, "texts", [])):
        _apply(txt, txt.get_text, txt.set_text)

    for ax in getattr(fig, "axes", []):
        for obj in (ax.title, ax.xaxis.label, ax.yaxis.label):
            _apply(obj, obj.get_text, obj.set_text)
        for obj in list(ax.texts):
            _apply(obj, obj.get_text, obj.set_text)
        leg = ax.get_legend()
        if leg is not None:
            for txt in leg.get_texts():
                _apply(txt, txt.get_text, txt.set_text)
            if leg.get_title() is not None:
                _apply(leg.get_title(), leg.get_title, leg.set_title)
        # 刻度不能只改 Text：Axis 每次 draw 会用 formatter 重设文本，改完又被覆盖。
        # 必须用 set_xticklabels 换成 FixedFormatter，文本才会留在图上。
        for getter, setter in ((ax.get_xticklabels, ax.set_xticklabels),
                               (ax.get_yticklabels, ax.set_yticklabels)):
            labels = list(getter())
            if not labels:
                continue
            raws = [t.get_text() for t in labels]
            news = [translate(t) for t in raws]
            if news != raws:
                try:
                    setter(news)
                except Exception:
                    pass
            for item in news:
                if has_chinese(item):
                    leftovers.append(item)

    # 去重保序
    seen, out = set(), []
    for item in leftovers:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def figure_language(fig) -> str:
    """粗判一张图是中文还是英文（有汉字即视为中文）。"""
    for ax in getattr(fig, "axes", []):
        for obj in (ax.title, ax.xaxis.label, ax.yaxis.label):
            if has_chinese(obj.get_text()):
                return "zh"
        for txt in ax.texts:
            if has_chinese(txt.get_text()):
                return "zh"
    return "en"
