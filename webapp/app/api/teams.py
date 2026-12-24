"""课题组席位 API。

公开/自助：
  GET    /api/teams/me                      我所在的课题组（含成员、席位）
  POST   /api/teams/{id}/members            所有者加成员（受席位数限制）
  DELETE /api/teams/{id}/members/{user_id}  所有者移出成员
管理后台（admin_guard）：
  GET    /api/teams                         全部课题组
  POST   /api/teams                         新建课题组（名称、所有者、席位数）
  PATCH  /api/teams/{id}                    改组名 / 席位扩容
  DELETE /api/teams/{id}                    删除课题组
  POST   /api/teams/{id}/members            管理员也可加成员
  DELETE /api/teams/{id}/members/{user_id}  管理员也可移出成员
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import teams
from ..auth_dep import admin_guard, current_user, public_user

router = APIRouter(prefix="/api/teams", tags=["teams"])


class TeamReq(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    owner_id: int = Field(gt=0)
    seats: int = Field(default=1, ge=1, le=1000)


class TeamPatch(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    seats: int | None = Field(default=None, ge=1, le=1000)


class MemberReq(BaseModel):
    user_id: int = Field(gt=0)


def _run(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _can_manage(user: dict, team_id: int) -> bool:
    """管理员，或该组所有者。"""
    if user.get("is_admin") or user.get("role") == "admin":
        return True
    uid = int(user.get("id") or 0)
    t = teams.team_detail(team_id)
    return bool(uid and int(t["owner_id"]) == uid)


@router.get("/me")
def my_team(user: dict = Depends(public_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        return {"ok": True, "team": None}
    return {"ok": True, "team": teams.my_team(uid)}


@router.get("")
def list_teams(admin: dict = Depends(admin_guard)):
    return {"ok": True, "teams": teams.list_teams()}


@router.post("")
def create_team(req: TeamReq, admin: dict = Depends(admin_guard)):
    return {"ok": True, "team": _run(teams.create_team, req.name, req.owner_id,
                                     req.seats, int(admin["id"]))}


@router.patch("/{team_id}")
def patch_team(team_id: int, req: TeamPatch, admin: dict = Depends(admin_guard)):
    return {"ok": True, "team": _run(teams.update_team, team_id,
                                     name=req.name, seats=req.seats)}


@router.delete("/{team_id}")
def delete_team(team_id: int, admin: dict = Depends(admin_guard)):
    return {"ok": True, "deleted": _run(teams.delete_team, team_id)}


@router.post("/{team_id}/members")
def add_member(team_id: int, req: MemberReq, user: dict = Depends(current_user)):
    if not _can_manage(user, team_id):
        raise HTTPException(status_code=403, detail="只有课题组所有者或管理员可以添加成员")
    return {"ok": True, "team": _run(teams.add_member, team_id, req.user_id)}


@router.delete("/{team_id}/members/{user_id}")
def remove_member(team_id: int, user_id: int, user: dict = Depends(current_user)):
    if not _can_manage(user, team_id):
        raise HTTPException(status_code=403, detail="只有课题组所有者或管理员可以移出成员")
    return {"ok": True, "team": _run(teams.remove_member, team_id, user_id)}
