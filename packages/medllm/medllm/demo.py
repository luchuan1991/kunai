"""medllm 端到端演示。

跑通「SKILL.md 解析 → RAG 检索 → 提示词生成 → 语义熵」。

用法：
    python -m medllm.demo
"""

import os
import tempfile

from medllm.skill_loader import SkillLoader
from medllm.rag import SimpleRAG
from medllm.prompts import PromptBank
from medllm.semantic_entropy import semantic_entropy


def demo():
    # 1. SKILL.md 解析（造一个临时 SKILL.md）
    skill_md = """---
name: 中医辨证
version: 1.0.0
---
# 中医辨证技能

根据四诊信息进行辨证论治，输出证型与方药。

输入：四诊信息（症状/舌象/脉象）
输出：证型 + 方剂 + 加减建议
依赖：medkg
"""
    loader = SkillLoader()
    skill = loader.parse(skill_md)
    print("【SKILL.md 解析】")
    print(f"  技能名: {skill.name}")
    print(f"  描述: {skill.description}")
    print(f"  依赖: {skill.dependencies}")

    # 2. RAG 检索（词袋 + 余弦）
    docs = [
        "膜性肾病以肾小球基底膜增厚为病理特征",
        "血透患者干体重标定依赖生物电阻抗",
        "中医证候客观化是中医药现代化的关键",
        "三模态融合预测MN预后相关lncRNA",
        "语义熵用于大模型不确定性量化",
    ]
    rag = SimpleRAG(docs)
    print("\n【RAG 检索：查询『三模态 MN 预后』】")
    for doc, sim in rag.search("三模态融合预测膜性肾病预后", top_k=3):
        print(f"  [{sim:.2f}] {doc}")

    print("\n【HyDE 检索：假设回答增强】")
    for doc, sim in rag.hyde_search("MN预后预测", hypothesis="病理图像转录组病历融合预测"):
        print(f"  [{sim:.2f}] {doc}")

    # 3. 提示词模板
    pb = PromptBank()
    print("\n【提示词：CoT 选题】")
    print("  " + pb.cot("医学AI", "设计一个多模态MN预后课题").split("\n")[1])

    print("\n【提示词：中医辨证 CoT】")
    print("  " + pb.tcm_syndrome_cot("月经后期，腰酸，舌淡胖，脉沉细").split("\n")[1])

    # 4. 语义熵
    print("\n【语义熵】")
    consistent = ["肾阳虚", "肾阳虚证", "肾阳亏虚"]
    divergent = ["肾阳虚", "肝郁气滞", "痰湿内蕴"]
    print(f"  一致答案群: {semantic_entropy(consistent):.3f}（低=确定）")
    print(f"  分歧答案群: {semantic_entropy(divergent):.3f}（高=不确定）")


if __name__ == "__main__":
    demo()
