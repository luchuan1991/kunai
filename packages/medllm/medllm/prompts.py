"""科研提示词模板库（PromptBank）。

对应资产库第二十二、六十三章。可复用的 LLM 提示词模板：
CoT 思维链、ToT 思维树、自一致性、审稿回复、Nature 三步润色。

用法：
    from medllm import PromptBank
    pb = PromptBank()
    prompt = pb.cot("选题", task="设计一个多模态MN预后课题")
"""


class PromptBank:
    """科研提示词模板，返回可直接喂给 LLM 的 prompt 字符串。"""

    # 思维链 CoT：让 LLM 显式逐步推理
    def cot(self, domain: str, task: str, steps: int = 5) -> str:
        return (
            f"你是一位{domain}领域的资深研究者。请完成以下任务：\n"
            f"【任务】{task}\n\n"
            f"请用思维链（Chain-of-Thought）逐步推理，共 {steps} 步：\n"
            f"第1步：界定核心科学问题\n"
            f"第2步：分析现有方法的局限\n"
            f"第3步：提出本方案的技术路线\n"
            f"第4步：设计对照/消融验证\n"
            f"第5步：凝练创新点与临床价值\n"
            f"每步都要给出具体、可核查的产出。"
        )

    # 思维树 ToT：多分支 + 回溯，适合复杂探索
    def tot(self, task: str, branches: int = 3) -> str:
        return (
            f"【任务】{task}\n\n"
            f"请用思维树（Tree-of-Thoughts）推理：\n"
            f"1. 生成 {branches} 个不同的候选思路\n"
            f"2. 对每个思路评估优劣并打分\n"
            f"3. 对最差的思路回溯，生成改进版\n"
            f"4. 最终给出最优方案 + 理由"
        )

    # 自一致性：多次采样取多数
    def self_consistency(self, question: str, samples: int = 5) -> str:
        return (
            f"请独立回答以下问题 {samples} 次（每次重新推理，不要参考前一次）：\n"
            f"【问题】{question}\n\n"
            f"每次回答格式：'回答N：<答案>'。最后给出 {samples} 次中一致性最高的答案作为结论。"
        )

    # 审稿回复四段式（点对点）
    def review_reply(self, comment: str) -> str:
        return (
            f"针对以下审稿意见，用四段式回复（感谢→修改说明→具体改动→位置标注）：\n"
            f"【审稿意见】{comment}\n\n"
            f"要求：态度诚恳、点对点、改动可定位。"
        )

    # Nature 三步 AI 润色
    def polish(self, text: str, target_journal: str = "SCI 一区") -> str:
        return (
            f"请按三步润色以下文本，目标期刊为{target_journal}：\n"
            f"第1步：机器翻译式润色（通顺、准确）\n"
            f"第2步：人工校对（学术语气、逻辑）\n"
            f"第3步：适配期刊风格（避免 AI 痕迹：无排比、无破折号、无编号堆砌）\n\n"
            f"【原文】{text}"
        )

    # 中医辨证 CoT（专家思维链：望闻问切→辨证→立法→处方）
    def tcm_syndrome_cot(self, case: str) -> str:
        return (
            f"请按中医辨证思维链分析以下病案：\n"
            f"【病案】{case}\n\n"
            f"望闻问切四诊 → 辨证分析（病位/病性）→ 立法依据 → 方药选择 → 加减思路。\n"
            f"每步给出中医理论依据。"
        )
