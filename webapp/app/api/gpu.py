"""GPU 节点 API：登记 / 探活 / 设默认 / 删除。

普通用户与管理员共用一套接口，差别只在可见范围：管理员能 ``scope=all`` 看全部、
能登记平台共享节点；普通用户只看自己的与共享的，写操作只限自己的。
凭据只进不出——回归测试里有一条专门断言响应与库里都拿不到明文。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import gpu_nodes
from ..auth_dep import current_user

router = APIRouter(prefix="/api/gpu/nodes", tags=["gpu"])


class NodeReq(BaseModel):
    name: str = ""
    #: 支持整行粘贴 AutoDL 给的 ``ssh -p … root@…``，host/port/username 可由它补齐
    ssh_command: str = ""
    host: str = ""
    port: int = 0
    username: str = ""
    auth: str = "password"          # password | key
    secret: str = ""                # 密码或私钥内容；更新时留空表示不改
    passphrase: str = ""            # 私钥口令（只有 auth=key 且私钥加密时需要）
    workdir: str = ""
    shared: bool = False            # 仅管理员可置 true
    is_default: bool | None = None


def _who(user: dict) -> tuple[int, bool]:
    uid = int((user or {}).get("id") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="GPU 节点要记在账号下，请先登录")
    return uid, (user or {}).get("role") == "admin"


def _fail(exc: gpu_nodes.NodeError) -> HTTPException:
    return HTTPException(status_code=getattr(exc, "status", 400), detail=str(exc))


@router.get("")
def list_mine(scope: str = "mine", user: dict = Depends(current_user)) -> dict[str, Any]:
    uid, is_admin = _who(user)
    if scope not in ("mine", "all"):
        raise HTTPException(status_code=400, detail="scope 只能是 mine / all")
    nodes = gpu_nodes.list_nodes(uid, is_admin, scope if is_admin else "mine")
    return {"ok": True, "nodes": nodes, "scope": scope if is_admin else "mine",
            "is_admin": is_admin, "ssh_available": gpu_nodes.ssh_client_available()}


@router.post("")
def create(req: NodeReq, user: dict = Depends(current_user)) -> dict[str, Any]:
    uid, is_admin = _who(user)
    try:
        node = gpu_nodes.create(uid, is_admin, req.model_dump())
    except gpu_nodes.NodeError as exc:
        raise _fail(exc) from exc
    return {"ok": True, "node": node}


@router.patch("/{nid}")
def update(nid: int, req: NodeReq, user: dict = Depends(current_user)) -> dict[str, Any]:
    uid, is_admin = _who(user)
    try:
        node = gpu_nodes.update(nid, uid, is_admin, req.model_dump(exclude_unset=True))
    except gpu_nodes.NodeError as exc:
        raise _fail(exc) from exc
    return {"ok": True, "node": node}


@router.delete("/{nid}")
def remove(nid: int, user: dict = Depends(current_user)) -> dict[str, Any]:
    uid, is_admin = _who(user)
    try:
        gpu_nodes.delete(nid, uid, is_admin)
    except gpu_nodes.NodeError as exc:
        raise _fail(exc) from exc
    return {"ok": True}


@router.post("/{nid}/test")
def test(nid: int, user: dict = Depends(current_user)) -> dict[str, Any]:
    """同步探活（最长约 45 秒）。返回真实 SSH 输出摘要，不美化。"""
    uid, is_admin = _who(user)
    row = gpu_nodes.get(nid)
    if not row:
        raise HTTPException(status_code=404, detail="没有这个节点")
    if not gpu_nodes.can_view(row, uid, is_admin):
        raise HTTPException(status_code=403, detail="无权访问这个节点")
    try:
        out = gpu_nodes.check(nid)
    except gpu_nodes.NodeError as exc:
        raise _fail(exc) from exc
    return {"ok": out["ok"], **out}


@router.post("/{nid}/default")
def make_default(nid: int, user: dict = Depends(current_user)) -> dict[str, Any]:
    uid, is_admin = _who(user)
    try:
        node = gpu_nodes.set_default(nid, uid, is_admin)
    except gpu_nodes.NodeError as exc:
        raise _fail(exc) from exc
    return {"ok": True, "node": node}
