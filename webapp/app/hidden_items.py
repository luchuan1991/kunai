"""管理员隐藏的内置内容：研究方案、论文、数据集、统计方法、图表、模板、素材和技能。

内置卡片来自代码和目录文件，直接删文件会在升级后回来，也无法恢复。
这里只记「哪个模块的哪一条被谁隐藏」，各模块列出内容时按记录过滤，管理员可随时恢复。
"""
from __future__ import annotations

import re
import time

from . import accounts

#: 模块编号 → 中文名。只接受这里列出的模块，避免任意字符串写进库。
SCOPES = {
    "projects": "研究方案",
    "papers": "经典论文参考",
    "datasets": "数据集",
    "stats": "临床统计",
    "figures": "数据作图",
    "templates": "科研模板",
    "assets": "科研素材库",
    "skills": "技能市场",
    "tools": "批处理工具",
}

MAX_BATCH = 500
_ITEM_ID = re.compile(r"^[\w.:/@+\-一-鿿]{1,200}$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS hidden_items (
    scope      TEXT NOT NULL,
    item_id    TEXT NOT NULL,
    title      TEXT NOT NULL DEFAULT '',
    hidden_by  INTEGER NOT NULL,
    hidden_at  REAL NOT NULL,
    PRIMARY KEY (scope, item_id)
);
"""


def _conn():
    conn = accounts._conn()  # noqa: SLF001 —— 同域模块，共用账号库
    conn.executescript(SCHEMA)
    return conn


def _clean(scope: str, ids: list[str]) -> list[str]:
    if scope not in SCOPES:
        raise ValueError("不支持的模块：" + str(scope))
    out = list(dict.fromkeys(str(i).strip() for i in ids if str(i).strip()))
    if not out:
        raise ValueError("请至少选择一项")
    if len(out) > MAX_BATCH:
        raise ValueError(f"一次最多处理 {MAX_BATCH} 项")
    bad = [i for i in out if not _ITEM_ID.match(i)]
    if bad:
        raise ValueError("内容编号无效：" + bad[0][:40])
    return out


def hide(scope: str, ids: list[str], titles: dict[str, str] | None, admin_id: int) -> int:
    items = _clean(scope, ids)
    titles = titles or {}
    now = time.time()
    with _conn() as conn:
        conn.executemany(
            "INSERT INTO hidden_items(scope,item_id,title,hidden_by,hidden_at) VALUES(?,?,?,?,?)"
            " ON CONFLICT(scope,item_id) DO UPDATE SET title=excluded.title,"
            " hidden_by=excluded.hidden_by, hidden_at=excluded.hidden_at",
            [(scope, i, str(titles.get(i) or "")[:200], int(admin_id), now) for i in items])
        conn.commit()
    return len(items)


def restore(scope: str, ids: list[str]) -> int:
    items = _clean(scope, ids)
    with _conn() as conn:
        cur = conn.executemany("DELETE FROM hidden_items WHERE scope=? AND item_id=?",
                               [(scope, i) for i in items])
        conn.commit()
        return cur.rowcount


def hidden_ids() -> dict[str, list[str]]:
    """各模块被隐藏的编号，给前端过滤用。"""
    out: dict[str, list[str]] = {k: [] for k in SCOPES}
    with _conn() as conn:
        for row in conn.execute("SELECT scope,item_id FROM hidden_items ORDER BY hidden_at"):
            if row["scope"] in out:
                out[row["scope"]].append(row["item_id"])
    return out


def drop(scope: str, rows: list, key: str = "id") -> list:
    """去掉被隐藏的条目。读库失败时原样返回，不能因此让整个目录打不开。"""
    try:
        with _conn() as conn:
            gone = {r["item_id"] for r in conn.execute(
                "SELECT item_id FROM hidden_items WHERE scope=?", (scope,))}
    except Exception:  # noqa: BLE001
        return list(rows)
    return [r for r in rows if str(r.get(key, "")) not in gone] if gone else list(rows)


def is_hidden(scope: str, item_id: str) -> bool:
    with _conn() as conn:
        return conn.execute("SELECT 1 FROM hidden_items WHERE scope=? AND item_id=?",
                            (scope, str(item_id))).fetchone() is not None


def records() -> list[dict]:
    """管理员查看的完整记录（含隐藏人和时间），用于恢复。"""
    with _conn() as conn:
        rows = conn.execute(
            "SELECT h.scope,h.item_id,h.title,h.hidden_by,h.hidden_at,u.nickname"
            " FROM hidden_items h LEFT JOIN users u ON u.id=h.hidden_by"
            " ORDER BY h.hidden_at DESC").fetchall()
    return [{"scope": r["scope"], "scope_name": SCOPES.get(r["scope"], r["scope"]),
             "id": r["item_id"], "title": r["title"], "hidden_at": r["hidden_at"],
             "hidden_by": r["nickname"] or ("用户 " + str(r["hidden_by"]))} for r in rows]
