"""课题组席位（团队）服务。

一个课题组 = 一个所有者（通常是导师账号）+ 若干成员，购买 N 个席位。
成员归属课题组后，可共享所有者当前生效会员卡的平台 AI 额度与并发权益；
充值与开卡仍由管理员在会员/积分接口完成，本模块只管"谁在同一个组里"。

权限：
* 管理员可建组、改组名/席位数、删组、加/移成员（任意组）。
* 组所有者可在席位上限内加/移成员，并查看本组成员与席位使用情况。
* 普通成员只能查看自己所在组。
"""
from __future__ import annotations

import time
from typing import Any

from . import accounts

SCHEMA = """
CREATE TABLE IF NOT EXISTS teams (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    owner_id    INTEGER NOT NULL,
    seats       INTEGER NOT NULL DEFAULT 1,
    created_at  REAL NOT NULL,
    created_by  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS team_members (
    team_id   INTEGER NOT NULL,
    user_id   INTEGER NOT NULL,
    role      TEXT NOT NULL DEFAULT 'member',
    joined_at REAL NOT NULL,
    PRIMARY KEY (team_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_team_members_user ON team_members(user_id);
"""


def _ensure(conn) -> None:
    conn.executescript(SCHEMA)


def _now() -> float:
    return time.time()


def _user_brief(uid: int) -> dict[str, Any]:
    u = accounts.get_user(uid)
    if not u:
        return {"id": uid, "name": "", "email": "", "missing": True}
    d = dict(u)
    return {"id": uid, "name": d.get("name") or d.get("username") or "",
            "email": d.get("email") or "", "username": d.get("username") or ""}


def _team_row(row) -> dict[str, Any]:
    return {"id": int(row["id"]), "name": row["name"], "owner_id": int(row["owner_id"]),
            "seats": int(row["seats"]), "created_at": float(row["created_at"])}


def _members(conn, team_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT user_id, role, joined_at FROM team_members WHERE team_id=? ORDER BY role, joined_at",
        (team_id,)).fetchall()
    out = []
    for r in rows:
        b = _user_brief(int(r["user_id"]))
        out.append({**b, "role": r["role"], "joined_at": float(r["joined_at"])})
    return out


def create_team(name: str, owner_id: int, seats: int = 1, admin_id: int = 0) -> dict[str, Any]:
    name = (name or "").strip()
    if not name:
        raise ValueError("课题组名称不能为空")
    seats = int(seats or 0)
    if seats < 1 or seats > 1000:
        raise ValueError("席位数需在 1–1000 之间")
    if not accounts.get_user(int(owner_id)):
        raise ValueError("所有者账号不存在")
    with accounts._conn() as conn:  # noqa: SLF001
        _ensure(conn)
        dup = conn.execute("SELECT 1 FROM team_members WHERE user_id=?", (int(owner_id),)).fetchone()
        if dup:
            raise ValueError("该用户已属于其他课题组，请先移出")
        cur = conn.execute(
            "INSERT INTO teams(name,owner_id,seats,created_at,created_by) VALUES(?,?,?,?,?)",
            (name, int(owner_id), seats, _now(), int(admin_id)))
        tid = int(cur.lastrowid)
        conn.execute("INSERT INTO team_members(team_id,user_id,role,joined_at) VALUES(?,?,?,?)",
                     (tid, int(owner_id), "owner", _now()))
        conn.commit()
        row = conn.execute("SELECT * FROM teams WHERE id=?", (tid,)).fetchone()
        return {**_team_row(row), "members": _members(conn, tid), "used": 1}


def _require_team(conn, team_id: int):
    row = conn.execute("SELECT * FROM teams WHERE id=?", (int(team_id),)).fetchone()
    if not row:
        raise ValueError("课题组不存在")
    return row


def list_teams() -> list[dict[str, Any]]:
    with accounts._conn() as conn:  # noqa: SLF001
        _ensure(conn)
        rows = conn.execute("SELECT * FROM teams ORDER BY id DESC").fetchall()
        out = []
        for row in rows:
            t = _team_row(row)
            mem = _members(conn, t["id"])
            t["members"] = mem
            t["used"] = len(mem)
            t["owner"] = _user_brief(t["owner_id"])
            out.append(t)
        return out


def team_detail(team_id: int) -> dict[str, Any]:
    with accounts._conn() as conn:  # noqa: SLF001
        _ensure(conn)
        row = _require_team(conn, team_id)
        t = _team_row(row)
        mem = _members(conn, t["id"])
        return {**t, "members": mem, "used": len(mem), "owner": _user_brief(t["owner_id"])}


def my_team(user_id: int) -> dict[str, Any] | None:
    with accounts._conn() as conn:  # noqa: SLF001
        _ensure(conn)
        row = conn.execute(
            "SELECT t.*, m.role FROM teams t JOIN team_members m ON m.team_id=t.id"
            " WHERE m.user_id=? ORDER BY t.id LIMIT 1", (int(user_id),)).fetchone()
        if not row:
            return None
        t = _team_row(row)
        mem = _members(conn, t["id"])
        return {**t, "role": row["role"], "members": mem, "used": len(mem),
                "owner": _user_brief(t["owner_id"])}


def update_team(team_id: int, *, name: str | None = None, seats: int | None = None) -> dict[str, Any]:
    with accounts._conn() as conn:  # noqa: SLF001
        _ensure(conn)
        row = _require_team(conn, team_id)
        new_name = row["name"] if name is None else (name or "").strip()
        if not new_name:
            raise ValueError("课题组名称不能为空")
        new_seats = int(row["seats"] if seats is None else seats)
        used = conn.execute("SELECT COUNT(*) n FROM team_members WHERE team_id=?",
                            (int(team_id),)).fetchone()["n"]
        if new_seats < 1 or new_seats > 1000:
            raise ValueError("席位数需在 1–1000 之间")
        if new_seats < int(used):
            raise ValueError(f"席位数不能少于当前成员数 {used}")
        conn.execute("UPDATE teams SET name=?, seats=? WHERE id=?",
                     (new_name, new_seats, int(team_id)))
        conn.commit()
    return team_detail(team_id)


def add_member(team_id: int, user_id: int) -> dict[str, Any]:
    uid = int(user_id)
    if not accounts.get_user(uid):
        raise ValueError("用户不存在")
    with accounts._conn() as conn:  # noqa: SLF001
        _ensure(conn)
        row = _require_team(conn, team_id)
        if conn.execute("SELECT 1 FROM team_members WHERE team_id=? AND user_id=?",
                        (int(team_id), uid)).fetchone():
            raise ValueError("该用户已在课题组中")
        other = conn.execute(
            "SELECT t.name FROM teams t JOIN team_members m ON m.team_id=t.id WHERE m.user_id=?",
            (uid,)).fetchone()
        if other:
            raise ValueError(f"该用户已属于课题组「{other['name']}」，请先移出")
        used = conn.execute("SELECT COUNT(*) n FROM team_members WHERE team_id=?",
                            (int(team_id),)).fetchone()["n"]
        if int(used) >= int(row["seats"]):
            raise ValueError(f"席位已满（{used}/{row['seats']}），请先扩容")
        conn.execute("INSERT INTO team_members(team_id,user_id,role,joined_at) VALUES(?,?,?,?)",
                     (int(team_id), uid, "member", _now()))
        conn.commit()
    return team_detail(team_id)


def remove_member(team_id: int, user_id: int) -> dict[str, Any]:
    uid = int(user_id)
    with accounts._conn() as conn:  # noqa: SLF001
        _ensure(conn)
        row = _require_team(conn, team_id)
        if int(row["owner_id"]) == uid:
            raise ValueError("不能移出课题组所有者；请先转让或删除课题组")
        cur = conn.execute("DELETE FROM team_members WHERE team_id=? AND user_id=?",
                           (int(team_id), uid))
        if not cur.rowcount:
            raise ValueError("该用户不在课题组中")
        conn.commit()
    return team_detail(team_id)


def delete_team(team_id: int) -> bool:
    with accounts._conn() as conn:  # noqa: SLF001
        _ensure(conn)
        _require_team(conn, team_id)
        conn.execute("DELETE FROM team_members WHERE team_id=?", (int(team_id),))
        conn.execute("DELETE FROM teams WHERE id=?", (int(team_id),))
        conn.commit()
    return True


def owner_team(user_id: int) -> dict[str, Any] | None:
    with accounts._conn() as conn:  # noqa: SLF001
        _ensure(conn)
        row = conn.execute("SELECT * FROM teams WHERE owner_id=? ORDER BY id LIMIT 1",
                           (int(user_id),)).fetchone()
        return _team_row(row) if row else None
