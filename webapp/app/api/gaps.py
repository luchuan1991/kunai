"""缺口线 API 路由（FastAPI）：G1–G13 的目录、运行、日志、产物。

与独立控制台 ``webapp/gap_console.py`` 共用 :mod:`app.gap_service`，行为一致；
两个入口的差别只是「有没有 fastapi」——医院机器上没装 fastapi 时，
用 ``python webapp/gap_console.py`` 一样能跑。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .. import gap_catalog, gap_service

router = APIRouter(prefix="/api/gaps", tags=["gaps"])


class RunBody(BaseModel):
    gap: str
    params: dict = Field(default_factory=dict)


@router.get("/catalog")
def catalog():
    return {"ok": True, "gaps": gap_catalog.get_catalog(), "presets": gap_catalog.PRESETS,
            "common": gap_catalog.COMMON_PARAMS}


@router.get("/env")
def env(refresh: bool = False):
    return {"ok": True, **gap_service.env_info(refresh=refresh)}


@router.get("/jobs")
def jobs():
    return {"ok": True, "jobs": gap_service.list_jobs()}


@router.post("/run")
def run(body: RunBody):
    try:
        job = gap_service.start_job(body.gap, body.params)
    except KeyError as exc:
        raise HTTPException(404, f"未知缺口：{exc}") from exc
    except RuntimeError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "job": job}


@router.get("/jobs/{job_id}")
def job_detail(job_id: str):
    try:
        return {"ok": True, "job": gap_service.get_job(job_id)}
    except KeyError as exc:
        raise HTTPException(404, "任务不存在") from exc


@router.post("/jobs/{job_id}/stop")
def job_stop(job_id: str):
    try:
        return {"ok": True, "job": gap_service.stop_job(job_id)}
    except KeyError as exc:
        raise HTTPException(404, "任务不存在") from exc


@router.get("/jobs/{job_id}/file")
def job_file(job_id: str, rel: str = Query(..., description="run 目录内的相对路径")):
    try:
        path = gap_service.resolve_file(job_id, rel)
    except FileNotFoundError as exc:
        raise HTTPException(404, f"文件不存在：{rel}") from exc
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(404, "任务不存在") from exc
    return FileResponse(path, filename=path.name)


@router.get("/jobs/{job_id}/zip")
def job_zip(job_id: str):
    try:
        path = gap_service.zip_job(job_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, "还没有产物") from exc
    except KeyError as exc:
        raise HTTPException(404, "任务不存在") from exc
    return FileResponse(path, filename=f"{job_id}.zip", media_type="application/zip")
