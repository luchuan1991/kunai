"""中医医案批量整理 API（上传 → 去标识化 → 抽取 → 标准化 → 导出）。

- POST /api/cases/process   -> multipart 上传 text/.txt/.xlsx/.json -> {run_id, preview_rows, schema_fields, total}
- GET  /api/cases/export/{run_id} -> 下载对齐 schema 的 Excel
- POST /api/cases/deidentify -> 纯文本脱敏（TCM-10 可测）

对应需求 TCM-9 / TCM-10。复用 ``medtcm.MedicalCaseProcessor`` + ``Deidentifier``。
处理结果另存 ``var/tcm_cases/<run_id>/``（不受 14 天惰性清理影响）。
"""

from __future__ import annotations

import io
import json
import sys
import uuid
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..config import TCM_CASES_DIR, package_paths

for _p in package_paths():
    if _p not in sys.path:
        sys.path.insert(0, _p)

from medtcm import CASE_SCHEMA_FIELDS, Deidentifier, MedicalCaseProcessor  # noqa: E402

router = APIRouter(prefix="/api/cases", tags=["cases"])

_deidentifier = Deidentifier()
_processor = MedicalCaseProcessor()

_ALLOWED_EXTS = {".txt", ".text", ".md", ".json", ".xlsx", ".xls", ".csv"}


class DeidentifyRequest(BaseModel):
    text: str


def _safe_run_id() -> str:
    return uuid.uuid4().hex[:12]


def _run_dir(run_id: str) -> Path:
    if not run_id or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for ch in run_id):
        raise HTTPException(status_code=404, detail="非法 run_id")
    d = TCM_CASES_DIR / run_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def _jsonify(rows: list[dict]) -> list[dict]:
    return json.loads(pd.DataFrame(rows).astype(object).where(
        pd.DataFrame(rows).notna(), None).to_json(orient="records", force_ascii=False))


def _parse_upload(filename: str, content: bytes) -> list[dict]:
    """把上传内容解析为 ``[{"text": ..., "meta": {...}}, ...]`` 列表。"""
    suffix = Path(filename).suffix.lower()
    if suffix not in _ALLOWED_EXTS:
        raise HTTPException(status_code=400, detail="仅支持 text/.txt/.json/.xlsx/.csv 文件")

    if suffix in (".txt", ".text", ".md"):
        text = content.decode("utf-8", errors="replace").strip()
        if not text:
            raise HTTPException(status_code=400, detail="文本内容为空")
        # 以空行切分为多条医案
        blocks = [b.strip() for b in text.split("\n\n") if b.strip()]
        if not blocks:
            blocks = [text]
        return [{"text": b, "meta": {}} for b in blocks]

    if suffix == ".json":
        data = json.loads(content.decode("utf-8", errors="replace"))
        if isinstance(data, dict):
            data = [data]
        if not isinstance(data, list):
            raise HTTPException(status_code=400, detail="JSON 需为对象数组")
        out = []
        for item in data:
            if isinstance(item, str):
                out.append({"text": item, "meta": {}})
            elif isinstance(item, dict):
                text = item.get("text") or item.get("原文") or item.get("content") or ""
                meta = item.get("meta") or {k: v for k, v in item.items() if k != "text" and k not in ("原文", "content")}
                out.append({"text": str(text), "meta": meta or {}})
        return out

    # Excel / CSV：整列文本列（或按 schema 命名的列），每行一条医案
    if suffix == ".csv":
        df = pd.read_csv(io.BytesIO(content), encoding="utf-8")
    else:
        df = pd.read_excel(io.BytesIO(content))
    if df.empty:
        raise HTTPException(status_code=400, detail="表格为空")
    # 找文本列：优先 text/原文/医案/主诉，否则取第一个 object 列
    text_col = None
    for c in ("text", "原文", "医案", "正文", "主诉", "内容"):
        if c in df.columns:
            text_col = c
            break
    if text_col is None:
        for c in df.columns:
            if df[c].dtype == object:
                text_col = c
                break
    if text_col is None:
        raise HTTPException(status_code=400, detail="未识别到文本列")

    out = []
    for _, row in df.iterrows():
        text = str(row[text_col]) if pd.notna(row[text_col]) else ""
        meta = {str(k): ("" if pd.isna(v) else v) for k, v in row.items() if str(k) != text_col}
        out.append({"text": text, "meta": meta})
    return out


@router.post("/deidentify")
async def api_deidentify(req: DeidentifyRequest):
    """纯文本脱敏（TCM-10）。"""
    return {"ok": True, "text": _deidentifier.deidentify(req.text)}


@router.get("/sample")
async def api_sample():
    """返回随包示例医案（medtcm/examples/example_cases.json）。"""
    sample_path = Path(__file__).resolve().parents[3] / "packages" / "medtcm" / "examples" / "example_cases.json"
    if not sample_path.exists():
        raise HTTPException(status_code=404, detail="示例医案不存在")
    cases = json.loads(sample_path.read_text(encoding="utf-8"))
    return {"ok": True, "total": len(cases), "cases": cases}


@router.post("/process")
async def api_process(file: UploadFile | None = File(default=None),
                      text: str | None = Form(default=None)):
    """上传医案（text/.json/.xlsx/.csv 或直接贴文本），返回结构化预览与 run_id。"""
    if file is not None:
        content = await file.read()
        inputs = _parse_upload(file.filename or "case.txt", content)
    elif text and text.strip():
        inputs = [{"text": text.strip(), "meta": {}}]
    else:
        raise HTTPException(status_code=400, detail="请上传文件或提供文本内容")

    if not inputs:
        raise HTTPException(status_code=400, detail="未解析到任何医案")

    df = _processor.batch(inputs)
    run_id = _safe_run_id()
    run_dir = _run_dir(run_id)
    xlsx_path = _processor.export_excel(df, run_dir / "cases.xlsx")
    (run_dir / "result.json").write_text(
        json.dumps(df.to_dict(orient="records"), ensure_ascii=False), encoding="utf-8")

    preview = _jsonify(df.head(10).to_dict(orient="records"))
    return {
        "ok": True,
        "run_id": run_id,
        "total": int(len(df)),
        "schema_fields": CASE_SCHEMA_FIELDS,
        "preview_rows": preview,
        "download_url": f"/api/cases/export/{run_id}",
    }


@router.get("/export/{run_id}")
async def api_export(run_id: str):
    """下载对齐 schema 的 Excel。"""
    run_dir = _run_dir(run_id)
    xlsx = run_dir / "cases.xlsx"
    if not xlsx.exists():
        raise HTTPException(status_code=404, detail="结果不存在或已被清理")
    return FileResponse(xlsx, filename=f"cases_{run_id}.xlsx",
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
