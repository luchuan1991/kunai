"""账号资料空间。先完成解析、脱敏和元数据写入，再原子发布到用户目录。"""
from __future__ import annotations

import json
import re
import tempfile
import time
import uuid
from pathlib import Path

from fastapi import HTTPException

from . import analysis_service, user_files
from .api.chat import DOC_SUFFIX, MAX_ATTACH_BYTES, TEXT_SUFFIX, _extract_text

TABLES = {".csv", ".xlsx"}
DOCUMENTS = (DOC_SUFFIX | TEXT_SUFFIX) - TABLES
MAX_BYTES = max(analysis_service.MAX_UPLOAD_MB * 1024 * 1024, MAX_ATTACH_BYTES)


def analysis_table(name: str, report: dict) -> bool:
    from kunai_std.tools.imaging.structure import TABLES as SOURCE_TABLES, suffix

    return report.get("schema") == "kunai.table.v1" and suffix(name) in SOURCE_TABLES | {".json", ".jsonl"}


def prepare(name: str, raw: bytes):
    """预检与确认后执行走同一解析路径，不持久化预检数据。"""
    from kunai_std.tools.imaging.structure import INPUTS, structure, suffix

    ext = suffix(name)
    if ext not in INPUTS | DOCUMENTS:
        raise HTTPException(400, "暂不支持此格式")
    if not raw or len(raw) > MAX_BYTES:
        raise HTTPException(413, f"请上传非空文件，单份上限 {MAX_BYTES // 1048576} MB")
    try:
        text = None
        if ext not in INPUTS:
            if len(raw) > MAX_ATTACH_BYTES:
                raise HTTPException(413, "单份文档超出解析限制")
            text, _ = _extract_text(name, ext, raw)
        return structure(name, raw, text)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422, "无法可靠解析，请检查格式、编码或工作表数量") from exc


def inspect(name: str, raw: bytes) -> dict:
    from kunai_std.tools.imaging import TOOLS

    try:
        _, report = prepare(name, raw)
    except HTTPException as exc:
        if exc.status_code != 422:
            raise
        return {"standard": False, "tool": "", "issues": [exc.detail], "title": "仅保存原件"}
    return {**report, "title": TOOLS[report["tool"]].title}


def save_choice(uid: int, name: str, raw: bytes, choice: str):
    from kunai_std.tools.imaging.structure import INPUTS, suffix

    if choice == "default":
        return store(uid, name, raw)
    name = name.replace("\\", "/").split("/")[-1].strip()
    if choice not in {"raw", "structure"} or len(name) > 255 or suffix(name) not in INPUTS | DOCUMENTS:
        raise HTTPException(400, "请检查文件格式和处理方式")
    if not raw or len(raw) > MAX_BYTES:
        raise HTTPException(413, "文件为空或超过上传限制")
    if choice == "raw":
        return store(uid, name, raw, original_only=True)
    payload, report = prepare(name, raw)
    ext = ".json" if report["schema"] == "COCO" else ".csv"
    output = Path(name).stem[:230] + ".structured" + ext
    return store(uid, output, payload, original=(name, raw), report=report)


def store(uid: int, name: str, raw: bytes, *, original_only=False, original=None, report=None) -> dict:
    name = name.replace("\\", "/").split("/")[-1].strip()
    ext = Path(name).suffix.lower()
    if not name or len(name) > 255 or (not original_only and ext not in TABLES | DOCUMENTS):
        raise HTTPException(400, "请上传 CSV、XLSX 数据，或 PDF、Word、PPT、文本参考资料")
    root = user_files.cloud_dir(uid)
    root.mkdir(parents=True, exist_ok=True)
    info = {"name": name, "created_at": time.time(), "kind": "table" if ext in TABLES else "reference"}
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        folder = Path(tmp) / "staging"
        folder.mkdir()
        target = folder / ("data" + ext)
        if original_only:
            file_id = uuid.uuid4().hex[:12]
            info["kind"] = "original"
            target = folder / "original.bin"
            target.write_bytes(raw)
        elif ext in TABLES:
            saved = analysis_service.save_upload(name, raw, uid=uid)
            file_id = saved["file_id"]
            source = user_files.find_upload(uid, file_id)
            if source is None:
                raise HTTPException(400, "数据保存失败，请重新上传")
            source.replace(target)
            if saved["guard"].get("level") == "unknown":
                raise HTTPException(400, "数据扫描未完成，请检查表格内容或编码")
            df = analysis_service._load_df(target)
            if df.empty:
                raise HTTPException(400, "数据表为空")
            info.update(rows=len(df), columns=len(df.columns),
                        redacted=[a["column"] for a in saved["guard"].get("applied", [])])
        else:
            if len(raw) > MAX_ATTACH_BYTES:
                raise HTTPException(413, "单份参考文件上限为 12 MB")
            try:
                text, _ = _extract_text(name, ext, raw)
            except ImportError as exc:
                raise HTTPException(503, f"缺少 {exc.name} 解析组件，请改传文本") from exc
            except HTTPException:
                raise
            except Exception as exc:
                raise HTTPException(400, "文件无法解析，请检查文件是否损坏或加密") from exc
            text = text.strip()
            if not text:
                raise HTTPException(400, "未提取到文字，请对扫描件先做 OCR 或粘贴正文")
            file_id = uuid.uuid4().hex[:12]
            info.update(chars=len(text), used_chars=min(30000, len(text)))
            target.write_bytes(raw)
            (folder / "reference.txt").write_text(text[:30000], encoding="utf-8")
        if original:
            (folder / "original.bin").write_bytes(original[1])
            info.update(original_name=original[0], original_size=len(original[1]), structure=report)
            info["analysis_table"] = analysis_table(original[0], report)
        info.update(file_id=file_id, size=target.stat().st_size)
        (folder / "info.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
        # 临时目录已计入使用量，提交前按实际占用再次核对。
        try:
            user_files.check_quota(uid, 0)
        except ValueError as exc:
            raise HTTPException(413, str(exc)) from exc
        folder.rename(root / file_id)
    return info


def get(uid: int, file_id: str) -> tuple[dict, Path]:
    if not re.fullmatch("[a-f0-9]{12}", file_id):
        raise HTTPException(404, "资料不存在")
    root = user_files.cloud_dir(uid)
    try:
        # 固定云空间根目录，用户目录、文件夹和资料本身均须留在指定路径下。
        folder = root.parent.resolve() / root.name / file_id
        info = folder / "info.json"
        if info.resolve() != info:
            raise HTTPException(404, "资料不存在")
        item = json.loads(info.read_text(encoding="utf-8"))
        if item["file_id"] != file_id or not isinstance(item["created_at"], (float, int)):
            raise HTTPException(404, "资料不存在")
        path = folder / ("original.bin" if item["kind"] == "original" else "data" + Path(item["name"]).suffix.lower())
        if path.is_file() and path.resolve() == path:
            if item.get("original_name"):
                item["analysis_table"] = analysis_table(item["original_name"], item.get("structure") or {})
            return item, path
    except (OSError, ValueError, KeyError, TypeError):
        pass
    raise HTTPException(404, "资料不存在或已被移除")


def clinical_path(uid: int, file_id: str) -> Path:
    item, path = get(uid, file_id)
    if item["kind"] != "table" or not item.get("analysis_table", True):
        raise HTTPException(400, "请选择临床主分析表")
    return path


def match_clinical_rows(uid: int, file_id: str, column: str, codes: list[str]) -> dict:
    import hashlib

    path = clinical_path(uid, file_id)
    frame = analysis_service._load_df(path, dtype=str, keep_default_na=False)
    frame.columns = frame.columns.map(str)
    if column not in frame or not frame.columns.is_unique:
        raise HTTPException(400, "请重新选择主表中的病例编号列")
    keys = frame[column].str.strip()
    if keys.eq("").any() or keys.duplicated().any():
        raise HTTPException(400, "主表编号列存在空值或重复值，请选择每位病例唯一的编号列")
    positions = {value: i for i, value in enumerate(keys)}
    rows = []
    for index, code in enumerate(codes, 1):
        row = positions.get(code.strip())
        if row is None:
            raise HTTPException(400, f"病例 {index} 的编号在主表中找不到，请核对前导零与大小写")
        if row in rows:
            raise HTTPException(400, f"病例 {index} 的编号已被其他配对使用")
        rows.append(row)
    return {"file_id": file_id, "column": column, "rows": rows,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def original_file(uid: int, file_id: str) -> tuple[str, Path]:
    item, path = get(uid, file_id)
    if not item.get("original_name"):
        return item["name"], path
    source = path.parent / "original.bin"
    if not source.is_file() or source.resolve() != source:
        raise HTTPException(404, "原件不可用")
    return item["original_name"], source


def chat_references(uid: int, file_ids: list[str]) -> list[str]:
    """问答只引用文档文字和表格结构。"""
    references = []
    for file_id in dict.fromkeys(file_ids):
        item, path = get(uid, file_id)
        if item["kind"] == "original":
            content = f"原始文件，{item['size']} 字节，尚未结构化"
        elif item["kind"] == "table":
            info = analysis_service.inspect_file(file_id, uid)
            columns = "、".join(f"{c['name']}（{c['dtype']}，缺失 {c['missing']}）" for c in info["columns"])
            content = f"{info['rows']} 行，字段为 {columns}"
        else:
            content = (path.parent / "reference.txt").read_text(encoding="utf-8")
        references.append(item["name"] + "\n" + content)
    return references


def list_items(uid: int) -> list[dict]:
    items = []
    for path in user_files.cloud_dir(uid).glob("*/info.json"):
        try:
            item, _ = get(uid, path.parent.name)
            items.append(item)
        except HTTPException:
            continue
    return sorted(items, key=lambda x: -x["created_at"])


def listing(uid: int) -> dict:
    return {"ok": True, "items": list_items(uid),
            "used": user_files.usage_bytes(uid), "quota": user_files.quota_bytes(uid)}

