"""中医药八域 · 统一模型调用注册表。

为什么要有这一层
----------------
``tcm_hub`` 回答的是「这个场景能不能用」，本模块回答的是「**用哪个模型、以什么契约调**」。

没有这一层会出现两个问题：
1. 同一个能力在三个页面各写一遍调用逻辑，改一处漏两处；
2. 用户不知道背后是规则、是传统机器学习、还是大模型——于是把「ADMET 规则门控」
   误当成「生成式大模型」，把期望值抬到做不到的位置。

因此每个槽位必须显式声明 ``kind``（规则 / 传统 ML / 深度 / 大模型 / 检索），
并给出 ``impl``（站内真实实现）或 ``needs``（缺什么）。**没有实现的槽位一律 plan，
不允许出现「模型名写得很漂亮但背后是空的」条目。**

现状基线（2026-11）
------------------
- 真实可用：分子对接（Vina）、ADMET 描述符与规则、疾病-靶点证据分层、医案检索、
  方剂库检索、通用组学流程、临床统计与预测建模、对话（可接本地 Qwen2.5 / 国产 API）
- **不存在**：舌象分割模型、脉象分类模型、饮片图像细粒度分类、证候标签体系、
  多语种中医药平行语料、任何中医领域微调权重

八域各自的模型槽位定义在 ``MODEL_SLOTS``。``summary()`` 给出可用/部分/规划计数，
前端据此渲染，不做二次判断。
"""
from __future__ import annotations

from typing import Any, Literal

Status = Literal["ready", "partial", "plan"]
Kind = Literal["rule", "classical-ml", "deep", "llm", "retrieval"]

KIND_LABEL: dict[str, str] = {
    "rule": "规则/阈值",
    "classical-ml": "传统机器学习",
    "deep": "深度学习",
    "llm": "大模型",
    "retrieval": "检索/知识库",
}

STATUS_LABEL: dict[str, str] = {
    "ready": "可调",
    "partial": "半可调",
    "plan": "未实现",
}


def _slot(sid: str, domain: str, name: str, kind: Kind, status: Status, *,
          task: str = "", modality: str = "", impl: str = "",
          entry: str = "", base: str = "", output: str = "",
          needs: tuple[str, ...] = (), note: str = "") -> dict[str, Any]:
    """定义一个模型槽位。``impl`` 为空即表示站内没有真实实现。"""
    return {
        "id": sid,
        "domain": domain,
        "name": name,
        "kind": kind,
        "kind_label": KIND_LABEL[kind],
        "status": status,
        "status_label": STATUS_LABEL[status],
        "task": task,
        "modality": modality,
        "impl": impl,
        "entry": entry,
        "base": base,
        "output": output,
        "needs": list(needs),
        "note": note,
        "callable": bool(status == "ready" and impl),
    }


#: 八域模型槽位。id 前缀与 ``tcm_hub.DOMAINS`` 的 key 一一对应，便于前端联动。
MODEL_SLOTS: tuple[dict[str, Any], ...] = (
    # ------------------------------------------------------------------ 一、药物研发
    _slot("drug.target", "drug", "疾病-靶点证据分层", "retrieval", "ready",
          task="靶点优先级排序", modality="文本 + 知识库",
          impl="packages/meddrug.disease_target", entry="#/disease-target",
          base="证据分层规则 + 可药性注释",
          output="靶点清单（含证据等级、可药性、虚拟敲除影响）",
          note="不是预测新靶点，而是把已有证据按可信度排序"),
    _slot("drug.screen", "drug", "活性成分虚拟筛选", "rule", "ready",
          task="多参数门控", modality="化合物属性表",
          impl="webapp/app/absorbed.py", entry="#/absorbed",
          base="OB ≥30% / DL ≥0.18 / Caco-2 规则 + TCMSP 8.4 万条",
          output="候选成分清单（含各参数与通过项）",
          note="规则门控，不是打分模型；阈值可调但需说明依据"),
    _slot("drug.dock", "drug", "分子对接", "rule", "ready",
          task="结合能估算", modality="蛋白结构 + 小分子",
          impl="packages/meddrug + bin/vina", entry="#/docking",
          base="AutoDock Vina 打分函数",
          output="对接构象、结合能、相互作用残基",
          note="打分函数不等于亲和力；跨靶点绝对值不可比"),
    _slot("drug.admet", "drug", "ADMET 成药性", "classical-ml", "ready",
          task="属性回归 + 毒性端点分类", modality="分子描述符",
          impl="packages/meddrug.admet + RDKit 描述符", entry="#/admet",
          base="描述符 + 已发表端点模型；口服利用度走规则",
          output="理化性质、毒性端点概率、类药性判定",
          note="端点模型来自公开数据集，域外化合物外推需谨慎"),
    _slot("drug.generate", "drug", "从头分子生成", "deep", "plan",
          task="de novo 生成", modality="分子图/序列",
          output="新骨架候选",
          needs=("生成模型权重", "合成可及性评估器", "生成物去重与新颖性过滤"),
          note="当前只有骨架借用与片段替换，没有生成式模型"),
    _slot("drug.formula", "drug", "方剂配伍优化", "rule", "partial",
          task="君臣佐使 + 剂量区间", modality="方剂-药味-剂量表",
          impl="webapp/app/formula_roles.py", entry="#/formula",
          base="传统配伍规则库 + 十八反十九畏禁忌",
          output="配伍合理性提示、剂量区间参考",
          needs=("拆方/析因实验数据", "配伍-效应量关系"),
          note="规则能查禁忌，不能推断最优配比——那需要实验设计"),
    _slot("drug.quality", "drug", "质量控制与工艺优化", "classical-ml", "plan",
          task="指纹图谱相似度 + 工艺参数寻优", modality="HPLC/MS 图谱 + 工艺参数",
          output="批次一致性评分、工艺窗口建议",
          needs=("药材指纹图谱库", "提取工艺参数-得率数据", "批次质检记录"),
          note="缺数据是硬约束；没有图谱库之前任何模型都是空谈"),

    # ------------------------------------------------------------------ 二、中草药
    _slot("herb.identify", "herb", "草药/饮片图像识别", "deep", "plan",
          task="细粒度分类", modality="饮片与原植物图像",
          output="品种名 + 置信度 + 易混淆项",
          needs=("饮片图像数据集（含混淆品）", "产地标注", "拍摄标准化 SOP"),
          note="药材细粒度识别对混淆品极敏感，没有混淆品样本不能上线"),
    _slot("herb.property", "herb", "性味归经", "retrieval", "partial",
          task="属性检索", modality="药典文本",
          impl="packages/medtcm + 药典条目库", entry="#/formula-db",
          base="499 味药材属性表",
          output="性味、归经、毒性、用法用量",
          needs=("药典条目结构化（归经可推理）",),
          note="能查不能推理：归经目前是字符串，不是可运算的图谱边"),
    _slot("herb.efficacy", "herb", "功效主治", "retrieval", "partial",
          task="功效-方剂关联检索", modality="文本",
          impl="packages/medtcm", entry="#/consilia",
          output="功效描述、对应方剂与医案",
          needs=("功效→靶点→通路 的桥接表",),
          note="缺桥接表，功效无法与机制层对齐"),
    _slot("herb.origin", "herb", "产地与炮制", "classical-ml", "plan",
          task="产地溯源 + 炮制前后成分变化", modality="成分谱 + 产地元数据",
          output="产地判别、炮制减毒增效评估",
          needs=("道地药材产地库", "炮制前后成分对比数据"),
          note="炮制是中医药特有环节，通用组学流程不覆盖其工艺语义"),
    _slot("herb.qc", "herb", "质量评价", "classical-ml", "plan",
          task="多指标一致性评价", modality="指纹图谱",
          output="批次质量评分",
          needs=("同 drug.quality：共用一套指纹图谱需求",),
          note="与药物研发域的质量控制是同一件事，不要重复立项"),

    # ------------------------------------------------------------------ 三、诊疗
    _slot("clinic.syndrome", "clinic", "辨证论治", "llm", "partial",
          task="证候归纳 + 治法建议", modality="四诊文本",
          impl="本地 Qwen2.5 / 国产 API（webapp/app/api/chat.py）", entry="#/assistant",
          base="通用基座，未做中医领域微调",
          output="证候候选、治法方向、方剂建议（均需人工终审）",
          needs=("证候标签体系", "专家标注医案（千级起）", "证候标准术语表"),
          note="能对话不等于能辨证：无标签体系时输出不可复现、不可评价"),
    _slot("clinic.formula", "clinic", "方证对应", "retrieval", "ready",
          task="医案-方剂-证候检索", modality="结构化医案",
          impl="webapp/app/api/cases.py + consilia", entry="#/consilia",
          output="经典方与经验方、出处、同类医案",
          note="检索质量取决于医案结构化抽取的准确率，需抽检"),
    _slot("clinic.empirical", "clinic", "偏方验方", "retrieval", "partial",
          task="验方检索", modality="文本",
          impl="方剂库", entry="#/formula-db",
          output="方名、组成、主治、来源",
          needs=("来源可靠性分级（古籍/期刊/民间）",),
          note="缺分级会把民间偏方与经典方等权呈现，这是安全风险"),
    _slot("clinic.acupuncture", "clinic", "针灸取穴", "rule", "plan",
          task="配穴规则推理", modality="经络腧穴图谱",
          output="主穴/配穴、手法、疗程建议",
          needs=("腧穴定位数据", "配穴规则库", "经络图谱"),
          note="配穴高度依赖流派，规则库需标注出处与适用证"),
    _slot("clinic.outcome", "clinic", "疗效评估", "classical-ml", "partial",
          task="证候积分变化建模", modality="量表 + 随访",
          impl="临床统计 / 生存分析", entry="#/stats",
          base="Cox / 混合效应 / ROC 校准",
          output="疗效判定、影响因素",
          needs=("中医证候疗效评价量表",),
          note="统计方法齐备，缺的是中医自己的结局指标"),

    # ------------------------------------------------------------------ 四、特色诊断
    _slot("diagnosis.tongue", "diagnosis", "舌诊", "deep", "plan",
          task="舌质/苔色/苔厚分割与分类", modality="门诊舌面照片",
          output="舌象要素结构化（舌色、苔色、苔质、润燥、裂纹）",
          needs=("标注舌象图（要素级）", "光照与白平衡标准化 SOP",
                "与证候配对的标注"),
          note="能存图能问答，没有分割模型——这是八域里缺口最硬的一块"),
    _slot("diagnosis.face", "diagnosis", "面诊", "deep", "plan",
          task="面色/光泽分区判读", modality="面部照片",
          output="面色、光泽、局部特征",
          needs=("面象标注数据", "光照标准化方案", "肤色校正基线"),
          note="面诊受光照与设备影响远大于舌诊，标准化优先于建模"),
    _slot("diagnosis.pulse", "diagnosis", "脉诊", "deep", "plan",
          task="脉象波形分类", modality="脉象时序波形",
          output="脉位/脉数/脉形/脉势要素",
          needs=("波形采集设备对接（太一 SDK）", "医师判读配对标注",
                "波形质控规则（伪差剔除）"),
          note="只有格式约定；没有配对标注时任何分类器都不可验证"),
    _slot("diagnosis.four", "diagnosis", "四诊合参", "deep", "plan",
          task="多模态融合判读", modality="舌 + 面 + 脉 + 问诊",
          output="证候概率分布",
          needs=("至少两个模态的标注数据成型",),
          note="单模态都未成型，合参不做承诺——先做单模态再谈融合"),
    _slot("diagnosis.integrated", "diagnosis", "中西互参判读", "classical-ml", "partial",
          task="影像-机制关联 + 检验指标联合建模", modality="影像 + 检验",
          impl="影像组学 + 机制关联", entry="#/rad-mech",
          output="影像特征与机制通路的关联、检验指标风险贡献",
          needs=("证候-检验配对队列",),
          note="以中医为主、西医为辅的前提是证候有客观标签，当前缺"),

    # ------------------------------------------------------------------ 五、名医数字人
    _slot("master.mine", "master", "医案挖掘", "retrieval", "ready",
          task="结构化抽取 + 聚合", modality="医案文本",
          impl="webapp/app/api/cases.py", entry="#/cases",
          output="按病种/方剂/证候聚合的经验条目",
          note="抽取结果必须人工终审；剂量单位需统一后再聚合"),
    _slot("master.teach", "master", "跟诊带教", "llm", "partial",
          task="跟诊记录转问答与要点", modality="文档 + 对话",
          impl="对话 + 文档解析", entry="#/assistant",
          base="通用基座",
          output="问答对、要点提纲",
          needs=("讲稿/音视频转写", "师徒对话语料", "引用溯源"),
          note="文档能解析；音视频转写未接，讲稿仍是孤岛"),
    _slot("master.qa", "master", "经验问答", "llm", "partial",
          task="名医经验问答", modality="文本",
          impl="对话（可接本地/API 大模型）", entry="#/assistant",
          base="通用基座，无个人语料微调",
          output="带出处的经验回答",
          needs=("授权语料", "领域微调", "引用溯源强制"),
          note="没有微调与溯源时，输出会混入模型自身的通用医学知识"),
    _slot("master.avatar", "master", "数字人形象与语音", "deep", "plan",
          task="形象驱动 + 语音合成", modality="音视频",
          output="可交互数字人",
          needs=("名医形象授权", "语音克隆授权", "唇形驱动模型"),
          note="伦理与授权前置，技术上可行但法律风险高，需单独评估"),

    # ------------------------------------------------------------------ 六、医院管理
    _slot("hospital.operation", "hospital", "运营分析", "classical-ml", "plan",
          task="科室/病种运营指标建模", modality="HIS/HRP 导出",
          output="运营看板、异常预警",
          needs=("HIS 导出接口", "科室成本核算口径"),
          note="平台不碰院内部署的运营数据，需院方导出后本地分析"),
    _slot("hospital.disease", "hospital", "病种管理", "classical-ml", "partial",
          task="病种队列建模 + 分组", modality="病案首页",
          impl="临床统计 / 机器学习", entry="#/stats",
          output="病种分布、风险分层、住院日影响因素",
          needs=("DRG/DIP 分组表", "医保口径版本"),
          note="统计能做；DRG/DIP 分组规则随地区与年度变化，需按版本维护"),
    _slot("hospital.qc", "hospital", "中医病历质控", "rule", "plan",
          task="规则校验", modality="电子病历文本",
          output="质控问题清单（四诊完整性、辨证一致性）",
          needs=("中医病历质控规则库", "抽查标注"),
          note="规则型质控比模型更可解释，优先做规则"),
    _slot("hospital.insurance", "hospital", "医保管理", "rule", "plan",
          task="政策规则校验", modality="结算清单",
          output="合规提示",
          needs=("地区医保规则（按版本维护）",),
          note="政策变化快，按地区维护成本高，暂不做"),

    # ------------------------------------------------------------------ 七、健康管理
    _slot("health.constitution", "health", "体质辨识", "rule", "partial",
          task="九种体质量表计分", modality="问卷",
          impl="量表计分 + 对话", entry="#/qa",
          base="中医体质分类与判定标准（ZYYXH/T157-2009）",
          output="体质类型与转化分",
          needs=("体质-干预效果随访队列",),
          note="量表计分是确定性的；缺的是干预有没有效的证据"),
    _slot("health.preventive", "health", "治未病", "llm", "partial",
          task="调养建议生成", modality="体质 + 生活方式",
          impl="对话", entry="#/assistant",
          base="通用基座",
          output="饮食起居、情志、运动建议",
          needs=("干预方案证据库", "建议分级（强/弱推荐）"),
          note="无证据分级的建议等于养生鸡汤，需标注依据强度"),
    _slot("health.chronic", "health", "慢病管理", "classical-ml", "partial",
          task="风险预测 + 随访分析", modality="随访表",
          impl="Cox / 机器学习", entry="#/stats",
          output="事件风险、控制达标率",
          needs=("结构化随访数据", "中医干预标记"),
          note="通用慢病模型可用；区分中医干预效应需设计对照"),
    _slot("health.consult", "health", "健康咨询", "llm", "ready",
          task="对话式咨询", modality="文本",
          impl="webapp/app/api/chat.py", entry="#/assistant",
          base="本地 Qwen2.5 / 国产 API",
          output="咨询答复（必须人工终审，不做诊断）",
          note="可用的边界很明确：科普与咨询，不给诊断结论"),

    # ------------------------------------------------------------------ 八、国际传播
    _slot("global.multi", "global", "多语种问答", "llm", "partial",
          task="多语种生成", modality="文本",
          impl="对话（通用模型自带多语能力）", entry="#/assistant",
          base="通用基座",
          output="多语种答复",
          needs=("WHO 中医药术语国际标准对照", "多语种平行语料"),
          note="通用模型的译法不统一，同一术语在不同段落可能译成两个词"),
    _slot("global.glossary", "global", "术语对照", "retrieval", "plan",
          task="术语检索与对齐", modality="术语表",
          output="中-英-日-韩术语对照、同义词映射",
          needs=("术语库授权", "WHO ICTM 对照表"),
          note="没有权威对照表时，术语翻译不可用于对外发布"),
    _slot("global.classics", "global", "古籍译介", "llm", "partial",
          task="翻译 + 注释", modality="古籍文本",
          impl="对话", entry="#/assistant",
          base="通用基座",
          output="译文 + 注释（需专家审）",
          needs=("校注本对照", "专家终审流程"),
          note="能译能注，不做自动定稿；古籍歧义必须留人工环节"),
    _slot("global.compliance", "global", "海外合规", "rule", "plan",
          task="国别规则校验", modality="规则库",
          output="目标国合规提示（诊疗资质、药材禁限用）",
          needs=("国别合规清单（按国家维护）",),
          note="各国监管差异大，需按国别单独维护，不能一套规则全球用"),
)


def _by_domain(domain: str) -> list[dict[str, Any]]:
    return [s for s in MODEL_SLOTS if s["domain"] == domain]


def slots(domain: str | None = None) -> list[dict[str, Any]]:
    """按域取模型槽位；``domain`` 为空返回全部。"""
    return list(MODEL_SLOTS) if domain is None else _by_domain(domain)


def slot(slot_id: str) -> dict[str, Any] | None:
    for s in MODEL_SLOTS:
        if s["id"] == slot_id:
            return s
    return None


def summary() -> dict[str, Any]:
    """八域模型槽位统计。**只统计真实状态，不做加权美化。**"""
    counter = {"ready": 0, "partial": 0, "plan": 0}
    kind_counter: dict[str, int] = {}
    for s in MODEL_SLOTS:
        counter[s["status"]] += 1
        kind_counter[s["kind"]] = kind_counter.get(s["kind"], 0) + 1

    per_domain = []
    for dkey in dict.fromkeys(s["domain"] for s in MODEL_SLOTS):
        items = _by_domain(dkey)
        per_domain.append({
            "domain": dkey,
            "slots": len(items),
            "ready": sum(1 for i in items if i["status"] == "ready"),
            "partial": sum(1 for i in items if i["status"] == "partial"),
            "plan": sum(1 for i in items if i["status"] == "plan"),
        })

    total = len(MODEL_SLOTS)
    return {
        "total": total,
        "ready": counter["ready"],
        "partial": counter["partial"],
        "plan": counter["plan"],
        "ready_ratio": round(counter["ready"] / total, 3) if total else 0.0,
        "by_kind": kind_counter,
        "by_kind_label": {KIND_LABEL[k]: v for k, v in kind_counter.items()},
        "by_domain": per_domain,
        "kinds": [{"key": k, "label": v} for k, v in KIND_LABEL.items()],
        "disclaimer": (
            "只有「可调」且 ``impl`` 非空的槽位才真正可调用。"
            "「未实现」槽位列出的是缺什么数据与组件——不是待办清单里的承诺。"
        ),
    }
