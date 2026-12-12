"""中医药成果管理：成果登记 + 论文产出链路。

两块内容，分开说清
------------------
1. **成果登记**（``ASSET_TYPES``）：模型、数据集、论文、专利、软著、指南共识、报告。
   每类给出必填字段与状态流转。没登记的成果等于不存在——三个月后你自己也想不起来
   那个 AUC 0.86 的模型是在哪版数据上跑的。
2. **论文产出**（``PAPER_TRACKS``）：按研究类型给出「报告规范 → 目标期刊 → 产出物清单」。

中医药论文的特有坑（这几条比通用写作指南更要紧）
------------------------------------------------
- **医案类**走 CARE，但 CARE 本身不覆盖方药剂量，需补 CONSORT-CHM 的干预描述项
- **针灸类**必须走 STRICTA，缺取穴依据与得气描述会被直接拒
- **中药复方**走 CONSORT-CHM 扩展，成分与批次溯源是审稿人必问
- **组学 + 证候**是当前最容易被质疑的组合：证候没有客观标签时，
  任何「证候相关菌群」的结论都站不住——这不是统计问题，是测量问题

关于期刊
--------
本模块只给**期刊名与收稿范围**，不给影响因子与分区——那些数字每年变，
写死在代码里就是制造错误信息。选刊前请自行核对当年 JCR / 中科院分区。
"""
from __future__ import annotations

from typing import Any, Literal

Stage = Literal["draft", "internal-review", "external-review", "revision",
                "accepted", "published"]

STAGE_LABEL: dict[str, str] = {
    "draft": "草稿",
    "internal-review": "内部评审",
    "external-review": "外审中",
    "revision": "修回",
    "accepted": "接收",
    "published": "已发表",
}


# ---------------------------------------------------------------------------
# 一、成果类型
# ---------------------------------------------------------------------------
ASSET_TYPES: tuple[dict[str, Any], ...] = (
    {
        "key": "model", "label": "模型", "icon": "brain",
        "required": ("模型名与版本", "任务类型", "训练数据来源与版本",
                     "评估指标与验证方式", "适用边界与禁忌", "权重存放位置与哈希"),
        "why": "缺「验证方式」的模型无法判断是否过拟合；缺「适用边界」的模型会被误用",
        "versioning": "语义化版本 + 数据指纹；数据一变即升 minor",
    },
    {
        "key": "dataset", "label": "数据集", "icon": "database",
        "required": ("数据集名与版本", "样本量与纳排标准", "变量字典",
                     "伦理批件号", "脱敏方式", "存放位置与访问权限"),
        "why": "没有纳排标准的数据集不可复现；没有批件号的数据集不能用于发表",
        "versioning": "数据指纹（内容哈希）+ 变更日志",
    },
    {
        "key": "paper", "label": "论文", "icon": "file-text",
        "required": ("题目", "研究类型", "报告规范", "目标期刊", "作者与贡献",
                     "对应数据集与模型版本", "阶段"),
        "why": "论文与数据/模型的版本必须绑定，否则修回时无法复现主结果",
        "versioning": "投稿版本号（v1 投稿 / v2 修回）",
    },
    {
        "key": "patent", "label": "专利", "icon": "award",
        "required": ("名称", "类型（发明/实用新型/外观）", "申请号", "申请日",
                     "发明人", "技术方案要点", "与论文的公开时序"),
        "why": "**论文公开早于专利申请会毁掉新颖性**，时序必须登记",
        "versioning": "申请号即版本",
    },
    {
        "key": "software", "label": "软件著作权", "icon": "package",
        "required": ("软件名与版本", "登记号", "完成日", "著作权人", "代码范围说明"),
        "why": "登记范围要与实际交付代码一致，否则维权时对不上",
        "versioning": "登记版本号",
    },
    {
        "key": "guideline", "label": "指南 / 共识", "icon": "book",
        "required": ("名称", "发布机构", "证据分级方法", "共识形成方法（德尔菲轮次）",
                     "适用人群", "更新周期"),
        "why": "无证据分级的共识只是专家意见，不能作为临床依据引用",
        "versioning": "发布年份 + 修订号",
    },
    {
        "key": "report", "label": "分析报告", "icon": "clipboard",
        "required": ("报告名", "对应项目", "数据快照指纹", "分析脚本版本",
                     "结论与局限", "生成时间"),
        "why": "报告与数据快照不绑定，三个月后无法回答「这个数是怎么算的」",
        "versioning": "每次重跑生成新快照，不覆盖旧报告",
    },
)


# ---------------------------------------------------------------------------
# 二、论文产出链路
# ---------------------------------------------------------------------------
def _track(key: str, label: str, when: str, guideline: list[dict[str, str]],
           journals: list[str], checklist: tuple[str, ...],
           pitfall: str) -> dict[str, Any]:
    return {
        "key": key, "label": label, "when": when,
        "guidelines": guideline,
        "journals": journals,
        "checklist": list(checklist),
        "pitfall": pitfall,
    }


PAPER_TRACKS: tuple[dict[str, Any], ...] = (
    _track(
        "case-series", "医案 / 病例系列", "名老中医经验整理、典型病案",
        [{"name": "CARE", "note": "病例报告首选；但不覆盖方药剂量描述"},
         {"name": "CONSORT-CHM 扩展", "note": "补干预描述项（组成、剂量、煎服法、批次）"}],
        ["Journal of Traditional Chinese Medical Sciences", "Chinese Medicine (BMC)",
         "中医杂志（中文）"],
        ("患者知情与发表同意", "四诊信息完整（望闻问切逐项）", "方药组成含剂量与煎服法",
         "疗效判定标准与判定者", "随访时长与失访说明", "按 CARE 逐条自检"),
        "医案最常被拒的原因是「无法排除自愈与安慰剂」——需在讨论里正面回应，"
        "而不是只描述「效如桴鼓」。",
    ),
    _track(
        "clinical-trial", "临床研究（干预性）", "方剂/针灸/推拿的疗效验证",
        [{"name": "CONSORT", "note": "随机对照试验主规范"},
         {"name": "CONSORT-CHM", "note": "中药复方扩展：批次、炮制、质控"},
         {"name": "STRICTA", "note": "针灸干预必须：取穴依据、针具、得气、留针时长"},
         {"name": "SPIRIT", "note": "方案注册用"}],
        ["Phytomedicine", "Journal of Ethnopharmacology",
         "Chinese Journal of Integrative Medicine", "Acupuncture in Medicine"],
        ("试验注册号（ChiCTR/ClinicalTrials）", "样本量估算依据与参数",
         "随机化与盲法实施细节", "中药批次与质检报告", "主要终点与次要终点区分",
         "不良事件记录", "意向性分析（ITT）"),
        "中药复方的最大质疑点是「批次不一致导致结果不可复制」——"
        "必须提供至少三个批次的指纹图谱与主要成分含量。",
    ),
    _track(
        "observational", "观察性研究 / 队列", "证候与结局关联、真实世界研究",
        [{"name": "STROBE", "note": "横断面/队列/病例对照通用"},
         {"name": "TRIPOD+AI", "note": "若含预测模型，必须补此规范"}],
        ["Journal of Ethnopharmacology", "Frontiers in Pharmacology",
         "Chinese Medicine (BMC)"],
        ("纳排标准与流程图", "暴露/证候的测量方法与一致性（Kappa）",
         "混杂因素控制策略", "缺失数据处理与机制假设", "随访完整率",
         "敏感性分析"),
        "证候判定的**评定者间一致性**是审稿人必问项。没有 Kappa 值的辨证结论，"
        "在方法学上不成立。",
    ),
    _track(
        "prediction", "预测模型 / 病证结合", "证候客观化指标到硬终点的风险建模",
        [{"name": "TRIPOD+AI", "note": "预测模型报告规范（2024 更新版）"},
         {"name": "STROBE", "note": "队列部分"}],
        ["Phytomedicine", "Chinese Journal of Integrative Medicine",
         "Computers in Biology and Medicine"],
        ("事件数（EPV）与变量数之比", "内部验证（Bootstrap/交叉验证）",
         "外部验证队列来源", "区分度（AUC）与校准（校准曲线 + Hosmer-Lemeshow）",
         "临床决策曲线（DCA）", "模型可解释性（SHAP/特征重要性）",
         "完整模型公式或可访问的计算工具"),
        "只报 AUC 不报校准与 DCA 是预测模型最典型的硬伤——"
        "AUC 高的模型可能校准极差，临床不可用。",
    ),
    _track(
        "mechanism", "机制研究（网络药理 / 分子对接 / 组学）", "作用机制、靶点、通路",
        [{"name": "ARRIVE", "note": "涉及动物实验时必用"},
         {"name": "MIQE / MISEV 等", "note": "视具体实验而定"},
         {"name": "无专用规范时", "note": "按目标期刊 Methods 清单逐条自证可复现"}],
        ["Phytomedicine", "Journal of Ethnopharmacology", "Frontiers in Pharmacology"],
        ("成分-靶点数据的数据库版本与检索日期", "对接软件版本与打分函数",
         "阈值设定依据（非「约定俗成」）", "阳性对照", "富集分析的背景基因集来源",
         "实验验证（湿实验）支撑结论"),
        "纯生信的网络药理文章已大面积被拒——**没有湿实验验证的机制结论，"
        "现在很难过审**。至少需要关键靶点的表达验证。",
    ),
    _track(
        "omics", "组学 / 微生物组", "舌苔 16S、代谢组与证候关联",
        [{"name": "STROBE-ME", "note": "分子流行病学扩展"},
         {"name": "MIxS", "note": "元数据最小信息标准"}],
        ["Chinese Medicine (BMC)", "Frontiers in Cellular and Infection Microbiology",
         "Journal of Ethnopharmacology"],
        ("采样 SOP 与元数据完整度", "批次效应评估与校正", "α/β 多样性统计方法",
         "差异分析的多重检验校正", "阴性/阳性对照结果", "证候标签的判定与一致性",
         "功能预测的局限性说明"),
        "**这是中医药组学最大的方法学陷阱**：证候若无客观标签，"
        "「某证候特征菌群」的结论无法被任何其他团队复现。"
        "投稿前必须先回答：你的「证候」是怎么判定的、谁判的、一致性多少。",
    ),
    _track(
        "review", "综述 / 系统评价", "证据汇总、方法学梳理",
        [{"name": "PRISMA 2020", "note": "系统评价与 meta 分析"},
         {"name": "PRISMA-ScR", "note": "范围综述"},
         {"name": "AMSTAR 2", "note": "评价纳入研究的方法学质量"}],
        ["Phytomedicine", "Journal of Ethnopharmacology",
         "Chinese Journal of Integrative Medicine"],
        ("检索策略可复现（数据库、日期、检索式全文）", "双人筛选与分歧解决",
         "偏倚风险评估", "异质性来源分析", "发表偏倚检验（漏斗图/Egger）",
         "GRADE 证据分级"),
        "中医药系统评价的通病是「纳入研究质量普遍极低却不做 GRADE」——"
        "结论必须落在证据等级上，而不是「显示有效」。",
    ),
)


# ---------------------------------------------------------------------------
# 三、成果管理台账（运行期由前端/后端写入 var/）
# ---------------------------------------------------------------------------
def _ledger_note() -> dict[str, Any]:
    return {
        "storage": "var/tcm_assets.json",
        "why": (
            "台账存本地而非数据库：单人/小组场景够用，且随项目目录一起备份。"
            "多人协作时再迁 SQLite。"
        ),
        "fields": ("id", "type", "title", "version", "stage", "owner",
                   "linked_data", "linked_model", "created_at", "updated_at", "notes"),
        "not_implemented": (
            "当前只提供**登记规范与查询视图**，尚不提供写入与版本对比接口。"
            "写入需先确定项目与权限模型，避免谁都能改台账。"
        ),
    }


def outputs() -> dict[str, Any]:
    """整页成果与论文数据。"""
    return {
        "ok": True,
        "asset_types": list(ASSET_TYPES),
        "paper_tracks": list(PAPER_TRACKS),
        "stages": [{"key": k, "label": v} for k, v in STAGE_LABEL.items()],
        "ledger": _ledger_note(),
        "stats": {
            "asset_types": len(ASSET_TYPES),
            "paper_tracks": len(PAPER_TRACKS),
            "journals": len({j for t in PAPER_TRACKS for j in t["journals"]}),
            "guidelines": len({g["name"] for t in PAPER_TRACKS for g in t["guidelines"]}),
        },
        "disclaimer": (
            "期刊只给名称与收稿范围，**不给影响因子与分区**——那些数字每年变动，"
            "写死即错误。选刊前请核对当年 JCR / 中科院分区。"
        ),
    }


def track(key: str) -> dict[str, Any] | None:
    for t in PAPER_TRACKS:
        if t["key"] == key:
            return t
    return None
