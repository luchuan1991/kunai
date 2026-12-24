"""科研工作台的云端同步：科研问答对话 + 研究任务对话流分组。

以前这两样只存在浏览器 localStorage 里，换一台电脑登录同一账号就看不到历史。
现在落到账号库（与 users 同库），按 user_id 隔离，同一账号在任何设备登录都能看到：

* ``studio_qa_convs``：一条科研问答对话（标题、时间、问答轮次 JSON）；
* ``studio_flows``：一个研究任务对话流（标题、时间、包含的任务 id 列表）；
* ``studio_state``：当前选中的对话 / 对话流 id。

写入都按 user_id 过滤，接口层只认当前登录用户，不接收任何 user_id 参数。
"""
from __future__ import annotations

import json
import time
from contextlib import closing

from . import accounts

SCHEMA = """
CREATE TABLE IF NOT EXISTS studio_qa_convs (
    user_id    INTEGER NOT NULL,
    conv_id    TEXT NOT NULL,
    title      TEXT NOT NULL DEFAULT '',
    ts         REAL NOT NULL DEFAULT 0,
    rows       TEXT NOT NULL DEFAULT '[]',
    updated_at REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, conv_id)
);
CREATE TABLE IF NOT EXISTS studio_flows (
    user_id    INTEGER NOT NULL,
    flow_id    TEXT NOT NULL,
    title      TEXT NOT NULL DEFAULT '',
    ts         REAL NOT NULL DEFAULT 0,
    task_ids   TEXT NOT NULL DEFAULT '[]',
    updated_at REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, flow_id)
);
CREATE TABLE IF NOT EXISTS studio_state (
    user_id    INTEGER PRIMARY KEY,
    qa_cur     TEXT NOT NULL DEFAULT '',
    flow_cur   TEXT NOT NULL DEFAULT '',
    updated_at REAL NOT NULL DEFAULT 0
);
"""

MAX_QA_CONVS = 50
MAX_QA_ROWS = 60
MAX_FLOWS = 100
MAX_ROW_CHARS = 120_000


def init_db() -> None:
    with closing(accounts._conn()) as conn, conn:
        conn.executescript(SCHEMA)


def _clean_rows(rows) -> list[dict]:
    out: list[dict] = []
    if not isinstance(rows, list):
        return out
    for r in rows[-MAX_QA_ROWS:]:
        if not isinstance(r, dict):
            continue
        files = r.get("files")
        files = [str(x)[:200] for x in files[:30]] if isinstance(files, list) else []
        try:
            ts = float(r.get("ts") or 0)
        except (TypeError, ValueError):
            ts = 0.0
        out.append({"q": str(r.get("q") or "")[:8000], "a": str(r.get("a") or "")[:MAX_ROW_CHARS],
                    "files": files, "ts": ts})
    return out


def _clean_id(value: str) -> str:
    return str(value or "").strip()[:64]


# ---------------------------------------------------------------------------
# 科研问答对话
# ---------------------------------------------------------------------------
def qa_list(user_id: int) -> dict:
    with closing(accounts._conn()) as conn:
        rows = conn.execute(
            "SELECT conv_id, title, ts, rows FROM studio_qa_convs WHERE user_id=?"
            " ORDER BY ts DESC, updated_at DESC", (int(user_id),)).fetchall()
        state = conn.execute("SELECT qa_cur FROM studio_state WHERE user_id=?",
                             (int(user_id),)).fetchone()
    convs = []
    for r in rows:
        try:
            parsed = json.loads(r["rows"] or "[]")
        except ValueError:
            parsed = []
        convs.append({"id": r["conv_id"], "title": r["title"], "ts": float(r["ts"] or 0),
                      "rows": parsed if isinstance(parsed, list) else []})
    cur = str(state["qa_cur"]) if state else ""
    if cur and not any(c["id"] == cur for c in convs):
        cur = ""
    return {"cur": cur, "convs": convs}


def qa_save(user_id: int, conv_id: str, title: str, ts: float, rows) -> None:
    conv_id = _clean_id(conv_id)
    if not conv_id:
        raise ValueError("对话 id 不能为空")
    clean = _clean_rows(rows)
    if not clean:
        qa_delete(user_id, conv_id)
        return
    now = time.time()
    try:
        ts = float(ts or 0)
    except (TypeError, ValueError):
        ts = 0.0
    with closing(accounts._conn()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "INSERT INTO studio_qa_convs(user_id,conv_id,title,ts,rows,updated_at)"
            " VALUES(?,?,?,?,?,?) ON CONFLICT(user_id,conv_id) DO UPDATE SET"
            " title=excluded.title, ts=excluded.ts, rows=excluded.rows,"
            " updated_at=excluded.updated_at",
            (int(user_id), conv_id, str(title or "")[:120], ts or now,
             json.dumps(clean, ensure_ascii=False), now))
        # 只保留最近的 MAX_QA_CONVS 条对话
        conn.execute(
            "DELETE FROM studio_qa_convs WHERE user_id=? AND conv_id NOT IN"
            " (SELECT conv_id FROM studio_qa_convs WHERE user_id=?"
            "  ORDER BY ts DESC, updated_at DESC LIMIT ?)",
            (int(user_id), int(user_id), MAX_QA_CONVS))


def qa_delete(user_id: int, conv_id: str) -> None:
    conv_id = _clean_id(conv_id)
    with closing(accounts._conn()) as conn, conn:
        conn.execute("DELETE FROM studio_qa_convs WHERE user_id=? AND conv_id=?",
                     (int(user_id), conv_id))
        conn.execute(
            "UPDATE studio_state SET qa_cur='', updated_at=? WHERE user_id=? AND qa_cur=?",
            (time.time(), int(user_id), conv_id))


def qa_set_cur(user_id: int, cur: str) -> None:
    cur = _clean_id(cur)
    with closing(accounts._conn()) as conn, conn:
        conn.execute(
            "INSERT INTO studio_state(user_id,qa_cur,updated_at) VALUES(?,?,?)"
            " ON CONFLICT(user_id) DO UPDATE SET qa_cur=excluded.qa_cur,"
            " updated_at=excluded.updated_at",
            (int(user_id), cur, time.time()))


def qa_import(user_id: int, cur: str, convs) -> int:
    """把本机 localStorage 里已有的对话补传到服务器（只补服务器没有的 id）。"""
    n = 0
    if not isinstance(convs, list):
        return 0
    existing = {c["id"] for c in qa_list(user_id)["convs"]}
    for c in convs[:MAX_QA_CONVS]:
        if not isinstance(c, dict):
            continue
        cid = _clean_id(c.get("id"))
        if not cid or cid in existing:
            continue
        qa_save(user_id, cid, str(c.get("title") or ""), c.get("ts") or 0, c.get("rows") or [])
        n += 1
    if cur:
        qa_set_cur(user_id, cur)
    return n


# ---------------------------------------------------------------------------
# 研究任务对话流
# ---------------------------------------------------------------------------
def flows_get(user_id: int) -> dict:
    with closing(accounts._conn()) as conn:
        rows = conn.execute(
            "SELECT flow_id, title, ts, task_ids FROM studio_flows WHERE user_id=?"
            " ORDER BY ts DESC, updated_at DESC", (int(user_id),)).fetchall()
        state = conn.execute("SELECT flow_cur FROM studio_state WHERE user_id=?",
                             (int(user_id),)).fetchone()
    flows = []
    for r in rows:
        try:
            ids = json.loads(r["task_ids"] or "[]")
        except ValueError:
            ids = []
        flows.append({"id": r["flow_id"], "title": r["title"], "ts": float(r["ts"] or 0),
                      "taskIds": [str(x) for x in ids] if isinstance(ids, list) else []})
    cur = str(state["flow_cur"]) if state else ""
    if cur and not any(f["id"] == cur for f in flows):
        cur = ""
    return {"cur": cur, "flows": flows}


def flows_put(user_id: int, cur: str, flows) -> int:
    """整体替换该账号的对话流分组（列表很小：只有标题与任务 id）。"""
    clean: list[dict] = []
    if isinstance(flows, list):
        for f in flows[:MAX_FLOWS]:
            if not isinstance(f, dict):
                continue
            fid = _clean_id(f.get("id"))
            ids = f.get("taskIds") if isinstance(f.get("taskIds"), list) else f.get("task_ids")
            ids = [str(x)[:64] for x in (ids or []) if x][:500]
            if not fid or not ids:
                continue
            try:
                ts = float(f.get("ts") or 0)
            except (TypeError, ValueError):
                ts = 0.0
            clean.append({"id": fid, "title": str(f.get("title") or "")[:120], "ts": ts,
                          "taskIds": list(dict.fromkeys(ids))})
    clean.sort(key=lambda x: x["ts"], reverse=True)
    clean = clean[:MAX_FLOWS]
    cur = _clean_id(cur)
    if cur and not any(f["id"] == cur for f in clean):
        cur = ""
    now = time.time()
    with closing(accounts._conn()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM studio_flows WHERE user_id=?", (int(user_id),))
        for f in clean:
            conn.execute(
                "INSERT INTO studio_flows(user_id,flow_id,title,ts,task_ids,updated_at)"
                " VALUES(?,?,?,?,?,?)",
                (int(user_id), f["id"], f["title"], f["ts"] or now,
                 json.dumps(f["taskIds"], ensure_ascii=False), now))
        conn.execute(
            "INSERT INTO studio_state(user_id,flow_cur,updated_at) VALUES(?,?,?)"
            " ON CONFLICT(user_id) DO UPDATE SET flow_cur=excluded.flow_cur,"
            " updated_at=excluded.updated_at", (int(user_id), cur, now))
    return len(clean)
