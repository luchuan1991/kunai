"""KEGG 富集 API：背景库状态 + 一次富集计算 + 示例输入。

前端是纯静态页（static/tools/kegg/kegg.html），只通过这三个接口取数，
这样出图逻辑留在浏览器（可编辑、可导出），统计口径留在后端（可复核）。
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import kegg_service

router = APIRouter(prefix="/api/kegg", tags=["kegg"])


@router.get("/info")
def kegg_info():
    """背景库是否就绪、覆盖多少通路/化合物、支持哪些物种。"""
    return kegg_service.info()


class EnrichRequest(BaseModel):
    ids: list[str]
    organism: str = "hsa"
    minSize: int = 5
    maxSize: int = 800


@router.post("/enrich")
def kegg_enrich(req: EnrichRequest):
    try:
        return kegg_service.enrich(req.ids, req.organism, req.minSize, req.maxSize)
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.get("/demo")
def kegg_demo(limit: int = 40):
    """示例输入：糖酵解 / TCA / 胆汁酸几条通路的化合物，带人为 log2FC。"""
    try:
        return kegg_service.demo_ids(max(5, min(limit, 200)))
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
