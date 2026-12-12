"""本地数据库 API：中药属性库、TCMSP 资料档案、R 包清单、加密库状态。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Depends
from ..auth_dep import admin_guard
from fastapi.responses import FileResponse, PlainTextResponse

from .. import localdb

router = APIRouter(prefix="/api/db", tags=["localdb"])


@router.get("/catalog")
def catalog():
    return localdb.catalog()


@router.post("/init")
def init_db(admin: dict = Depends(admin_guard)):
    try:
        return localdb.build_all()
    except localdb.LocalDBFailed as exc:
        raise HTTPException(500, str(exc)) from exc


@router.get("/herbs")
def herbs(q: str = "", category: str = "", nature: str = "",
          meridian: str = "", page: int = 1, size: int = 30):
    try:
        return localdb.search(q, category, nature, meridian, page, size)
    except localdb.LocalDBFailed as exc:
        raise HTTPException(503, str(exc)) from exc


@router.get("/herbs/facets")
def herb_facets():
    try:
        return localdb.facets()
    except localdb.LocalDBFailed as exc:
        raise HTTPException(503, str(exc)) from exc


@router.get("/herbs/{hid}")
def herb_detail(hid: int):
    try:
        return localdb.detail(hid)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/herbs.csv", response_class=PlainTextResponse)
def herb_csv():
    return PlainTextResponse(
        localdb.export_csv(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="zhongyao.csv"'})


@router.get("/materials")
def materials():
    return localdb.materials()


@router.get("/material/text")
def material_text(rel: str):
    try:
        return localdb.material_text(rel)
    except FileNotFoundError as exc:
        raise HTTPException(404, f"文件不存在：{exc}") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/material/file")
def material_file(rel: str):
    try:
        fp = localdb.material_path(rel)
    except FileNotFoundError as exc:
        raise HTTPException(404, f"文件不存在：{exc}") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return FileResponse(fp, filename=fp.name)


@router.get("/rpackages")
def rpackages():
    return localdb.rpackages()

