"""算力接入 API：配置 AutoDL / 查状态 / 出选型建议。

三条路径对应界面上的一张卡（自上而下）：

| 路径 | 回答 |
|---|---|
| ``GET /status`` | 现在能不能用云、本机什么水平、这几类任务会走哪条路 |
| ``POST /setup`` | 填 token 后**立刻回连**，把「配好了」和「配错了」分开 |
| ``POST /advice`` | 这份数据 + 这个方案，该买什么机器、装什么环境 |

设计约束：**不返回乐观的空壳**。没配凭证时 ``status`` 的 ``providers`` 是空数组、
``next`` 明确说下一步做什么；``advice`` 的每个数字都带 ``assumptions``。
用户第一次点进来就该知道「现在缺什么」，而不是点三次才发现跑不了。
"""
from __future__ import annotations

import json
import math
import shutil
import uuid
from pathlib import Path
from typing import Any
from zipfile import BadZipFile, ZipFile

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from ..auth_dep import current_user
from pydantic import BaseModel, Field

from .. import compute_service

router = APIRouter(prefix="/api/compute", tags=["compute"])


class SetupRequest(BaseModel):
    provider: str = Field(default="autodl", description="autodl / compshare")
    #: 凭证字段（AutoDL: token；CompShare: public_key/private_key/image）
    creds: dict[str, str] = Field(default_factory=dict)


class AdviceRequest(BaseModel):
    """数据摘要 + 实施方案。

    字段全部可选：界面上多数由已上传文件的画像自动填，用户只需选任务类型。
    """

    task: str = Field(default="tabular",
                      description="tabular / radiomics / image_2d / image_3d / llm_lora")
    n_cases: int = 0
    n_features: int = 0
    n_slices: int = 0
    slice_mb: float = 0.0
    image_size: int = 0          # 2D 边长 / 3D patch 边长；0 = 按任务取默认
    batch: int = 0
    epochs: int = 0
    params_b: float = 0.0
    tokens: int = 0              # LLM 微调语料 token 数
    folds: int = 0


@router.get("/status")
def get_status(local_only: bool = False) -> dict[str, Any]:
    try:
        return compute_service.status(local_only=local_only)
    except compute_service.ComputeUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/setup")
def post_setup(req: SetupRequest, user: dict = Depends(current_user)) -> dict[str, Any]:
    """写入凭证并回连校验。

    字段不合法返回 400 而不是「保存成功但没生效」——后者会让用户反复重填。
    """
    try:
        return compute_service.setup(req.provider, req.creds)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except compute_service.ComputeUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/advice")
def post_advice(req: AdviceRequest, user: dict = Depends(current_user)) -> dict[str, Any]:
    try:
        return compute_service.advice(req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except compute_service.ComputeUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/cards")
def get_cards() -> dict[str, Any]:
    """卡型目录（只读）。界面用它渲染"备选"下拉，避免前端硬编码价格。"""
    return {
        "ok": True,
        "cards": [dict(c) for c in compute_service._CARDS],
        "note": ("价格为目录价，实际以 AutoDL 控制台为准；折扣、空闲价、停机不计。"
                 "规格 ID 会随平台更新，过期时以官网附录为准。"),
    }


# ---------------------------------------------------------------------------
# 七、任务：一键跑
# ---------------------------------------------------------------------------
class JobRequest(BaseModel):
    template: str = Field(default="tabular_ml",
                          description="tabular_ml / image_classification / llm_lora")
    file_id: str = Field(default="", description="已上传数据的 file_id")
    params: dict[str, Any] = Field(default_factory=dict)
    dry_run: bool = Field(default=False, description="只算路由与费用，不开卡")
    timeout: int = Field(default=3600, ge=60, le=86400)
    #: >0 表示在用户自己登记的 GPU 节点上跑（自己的 AutoDL 实例），
    #: 不占平台 GPU 小时额度、也不受 AutoDL 余额限制。
    node_id: int = 0


@router.get("/templates")
def get_templates() -> dict[str, Any]:
    from .. import compute_jobs

    return {
        "ok": True,
        "templates": [{k: v for k, v in t.items() if k != "script"}
                      for t in compute_jobs.TEMPLATES.values()],
        "note": ("模板自带脚本，用户只填参数。verified=local 表示本机真跑通过，"
                 "syntax-only 表示只做了语法与契约检查（缺 torch）。"),
        "max_inline_mb": compute_jobs.MAX_INLINE_MB,
    }


@router.post("/upload")
def upload_training_data(file: UploadFile, user: dict = Depends(current_user)):
    """计算模板的非表格输入。CSV 沿用工作台上传和数据治理流程。"""
    from .. import compute_jobs, user_files

    uid = int(user["id"])
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in (".npz", ".jsonl"):
        raise HTTPException(400, "影像与微调模板仅支持 NPZ 或 JSONL")
    limit = compute_jobs.MAX_INLINE_MB * 1024 * 1024
    if not file.size or file.size > limit:
        raise HTTPException(400, f"请上传非空文件，最大 {compute_jobs.MAX_INLINE_MB} MB")
    try:
        user_files.check_quota(uid, file.size)
    except ValueError as exc:
        raise HTTPException(413, str(exc)) from exc
    if suffix == ".npz":
        try:
            with ZipFile(file.file) as archive:
                if not {"X.npy", "y.npy"}.issubset(archive.namelist()):
                    raise HTTPException(400, "NPZ 必须包含影像数组 X 和标签 y")
                if sum(item.file_size for item in archive.infolist()) > limit:
                    raise HTTPException(413, f"解压后数据超过 {compute_jobs.MAX_INLINE_MB} MB")
                for name in ("X.npy", "y.npy"):
                    with archive.open(name) as stream:
                        if stream.read(6) != b"\x93NUMPY":
                            raise HTTPException(400, "NPZ 中的 X 和 y 应为 NumPy 数组")
        except (BadZipFile, RuntimeError, EOFError) as exc:
            raise HTTPException(400, "无法读取 NPZ 文件，请检查文件格式") from exc
    else:
        for line_no, line in enumerate(file.file, 1):
            try:
                row = json.loads(line)
            except (ValueError, RecursionError) as exc:
                raise HTTPException(400, f"第 {line_no} 行不是有效的 JSON") from exc
            if not isinstance(row, dict) or not isinstance(row.get("text"), str) or not row["text"].strip():
                raise HTTPException(400, f"第 {line_no} 行需要非空的 text 字段")

    file.file.seek(0)
    file_id = uuid.uuid4().hex[:12]
    path = user_files.save_path(uid, file_id, suffix)
    with path.open("xb") as target:
        try:
            shutil.copyfileobj(file.file, target)
        except OSError:
            target.close()
            path.unlink(missing_ok=True)
            raise
    return {"file_id": file_id, "size": file.size}


@router.post("/jobs")
def post_job(req: JobRequest, user: dict = Depends(current_user)) -> dict[str, Any]:
    from .. import compute_jobs, compute_source
    from ..analysis_service import _resolve_upload

    uid = int((user or {}).get("id") or 0)
    if not req.file_id:
        raise HTTPException(status_code=400, detail="需要 file_id（先上传数据）")
    try:
        # 带 uid：上传文件现在是按用户分目录的，不传 uid 会一律落到 u0 找不到
        path = _resolve_upload(req.file_id, uid)
    except HTTPException as exc:
        raise HTTPException(status_code=404, detail=str(exc.detail)) from exc

    # 用户自己的节点：先确认可见与有凭据，再进入后面的提交。
    # 机器不是平台租的，所以跳过 GPU 小时预扣与余额预检——那是平台成本的闸。
    node_id = int(req.node_id or 0)
    if node_id:
        from .. import gpu_nodes

        node = gpu_nodes.get(node_id)
        if not node:
            raise HTTPException(status_code=404, detail="GPU 节点不存在（可能已被删除）")
        if not gpu_nodes.can_view(node, uid, bool((user or {}).get("is_admin"))):
            raise HTTPException(status_code=403, detail="这个 GPU 节点不属于你")
        if not node.get("secret_enc"):
            raise HTTPException(status_code=400, detail="这个节点没有保存凭据，请重新填写密码或私钥")

    tpl = compute_jobs.TEMPLATES.get(req.template)
    if not tpl:
        raise HTTPException(400, f"没有这个模板：{req.template}")
    reserved_units = gpu_rate = 0.0
    hold = approved = ""
    profile = None
    if tpl["need_gpu"] and not node_id and not req.dry_run:
        route = compute_jobs._plan(req.template, None)
        if route.get("where") not in ("cloud", "local"):
            raise HTTPException(503, route.get("reason") or "当前没有可用的 GPU 运行路线")
        if route.get("cpu_only"):
            profile = {"cpu_only": True}
        if route["where"] == "cloud":
            if uid <= 0:
                raise HTTPException(402, "平台 GPU 任务需要登录并使用有额度的账号")
            max_hours = min(6, compute_source.MAX_GPU_HOURS)
            if req.timeout > max_hours * 3600:
                raise HTTPException(400, f"平台 GPU 任务单次时限最多 {max_hours:g} 小时")
            gpu_rate = float(route.get("gpu_rate_yuan") or 0)
            approved = route.get("gpu")
            if (route.get("provider") != "autodl" or not approved
                    or not 0 < gpu_rate <= compute_jobs.GPU_UNIT_YUAN):
                raise HTTPException(402, "当前云端卡型缺少计价或超过会员限价，请使用个人 GPU 节点")
            # 预留 50% 环境准备余量，按千分之一单位向上取整。
            estimate = req.timeout / 3600 * gpu_rate * 1.5 / compute_jobs.GPU_UNIT_YUAN
            reserved_units = max(0.05, math.ceil(estimate * 1000) / 1000)
            try:
                hold = compute_jobs.reserve_gpu(uid, reserved_units)
            except ValueError as exc:
                raise HTTPException(402, str(exc)) from exc

    try:
        job = compute_jobs.submit(req.template, file_path=path, params=req.params,
                                  dry_run=req.dry_run, timeout=req.timeout, extra_user_id=uid,
                                  reserved_h=reserved_units, gpu_rate_yuan=gpu_rate,
                                  gpu_hold=hold, approved_gpu=approved, node_id=node_id, profile=profile)
    except Exception as exc:
        if hold:
            compute_jobs.settle_hold(hold, 0)
        if isinstance(exc, ValueError):
            raise HTTPException(400, str(exc)) from exc
        raise
    return {"ok": True, "job": job, "gpu_units_reserved": reserved_units,
            "gpu_hours_reserved": reserved_units}


@router.get("/jobs")
def get_jobs(limit: int = 20) -> dict[str, Any]:
    from .. import compute_jobs

    return compute_jobs.list_jobs(limit=max(1, min(limit, 100)))


@router.get("/jobs/{job_id}")
def get_one_job(job_id: str) -> dict[str, Any]:
    from .. import compute_jobs

    job = compute_jobs.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="没有这个任务")
    return {"ok": True, "job": job}


@router.post("/cleanup")
def post_cleanup(max_age_minutes: int = 90, user: dict = Depends(current_user)) -> dict[str, Any]:
    """释放跑飞了的 kunai 实例（进程被强杀、服务被关掉都会留下）。

    只处理 ``kunai-`` 前缀且超龄的实例，其它一概不动——这条通道宁可少清，
    也不能误杀用户自己开的机器。
    """
    try:
        return compute_service.cleanup_orphans(max_age_minutes=max(10, max_age_minutes))
    except compute_service.ComputeUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
