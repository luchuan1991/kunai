"""GO 富集 API：物种/背景状态 + 富集计算 + 示例基因。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import go_service

router = APIRouter(prefix="/api/go", tags=["go"])


@router.get("/info")
def go_info():
    return go_service.info()


class GoEnrichRequest(BaseModel):
    ids: list[str]
    species: str = "hsa"
    minSize: int = 5
    maxSize: int = 2000
    aspect: str = "ALL"       # ALL | BP | CC | MF


@router.post("/enrich")
def go_enrich(req: GoEnrichRequest):
    try:
        return go_service.enrich(req.ids, req.species, req.minSize, req.maxSize, req.aspect)
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.get("/demo")
def go_demo(limit: int = 40):
    try:
        return go_service.demo_ids(max(5, min(limit, 200)))
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
