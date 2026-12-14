"""分析工作台服务编排层：上传落盘 / 预览 / 运行（子进程 worker）/ 结果读取。"""

from __future__ import annotations

import json
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any, Optional

import pandas as pd
from fastapi import HTTPException

from .analysis_artifacts import (
    build_manifest,
    cleanup_expired,
    read_manifest,
    write_manifest,
)
from .analysis_registry import get_task, list_tasks as registry_list_tasks
from . import audit_log, data_guard
from .config import (
    ALLOW_SCRIPT_EXECUTION,
    ANALYSIS_DIR,
    BASE_DIR,
    MAX_OUTPUT,
    MAX_UPLOAD_MB,
    SCRIPT_PYTHON,
    TIMEOUT,
    UPLOADS_DIR,
)
from .provenance import build_provenance, write_provenance
from .runner import _env_with_packages

ALLOWED_EXTS = {".csv", ".xlsx", ".xls"}


def _jsonify_df(df: pd.DataFrame) -> list[dict[str, Any]]:
    """把 DataFrame 转成 JSON 安全的记录列表（NaN -> None，numpy 标量 -> Python）。"""
    return json.loads(df.astype(object).where(pd.notna(df), None).to_json(
        orient="records", force_ascii=False, default_handler=str))


def _resolve_upload(file_id: str, uid: int | None = 0) -> Path:
    """按 file_id 反查上传文件，拒绝目录穿越，并按用户隔离。

    ``uid=None`` 表示不校验归属（内部调用，例如清理任务）。
    多用户下必须带 uid：只按 file_id 查等于"知道 ID 就能下载"，
    而 ID 会随链接、截图、工单流出。
    """
    if not file_id or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for ch in file_id):
        raise HTTPException(status_code=404, detail="上传文件不存在")
    if uid is None:
        matches = sorted(UPLOADS_DIR.glob(f"{file_id}.*"))
        if not matches:
            raise HTTPException(status_code=404, detail="上传文件不存在或已被清理")
        return matches[0]
    from . import user_files

    hit = user_files.find_upload(int(uid), file_id)
    if not hit:
        raise HTTPException(status_code=404, detail="上传文件不存在或已被清理")
    return hit


def _load_df(path: Path, *, dtype=None, keep_default_na=True, nrows=None) -> pd.DataFrame:
    suffix = path.suffix.lower()
    options = {"dtype": dtype, "keep_default_na": keep_default_na, "nrows": nrows}
    try:
        if suffix == ".csv":
            try:
                # utf-8-sig 同时兼容「有 BOM」和「无 BOM」的 UTF-8
                return pd.read_csv(path, encoding="utf-8-sig", **options)
            except UnicodeDecodeError:
                return pd.read_csv(path, encoding="gbk", **options)
        if suffix in (".xlsx", ".xls"):
            return pd.read_excel(path, **options)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"文件解析失败：{exc}") from exc
    raise HTTPException(status_code=400, detail=f"不支持的文件类型：{suffix}")


def _infer_dtype(series: pd.Series) -> str:
    if pd.api.types.is_numeric_dtype(series):
        return "numeric"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    return "categorical"


def _column_map(file_id: str, uid: int | None = 0) -> dict[str, dict[str, Any]]:
    """加载上传表并返回列名 -> {dtype, n_unique} 映射（用于参数校验）。"""
    path = _resolve_upload(file_id, uid)
    df = _load_df(path)
    col_map: dict[str, dict[str, Any]] = {}
    for col in df.columns:
        series = df[col]
        col_map[str(col)] = {
            "dtype": _infer_dtype(series),
            "n_unique": int(series.nunique(dropna=True)),
        }
    return col_map


def _dtype_ok(info: dict[str, Any], dtypes: Optional[str]) -> bool:
    """校验列类型是否符合参数要求（categorical 兼容低基数数值列）。"""
    if not dtypes or dtypes == "any":
        return True
    dt = info.get("dtype")
    n_unique = info.get("n_unique", 0)
    if dtypes == "numeric":
        return dt == "numeric"
    if dtypes == "categorical":
        return dt == "categorical" or (dt == "numeric" and n_unique <= 10)
    return True


def _validate_params(file_id: str, task: dict[str, Any], params: dict[str, Any],
                     uid: int | None = 0) -> None:
    """registry 级参数校验：必填齐全 + 列引用存在 + 类型匹配；不合法抛 422。"""
    col_map = _column_map(file_id, uid)
    errors: list[str] = []
    for p in task.get("param_schema", []):
        key = p["key"]
        val = params.get(key)
        if p.get("required") and val in (None, "", [], {}):
            errors.append(f"缺少必填参数「{p['label']}」")
            continue
        if val in (None, "", [], {}):
            continue
        if p.get("kind") not in ("column", "columns"):
            continue
        cols = [val] if isinstance(val, str) else list(val)
        for c in cols:
            info = col_map.get(str(c))
            if info is None:
                errors.append(f"列「{c}」不存在")
                continue
            if not _dtype_ok(info, p.get("dtypes")):
                errors.append(f"列「{c}」类型不符（要求 {p.get('dtypes')}）")
    if errors:
        raise HTTPException(status_code=422, detail="；".join(errors))


def _write_df(path: Path, df: pd.DataFrame) -> None:
    """把（已脱敏的）表写回原路径。"""
    suffix = path.suffix.lower()
    if suffix == ".csv":
        df.to_csv(path, index=False, encoding="utf-8-sig")
    else:
        df.to_excel(path, index=False)


def save_upload(filename: str, content: bytes, *, guard: bool = True,
                uid: int = 0) -> dict[str, Any]:
    """保存上传文件为 ``var/uploads/<file_id>.<ext>``，不信任用户文件名。

    ``guard=True`` 时在落盘后立刻做一次数据合规扫描：**检出直接标识（身份证、
    姓名、手机号、住院号等）就当场处理**——该删的删、该哈希的哈希，并在返回值里
    逐条说明。这不是提示，是执行：在此之前的治理只有文档，上传带姓名和住院号的
    表照样进得来。

    只自动处理 ``block`` 级（与结局无关的标识）；``warn`` 级（精确日期、自由文本）
    会改变分析口径，只报告不代改——否则「合规」会悄悄改掉随访时间。
    """
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTS:
        raise HTTPException(status_code=400, detail="仅支持 CSV / Excel（.xlsx/.xls）文件")
    if len(content) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"文件超过 {MAX_UPLOAD_MB}MB 上限")
    if not content.strip():
        raise HTTPException(status_code=400, detail="上传文件为空")

    # 配额先查再写：写到一半发现超限再删，既浪费 IO 又可能留下半截文件
    from . import user_files

    try:
        user_files.check_quota(uid, len(content))
    except ValueError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc

    file_id = uuid.uuid4().hex[:12]
    path = user_files.save_path(uid, file_id, suffix)
    path.write_bytes(content)
    info: dict[str, Any] = {"file_id": file_id, "filename": Path(filename).name,
                            "size": len(content)}

    if guard:
        try:
            df = _load_df(path)
            cleaned, report = data_guard.enforce(df)
            if report.get("applied"):
                _write_df(path, cleaned)
                report["file_rewritten"] = True
                report["bytes_after"] = path.stat().st_size
            info["guard"] = report
            # 留痕：上传 + （若有）脱敏。审计是旁路，失败不影响上传结果。
            audit_log.record(
                "upload", file_id,
                f"上传 {Path(filename).name}（{len(content)} 字节）",
                detail={"filename": Path(filename).name, "size": len(content),
                        "rows": int(len(df)), "cols": int(df.shape[1]),
                        "level": report.get("level", "")})
            if report.get("applied"):
                audit_log.record(
                    "deidentify", file_id,
                    "自动脱敏：" + "；".join(
                        f"{a['column']} {a['what']}" for a in report["applied"]),
                    detail={"applied": report["applied"],
                            "level": report.get("level", ""),
                            "level_after": report.get("level_after", "")})
        except Exception as exc:  # noqa: BLE001 - 扫描失败不能让上传整体失败
            info["guard"] = {
                "ok": False, "level": "unknown",
                "level_label": "未能扫描",
                "findings": [], "applied": [], "auto_redacted": False,
                "note": f"数据合规扫描未能完成（{type(exc).__name__}）：{exc}。"
                        "文件已保存，但**未做脱敏**，请人工确认后再分析。",
            }
    return info


def load_upload(file_id: str, uid: int | None = 0) -> pd.DataFrame:
    """按 file_id 读回上传表（供只做统计、不跑分析链路的模块复用）。

    单独开一个公开入口，而不是让调用方去碰 ``_resolve_upload`` / ``_load_df``：
    路径校验与编码兜底都在这一处，绕过去就会各自实现一套，迟早有一处忘了挡穿越。
    """
    return _load_df(_resolve_upload(file_id, uid))


def inspect_file(file_id: str, uid: int | None = 0) -> dict[str, Any]:
    """推断列类型 / 缺失 / 前 N 行预览。"""
    path = _resolve_upload(file_id, uid)
    df = _load_df(path)
    if df.empty or df.shape[1] == 0:
        raise HTTPException(status_code=400, detail="数据表为空")

    columns: list[dict[str, Any]] = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        unique = series.dropna().unique()
        sample_vals = [str(v) for v in unique[:3]]
        columns.append({
            "name": str(col),
            "dtype": _infer_dtype(series),
            "n_unique": int(series.nunique(dropna=True)),
            "missing": missing,
            "missing_pct": round(missing / len(df) * 100, 1) if len(df) else 0.0,
            "sample": " / ".join(sample_vals),
        })
    return {
        "ok": True,
        "file_id": file_id,
        "rows": int(len(df)),
        "columns": columns,
        "preview_rows": _jsonify_df(df.head(10)),
        "message": "",
    }


def list_tasks() -> dict[str, Any]:
    tasks = registry_list_tasks()
    return {"tasks": tasks, "total": len(tasks)}


def run_analysis(file_id: str, task_id: str, params: dict[str, Any],
                 actor: str = "local", uid: int | None = 0) -> dict[str, Any]:
    """校验 -> 生成 spec -> 子进程 worker -> 解析 manifest 返回 RunResult。"""
    cleanup_expired()

    task = get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"未知分析任务：{task_id}")

    if not ALLOW_SCRIPT_EXECUTION:
        raise HTTPException(status_code=403, detail="分析执行已禁用；请在研究环境显式开启 KUNAI_ALLOW_SCRIPT_EXECUTION=1")

    upload_path = _resolve_upload(file_id, uid)
    _validate_params(file_id, task, params, uid)
    run_id = uuid.uuid4().hex[:12]
    # 产物按用户分目录：u<uid>/<run_id>。清扫任务按 uid 目录遍历，
    # 不会把一个用户的产物算到另一个用户的配额里。
    out_dir = ANALYSIS_DIR / f"u{int(uid or 0)}" / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    spec = {
        "task_id": task_id,
        "input_path": str(upload_path),
        "params": dict(params or {}),
        "out_dir": str(out_dir),
        "actor": actor,
    }
    spec_path = out_dir / "spec.json"
    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")

    started = time.time()
    try:
        proc = subprocess.run(
            [SCRIPT_PYTHON, "-m", "app.analysis_worker", str(spec_path)],
            capture_output=True, text=True, timeout=TIMEOUT,
            cwd=str(BASE_DIR), env=_env_with_packages(),
        )
    except subprocess.TimeoutExpired:
        elapsed = time.time() - started
        write_manifest(out_dir, [], params=params, status="timeout", elapsed=elapsed,
                       message=f"执行超时（>{TIMEOUT}s）")
        raise HTTPException(status_code=504, detail=f"执行超时（>{TIMEOUT}s）") from None

    elapsed = time.time() - started
    stdout_lines = [ln[-MAX_OUTPUT:] for ln in (proc.stdout or "").splitlines()][-20:]
    stderr_lines = [ln[-MAX_OUTPUT:] for ln in (proc.stderr or "").splitlines()][-20:]

    manifest = read_manifest(out_dir)
    if manifest is None:
        status = "completed" if proc.returncode == 0 else "failed"
        manifest = write_manifest(
            out_dir, [], params=params, status=status, elapsed=elapsed,
            stdout=stdout_lines, stderr=stderr_lines,
            message="" if proc.returncode == 0 else "worker 未返回清单（提前崩溃）",
        )
    manifest["stdout"] = stdout_lines
    manifest["stderr"] = stderr_lines
    manifest["analysis_task"] = task_id
    manifest["elapsed"] = round(elapsed, 3)
    if manifest.get("status") == "failed":
        detail = manifest.get("message") or "\n".join(stderr_lines[-3:]) or "分析执行失败"
        raise HTTPException(status_code=502, detail=detail)

    # 成功后固化去标识化 provenance 快照（best-effort：失败不阻断分析结果返回）。
    try:
        df = _load_df(upload_path)
        snapshot = build_provenance(spec, manifest, df=df)
        write_provenance(snapshot, out_dir)
    except Exception:  # noqa: BLE001 - provenance 属增值能力，绝不连累已成功的运行
        pass

    # 留痕：这次分析读了哪个文件、跑的是哪个任务。写失败不影响返回。
    audit_log.record("analysis", file_id, f"运行分析 {task_id}（run {run_id}）",
                     detail={"task": task_id, "run_id": run_id}, actor=actor)

    return manifest


def get_result(run_id: str, uid: int | None = None) -> dict[str, Any]:
    manifest = build_manifest(run_id, uid)
    if manifest is None:
        raise HTTPException(status_code=404, detail="结果不存在或已被清理")
    return manifest
