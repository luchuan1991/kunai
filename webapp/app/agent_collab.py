"""多角色协作：planner / coder / executor 的职责、交接与路径修订。

为什么单独成模块
----------------
``agent_runner`` 已经有“一句话 → 固定步骤 → 执行”的可靠链路，直接把它改成
多智能体循环，会把断点续跑、审计、算力结算全部打碎。这里采用**包裹式**设计：

* planner 只产出/修订 ``plan``，不执行工具；
* coder 只把每一步翻译成可执行规格（入口、参数、前置条件、预期产物），不执行；
* executor 仍走原来的 ``_dispatch``，因此产物、哈希、沙箱、算力口径完全不变；
* 每次交接都写进 ``steps.handoff_json``，可回放“谁在什么时候把什么交给了谁”。

这样旧 ``mode="loop"`` 的任务一行代码都不用改，新 ``mode="collab"`` 才走这里。
"""
from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

from . import agent_config

#: 角色定义。职责写得具体，前端与 API 直接展示，不在别处再维护一份文案。
ROLES: dict[str, dict] = {
    "planner": {
        "name": "规划者",
        "duty": "理解研究目标，检索历史成功路径，拆解步骤，确定工具与顺序，定义验收标准",
        "inputs": ["用户任务描述", "历史成功经验", "可用工具清单"],
        "outputs": ["分步计划", "每步的验收标准", "交给 coder 的交接单"],
        "must_not": ["直接执行工具", "改写用户数据", "跳过人工确认点"],
    },
    "coder": {
        "name": "编码者",
        "duty": "把计划步骤翻译成可执行规格：入口、参数、前置条件、预期产物与失败处理",
        "inputs": ["planner 的步骤", "编码阶段历史经验", "上一步执行观察"],
        "outputs": ["执行规格", "参数默认值", "交给 executor 的交接单"],
        "must_not": ["执行命令", "生成并运行任意代码", "覆盖用户显式参数"],
    },
    "executor": {
        "name": "执行者",
        "duty": "按规格调用白名单工具，记录观察、产物与失败类型，把结果交回 planner",
        "inputs": ["coder 的执行规格", "沙箱与工具白名单"],
        "outputs": ["执行结果", "产物与哈希", "交给 planner 的观察单"],
        "must_not": ["绕过沙箱", "静默失败", "把样例数据说成临床发现"],
    },
}

#: 工具 → 反馈里的口语关键词。用于把“不要论文了”翻译成“删掉 latex/compile”。
TOOL_KEYWORDS: dict[str, tuple[str, ...]] = {
    "pubmed": ("文献", "检索", "pubmed", "综述", "证据"),
    "make_dataset": ("数据", "样例", "建表", "数据集"),
    "stats": ("统计", "检验", "比较", "卡方", "t检验", "基线表", "回归", "cox", "logistic"),
    "solution": ("方案", "solution", "sol"),
    "robust": ("稳健", "bootstrap", "敏感性"),
    "figure": ("图", "画图", "可视化", "绘图", "曲线", "roc", "km"),
    "latex": ("论文", "初稿", "写作", "latex", "稿件"),
    "compile": ("编译", "pdf"),
    "bundle": ("打包", "复现包", "交付"),
}

#: 允许从历史记忆里复用的参数。路径、列名、随访时间这些任务相关参数一律不复用，
#: 否则会把上一个队列的列名套到新数据上，报“列不存在”还找不到原因。
SAFE_PARAM_KEYS = {"dpi", "method", "bootstrap", "style", "language", "n", "seed",
                   "test", "alpha", "figure_format", "palette", "width", "height"}

_EXPECTED = {
    "pubmed": ["literature.json"],
    "make_dataset": ["analysis_dataset.csv"],
    "stats": ["stats_result.json"],
    "robust": ["robust_result.json"],
    "figure": ["figure1.png", "figure1.pdf", "figure1.svg", "figure1_code.py"],
    "latex": ["main.tex", "refs.bib"],
    "compile": ["main.pdf", "compile.log"],
    "bundle": ["deliverable.zip", "README.md"],
}

_DROP = ("不要", "删掉", "删除", "去掉", "取消", "不需要", "别做", "不用")
_ADD = ("加", "补", "再做", "再画")
_ONLY = ("只做", "仅做", "只要", "只需要", "仅需")
_FIRST = ("先", "优先", "首先")


def roles() -> list[dict]:
    return [{"id": key, **value} for key, value in ROLES.items()]


def handoff(from_role: str, to_role: str, reason: str, inputs: Any,
            outputs: Any, contract: str = "") -> dict:
    """统一交接单结构；所有角色都必须用它，前端才能按同一套字段渲染。"""
    return {
        "from": from_role,
        "to": to_role,
        "reason": reason,
        "inputs": inputs,
        "outputs": outputs,
        "contract": contract,
        "at": time.strftime("%F %T"),
    }


def _spec_id(index: int) -> str:
    return f"s{index}"


def build_plan(task: dict, base_plan_fn: Callable[[str, str], list[dict]],
               memories: list[dict] | None = None) -> dict:
    """用现有规则编排打底，再补角色、验收标准与记忆引用。

    不在这里调用大模型：第一次跑通必须可预测。需要模型参与时，走
    ``revise_plan`` 的人工反馈路径，或后续单独接 planner LLM，不影响这条基线。
    """
    specs = base_plan_fn(task.get("prompt") or "", "loop")
    steps = []
    for i, raw in enumerate(specs):
        spec = dict(raw)
        spec["id"] = _spec_id(i)
        spec["role"] = "executor"
        spec["status"] = "pending"
        spec["params"] = dict(spec.get("params") or {})
        spec["acceptance"] = _acceptance(spec)
        spec["memory_refs"] = [m.get("id") for m in (memories or [])
                               if m.get("id") is not None]
        steps.append(spec)
    return {
        "goal": task.get("prompt") or "",
        "mode": "collab",
        "version": 1,
        "created_at": time.strftime("%F %T"),
        "roles": [r["id"] for r in roles()],
        "memory_refs": [m.get("id") for m in (memories or []) if m.get("id") is not None],
        "memory_notes": [_memory_note(m) for m in (memories or [])],
        "steps": steps,
        "revisions": [],
        "confirmed": False,
    }


def _acceptance(spec: dict) -> str:
    tool = spec.get("tool") or spec.get("kind") or ""
    expected = spec.get("outputs") or _EXPECTED.get(tool) or []
    if expected:
        return "步骤状态 ok，且产物包含 " + "、".join(expected)
    return "步骤状态 ok，且返回结构化观察（不得为空）"


def _memory_note(memory: dict) -> dict:
    return {"id": memory.get("id"), "goal": (memory.get("goal") or "")[:160],
            "step_name": memory.get("step_name") or "", "tool": memory.get("tool") or "",
            "summary": (memory.get("summary") or "")[:240],
            "score": memory.get("score")}


def planner_handoff(plan: dict, memories: list[dict]) -> dict:
    return handoff(
        "planner", "coder",
        "计划已拆解，交给 coder 翻译为可执行规格",
        {"goal": plan.get("goal"), "steps": [s.get("name") for s in plan.get("steps", [])],
         "memory_refs": [m.get("id") for m in memories]},
        {"expected": "每步包含 entry/params/preconditions/expected_outputs"},
        "coder 不得改变步骤顺序；需要改顺序时退回 planner 修订计划",
    )


def coder_prepare(spec: dict, task: dict, memories: list[dict], seq: int
                  ) -> tuple[dict, dict, dict]:
    """把一条计划步骤翻译成执行规格，并生成 coder → executor 的交接单。

    只补 ``SAFE_PARAM_KEYS`` 里的缺省参数；用户/计划显式给出的值优先。
    这一步不执行任何命令，因此可以在没有沙箱、没有网络的机器上完成。
    """
    prepared = dict(spec)
    params = dict(prepared.get("params") or {})
    reused: list[dict] = []
    for memory in memories:
        payload = memory.get("payload") or {}
        old = payload.get("params") if isinstance(payload, dict) else {}
        if not isinstance(old, dict):
            continue
        for key, value in old.items():
            if key in SAFE_PARAM_KEYS and key not in params:
                params[key] = value
                reused.append({"memory_id": memory.get("id"), "key": key, "value": value})
    prepared["params"] = params
    prepared["memory_refs"] = [m.get("id") for m in memories if m.get("id") is not None]

    tool = prepared.get("tool") or prepared.get("kind") or ""
    record = {
        "spec_id": prepared.get("id"),
        "role": "coder",
        "seq": seq,
        "entry": tool,
        "params": params,
        "preconditions": [spec["detail"]] if spec.get("engine") else _preconditions(tool),
        "expected_outputs": prepared.get("outputs") or _EXPECTED.get(tool) or [],
        "reused_from_memory": reused,
        "memory_refs": prepared["memory_refs"],
    }
    ho = handoff(
        "coder", "executor",
        "执行规格已冻结，按白名单工具执行",
        {"spec_id": prepared.get("id"), "entry": tool, "params": params},
        {"expected": record["expected_outputs"] or ["结构化观察"]},
        "executor 只按规格执行；失败时把观察退回 coder，不得自行改参数",
    )
    return prepared, record, ho


def _preconditions(tool: str) -> list[str]:
    if tool in ("stats", "robust", "figure"):
        return ["analysis_dataset.csv 已生成", "数据列 group/score/event 存在"]
    if tool == "latex":
        return ["stats_result.json 已生成（可为空字典）", "工作区可写"]
    if tool == "compile":
        return ["main.tex 存在", "TeX 引擎可用（缺失时记 skipped）"]
    if tool == "bundle":
        return ["工作区存在至少一个产物"]
    if tool == "pubmed":
        return ["可访问 NCBI E-utilities（不可达时记 skipped）"]
    return []


def executor_handoff(spec: dict, status: str, payload: Any, artifacts: list[str] | None = None
                     ) -> dict:
    return handoff(
        "executor", "planner",
        "执行完成，交回观察与产物" if status == "ok" else "执行失败，交回失败类型供 planner 决策",
        {"spec_id": spec.get("id"), "tool": spec.get("tool") or spec.get("kind")},
        {"status": status, "observation": _short(payload),
         "artifacts": artifacts or []},
        "planner 依据观察决定继续、跳过、修复或重规划",
    )


def _short(payload: Any, limit: int = 500) -> str:
    if isinstance(payload, dict):
        for key in ("summary", "note", "error", "method"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()[:limit]
        return json.dumps({k: v for k, v in list(payload.items())[:6]},
                          ensure_ascii=False, default=str)[:limit]
    return str(payload)[:limit]


def revise_plan(plan: dict, feedback: str, task: dict,
                base_plan_fn: Callable[[str, str], list[dict]],
                memories: list[dict] | None = None) -> dict:
    """根据用户反馈修订**未完成**步骤；已完成步骤原样保留。

    规则版覆盖三类最常见反馈：加一步、删一步、把某一步提前。
    识别不了时只记录反馈并保持原计划，不猜——猜错比不改更糟。
    """
    revised = json.loads(json.dumps(plan, ensure_ascii=False))
    text = (feedback or "").strip()
    pending = [s for s in revised.get("steps", []) if s.get("status") == "pending"]
    changes: list[str] = []

    matched = _matched_tools(text)
    only_tool = _tool_after(text, _ONLY)
    drop_tool = _tool_after(text, _DROP)
    add = any(k in text for k in _ADD)
    first = any(k in text for k in _FIRST)

    if only_tool:
        # “只做统计，不要图”：只保留统计，同时尊重“不要图”这个排除项。
        keep = {only_tool, "materials", "make_dataset", "synthesis", "bundle"}
        if drop_tool:
            keep.discard(drop_tool)
        for spec in pending:
            tool = spec.get("tool") or ""
            if tool not in keep:
                spec["status"] = "skipped"
                spec["skip_reason"] = f"用户要求只做 {only_tool}"
                changes.append(f"跳过 {spec.get('name')}")
    elif drop_tool:
        drops = {drop_tool}
        if drop_tool == "latex":
            drops.add("compile")      # 不写论文时编译必然无输入
        for spec in pending:
            if (spec.get("tool") or "") in drops:
                spec["status"] = "skipped"
                spec["skip_reason"] = "用户反馈要求删除"
                changes.append(f"删除 {spec.get('name')}")

    if add and matched:
        def key(s):
            return s.get("tool"), s.get("engine") or s.get("solution") or s.get("skill")

        existing = {key(s) for s in revised.get("steps", [])
                    if s.get("status") != "skipped"}
        candidates = base_plan_fn((task.get("prompt") or "") + " " + text, "loop")
        for raw in candidates:
            tool = raw.get("tool") or raw.get("kind")
            if (tool in matched or tool in ("skill", "make_dataset")) and key(raw) not in existing:
                spec = dict(raw)
                spec["request"] = text + " " + task["prompt"]
                spec.update({"id": f"r{len(revised['steps'])}", "role": "executor",
                             "status": "pending", "params": {},
                             "acceptance": _acceptance(raw),
                             "memory_refs": [m.get("id") for m in (memories or [])]})
                idx = next((i for i, s in enumerate(revised["steps"])
                            if s["tool"] in ("synthesis", "bundle")), len(revised["steps"]))
                revised["steps"].insert(idx, spec)
                existing.add(key(raw))
                changes.append(f"新增 {spec.get('name')}")

    if first and matched:
        head = [s for s in revised["steps"]
                if s.get("status") == "pending" and (s.get("tool") or "") in matched]
        if head:
            # 依赖不能靠“提前”打乱：统计/稳健/绘图都必须先有数据表。
            prereq_tools = {"stats", "robust", "figure"}
            dataset = [s for s in revised["steps"]
                       if s.get("status") == "pending" and s.get("tool") == "make_dataset"]
            if any((s.get("tool") or "") in prereq_tools for s in head):
                head = dataset + [s for s in head if s not in dataset]
            rest = [s for s in revised["steps"] if s not in head]
            revised["steps"] = head + rest
            changes.append("把 " + "、".join(s.get("name", "") for s in head) + " 提前")

    revised["version"] = int(revised.get("version") or 1) + 1
    revised.setdefault("revisions", []).append({
        "version": revised["version"],
        "feedback": text,
        "changes": changes or ["未识别到可执行的路径变更，保持原计划并记录反馈"],
        "at": time.strftime("%F %T"),
    })
    return revised


def _tool_after(text: str, markers: tuple[str, ...]) -> str | None:
    """找“只做/不要”后面最近的那个工具词。

    中文反馈常把两个意图写在一句里（“只做统计，不要图”）。按整句做集合匹配
    会把“图”也算进“只做”的集合，结果两个都保留；这里按标记词的位置就近取，
    才能把“要”和“不要”分开。
    """
    low = (text or "").lower()
    best: tuple[int, str] | None = None
    for marker in markers:
        start = low.find(marker.lower())
        if start < 0:
            continue
        for tool, words in TOOL_KEYWORDS.items():
            for word in words:
                pos = low.find(word.lower(), start + len(marker))
                if pos >= 0 and (best is None or pos < best[0]):
                    best = (pos, tool)
    return best[1] if best else None


def _matched_tools(text: str) -> set[str]:
    low = (text or "").lower()
    out = set()
    for tool, words in TOOL_KEYWORDS.items():
        if any(word.lower() in low for word in words):
            out.add(tool)
    return out


def summary(task: dict, plan: dict, steps: list[dict]) -> dict:
    """给 API/前端的一份协作摘要；不重复存库，全部从 plan 与 steps 派生。"""
    handoffs = []
    for st in steps:
        raw = st.get("handoff")
        if isinstance(raw, str):
            try:
                raw = json.loads(raw or "{}")
            except ValueError:
                raw = {}
        if isinstance(raw, dict) and raw.get("from"):
            handoffs.append({"seq": st.get("seq"), "step": st.get("name"), **raw})
    return {
        "enabled": (task.get("mode") == "collab" and agent_config.COLLAB_ENABLED),
        "roles": roles(),
        "memory_count": len(plan.get("memory_refs") or []),
        "memory_refs": plan.get("memory_refs") or [],
        "memory_notes": plan.get("memory_notes") or [],
        "revisions": plan.get("revisions") or [],
        "handoffs": handoffs,
        "confirmed": bool(plan.get("confirmed")),
    }
