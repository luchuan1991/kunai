"""单细胞 CNV（inferCNV）卡片 API：rds 读取 + 基因座注释状态。

计算本身在前端（表达矩阵不出本机），这里只负责把 .rds 里的 data.frame 摊平成二维表。
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile

from ..config import STATIC_DIR
from ..rds_io import R_SNIPPET_CNV, read_rds

router = APIRouter(prefix="/api/infercnv", tags=["infercnv"])

POS = Path(STATIC_DIR) / "tools" / "infercnv" / "gene_pos_hsa.json"


@router.get("/info")
def info():
    ok = POS.exists()
    return {
        "ready": ok,
        "genePos": str(POS.name) if ok else None,
        "sizeKB": round(POS.stat().st_size / 1024) if ok else 0,
        "note": "基因座顺序表（HGNC 细胞遗传带）在前端直接加载；缺文件时跑 "
                "python scripts/build_infercnv_gene_pos.py",
        "code": R_SNIPPET_CNV,
    }


@router.post("/rds")
async def read_rds_upload(file: UploadFile = File(...)):
    data = await file.read()
    if len(data) > 300 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="文件超过 300 MB：先在 R 里导出 csv 再上传")
    try:
        payload = read_rds(data, file.filename or 'upload.rds')
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    if not payload.get("ok") or not payload.get("rows"):
        raise HTTPException(status_code=422, detail={
            "message": "这个 rds 里读不到可用的 data.frame（Seurat 的 S4 对象读不出来）",
            "hint": "在 R 里把表达矩阵与注释各导成 csv，再分别上传：",
            "code": R_SNIPPET_CNV,
            "raw": payload.get("err", ""),
        })
    return {"ok": True, "tables": payload.get("tables") or [],
            "columns": payload.get("columns") or [], "rows": payload.get("rows") or [],
            "code": R_SNIPPET_CNV}
