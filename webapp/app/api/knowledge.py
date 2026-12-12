"""技术资产库 API 路由。

提供 102 章医学 AI 技术资产库的浏览、检索与关联图谱数据：
- GET /api/knowledge/outline       : 分类 + 章节总览（主题索引导航）
- GET /api/knowledge/chapters      : 全部章节元数据
- GET /api/knowledge/chapter/{n}   : 单章详情（来源/条目/正文）
- GET /api/knowledge/search?q=     : 全文搜索
- GET /api/knowledge/graph         : 关联图谱（分类 ↔ 库/主线/方案类别）
"""
from fastapi import APIRouter, HTTPException

from .. import knowledge

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])


@router.get("/outline")
async def api_outline():
    data = knowledge.parse_all()
    return {
        "categories": data["categories"],
        "chapters": [{
            "num": c["num"], "title": c["title"], "source": c["source"],
            "item_count": c["item_count"],
        } for c in data["chapters"]],
        "total": data["total"],
    }


@router.get("/chapters")
async def api_chapters():
    data = knowledge.parse_all()
    return {
        "chapters": [{
            "num": ch["num"], "title": ch["title"], "source": ch["source"],
            "item_count": ch["item_count"],
        } for ch in data["chapters"]],
        "total": data["total"],
    }


@router.get("/chapter/{num}")
async def api_chapter(num: int):
    ch = knowledge.get_chapter(num)
    if not ch:
        raise HTTPException(status_code=404, detail=f"未找到第 {num} 章")
    return ch


@router.get("/search")
async def api_search(q: str = ""):
    return {"query": q, "results": knowledge.search(q), "total": len(knowledge.search(q))}


@router.get("/graph")
async def api_graph():
    data = knowledge.parse_all()
    return data["graph"]
