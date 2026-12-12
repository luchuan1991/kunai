"""智能研究顾问 API 路由。

- POST /api/advisor/recommend : 根据已上传文件的画像（columns/rows）推荐研究路线。

纯读、确定性、不落库：复用 ``analysis_service.inspect_file`` 取列信息，交给
``app.advisor.recommend`` 纯函数计算，同一文件两次请求结果完全一致。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ..advisor import recommend
from ..analysis_service import _load_df, _resolve_upload, inspect_file
from ..auth_dep import current_user
from ..profiling import build_chart_data

router = APIRouter(prefix="/api/advisor", tags=["advisor"])

def _uid_of(user: dict | None) -> int:
    """会话 → user_id。匿名（本地单用户）为 0，对应历史数据目录 u0。"""
    return int((user or {}).get("id") or 0)



class RecommendRequest(BaseModel):
    file_id: str
    overrides: dict[str, Any] = Field(default_factory=dict)


@router.post("/recommend")
async def api_recommend(req: RecommendRequest, user: dict = Depends(current_user)):
    """生成推荐报告（含画像 / 主推荐 / 参考 / 全局缺口）。"""
    preview = inspect_file(req.file_id, _uid_of(user))
    result = recommend(preview["columns"], preview["rows"], req.overrides or {})
    return {
        "ok": True,
        "file_id": req.file_id,
        "profile": result["profile"],
        "recommendations": result["recommendations"],
        "references": result["references"],
        "gaps": result["gaps"],
    }


@router.get("/profile_charts/{file_id}")
async def api_profile_charts(file_id: str, user: dict = Depends(current_user)):
    """生成数据画像可视化图表数据（缺失热图 / 直方图 / 类别平衡）。

    图表计算在 ``app.profiling``（持有 pandas 访问权），本路由只做「加载 DF → 计算」
    两步，保持 ``app.advisor`` 纯规则契约不被打破。
    """
    preview = inspect_file(file_id, _uid_of(user))
    path = _resolve_upload(file_id)
    df = _load_df(path)
    charts = build_chart_data(df, preview["columns"], preview["rows"])
    charts["file_id"] = file_id
    return charts

