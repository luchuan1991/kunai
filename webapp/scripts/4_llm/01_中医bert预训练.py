"""中医领域大模型能力演示 — 接入平台核心库 medllm。

medllm 核心功能零重依赖（仅 numpy）。本脚本演示：
SkillLoader（SKILL.md 解析）、PromptBank（中医辨证 CoT）、semantic_entropy（不确定性量化）。

完整的中医 BERT 预训练 / 微调走 medllm.finetune（LoRA 封装，需 transformers 可选依赖）。
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _paths  # noqa: F401  加入平台核心库路径

from medllm.skill_loader import SkillLoader
from medllm.prompts import PromptBank
from medllm.semantic_entropy import semantic_entropy

# 1. SKILL.md 解析（中医辨证技能）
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

# 2. 中医辨证 CoT 提示词
pb = PromptBank()
print("\n【中医辨证 CoT】")
print("  " + pb.tcm_syndrome_cot("月经后期，腰酸，舌淡胖，脉沉细").split("\n")[1])

# 3. 语义熵（大模型不确定性量化）
consistent = ["肾阳虚", "肾阳虚证", "肾阳亏虚"]
divergent = ["肾阳虚", "肝郁气滞", "痰湿内蕴"]
print("\n【语义熵】")
print(f"  一致答案群: {semantic_entropy(consistent):.3f}（低=确定）")
print(f"  分歧答案群: {semantic_entropy(divergent):.3f}（高=不确定）")
