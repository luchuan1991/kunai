"""富集分析（KEGG）· 单细胞卡片 API：库状态 + 富集 + 示例 + rds 读取。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from .. import kegg_enrich_service as svc

router = APIRouter(prefix="/api/keggenrich", tags=["keggenrich"])


@router.get("/info")
def info():
    return svc.info()


class Marker(BaseModel):
    gene: str
    cluster: str | None = None
    log2FC: float | None = None
    padj: float | None = None
    p: float | None = None


class EnrichRequest(BaseModel):
    markers: list[Marker] | None = None
    table: list[list[Any]] | None = None
    species: str = "hsa"
    cluster: str = "all"
    lfc: float | None = 0.25
    padjCut: float | None = 0.05
    topPerCluster: int = 0
    minSize: int = svc.MIN_SIZE
    maxSize: int = svc.MAX_SIZE


@router.post("/enrich")
def enrich(req: EnrichRequest):
    markers = [m.model_dump() for m in (req.markers or [])]
    parsed = None
    if not markers and req.table:
        parsed = svc.rows_from_table(req.table)
        markers = parsed["rows"]
    try:
        out = svc.enrich(markers, req.species, req.cluster, req.lfc, req.padjCut,
                         req.topPerCluster, req.minSize, req.maxSize)
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    if parsed:
        out["parsedFrom"] = parsed["columns"]
    return out


@router.get("/demo")
def demo():
    return svc.demo()


@router.post("/rds")
async def read_rds(file: UploadFile = File(...)):
    data = await file.read()
    if len(data) > 300 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="文件超过 300 MB：先在 R 里裁成 marker 表再上传")
    try:
        payload = svc.read_rds(data, file.filename or 'upload.rds')
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    if not payload.get("ok"):
        raise HTTPException(status_code=422, detail={
            "message": "这个 rds 里不是 data.frame（很可能是 Seurat 的 S4 对象），本机读不出表达矩阵",
            "hint": "在 R 里导出 marker 表，再把 csv 拖进来：",
            "code": svc.R_SNIPPET,
            "raw": payload.get("err", ""),
        })
    tables = payload.get("tables") or []
    if not payload.get("rows"):
        raise HTTPException(status_code=422, detail={
            "message": "rds 里没找到可用的二维表（读到 " + str(len(tables)) +
                       " 个对象，都不是 data.frame）",
            "hint": "在 R 里导出 marker 表，再把 csv 拖进来：",
            "code": svc.R_SNIPPET,
        })
    return {"ok": True, "tables": tables, "columns": payload.get("columns") or [],
            "rows": payload.get("rows") or [], "code": svc.R_SNIPPET}
