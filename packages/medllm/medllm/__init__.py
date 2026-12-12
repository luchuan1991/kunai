"""medllm — 大语言模型模块。

SKILL.md 加载、RAG 检索增强、科研提示词、语义熵、LoRA 微调封装。
核心功能零重依赖（仅 numpy），finetune 为可选重依赖。
"""

from medllm.skill_loader import SkillLoader
from medllm.rag import SimpleRAG
from medllm.prompts import PromptBank
from medllm.semantic_entropy import semantic_entropy

__all__ = ["SkillLoader", "SimpleRAG", "PromptBank", "semantic_entropy"]
__version__ = "0.1.0"
