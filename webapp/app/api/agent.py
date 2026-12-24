"""科研智能体 API：任务 / 步骤 / SSE 进度 / 产物 / 实验室目录 / 技能审核。

接口约定与现有代码库一致：成功 ``{"ok": true, ...}``；失败抛 HTTPException。
**所有身份来自 token**（``Depends(current_user)``），请求体里的 user_id 一律忽略。

SSE 口径
--------
``GET /api/agent/tasks/{id}/stream`` 每 700ms 推一次增量，事件只用 ``step`` 与 ``state``
两种：前端不需要理解后端内部状态机，只需要"步骤列表变了"和"任务状态变了"。
断线重连时前端带 ``?after=<最后收到的 step id>``，后端从该 id 之后重发——这就是
"合上电脑再打开，进度还在"的最小实现。
"""

from __future__ import annotations

import json
import shutil
import time
import zipfile
from pathlib import Path

from fastapi import APIRouter, Cookie, Depends, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from .. import (
    accounts,
    agent_catalog,
    agent_collab,
    agent_config,
    agent_files,
    agent_llm,
    agent_memory,
    agent_runner,
    agent_store,
    compute_source,
)
from ..auth_dep import admin_guard, current_user, optional_user
from ..sandbox import driver_status

router = APIRouter(prefix="/api/agent", tags=["agent"])


# ---------------------------------------------------------------------------
# 目录（实验室）
# ---------------------------------------------------------------------------
@router.get("/catalog")
def catalog(kind: str | None = None, discipline: str | None = None, q: str = "",
            user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    items = agent_store.list_catalog(kind=kind, discipline=discipline, q=q, user_id=uid)
    # 用户上传但尚未审核通过的，也要让他自己看见「待审核」
    if uid:
        pending = [dict(r) for r in agent_store.list_catalog(kind=kind, q=q, user_id=uid,
                                                            include_pending=True)
                   if r["status"] != "approved"]
        ids = {i["id"] for i in items}
        items += [p for p in pending if p["id"] not in ids]
    for it in items:
        it["uses"] = it.get("uses") or 0
        try:
            it["manifest"] = json.loads(it.get("manifest") or "{}")
        except ValueError:
            it["manifest"] = {}
        it["installed"] = True
    counts: dict[str, int] = {}
    for it in items:
        counts[it["kind"]] = counts.get(it["kind"], 0) + 1
    return {"ok": True, "items": items, "disciplines": agent_catalog.disciplines_for(items),
            "counts": counts, "total": len(items), "sandbox": driver_status()}


@router.get("/catalog/counts")
def resource_counts(user: dict = Depends(current_user)):
    return {"ok": True, "counts": agent_store.resource_counts(int(user.get("id") or 0))}


@router.get("/catalog/item", include_in_schema=False)
def catalog_item_detail(slug: str, kind: str = "skill", user: dict = Depends(current_user)):
    """单个条目详情：技能返回包内文件清单 + 每个文件的文本预览。

    为什么单独一个接口：列表要 383 张卡片，正文塞进去每次点开都是几 MB；
    用户点开哪张卡片才读哪张的文件，代价是这一层多一次请求。

    slug 先按 slug 查，查不到再按 name 查 —— 实验室卡片用目录名当 slug，
    早期入库的数据里 name 与 slug 不一定相同（researchwrite vs
    nature-proposal-writer），只按一个字段查会出现"卡片在、详情 404"。
    """
    row = None
    for it in agent_store.list_catalog(kind=kind, q="", user_id=0):
        if it.get("slug") == slug or it.get("name") == slug:
            row = it
            break
    if row is None:
        raise HTTPException(404, "条目不存在")

    rec = dict(row)
    try:
        rec["manifest"] = json.loads(rec.get("manifest") or "{}")
    except ValueError:
        rec["manifest"] = {}

    pkg = {"root": "", "total": 0, "bytes": 0, "files": []}
    if kind == "skill":
        md = Path(str(rec.get("manifest", {}).get("path") or ""))
        if not md.exists():
            p = agent_catalog._md_path_by_name(rec.get("slug") or rec.get("name") or "")
            md = Path(p) if p else md
        pkg = agent_catalog.package_files(md)
        rec["md_path"] = str(md) if md.exists() else ""
    return {"ok": True, "item": rec, "package": pkg}


def _must_login(authorization: str | None = Header(default=None),
                kunai_session: str | None = Cookie(default=None)) -> dict:
    """必须已登录（不许匿名）。用于"会写入代码/占用资源"的接口。

    与 ``current_user`` 的区别：后者在本地模式下允许匿名（id=0），
    而上传技能、创建任务这类动作必须挂在一个真实账号下才能追溯。
    """
    user = accounts.resolve_session(
        (authorization.split(None, 1)[1].strip()
         if authorization and authorization.lower().startswith("bearer ") else None)
        or kunai_session)
    if not user:
        raise HTTPException(status_code=401, detail="请先登录后再操作")
    return user


@router.post("/catalog/skills")
async def upload_skill(file: UploadFile = File(...), name: str = Form(""),
                       summary: str = Form(""), user: dict = Depends(_must_login)):
    """上传技能 zip → 进入待审核。解压前做三道检查：体积、文件数、路径穿越。"""
    uid = int(user.get("id") or 0)
    raw = await file.read()
    if len(raw) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="技能包不能超过 8MB")
    slug = (name or Path(file.filename or "skill").stem).strip().replace(" ", "-")[:60]
    dest = agent_catalog.skill_install_dir(uid) / slug
    if dest.exists():
        raise HTTPException(status_code=400, detail=f"技能 {slug} 已存在，请改名或先删除")
    dest.mkdir(parents=True)
    tmp = dest / "_upload.zip"
    tmp.write_bytes(raw)
    try:
        with zipfile.ZipFile(tmp) as z:
            names = z.namelist()
            if len(names) > 400:
                raise ValueError("压缩包内文件过多（>400）")
            for n in names:
                if n.startswith("/") or ".." in Path(n).parts:
                    raise ValueError(f"非法路径：{n}")
                if n.endswith((".exe", ".dll", ".so", ".bat", ".cmd", ".ps1")):
                    raise ValueError(f"不允许携带可执行文件：{n}")
            z.extractall(dest)
    except (zipfile.BadZipFile, ValueError) as exc:
        shutil.rmtree(dest, ignore_errors=True)
        raise HTTPException(status_code=400, detail=f"技能包不合规：{exc}") from exc
    finally:
        tmp.unlink(missing_ok=True)

    md = dest / "SKILL.md"
    if not md.exists():
        shutil.rmtree(dest, ignore_errors=True)
        raise HTTPException(status_code=400, detail="技能包缺 SKILL.md（说明文件）")
    agent_store.upsert_catalog({
        "kind": "skill", "slug": slug, "name": name or slug, "version": "user",
        "discipline": "通用", "category": "上传技能",
        "summary": (summary or md.read_text(encoding="utf-8", errors="ignore").strip()
                    .splitlines()[0][:120]),
        "source": "user", "owner_id": uid, "visibility": "private",
        "status": "pending", "disk_path": str(dest),
        "manifest": {"uploaded_at": time.strftime("%F %T"), "files": len(names)},
    })
    return {"ok": True, "slug": slug, "status": "pending",
            "notice": "已提交，等待管理员审核通过后才会出现在技能列表里"}


@router.get("/catalog/skills/pending")
def pending_skills(user: dict = Depends(admin_guard)):
    """管理员审核队列。"""
    with agent_store._conn() as conn:  # noqa: SLF001
        rows = conn.execute("SELECT * FROM catalog_items WHERE kind='skill' AND status='pending'"
                            " ORDER BY id DESC").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["manifest"] = json.loads(d.get("manifest") or "{}")
        except ValueError:
            d["manifest"] = {}
        txt = ""
        try:
            txt = (Path(d["disk_path"]) / "SKILL.md").read_text(encoding="utf-8",
                                                                errors="ignore")[:4000]
        except OSError:
            pass
        d["skill_md"] = txt
        out.append(d)
    return {"ok": True, "items": out}


class ReviewReq(BaseModel):
    decision: str
    comment: str = ""


@router.post("/catalog/skills/{item_id}/review")
def review_skill(item_id: int, req: ReviewReq, user: dict = Depends(admin_guard)):
    if req.decision not in ("approved", "rejected"):
        raise HTTPException(status_code=400, detail="decision 只能是 approved / rejected")
    agent_store.set_catalog_status(item_id, req.decision, int(user["id"]), req.comment)
    return {"ok": True, "id": item_id, "status": req.decision}


# ---------------------------------------------------------------------------
# 任务
# ---------------------------------------------------------------------------
@router.get("/files")
def files(user: dict = Depends(current_user)):
    return agent_files.listing(int(user.get("id") or 0))


@router.post("/files/inspect")
def inspect_upload(file: UploadFile = File(...), user: dict = Depends(current_user)):
    raw = file.file.read(agent_files.MAX_BYTES + 1)
    return {"ok": True, **agent_files.inspect(file.filename or "", raw)}


@router.post("/files")
def upload_file(file: UploadFile = File(...), choice: str = Form("default"),
                user: dict = Depends(current_user)):
    raw = file.file.read(agent_files.MAX_BYTES + 1)
    item = agent_files.save_choice(int(user.get("id") or 0), file.filename or "", raw, choice)
    return {"ok": True, "item": item}


@router.get("/files/{file_id}/columns")
def table_columns(file_id: str, user: dict = Depends(current_user)):
    from ..analysis_service import _load_df

    path = agent_files.clinical_path(int(user.get("id") or 0), file_id)
    return {"ok": True, "columns": list(_load_df(path, nrows=0).columns.map(str))}


@router.get("/files/{file_id}")
def download_file(file_id: str, original: bool = False, user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    if original:
        name, path = agent_files.original_file(uid, file_id)
    else:
        item, path = agent_files.get(uid, file_id)
        name = item["name"]
    return FileResponse(path, filename=name, media_type="application/octet-stream")


class Material(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    file_id: str = Field(default="", max_length=64)
    text: str = Field(default="", max_length=30000)


class RoiPair(BaseModel):
    image_id: str = Field(pattern=r"^[a-f0-9]{12}$")
    mask_id: str = Field(pattern=r"^[a-f0-9]{12}$")


class ClinicalLink(BaseModel):
    file_id: str = Field(pattern=r"^[a-f0-9]{12}$")
    column: str = Field(min_length=1, max_length=512)
    codes: list[str] = Field(min_length=1, max_length=6)


class TaskReq(BaseModel):
    prompt: str
    title: str = ""
    mode: str = "loop"                 # loop | graph | collab
    model: str = ""
    project_id: int | None = None
    interactive: bool | None = None    # 仅 collab 生效；不传则用配置默认值
    materials: list[Material] = Field(default_factory=list, max_length=12)
    roi_pairs: list[RoiPair] = Field(default_factory=list, max_length=6)
    clinical_link: ClinicalLink | None = None
    use_sample: bool | None = None
    local: bool = False                # 桌面版本地执行（自有 Key + 本地 GPU，不走云算力，不扣费）


def _task_inputs(req: TaskReq, uid: int) -> dict:
    from ..analysis_service import inspect_file

    materials = []
    primary = False
    for item in req.materials:
        name = item.name.strip()
        if not name or bool(item.file_id) == bool(item.text.strip()):
            raise HTTPException(400, "请为每份材料提供名称和一份有效的表格或参考正文")
        if item.file_id:
            info, path = agent_files.get(uid, item.file_id)
            name = info["name"]
            if info["kind"] == "original":
                materials.append({"name": name, "file_id": item.file_id, "role": "original",
                                  "size": info["size"]})
                continue
            if info["kind"] == "reference":
                text = (path.parent / "reference.txt").read_text(encoding="utf-8")
                materials.append({"name": name, "file_id": item.file_id, "role": "reference",
                                  "text": text, "chars": len(text)})
                continue
            main = not primary and info.get("analysis_table", True)
            info = inspect_file(item.file_id, uid)
            materials.append({"name": name, "file_id": item.file_id,
                              "role": "data" if main else "table",
                              "rows": info["rows"], "columns": len(info["columns"])})
            primary = primary or main
        else:
            materials.append({"name": name, "role": "reference", "text": item.text,
                              "chars": len(item.text)})
    # 兼容旧客户端的无附件演示任务。工作台显式传入用户的样例选择。
    sample = req.use_sample if req.use_sample is not None else not materials
    from ..agent_research import requested_pairs, wants_structure

    paired = requested_pairs(req.prompt)
    if paired and not req.roi_pairs:
        raise HTTPException(400, "请先为每个病例选择影像和掩膜")
    if req.roi_pairs and not paired:
        raise HTTPException(400, "请指定需要配对的 ROI 工具")
    inputs = {"materials": materials, "use_sample": bool(
        sample and not primary and not paired and not wants_structure(req.prompt))}
    if paired:
        from kunai_std.tools.imaging.registry import VOLUMES
        from kunai_std.tools.imaging.structure import suffix

        available = {m.get("file_id") for m in materials}
        used = set()
        for pair in req.roi_pairs:
            for fid in (pair.image_id, pair.mask_id):
                if fid not in available or fid in used:
                    raise HTTPException(400, "配对文件必须来自本次任务，每份文件只能选择一次")
                name, _ = agent_files.original_file(uid, fid)
                if suffix(name) not in VOLUMES:
                    raise HTTPException(400, "请选择 .nii 或 .nii.gz 格式的原件")
                used.add(fid)
        inputs["roi_pairs"] = [pair.model_dump() for pair in req.roi_pairs]
    if req.clinical_link:
        from ..agent_research import requested_features

        link = req.clinical_link
        main_id = next((m["file_id"] for m in materials if m["role"] == "data"), None)
        if not paired or not requested_features(req.prompt) or len(link.codes) != len(req.roi_pairs):
            raise HTTPException(400, "请为每组 ROI 特征提取任务填写一个病例编号")
        if link.file_id != main_id:
            raise HTTPException(400, "主分析表已变更，请重新核对病例编号")
        inputs["clinical_link"] = agent_files.match_clinical_rows(uid, main_id, link.column, link.codes)
    return inputs


@router.post("/tasks/roi-check")
def check_roi_inputs(req: TaskReq, user: dict = Depends(current_user)):
    from ..agent_research import check_roi_pairs

    uid = int(user.get("id") or 0)
    inputs = _task_inputs(req, uid)
    if not inputs.get("roi_pairs"):
        raise HTTPException(400, "请先选择需要检查的影像与掩膜")
    rows = check_roi_pairs(uid, req.prompt, inputs)
    return {"ok": True, "valid": all("error" not in row for row in rows), "rows": rows}


@router.post("/tasks")
def create_task(req: TaskReq, user: dict = Depends(current_user)):
    if not (req.prompt or "").strip():
        raise HTTPException(status_code=400, detail="任务描述不能为空")
    if req.mode not in ("loop", "graph", "collab"):
        raise HTTPException(status_code=400, detail="mode 只能是 loop / graph / collab")
    uid = int(user.get("id") or 0)
    if uid and not req.local:
        from .. import membership, user_llm

        # 用自己的大模型 Key 的用户不受额度限制；其余要求会员额度 + 积分 > 0
        # 桌面版本地执行（req.local，自有 Key + 本地 GPU）不消耗云资源，不做余额校验。
        if not user_llm.has_own_key(uid) and membership.balance(uid)["total"] <= 0:
            raise HTTPException(status_code=402, detail=membership.exhausted_message(),
                                headers={"X-Kunai-Purchase": "1"})
    interactive = (agent_config.INTERACTIVE_DEFAULT if req.interactive is None
                   else bool(req.interactive))
    inputs = _task_inputs(req, uid)
    if req.local:
        inputs["local"] = True
    # Use the selected server model for pricing, never a client-supplied discount tier.
    model = agent_llm.default_model(uid) if uid and not req.local else req.model
    task = agent_store.create_task(uid, req.prompt.strip(), req.title, req.mode,
                                   model, req.project_id, interactive=interactive,
                                   inputs=inputs)
    agent_runner.launch(task["id"])
    return {"ok": True, "task": task}


@router.get("/tasks")
def tasks(limit: int = 50, archived: int = 0, user: dict = Depends(current_user)):
    """archived=0 未归档（默认），1 只看已归档。"""
    uid = int(user.get("id") or 0)
    rows = agent_store.list_tasks(uid, max(1, min(int(limit), 500)), archived=bool(archived))
    return {"ok": True, "tasks": rows}


class ArchiveReq(BaseModel):
    archived: bool = True


@router.post("/tasks/{task_id}/archive")
def archive_task(task_id: str, req: ArchiveReq, user: dict = Depends(current_user)):
    task = agent_store.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    _assert_owner(task, user)
    agent_store.set_archived(task_id, req.archived)
    return {"ok": True, "archived": req.archived}


@router.delete("/tasks/{task_id}")
def delete_task(task_id: str, user: dict = Depends(current_user)):
    task = agent_store.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    _assert_owner(task, user)
    if agent_runner.is_running(task_id) or task.get("status") in ("queued", "running"):
        raise HTTPException(status_code=409, detail="任务还在运行，请先暂停再删除")
    agent_store.delete_task(task_id)
    return {"ok": True}


@router.get("/tasks/{task_id}")
def task_detail(task_id: str, user: dict = Depends(current_user)):
    task = agent_store.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    _assert_owner(task, user)
    arts = _task_artifacts(task_id)
    steps = agent_store.steps_view(task_id)
    plan = task.get("plan") or {}
    return {"ok": True, "task": task, "steps": steps, "artifacts": arts,
            "running": agent_runner.is_running(task_id),
            "collaboration": agent_collab.summary(task, plan, steps),
            "feedback": agent_store.feedback_history(task_id, 20)}


def _task_artifacts(task_id: str) -> list[dict]:
    arts = agent_store.artifacts(task_id)
    for a in arts:
        a.pop("path", None)
        a["url"] = f"/api/agent/artifacts/{a['id']}"
    return arts


def _assert_owner(task: dict, user: dict) -> None:
    uid = int(user.get("id") or 0)
    if int(task.get("user_id") or 0) == uid:
        return
    if user.get("role") == "admin":
        return
    raise HTTPException(status_code=403, detail="无权访问该任务")


@router.get("/tasks/{task_id}/report")
def task_report(task_id: str, format: str = "docx", user: dict = Depends(current_user)):
    """一键下载研究任务报告（Word 或独立 HTML）。"""
    task = agent_store.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    _assert_owner(task, user)
    from .. import agent_report

    try:
        path, filename, media = agent_report.build_report(task_id, format)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"报告生成失败：{exc}") from exc
    return FileResponse(path, filename=filename, media_type=media)


@router.post("/tasks/{task_id}/resume")
def resume(task_id: str, user: dict = Depends(current_user)):
    """断点续跑：已完成步骤直接跳过，从失败/中断处继续。"""
    task = agent_store.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    _assert_owner(task, user)
    plan = task.get("plan") or {}
    if task.get("interactive") and not plan.get("confirmed"):
        # 点“继续”本身就是一次确认；补一条 continue 反馈，执行线程才能解除等待点。
        agent_store.add_feedback(task_id, int(user.get("id") or 0),
                                 "用户确认按当前计划继续", "continue")
    started = agent_runner.launch(task_id)
    return {"ok": True, "started": started, "resume_after": task.get("resume_seq")}


class CopyReq(BaseModel):
    """把只读资产复制进任务工作区。

    为什么单独一个接口而不是让智能体自己写文件：智能体改平台的唯一合法路径
    必须是"复制一份到工作区再改"，源目录永远只读。这里把这条规则钉在服务端，
    前端与模型都绕不过去。
    """
    source: str                         # 相对仓库根，或 skills/... 下的路径
    dest: str = ""                      # 工作区内的相对路径；留空放根目录


@router.post("/tasks/{task_id}/copy")
def copy_into_task(task_id: str, req: CopyReq, user: dict = Depends(current_user)):
    task = agent_store.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    _assert_owner(task, user)
    from .. import workspace_io

    try:
        return workspace_io.copy_to_workspace(task_id, req.source, req.dest or None)
    except workspace_io.WorkspaceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class FeedbackReq(BaseModel):
    message: str = ""
    action: str = "replan"            # replan | continue | stop
    auto_resume: bool = True


@router.post("/tasks/{task_id}/feedback")
def feedback(task_id: str, req: FeedbackReq, user: dict = Depends(current_user)):
    """人在回路：提交一条反馈，执行器在下一个步骤边界消费并重规划。

    为什么不在请求里直接改计划：任务可能正在执行某一步，边跑边改会让
    “步骤记录”和“实际执行”对不上。这里只排队，由执行线程在安全点消费。
    """
    task = agent_store.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    _assert_owner(task, user)
    if req.action not in ("replan", "continue", "stop"):
        raise HTTPException(status_code=400, detail="action 只能是 replan / continue / stop")
    if req.action == "replan" and not (req.message or "").strip():
        raise HTTPException(status_code=400, detail="重规划需要填写反馈内容")
    if task.get("status") in ("done", "cancelled"):
        raise HTTPException(status_code=400, detail="任务已结束，请新建任务后再调整路径")

    row = agent_store.add_feedback(task_id, int(user.get("id") or 0),
                                   (req.message or "").strip(), req.action)
    if req.action == "stop":
        agent_runner.request_cancel(task_id)
        agent_store.set_status(task_id, "paused", "用户中止")
        return {"ok": True, "feedback": row, "started": False}

    started = False
    if req.auto_resume and not agent_runner.is_running(task_id):
        started = agent_runner.launch(task_id)
    return {"ok": True, "feedback": row, "started": started,
            "pending": len(agent_store.pending_feedback(task_id))}


@router.get("/tasks/{task_id}/feedback")
def feedback_list(task_id: str, user: dict = Depends(current_user)):
    task = agent_store.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    _assert_owner(task, user)
    return {"ok": True, "items": agent_store.feedback_history(task_id, 100)}


@router.get("/roles")
def collaboration_roles(user: dict = Depends(optional_user)):
    """角色与职责清单；前端直接渲染，不在前端再抄一份文案。"""
    return {"ok": True, "roles": agent_collab.roles(),
            "enabled": agent_config.COLLAB_ENABLED,
            "interactive_default": agent_config.INTERACTIVE_DEFAULT,
            "memory": {"enabled": agent_config.MEMORY_ENABLED,
                       "top_k": agent_config.MEMORY_TOP_K,
                       "min_score": agent_config.MEMORY_MIN_SCORE}}


@router.get("/memories")
def memories(q: str = "", role: str = "", limit: int = 50,
             user: dict = Depends(current_user)):
    """成功经验记忆列表。严格按用户隔离，不返回别人的任务经验。"""
    uid = int(user.get("id") or 0)
    items = agent_memory.list_memories(user_id=uid, q=q, role=role, limit=limit)
    return {"ok": True, "items": items, "stats": agent_memory.stats(uid)}


@router.delete("/memories/{memory_id}")
def delete_memory(memory_id: int, user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    if not agent_memory.delete_memory(memory_id, uid):
        raise HTTPException(status_code=404, detail="记忆不存在或无权删除")
    return {"ok": True, "id": memory_id}


@router.post("/tasks/{task_id}/pause")
def pause(task_id: str, user: dict = Depends(current_user)):
    task = agent_store.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    _assert_owner(task, user)
    agent_runner.request_cancel(task_id)
    agent_store.set_status(task_id, "paused", "用户暂停")
    return {"ok": True}


@router.get("/tasks/{task_id}/replay")
def replay(task_id: str, seq: int, user: dict = Depends(current_user)):
    """单步审计包：这一步的输入哈希、输出、日志切片、耗时、消耗算力。"""
    task = agent_store.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    _assert_owner(task, user)
    st = agent_store.step(task_id, seq)
    if not st:
        raise HTTPException(status_code=404, detail="该步骤不存在")
    return {"ok": True, "step": st, "task": {"id": task["id"], "goal": task["prompt"]}}


@router.get("/tasks/{task_id}/stream")
async def stream(task_id: str, after: int = 0, user: dict = Depends(current_user)):
    """步骤会原地更新。运行结束时同一 id 需要再推送一次。"""
    initial = agent_store.get_task(task_id)
    if not initial:
        raise HTTPException(404, "任务不存在")
    _assert_owner(initial, user)

    def gen():
        seen = {}
        last_state = ""
        deadline = time.time() + 3 * 3600
        while time.time() < deadline:
            task = agent_store.get_task(task_id)
            if not task:
                yield "event: state\ndata: {\"status\":\"missing\"}\n\n"
                return
            changed = False
            for s in agent_store.steps_view(task_id):
                if s["id"] <= after or seen.get(s["id"]) == s:
                    continue
                seen[s["id"]] = s
                changed = True
                yield "event: step\ndata: " + json.dumps(s, ensure_ascii=False) + "\n\n"
            state = (task["status"], task["resume_seq"], task["compute_spent"], task["plan"])
            if changed or state != last_state:
                last_state = state
                yield ("event: state\ndata: " + json.dumps(
                    {"status": task["status"], "resume_seq": task["resume_seq"],
                     "compute_spent": task["compute_spent"], "error": task["error"],
                     "plan": task["plan"], "artifacts": _task_artifacts(task_id)},
                    ensure_ascii=False) + "\n\n")
            if task["status"] in ("done", "failed", "cancelled", "paused", "waiting"):
                yield "event: end\ndata: {}\n\n"
                return
            time.sleep(0.7)
    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


# ---------------------------------------------------------------------------
# 产物
# ---------------------------------------------------------------------------
def _owned_artifact(aid: int, user: dict) -> dict:
    row = agent_store.get_artifact(aid)
    if not row:
        raise HTTPException(status_code=404, detail="产物不存在")
    task = agent_store.get_task(row["task_id"])
    if not task:
        raise HTTPException(404, "任务不存在")
    _assert_owner(task, user)
    return row


@router.get("/artifacts/{aid}")
def artifact(aid: int, download: int = 0, user: dict = Depends(current_user)):
    row = _owned_artifact(aid, user)
    path = Path(row["path"])
    if not path.exists():
        raise HTTPException(status_code=410, detail="产物文件已被清理")
    if download or row["mime"] == "application/octet-stream":
        return FileResponse(path, filename=row["name"], media_type=row["mime"] or None)
    return FileResponse(path, media_type=row["mime"] or None, filename=row["name"],
                        content_disposition_type="inline")


@router.get("/artifacts/{aid}/versions")
def artifact_versions(aid: int, user: dict = Depends(current_user)):
    row = _owned_artifact(aid, user)
    return {"ok": True, "versions": agent_store.artifact_versions(row["task_id"], row["name"])}


@router.get("/artifacts/{aid}/text")
def artifact_text(aid: int, user: dict = Depends(current_user)):
    """文本类产物的内容（代码 / tex / json / log）。超过 400KB 截断，避免拖垮浏览器。"""
    row = _owned_artifact(aid, user)
    p = Path(row["path"])
    if not p.exists():
        raise HTTPException(status_code=410, detail="产物文件已被清理")
    if p.stat().st_size > 2 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="文件过大，请下载查看")
    try:
        return {"ok": True, "text": p.read_text(encoding="utf-8", errors="replace")[:400_000]}
    except OSError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# 环境信息（实验室顶部/健康检查用）
# ---------------------------------------------------------------------------
@router.get("/env")
def env(user: dict = Depends(optional_user)):
    """环境与沙箱信息：只含公开配置，登录前也允许读（工作台首屏要用）。"""
    import os
    import sys

    from .. import membership

    uid = int(user.get("id") or 0)
    vip_ai = bool(uid and membership.balance(uid)["vip_ai"])
    llm = agent_llm.status(uid)
    return {"ok": True, "sandbox": driver_status(),
            "require_login": os.getenv("KUNAI_REQUIRE_LOGIN", "0"),
            "python": sys.version.split()[0],
            "llm": {**llm, "vip_ai": vip_ai}, "model": llm["model"],
            # 算力统一来自 AutoDL 租用（GPU 侧），未配置时任务退回本机 CPU
            "compute": compute_source.status(),
            "plans": accounts.PLANS}
