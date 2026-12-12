"""KSEA 激酶富集 API：底物库状态 + 一次打分 + 示例输入。

前端是平台页面里的工具页（static/assets/tool_ksea.js），只通过这三个接口取数：
出图与样式编辑留在浏览器（可导出 SVG/PNG/PDF/TIFF），统计口径留在后端（可复核）。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import ksea_service

router = APIRouter(prefix="/api/ksea", tags=["ksea"])


@router.get("/info")
def ksea_info():
    """底物库是否就绪、覆盖多少激酶/位点。"""
    return ksea_service.info()


class SiteRow(BaseModel):
    protein: str | None = None
    gene: str
    peptide: str | None = None
    site: str
    p: float | None = None
    fc: float


class ScoreRequest(BaseModel):
    rows: list[SiteRow] = Field(default_factory=list)
    database: str = "PSP+NK"          # PSP+NK = PhosphoSitePlus + NetworKIN；PSP = 仅实验证据
    networkinCutoff: float = 2.0
    minSubstrates: int = 5
    pCutoff: float = 0.05


@router.post("/scores")
def ksea_scores(req: ScoreRequest):
    if not req.rows:
        raise HTTPException(status_code=400, detail="没有输入数据：请粘贴或上传磷酸化位点表")
    if req.networkinCutoff < 0:
        raise HTTPException(status_code=400, detail="NetworKIN 阈值需为非负数")
    if not (0 <= req.pCutoff <= 1):
        raise HTTPException(status_code=400, detail="p 值阈值需在 0–1 之间")
    if req.minSubstrates < 1:
        raise HTTPException(status_code=400, detail="激酶最小底物数需为正整数")
    try:
        return ksea_service.score(
            [r.model_dump() for r in req.rows],
            database=req.database,
            networkin_cutoff=req.networkinCutoff,
            min_substrates=req.minSubstrates,
            p_cutoff=req.pCutoff,
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.get("/demo")
def ksea_demo():
    """示例输入：30 条真实磷酸化位点（与 static/tools/ksea/demo.csv 同源）。"""
    return {"rows": ksea_service.demo()}
