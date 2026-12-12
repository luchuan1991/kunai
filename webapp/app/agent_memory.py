"""成功经验记忆：把已完成任务里“哪一步、用什么工具、得到什么结果”存下来，
在后续任务的规划、编码、执行阶段按相似度检索并复用。

为什么不用向量库
----------------
1. 本地版必须在医院内网、无外网、无 GPU 的机器上可用；
2. 记忆量通常只有几百到几千条，字符 n-gram + 余弦相似度足够排序；
3. 不引入 embedding 依赖，升级和排障成本都低。

检索是**词面语义**而不是深度语义：中文按二元字组、英文按词切分，
再叠加角色/工具/阶段匹配。它不会把“内瘘失功”与“血管通路失败”自动判为同义，
所以界面上把命中的历史步骤原文一并返回，让人判断是否该复用，而不是悄悄套用。

复用边界
--------
- 只复用**成功**步骤（status=ok）；
- 只补缺失参数，不覆盖当前任务显式给出的参数；
- 记忆里不存原始临床数据，只存任务描述、步骤名、工具名、参数和结果摘要。
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import time
from collections import Counter
from typing import Any, Iterable

from . import agent_store

SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_memories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL DEFAULT 0,
    task_id     TEXT NOT NULL DEFAULT '',
    role        TEXT NOT NULL DEFAULT 'executor',
    phase       TEXT NOT NULL DEFAULT '',
    goal        TEXT NOT NULL DEFAULT '',
    step_name   TEXT NOT NULL DEFAULT '',
    tool        TEXT NOT NULL DEFAULT '',
    summary     TEXT NOT NULL DEFAULT '',
    payload_json TEXT NOT NULL DEFAULT '{}',
    keywords    TEXT NOT NULL DEFAULT '[]',
    signature   TEXT NOT NULL UNIQUE,
    success     INTEGER NOT NULL DEFAULT 1,
    uses        INTEGER NOT NULL DEFAULT 0,
    created_at  REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mem_user ON agent_memories(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_mem_role ON agent_memories(role, created_at DESC);
"""

_CJK = re.compile(r"[\u4e00-\u9fff]")
_WORD = re.compile(r"[a-zA-Z][a-zA-Z0-9_\-]{1,}|[0-9]+(?:\.[0-9]+)?")
_PUNCT = re.compile(r"[\s,，。；;：:、！!？?/\\|()（）\[\]【】{}<>\"'“”‘’+*=#@$%^&~`]+")


def init_db() -> None:
    with agent_store._conn() as conn:  # noqa: SLF001 —— 与任务库共用同一个 SQLite 文件
        conn.executescript(SCHEMA)
        conn.commit()


def _clean(text: Any) -> str:
    return _PUNCT.sub(" ", str(text or "").lower()).strip()


def tokens(text: Any) -> list[str]:
    """中文二元字组 + 英文/数字词。单字只在整段没有二元组时补一个，避免噪音。"""
    s = _clean(text)
    out: list[str] = []
    for m in _WORD.finditer(s):
        out.append(m.group(0).lower())
    chars = [c for c in s if _CJK.match(c)]
    if len(chars) == 1:
        out.append(chars[0])
    out.extend("".join(chars[i:i + 2]) for i in range(len(chars) - 1))
    return out


def _vector(text: Any) -> Counter:
    return Counter(tokens(text))


def _cosine(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    dot = sum(v * b.get(k, 0) for k, v in a.items())
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    if not na or not nb:
        return 0.0
    return dot / (na * nb)


def _signature(role: str, goal: str, step_name: str, tool: str) -> str:
    raw = "|".join([role or "", _clean(goal), _clean(step_name), tool or ""])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _keywords(goal: str, step_name: str, tool: str, summary: str) -> list[str]:
    seen: list[str] = []
    for t in tokens(" ".join([goal, step_name, tool, summary])):
        if t not in seen:
            seen.append(t)
        if len(seen) >= 60:
            break
    return seen


def remember(*, user_id: int, task_id: str, role: str, phase: str, goal: str,
             step_name: str, tool: str, summary: str, payload: dict | None = None,
             success: bool = True) -> int:
    """写入一条成功经验；同一角色+目标+步骤+工具只保留最新一条（复活旧记录）。"""
    init_db()
    summary = str(summary or "")
    sig = _signature(role, goal, step_name, tool)
    kw = _keywords(goal, step_name, tool, summary)
    payload_json = json.dumps(payload or {}, ensure_ascii=False, default=str)
    now = time.time()
    with agent_store._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT id FROM agent_memories WHERE signature=?", (sig,)).fetchone()
        if row:
            conn.execute(
                "UPDATE agent_memories SET user_id=?,task_id=?,phase=?,goal=?,step_name=?,"
                "tool=?,summary=?,payload_json=?,keywords=?,success=?,created_at=? WHERE id=?",
                (int(user_id or 0), task_id, phase, goal, step_name, tool, summary[:1200],
                 payload_json, json.dumps(kw, ensure_ascii=False), 1 if success else 0,
                 now, int(row["id"])),
            )
            mid = int(row["id"])
        else:
            cur = conn.execute(
                "INSERT INTO agent_memories(user_id,task_id,role,phase,goal,step_name,tool,"
                "summary,payload_json,keywords,signature,success,created_at)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (int(user_id or 0), task_id, role, phase, goal, step_name, tool,
                 summary[:1200], payload_json, json.dumps(kw, ensure_ascii=False),
                 sig, 1 if success else 0, now),
            )
            mid = int(cur.lastrowid)
        conn.commit()
    return mid


def remember_task(task: dict, plan: dict, steps: Iterable[dict]) -> int:
    """任务结束后，把每个成功执行的步骤和整条工作流写成记忆。

    只记录 ``status=ok`` 的执行步骤；``skipped`` 与环境有关（比如没装 TeX），
    把它当成功经验复用会让下一次也跳过。失败步骤单独不记，避免污染检索。
    """
    rows = list(steps)
    if not rows:
        return 0
    uid = int(task.get("user_id") or 0)
    goal = task.get("prompt") or ""
    n = 0
    for st in rows:
        if st.get("status") != "ok":
            continue
        kind = st.get("kind") or ""
        role = st.get("role") or ("planner" if kind == "plan" else "executor")
        if kind in ("plan", "need_input"):
            continue
        payload = _loads(st.get("payload")) or {}
        summary = _summary(payload)
        handoff = _loads(st.get("handoff")) or {}
        spec = handoff.get("spec") or handoff.get("inputs") or {}
        if not isinstance(spec, dict):
            spec = {}
        # code 步骤的 payload 本身就是执行规格；executor 步骤的规格在交接单里。
        tool = (spec.get("tool") or spec.get("entry") or payload.get("entry")
                or payload.get("tool") or "")
        params = spec.get("params") or payload.get("params") or {}
        if not isinstance(params, dict):
            params = {}
        n += 1
        remember(user_id=uid, task_id=task.get("id", ""), role=role,
                 phase="coder" if kind == "code" else "executor",
                 goal=goal, step_name=st.get("name", ""), tool=tool,
                 summary=summary, payload={"params": params,
                                           "result": payload,
                                           "spec_name": st.get("name", "")})
    if n:
        chain = " → ".join(f"{s.get('role') or 'executor'}:{s.get('name')}" for s in rows
                           if s.get("status") == "ok" and s.get("kind") not in ("code",))
        remember(user_id=uid, task_id=task.get("id", ""), role="workflow", phase="workflow",
                 goal=goal, step_name="完整工作流", tool="collab",
                 summary=chain[:1200], payload={"plan": plan.get("steps") or []})
    return n


def _loads(raw: Any) -> dict:
    if isinstance(raw, dict):
        return raw
    try:
        value = json.loads(raw or "{}")
        return value if isinstance(value, dict) else {}
    except (TypeError, ValueError):
        return {}


def _summary(payload: dict) -> str:
    """从步骤返回值里提炼一句可读摘要，不把整段日志塞进记忆。"""
    for key in ("summary", "note", "method", "engine"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()[:500]
    parts = []
    for key, value in payload.items():
        if isinstance(value, (str, int, float, bool)) and len(str(value)) <= 80:
            parts.append(f"{key}={value}")
        if len(parts) >= 6:
            break
    return "; ".join(parts)[:500]


def retrieve(query: str, *, user_id: int = 0, role: str | None = None,
             tool: str | None = None, phase: str | None = None,
             limit: int = 3, min_score: float = 0.0) -> list[dict]:
    """按词面相似度检索成功经验；同角色/同工具/同阶段有加权。"""
    init_db()
    limit = max(0, int(limit))
    if not limit:
        return []
    sql = ("SELECT * FROM agent_memories WHERE success=1"
           " AND user_id=?")
    args: list = [int(user_id or 0)]
    with agent_store._conn() as conn:  # noqa: SLF001
        rows = [dict(r) for r in conn.execute(sql, tuple(args)).fetchall()]
    if not rows:
        return []
    qv = _vector(query)
    scored: list[tuple[float, dict]] = []
    for row in rows:
        text = " ".join([row.get("goal", ""), row.get("step_name", ""),
                         row.get("tool", ""), row.get("summary", "")])
        score = _cosine(qv, _vector(text))
        if role and row.get("role") == role:
            score += 0.10
        if tool and row.get("tool") == tool:
            score += 0.12
        if phase and row.get("phase") == phase:
            score += 0.05
        if score >= float(min_score):
            scored.append((score, row))
    scored.sort(key=lambda x: (x[0], x[1].get("created_at") or 0), reverse=True)
    out = []
    ids = []
    for score, row in scored[:limit]:
        row["score"] = round(score, 4)
        row["payload"] = _loads(row.pop("payload_json", "{}"))
        row["keywords"] = _loads_list(row.get("keywords"))
        row["uses"] = int(row.get("uses") or 0)
        out.append(row)
        ids.append(int(row["id"]))
    if ids:
        with agent_store._conn() as conn:  # noqa: SLF001
            conn.executemany("UPDATE agent_memories SET uses=uses+1 WHERE id=?",
                             [(i,) for i in ids])
            conn.commit()
    return out


def _loads_list(raw: Any) -> list:
    if isinstance(raw, list):
        return raw
    try:
        value = json.loads(raw or "[]")
        return value if isinstance(value, list) else []
    except (TypeError, ValueError):
        return []


def list_memories(*, user_id: int = 0, q: str = "", role: str = "",
                  limit: int = 50) -> list[dict]:
    init_db()
    sql = "SELECT * FROM agent_memories WHERE user_id=?"
    args: list = [int(user_id or 0)]
    if role:
        sql += " AND role=?"
        args.append(role)
    if (q or "").strip():
        sql += " AND (goal LIKE ? OR step_name LIKE ? OR summary LIKE ?)"
        args += [f"%{q.strip()}%"] * 3
    sql += " ORDER BY created_at DESC LIMIT ?"
    args.append(max(1, min(int(limit or 50), 200)))
    with agent_store._conn() as conn:  # noqa: SLF001
        rows = [dict(r) for r in conn.execute(sql, tuple(args)).fetchall()]
    for row in rows:
        row["payload"] = _loads(row.pop("payload_json", "{}"))
        row["keywords"] = _loads_list(row.get("keywords"))
    return rows


def delete_memory(memory_id: int, user_id: int = 0) -> bool:
    init_db()
    with agent_store._conn() as conn:  # noqa: SLF001
        cur = conn.execute("DELETE FROM agent_memories WHERE id=? AND user_id=?",
                           (int(memory_id), int(user_id or 0)))
        conn.commit()
        return cur.rowcount > 0


def stats(user_id: int = 0) -> dict:
    init_db()
    with agent_store._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT COUNT(*) n, COALESCE(SUM(uses),0) u FROM agent_memories"
                           " WHERE user_id=?", (int(user_id or 0),)).fetchone()
    return {"count": int(row["n"]), "uses": int(row["u"])}
