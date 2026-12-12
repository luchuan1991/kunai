"""中医传承辅助平台（TcmHeritage）术语与化合物 API。

挂载在 ``/api/heritage`` 下，与 ``/api/db``（本地中药库）并列但互不覆盖：

| 路径 | 回答什么问题 |
|---|---|
| ``GET /api/heritage/summary`` | 两个库就位没有、各有多少条 |
| ``GET /api/heritage/schema`` | 原库 33 张表的结构（做字段映射时查） |
| ``GET /api/heritage/terms`` | 证候/治法/穴位/西病术语词表（可按类型过滤） |
| ``GET /api/heritage/compounds`` | 化合物检索（中英名 / 分子式 / CAS / ID） |
| ``GET /api/heritage/herb/{name}`` | 某味药在此库里的成分清单 |
| ``GET /api/heritage/coverage`` | 与平台现有药材表做覆盖率比对 |
| ``GET /api/heritage/kwic`` | 关键词上下文（核对某术语在原库里的原文） |

设计约束与 ``/api/tcm`` 一致：**数据没就位就返回 503 并说清怎么补，不返回空列表
冒充「查无此项」**——这两种情况对使用者意味着完全不同的下一步动作。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import PlainTextResponse

from .. import heritage

router = APIRouter(prefix="/api/heritage", tags=["heritage"])

_TERM_KINDS = {
    "syndrome": ("证候", heritage.syndromes),
    "therapy": ("治法", heritage.therapies),
    "acupoint": ("穴位", heritage.acupoints),
    "western_disease": ("西医病名", heritage.western_diseases),
    "herb": ("药材", heritage.base_herb_names),
}


def _guard() -> None:
    """数据未就位时明确报 503，附生成命令。"""
    st = heritage.available()
    if not st.get("ready"):
        missing = [k for k, v in st.items() if isinstance(v, dict) and not v["ready"]]
        raise HTTPException(
            503,
            f"缺少中医传承辅助平台页流：{', '.join(missing)}。"
            f"用 `python -m app.heritage decode <原始 TcmHeritage.db> "
            f"data/heritage/{missing[0]}_pages.bin` 生成。",
        )


@router.get("/summary")
def summary() -> dict[str, Any]:
    """两库规模与就位状态。数据缺失时也返回结构（ready=false），不抛异常。"""
    st = heritage.available()
    if not st.get("ready"):
        return {"ok": False, "ready": False, "files": st}
    return {"ok": True, **heritage.summary()}


@router.get("/schema")
def schema() -> dict[str, Any]:
    _guard()
    tables = heritage.schema()
    return {"ok": True, "count": len(tables), "tables": tables}


@router.get("/terms")
def terms(
    kind: str = Query("syndrome", description="syndrome / therapy / acupoint / western_disease / herb"),
    q: str = "",
    limit: int = Query(200, ge=1, le=2000),
) -> dict[str, Any]:
    """术语词表。``q`` 为子串过滤；返回值里带 ``total``，便于界面显示「共 N 条，显示前 M」。"""
    _guard()
    if kind not in _TERM_KINDS:
        raise HTTPException(404, f"没有这个术语类型：{kind}。可用：{', '.join(_TERM_KINDS)}")
    label, fn = _TERM_KINDS[kind]
    rows = fn()
    if q:
        if isinstance(rows[0] if rows else None, dict):
            rows = [r for r in rows if q in r.get("name", "")]
        else:
            rows = [r for r in rows if q in r]
    return {"ok": True, "kind": kind, "label": label,
            "total": len(rows), "limit": limit, "rows": rows[:limit]}


@router.get("/compounds")
def compounds(
    q: str = "",
    herb: str = "",
    page: int = Query(1, ge=1),
    size: int = Query(30, ge=1, le=200),
) -> dict[str, Any]:
    _guard()
    return {"ok": True, **heritage.search_compound(q, herb, page, size)}


@router.get("/herb/{name}")
def herb_compounds(name: str) -> dict[str, Any]:
    _guard()
    res = heritage.herb_compounds(name)
    if res["total"] == 0:
        raise HTTPException(404, f"本草库中没有药材「{name}」的成分记录")
    return {"ok": True, **res}


@router.get("/herb_export/{name}.csv", response_class=PlainTextResponse)
def herb_compounds_csv(name: str) -> PlainTextResponse:
    """导出某味药的全部成分（UTF-8 BOM，Excel 直接打开不乱码）。

    路径特意用 ``/herb_export/`` 而不是 ``/herb/{name}.csv``：后者与
    ``/herb/{name}`` 撞在同一个路径参数上，FastAPI 会把 ``甘草.csv`` 整段当成
    ``name`` 交给 JSON 接口，导出请求直接 404。
    """
    _guard()
    import csv
    import io

    clean = name[:-4] if name.lower().endswith(".csv") else name
    res = heritage.herb_compounds(clean)
    if res["total"] == 0:
        raise HTTPException(404, f"本草库中没有药材「{clean}」的成分记录")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["ID", "中文名", "英文/拉丁名", "分子式", "CAS", "CAS质量", "药材"])
    for r in res["rows"]:
        w.writerow([r["id"], r["name_cn"], r["name_en"], r["formula"],
                    r["cas"], r["cas_quality"], r["herb"]])
    # HTTP 头只能是 latin-1，中文文件名必须按 RFC 5987 编码，
    # 同时保留纯 ASCII 的 filename 供老客户端回退。
    from urllib.parse import quote

    ascii_name = f"herb_{clean.encode('utf-8').hex()[:16]}.csv"
    disp = (f"attachment; filename=\"{ascii_name}\"; "
            f"filename*=UTF-8''{quote(clean)}.csv")
    return PlainTextResponse(
        "\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": disp})


@router.get("/coverage")
def coverage(names: str = "") -> dict[str, Any]:
    """覆盖率比对：``names`` 逗号分隔的药名，看本草库能覆盖多少。"""
    _guard()
    given = [n.strip() for n in names.replace("，", ",").split(",") if n.strip()]
    if not given:
        # 缺省用本库自己的药材名做自检（覆盖率应为 1.0）
        given = heritage.base_herb_names()[:200]
    return {"ok": True, **heritage.overlap_with_herb_list(given)}


@router.get("/kwic")
def kwic(
    q: str = Query(..., min_length=1),
    limit: int = Query(20, ge=1, le=200),
    source: str = Query("base", description="base / herbal"),
) -> dict[str, Any]:
    """关键词上下文：核对某术语在原库里的完整原文（做人工终审时用）。"""
    _guard()
    if source not in heritage.FILES:
        raise HTTPException(404, f"没有这个库：{source}")
    return {"ok": True, "q": q, "source": source,
            "hits": heritage.kwic(q, limit, source)}
