"""课题项目管理 API 路由（FastAPI）。

端点：建课题 / 列表 / 详情 / 更新 / 删除 / 阶段增改 / 运行挂载 / 进度汇总。
响应沿用代码库约定（成功含 ``ok: true``，失败抛 HTTPException，错误信息中文）。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Depends
from ..auth_dep import current_user
from pydantic import BaseModel, Field

from ..projects import ProjectStore

router = APIRouter(prefix="/api/projects", tags=["projects"])

store = ProjectStore()


# ---------------------------------------------------------------------------
# 请求模型（字段级校验下沉到 store 层，与现有 workbench 风格一致）
# ---------------------------------------------------------------------------
class ProjectCreate(BaseModel):
    name: str
    goal: str = ""
    cohort: dict = Field(default_factory=dict)
    members: list = Field(default_factory=list)
    stages: list = Field(default_factory=list)


class ProjectUpdate(BaseModel):
    name: str | None = None
    goal: str | None = None
    cohort: dict | None = None
    members: list | None = None
    status: str | None = None


class StageCreate(BaseModel):
    name: str
    order: int = 0
    note: str = ""
    mounts: list = Field(default_factory=list)


class StageUpdate(BaseModel):
    name: str | None = None
    order: int | None = None
    note: str | None = None
    status: str | None = None
    mounts: list | None = None


class RunMountRequest(BaseModel):
    mount_index: int | None = None
    task_id: str | None = None


class SkillMountRequest(BaseModel):
    mount_index: int = 0
    goal: str = ""
    material: str = ""


def _not_found(exc: LookupError) -> HTTPException:
    return HTTPException(status_code=404, detail=str(exc))


def _conflict(exc: ValueError) -> HTTPException:
    return HTTPException(status_code=409, detail=str(exc))


def _own(user: dict) -> tuple[int, bool]:
    """从会话取 (uid, is_admin)。

    管理员看全部课题、匿名（本地单机 uid=0）也是 0，
    两种情况下 ``uid=0`` 恰好都表示"能看 owner_id=0 的那批"，
    所以管理员必须单独走 is_admin 分支，不能只靠 uid。
    """
    uid = int((user or {}).get("id") or 0)
    return uid, bool((user or {}).get("is_admin"))



@router.post("", status_code=201)
async def create_project(data: ProjectCreate, user: dict = Depends(current_user)):
    uid, _ = _own(user)
    try:
        project = store.create(data.model_dump(), owner_id=uid)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"ok": True, "project": project}


@router.get("")
async def list_projects(user: dict = Depends(current_user)):
    # 必须带 current_user：之前没有依赖，strict 模式下会被中间件挡住，
    # normal 模式下则会把**所有人**的课题都列出来。
    uid, adm = _own(user)
    projects = store.list(uid, adm)
    return {"ok": True, "projects": projects, "total": len(projects)}


@router.get("/{pid}")
async def get_project(pid: str, user: dict = Depends(current_user)):
    uid, adm = _own(user)
    try:
        project = store.get(pid, uid, adm)
        progress = store.progress(pid, uid, adm)
    except LookupError as exc:
        raise _not_found(exc) from exc
    return {"ok": True, "project": project, "progress": progress}


@router.patch("/{pid}")
async def update_project(pid: str, data: ProjectUpdate, user: dict = Depends(current_user)):
    uid, adm = _own(user)
    try:
        project = store.update(pid, data.model_dump(exclude_unset=True), uid, adm)
    except LookupError as exc:
        raise _not_found(exc) from exc
    except ValueError as exc:
        raise _conflict(exc) from exc
    return {"ok": True, "project": project}


@router.delete("/{pid}")
async def delete_project(pid: str, user: dict = Depends(current_user)):
    uid, adm = _own(user)
    try:
        store.delete(pid, uid, adm)
    except LookupError as exc:
        raise _not_found(exc) from exc
    return {"ok": True, "deleted": pid}


@router.post("/{pid}/stages", status_code=201)
async def add_stage(pid: str, data: StageCreate, user: dict = Depends(current_user)):
    uid, adm = _own(user)
    try:
        project = store.add_stage(pid, data.model_dump(), uid, adm)
    except LookupError as exc:
        raise _not_found(exc) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"ok": True, "project": project}


@router.patch("/{pid}/stages/{sid}")
async def update_stage(pid: str, sid: str, data: StageUpdate, user: dict = Depends(current_user)):
    uid, adm = _own(user)
    try:
        project = store.update_stage(pid, sid, data.model_dump(exclude_unset=True), uid, adm)
    except LookupError as exc:
        raise _not_found(exc) from exc
    except ValueError as exc:
        raise _conflict(exc) from exc
    return {"ok": True, "project": project}


@router.post("/{pid}/stages/{sid}/run")
async def run_mount(pid: str, sid: str, data: RunMountRequest, user: dict = Depends(current_user)):
    uid, adm = _own(user)
    try:
        manifest = store.run_analysis_mount(
            pid, sid,
            mount_index=data.mount_index if data.mount_index is not None else 0,
            task_id=data.task_id, uid=uid, is_admin=adm,
        )
        project = store.get(pid, uid, adm)
    except LookupError as exc:
        raise _not_found(exc) from exc
    except ValueError as exc:
        raise _conflict(exc) from exc
    return {"ok": True, "manifest": manifest, "project": store._summary(project)}


@router.post("/{pid}/stages/{sid}/skill")
async def skill_mount_command(pid: str, sid: str, data: SkillMountRequest, user: dict = Depends(current_user)):
    """为 skill 挂载点生成 WorkBuddy 调用指令 / 深链（后端不执行）。"""
    uid, adm = _own(user)
    try:
        command = store.skill_command(pid, sid, data.mount_index, data.goal, data.material,
                                      uid, adm)
    except LookupError as exc:
        raise _not_found(exc) from exc
    except ValueError as exc:
        raise _conflict(exc) from exc
    return {"ok": True, **command}


@router.get("/{pid}/progress")
async def project_progress(pid: str, user: dict = Depends(current_user)):
    uid, adm = _own(user)
    try:
        progress = store.progress(pid, uid, adm)
    except LookupError as exc:
        raise _not_found(exc) from exc
    return {"ok": True, "progress": progress}
