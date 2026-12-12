"""存储治理 API：查询体积、预览、执行、恢复。

约定
----
- 预览与执行都返回同一套结构，前端可以共用一套渲染
- ``POST /run`` 必须显式带 ``confirm=true``，防止误触直接开跑
- 恢复按批次（run_id）整批回滚，任一条冲突不覆盖，逐条报告
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Depends
from ..auth_dep import admin_guard
from pydantic import BaseModel, Field

from .. import analysis_artifacts, cleanup

router = APIRouter(prefix="/api/cleanup", tags=["cleanup"])


class ConfigPatch(BaseModel):
    enabled: bool | None = None
    interval_hours: float | None = None
    trash_keep_days: int | None = None
    max_total_gb: float | None = None
    truncate_logs: bool | None = None
    exclude: list[str] | None = None
    targets: dict[str, dict[str, Any]] | None = None


class RunRequest(BaseModel):
    confirm: bool = False
    targets: list[str] = Field(default_factory=list)


@router.get("/status")
def status() -> dict[str, Any]:
    """体积概况 + 配置 + 下次执行时间，首页一张表就够。"""
    cfg = cleanup.load_config()
    return {
        "ok": True,
        "overview": cleanup.overview(),
        "config": cfg,
        "targets": [
            {"id": t.id, "label": t.label, "hint": t.hint, "risky": t.risky,
             "patterns": list(t.patterns), **cfg["targets"].get(t.id, {})}
            for t in cleanup.TARGETS
        ],
        "next_run_at": cleanup.SCHEDULER.next_run_at(cfg),
        "last_report": cleanup.SCHEDULER.last_report,
        "protected": list(cleanup.PROTECTED_DIRS),
    }


@router.get("/config")
def get_config() -> dict[str, Any]:
    return cleanup.load_config()


@router.put("/config")
def put_config(patch: ConfigPatch, admin: dict = Depends(admin_guard)) -> dict[str, Any]:
    cfg = cleanup.load_config()
    data = patch.model_dump(exclude_none=True)
    if "targets" in data and isinstance(data["targets"], dict):
        for tid, item in data["targets"].items():
            if tid in cfg["targets"] and isinstance(item, dict):
                cfg["targets"][tid].update(
                    {k: v for k, v in item.items() if k in ("enabled", "keep_days")})
        data.pop("targets")
    cfg.update(data)
    saved = cleanup.save_config(cfg)
    return {"ok": True, "config": saved}


@router.post("/preview")
def preview(admin: dict = Depends(admin_guard)) -> dict[str, Any]:
    """只扫不删。前端把这份结果直接摊给用户看。"""
    cfg = cleanup.load_config()
    result = cleanup.scan(cfg)
    data = result.view()
    data["ok"] = True
    return data


@router.post("/run")
def run(req: RunRequest, admin: dict = Depends(admin_guard)) -> dict[str, Any]:
    if not req.confirm:
        raise HTTPException(
            status_code=400,
            detail="需要先预览确认。正式执行请带 confirm=true（内容会先移入回收站，可恢复）",
        )
    cfg = cleanup.load_config()
    report = cleanup.execute(cfg, dry_run=False, only=req.targets or None)
    cleanup.SCHEDULER.last_run_at = report.finished_at
    cleanup.SCHEDULER.last_report = report.view()
    return {"ok": True, "report": report.view()}


@router.get("/expiring")
def expiring(within_days: float = 3.0) -> dict[str, Any]:
    """即将超期的上传：还剩几天、到期进回收站还是直接销毁。

    留期是写死在策略里的，但用户看不到。这里让它提前可见——尤其是那批
    「检出了准标识但没自动处理」的文件，到期不进回收站，直接销毁。
    """
    return analysis_artifacts.expiring_uploads(within_days=within_days)


@router.get("/history")
def get_history(limit: int = 30) -> dict[str, Any]:
    return {"ok": True, "items": cleanup.history(max(1, min(200, limit)))}


@router.get("/purges")
def purges(limit: int = 50) -> dict[str, Any]:
    """销毁记录：谁在什么时候把什么永久删掉了。

    与「处理记录」共用同一条审计流水，只是换成按事件过滤的视角。
    只读，不改任何东西。
    """
    from .. import audit_log

    got = audit_log.list_events(None, limit=max(1, min(limit, 500)), event="purge")
    rows = [{"ts": e.get("ts"), "file_id": e.get("file_id", ""),
             "actor": e.get("actor", ""), "summary": e.get("summary", ""),
             **{k: (e.get("detail") or {}).get(k) for k in ("reason", "batch", "run_id",
                                                            "n_entries") if (e.get("detail") or {}).get(k)}}
            for e in got["events"]]
    return {"ok": True, "rows": rows, "count": len(rows)}


@router.get("/trash")
def get_trash() -> dict[str, Any]:
    return {"ok": True, "items": cleanup.trash_batches()}


@router.post("/restore/{run_id}")
def restore(run_id: str, admin: dict = Depends(admin_guard)) -> dict[str, Any]:
    if not run_id.startswith("cleanup-"):
        raise HTTPException(status_code=400, detail="批次 ID 非法")
    result = cleanup.restore(run_id)
    if not result.get("ok"):
        raise HTTPException(status_code=404, detail=result.get("detail", "恢复失败"))
    return result
