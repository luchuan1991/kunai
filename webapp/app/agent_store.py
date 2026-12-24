"""科研智能体的元数据层：项目 / 任务 / 步骤 / 产物 / 实验室目录。

一条贯穿全文的纪律
------------------
**``steps`` 是唯一事实源。** 前端进度条、手机进度、断点续跑、审计回放、算力结算，
全部从它派生。不要再给 tasks 加一个 ``progress`` 字段——两份状态迟早分叉，
而分叉后没人知道该信哪个。

本地版的执行器是「线程 + 子进程」，云端版换成队列 + 沙箱，但**写入 steps 的协议不变**，
所以前端与 API 不用改。这一层刻意与执行器解耦（executor 只调这里的函数）。
"""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import time
from pathlib import Path
from typing import Any

from .config import BASE_DIR, VAR_DIR

AGENT_DIR = VAR_DIR / "agent"
DB_PATH = AGENT_DIR / "agent.db"
WORKSPACE_ROOT = AGENT_DIR / "workspaces"
#: 仓库根 = webapp 的上一级。路径只从这里反推，不写盘符（kunai_paths 的不变量）。
REPO_ROOT = BASE_DIR.parent

#: 任务产物与中间文件都落在这，绝不写进 data/ 原始数据目录
def workspace(task_id: str) -> Path:
    p = WORKSPACE_ROOT / task_id
    p.mkdir(parents=True, exist_ok=True)
    return p


def _conn() -> sqlite3.Connection:
    AGENT_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    name       TEXT NOT NULL,
    note       TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
    id          TEXT PRIMARY KEY,
    user_id     INTEGER NOT NULL,
    project_id  INTEGER,
    title       TEXT NOT NULL,
    prompt      TEXT NOT NULL,
    mode        TEXT NOT NULL DEFAULT 'loop',        -- loop | graph
    status      TEXT NOT NULL DEFAULT 'queued',
    plan_json   TEXT NOT NULL DEFAULT '{}',
    inputs_json TEXT NOT NULL DEFAULT '{}',
    model       TEXT NOT NULL DEFAULT '',
    compute_spent INTEGER NOT NULL DEFAULT 0,
    resume_seq  INTEGER NOT NULL DEFAULT 0,
    interactive INTEGER NOT NULL DEFAULT 0,       -- 1 = 规划后停一次等人工确认
    error       TEXT NOT NULL DEFAULT '',
    created_at  REAL NOT NULL,
    started_at  REAL,
    ended_at    REAL
);
CREATE INDEX IF NOT EXISTS idx_tasks_user ON tasks(user_id, created_at DESC);
CREATE TABLE IF NOT EXISTS steps (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id    TEXT NOT NULL,
    seq        INTEGER NOT NULL,
    kind       TEXT NOT NULL,       -- plan|code|tool|shell|browser|llm|artifact|need_input
    name       TEXT NOT NULL,
    detail     TEXT NOT NULL DEFAULT '',
    status     TEXT NOT NULL DEFAULT 'running',   -- running | ok | failed | skipped | waiting
    role       TEXT NOT NULL DEFAULT '',          -- planner | coder | executor
    handoff_json TEXT NOT NULL DEFAULT '{}',      -- 角色交接单
    memory_refs  TEXT NOT NULL DEFAULT '[]',      -- 本步引用的成功经验 id
    input_sha  TEXT NOT NULL DEFAULT '',
    output_sha TEXT NOT NULL DEFAULT '',
    tokens_in  INTEGER NOT NULL DEFAULT 0,
    tokens_out INTEGER NOT NULL DEFAULT 0,
    compute    INTEGER NOT NULL DEFAULT 0,
    payload    TEXT NOT NULL DEFAULT '',          -- 大文本存对象（文件），这里只存指针或短摘要
    error      TEXT NOT NULL DEFAULT '',
    archived   INTEGER NOT NULL DEFAULT 0,   -- 1 = 属于历史轮次（重跑前的记录）
    archived_run INTEGER NOT NULL DEFAULT 0, -- 历史轮次号：1=第一次重跑前的记录
    started_at REAL NOT NULL,
    ended_at   REAL
);
CREATE INDEX IF NOT EXISTS idx_steps_seq ON steps(task_id, seq);
CREATE TABLE IF NOT EXISTS agent_feedback (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id    TEXT NOT NULL,
    user_id    INTEGER NOT NULL DEFAULT 0,
    message    TEXT NOT NULL DEFAULT '',
    action     TEXT NOT NULL DEFAULT 'replan',    -- replan | continue | stop
    status     TEXT NOT NULL DEFAULT 'pending',   -- pending | consumed | cancelled
    created_at REAL NOT NULL,
    consumed_at REAL
);
CREATE INDEX IF NOT EXISTS idx_feedback_task ON agent_feedback(task_id, status, id);
CREATE TABLE IF NOT EXISTS artifacts (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id    TEXT NOT NULL,
    seq        INTEGER,
    kind       TEXT NOT NULL,       -- figure | code | data | tex | pdf | report | log | search
    name       TEXT NOT NULL,
    version    INTEGER NOT NULL DEFAULT 1,
    path       TEXT NOT NULL,
    sha256     TEXT NOT NULL DEFAULT '',
    mime       TEXT NOT NULL DEFAULT '',
    size       INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS catalog_items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT NOT NULL,      -- skill | tool | database | model
    slug        TEXT NOT NULL,
    name        TEXT NOT NULL,
    version     TEXT NOT NULL DEFAULT '',
    discipline  TEXT NOT NULL DEFAULT '通用',
    category    TEXT NOT NULL DEFAULT '',
    summary     TEXT NOT NULL DEFAULT '',
    source      TEXT NOT NULL DEFAULT 'shelf',   -- shelf(内置) | user(上传)
    owner_id    INTEGER NOT NULL DEFAULT 0,
    visibility  TEXT NOT NULL DEFAULT 'private',
    status      TEXT NOT NULL DEFAULT 'approved',-- draft|pending|approved|rejected|disabled
    manifest    TEXT NOT NULL DEFAULT '{}',
    disk_path   TEXT NOT NULL DEFAULT '',
    reviewer_id INTEGER NOT NULL DEFAULT 0,
    review_note TEXT NOT NULL DEFAULT '',
    uses        INTEGER NOT NULL DEFAULT 0,
    enabled     INTEGER NOT NULL DEFAULT 1,
    examples    TEXT NOT NULL DEFAULT '',   -- JSON 数组：示例任务，前端在卡片里列出
    created_at  REAL NOT NULL,
    UNIQUE(kind, slug, source, owner_id)
);
"""


def init_db() -> None:
    with _conn() as conn:
        conn.executescript(SCHEMA)
        _migrate(conn)
        conn.commit()
    WORKSPACE_ROOT.mkdir(parents=True, exist_ok=True)


#: 旧库补列（CREATE TABLE IF NOT EXISTS 不会给已有表加列）。加一处就够，
#: 不要指望用户手动删库——本地升级最常见的失败就是"改了表结构没迁移"。
_MIGRATIONS = [
    ("steps", "archived", "INTEGER NOT NULL DEFAULT 0"),
    ("steps", "archived_run", "INTEGER NOT NULL DEFAULT 0"),
    ("tasks", "resume_seq", "INTEGER NOT NULL DEFAULT 0"),
    ("tasks", "compute_spent", "INTEGER NOT NULL DEFAULT 0"),
    ("tasks", "interactive", "INTEGER NOT NULL DEFAULT 0"),
    ("tasks", "inputs_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("steps", "role", "TEXT NOT NULL DEFAULT ''"),
    ("steps", "handoff_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("steps", "memory_refs", "TEXT NOT NULL DEFAULT '[]'"),
    ("catalog_items", "examples", "TEXT NOT NULL DEFAULT ''"),
    # 用户在历史列表里归档的时间；NULL = 未归档。归档只是从默认列表隐藏，数据不动。
    ("tasks", "archived_at", "REAL"),
]


def _migrate(conn: sqlite3.Connection) -> None:
    for table, col, decl in _MIGRATIONS:
        cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if not cols:
            continue
        if col not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")


# ---------------------------------------------------------------------------
# 任务
# ---------------------------------------------------------------------------
def new_task_id() -> str:
    return time.strftime("%Y%m%d") + "-" + secrets.token_hex(3)


def create_task(user_id: int, prompt: str, title: str = "", mode: str = "loop",
                model: str = "", project_id: int | None = None,
                interactive: bool = False, inputs: dict | None = None) -> dict:
    tid = new_task_id()
    now = time.time()
    title = (title or prompt or "").strip().splitlines()[0][:60] or "未命名任务"
    with _conn() as conn:
        conn.execute(
            "INSERT INTO tasks(id,user_id,project_id,title,prompt,mode,status,model,"
            "interactive,created_at,inputs_json) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (tid, user_id, project_id, title, prompt, mode, "queued", model,
             1 if interactive else 0, now, json.dumps(inputs or {}, ensure_ascii=False)),
        )
        conn.commit()
    workspace(tid)
    return get_task(tid)  # type: ignore[return-value]


def get_task(task_id: str) -> dict | None:
    with _conn() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    inputs = json.loads(d.pop("inputs_json"))
    for item in inputs.get("materials", []):
        item.pop("text", None)
    d["inputs"] = inputs
    try:
        d["plan"] = json.loads(d.pop("plan_json") or "{}")
    except ValueError:
        d["plan"] = {}
    return d


def task_materials(task_id: str) -> list[dict]:
    """仅任务执行器读取参考原文。列表、计划和进度流只使用摘要。"""
    with _conn() as conn:
        row = conn.execute("SELECT inputs_json FROM tasks WHERE id=?", (task_id,)).fetchone()
    return json.loads(row["inputs_json"]).get("materials", []) if row else []


def list_tasks(user_id: int | None = None, limit: int = 50,
               archived: bool | None = False) -> list[dict]:
    """archived=False 只列未归档；True 只列已归档；None 全部。"""
    sql = ("SELECT id,user_id,project_id,title,prompt,mode,status,model,compute_spent,"
           "resume_seq,interactive,error,created_at,started_at,ended_at,archived_at FROM tasks")
    where: list[str] = []
    args: tuple = ()
    if user_id is not None:
        where.append("user_id=?")
        args = (user_id,)
    if archived is not None:
        where.append("archived_at IS NOT NULL" if archived else "archived_at IS NULL")
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY created_at DESC LIMIT ?"
    with _conn() as conn:
        rows = conn.execute(sql, args + (limit,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["steps_total"] = _count(task_id=r["id"])
        d["steps_done"] = _count(task_id=r["id"], done=True)
        out.append(d)
    return out


def set_archived(task_id: str, archived: bool) -> None:
    with _conn() as conn:
        conn.execute("UPDATE tasks SET archived_at=? WHERE id=?",
                     (time.time() if archived else None, task_id))
        conn.commit()


def delete_task(task_id: str) -> None:
    """彻底删除任务：元数据、步骤（含历史轮次）、反馈、产物记录和工作区文件。

    经验记忆（agent_memory）和工单里只留了 task_id 引用，不随任务删除。
    """
    with _conn() as conn:
        for table in ("steps", "agent_feedback", "artifacts"):
            conn.execute(f"DELETE FROM {table} WHERE task_id=?", (task_id,))
        conn.execute("DELETE FROM tasks WHERE id=?", (task_id,))
        conn.commit()
    root = WORKSPACE_ROOT.resolve()
    target = (WORKSPACE_ROOT / task_id).resolve()
    # 只删工作区根目录下的直接子目录，防止异常 id 指到别处
    if target.parent == root and target.is_dir():
        import shutil

        shutil.rmtree(target, ignore_errors=True)


def _count(task_id: str, done: bool = False) -> int:
    with _conn() as conn:
        if done:
            row = conn.execute("SELECT COUNT(*) c FROM steps WHERE task_id=? AND archived=0"
                               " AND status IN ('ok','failed','skipped')", (task_id,)).fetchone()
        else:
            row = conn.execute("SELECT COUNT(*) c FROM steps WHERE task_id=? AND archived=0",
                               (task_id,)).fetchone()
    return int(row["c"])


def set_status(task_id: str, status: str, error: str = "") -> None:
    now = time.time()
    with _conn() as conn:
        if status == "running":
            conn.execute("UPDATE tasks SET status=?, error='', started_at=COALESCE(started_at,?)"
                         " WHERE id=?", (status, now, task_id))
        elif status in ("done", "failed", "cancelled"):
            conn.execute("UPDATE tasks SET status=?, ended_at=?, error=? WHERE id=?",
                         (status, now, error, task_id))
        else:
            conn.execute("UPDATE tasks SET status=?, error=? WHERE id=?", (status, error, task_id))
        conn.commit()


def save_plan(task_id: str, plan: dict) -> None:
    with _conn() as conn:
        conn.execute("UPDATE tasks SET plan_json=? WHERE id=?",
                     (json.dumps(plan, ensure_ascii=False), task_id))
        conn.commit()


def add_compute(task_id: str, amount: int) -> None:
    with _conn() as conn:
        conn.execute("UPDATE tasks SET compute_spent=compute_spent+? WHERE id=?",
                     (int(amount), task_id))
        conn.commit()


# ---------------------------------------------------------------------------
# 步骤
# ---------------------------------------------------------------------------
def next_seq(task_id: str) -> int:
    with _conn() as conn:
        row = conn.execute("SELECT COALESCE(MAX(seq),-1) m FROM steps WHERE task_id=?"
                           " AND archived=0", (task_id,)).fetchone()
    return int(row["m"]) + 1


def _json_text(value: Any, default: str) -> str:
    if value is None:
        return default
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, default=str)


def start_step(task_id: str, kind: str, name: str, detail: str = "",
               input_sha: str = "", seq: int | None = None, role: str = "",
               handoff: Any = None, memory_refs: Any = None) -> int:
    if seq is None:
        seq = next_seq(task_id)
    now = time.time()
    with _conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO steps(task_id,seq,kind,name,detail,status,input_sha,"
            "role,handoff_json,memory_refs,started_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (task_id, seq, kind, name, detail, "running", input_sha, role or "",
             _json_text(handoff, "{}"), _json_text(memory_refs, "[]"), now),
        )
        conn.execute("UPDATE tasks SET resume_seq=? WHERE id=?", (seq, task_id))
        conn.commit()
    return seq


def finish_step(task_id: str, seq: int, status: str = "ok", output_sha: str = "",
                tokens_in: int = 0, tokens_out: int = 0, compute: int = 0,
                payload: Any = None, error: str = "", detail: str | None = None) -> None:
    payload_txt = ""
    if payload is not None:
        payload_txt = (payload if isinstance(payload, str)
                       else json.dumps(payload, ensure_ascii=False))
    with _conn() as conn:
        if detail is None:
            conn.execute(
                "UPDATE steps SET status=?,output_sha=?,tokens_in=?,tokens_out=?,compute=?,"
                "payload=?,error=?,ended_at=? WHERE task_id=? AND seq=?",
                (status, output_sha, tokens_in, tokens_out, compute, payload_txt, error,
                 time.time(), task_id, seq),
            )
        else:
            conn.execute(
                "UPDATE steps SET status=?,output_sha=?,tokens_in=?,tokens_out=?,compute=?,"
                "payload=?,error=?,detail=?,ended_at=? WHERE task_id=? AND seq=?",
                (status, output_sha, tokens_in, tokens_out, compute, payload_txt, error,
                 detail, time.time(), task_id, seq),
            )
        conn.commit()


def set_step_meta(task_id: str, seq: int, *, role: str | None = None,
                  handoff: Any = None, memory_refs: Any = None) -> None:
    """补写步骤的角色/交接单/记忆引用；只更新传入的字段。"""
    sets: list[str] = []
    args: list[Any] = []
    if role is not None:
        sets.append("role=?")
        args.append(role)
    if handoff is not None:
        sets.append("handoff_json=?")
        args.append(_json_text(handoff, "{}"))
    if memory_refs is not None:
        sets.append("memory_refs=?")
        args.append(_json_text(memory_refs, "[]"))
    if not sets:
        return
    args += [task_id, seq]
    with _conn() as conn:
        conn.execute(f"UPDATE steps SET {', '.join(sets)} WHERE task_id=? AND seq=?", tuple(args))
        conn.commit()


def steps(task_id: str) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute("SELECT * FROM steps WHERE task_id=? AND archived=0 ORDER BY seq",
                            (task_id,)).fetchall()
    return [dict(r) for r in rows]


def steps_view(task_id: str) -> list[dict]:
    """API 用：把 handoff/memory_refs 从 JSON 字符串解析成对象，前端不用二次 parse。"""
    out = []
    for row in steps(task_id):
        item = dict(row)
        for key, default in (("handoff", "{}"), ("memory_refs", "[]")):
            raw = item.pop(f"{key}_json", item.get(key, default))
            try:
                item[key] = json.loads(raw) if isinstance(raw, str) else raw
            except (TypeError, ValueError):
                item[key] = json.loads(default)
        out.append(item)
    return out


def archive_steps(task_id: str) -> int:
    """按"轮次"归档当前步骤（不删）。用于「已完成任务再跑一次」时清空断点基准。

    归档而不是删除：审计要求历史可查，用户点"重跑"后也常想对比上一版结论。
    轮次号取 ``已归档最大轮 + 1``：重跑一次记 1 轮，再跑一次记 2 轮，
    这样"第 N 轮跑了什么"随时可查，也不会把两轮的步骤混在一起排序。
    """
    with _conn() as conn:
        row = conn.execute("SELECT COALESCE(MAX(archived_run),0) r FROM steps WHERE task_id=?",
                           (task_id,)).fetchone()
        rnd = int(row["r"]) + 1
        cur = conn.execute("UPDATE steps SET archived=1, archived_run=? "
                           "WHERE task_id=? AND archived=0", (rnd, task_id))
        conn.commit()
        return cur.rowcount


def step_rounds(task_id: str) -> list[dict]:
    """历史上每一轮的进度摘要（第几轮、几步、何时结束）。"""
    with _conn() as conn:
        rows = conn.execute(
            "SELECT archived_run r, COUNT(*) n, MIN(started_at) a, MAX(ended_at) b"
            " FROM steps WHERE task_id=? AND archived=1 GROUP BY archived_run"
            " ORDER BY archived_run DESC", (task_id,)).fetchall()
    return [{"round": r["r"], "steps": r["n"], "started_at": r["a"], "ended_at": r["b"]}
            for r in rows]


def archived_steps(task_id: str, rnd: int | None = None) -> list[dict]:
    with _conn() as conn:
        if rnd is None:
            rows = conn.execute("SELECT * FROM steps WHERE task_id=? AND archived=1"
                                " ORDER BY archived_run, seq", (task_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM steps WHERE task_id=? AND archived=1"
                                " AND archived_run=? ORDER BY seq", (task_id, rnd)).fetchall()
    return [dict(r) for r in rows]


def step(task_id: str, seq: int) -> dict | None:
    with _conn() as conn:
        row = conn.execute("SELECT * FROM steps WHERE task_id=? AND seq=?",
                           (task_id, seq)).fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------------------
# 人在回路：用户反馈队列
# ---------------------------------------------------------------------------
def add_feedback(task_id: str, user_id: int, message: str, action: str = "replan") -> dict:
    """把用户反馈排进队列。执行器在步骤边界消费，避免边跑边改导致状态撕裂。"""
    now = time.time()
    with _conn() as conn:
        cur = conn.execute(
            "INSERT INTO agent_feedback(task_id,user_id,message,action,status,created_at)"
            " VALUES(?,?,?,?, 'pending', ?)",
            (task_id, int(user_id or 0), (message or "")[:4000], action, now),
        )
        conn.commit()
        fid = int(cur.lastrowid)
    return {"id": fid, "task_id": task_id, "action": action, "status": "pending"}


def take_feedback(task_id: str) -> dict | None:
    """原子取走最早一条待处理反馈；没有则返回 None。"""
    with _conn() as conn:
        row = conn.execute(
            "SELECT * FROM agent_feedback WHERE task_id=? AND status='pending'"
            " ORDER BY id LIMIT 1", (task_id,)).fetchone()
        if not row:
            return None
        conn.execute("UPDATE agent_feedback SET status='consumed', consumed_at=? WHERE id=?",
                     (time.time(), int(row["id"])))
        conn.commit()
        return dict(row)


def pending_feedback(task_id: str) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM agent_feedback WHERE task_id=? AND status='pending' ORDER BY id",
            (task_id,)).fetchall()
    return [dict(r) for r in rows]


def feedback_history(task_id: str, limit: int = 50) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM agent_feedback WHERE task_id=? ORDER BY id DESC LIMIT ?",
            (task_id, max(1, int(limit)))).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# 产物
# ---------------------------------------------------------------------------
def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def register_artifact(task_id: str, path: Path, kind: str, name: str = "",
                      seq: int | None = None) -> dict:
    """登记产物：同名文件视为新版本（version+1），并覆盖 sha。

    版本号靠「同 task_id + name」递增，而不是靠前端传——前端传版本号迟早会错。
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(str(path))
    size = path.stat().st_size
    with _conn() as conn:
        row = conn.execute("SELECT MAX(version) v, kind FROM artifacts WHERE task_id=? AND name=?",
                           (task_id, name or path.name)).fetchone()
        ver = (row["v"] or 0) + 1 if row else 1
        cur = conn.execute(
            "INSERT INTO artifacts(task_id,seq,kind,name,version,path,sha256,mime,size,created_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)",
            (task_id, seq, kind, name or path.name, ver, str(path), _sha(path),
             _guess_mime(path), size, time.time()),
        )
        conn.commit()
        aid = int(cur.lastrowid)
    return get_artifact(aid)  # type: ignore[return-value]


def _guess_mime(path: Path) -> str:
    ext = path.suffix.lower()
    return {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
            ".svg": "image/svg+xml", ".pdf": "application/pdf", ".tex": "text/x-tex",
            ".py": "text/x-python", ".r": "text/x-r", ".csv": "text/csv",
            ".md": "text/markdown", ".json": "application/json",
            ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ".zip": "application/zip", ".log": "text/plain", ".txt": "text/plain",
            }.get(ext, "application/octet-stream")


def get_artifact(aid: int) -> dict | None:
    with _conn() as conn:
        row = conn.execute("SELECT * FROM artifacts WHERE id=?", (aid,)).fetchone()
    return dict(row) if row else None


def artifacts(task_id: str) -> list[dict]:
    """只回最新版本，历史版本通过 /artifacts/{id}/versions 单查。"""
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM artifacts a WHERE task_id=? AND version=("
            " SELECT MAX(version) FROM artifacts b WHERE b.task_id=a.task_id AND b.name=a.name)"
            " ORDER BY id", (task_id,)).fetchall()
    return [dict(r) for r in rows]


def artifact_versions(task_id: str, name: str) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute("SELECT * FROM artifacts WHERE task_id=? AND name=? ORDER BY version DESC",
                            (task_id, name)).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# 实验室目录
# ---------------------------------------------------------------------------
def upsert_catalog(item: dict) -> dict:
    now = time.time()
    cols = ("kind", "slug", "name", "version", "discipline", "category", "summary", "source",
            "owner_id", "visibility", "status", "manifest", "disk_path", "enabled",
            "examples")
    vals = (item.get("kind", "tool"), item["slug"], item["name"], item.get("version", ""),
            item.get("discipline", "通用"), item.get("category", ""), item.get("summary", ""),
            item.get("source", "shelf"), int(item.get("owner_id", 0)),
            item.get("visibility", "private"), item.get("status", "approved"),
            json.dumps(item.get("manifest", {}), ensure_ascii=False),
            item.get("disk_path", ""), 1 if item.get("enabled", True) else 0,
            json.dumps(item.get("examples") or [], ensure_ascii=False))
    with _conn() as conn:
        conn.execute(
            f"INSERT INTO catalog_items({','.join(cols)},created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(kind,slug,source,owner_id) DO UPDATE SET"
            " name=excluded.name, version=excluded.version, discipline=excluded.discipline,"
            " category=excluded.category, summary=excluded.summary, manifest=excluded.manifest,"
            " status=excluded.status, disk_path=excluded.disk_path, enabled=excluded.enabled,"
            " examples=excluded.examples",
            vals + (now,),
        )
        conn.commit()
    return {"ok": True}


def resource_counts(user_id: int) -> dict[str, int]:
    """Same visible tools/models as the unfiltered catalog, without parsing manifests."""
    with _conn() as conn:
        rows = conn.execute(
            "SELECT kind,COUNT(*) AS n FROM catalog_items WHERE enabled=1"
            " AND kind IN ('tool','model') AND (source='shelf' OR owner_id=?)"
            " AND (status='approved' OR ? > 0) GROUP BY kind", (user_id, user_id))
        return {"tool": 0, "model": 0, **{r["kind"]: r["n"] for r in rows}}


def list_catalog(kind: str | None = None, discipline: str | None = None,
                 q: str = "", user_id: int = 0, include_pending: bool = False) -> list[dict]:
    """可见性口径：内置(shelf) 全体可见；用户上传只看自己的（管理员可看全部）。"""
    sql = ["SELECT * FROM catalog_items WHERE enabled=1"]
    args: list = []
    if kind:
        sql.append("AND kind=?")
        args.append(kind)
    if discipline and discipline != "全部":
        sql.append("AND discipline=?")
        args.append(discipline)
    if qt := (q or "").strip():
        sql.append("AND (name LIKE ? OR summary LIKE ? OR slug LIKE ?)")
        args += [f"%{qt}%", f"%{qt}%", f"%{qt}%"]
    if not include_pending:
        sql.append("AND status IN ('approved')")
    sql.append("AND (source='shelf' OR owner_id=?)")
    args.append(user_id)
    sql.append("ORDER BY source DESC, discipline, name")
    with _conn() as conn:
        rows = conn.execute(" ".join(sql), tuple(args)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        # examples 存在库里是 JSON 字符串，返回前解析成数组——
        # 让前端直接遍历，不必再 JSON.parse 一次（也少一处踩坑的地方）。
        raw = d.get("examples") or ""
        if isinstance(raw, str):
            try:
                d["examples"] = json.loads(raw) if raw.strip() else []
            except (ValueError, TypeError):
                d["examples"] = []
        out.append(d)
    return out


def set_catalog_status(item_id: int, status: str, reviewer: int, note: str = "") -> dict:
    with _conn() as conn:
        conn.execute("UPDATE catalog_items SET status=?, reviewer_id=?, review_note=? WHERE id=?",
                     (status, reviewer, note, item_id))
        conn.commit()
    return {"ok": True, "id": item_id, "status": status}


def touch_catalog(item_id: int) -> None:
    with _conn() as conn:
        conn.execute("UPDATE catalog_items SET uses=uses+1 WHERE id=?", (item_id,))
        conn.commit()


def repo_root() -> Path:
    return REPO_ROOT
