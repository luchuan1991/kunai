"""中医药统一支撑能力：八个能力域 + 七类数据接入的注册表。

设计立场
--------
用户要的是「八个大模型」。真实情况是：kunai 现在有分子对接、ADMET、方剂检索、
网络药理、组学分析、医案库、对话（可接本地或国产 API 大模型）这些**真能跑的
组件**，但没有舌象识别模型、没有脉象深度学习模型、没有医院 HIS 对接、没有
多语种平行语料。

所以这个模块只做一件事：**把已有的挂上、把没有的标清楚**。每个场景三个状态：

- ``ready``    站内已有入口，点了能出结果
- ``partial``  部分能力在（有数据或缺最后一步），需要用户补数据或人工判读
- ``plan``     平台还没有，列出缺什么、需要什么数据才能做

虚标「已支持」是最贵的错误：临床用户第一次点进去发现跑不出东西，后面所有
功能他都不信了。

数据接入同理。七类数据的现状**逐条写实**：舌面照片能存能看图，但没有分割
模型；脉象波形只有格式约定，没有设备对接；16S/代谢组能跑通用组学流程，
但没有中医证候标签体系。
"""
from __future__ import annotations

from typing import Any, Literal

Status = Literal["ready", "partial", "plan"]

STATUS_LABEL: dict[str, str] = {
    "ready": "可用",
    "partial": "部分可用",
    "plan": "规划中",
}


def _scene(sid: str, label: str, status: Status, entry: str = "",
           note: str = "", needs: tuple[str, ...] = ()) -> dict[str, Any]:
    return {
        "id": sid, "label": label, "status": status,
        "status_label": STATUS_LABEL[status],
        "entry": entry, "note": note, "needs": list(needs),
    }


#: 八个能力域。顺序即界面上的切换顺序，从「做药」到「用人」到「管理」到「传播」。
DOMAINS: tuple[dict[str, Any], ...] = (
    {
        "key": "drug",
        "label": "药物研发",
        "sub": "中药与创新药物的发现、设计、评价与工艺",
        "scenes": (
            _scene("target", "靶点发现", "ready", "#/disease-target",
                   "疾病-靶点证据分层 + 可药性 + 虚拟敲除"),
            _scene("component", "活性成分筛选", "ready", "#/absorbed",
                   "OB/DL/Caco-2 多参数门控，TCMSP 成分-靶点库 8.4 万条"),
            _scene("design", "分子设计", "partial", "#/docking",
                   "有对接与骨架借用，没有从头生成（de novo）",
                   ("生成式模型权重", "合成可及性评估")),
            _scene("admet", "ADMET 成药性", "ready", "#/admet",
                   "理化性质、毒性端点、口服生物利用度规则"),
            _scene("formula", "方剂配伍优化", "partial", "#/formula",
                   "君臣佐使与剂量区间有规则库；拆方/析因实验设计需人工",
                   ("配伍实验数据",)),
            _scene("quality", "质量控制与工艺", "plan", "",
                   "缺药材指纹图谱库与工艺参数模型",
                   ("HPLC/MS 指纹图谱", "提取工艺参数", "批次质检记录")),
        ),
    },
    {
        "key": "herb",
        "label": "中草药",
        "sub": "识别、性味归经、功效、产地炮制与质量",
        "scenes": (
            _scene("identify", "草药识别", "plan", "",
                   "缺饮片/原植物图像数据集与细粒度分类模型",
                   ("饮片图像（含混淆品）", "产地标注")),
            _scene("property", "性味归经", "partial", "#/formula-db",
                   "499 味药材的属性可查；中医术语库另提供 8,523 条化合物的分子式与 CAS，"
                   "但「药典条目 → 可推理属性」仍未结构化",
                   ("药典条目结构化",)),
            _scene("efficacy", "功效主治", "partial", "#/consilia",
                   "可检索方剂-功效-主治；术语库有 848 条治法，缺「功效→靶点→通路」的桥"),
            _scene("origin", "产地与炮制", "plan", "",
                   "缺道地药材产地库与炮制前后成分变化数据",
                   ("产地溯源数据", "炮制工艺对比")),
            _scene("qc", "质量评价", "plan", "",
                   "同「药物研发 · 质量控制」，共用一套指纹图谱需求",
                   # 共用需求也要写全：工具卡上只显示自己的 needs，
                   # 写「同上」读者得跳回另一个域才知道缺什么。
                   ("HPLC/MS 指纹图谱", "提取工艺参数", "批次质检记录")),
        ),
    },
    {
        "key": "clinic",
        "label": "诊疗",
        "sub": "辨证论治全过程，覆盖草药、偏方、针灸",
        "scenes": (
            _scene("syndrome", "辨证论治", "partial", "#/assistant",
                   "对话可做证候归纳与治法建议；证候标准化依赖人工终审",
                   ("证候标签体系", "专家标注医案")),
            _scene("prescription", "方证对应", "ready", "#/consilia",
                   "医案-方剂-证候检索，含经典方与经验方"),
            _scene("empirical", "偏方验方", "partial", "#/formula-db",
                   "方剂库可检索；偏方缺来源可靠性分级"),
            _scene("acupuncture", "针灸取穴", "partial", "#/heritage",
                   "术语库收录 362 个腧穴及归经，可检索；配穴规则引擎仍缺",
                   ("配穴规则库",)),
            _scene("outcome", "疗效评估", "partial", "#/stats",
                   "统计方法齐全，缺中医证候疗效评价量表",
                   ("证候积分量表",)),
        ),
    },
    {
        "key": "diagnosis",
        "label": "特色诊断",
        "sub": "望闻问切 · 舌诊脉诊 · 中西互参",
        "scenes": (
            _scene("tongue", "舌诊", "plan", "",
                   "能存舌面照片并按图问答，但没有舌质/苔色/苔厚分割模型",
                   ("标注舌象图（舌质/苔色/润燥）", "与证候对应的配对标注")),
            _scene("face", "面诊", "plan", "",
                   "同上，缺面色/光泽分区标注",
                   ("面象标注数据", "光照标准化方案")),
            _scene("pulse", "脉诊", "plan", "",
                   "只有波形格式约定（可用太一设备 SDK 采集），没有脉象分类模型",
                   ("脉象波形 + 医师判读配对", "采集设备对接")),
            _scene("four", "四诊合参", "plan", "",
                   "四诊单模态都未成型，合参暂不做承诺",
                   ("至少两个模态的标注数据",)),
            _scene("integrated", "中西互参判读", "partial", "#/rad-mech",
                   "影像-机制关联可用；检验指标与证候的联合模型缺配对数据",
                   ("证候-检验配对队列",)),
        ),
    },
    {
        "key": "master",
        "label": "名医数字人",
        "sub": "国医大师与名老中医经验传承",
        "scenes": (
            _scene("case", "医案挖掘", "ready", "#/cases",
                   "医案库检索与结构化抽取，可按病种/方剂/证候聚合"),
            _scene("teaching", "跟诊带教", "partial", "#/assistant",
                   "能把跟诊记录转成问答与要点；没有数字人形象与语音",
                   ("讲稿/音视频转写", "师徒对话语料")),
            _scene("qa", "经验问答", "partial", "#/assistant",
                   "接国产大模型可做经验问答；缺名医个人语料的微调",
                   ("授权语料 + 微调", "引用溯源")),
            _scene("media", "讲稿与音视频整理", "plan", "",
                   "缺转写-分段-要点抽取流水线",
                   ("音视频素材", "转写服务")),
        ),
    },
    {
        "key": "hospital",
        "label": "医院管理",
        "sub": "中西医医院运营、病种、质控与医保",
        "scenes": (
            _scene("operation", "运营分析", "plan", "",
                   "缺 HIS/HRP 数据接口，平台不碰院内部署的运营数据",
                   ("HIS 导出", "科室成本核算口径")),
            _scene("disease", "病种管理", "partial", "#/stats",
                   "病种队列的统计与建模能做；DRG/DIP 分组需医保口径",
                   ("DRG/DIP 分组表",)),
            _scene("qc", "质量控制", "plan", "",
                   "缺中医病历质控规则（四诊完整性、辨证一致性）",
                   ("质控规则库", "抽查标注")),
            _scene("insurance", "医保管理", "plan", "",
                   "政策口径变化快，需按地区维护规则，暂不做",
                   ("地区医保规则",)),
        ),
    },
    {
        "key": "health",
        "label": "健康管理",
        "sub": "养生、治未病、慢病与健康咨询",
        "scenes": (
            # 原入口写的是 #/qa，站内没有这个页面（点进去只会显示「未知页面」）。
            # 现在没有体质计分页，就不给假入口：说清「能问、不能算」。
            _scene("constitution", "体质辨识", "partial", "",
                   "对话式体质辨识问答可用；缺 CCMQ 量表计分页与体质-干预随访数据",
                   ("体质随访队列", "量表计分页")),
            _scene("preventive", "治未病", "partial", "#/assistant",
                   "可给生活方式与调养建议；缺循证依据分级",
                   ("干预方案证据库",)),
            _scene("chronic", "慢病管理", "partial", "#/stats",
                   "随访数据分析与风险预测可做（Cox/ML）",
                   ("随访数据",)),
            _scene("consult", "健康咨询", "ready", "#/assistant",
                   "对话式咨询可用，医疗建议必须人工终审"),
        ),
    },
    {
        "key": "global",
        "label": "国际传播",
        "sub": "多语种服务与中医药文化输出",
        "scenes": (
            _scene("multilingual", "多语种问答", "partial", "#/assistant",
                   "接大模型可做多语种；缺中医药术语的标准译法对照",
                   ("WHO 术语对照表", "多语种平行语料")),
            _scene("glossary", "术语对照", "plan", "",
                   "缺中-英-日-韩术语库与同义词映射",
                   ("术语库授权",)),
            _scene("classics", "古籍译介", "partial", "#/assistant",
                   "能译能注；校注质量需专家审，不做自动定稿",
                   ("校注本对照",)),
            _scene("compliance", "海外合规", "plan", "",
                   "各国对中医诊疗的监管差异大，需按国别维护",
                   ("国别合规清单",)),
        ),
    },
)


#: 七类数据接入。``state`` 与场景同口径，``path`` 指向平台内落地位置。
DATA_MATRIX: tuple[dict[str, Any], ...] = (
    {
        "key": "tongue_face", "label": "舌象 / 面象图像",
        "formats": "JPG / PNG / HEIC，门诊拍摄",
        "state": "partial", "path": "var/uploads/ + 图像问答",
        "note": "能存、能调多模态模型看图描述；没有舌质/苔色分割与定量",
        "needs": "标注图 + 光照标准化 + 与证候配对",
    },
    {
        "key": "pulse", "label": "脉象波形",
        "formats": "设备导出的时序（CSV / 二进制）",
        "state": "plan", "path": "—",
        "note": "只有格式约定；太一脉诊 SDK 可采集，平台侧未接",
        "needs": "设备对接 + 医师判读配对 + 波形质控规则",
    },
    {
        "key": "emr", "label": "医案与处方",
        "formats": "CSV / Excel / 文本 / 扫描件 OCR",
        "state": "ready", "path": "var/uploads/ + 医案库",
        "note": "可批量导入、结构化抽取（证候/方药/剂量）、按病种聚合",
        "needs": "抽取结果需人工终审；方剂剂量单位需统一",
    },
    {
        "key": "discipleship", "label": "跟诊记录 / 讲稿 / 音视频",
        "formats": "DOCX / PPTX / 音频 / 视频",
        "state": "partial", "path": "var/uploads/ + 对话",
        "note": "文档可解析成文本进问答；音视频转写未接",
        "needs": "转写服务 + 说话人分离 + 段落对齐",
    },
    {
        "key": "classics", "label": "古籍校注与专题知识库",
        "formats": "PDF / 文本 / 结构化条目",
        "state": "partial", "path": "kunai_std/knowledge + 检索",
        "note": "文本可检索、可问答；缺版本对照与异体字规范化",
        "needs": "校注本元数据 + 版本对齐",
    },
    {
        "key": "labs", "label": "临床检验与随访结局",
        "formats": "CSV / Excel（LIS 导出）",
        "state": "ready", "path": "临床统计 + 机器学习 + 生存分析",
        "note": "表格类分析与建模链路完整（Table1/Cox/ROC/校准/PSM）",
        "needs": "证候积分需自行整理成列",
    },
    {
        "key": "omics", "label": "生物样本与组学（舌苔 16S / 代谢组）",
        "formats": "OTU 表 / 丰度矩阵 / mzML",
        "state": "partial", "path": "组学分析 + 多组学融合",
        "note": "通用微生物组与代谢组流程可用（α/β 多样性、LEfSe、差异、富集）",
        "needs": "中医证候标签体系 + 舌苔采样 SOP 元数据",
    },
)


def hub() -> dict[str, Any]:
    """整页数据。前端一次拿全，切换不打卡。"""
    total = sum(len(d["scenes"]) for d in DOMAINS)
    counter = {"ready": 0, "partial": 0, "plan": 0}
    for d in DOMAINS:
        for s in d["scenes"]:
            counter[s["status"]] += 1
    return {
        "ok": True,
        "domains": [
            {"key": d["key"], "label": d["label"], "sub": d["sub"],
             "scenes": list(d["scenes"])}
            for d in DOMAINS
        ],
        "data_matrix": list(DATA_MATRIX),
        "stats": {
            "domains": len(DOMAINS),
            "scenes": total,
            "ready": counter["ready"],
            "partial": counter["partial"],
            "plan": counter["plan"],
            "data_sources": len(DATA_MATRIX),
        },
        "disclaimer": (
            "「可用」= 站内已有入口且能出结果；「部分可用」= 有组件但缺数据或最后一步；"
            "「规划中」= 平台尚无该能力。所有医疗建议须人工终审。"
        ),
    }


def scene(scene_id: str) -> dict[str, Any] | None:
    for d in DOMAINS:
        for s in d["scenes"]:
            if s["id"] == scene_id:
                return {**s, "domain": d["key"], "domain_label": d["label"]}
    return None


#: 不属于八域场景、但确实是「能跑的科研工具」的条目。
#:
#: 证候测量就是典型：它不是某个域的一个场景，而是**一条完整方法学**
#: （一致性 → 潜类别 → 错分校正 → 跨中心不变性），后端有实现、前端有独立页面。
#: 拆工具时把它漏掉，等于把最硬的那件工具藏进页签。
EXTRA_TOOLS: tuple[dict[str, Any], ...] = (
    {"id": "syd-measure", "label": "证候测量（无金标）", "status": "ready",
     "status_label": STATUS_LABEL["ready"], "entry": "#/syndrome",
     "note": "多判读者一致性 → 潜类别估 Se/Sp → 错分校正 → 跨中心不变性；"
             "证候没有金标准，标签是带误差的观测",
     "needs": [],
     "domain": "clinic", "domain_label": "诊疗",
     "order": 90},          # 排在域内场景之后，不抢「辨证论治」的位置
    {"id": "heritage-terms", "label": "中医术语库", "status": "ready",
     "status_label": STATUS_LABEL["ready"], "entry": "#/heritage",
     "note": "中医传承辅助平台解密库：证候 656 / 治法 848 / 穴位 362 / 西医病名 735，"
             "含 8,523 条化合物（中英名+分子式+CAS）与「某味药含哪些成分」反查；"
             "另可校验规则表证候名与权威词表的一致性",
     "needs": [],
     "domain": "herb", "domain_label": "中草药",
     "order": 91},
)


def tools() -> dict[str, Any]:
    """把八域 37 个场景摊平成**一条条可启动的科研工具**。

    为什么要另出一个接口，而不是让前端直接读 ``hub()``：两者回答的问题不同。

    * ``hub()`` 是地图：「这个方向平台能不能做」——按域分组、四类状态、数据矩阵；
    * ``tools()`` 是入口：「我现在该点哪个」——按能不能点进去分组。

    混在一页的后果是两头都做不好：地图被工具列表冲淡，工具又被塞在某个页签的第三层。
    中医药工作台原来正是这样（5 个页签里第 1 个页签的第 3 层才是具体入口）。

    分组**只看有没有 entry，不看 status**：

    * ``runnable``  有入口 → 点了能到具体页面
    * ``pending``   没有入口 → 列出缺什么，绝不拿一段说明冒充工具

    ``status`` 与 ``entry`` 不一致是允许的（``partial`` 也可以有入口，表示「能跑但要人补一步」），
    但**有 entry 就必须真能打开**——这条由 ``tests/test_tcm_platform.py`` 读前端路由表核验。
    """
    runnable: list[dict[str, Any]] = []
    pending: list[dict[str, Any]] = []
    for d in DOMAINS:
        for i, s in enumerate(d["scenes"]):
            item = {
                **s,
                "domain": d["key"],
                "domain_label": d["label"],
                # 域内顺序保留：原作者按「先做药、后做人」排的，摊平后不该打乱
                "order": i,
            }
            (runnable if s.get("entry") else pending).append(item)
    runnable.extend(dict(x) for x in EXTRA_TOOLS)
    return {
        "ok": True,
        "runnable": runnable,
        "pending": pending,
        "groups": [
            {"key": d["key"], "label": d["label"], "sub": d["sub"],
             "tools": [t for t in runnable if t["domain"] == d["key"]]}
            for d in DOMAINS
        ],
        "counts": {
            "total": len(runnable) + len(pending),
            "runnable": len(runnable),
            "pending": len(pending),
        },
        "note": ("工具按「点得进去」分组：有入口的排前面，没有入口的单列并写明缺什么。"
                 "「部分可用」的工具能打开，但结论需人工补一步或人工终审。"),
    }
