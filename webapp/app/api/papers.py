"""论文复现 API：目录、详情、复现路径。

只读。条目由作者维护在 ``papers_catalog.py``，接口不做增删改 ——
论文清单属于内容资产，应该走版本管理（谁改了哪条可回溯），而不是网页表单。
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from .. import hidden_items, papers_catalog

router = APIRouter(prefix="/api/papers", tags=["papers"])


@router.get("/catalog")
def catalog(series: str | None = None, sort: str = "default"):
    data = papers_catalog.catalog()
    # 管理员隐藏的论文不出现在目录里，系列计数与总数按剩余条目重算
    visible = hidden_items.drop("papers", data["papers"])
    counts: dict[str, int] = {}
    for p in visible:
        counts[p["series"]] = counts.get(p["series"], 0) + 1
    data = {**data, "papers": visible, "n_total": len(visible),
            "n_verified": sum(1 for p in visible if p["verified"]),
            "series": [{**s, "count": counts.get(s["id"], 0)} for s in data["series"]]}
    items = data["papers"]
    if series and series != "all":
        items = [p for p in items if p["series"] == series]
    if sort == "newest":
        items = sorted(items, key=lambda p: p["date"], reverse=True)
    elif sort == "impact":
        items = sorted(items, key=lambda p: (p["impact"] is None, -(p["impact"] or 0)))
    return {"ok": True, **{**data, "papers": items, "n_shown": len(items)}}


@router.get("/{pid}")
def detail(pid: str):
    p = papers_catalog.find(pid)
    if p is None:
        raise HTTPException(404, f"没有这篇论文：{pid}")
    pipe = papers_catalog.PIPELINES.get(p["series"], {})
    return {"ok": True, "paper": p, "pipeline": pipe}
