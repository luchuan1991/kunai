"""突变棒棒糖图 API：按基因取蛋白长度与结构域注释（UniProt，带缓存）。

MAF 的解析与绘图都在前端（数据不出本地），后端只负责"这个基因多长、结构域在哪"。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from .. import lollipop_service

router = APIRouter(prefix="/api/lollipop", tags=["lollipop"])


@router.get("/info")
def lollipop_info():
    return lollipop_service.info()


@router.get("/domains")
def lollipop_domains(gene: str = Query(..., min_length=1, max_length=40),
                     taxon: int = Query(9606, ge=1)):
    """基因 → 蛋白长度 + 结构域区间。取不到时返回空 domains，前端降级为全长条。"""
    try:
        return lollipop_service.domains(gene, taxon)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
