"""缺口补齐路径：把「缺什么」变成「怎么补」。

为什么需要这一层
----------------
``paper_plan`` 已经能说出"缺外部验证队列"。但用户看到这句话只会陷入停滞——
他不知道是去要数据、去做多中心、还是干脆换个设计。**只指出问题不给路径，
比不指出更让人焦虑。**

本模块给每条缺口三类出路，并诚实标注代价：

| 路径类型 | 含义 | 什么时候选 |
|---|---|---|
| ``public-data`` | 有公开队列可移植 | 变量能映射、疾病不罕见 |
| ``consortium`` | 需多中心/科室协作 | 专科病种，公开数据没有 |
| ``prospective`` | 需要新采数据 | 缺的是特定模态（舌象、脉象） |
| ``design-change`` | 降级设计，接受更低证据等级 | 补不了，但要能发表 |

降级不是失败。TRIPOD+AI 明确区分内部验证（2a）与外部验证（2b）——
**声称 2b 但只做了 2a 是学术不端；老实写 2a 并说明局限，照样能发。**

严重度口径
----------
- ``blocker`` 不补必被拒（审稿人一眼看穿）
- ``major``   需大修补（可能被要求补实验/补队列）
- ``minor``   审稿人会问，但一段说明能过

关于公开数据的诚实边界
----------------------
下面点名的公开数据集都是真实存在的（MIMIC-IV、eICU-CRD、NHANES、UK Biobank、
TCGA、curatedMetagenomicData 等），但**能否用于你的具体病种必须自己核对变量表**。
专科队列（如某类肾病、某个中医证候）通常没有对应公开数据——这一点我在
``note`` 里写明了，不做"有公开数据可用"的虚假暗示。
"""
from __future__ import annotations

from typing import Any

from .config import BASE_DIR

Severity = str  # blocker / major / minor

SEVERITY_LABEL: dict[str, str] = {
    "blocker": "必补",
    "major": "需大修",
    "minor": "会被问",
}


def _route(kind: str, action: str, *, effort: str = "", lead_time: str = "",
           availability: str = "", note: str = "", certainty: str = "确定") -> dict[str, str]:
    return {
        "kind": kind, "action": action, "effort": effort, "lead_time": lead_time,
        "availability": availability, "note": note, "certainty": certainty,
    }


#: 缺口目录。键即 gap id，``text`` 是给人看的一句话结论。
GAP: dict[str, dict[str, Any]] = {
    # ---------------------------------------------------------------- 预测/预后类
    "external_validation": {
        "text": "外部验证队列（TRIPOD+AI 2b 以上要求）",
        "label": "外部验证队列",
        "severity": "blocker",
        "why": (
            "内部验证只能证明模型在训练分布内自洽；外部验证才回答「换个医院还能不能用」。"
            "只做内部验证却声称可用于临床，是预测模型类文章被拒的首要原因。"
        ),
        "threshold": "外部队列事件数 ≥ 100（或 EPV ≥ 10），且人群/设备/时间至少有一项与训练集不同",
        "routes": (
            _route("consortium", "联合 2–3 家医院做回顾性外部验证（最常见也最可行）",
                   effort="中：需数据使用协议 + 各院伦理备案",
                   lead_time="2–4 个月（取决于对方数据出库速度）",
                   availability="可行", note="优先找同病种、不同级别的医院，避免同质化"),
            _route("public-data", "移植公开队列：MIMIC-IV / eICU-CRD（重症）、NHANES（人群）、"
                                 "UK Biobank（前瞻大队列）、TCGA（肿瘤）",
                   effort="低：申请权限 + 变量映射",
                   lead_time="2–6 周（MIMIC 需走 CITI 培训与 PhysioNet 审批）",
                   availability="视病种", certainty="待验证",
                   note="专科病种（如特定肾病分型、中医证候）通常无对应公开队列，"
                        "不要指望公开数据替代多中心"),
            _route("design-change", "降级为时间分割验证（按入组年份切分），明确写 TRIPOD 2a",
                   effort="低：无需新数据",
                   lead_time="1–2 周",
                   availability="立即可做",
                   note="**必须在题目或摘要里写清单中心/内部验证**，否则属于夸大"),
        ),
    },
    "epv": {
        "text": "样本量偏小：按 10 EPV 估算，纳入变量需严格限制",
        "label": "事件数不足（EPV）",
        "severity": "blocker",
        "why": (
            "每个自变量至少需要 10 个结局事件（EPV ≥ 10），否则系数估计不稳、"
            "置信区间过宽，审稿人会直接质疑过拟合。"
        ),
        "threshold": "EPV ≥ 10；预测模型建议总事件数 ≥ 100",
        "routes": (
            _route("design-change", "做变量精简：先用 LASSO 或单因素筛选把候选压到 4–6 个",
                   effort="低", lead_time="3–5 天", availability="立即可做",
                   note="最省事的正解；变量少但结论稳，比变量多但过拟合更容易过审"),
            _route("design-change", "用惩罚回归（Ridge/LASSO/弹性网）替代普通 Cox/logistic",
                   effort="低", lead_time="1 周", availability="立即可做",
                   note="要报告惩罚参数的选择方式（交叉验证）与完整调参过程"),
            _route("prospective", "扩充样本：回溯延长入组年限或合并同类中心",
                   effort="中–高", lead_time="1–3 个月",
                   availability="取决于数据可得性"),
        ),
    },
    "sample_size_small": {
        "text": "样本量 <100，外部验证几乎不可能，只能定位为单中心探索",
        "label": "样本量过小",
        "severity": "major",
        "why": "小样本的效应估计极不稳定，任何「显著」都可能是偶然。",
        "threshold": "总样本 ≥ 200 或事件数 ≥ 50（探索性研究的最低线）",
        "routes": (
            _route("design-change", "改为「先导研究 / 可行性研究」定位，主结局改为可行性指标",
                   effort="低", lead_time="1 周", availability="立即可做",
                   note="定位准确反而好发；硬撑成确证性研究会被要求补样本"),
            _route("consortium", "与同病种中心合并数据（哪怕只加 1 家）",
                   effort="中", lead_time="1–2 个月"),
        ),
    },
    "feature_scarcity": {
        "text": "数值特征偏少（<3），预测能力可能不足以成文",
        "label": "特征过少",
        "severity": "major",
        "why": "3 个以下特征很难构成有临床价值的预测模型，通常 AUC 上不去或缺乏新意。",
        "threshold": "候选特征 ≥ 6（最终入模 3–5 个）",
        "routes": (
            _route("prospective", "补采可及的客观指标（生化、影像定量、量表分）",
                   effort="中", lead_time="1–2 个月",
                   note="优先选临床常规已开、只是没录入的项，成本最低"),
            _route("design-change", "转为「单指标诊断价值」研究（ROC + 阈值 + 灵敏特异度）",
                   effort="低", lead_time="1 周", availability="立即可做",
                   note="单指标文章门槛低但天花板也低，适合作为系列研究的第一篇"),
        ),
    },
    "censoring_misuse": {
        "text": "数据含随访时间与事件：把事件当普通二分类会丢弃删失信息并偏倚事件率。"
                "应优先走「预后模型论文」路线，或明确说明为何忽略时间",
        "label": "删失信息被丢弃",
        "severity": "major",
        "why": (
            "有随访时间却按普通二分类建模，等于把「随访 3 年未发生事件」和"
            "「随访 1 个月就失访」当成同一类——事件率被系统性低估或高估。"
        ),
        "threshold": "含 time + event 的数据应使用生存分析方法（KM / Cox / 竞争风险）",
        "routes": (
            _route("design-change", "改走预后模型路线：Cox + KM + 时间依赖 ROC",
                   effort="低", lead_time="1–2 周", availability="立即可做",
                   note="这是正解，也是本次推荐把它排第一的原因"),
            _route("design-change", "若坚持二分类：固定随访窗口（如 12 个月）并剔除窗口内失访者",
                   effort="低", lead_time="1 周", availability="立即可做",
                   note="必须在 Methods 写明窗口选择依据与剔除人数，否则等于隐藏删失"),
        ),
    },
    "gold_standard": {
        "text": "需明确检验金标准与盲法判读方式",
        "label": "金标准与盲法",
        "severity": "blocker",
        "why": (
            "诊断准确性研究的全部结论建立在「金标准是否可靠」上。"
            "金标准本身有误分类，AUC 再高也没有意义。"
        ),
        "threshold": "金标准需独立于待评指标；判读者对彼此结果盲法；报告判读一致性",
        "routes": (
            _route("design-change", "补写金标准定义、判读流程与盲法实施细节",
                   effort="低", lead_time="3–5 天", availability="立即可做",
                   note="多数情况不是缺数据，是没写清楚"),
            _route("prospective", "若金标准需随访确认（如病理/长期随访），补采确认结果",
                   effort="中–高", lead_time="视随访周期"),
        ),
    },
    "verification_bias": {
        "text": "多分类结局拆成二分类会引入验证偏倚，需说明拆分依据",
        "label": "验证偏倚（多分类拆分）",
        "severity": "major",
        "why": "只对部分类别做验证会导致患病率失真，阳性预测值失真。",
        "threshold": "所有类别均需金标准验证；报告各类别的敏感度与特异度",
        "routes": (
            _route("design-change", "改为多分类建模（softmax / 多分类 AUC）",
                   effort="中", lead_time="1–2 周", availability="立即可做"),
            _route("design-change", "明确说明拆分的临床理由，并做敏感性分析",
                   effort="低", lead_time="3–5 天", availability="立即可做"),
        ),
    },
    "psm_residual": {
        "text": "样本量偏小，倾向得分匹配后残余样本可能不足",
        "label": "PSM 后样本不足",
        "severity": "major",
        "why": "1:1 匹配会损失大量样本，小样本研究中匹配后可能只剩几十例，效能崩塌。",
        "threshold": "匹配后每组 ≥ 30，或改用加权（IPTW）保留全部样本",
        "routes": (
            _route("design-change", "改用 IPTW 或标准化死亡比权重，避免样本损失",
                   effort="低", lead_time="1 周", availability="立即可做",
                   note="要检查加权后协变量平衡（SMD < 0.1）"),
            _route("design-change", "改用 1:2 或 1:4 匹配并说明理由",
                   effort="低", lead_time="3–5 天", availability="立即可做"),
        ),
    },
    "confounding": {
        "text": "非随机分组需做 PSM 或 IV，并说明未测混杂",
        "label": "未测混杂",
        "severity": "major",
        "why": "观察性干预研究的效应估计永远受未测混杂威胁，不说明等于默认没有。",
        "threshold": "至少做 PSM/IPTW，并用 E-value 量化未测混杂需要多强才能推翻结论",
        "routes": (
            _route("design-change", "补做 E-value 分析（几行代码，审稿人很认）",
                   effort="低", lead_time="2–3 天", availability="立即可做",
                   note="E-value 直接回答「未测混杂要多强才能解释掉你的效应」，"
                        "是把弱点变成严谨性的经典做法"),
            _route("design-change", "若有工具变量或政策冲击，改用 IV / 双重差分",
                   effort="中–高", lead_time="1–2 个月"),
        ),
    },
    "adherence": {
        "text": "干预措施的依从性与污染需有记录",
        "label": "依从性与污染",
        "severity": "minor",
        "why": "不记录依从性就无法区分「干预无效」与「没按方案执行」。",
        "threshold": "报告依从率、退出原因，并做符合方案集（PP）与 ITT 双分析",
        "routes": (
            _route("design-change", "补报告依从性统计与 ITT/PP 双分析",
                   effort="低", lead_time="3–5 天", availability="立即可做"),
            _route("prospective", "若原始数据未记录，需在新一轮采集中加入依从性日志",
                   effort="中", lead_time="随随访周期"),
        ),
    },
    "causal_limit": {
        "text": "横断面无法推断因果，讨论部分必须明确写清这一点",
        "label": "横断面因果边界",
        "severity": "major",
        "why": "横断面同时测量暴露与结局，无法确定时序，任何「导致」都是过度解读。",
        "threshold": "只做关联表述；若要因果推断需纵向数据或准实验设计",
        "routes": (
            _route("design-change", "全文改为关联表述，用「相关」「关联」替代「导致」「影响」",
                   effort="低", lead_time="1–2 天", availability="立即可做",
                   note="这是最容易被审稿人抓的字眼问题，改起来最便宜"),
            _route("public-data", "借助纵向公开队列（NHANES 随访、UK Biobank、CHARLS）补时序",
                   effort="中", lead_time="1–2 个月", certainty="待验证",
                   note="需核对暴露与结局是否都在该队列中测过"),
        ),
    },
    # ---------------------------------------------------------------- 组学类
    "batch_effect": {
        "text": "需提供批次信息与阴性对照，否则审稿人必问批次效应",
        "label": "批次效应",
        "severity": "major",
        "why": "不同批次/不同上机时间的样本会系统性地聚集，把技术差异误读成生物学差异。",
        "threshold": "记录上机批次、试剂批号；含阴性对照；报告批次校正方法与校正前后对比",
        "routes": (
            _route("design-change", "补做批次校正（ComBat / limma removeBatchEffect）并展示校正前后 PCA",
                   effort="低", lead_time="3–5 天", availability="立即可做",
                   note="校正前后各放一张 PCA，比写一大段方法更有说服力"),
            _route("design-change", "若批次与分组完全混杂，只能如实报告并弱化结论",
                   effort="低", lead_time="1 天", availability="立即可做",
                   note="这是硬伤，无法靠统计修补；诚实说明比强行校正更安全"),
        ),
    },
    "negative_control": {
        "text": "缺阴性对照，无法排除污染导致的假阳性",
        "label": "阴性对照缺失",
        "severity": "blocker",
        "why": "16S/宏基因组极易受试剂与环境污染，无阴性对照时低丰度菌的差异结果不可信。",
        "threshold": "每个批次至少 1 个采样空白 + 1 个提取空白",
        "routes": (
            _route("prospective", "补采空白对照（采样空白 / 提取空白 / PCR 空白）",
                   effort="低–中", lead_time="2–4 周", availability="需重新采样或补做提取",
                   note="补不上时应在 Methods 声明局限，并剔除常见污染菌属（如 Ralstonia）"),
            _route("design-change", "用 decontam 等工具做污染识别，报告去除清单",
                   effort="低", lead_time="3–5 天", availability="立即可做"),
        ),
    },
    "multiplicity": {
        "text": "α/β 多样性与差异分析的多重检验校正方法需预先声明",
        "label": "多重检验校正",
        "severity": "major",
        "why": "同时检验几百个特征时，不校正会得到大量假阳性。",
        "threshold": "差异分析用 BH-FDR（q < 0.05）；多样性检验用置换检验并报告置换次数",
        "routes": (
            _route("design-change", "预先声明校正方法并报告校正前后显著特征数",
                   effort="低", lead_time="1–2 天", availability="立即可做",
                   note="审稿人常问「校正前多少、校正后多少」，提前给出来"),
            _route("design-change", "改用更保守的阈值做敏感性分析（q<0.01 或 Bonferroni）",
                   effort="低", lead_time="1 天", availability="立即可做",
                   note="主分析用 BH-FDR，敏感性分析用更严阈值——结论在两种口径下都成立才可信"),
        ),
    },
    # ---------------------------------------------------------------- 中医证候
    "syndrome_definition": {
        "text": "未检出证候/舌脉相关列——证候客观化的前提是先有证候判定",
        "label": "缺证候判定",
        "severity": "blocker",
        "why": (
            "没有证候列就没有分组变量，「证候客观化」这个题目本身不成立。"
            "这是数据前提，不是分析方法能解决的问题。"
        ),
        "threshold": "每条记录需有证候结论 + 判定医师 + 判定依据（四诊摘要）",
        "routes": (
            _route("prospective", "回顾性补辨证：由 2 名主治以上医师依据病历四诊摘要独立判定",
                   effort="中–高", lead_time="2–4 个月（视病例数）",
                   availability="需病历四诊信息完整",
                   note="若病历里四诊记录残缺（只有「舌淡脉细」四字），补辨证结果同样不可信"),
            _route("design-change", "改为「症状-指标关联」研究，回避证候结论",
                   effort="低", lead_time="1 周", availability="立即可做",
                   note="诚实降级：做症状学关联仍可发表，但不要在题目里写「证候」"),
        ),
    },
    "syndrome_kappa": {
        "text": "**证候判定的一致性（Kappa）必须报告**——没有它，"
                "任何「证候与指标相关」的结论在方法学上不成立",
        "label": "证候判定一致性",
        "severity": "blocker",
        "why": (
            "证候是主观判定。若两位医师对同一病例的判定一致性很低（Kappa < 0.4），"
            "那么「某证候的菌群特征」测的其实是「某医师的判读习惯」，"
            "任何其他团队都无法复现。"
        ),
        "threshold": "至少 2 名医师独立判定 + 第 3 人仲裁；报告 Kappa 或 Gwet's AC1，目标 ≥ 0.6",
        "routes": (
            _route("prospective", "补做双人独立辨证与一致性计算（抽 20% 病例即可）",
                   effort="中", lead_time="3–6 周", availability="立即可行",
                   note="这是中医药组学最便宜也最关键的补救——一致性达标，文章可信度立刻不同"),
            _route("design-change", "若 Kappa 低，改为「证候要素」分析：拆成单一症状/舌象要素",
                   effort="中", lead_time="1–2 个月",
                   note="要素级判定一致性通常高于复合证候，是务实的退路"),
        ),
    },
    "syndrome_grader": {
        "text": "建议同时报告辨证医师资质与判定流程",
        "label": "辨证医师资质未说明",
        "severity": "minor",
        "why": "证候判定的可信度与判定者资质直接相关。",
        "threshold": "报告职称、从业年限、是否经过证候标准培训",
        "routes": (
            _route("design-change", "在 Methods 补一段判定者与流程说明",
                   effort="低", lead_time="1 天", availability="立即可做"),
            _route("design-change", "改用标准化证候诊断标准（如血瘀证/气虚证行业标准）替代自由辨证",
                   effort="中", lead_time="2–4 周", availability="需该证候有公认标准",
                   note="有标准可依时一致性通常显著提升，也更容易被跨团队复现；"
                        "但部分证候尚无公认标准，需先查证"),
        ),
    },
    # ---------------------------------------------------------------- 结构性缺口
    # 这些是"数据形态不满足某条路线"的原因。它们同样需要路径——
    # 只告诉用户"缺随访时间"而不说"去哪拿随访时间"，等于把他卡在原地。
    "missing_duration": {
        "text": "缺随访时间列，无法计算生存时间",
        "label": "缺随访时间",
        "severity": "blocker",
        "why": "生存分析的因变量是「到事件的时间」，缺时间列这条路线在数学上不成立。",
        "threshold": "每例需有：入组时间、末次随访时间（或死亡时间）、事件状态",
        "routes": (
            _route("prospective", "从病历系统补提取入组日与末次随访日，重新计算随访月数",
                   effort="中", lead_time="2–6 周",
                   availability="取决于是否有结构化就诊记录",
                   note="门诊病历常有就诊日期，可据此推算末次随访；"
                        "但要处理「长期未复诊≠无事件」的截尾问题"),
            _route("design-change", "改为横断面研究：放弃时间维度，只做基线关联",
                   effort="低", lead_time="1 周", availability="立即可做"),
        ),
    },
    "missing_event": {
        "text": "缺结局事件列，无法定义事件",
        "label": "缺结局事件",
        "severity": "blocker",
        "why": "没有事件状态就无法区分「随访期内发生」与「未发生」。",
        "threshold": "每例需有明确的事件状态（0/1）与判定依据",
        "routes": (
            _route("prospective", "按预先定义的事件标准回溯判定（建议双人独立判定）",
                   effort="中–高", lead_time="2–4 个月",
                   availability="需事件定义清晰且病历可查",
                   note="判定标准必须先写死再判，否则会不自觉地朝预期方向判"),
            _route("design-change", "改用可得的替代结局（如住院、并发症、指标变化）",
                   effort="低", lead_time="2–4 周", availability="视数据",
                   note="替代结局要在讨论里承认其临床意义的局限"),
        ),
    },
    "missing_group": {
        "text": "缺干预/对照组标记列，无法做组间效应比较",
        "label": "缺分组标记",
        "severity": "blocker",
        "why": "没有分组变量就没有对比，所有「疗效」结论都无从谈起。",
        "threshold": "每例需明确属于干预组或对照组，并记录分组依据",
        "routes": (
            _route("prospective", "补提取用药/术式/疗法记录，据此重建分组",
                   effort="中", lead_time="2–6 周", availability="需医嘱或手术记录",
                   note="要同时记录分组依据，否则无法排除选择偏倚"),
            _route("design-change", "改为单臂前后对照（自身对照），放弃组间比较",
                   effort="低", lead_time="1–2 周", availability="立即可做",
                   note="自身对照无法排除时间趋势与回归均值，结论强度有限"),
        ),
    },
    "missing_binary_outcome": {
        "text": "缺二分类或多分类结局列，无法建预测模型",
        "label": "缺分类结局",
        "severity": "blocker",
        "why": "预测模型需要一个可判定的标签，否则学不到任何东西。",
        "threshold": "每例需有明确的分类标签（金标准判定）",
        "routes": (
            _route("prospective", "按金标准回溯判定标签（如病理、影像复核、随访确认）",
                   effort="中–高", lead_time="1–3 个月",
                   availability="需原始检查资料可调阅"),
            _route("design-change", "改为无监督分析（聚类、降维）替代有监督预测",
                   effort="低", lead_time="1–2 周", availability="立即可做",
                   note="无监督结果只能提假设，不能给预测性能"),
        ),
    },
    "too_few_variables": {
        "text": "变量太少（<3 列），无法做多因素关联分析",
        "label": "变量过少",
        "severity": "blocker",
        "why": "少于 3 个变量既做不了多因素调整，也构不成有信息量的关联分析。",
        "threshold": "至少 1 个结局 + 1 个主要暴露 + 2–3 个混杂变量",
        "routes": (
            _route("prospective", "补提取常规可得变量（年龄、性别、BMI、主要生化指标）",
                   effort="中", lead_time="2–6 周",
                   availability="通常可行",
                   note="优先补混杂变量——它们是关联研究能否站住的关键"),
            _route("design-change", "改为描述性研究（患病率、构成比）",
                   effort="低", lead_time="1 周", availability="立即可做"),
        ),
    },
    "not_omics": {
        "text": "未检出高维特征（数值列 <30 且非组学模态），不像组学数据",
        "label": "非组学数据",
        "severity": "blocker",
        "why": "组学论文的核心是「高维特征 + 多重检验」，低维表格式数据不适用。",
        "threshold": "特征数 ≥ 30（微生物组/转录组通常数百至数千）",
        "routes": (
            _route("design-change", "改用常规临床研究路线（关联/预测/干预）",
                   effort="低", lead_time="1 周", availability="立即可做",
                   note="这是路线选择错误，不是数据缺陷——换路线即可"),
            _route("prospective", "若确有组学样本，补测序/质谱数据",
                   effort="高", lead_time="2–4 个月", availability="需样本与经费"),
        ),
    },
    "omics_no_group": {
        "text": "缺分组列，无法做差异分析",
        "label": "组学缺分组",
        "severity": "blocker",
        "why": "差异分析的起点就是分组，无分组只能做整体描述。",
        "threshold": "每组 ≥ 10 例（微生物组建议 ≥ 20）",
        "routes": (
            _route("prospective", "补临床分组信息（病/健、治疗/对照、证候类型）",
                   effort="中", lead_time="2–6 周", availability="通常可行"),
            _route("design-change", "改为无监督聚类 + 簇特征描述",
                   effort="低", lead_time="1–2 周", availability="立即可做"),
        ),
    },
}


# ---------------------------------------------------------------------------
# 补齐供给：从「缺什么」到「拿什么补、要多少、要哪些变量」
# ---------------------------------------------------------------------------
#: 文献依据（PMID → 记录）。只收真实检索到的条目，见 content/lit/gap_refs.json。
_REF_FILE = BASE_DIR / "content" / "lit" / "gap_refs.json"
_ref_cache: dict[str, Any] = {"mtime": None, "data": {}}


def refs() -> dict[str, dict]:
    """读文献库（带 mtime 缓存）。文件缺失时返回空——不能因为引用库没了就把缺口页搞挂。"""
    import json

    try:
        mt = _REF_FILE.stat().st_mtime
    except OSError:
        return {}
    if _ref_cache["mtime"] != mt:
        try:
            _ref_cache["data"] = json.loads(_REF_FILE.read_text(encoding="utf-8")).get("refs", {})
        except (OSError, ValueError):
            _ref_cache["data"] = {}
        _ref_cache["mtime"] = mt
    return _ref_cache["data"]


def _cite(pmid: str) -> dict[str, Any] | None:
    """取一条引用。缺记录时返回 None 并在 catalog 里显式标注，不静默丢掉。"""
    r = refs().get(str(pmid))
    if not r:
        return None
    return {
        "pmid": r.get("pmid"), "doi": r.get("doi", ""), "title": r.get("title", ""),
        "journal": r.get("journal", ""), "year": r.get("year"),
        "authors": r.get("authors", ""), "tier": r.get("tier", ""),
        "why": r.get("why", ""), "note": r.get("note", ""),
        # 只代表「这条记录真实存在且标识符可查」，不代表它支持你的具体结论
        "record_verified": bool(r.get("pmid") and r.get("doi")),
    }


def _ds(name: str, kind: str, has: str, limits: str, fit: str, access: str) -> dict[str, str]:
    return {"name": name, "kind": kind, "has": has, "limits": limits, "fit": fit, "access": access}


#: 公开数据源的诚实口径：能补什么、补不了什么。**没有公开的、含通路失功个体级终点的队列**，
#: 这一句比列十个库名更有用——它能让人少走三个月的弯路。
SUPPLY: dict[str, dict[str, Any]] = {
    "external_validation": {
        "public_data": (
            _ds("USRDS（美国肾脏病数据系统）", "登记库",
                "全美 ESRD 患者登记，含通路类型、转归与死亡",
                "需申请/付费；非个体级公开下载；变量口径以年度报告为准",
                "可做「通路类型与失败率」的登记级外部比较，不能直接验证你的个体预测模型",
                "usrds.org 申请"),
            _ds("DOPPS（透析预后与实践模式研究）", "多国前瞻登记",
                "多国透析中心的前瞻数据，含血管通路与结局",
                "需申请与费用；中心为抽样，非随机",
                "适合国际间通路实践差异比较，不适合作为单病种外部验证集",
                "dopps.org 申请"),
            _ds("CNRDS（全国血液净化病例信息登记系统）", "国内登记",
                "国内最大透析登记，含人群基线与并发症",
                "不对外开放；需机构合作与伦理审批",
                "可提供国内人群基线与患病率，个体级验证需协作立项",
                "经合作单位申请"),
        ),
        "variables": ("年龄", "性别", "糖尿病", "通路类型（AVF/AVG/CVC）", "通路龄",
                      "通路血流量 Qa 与静态静脉压", "既往介入/手术史", "抗血小板或抗凝用药",
                      "随访起止与删失原因", "失功定义（首次干预 / 废弃 / 血栓）"),
        "n_needed": {
            "rule": "外部队列事件数 ≥100（或 EPV ≥10，取两者较大）",
            "floor": 100,
            "example": "5 个预测因子按 EPV=10 只需 50 事件，但外部验证建议 ≥100 事件"
                       "（事件率 20% 时约 500 例）才稳",
        },
        "refs": ("38626948", "39304914", "40388479"),
        "reality_check": "公开库里没有「含通路失功个体级终点」的队列。外部验证只有两条路："
                         "联合 2–3 家医院回顾性采集，或前瞻建队列。别指望 MIMIC/TCGA 能替你补这一块。",
    },
    "epv": {
        "variables": ("结局事件列（0/1）", "拟纳入的候选预测因子"),
        "n_needed": {
            "rule": "EPV ≥10：事件数 ≥ 10 × 参数个数；连续变量按每 1 个自由度计",
            "example": "拟纳入 8 个因子 → ≥80 事件；若事件率 15%，需 ≥533 例",
        },
        "refs": ("38626948", "39304914"),
        "reality_check": "先减参数，再加样本。加样本解决不了「80 个变量、60 个事件」这种结构性过拟合。",
    },
    "sample_size_small": {
        "variables": ("实际事件数", "纳入参数个数", "验证方式（Bootstrap 次数）"),
        "n_needed": {
            "rule": "不足 EPV 时：改用惩罚回归（LASSO/ridge）、减少候选变量、或 Bootstrap 内部验证",
            "example": "60 事件 + 6 个因子 → EPV=10 刚好；再多 1 个因子就跌破门槛",
        },
        "refs": ("38626948",),
        "reality_check": "样本小不是靠「多跑几种模型」补的；换个算法不会增加信息量。",
    },
    "feature_scarcity": {
        "variables": ("现有变量清单", "可补的常规检验（血常规/生化/凝血）", "通路影像或超声参数"),
        "n_needed": {"rule": "预测模型至少 3–5 个有临床先验的候选因子；不足时先做描述性研究",
                     "example": "只有年龄+性别 → 先做单中心描述，不要硬上多因素模型"},
        "refs": ("39304914",),
        "reality_check": "从病历里能补的变量通常是「已有但没提」；真正缺的往往要前瞻采集（如 Qa 序列）。",
    },
    "censoring_misuse": {
        "variables": ("随访时间", "结局事件", "删失原因（转院/肾移植/死亡/失访）", "竞争事件（死亡）"),
        "n_needed": {"rule": "生存分析事件数 ≥ 10 × 协变量数；竞争风险需单独报告累积发生率",
                     "example": "100 例随访、30 个失功事件 → 最多 3 个协变量（不加惩罚）"},
        "refs": ("39304914", "41996194"),
        "reality_check": "把「事件」当普通二分类，会同时丢掉时间和删失信息——这是方法学错误，不是风格差异。",
    },
    "gold_standard": {
        "variables": ("参照标准定义（造影/干预证实/临床判定）", "判定者与判定流程", "判定一致性（Kappa/ICC）"),
        "n_needed": {"rule": "参照标准需独立于待评价指标；至少 30 例阳性 + 30 例阴性",
                     "example": "以 DSA 为参照：阳性 ≥30、阴性 ≥30，才谈得上敏感度/特异度"},
        "refs": ("38626948",),
        "reality_check": "没有金标准时，别写「以临床诊断为准」了事——要么做潜类别，要么明确写「无参照标准」。",
    },
    "verification_bias": {
        "variables": ("是否所有研究对象都做了参照检查", "未做检查者的去向与原因", "检查指征"),
        "n_needed": {"rule": "部分验证偏倚无法靠加样本修复；需报告验证比例并做敏感性分析",
                     "example": "仅 40% 做了 DSA → 敏感度会被高估，必须报告并讨论"},
        "refs": ("38626948",),
        "reality_check": "只对「看起来有病」的人做造影，得到的敏感度必然虚高。这是设计问题。",
    },
    "confounding": {
        "variables": ("年龄", "糖尿病", "透析龄", "通路类型", "中心/术者", "基线炎症指标"),
        "n_needed": {"rule": "按 DAG 选最小充分调整集；不要「能收集到的都放进去」",
                     "example": "研究 Qa→失功：至少调整 糖尿病、通路类型、通路龄"},
        "refs": ("37399600",),
        "reality_check": "菌群研究的方差常被个体因素与批次吃掉大半；不先控这些，证候效应看不出来。",
    },
    "batch_effect": {
        "variables": ("测序批次/run ID", "采样日期", "试剂批号", "中心", "阴性对照", "测序深度"),
        "n_needed": {"rule": "每批次需含阴性对照；批次与分组不得完全共线",
                     "example": "3 个批次各 20 例、组间均衡 → 可估批次效应；若一批次全是病例则不可估"},
        "refs": ("39071165", "37399600"),
        "reality_check": "批次和分组共线时，任何校正方法都救不了；这是采样设计问题，只能重采。",
    },
    "multiplicity": {
        "variables": ("检验族定义", "校正方法（BH/FDR）", "校正前后显著特征数"),
        "n_needed": {"rule": "预先声明检验族与校正方法；报告校正前后显著数",
                     "example": "120 个菌属 × 2 组：BH-FDR 0.05，校正前 18 个、校正后 3 个"},
        "refs": (),
        "reality_check": "「校正后不显著但趋势一致」不是结论，是噪声。要么扩大样本，要么改假设。",
    },
    "syndrome_definition": {
        "variables": ("判定依据的标准版本（如 2019 共识）", "证候条目清单", "判定人资质与培训记录"),
        "n_needed": {"rule": "≥3 位判读者独立盲判；≥200 例才谈得上稳定估计",
                     "example": "2 位医师 → 只能报一致性，估不出敏感度/特异度"},
        "refs": (),
        "reality_check": "证候没有金标准是结构性的；把它当「无金标测量」做（潜类别 + 错分校正），"
                         "见 docs/methods/证候无金标测量.md。",
    },
    "syndrome_kappa": {
        "variables": ("患者×判读者 标签矩阵", "阳性类定义", "中心/机构列（多中心时）"),
        "n_needed": {"rule": "Kappa 需 ≥2 判读者、≥30 例；潜类别需 ≥3 判读者",
                     "example": "3 位医师 × 200 例 → 可同时估一致性、Se/Sp 与后验"},
        "refs": (),
        "reality_check": "只报 Kappa 会被问「为什么和一致率差这么远」；同时报 AC1/PABAK，"
                         "见 POST /api/syndrome/latent。",
    },
    "missing_duration": {
        "variables": ("首次通路建立日期", "首次干预日期", "通路废弃/更换日期", "末次随访或死亡日期"),
        "n_needed": {"rule": "随访时间可从日期差重建；缺失 >20% 时结论需打折",
                     "example": "有建立与废弃日期 → 可直接算通路生存时间，无需额外采集"},
        "refs": ("40304019",),
        "reality_check": "多数透析中心 HISS 里有这几个日期，只是没导出；先去信息科要，别先想前瞻。",
    },
    "missing_event": {
        "variables": ("失功判定标准", "首次干预记录（PTA/手术）", "血栓事件记录", "废弃原因"),
        "n_needed": {"rule": "事件定义必须在采集前写死；事后补定义会引入信息偏倚",
                     "example": "「首次干预」与「通路废弃」是两种终点，混用会让两组结果不可比"},
        "refs": ("39304914", "40388479"),
        "reality_check": "事件靠护理记录补，通常只能拿到「做过 PTA」，拿不到「为什么做」——指征缺失就无法判失功。",
    },
}


def _n_needed(spec: dict[str, Any] | None, profile: dict[str, Any] | None) -> dict[str, Any]:
    """把「需要多少样本」落成数字。

    只在能算的时候算：有画像就按画像的候选因子数给事件数下限；没有就只给规则与例子。
    不编一个看起来精确的数——那比不给更糟。
    """
    if not spec:
        return {}
    out = {"rule": spec.get("rule", ""), "example": spec.get("example", "")}
    if not profile:
        return out
    k = profile.get("n_numeric")
    rows = profile.get("rows")
    if isinstance(k, int) and k > 0:
        kk = min(k, 12)                      # 超过 12 个因子的模型本身就该重设计
        events = max(int(spec.get("floor") or 0), 10 * kk)
        out["predictors_assumed"] = kk
        out["events_min"] = events
        if isinstance(rows, int) and rows > 0 and "event_rate" in profile:
            rate = float(profile["event_rate"])
            if 0 < rate < 1:
                out["n_min"] = int(round(events / rate))
                out["basis"] = f"EPV=10 × {kk} 个因子 ÷ 事件率 {rate:.0%}"
        floor = int(spec.get("floor") or 0)
        out["basis"] = out.get("basis") or (
            f"max(下限 {floor}, EPV=10 × {kk} 个候选因子)" if floor else f"EPV=10 × {kk} 个候选因子")
    return out


def _supply(gid: str, profile: dict[str, Any] | None) -> dict[str, Any] | None:
    s = SUPPLY.get(gid)
    if not s:
        return None
    cites = [c for c in (_cite(p) for p in s.get("refs", ())) if c]
    missing = [p for p in s.get("refs", ()) if not _cite(p)]
    return {
        "public_data": list(s.get("public_data", ())),
        "variables": list(s.get("variables", ())),
        "n_needed": _n_needed(s.get("n_needed"), profile),
        "citations": cites,
        "citations_missing": missing,
        "reality_check": s.get("reality_check", ""),
        "note": "公开数据的适用性必须自行核对变量表；引用只证明文献存在，不代表它支持你的具体结论。",
    }


def text(gid: str) -> str:
    """取缺口的显示文本（单一来源，避免文本与 id 漂移）。"""
    g = GAP.get(gid)
    return g["text"] if g else gid


def detail(gid: str, profile: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """取缺口完整详情：严重度、原理、门槛、**补齐供给**（数据集/样本量/变量/文献）。

    ``profile`` 可选：给了画像就能把「需要多少样本」算成具体数字（EPV × 候选因子数）；
    不给就只回规则与例子。不做「看着精确其实拍的」数字。
    """
    g = GAP.get(gid)
    if not g:
        return None
    out = {
        "id": gid,
        "label": g["label"],
        "text": g["text"],
        "severity": g["severity"],
        "severity_label": SEVERITY_LABEL.get(g["severity"], g["severity"]),
        "why": g["why"],
        "threshold": g.get("threshold", ""),
        "routes": list(g.get("routes", ())),
    }
    sup = _supply(gid, profile)
    if sup:
        out["supply"] = sup
    return out


def catalog() -> dict[str, Any]:
    """完整缺口目录，供前端一次性拿到（避免逐条请求）。"""
    items = [detail(k) for k in GAP]
    return {
        "ok": True,
        "gaps": items,
        "stats": {
            "total": len(items),
            "blocker": sum(1 for x in items if x["severity"] == "blocker"),
            "major": sum(1 for x in items if x["severity"] == "major"),
            "minor": sum(1 for x in items if x["severity"] == "minor"),
        },
        "severity_labels": SEVERITY_LABEL,
        "disclaimer": (
            "补齐路径给的是**方向与代价估算**，不是承诺。公开数据集能否用于你的病种，"
            "请自行核对变量表；周期估算不含伦理审批排队时间。"
        ),
    }
