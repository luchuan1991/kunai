"""知识图谱问答 API。

- POST /api/qa/ask  -> 自然语言问题 → 答案 + 证据路径（图谱路径 + 三元组 + 文档来源）

对应需求 TCM-12。数据来自 ``medtcm.qa``（规则意图解析 + GraphRAG 多跳 + SimpleRAG 检索）。
核心问答纯规则 + 图谱，不接 LLM 生成（避免幻觉）；诚实标注：仅供科研/教学参考。
"""

from __future__ import annotations

import sys

from fastapi import APIRouter
from pydantic import BaseModel, Field

from ..config import package_paths

for _p in package_paths():
    if _p not in sys.path:
        sys.path.insert(0, _p)

from medtcm import ask  # noqa: E402

router = APIRouter(prefix="/api/qa", tags=["qa"])


class AskRequest(BaseModel):
    question: str = Field(..., description="自然语言问题")
    top_k: int = Field(default=5, ge=1, le=20)


@router.post("/ask")
async def api_ask(req: AskRequest):
    """自然语言 → 答案 + 证据路径。"""
    result = ask(req.question, top_k=req.top_k)
    result["ok"] = True
    result["hint"] = "本答案由规则 + 知识图谱生成，仅供科研/教学参考，不构成诊疗建议。"
    return result
