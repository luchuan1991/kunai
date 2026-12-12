"""稿件骨架：把「选中的论文路线」变成「可填写的结构」。

为什么需要这一层
----------------
前面的模块走到最后，用户手上是一堆「该做的分析」和「该补的缺口」——但那还不是论文。
从"我知道该做什么"到"我能交稿"之间，还差一层：**结构的空白**。

本模块产出的不是建议，是**填空**：

- 题目模板（含必须写进题目的限定词，如"单中心""内部验证"）
- 摘要四段式骨架（每段一句引导语 + 占位）
- Methods 分节骨架（按 TRIPOD+AI / STROBE / CONSORT / STARD 的条目组织）
- 结果表模板（Table 1 该有哪些列，模型表该有哪些行）
- 图表清单与**图注模板**（每张图必须报告哪些统计量）
- 投稿检查表（伦理、注册、数据可用性、补充材料）
- 该类论文**最常被拒的三点**

设计取舍
--------
1. **只给条目名，不编条目号。** 报告规范每年修订，写死"第 8b 条"会在下一版失效。
   本模块一律用条目名（如"模型性能"），并在页头注明依据的规范名称与年份。
2. **占位用 `【待填】` 且成句。** 只写"样本量：___"用户还得想怎么写；
   写成"本研究纳入【待填】例【疾病名】患者，随访【待填】个月"他就知道填什么。
3. **不生成假数据，不生成假参考文献。** 所有数字位都是占位符。
   让模型编造引用是当前医学写作最危险的问题之一。
"""
from __future__ import annotations

from typing import Any

from . import paper_plan

PH = "【待填】"

# ---------------------------------------------------------------------------
# 图注模板：按 chart id 给「必须报告的统计量」
#
# 为什么图注要单列：审稿人看一张 KM 图，会先找「风险人数表、中位生存时间、
# 组间比较的检验方法与 P 值」。缺任何一项都会被要求补图。模板直接把这些写进图注。
# ---------------------------------------------------------------------------
FIG_CAPTION: dict[str, dict[str, Any]] = {
    "km": {
        "name": "Kaplan-Meier 生存曲线",
        "caption": "图【序】 【分组变量】分层的 Kaplan-Meier 生存曲线。横轴为随访时间（"
                   + PH + " 个月），纵轴为【终点事件】累积发生率；阴影为 95% CI。"
                   "组间比较采用【log-rank / Breslow】检验（P = " + PH + "）。图下方附风险人数表。",
        "must_report": ["各时点风险人数", "中位生存时间及 95% CI", "组间检验方法与 P 值", "删失比例"],
    },
    "forest": {
        "name": "森林图",
        "caption": "图【序】 多因素【Cox / logistic】回归的效应量森林图。点为 HR（或 OR）点估计，"
                   "横线为 95% CI，竖虚线为无效线（HR = 1）。模型纳入【待填】个协变量，"
                   "事件数 " + PH + "（EPV = " + PH + "）。",
        "must_report": ["点估计与 95% CI", "无效线", "纳入的协变量清单", "EPV 或事件数", "比例风险假定检验结果"],
    },
    "forest_group": {
        "name": "亚组森林图",
        "caption": "图【序】 按【亚组变量】分层的效应量。交互作用 P 值为【待填】。",
        "must_report": ["各亚组 n", "各亚组效应量与 95% CI", "交互作用 P 值", "亚组分析为探索性的说明"],
    },
    "roc": {
        "name": "ROC 曲线",
        "caption": "图【序】 【指标 / 模型】判别【结局】的 ROC 曲线，AUC = " + PH
                   + "（95% CI " + PH + "）。截断值取【Youden 指数最大 / 临床可接受敏感度】，"
                   "对应敏感度 " + PH + "%、特异度 " + PH + "%。",
        "must_report": ["AUC 及 95% CI", "截断值选取方法", "对应敏感度与特异度", "验证集来源（训练集/验证集/外部）"],
    },
    "roc_multi": {
        "name": "多模型 ROC",
        "caption": "图【序】 【待填】个模型的 ROC 对比。AUC 分别为【待填】；模型间比较采用"
                   "【DeLong 检验】，校正后 P 值【待填】。",
        "must_report": ["各模型 AUC 与 95% CI", "模型间比较方法与多重比较校正", "是否同一验证集"],
    },
    "calibration": {
        "name": "校准曲线",
        "caption": "图【序】 校准曲线（【理想线 / Lowess 平滑 / 分组校准】）。"
                   "校准斜率 " + PH + "、截距 " + PH + "；Hosmer-Lemeshow 检验 P = " + PH + "。",
        "must_report": ["校准斜率与截距", "Hosmer-Lemeshow 或 Brier score", "校准曲线来源数据集"],
    },
    "dca": {
        "name": "决策曲线（DCA）",
        "caption": "图【序】 决策曲线分析。横轴为阈值概率，纵轴为净获益；"
                   "对照线为「全干预」与「不干预」。模型在阈值 " + PH + "–" + PH + " 区间内净获益优于两条对照线。",
        "must_report": ["阈值概率范围", "净获益计算公式或引用", "对照线定义", "临床合理阈值区间"],
    },
    "nomogram": {
        "name": "列线图",
        "caption": "图【序】 预测【结局】的列线图。使用方法：各项评分求和后对应下方总分轴，"
                   "读出【事件】发生概率。示例：总分 " + PH + " 对应风险 " + PH + "%。",
        "must_report": ["变量与分值刻度", "总分与概率映射", "一个具体算例", "适用人群范围"],
    },
    "volcano": {
        "name": "火山图",
        "caption": "图【序】 【分组A】vs【分组B】的差异特征火山图。横轴为 log2 倍数变化，"
                   "纵轴为 −log10(q 值)；阈值为 |log2FC| > " + PH + " 且 q < " + PH
                   + "。红点为显著上调（n = " + PH + "），蓝点为显著下调（n = " + PH + "）。",
        "must_report": ["FC 与 P/q 的计算方法", "显著性阈值及其依据", "多重检验校正方法",
                        "上调/下调数量", "特征命名与注释来源"],
    },
    "heatmap": {
        "name": "聚类热图",
        "caption": "图【序】 差异特征聚类热图。行经 Z-score 标准化，列聚类采用"
                   "【层次聚类 / 欧氏距离-平均连接法】。色标为 Z-score。",
        "must_report": ["标准化方式", "距离与连接方法", "是否按分组注释列", "色标含义"],
    },
    "pca_biplot": {
        "name": "PCA / PCoA 双标图",
        "caption": "图【序】 【PCA / PCoA（Bray-Curtis）】排序图，PC1 解释 " + PH
                   + "%、PC2 解释 " + PH + "% 的变异。组间整体差异采用【PERMANOVA】，R² = "
                   + PH + "，P = " + PH + "（置换 " + PH + " 次）。",
        "must_report": ["距离度量", "解释方差比例", "PERMANOVA 的 R² 与 P", "置换次数", "是否做批次校正"],
    },
    "upset": {
        "name": "UpSet 交集图",
        "caption": "图【序】 各比较组差异特征的交集分布。柱高为交集特征数，左侧为各组集合大小。",
        "must_report": ["集合定义", "交集阈值", "是否含单组特有特征"],
    },
    "box_sig": {
        "name": "组间差异箱线图",
        "caption": "图【序】 【指标】在【分组】间的分布。箱体为中位数与四分位距，须为 1.5×IQR 内范围，"
                   "点为个体值。检验方法【Mann-Whitney U / t 检验】，校正后 P = " + PH + "。",
        "must_report": ["箱线定义", "检验方法与是否校正", "每组 n", "离群点处理方式"],
    },
    "diff_box": {
        "name": "差异箱线图",
        "caption": "图【序】 主要结局在【干预组】与【对照组】间的差异。效应量 " + PH
                   + "（95% CI " + PH + "），检验方法【待填】。",
        "must_report": ["效应量与 95% CI", "检验方法", "每组 n", "基线是否可比"],
    },
    "bar_grouped": {
        "name": "分组柱状图",
        "caption": "图【序】 【分类变量】在各组的构成比。误差线为【SD / SEM / 95% CI】。",
        "must_report": ["误差线定义", "分母（每组 n）", "构成比之和是否为 100%"],
    },
    "box": {
        "name": "箱线图",
        "caption": "图【序】 【指标】的分布。箱体为中位数与 IQR。",
        "must_report": ["箱线定义", "每组 n", "缺失值处理"],
    },
    "radar": {
        "name": "雷达图",
        "caption": "图【序】 【分组】在【待填】个维度上的特征画像。各维度已按【方法】标准化。",
        "must_report": ["维度定义与单位", "标准化方法", "各维度样本量是否一致"],
    },
    "sankey": {
        "name": "桑基图",
        "caption": "图【序】 【变量A】到【变量B】的流向分布。带宽为样本量。",
        "must_report": ["节点定义", "带宽含义", "是否含缺失类"],
    },
}


def _fig(chart_id: str, why: str = "") -> dict[str, Any]:
    """出一张图的骨架。图注模板缺失时明确标注，不静默省略。"""
    tpl = FIG_CAPTION.get(chart_id)
    if not tpl:
        return {
            "chart": chart_id, "name": chart_id, "why": why,
            "caption": f"图【序】 {PH}（该图暂无图注模板，请按目标期刊要求自行撰写）",
            "must_report": [], "has_template": False,
        }
    return {
        "chart": chart_id, "name": tpl["name"], "why": why,
        "caption": tpl["caption"], "must_report": list(tpl["must_report"]),
        "has_template": True,
    }


# ---------------------------------------------------------------------------
# 通用分节：所有论文都要有，只是内容不同
# ---------------------------------------------------------------------------
def _common_methods(design: str, guideline: str) -> list[dict[str, Any]]:
    return [
        {
            "name": "研究设计与数据来源",
            "items": [
                {"label": "设计类型", "fill": f"{design}"},
                {"label": "数据来源", "fill": f"{PH}（【单中心 / 多中心】、【回顾性 / 前瞻性】），"
                                             f"数据采集时间 {PH} 至 {PH}"},
                {"label": "伦理", "fill": f"本研究经【机构名】伦理委员会批准（批件号 {PH}），"
                                          f"因【回顾性 / 豁免知情】故【豁免 / 已取得】知情同意"},
                {"label": "报告规范", "fill": f"按 {guideline} 报告"},
            ],
        },
        {
            "name": "研究对象",
            "items": [
                {"label": "纳入标准", "fill": f"（1）{PH}；（2）{PH}；（3）{PH}"},
                {"label": "排除标准", "fill": f"（1）{PH}；（2）{PH}"},
                {"label": "样本量依据", "fill": f"按【EPV ≥ 10 / 事件数 ≥ 100 / 效应量估算】"
                                               f"估算需 {PH} 例，实际纳入 {PH} 例"},
                {"label": "缺失数据", "fill": f"缺失比例 {PH}%；采用【完整病例分析 / 多重插补（m = {PH}）】处理，"
                                             f"并比较缺失与完整病例的基线差异"},
            ],
        },
        {
            "name": "统计分析",
            "items": [
                {"label": "软件与版本", "fill": f"【R {PH} / Python {PH} / SPSS {PH}】"},
                {"label": "描述统计", "fill": f"连续变量按分布用【均数±标准差 / 中位数（四分位距）】，"
                                             f"分类变量用频数与百分比"},
                {"label": "主要分析", "fill": f"{PH}"},
                {"label": "显著性水平", "fill": f"双侧 P < 0.05 为差异有统计学意义；"
                                               f"多重比较采用【Bonferroni / BH-FDR】校正"},
                {"label": "验证策略", "fill": f"【Bootstrap {PH} 次 / {PH} 折交叉验证 / 时间分割 / 外部验证】"},
            ],
        },
    ]


def _common_tail() -> dict[str, Any]:
    """讨论与声明：所有论文共用骨架。"""
    return {
        "discussion": [
            {"name": "主要发现", "fill": f"本研究发现 {PH}，与【既往研究】一致 / 不一致，"
                                        f"可能的原因是 {PH}"},
            {"name": "与既往研究比较", "fill": f"【作者】等报道 {PH}，本研究 {PH}，差异可能源于"
                                              f"【人群 / 测量 / 建模方法】不同"},
            {"name": "机制解释", "fill": f"从【病理生理 / 中医药理论】角度看，{PH}"},
            {"name": "局限性", "fill": f"（1）{PH}；（2）{PH}；（3）{PH}"},
            {"name": "临床意义", "fill": f"本研究结果提示 {PH}，但尚需 {PH} 验证后方可用于临床决策"},
        ],
        "declarations": [
            {"name": "伦理批准", "fill": f"【机构名】伦理委员会，批件号 {PH}"},
            {"name": "知情同意", "fill": f"【已取得书面知情同意 / 经伦理委员会批准豁免】"},
            {"name": "数据可用性", "fill": f"【去标识化数据可向通讯作者合理索取 / 已上传至 {PH} / 因隐私限制不可公开】"},
            {"name": "利益冲突", "fill": f"【无 / 作者声明 {PH}"},
            {"name": "资金", "fill": f"【基金名称】（编号 {PH}）"},
            {"name": "作者贡献", "fill": f"【姓名】：研究设计、数据分析、文稿撰写；【姓名】：数据采集；"
                                        f"【姓名】： critical revision"},
            {"name": "AI 使用声明", "fill": "本研究使用 AI 工具辅助【语言润色 / 代码编写】，"
                                          "所有内容经作者核验，AI 未参与数据解释与结论形成"},
        ],
    }


def _checklist(extra: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    base = [
        {"group": "投稿前必查", "items": [
            "题目含设计类型与限定词（单中心/回顾性/内部验证）",
            "摘要与正文数字逐一核对一致",
            "所有图表在正文被引用且顺序一致",
            "报告的 n 在流程图、表格、正文三处一致",
            "统计方法与实际执行一致（含软件版本）",
            "P 值报告到小数点后三位或写 <0.001",
        ]},
        {"group": "补充材料", "items": [
            "补充表：全变量基线、敏感性分析、亚组分析",
            "补充图：完整 ROC/校准（若正文只放精简版）",
            "STROBE / TRIPOD+AI 条目对照表（多数期刊要求上传）",
            "分析代码或可执行脚本（越来越多期刊要求）",
        ]},
    ]
    if extra:
        base.append({"group": "本类型特有", "items": list(extra)})
    return base


# ---------------------------------------------------------------------------
# 各原型的稿件骨架
# ---------------------------------------------------------------------------
def _spec_prognosis() -> dict[str, Any]:
    return {
        "title": f"基于{PH}的【疾病名】【结局】预后预测模型："
                 f"一项【单中心 / 多中心】【回顾性 / 前瞻性】队列研究",
        "title_note": "题目必须交代：人群、结局、模型类型、研究设计。若只做内部验证，"
                      "**不要**写「外部验证」或「多中心验证」。",
        "abstract": [
            {"name": "背景", "guide": "一句话说明该结局的临床负担，再一句指出缺乏可用的预测工具。"},
            {"name": "方法", "fill": f"回顾性纳入 {PH} 例【疾病】患者，随访 {PH} 个月，"
                                     f"终点为【结局】。采用【Cox / 竞争风险】模型，以【LASSO】筛选变量，"
                                     f"通过【Bootstrap / 交叉验证】内部验证，以 AUC、校准曲线与 DCA 评价。"},
            {"name": "结果", "fill": f"中位随访 {PH} 个月，{PH} 例（{PH}%）发生终点事件。"
                                     f"最终模型纳入 {PH} 个预测因子。训练集 AUC {PH}，"
                                     f"验证集 AUC {PH}；校准曲线【良好 / 轻度偏离】。"},
            {"name": "结论", "fill": f"该模型可用于【人群】的【结局】风险分层，"
                                     f"但尚需外部验证后方可推广。"},
        ],
        "methods_extra": [
            {"name": "结局定义", "items": [
                {"label": "主要终点", "fill": f"【结局名】，定义为 {PH}，由【判定方式】确认"},
                {"label": "随访起点与终点", "fill": f"起点：【入组日 / 首次治疗日】；"
                                                    f"终点：【事件发生 / 末次随访 / 死亡 / 研究截止 {PH}】"},
                {"label": "删失处理", "fill": f"【删失定义】，删失比例 {PH}%"},
            ]},
            {"name": "模型构建与验证", "items": [
                {"label": "候选变量", "fill": f"共 {PH} 个，依据【临床先验 / 单因素 P<0.1 / LASSO】筛选"},
                {"label": "建模方法", "fill": f"【Cox 比例风险 / 随机生存森林 / DeepSurv】"},
                {"label": "比例风险假定", "fill": f"采用【Schoenfeld 残差】检验，P = {PH}"},
                {"label": "内部验证", "fill": f"【Bootstrap {PH} 次】校正乐观度，报告校正后 C 指数"},
                {"label": "性能指标", "fill": f"C 指数 / 时间依赖 AUC / 校准曲线 / DCA"},
            ]},
        ],
        "tables": [
            {"id": "table1", "title": "表 1 基线特征",
             "columns": ["变量", "总体（n = " + PH + "）", "训练集", "验证集", "P 值"],
             "rows_hint": "人口学（年龄、性别）、疾病相关（分期、病程）、实验室指标、治疗史。"
                          "连续变量按分布给均数±SD 或中位数（IQR），组间比较用 t/Mann-Whitney/卡方"},
            {"id": "table2", "title": "表 2 多因素 Cox 回归结果",
             "columns": ["变量", "β", "HR（95% CI）", "P 值", "评分（若做列线图）"],
             "rows_hint": "每个入模变量一行；末行给模型整体指标（C 指数、似然比检验）"},
        ],
        "checklist_extra": (
            "流程图按 TRIPOD+AI 要求：筛选人数、排除原因与人数、事件数",
            "报告 EPV 或每变量事件数",
            "若给列线图，必须给一个完整算例",
        ),
        "pitfalls": [
            "只报 AUC 不报校准与 DCA —— 这是预后模型被拒的头号原因",
            "把内部验证写成外部验证 —— 学术不端，编辑一查流程图就露",
            "连续变量直接二分 —— 损失信息且阈值随意，审稿人必问依据",
        ],
    }


def _spec_diagnosis() -> dict[str, Any]:
    return {
        "title": f"{PH}诊断【疾病名】的价值：一项以【金标准】为参照的"
                 f"【横断面 / 诊断准确性】研究",
        "title_note": "诊断准确性研究的题目必须点明**金标准**。没写金标准的稿子，"
                      "审稿人第一条意见就是「何为参照标准」。",
        "abstract": [
            {"name": "背景", "guide": "说明现有诊断手段的不足（有创、昂贵、延迟）。"},
            {"name": "方法", "fill": f"连续纳入 {PH} 例疑似【疾病】患者，以【金标准】为参照，"
                                     f"评价【待评指标】的诊断效能。计算敏感度、特异度、"
                                     f"阳性/阴性似然比与 AUC，并做校准与 DCA。"},
            {"name": "结果", "fill": f"最终 {PH} 例确诊。AUC {PH}（95% CI {PH}）；"
                                     f"最佳截断值 {PH}，敏感度 {PH}%、特异度 {PH}%。"},
            {"name": "结论", "fill": f"【待评指标】对【疾病】具有【良好 / 中等】诊断价值，"
                                     f"可作为【辅助 / 替代】手段，但需在多中心验证。"},
        ],
        "methods_extra": [
            {"name": "金标准与判读", "items": [
                {"label": "金标准", "fill": f"{PH}（须独立于待评指标）"},
                {"label": "判读者", "fill": f"{PH} 名【职称】医师，对彼此结果【盲法】"},
                {"label": "判读一致性", "fill": f"Kappa = {PH}（若 < 0.6 需说明处理方式）"},
                {"label": "不确定结果", "fill": f"【计入阳性 / 计入阴性 / 排除】共 {PH} 例"},
            ]},
            {"name": "诊断效能评价", "items": [
                {"label": "截断值确定", "fill": f"【Youden 指数最大 / 临床可接受敏感度 ≥ {PH}%】"},
                {"label": "效能指标", "fill": "敏感度、特异度、阳性/阴性似然比、AUC 及 95% CI"},
                {"label": "验证偏倚控制", "fill": f"所有纳入者均接受金标准检查，避免部分验证偏倚"},
            ]},
        ],
        "tables": [
            {"id": "table1", "title": "表 1 基线特征（按金标准结果分组）",
             "columns": ["变量", "确诊组（n = " + PH + "）", "非确诊组（n = " + PH + "）", "P 值"],
             "rows_hint": "人口学、症状体征、实验室与影像指标"},
            {"id": "table2", "title": "表 2 诊断效能",
             "columns": ["指标 / 模型", "截断值", "敏感度（95% CI）", "特异度（95% CI）",
                         "AUC（95% CI）", "阳性似然比", "阴性似然比"],
             "rows_hint": "如有多个待评指标或模型，各占一行；末行给最优方案"},
            {"id": "table3", "title": "表 3 2×2 列联表",
             "columns": ["", "金标准阳性", "金标准阴性"],
             "rows_hint": "待评指标阳性 / 阴性两行；单元格填例数"},
        ],
        "checklist_extra": (
            "按 STARD 报告：受试者流程图、不确定结果处理、判读盲法",
            "报告 2×2 表（不少期刊作为必交项）",
            "若指标有明确临床阈值，须同时报告该阈值下的效能",
        ),
        "pitfalls": [
            "金标准与待评指标同时获得且未盲法 —— 会高估准确度",
            "只在确诊病例中评价（病例对照式设计）—— 患病率失真，阳性预测值不可用",
            "截断值在同一数据集上选出又验证 —— 乐观偏倚，需拆分或校正",
        ],
    }


def _spec_association() -> dict[str, Any]:
    return {
        "title": f"{PH}与【结局】的关联：一项【横断面 / 病例对照】研究",
        "title_note": "横断面研究的题目**不要**用「影响」「导致」「降低风险」这类因果词。"
                      "用「关联」「相关」「与…有关」。",
        "abstract": [
            {"name": "背景", "guide": "说明该关联的临床或公共卫生意义。"},
            {"name": "方法", "fill": f"纳入 {PH} 例【人群】，采集【暴露】与【结局】。"
                                     f"采用多因素【logistic / 线性】回归，校正【待填】个混杂因素。"},
            {"name": "结果", "fill": f"{PH} 例（{PH}%）存在【结局】。校正后，【暴露】与【结局】"
                                     f"的关联为 OR = {PH}（95% CI {PH}），P = {PH}。"},
            {"name": "结论", "fill": f"【暴露】与【结局】存在独立关联；鉴于横断面设计，"
                                     f"该关联不能推断因果，需纵向研究验证。"},
        ],
        "methods_extra": [
            {"name": "变量与测量", "items": [
                {"label": "暴露定义", "fill": f"{PH}，测量方法 {PH}，测量一致性 {PH}"},
                {"label": "结局定义", "fill": f"{PH}（【自报 / 病历 / 检查】）"},
                {"label": "混杂因素", "fill": f"{PH}（选择依据：先验知识 / DAG）"},
            ]},
            {"name": "偏倚控制", "items": [
                {"label": "选择偏倚", "fill": f"应答率 {PH}%，无应答者与应答者的基线比较 {PH}"},
                {"label": "信息偏倚", "fill": f"结局为【自报】时需说明验证方式"},
                {"label": "E-value", "fill": f"E-value = {PH}，即未测混杂需达到该强度才能解释掉现有效应"},
            ]},
        ],
        "tables": [
            {"id": "table1", "title": "表 1 按结局分组的基线特征",
             "columns": ["变量", "总体", "有结局组", "无结局组", "P 值"],
             "rows_hint": "人口学、社会经济、生活方式、临床指标"},
            {"id": "table2", "title": "表 2 多因素回归结果",
             "columns": ["变量", "未校正 OR（95% CI）", "模型 1 校正后", "模型 2 校正后", "模型 3 校正后"],
             "rows_hint": "逐层校正（粗模型 → 加人口学 → 加临床 → 加全部混杂），"
                          "让读者看到效应是否稳定"},
        ],
        "checklist_extra": (
            "按 STROBE 报告：流程图、应答率、缺失处理",
            "报告 E-value（把未测混杂这个弱点转成严谨性）",
            "全文不用因果动词；讨论中明确写「不能推断因果」",
        ),
        "pitfalls": [
            "用「影响」「导致」描述横断面关联 —— 最容易改也最容易犯",
            "只做单因素分析就下结论 —— 混杂未控，效应多半站不住",
            "把 P<0.05 当有临床意义 —— 大样本下微小差异也会显著，需报效应量",
        ],
    }


def _spec_intervention() -> dict[str, Any]:
    return {
        "title": f"{PH}治疗【疾病名】的疗效与安全性：一项"
                 f"【随机对照 / 非随机对照】研究",
        "title_note": "非随机设计必须在题目体现（「真实世界」「倾向得分匹配」），"
                      "不能包装成随机对照。",
        "abstract": [
            {"name": "背景", "guide": "说明现有治疗方案的局限与该干预的潜在价值。"},
            {"name": "方法", "fill": f"纳入 {PH} 例【疾病】患者，分为【干预组】与【对照组】。"
                                     f"主要终点为【指标】，次要终点为【待填】。"
                                     f"非随机设计采用【PSM / IPTW】控制混杂。"},
            {"name": "结果", "fill": f"匹配后每组 {PH} 例，基线均衡（所有 SMD < 0.1）。"
                                     f"主要终点：干预组 {PH} vs 对照组 {PH}，"
                                     f"效应量 {PH}（95% CI {PH}），P = {PH}。"},
            {"name": "结论", "fill": f"【干预】可【改善 / 不劣于】【结局】，"
                                     f"安全性【良好 / 需关注 {PH}】。"},
        ],
        "methods_extra": [
            {"name": "干预与对照", "items": [
                {"label": "干预方案", "fill": f"{PH}（剂量/频次/疗程、给药途径、批次与质控）"},
                {"label": "对照方案", "fill": f"{PH}（安慰剂 / 阳性药 / 常规治疗）"},
                {"label": "依从性", "fill": f"依从率 {PH}%，判定方式 {PH}"},
                {"label": "污染与转换", "fill": f"对照组接受干预的比例 {PH}%"},
            ]},
            {"name": "混杂控制", "items": [
                {"label": "方法", "fill": f"【PSM（1:{PH}，卡钳 {PH}）/ IPTW / 多因素校正】"},
                {"label": "匹配变量", "fill": f"{PH}（须在干预前测量）"},
                {"label": "平衡评估", "fill": f"匹配前后 SMD，目标 < 0.1"},
                {"label": "残余样本", "fill": f"匹配后每组 {PH} 例（若 < 30 需说明效能不足）"},
            ]},
            {"name": "疗效分析", "items": [
                {"label": "分析集", "fill": f"主要分析用【ITT / mITT】，敏感性分析用【PP】"},
                {"label": "主要终点", "fill": f"{PH}，评估时点 {PH}"},
                {"label": "安全性", "fill": f"不良事件按【CTCAE {PH}】分级记录"},
            ]},
        ],
        "tables": [
            {"id": "table1", "title": "表 1 基线特征（匹配前 / 匹配后）",
             "columns": ["变量", "干预组匹配前", "对照组匹配前", "SMD", "干预组匹配后", "对照组匹配后", "SMD"],
             "rows_hint": "必须同时给匹配前后的 SMD，这是 PSM 论文的硬要求"},
            {"id": "table2", "title": "表 2 主要与次要终点",
             "columns": ["终点", "干预组（n = " + PH + "）", "对照组（n = " + PH + "）",
                         "效应量（95% CI）", "P 值"],
             "rows_hint": "主要终点置顶并标注；多个终点需说明是否校正多重比较"},
            {"id": "table3", "title": "表 3 不良事件",
             "columns": ["事件", "干预组 n（%）", "对照组 n（%）", "P 值"],
             "rows_hint": "按系统器官分类；严重不良事件单独列出"},
        ],
        "checklist_extra": (
            "按 CONSORT 报告：流程图、随机化与分配隐藏、盲法（若为随机）",
            "PSM 论文必须给匹配前后 SMD 表",
            "报告依从性与污染，并做 ITT / PP 双分析",
        ),
        "pitfalls": [
            "PSM 后样本大幅缩水却不提效能 —— 审稿人会算出来",
            "把 PSM 当因果推断的充分条件 —— 只能控已测混杂，须报 E-value",
            "只报 P 值不报效应量与 CI —— 临床无法判断幅度是否有意义",
        ],
    }


def _spec_omics() -> dict[str, Any]:
    return {
        "title": f"{PH}人群中【疾病 / 证候】相关的【舌苔菌群 / 代谢】特征："
                 f"一项【病例对照】研究",
        "title_note": "组学论文题目要点明**样本类型**与**组学层面**，"
                      "否则读者不知道你测的是菌群、代谢物还是转录本。",
        "abstract": [
            {"name": "背景", "guide": "说明该组学层面与疾病/证候的已知关联与未知处。"},
            {"name": "方法", "fill": f"采集 {PH} 例【组A】与 {PH} 例【组B】的【舌苔 / 粪便 / 血清】样本，"
                                     f"采用【16S rRNA V3-V4 / 非靶向代谢组】检测。"
                                     f"经质控后以【PERMANOVA】比较整体结构，"
                                     f"以【LEfSe / DESeq2】做差异分析（BH-FDR q < 0.05）。"},
            {"name": "结果", "fill": f"两组 β 多样性存在差异（PERMANOVA R² = {PH}，P = {PH}）。"
                                     f"共检出 {PH} 个差异特征（上调 {PH}、下调 {PH}）。"
                                     f"其中【特征名】在【验证队列 / 内部验证】中方向一致。"},
            {"name": "结论", "fill": f"【组A】具有可区分的【组学特征】，"
                                     f"但其与【证候 / 疾病】的因果关系及临床可用性尚待验证。"},
        ],
        "methods_extra": [
            {"name": "样本采集与处理", "items": [
                {"label": "采样 SOP", "fill": f"版本 {PH}；采样时点（相对进食/刷牙）{PH}"},
                {"label": "保存与运输", "fill": f"{PH}（温度、时长）"},
                {"label": "阴性对照", "fill": f"采样空白 {PH} 个、提取空白 {PH} 个、PCR 空白 {PH} 个"},
            ]},
            {"name": "检测与质控", "items": [
                {"label": "平台", "fill": f"【测序平台型号 / 质谱型号】"},
                {"label": "测序深度 / TIC", "fill": f"平均 {PH} reads；质控标准 {PH}"},
                {"label": "污染识别", "fill": f"采用【decontam】，去除 {PH} 个疑似污染属"},
                {"label": "批次信息", "fill": f"共 {PH} 个批次，批次与分组【是否混杂】"},
            ]},
            {"name": "统计与生物信息", "items": [
                {"label": "α 多样性", "fill": f"【Shannon / Chao1】，检验用【Kruskal-Wallis】，"
                                              f"报告 {PH} 次置换"},
                {"label": "β 多样性", "fill": f"【Bray-Curtis / UniFrac】，PERMANOVA，置换 {PH} 次"},
                {"label": "差异分析", "fill": f"【LEfSe / DESeq2 / Wilcoxon】，BH-FDR 校正，q < 0.05"},
                {"label": "多重检验", "fill": f"校正前显著 {PH} 个，校正后 {PH} 个"},
                {"label": "功能预测", "fill": f"【PICRUSt2 / KEGG】，并说明其仅为预测而非实测"},
            ]},
        ],
        "tables": [
            {"id": "table1", "title": "表 1 样本与临床特征",
             "columns": ["变量", "组A（n = " + PH + "）", "组B（n = " + PH + "）", "P 值"],
             "rows_hint": "人口学、临床指标、采样相关变量（采样时点、保存时长）"},
            {"id": "table2", "title": "表 2 差异特征",
             "columns": ["特征", "组A 均值", "组B 均值", "log2FC", "P 值", "q 值", "方向"],
             "rows_hint": "按 q 值排序；注明分类学层级（门/属/种）或代谢物 ID 与注释来源"},
        ],
        "checklist_extra": (
            "按 STROBE-ME 报告；元数据按 MIxS 最小信息集",
            "必须报告阴性对照结果与污染去除清单",
            "报告校正前后显著特征数（审稿人必问）",
            "功能预测须声明「预测非实测」",
        ),
        "pitfalls": [
            "无阴性对照就报低丰度菌差异 —— 大概率是试剂污染",
            "把功能预测当实测结论写 —— PICRUSt 输出不能直接当通路活性",
            "批次与分组完全混杂 —— 统计无法补救，只能如实说明",
        ],
    }


def _spec_tcm_syndrome() -> dict[str, Any]:
    return {
        "title": f"{PH}证候与【客观指标 / 组学特征】的关联："
                 f"一项【横断面】研究",
        "title_note": "题目可写「证候」，但**前提是正文报告了证候判定的一致性（Kappa）**。"
                      "没有一致性数据的稿子，标题里的「证候」会被直接质疑。",
        "abstract": [
            {"name": "背景", "guide": "说明该证候在临床的重要性，以及缺乏客观化指标的现状。"},
            {"name": "方法", "fill": f"纳入 {PH} 例【疾病】患者，由 {PH} 名【职称】医师依据"
                                     f"【辨证标准】独立判定证候，一致性 Kappa = {PH}。"
                                     f"比较各证候组间【客观指标】差异。"},
            {"name": "结果", "fill": f"共【证候A】{PH} 例、【证候B】{PH} 例。"
                                     f"两组在【指标】上差异有统计学意义（P = {PH}）。"
                                     f"【指标】区分两证候的 AUC 为 {PH}。"},
            {"name": "结论", "fill": f"【指标】与【证候】存在关联，可能作为该证候的客观化参考，"
                                     f"但需多中心与纵向研究验证其稳定性。"},
        ],
        "methods_extra": [
            {"name": "证候判定与一致性（本文最关键的一节）", "items": [
                {"label": "辨证依据", "fill": f"依据【《中药新药临床研究指导原则》/ 行业标准 {PH}】"},
                {"label": "判定者", "fill": f"{PH} 名【主治 / 副主任】医师，从业 {PH} 年"},
                {"label": "独立性与仲裁", "fill": f"双人独立判定；不一致时由第 3 人仲裁，"
                                                  f"不一致病例共 {PH} 例"},
                {"label": "一致性", "fill": f"Kappa = {PH}（95% CI {PH}）；"
                                            f"若 < 0.6 须说明如何影响结论"},
            ]},
            {"name": "客观指标测量", "items": [
                {"label": "指标与仪器", "fill": f"{PH}，仪器型号 {PH}"},
                {"label": "测量时点", "fill": f"相对【入院 / 治疗】的时点 {PH}"},
                {"label": "重复性", "fill": f"批内 CV {PH}%，批间 CV {PH}%"},
            ]},
        ],
        "tables": [
            {"id": "table1", "title": "表 1 各证候组基线特征",
             "columns": ["变量", "证候A（n = " + PH + "）", "证候B（n = " + PH + "）", "P 值"],
             "rows_hint": "人口学、病程、合并症、常规实验室指标"},
            {"id": "table2", "title": "表 2 证候判定一致性",
             "columns": ["", "医师B：证候A", "医师B：证候B", "Kappa"],
             "rows_hint": "交叉表；Kappa 及 95% CI。这一张表决定全文可信度"},
            {"id": "table3", "title": "表 3 客观指标与证候的关联",
             "columns": ["指标", "证候A 均值", "证候B 均值", "效应量（95% CI）", "P 值", "校正后 P"],
             "rows_hint": "多个指标需报告多重比较校正"},
        ],
        "checklist_extra": (
            "**必须**报告证候判定的 Kappa 与判定流程（这是本类论文的生死线）",
            "报告辨证医师资质与依据的标准",
            "多指标比较须做多重校正",
            "讨论中承认证候主观性与单中心局限",
        ),
        "pitfalls": [
            "不报 Kappa —— 审稿人第一问就是「两位医师一致性多少」，答不上来即拒",
            "用西医指标直接对应证候而不加中医理论解释 —— 被批「去中医化」",
            "把证候分组当已知事实，不提判定者差异 —— 组间差异可能只是判读习惯差异",
        ],
    }


SPECS: dict[str, dict[str, Any]] = {
    "prognosis": _spec_prognosis(),
    "diagnosis": _spec_diagnosis(),
    "association": _spec_association(),
    "intervention": _spec_intervention(),
    "omics": _spec_omics(),
    "tcm_syndrome": _spec_tcm_syndrome(),
}


# ---------------------------------------------------------------------------
# 组装
# ---------------------------------------------------------------------------
def _to_markdown(sc: dict[str, Any], *,
                 table_rows: dict[int, list[list[str]]] | None = None,
                 table_columns: dict[int, list[str]] | None = None,
                 pre_figure_lines: list[str] | None = None,
                 appendix_lines: list[str] | None = None) -> str:
    """生成可直接复制到 Word / Overleaf 的 markdown。

    四个可选参数供 ``manuscript_fill`` 填入真实数值时使用，默认全为 ``None``，
    行为与「纯骨架」完全一致——**填充逻辑不复制拼接代码，避免两处漂移**。

    * ``table_rows``    {表序号: 数据行}
    * ``table_columns`` {表序号: 替换后的表头}（用于把 ``n = 【待填】`` 换成真实 n）
    * ``pre_figure_lines`` 插在「图注模板」之前的行（自动生成的结果段）
    * ``appendix_lines``   追加在文末的行（溯源图例 + AI 使用声明）
    """
    L: list[str] = []
    L.append(f"# {sc['title']}\n")
    L.append("> 本骨架由 kunai 按数据画像与所选论文路线生成。所有 `【待填】` 需人工填写；")
    L.append("> 数字位一律为占位符，**不含任何编造的数据或参考文献**。\n")

    L.append("## 一、摘要（四段式）\n")
    for s in sc["abstract"]:
        body = s.get("fill") or s.get("guide", "")
        L.append(f"**{s['name']}**：{body}\n")

    L.append(f"\n## 二、方法（按 {sc['guideline']} 组织）\n")
    for sec in sc["methods"]:
        L.append(f"### {sec['name']}\n")
        for it in sec["items"]:
            L.append(f"- **{it['label']}**：{it['fill']}")
        L.append("")

    L.append("\n## 三、结果（表格模板）\n")
    for idx, t in enumerate(sc["tables"]):
        cols = (table_columns or {}).get(idx) or t["columns"]
        rows = (table_rows or {}).get(idx)
        L.append(f"### {t['title']}\n")
        L.append("| " + " | ".join(cols) + " |")
        L.append("|" + "|".join(["---"] * len(cols)) + "|")
        if rows:
            for row in rows:
                L.append("| " + " | ".join(row) + " |")
            L.append("")
        else:
            L.append("| " + " | ".join([PH] * len(cols)) + " |\n")
        L.append(f"> 行内容提示：{t['rows_hint']}\n")

    if pre_figure_lines:
        L.extend(pre_figure_lines)

    L.append("\n## 四、图注模板\n")
    for i, f in enumerate(sc["figures"], 1):
        L.append(f"### 图 {i} · {f['name']}\n")
        L.append(f["caption"] + "\n")
        if f["must_report"]:
            L.append("必须报告：" + "、".join(f["must_report"]) + "\n")

    L.append("\n## 五、讨论\n")
    for s in sc["discussion"]:
        L.append(f"**{s['name']}**：{s['fill']}\n")

    L.append("\n## 六、声明\n")
    for s in sc["declarations"]:
        L.append(f"- **{s['name']}**：{s['fill']}")

    L.append("\n## 七、投稿检查表\n")
    for g in sc["checklist"]:
        L.append(f"### {g['group']}\n")
        for it in g["items"]:
            L.append(f"- [ ] {it}")
        L.append("")

    L.append("\n## 八、本类型最常被拒的三点\n")
    for i, p in enumerate(sc["pitfalls"], 1):
        L.append(f"{i}. {p}")

    if appendix_lines:
        L.extend(appendix_lines)

    return "\n".join(L)


def scaffold(plan_id: str, profile: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """生成稿件骨架。``plan_id`` 不存在时返回 ``None``（由路由转 404）。"""
    spec = SPECS.get(plan_id)
    if not spec:
        return None

    plan = next((p for p in paper_plan.plans(profile or {}) if p["id"] == plan_id), None)
    arch = next((a for a in paper_plan.ARCHETYPES if a["id"] == plan_id), None)
    guideline = (arch["guidelines"][0] if arch and arch["guidelines"] else "STROBE")

    figures = [_fig(f["chart"], f.get("why", "")) for f in (arch["figures"] if arch else [])]

    methods = _common_methods(arch["design"] if arch else PH, guideline) + spec["methods_extra"]
    tail = _common_tail()

    sc: dict[str, Any] = {
        "plan_id": plan_id,
        "label": arch["label"] if arch else plan_id,
        "guideline": guideline,
        "title": spec["title"],
        "title_note": spec["title_note"],
        "abstract": spec["abstract"],
        "methods": methods,
        "tables": spec["tables"],
        "figures": figures,
        "discussion": tail["discussion"],
        "declarations": tail["declarations"],
        "checklist": _checklist(spec["checklist_extra"]),
        "pitfalls": spec["pitfalls"],
    }
    sc["markdown"] = _to_markdown(sc)

    return {
        "ok": True,
        "scaffold": sc,
        "plan": {
            "id": plan_id,
            "label": sc["label"],
            "fit_pct": plan["fit_pct"] if plan else None,
            "gaps": plan["gaps"] if plan else [],
            "blockers": plan["blockers"] if plan else 0,
        },
        "stats": {
            "methods_sections": len(methods),
            "tables": len(sc["tables"]),
            "figures": len(figures),
            "figures_with_template": sum(1 for f in figures if f["has_template"]),
            "checklist_items": sum(len(g["items"]) for g in sc["checklist"]),
            "placeholders": sc["markdown"].count(PH),
        },
        "disclaimer": (
            "骨架只给结构与写作要点，**不含任何数据、结论或参考文献**。"
            "所有 `【待填】` 必须由研究者依据真实数据填写；"
            "AI 生成的文字若不核对原始数据即投稿，属学术不端。"
        ),
    }


def catalog() -> dict[str, Any]:
    """可生成骨架的路线清单（供探索阶段预览）。"""
    arch_map = {a["id"]: a for a in paper_plan.ARCHETYPES}
    items = []
    for pid, spec in SPECS.items():
        a = arch_map.get(pid, {})
        items.append({
            "id": pid,
            "label": a.get("label", pid),
            "guideline": (a.get("guidelines") or ["STROBE"])[0],
            "tables": len(spec["tables"]),
            "pitfalls": len(spec["pitfalls"]),
        })
    return {"ok": True, "plans": items, "count": len(items)}
