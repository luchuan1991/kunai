"""智能体（agent）：工具调用循环、技能加载、离线规划、研究域状态机与自进化记忆。

| 需求 | 入口 |
|------|------|
| 执行一次任务 | :func:`run_agent` |
| 离线给建议 | :func:`plan` |
| 按研究阶段跑（论文→复现→方案→验证） | :func:`run_regime` / :func:`check_advance` |
| 查看/检索技能 | :func:`list_skills` / :func:`get_skill` / :func:`suggest_skills` |
| 自定义工具 | :class:`ToolRegistry` / :func:`builtin_registry` |
| 记忆复用与沉淀 | :func:`recall` / :func:`log_run` / :func:`extract_from_trace` |

安全：只调白名单工具、步数上限、问题先过 PHI 检查；不执行任意代码或 shell。
"""
from __future__ import annotations

from . import regimes
from .loop import AgentState, plan, run_agent
from .memory import (
    MemoryRecord,
    MemoryStore,
    extract_from_trace,
    log_run,
    recall,
)
from .regimes import (
    REGIMES,
    REGIME_ORDER,
    Regime,
    check_advance,
    get_regime,
    read_artifact,
    record_handoff,
    write_artifact,
)
from .skills import get_skill, list_skills, skills_root, suggest_skills
from .tools import Tool, ToolRegistry, builtin_registry, tool_signature

__all__ = [
    "run_agent", "plan", "AgentState", "run_regime",
    "Tool", "ToolRegistry", "builtin_registry", "tool_signature",
    "list_skills", "get_skill", "suggest_skills", "skills_root",
    "Regime", "REGIMES", "REGIME_ORDER", "get_regime", "check_advance",
    "write_artifact", "read_artifact", "record_handoff",
    "MemoryRecord", "MemoryStore", "recall", "log_run", "extract_from_trace",
    "regimes",
]


def run_regime(
    regime: str,
    question: str,
    client=None,
    max_steps: int = 8,
    run=None,
    dry_run: bool = False,
):
    """按研究流程某一格跑一次会话，并在收敛后自动写交接文档。

    给上层（CLI / 前端 / 批处理）用的薄封装：调用方不必自己拼 ``run_agent``
    的参数，也不必记得写 handoff——``run_agent`` 只负责跑，不负责流程落盘。
    门禁未通过时**照样写交接**，但文档里写明卡在哪条守卫，避免"卡住却没人知道"。
    """
    res = run_agent(question, client=client, max_steps=max_steps, run=run,
                    dry_run=dry_run, regime=regime)
    try:
        record_handoff(res.run, regime, note=f"问句：{question[:200]}")
    except Exception as exc:  # 交接写失败不该吞掉本次会话结果
        res.warn(f"交接文档写入失败：{type(exc).__name__}: {exc}")
    return res
