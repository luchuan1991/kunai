"""受控导出的 HTTP 接口。

前缀用 ``/api/export``（不是 ``/api/tools/export``）：导出是一层横切能力，
挂到具体工具下会让人以为"只有那个工具能导"，且将来加资源要改工具路由。
"""

from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from .. import export_gateway as gw
from ..auth_dep import current_user, optional_user

router = APIRouter(prefix="/api/export", tags=["export"])

#: 每用户导出频率：模块内内存计数即可（单机/单进程）。
#: 为什么不做成 Redis：本地版没有 Redis，为这个引一个中间件不值得；
#: 上云多进程时这里会失效，届时换成表计数（已在注释里写明，避免误以为它是准的）。
_RATE: dict[int, list[float]] = {}
RATE_WINDOW = 60 * 10          # 10 分钟
RATE_MAX = 12                  # 10 分钟内最多 12 次导出


def _rate_check(user: dict) -> None:
    uid = int((user or {}).get("id") or 0)
    if not uid:
        return
    now = time.time()
    hits = [t for t in _RATE.get(uid, []) if now - t < RATE_WINDOW]
    if len(hits) >= RATE_MAX:
        raise HTTPException(
            429,
            f"导出太频繁（{RATE_WINDOW // 60} 分钟内最多 {RATE_MAX} 次）。"
            "导出本身不消耗算力，但会占主机的磁盘与带宽，请稍后再试。")
    hits.append(now)
    _RATE[uid] = hits


class ExportReq(BaseModel):
    resources: list[str] = Field(default_factory=list)
    format: str = "csv"
    ids: list[str] = Field(default_factory=list)     # 选中记录
    query: dict[str, Any] = Field(default_factory=dict)   # 与列表页相同的筛选条件


@router.get("/resources")
def list_resources(user: dict = Depends(optional_user)):
    """可用资源与各自字段（前端据此渲染"导出当前筛选 / 导出选中"按钮）。"""
    out = []
    for name, spec in gw.RESOURCES.items():
        try:
            fields = gw.allowed_fields(name, user)
            out.append({"resource": name, "label": spec["label"],
                        "max_rows": spec["max_rows"],
                        "headers": [f[1] for f in fields],
                        "requires": spec["requires"],
                        "allowed": True})
        except gw.ExportError as exc:
            out.append({"resource": name, "label": spec["label"],
                        "allowed": False, "reason": str(exc)})
    return {"ok": True, "resources": out,
            "limits": {"max_total": gw.MAX_TOTAL_ROWS},
            "formats": ["csv", "xlsx"]}


@router.post("/preview")
def preview(req: ExportReq, user: dict = Depends(optional_user)):
    """导出前预览：行数、表头、前几行样例。不产生文件、不写审计。"""
    try:
        return gw.preview(req.resources, req.ids, req.query, user)
    except gw.ExportError as exc:
        raise HTTPException(400 if exc.code != "login_required" else 401,
                            detail={"message": str(exc), "code": exc.code,
                                    "advice": exc.advice}) from exc


@router.post("")
def do_export(req: ExportReq, user: dict = Depends(current_user)):
    """执行导出，直接返回文件流。

    为什么是 POST 而不是 GET：筛选条件可能是嵌套结构，塞进 query string
    很容易超长或被截断；而 GET 下载链接又会把参数暴露进浏览器历史与 Referer。
    """
    _rate_check(user)
    try:
        body, ctype, summary = gw.build(req.resources, req.format, req.ids,
                                        req.query, user)
    except gw.ExportError as exc:
        status = {"login_required": 401, "forbidden": 403,
                  "forbidden_fields": 403, "too_many_rows": 413}.get(exc.code, 400)
        gw.log_export(user, "denied", code=exc.code, resources=req.resources,
                      fmt=req.format, ids=len(req.ids), query=req.query)
        raise HTTPException(status, detail={"message": str(exc), "code": exc.code,
                                            "advice": exc.advice}) from exc

    gw.log_export(user, "export", resources=req.resources, fmt=req.format,
                  rows=int(summary.get("total") or 0), ids=len(req.ids),
                  query=req.query)
    name = summary.get("filename") or (gw.RESOURCES[req.resources[0]]["label"]
                                       + time.strftime("_%Y%m%d_%H%M%S")
                                       + (".csv" if req.format == "csv" else ".xlsx"))
    return Response(
        content=body, media_type=ctype,
        headers={
            "Content-Disposition": gw.content_disposition(name),
            "X-Kunai-Export-Rows": str(summary.get("total", 0)),
            "Cache-Control": "no-store",       # 导出文件不进任何缓存
        })


@router.get("/logs")
def logs(limit: int = 20, user: dict = Depends(current_user)):
    """导出记录。管理员看全部，普通用户只看自己——"谁导了什么东西"必须可查。"""
    return {"ok": True, "logs": gw.recent_logs(user, limit)}
