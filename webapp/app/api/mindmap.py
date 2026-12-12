"""中医思维导图 API（证-方-药网络 / 功效分类树 / 中药属性卡）。

- GET /api/mindmap/network?herbs=...   -> 证-方-药网络 {nodes, links}
- GET /api/mindmap/efficacy-tree       -> 功效分类树 {name, children}
- GET /api/mindmap/herb/{name}         -> 中药属性卡 {四气,五味,归经,功效,异名,分类,...}

对应需求 TCM-8。数据来自 ``medtcm.mindmap`` + ``medkg.KnowledgeGraph``（示例医案兜底）
与 HERB 属性库（``medtcm.data_loader.load_herb``，内置小样本兜底）。
"""

from __future__ import annotations

import sys

from fastapi import APIRouter, HTTPException, Query

from ..config import package_paths

# 把 packages 入口注入 sys.path，使 medtcm / medkg 可 import（与 report_service 同源）。
for _p in package_paths():
    if _p not in sys.path:
        sys.path.insert(0, _p)

from medtcm import efficacy_tree, herb_card, load_herb, syndrome_network  # noqa: E402

router = APIRouter(prefix="/api/mindmap", tags=["mindmap"])


@router.get("/network")
async def api_network(herbs: str | None = Query(default=None, description="逗号分隔的中药名，用于聚焦")):
    herb_list = [h.strip() for h in herbs.split(",") if h.strip()] if herbs else None
    return syndrome_network(kg=None, herbs=herb_list)


@router.get("/efficacy-tree")
async def api_efficacy_tree():
    try:
        herb_df = load_herb()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"HERB 属性库加载失败：{exc}") from exc
    return efficacy_tree(herb_df, herbs=None)


@router.get("/herb/{name}")
async def api_herb_card(name: str):
    try:
        herb_df = load_herb()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"HERB 属性库加载失败：{exc}") from exc
    card = herb_card(name, herb_df)
    if not card.get("found"):
        raise HTTPException(status_code=404, detail=f"未找到中药「{name}」的属性")
    return card
