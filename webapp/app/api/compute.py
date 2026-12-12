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

from typing import Any

from fastapi import APIRouter, HTTPException, Depends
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
def get_status() -> dict[str, Any]:
    try:
        return compute_service.status()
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


@router.post("/jobs")
def post_job(req: JobRequest, user: dict = Depends(current_user)) -> dict[str, Any]:
    from .. import compute_jobs, rewards
    from ..analysis_service import _resolve_upload

    uid = int((user or {}).get("id") or 0)
    if not req.file_id:
        raise HTTPException(status_code=400, detail="需要 file_id（先上传数据）")
    try:
        # 带 uid：上传文件现在是按用户分目录的，不传 uid 会一律落到 u0 找不到
        path = _resolve_upload(req.file_id, uid)
    except HTTPException as exc:
        raise HTTPException(status_code=404, detail=str(exc.detail)) from exc

    # ---- GPU 小时预扣 ----------------------------------------------------
    # 这是多用户上线前最关键的闸：套餐里定义了 gpu_hours（Plus 10 / Pro 40 /
    # Max 160 / Ultra 600），但原来提交任务时**一句都不校验**，任何有 token 的
    # 用户都能把 AutoDL 账单刷爆（4090 一天约 45 元）。
    #
    # 做法：提交前按 timeout 估算上限（超时是任务的硬上限，估多了比估少了安全），
    # 先一次性预扣；任务结束后按实际时长多退少补。
    # 预扣失败（余额不足）直接 402，让用户去升级套餐 —— 不要先开卡再欠费。
    est_hours = max(0.05, round(req.timeout / 3600.0, 3))
    if not req.dry_run and uid:
        ent = rewards.entitlements(uid)
        if float(ent.get("gpu_hours") or 0) < est_hours:
            raise HTTPException(
                status_code=402,
                detail=(f"GPU 额度不足：本次预计最多用 {est_hours:.2f} 小时，"
                        f"当前剩余 {float(ent.get('gpu_hours') or 0):.2f} 小时。"
                        "可在「账号 → 套餐」升级，或缩短任务时限。"))
        got = rewards.consume(uid, "gpu", est_hours,
                              note=f"任务预扣（上限 {est_hours:.2f}h）")
        if got + 1e-6 < est_hours:
            raise HTTPException(
                status_code=402,
                detail=f"GPU 额度不足：需要 {est_hours:.2f} 小时，仅扣到 {got:.2f} 小时。")

    try:
        job = compute_jobs.submit(req.template, file_path=path, params=req.params,
                                  dry_run=req.dry_run, timeout=req.timeout,
                                  extra_user_id=uid, reserved_h=est_hours)
    except ValueError as exc:
        # 提交失败要把预扣的额度退回去，否则用户白扣
        if not req.dry_run and uid:
            try:
                rewards.refund(uid, "gpu", est_hours, note="任务提交失败退还")
            except Exception:      # noqa: BLE001
                pass
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "job": job, "gpu_hours_reserved": est_hours if not req.dry_run else 0}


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
