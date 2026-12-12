"""论文复现目录：经典论文条目 + 对应站内复现路径。

定位
----
与 ``#/gaps``（G1–G13 技术缺口）不同：那边是「平台还缺什么能力」，这里是
「已发表的经典论文，用站内哪条流水线复现」。面向的是读者视角——先看到论文，
再看到复现步骤，而不是先看命令列表。

数据来源与诚实边界
------------------
初始 4 条取自用户提供的参考站截图（孟德尔系列），**只有标题、期刊、年月、
分区与影响因子**是截图可见信息；卷期页码、DOI 一律留空，标「待核」。
不补全、不推测——论文条目一旦写错卷期或 DOI，读者按图索骥就会扑空。

后续由作者提供清单，往 ``PAPERS`` 里加即可；每条至少要给：中文简称、英文标题、
期刊、系列、以及它属于哪条复现路径。缺的字段留空，页面会显示「待补」而不是空白。
"""
from __future__ import annotations

SERIES = [
    {"id": "clinical", "cn": "临床预测模型", "desc": "列线图、ROC/校准/DCA、外部验证"},
    {"id": "nhanes", "cn": "NHANES 系列", "desc": "横断面/随访研究，复杂抽样加权"},
    {"id": "mendel", "cn": "孟德尔系列", "desc": "两样本/多变量 MR、药靶与共定位"},
    {"id": "bioinfo", "cn": "生信系列", "desc": "差异表达、富集、免疫浸润、预后签名"},
    {"id": "tcmai", "cn": "中医 AI 系列", "desc": "证候客观化、方证映射、嵌入空间与生物医学关联"},
]

#: 复现路径：把论文类型映射到站内可直接执行的流水线。
#: ``steps`` 面向读者（人话），``entry`` 是真正能跑的命令，两者都要有。
PIPELINES: dict[str, dict] = {
    "mendel": {
        "label": "两样本孟德尔随机化",
        "entry": "kunai_std.causal.mr:mr_report",
        "steps": [
            "准备暴露与结局的 GWAS 汇总数据（SNP、beta、se、效应等位基因）",
            "等位基因对齐：链翻转与回文 SNP 定相（mr_harmonize）",
            "主分析：IVW（固定/随机）+ Cochran Q 与 I²",
            "敏感性：MR-Egger（截距=定向多效性）、加权中位数、留一法",
            "出图：散点、森林、漏斗；结果表进正文",
        ],
        "note": "工具变量需满足相关性、独立性、排他性；F 统计量 <10 提示弱工具偏倚。",
    },
    "clinical": {
        "label": "临床预测模型（TRIPOD 流程）",
        "entry": "kunai_std.stats.prediction:prediction_model",
        "steps": [
            "确定结局与候选预测因子，先算 EPV（事件数/变量数 ≥10）",
            "训练/验证划分（或外部验证集），缺失值多重插补",
            "建模：logistic 或 Cox；变量筛选（单因素 + LASSO）",
            "评价：AUC + 校准曲线 + DCA；报告 95%CI",
            "呈现：列线图或风险评分表",
        ],
        "note": "训练集 AUC 不能当结果报；外部验证缺失时必须在局限里写明。",
    },
    "nhanes": {
        "label": "NHANES 横断面/随访分析",
        "entry": "kunai_std.stats.survey:survey_regression",
        "steps": [
            "按周期下载模块并合并（人口学 + 暴露 + 结局 + 权重）",
            "确定 2 年或多周期权重，处理分层与 PSU",
            "基线表（加权）+ 组间比较",
            "加权回归或 RCS 看剂量反应",
            "敏感性：排除早期事件、不同权重方案",
        ],
        "note": "忽略权重会同时偏倚点估计与标准误；多周期合并的权重规则各不相同，需按官方文档。",
    },
    "bioinfo": {
        "label": "生信：差异—富集—预后",
        "entry": "kunai_std.omics:deg",
        "steps": [
            "表达矩阵质控与标准化（log2、批次校正）",
            "差异表达（limma/秩和）+ BH 校正 + 火山图",
            "GO/KEGG/Reactome 富集（ORA 或 GSEA）",
            "免疫浸润打分或 WGCNA 找模块",
            "预后签名：单因素→多因素 Cox→C-index 与校准",
        ],
        "note": "批次效应与「用结局筛选特征」是最常见的两类致命问题。",
    },
    "tcmai": {
        "label": "中医 AI：症状—方剂嵌入空间（TCM-ES）复现",
        "entry": "kunai_std.stats.dimreduce:pca_analysis",
        "steps": [
            "整理配对的「症状组合—方剂」记录，建立标准化症状表与药材表（原文 84,491 条，26,339 条建模）",
            "训练 Transformer 自编码器：瓶颈压缩 + 自/交叉注意力 + 重建 + 对比学习；证候标签与生物医学信息不入训练",
            "取瓶颈向量为 TCM-ES，用 PCA 投影到前 3 主成分并看药性（寒凉/平/温热）沿 PC 的分布",
            "下游验证：方剂预测（TCM-PD 外部基准 P@5/R@20/F1@20）、临床结局关联、双向集合检索",
            "事后映射生物实体（疾病/靶点/化合物/药物）入固定空间，做 GO 模块暴露与 PPI 网络一致性检验",
            "复现主图：用作者 GitHub 的 figure_data CSV 重绘 Figure 1/2（本项目已产出 16 张四件套）",
        ],
        "note": "核心是「证候=低维瓶颈」的编解码假设；嵌入邻近只是关联假设生成，不等于疗效或因果证据。"
                "完整训练语料受伦理限制未公开，只能用示例数据跑通；主图数值可从作者仓库复现。",
    },
}


def P(pid: str, code: str, title_en: str, journal: str, date: str, series: str,
      quartile: str = "", impact: float | None = None, tags: list[str] | None = None,
      title_cn: str = "", doi: str = "", status: str = "pending",
      verified: bool = False, note: str = "") -> dict:
    """一条论文复现记录。

    ``verified=False`` 表示期刊/分区/IF 尚未核对原文 —— 页面上会打「待核」，
    避免读者把它当准确信息引用。
    """
    return {
        "id": pid, "code": code, "title_cn": title_cn or code,
        "title_en": title_en, "journal": journal, "date": date,
        "quartile": quartile, "impact": impact, "series": series,
        "tags": tags or [], "doi": doi, "status": status,
        "verified": verified, "note": note,
    }


PAPERS: list[dict] = [
    P("mr1", "孟德尔复现 1",
      "The Causal Relationships Between Gut Microbiota, Brain Volume, and Intelligence: "
      "A Two-Step Mendelian Randomization Analysis",
      "Biol Psychiatry", "2024-03", "mendel", "一区", 10.6, ["孟德尔", "两步法", "影像"],
      title_cn="肠道菌群、脑体积与智力的因果链：两步孟德尔随机化",
      note="信息取自参考站截图，卷期页码与 DOI 待核；两步 MR 需要「菌群→脑体积」与"
           "「脑体积→智力」两段工具变量。"),
    P("mr2", "孟德尔复现 2",
      "Exploring the Impact of Antireflux Treatment on Risk of Esophageal Adenocarcinoma "
      "in Patients With Barrett's Esophagus",
      "Gastroenterology", "2024-05", "mendel", "一区", 29.4, ["孟德尔", "药靶"],
      title_cn="抗反流治疗与 Barrett 食管患者食管腺癌风险",
      note="信息取自参考站截图，标题在截图中被截断，录入时请补全原题；药靶 MR 需 cis-SNP。"),
    P("mr3", "孟德尔复现 3",
      "Associations between rheumatoid arthritis and skin cancer: A bidirectional "
      "two-sample Mendelian randomization study",
      "J Am Acad Dermatol", "2024-01", "mendel", "一区", 13.8, ["孟德尔", "双向"],
      title_cn="类风湿关节炎与皮肤癌：双向两样本 MR",
      note="双向 MR 要分别以两个性状为暴露各跑一遍，并做 Steiger 方向性检验。"),
    P("mr4", "孟德尔复现 4",
      "Association Between Rheumatoid Arthritis and Osteoporosis in Japanese Populations: "
      "A Mendelian Randomization Study",
      "Arthritis Rheumatol", "2023-08", "mendel", "一区", 13.3, ["孟德尔", "东亚人群"],
      title_cn="日本人群中类风湿关节炎与骨质疏松的 MR 研究",
      note="东亚人群需用 Biobank Japan 等东亚 GWAS，不能直接套欧洲人群的工具变量。"),
    P("tcmai1", "中医AI复现 1",
      "Artificial intelligence models Traditional Chinese Medicine principles to "
      "integrate with biomedicine",
      "iMeta", "2026", "tcmai", "生物学一区Top", 44.4,
      ["中医AI", "证候客观化", "Transformer", "嵌入空间", "知识图谱"],
      title_cn="AI 建模中医原理以与生物医学融合：TCM 嵌入空间（TCM-ES）",
      doi="10.1002/imt2.70185", verified=True,
      note="Li H 等, iMeta 2026, e70185。84,491 条方剂记录训练 Transformer 自编码器，"
           "证候作低维瓶颈；主图绘图数据与脚本开源于 github.com/kulasimu/TCM-embedding-space。"
           "本项目已按 figure_data 复现 Figure 1/2 共 16 张四件套图（见 论文复现/TCM-ES_iMeta2026/figures）。"
           "期刊 IF 44.4 为 2025 JCR、分区为中科院生物学 1 区 Top。"),
]


def catalog() -> dict:
    counts = {s["id"]: 0 for s in SERIES}
    for p in PAPERS:
        counts[p["series"]] = counts.get(p["series"], 0) + 1
    return {
        "series": [{**s, "count": counts.get(s["id"], 0)} for s in SERIES],
        "papers": PAPERS,
        "pipelines": PIPELINES,
        "n_total": len(PAPERS),
        "n_verified": sum(1 for p in PAPERS if p["verified"]),
    }


def find(pid: str) -> dict | None:
    for p in PAPERS:
        if p["id"] == pid:
            return p
    return None
