"""PPI 蛋白互作网络 API：调 STRING 取边 + 返回节点/边结构。

前端只负责排版与编辑，取数与连接度计算在后端（可复核，也能缓存）。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import ppi_service

router = APIRouter(prefix="/api/ppi", tags=["ppi"])


@router.get("/info")
def ppi_info():
    """支持的物种 / ID 类型 / 单次上限 / 已缓存批次数。"""
    return ppi_service.info()


class ProteinRow(BaseModel):
    id: str
    log2FC: float | None = None


class NetworkRequest(BaseModel):
    rows: list[ProteinRow] = Field(default_factory=list)
    species: str = "human"
    idType: str = "uniprot"
    minScore: int = 400
    useCache: bool = True


@router.post("/network")
def ppi_network(req: NetworkRequest):
    if not req.rows:
        raise HTTPException(status_code=400, detail="没有输入蛋白：请粘贴或上传 ID 列表")
    if req.idType not in ("uniprot", "symbol"):
        raise HTTPException(status_code=400, detail="ID 类型只能是 uniprot 或 symbol")
    fc = {r.id: r.log2FC for r in req.rows if r.log2FC is not None}
    try:
        return ppi_service.network(
            [r.id for r in req.rows],
            species=req.species,
            id_type=req.idType,
            min_score=req.minScore,
            use_cache=req.useCache,
            log2fc=fc,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.get("/demo")
def ppi_demo():
    """示例：人源 27 个 UniProt ID（与 static/tools/ppi/demo.csv 同源）。"""
    return ppi_service.demo()
