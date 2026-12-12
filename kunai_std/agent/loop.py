"""智能体主循环：规划 → 调工具 → 看结果 → 收敛（ReAct 的极简版）。

为什么用"JSON 协议"而不是 function calling
--------------------------------------
医院内网上的 7B–14B 模型多数不支持 OpenAI 的 tool calling。让它每步只输出
``{"action": ..., "args": ...}`` 或 ``{"final": ...}``，解析稳定、可控、可审计，
换模型不用改代码。

三条护栏
--------
1. **步数上限**：默认 6 步，防止死循环烧算力。
2. **工具白名单**：只能调注册表里的函数，不接受代码或命令。
3. **隐私前置**：进入循环前对问题做 PHI 检查，命中则脱敏后再发。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

import pandas as pd

from ..core.config import RunContext
from ..core.result import Result
from ..llm.client import LLMClient, LLMError
from ..llm.guard import check_outbound, redact
from ..llm.prompts import render
from .tools import ToolRegistry, builtin_registry


@dataclass
class AgentState:
    question: str
    steps: list[dict] = field(default_factory=list)
    answer: str = ""
    finished: bool = False


def _extract_json(text: str) -> dict | None:
    """从模型输出里抓第一个平衡的 JSON 对象（容忍前后废话）。"""
    if not text:
        return None
    start = text.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start:i + 1])
                    except json.JSONDecodeError:
                        break
        start = text.find("{", start + 1)
    return None


def run_agent(
    question: str,
    client: LLMClient | None = None,
    max_steps: int = 6,
    run: RunContext | None = None,
    registry: ToolRegistry | None = None,
    dry_run: bool = False,
    regime: str | None = None,
    memory_topk: int = 3,
) -> Result:
    """执行一次智能体会话。

    ``dry_run=True`` 时不调用大模型，只返回"可用工具 + 建议流程"，
    用于离线验证、给医生展示能力边界。

    ``regime`` 指定研究流程某一格（见 ``regimes.REGIMES``）：
      * 只暴露该格声明的工具（Planning 阶段的工具选择落到代码里，不靠模型自觉）；
      * 开工前按该格声明的记忆类型检索历史经验，注入上下文（MR 的复用侧）；
      * 成功的调用写回记忆（MR 的积累侧），失败不写，避免脏库。
    ``regime=None`` 时行为与旧版完全一致（全量工具、不碰记忆），保证向后兼容。
    """
    from . import regimes as rg

    reg_obj = rg.REGIMES.get(regime) if regime else None
    reg = registry or builtin_registry()

    # regime 白名单：不是"删工具"，而是"只把这一格该用的塞给模型"
    if reg_obj is not None:
        allowed = set(reg_obj.active_tools(reg))
        declared = set(reg_obj.tools)
        missing = sorted(declared - set(reg.tools))
        reg = _subset(reg, allowed)
        if not reg.tools:
            raise ValueError(f"regime {regime} 声明的工具都不在注册表里，检查拼写")

    res = Result.create("智能体会话", run, question=question, tools=len(reg.tools),
                        regime=regime or "free")
    if reg_obj is not None and missing:
        res.warn(f"以下工具在 regime 里声明但未实现，已忽略：{missing}")

    verdict = check_outbound(question)
    if verdict["phi_types"]:
        question = redact(question)
        res.warn(f"问题含直接标识符（{verdict['phi_types']}），已脱敏后再处理")

    mem_hits: list[dict] = []
    if reg_obj is not None:
        mem_hits = _recall_for(reg_obj, question, memory_topk)
        if mem_hits:
            res.add_table("memory", pd.DataFrame([
                {"类型": h["kind"], "目标": h["goal"][:60], "检索分": h["rank_score"],
                 "胜率": f"{h['tries']}/{h['uses']}"} for h in mem_hits]))

    # 离线模式：只给能力清单与建议
    if dry_run or client is None:
        if client is None:
            try:
                client = LLMClient.from_env()
            except LLMError:
                client = None
        if dry_run or client is None:
            res.add_table("tools", pd.DataFrame([
                {"工具": t.name, "说明": t.desc} for t in reg.tools.values()
            ]))
            res.add_text(
                "离线模式：未调用大模型。可用工具如上；配置 KUNAI_LLM_BASE_URL 后可自动规划执行。"
            )
            res.add_metric("mode", "offline")
            res.save()
            return res

    system, _ = render("agent_system")
    if reg_obj is not None:
        system += (f"\n\n当前阶段：{reg_obj.key} {reg_obj.name}。{reg_obj.purpose}"
                   f"\n本阶段只允许以下工具，不要调用其他工具；信息不够就输出 final 说明缺什么。")
    if mem_hits:
        system += "\n\n历史经验（可直接复用；不确定是否适用就先验证）：\n" + "\n".join(
            f"- [{h['kind']}] {h['goal']}：{h['content'][:180]}" for h in mem_hits)
    system += f"\n\n可用工具：\n{reg.schemas()}"
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": question},
    ]

    state = AgentState(question=question)
    for step in range(1, max_steps + 1):
        raw = client.chat(messages, temperature=0.0, max_tokens=800)
        parsed = _extract_json(raw)

        if parsed is None:
            state.steps.append({"step": step, "type": "invalid", "content": raw[:200]})
            messages.append({"role": "assistant", "content": raw})
            messages.append({"role": "user", "content": "请只输出 JSON：{\"action\":...,\"args\":{...}} 或 {\"final\":...}"})
            continue

        if "final" in parsed:
            state.answer = str(parsed["final"])
            state.steps.append({"step": step, "type": "final", "content": state.answer[:200]})
            state.finished = True
            break

        action = str(parsed.get("action", "")).strip()
        args = parsed.get("args") or {}
        if not isinstance(args, dict):
            args = {}
        obs = reg.call(action, args)
        state.steps.append({
            "step": step, "type": "tool", "tool": action,
            "args": json.dumps(args, ensure_ascii=False)[:160],
            "ok": obs.get("ok"), "summary": str(obs.get("summary", obs.get("error", "")))[:200],
        })
        messages.append({"role": "assistant", "content": raw})
        messages.append({"role": "user", "content": "观察结果：" + json.dumps(obs, ensure_ascii=False)[:1200]})

        # 工具失败时按 MR 检索一次历史坑位，喂回去让它自己纠错（等价 IE 的一次交互）
        if reg_obj is not None and not obs.get("ok") and memory_topk:
            tips = _recall_for(reg_obj, f"{action} {obs.get('error', '')}", 2, kinds=["tool"])
            if tips:
                messages.append({"role": "user", "content": "这个工具以前踩过的坑："
                                 + "；".join(t["content"][:140] for t in tips)})

    if not state.finished:
        state.answer = "（达到步数上限，未得到最终答复）以下是已执行的步骤，可供人工判断。"
        res.warn(f"超过 {max_steps} 步仍未收敛，建议把问题拆小或补充数据")

    # 记忆沉淀：只在整段收敛且无失败调用时写，避免把半截流程当经验
    if reg_obj is not None and state.finished:
        wrote = _consolidate(reg_obj, state.steps, state.answer)
        if wrote:
            res.add_metric("memory_written", wrote)

    res.add_table("trace", pd.DataFrame(state.steps))
    res.add_metric("steps", len(state.steps))
    res.add_metric("answer_chars", len(state.answer))
    res.add_text(state.answer)
    res.save()
    return res


# ---------------------------------------------------------------------------
# regime 支撑：工具子集、记忆检索、记忆沉淀
# ---------------------------------------------------------------------------

def _subset(reg: ToolRegistry, names: set[str]) -> ToolRegistry:
    """复制一份只含白名单工具的注册表，trace 各自独立。"""
    sub = ToolRegistry()
    for n in names:
        if n in reg.tools:
            sub.add(reg.tools[n])
    return sub


def _recall_for(regime, query: str, top_k: int, kinds: list[str] | None = None) -> list[dict]:
    """按 regime 声明的记忆类型检索；任何异常都降级为"没有经验"，不阻断主流程。"""
    try:
        from .memory import default_store

        store = default_store()
        kinds = kinds or regime.mem_kinds or ["planning"]
        hits: list[dict] = []
        for k in kinds:
            hits += store.search(k, query, top_k=top_k)
        hits.sort(key=lambda h: -h["rank_score"])
        return hits[:top_k]
    except Exception:
        return []


def _consolidate(regime, steps: list[dict], answer: str) -> int:
    """把一次成功的会话写成 planning + tool 记忆，返回写入条数。

    coding 记忆不在这里写：会话里没有独立代码块，硬编会把"工具名"当代码存，
    反而污染检索。coding 记忆由 ``memory.log_run`` 从正式轨迹表抽取。
    """
    tool_steps = [s for s in steps if s.get("type") == "tool"]
    if not tool_steps or any(not s.get("ok") for s in tool_steps):
        return 0
    try:
        from .memory import MemoryRecord, _deinstanceate, default_store

        store = default_store()
        seq = " → ".join(f"{s['tool']}({s.get('args', '')})" for s in tool_steps)
        skeleton = _deinstanceate(seq)
        n = 0
        if "planning" in (regime.mem_kinds or []):
            if store.put(MemoryRecord(
                kind="planning", key=skeleton[:120], scope="project",
                goal=f"{regime.name}成功流程（{len(tool_steps)} 步）",
                content=skeleton[:1500] + "\n结论：" + answer[:300],
                context=regime.key, evidence="session",
            ), "IMF") != "skipped":
                n += 1
        if "tool" in (regime.mem_kinds or []):
            failed = [t for t in tool_steps if not t.get("ok")]
            for t in {s["tool"] for s in tool_steps}:
                body = f"在 {regime.key} 阶段可用（{len(tool_steps)} 步流程中成功调用）"
                if failed:
                    body += f"；本会话失败：{', '.join(f['tool'] for f in failed)}"
                if store.put(MemoryRecord(
                    kind="tool", key=t, scope="project", goal=f"工具 {t} 的可用前提",
                    content=body, context=regime.key, evidence="session",
                ), "IMF") != "skipped":
                    n += 1
        return n
    except Exception:
        return 0


def plan(question: str, registry: ToolRegistry | None = None) -> dict:
    """不调模型，只用关键词给出"可能该用哪些工具"的建议（医生的离线助手）。"""
    reg = registry or builtin_registry()
    q = question.lower()
    hints = []
    if any(k in question for k in ("基线", "三线表", "表1", "描述")):
        hints.append("stats_table1")
    if any(k in question for k in ("比较", "差异", "组间")):
        hints.append("stats_compare")
    if any(k in question for k in ("生存", "KM", "Cox", "随访")):
        hints.append("stats_survival")
    if any(k in question for k in ("OR", "logistic", "危险因素", "影响因素")):
        hints.append("stats_logistic")
    if any(k in question for k in ("预测", "建模", "AUC", "模型")):
        hints.append("ml_train")
    if any(k in question for k in ("图谱", "关系", "方剂", "证候")):
        hints.append("kg_query")
    if not hints:
        hints = ["data_profile"]
    return {
        "question": question,
        "suggested_tools": [h for h in hints if h in reg.tools],
        "first_step": f"先看数据：data_profile(data=...) 或直接问清数据结构",
        "note": "这是关键词建议，实际规划由大模型完成；离线时可用于手工执行。",
    }
