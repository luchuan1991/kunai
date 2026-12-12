"""通用的 .rds 读取端点：把 rds 里的 data.frame 摊平成二维表。

三张卡（KEGG 富集 / inferCNV / 细胞周期）都要读 rds，之前的路径分别挂在各自的
router 上（/api/keggenrich/rds、/api/infercnv/rds）。这里给一个与业务无关的入口，
新卡片直接用 /api/rds/read，不用再往业务前缀里塞。
"""

from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, UploadFile

from ..rds_io import R_SNIPPET, read_rds

router = APIRouter(prefix="/api/rds", tags=["rds"])


@router.post("/read")
async def read_upload(file: UploadFile = File(...)):
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="空文件")
    if len(data) > 300 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="文件超过 300 MB：先在 R 里导出 csv 再上传")
    try:
        payload = read_rds(data, file.filename or 'upload.rds')
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    if not payload.get("ok") or not payload.get("rows"):
        raise HTTPException(status_code=422, detail={
            "message": "这个 rds 里读不到可用的 data.frame（Seurat 的 S4 对象读不出来）",
            "hint": "在 R 里把需要的列导成 csv 再上传：",
            "code": R_SNIPPET,
            "raw": payload.get("err", ""),
        })
    return {"ok": True, "tables": payload.get("tables") or [],
            "columns": payload.get("columns") or [], "rows": payload.get("rows") or []}
