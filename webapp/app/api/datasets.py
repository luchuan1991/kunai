"""公开数据集 API：目录、条目详情、落位说明。

只读。数据文件由用户在磁盘上放置（``_data/datasets/<id>.csv``），
接口根据文件是否存在返回 ``status: ready/pending``，不提供上传 ——
公开数据集动辄几个 GB，走网页上传没有意义。
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from .. import datasets_catalog, hidden_items

router = APIRouter(prefix="/api/datasets", tags=["datasets"])


@router.get("/catalog")
def catalog():
    data = datasets_catalog.catalog()
    # 管理员隐藏的数据集不出现在目录里，分类计数、总数和已接入数按剩余条目重算
    items = hidden_items.drop("datasets", data["items"])
    counts: dict[str, int] = {}
    for it in items:
        counts[it["kind"]] = counts.get(it["kind"], 0) + 1
    data = {**data, "items": items, "n_total": len(items),
            "n_ready": sum(1 for it in items if it["status"] == "ready"),
            "kinds": [{**k, "count": counts.get(k["id"], 0)} for k in data["kinds"]],
            "local": hidden_items.drop("datasets", data.get("local") or [])}
    return {"ok": True, **data}


@router.get("/{ds_id}")
def detail(ds_id: str):
    item = datasets_catalog.find(ds_id)
    if item is None:
        raise HTTPException(404, f"没有这个数据集：{ds_id}")
    return {"ok": True, "item": item}
