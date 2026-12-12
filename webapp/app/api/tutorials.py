"""教学教程 API 路由（FastAPI）。

- GET /api/tutorials           : 12 篇教程列表（task_id/label/track/sample/params/summary）
- GET /api/tutorials/{task_id} : 单篇教程（含 html + references）
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..tutorials import TutorialService

router = APIRouter(prefix="/api/tutorials", tags=["tutorials"])

service = TutorialService()


@router.get("")
async def list_tutorials():
    tutorials = service.list()
    return {"ok": True, "tutorials": tutorials, "total": len(tutorials)}


@router.get("/{task_id}")
async def get_tutorial(task_id: str):
    try:
        tutorial = service.get(task_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"ok": True, "tutorial": tutorial}
