"""舌象 → 中医辨证报告生成 — 接入平台核心库 medllm。

用 SimpleRAG（舌象/证候知识库检索）+ PromptBank（中医辨证 CoT）演示
「舌象描述 → 检索相似证候知识 → 生成辨证报告」的链路。
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _paths  # noqa: F401  加入平台核心库路径

from medllm.rag import SimpleRAG
from medllm.prompts import PromptBank

# 1. 中医舌象证候知识库（简化）
docs = [
    "舌淡胖有齿痕，苔白滑：脾肾阳虚，水湿内停",
    "舌红少苔：阴虚火旺，津液亏耗",
    "舌紫暗有瘀斑：气滞血瘀，脉络瘀阻",
    "舌红苔黄腻：湿热内蕴，湿热下注",
    "舌淡白：气血两虚，气血不足",
]
rag = SimpleRAG(docs)

# 2. 根据舌象描述检索最相似的证候知识
tongue_desc = "舌淡胖，边有齿痕，苔白滑"
print("【舌象知识检索】")
for doc, sim in rag.search(tongue_desc, top_k=2):
    print(f"  [{sim:.2f}] {doc}")

# 3. 生成辨证报告提示词
pb = PromptBank()
report_prompt = pb.tcm_syndrome_cot(tongue_desc)
print("\n【辨证报告生成提示词（节选）】")
print("  " + report_prompt.split("\n")[1])
