"""CIBERSORT 反卷积接口。

POST /api/cibersort/run
  multipart：
    sig    参考数据（.csv 签名矩阵 / .rds / .h5ad）
    bulk   表达矩阵（首列基因，其余样本）
    group  分组表（两列长表，或 样本×分组 的 0/1 宽表）
    nu, C, qn  可选参数
"""
from __future__ import annotations

import tempfile

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from .. import cibersort_service as svc

router = APIRouter(prefix="/api/cibersort", tags=["cibersort"])


@router.get("/info")
def info():
    return {
        "name": "CIBERSORT",
        "method": "nu-SVR（线性核，nu=0.25，C=1）",
        "sigFormats": [".csv", ".rds", ".h5ad"],
        "note": "Seurat 的 S4 对象往往无法直接解析；读不了会提示在 R 里导出签名矩阵。",
    }


@router.post("/run")
async def run(
    sig: UploadFile = File(...),
    bulk: UploadFile = File(...),
    group: UploadFile = File(...),
    nu: float = Form(0.25),
    C: float = Form(1.0),
    qn: bool = Form(True),
):
    try:
        sig_raw = await sig.read()
        bulk_raw = await bulk.read()
        grp_raw = await group.read()
    except Exception as e:  # pragma: no cover
        raise HTTPException(400, "文件读取失败：%s" % e)

    try:
        with tempfile.TemporaryDirectory() as td:
            signature = svc.load_signature(sig.filename or "signature.csv", sig_raw, td)
        data = svc.load_bulk(bulk_raw)
        groups = svc.load_groups(grp_raw, data["samples"])
        if not any(groups.values()):
            raise ValueError("分组表里没有任何样本对上。请确认第一列是样本名，且与表达矩阵的列名一致。")
        res = svc.run(signature, data, groups, nu=float(nu), C=float(C), qn=bool(qn))
        res["meta"]["nSigTypes"] = len(signature["types"])
        return res
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # pragma: no cover
        raise HTTPException(500, "%s: %s" % (type(e).__name__, e))
