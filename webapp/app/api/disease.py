"""DO 富集 API：背景状态 + 富集计算 + 示例基因。

文件名不能叫 do.py（do 是 Python 关键字，import 语句会直接语法错误），故用 disease.py。
对外路由仍是 /api/do/*。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import do_service

router = APIRouter(prefix="/api/do", tags=["do"])


@router.get("/info")
def do_info():
    return do_service.info()


class DoEnrichRequest(BaseModel):
    ids: list[str]
    minSize: int = 5
    maxSize: int = 500
    pCut: float = 1.0
    top: int = 0
    demo: bool = False


@router.post("/enrich")
def do_enrich(req: DoEnrichRequest):
    try:
        return do_service.enrich(req.ids, req.minSize, req.maxSize, req.pCut, req.top, demo=req.demo)
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.get("/demo")
def do_demo(limit: int = 200):
    try:
        return do_service.demo_ids(max(5, min(limit, 2000)))
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
