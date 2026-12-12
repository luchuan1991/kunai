"""GO 富集（基因版）API：物种/库状态 + 富集计算 + 示例数据。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import go_gene_service as svc

router = APIRouter(prefix="/api/gogene", tags=["gogene"])


@router.get("/info")
def info():
    return svc.info()


class Row(BaseModel):
    id: str
    log2FC: float | None = None


class EnrichRequest(BaseModel):
    rows: list[Row] | None = None
    ids: list[str] | None = None
    species: str = "hsa"
    idType: str = "ENSEMBL"
    aspect: str = "ALL"
    minSize: int = 5
    maxSize: int = 500
    pCut: float = 1.0


@router.post("/enrich")
def enrich(req: EnrichRequest):
    rows = req.rows or []
    ids = req.ids or [r.id for r in rows]
    if not ids:
        raise HTTPException(status_code=400, detail="没有输入 ID")
    fc = {r.id: r.log2FC for r in rows if r.log2FC is not None}
    try:
        return svc.enrich(ids, req.species, req.idType, req.aspect,
                          req.minSize, req.maxSize, req.pCut, fc or None)
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.get("/demo")
def demo(limit: int = 300):
    try:
        return svc.demo_ids(max(5, min(limit, 2000)))
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
