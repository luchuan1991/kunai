"""头像接口：12 个预设 + 用户自己上传。

* ``GET  /api/avatar/presets``   预设列表（公开，门户与管理后台都要用）
* ``GET  /api/avatar/me``        当前用户的头像（首次读取时随机分配并固定）
* ``POST /api/avatar/preset``    换成某个预设
* ``POST /api/avatar/random``    随机换一个（不会换成当前这个）
* ``POST /api/avatar/upload``    上传图片，服务端裁成 256×256 PNG
* ``GET  /api/avatar/{uid}``     读上传的图片；没有上传时 302 到该用户的预设
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel

from .. import avatars
from ..auth_dep import current_user

router = APIRouter(prefix="/api/avatar", tags=["avatar"])


def _uid(user: dict) -> int:
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    return uid


class PresetReq(BaseModel):
    id: str


@router.get("/presets")
def presets():
    return {"ok": True, "presets": avatars.presets_public()}


@router.get("/me")
def me(user: dict = Depends(current_user)):
    return {"ok": True, "avatar": avatars.info(_uid(user)), "presets": avatars.presets_public()}


@router.post("/preset")
def set_preset(req: PresetReq, user: dict = Depends(current_user)):
    try:
        return {"ok": True, "avatar": avatars.set_preset(_uid(user), req.id)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/random")
def random(user: dict = Depends(current_user)):
    return {"ok": True, "avatar": avatars.randomize(_uid(user))}


@router.post("/upload")
async def upload(file: UploadFile = File(...), user: dict = Depends(current_user)):
    uid = _uid(user)
    data = await file.read(avatars.MAX_UPLOAD + 1)
    try:
        return {"ok": True, "avatar": avatars.save_upload(uid, data)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{user_id}")
def image(user_id: int):
    p = avatars.upload_path(user_id)
    if p is None:
        return RedirectResponse(avatars.url(user_id) or avatars.preset_url(avatars.PRESETS[0][0]))
    return FileResponse(p, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"})
