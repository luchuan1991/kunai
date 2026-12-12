"""提示词模板：把"临床问法"固化成可复用的 system + user 结构。

三条原则
--------
1. **不诱导编造**：所有模板都要求"不知道就说不知道""引用必须来自给定材料"。
2. **结构化输出**：默认要求分点、给结论、给不确定度，便于医生快速扫读。
3. **可审计**：模板有名字与版本，调用记录里存名字，方便回溯"当时用的是哪套提示"。
"""
from __future__ import annotations

VERSION = "1.0"

#: 医疗场景通用 system（所有模板共享）
MEDICAL_SYSTEM = (
    "你是一名严谨的临床研究方法学助手，服务对象是临床医生。"
    "规则：①只基于用户提供的材料与公认医学知识作答，材料未覆盖的内容明确说\"材料未提及\"；"
    "②不编造文献、指南、剂量、方剂组成；涉及用药与操作必须提示\"需主治医师确认\"；"
    "③给出结论时同时给出依据与不确定性；④使用简洁中文，先结论后解释，避免空话。"
)

TEMPLATES: dict[str, dict] = {
    "summarize_record": {
        "version": VERSION,
        "system": MEDICAL_SYSTEM,
        "user": (
            "请把下面这段病历/随访记录整理成结构化摘要，按以下小标题输出："
            "主诉与现病史、关键检查与指标、治疗经过、转归与随访、需要关注的问题。"
            "只写材料里有的内容，缺失项写\"未记录\"。\n\n材料：\n{material}"
        ),
    },
    "study_design": {
        "version": VERSION,
        "system": MEDICAL_SYSTEM,
        "user": (
            "研究问题：{question}\n可用数据：{data_desc}\n\n"
            "请给出：①研究设计类型及理由；②主要终点与次要终点；③样本量估算思路"
            "（写清公式或依据，不编具体数字除非给定参数）；④主要偏倚与控制手段；"
            "⑤统计分析计划要点。每点不超过 3 行。"
        ),
    },
    "stats_interpret": {
        "version": VERSION,
        "system": MEDICAL_SYSTEM,
        "user": (
            "下面是一次统计分析的结果（表格/文字）。请用临床医生能懂的语言解释："
            "①主要发现是什么；②效应量与临床意义（不要只重复 P 值）；"
            "③局限性；④下一步建议。\n\n结果：\n{result}"
        ),
    },
    "kg_answer": {
        "version": VERSION,
        "system": MEDICAL_SYSTEM,
        "user": (
            "以下是知识图谱中检索到的关系（每行\"头实体 - 关系 - 尾实体\"）：\n{triples}\n\n"
            "问题：{question}\n"
            "请仅依据上述关系作答，逐条标注引用了哪一行；关系不足以回答时直接说明。"
        ),
    },
    "rag_answer": {
        "version": VERSION,
        "system": MEDICAL_SYSTEM,
        "user": (
            "以下是从本地资料检索到的片段（编号即引用号）：\n{context}\n\n"
            "问题：{question}\n"
            "请作答并在句末用 [编号] 标注出处；资料不足时明确说明，不要补充外部知识。"
        ),
    },
    "agent_system": {
        "version": VERSION,
        "system": (
            MEDICAL_SYSTEM
            + "\n你现在是执行任务的智能体。每一步只输出一个 JSON 对象，格式二选一："
            "{\"action\": \"<工具名>\", \"args\": {...}} 或 {\"final\": \"<给用户的最终答复>\"}。"
            "不要输出 JSON 以外的任何文字。"
        ),
        "user": "",
    },
}


def render(name: str, **kwargs) -> tuple[str, str]:
    """渲染模板，返回 (system, user)。缺失变量会明确报错，避免静默拼错。"""
    if name not in TEMPLATES:
        raise KeyError(f"未知模板 {name}，可用：{sorted(TEMPLATES)}")
    tpl = TEMPLATES[name]
    system = tpl["system"]
    user = tpl["user"]
    if user:
        try:
            user = user.format(**kwargs)
        except KeyError as exc:
            raise KeyError(f"模板 {name} 缺少变量 {exc}") from exc
    return system, user


def list_templates() -> list[dict]:
    return [
        {"名称": k, "版本": v["version"], "有 user 模板": bool(v["user"])}
        for k, v in TEMPLATES.items()
    ]
