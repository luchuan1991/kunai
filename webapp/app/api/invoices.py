"""发票 API：用户申请 / 查看，管理员开票 / 驳回。

权限：用户侧每个查询带 user_id；管理侧统一 admin_guard。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import invoices
from ..auth_dep import admin_guard, current_user

router = APIRouter(prefix="/api/invoices", tags=["invoices"])


class ApplyReq(BaseModel):
    order_id: int
    title: str
    tax_no: str = ""
    email: str = ""
    kind: str = "normal"
    remark: str = ""


@router.get("/meta")
def meta():
    return {"ok": True, "kinds": [{"code": k, "name": v} for k, v in invoices.KIND_TEXT.items()],
            "status": invoices.STATUS_TEXT}


@router.get("")
def my_invoices(user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(401, detail="请先登录")
    return {"ok": True, "invoices": invoices.list_for_user(uid)}


@router.post("")
def apply(req: ApplyReq, user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(401, detail="请先登录")
    try:
        return {"ok": True, "invoice": invoices.apply(
            uid, req.order_id, req.title, req.tax_no, req.email, req.kind, req.remark)}
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc


admin = APIRouter(prefix="/api/admin/invoices", tags=["invoices-admin"])


class IssueReq(BaseModel):
    invoice_no: str


class RejectReq(BaseModel):
    reason: str = ""


@admin.get("")
def admin_list(status: str = "", q: str = "", admin_user: dict = Depends(admin_guard)):
    return {"ok": True, "invoices": invoices.list_all(status, q), "stats": invoices.stats()}


@admin.post("/{invoice_id}/issue")
def admin_issue(invoice_id: int, req: IssueReq, admin_user: dict = Depends(admin_guard)):
    try:
        return {"ok": True, **invoices.issue(invoice_id, req.invoice_no, int(admin_user["id"]))}
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc


@admin.post("/{invoice_id}/reject")
def admin_reject(invoice_id: int, req: RejectReq, admin_user: dict = Depends(admin_guard)):
    try:
        return {"ok": True, **invoices.reject(invoice_id, req.reason, int(admin_user["id"]))}
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc
