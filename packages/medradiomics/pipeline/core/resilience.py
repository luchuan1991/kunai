from __future__ import annotations

import errno
import hashlib
import json
import math
import os
import re
import shutil
import socket
import stat
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Set, Tuple

from .imaging_profile import (
    ImagingProfileError,
    channel_plan_signature,
    infer_source_modality,
    inspect_roi_channel,
    materialize_scalar_image,
    parse_channel_plan,
    resolve_channel_spatial_adapter,
    write_imaging_artifacts,
)
from .queue_match import (
    EXPECTED_SURVIVAL_COLUMNS,
    PipelineInputError,
    apply_deid_mapping_if_available,
    build_match_table,
    collect_nii_gz_files,
    detect_clinical_schema,
    find_mapping_file,
    read_clinical_table,
    validate_selected_classification_target,
    validate_selected_survival_outcome,
)
from .precomputed_provenance import resolve_precomputed_provenance_dependencies
from .safe_paths import UnsafePathError, inspect_path_no_reparse, iter_files_no_reparse
from .report_time_zero import assess_report_time_zero_contract


RUNTIME_DIR_NAME = ".pipeline_runtime"
CHECKPOINT_SCHEMA = "huangsir.radiomics.pipeline_checkpoint.v2"
PREFLIGHT_SCHEMA = "huangsir.radiomics.preflight_report.v2"
# This value is intentionally explicit: any change that can alter queue,
# preprocessing, extraction, or routing semantics must invalidate old stage
# results even when the selected files and visible UI configuration are equal.
PIPELINE_IMPLEMENTATION_VERSION = "public-beta-safety.2026-07-17.17"
OUTPUT_OWNERSHIP_SCHEMA = "huangsir.radiomics.pipeline_output_ownership.v1"
OUTPUT_OWNERSHIP_FILE = "output_ownership.json"
EXPERT_CONFIGURATION_FILES = (
    "expert_pipeline_config.json",
    "radiomics_expert_parameters.yaml",
    "research_protocol.json",
)
LEGACY_CHECKPOINT_SCHEMA = "huangsir.radiomics.pipeline_checkpoint.v1"
LEGACY_PROTOCOL_MIGRATION_SCHEMA = "huangsir.radiomics.legacy_protocol_only_migration.v1"
LEGACY_PROTOCOL_IMPLEMENTATION_VERSION = "legacy-protocol-only-quarantined"
LEGACY_PROTOCOL_MAX_BYTES = 1024 * 1024
PIPELINE_RUN_LOCK_SCHEMA = "huangsir.radiomics.pipeline_lock.v2"
PIPELINE_RUN_LOCK_HEARTBEAT_TIMEOUT_SECONDS = 90
PIPELINE_RUN_LOCK_HEARTBEAT_INTERVAL_SECONDS = 15
PIPELINE_RUN_LOCK_STATUS_WRITE_SECONDS = 1.0
PIPELINE_RUN_LOCK_STATUS_WRITE_PROGRESS = 5
SUPPORTED_RESEARCH_PROTOCOL_SCHEMAS = {
    "huangsir.radiomics.research_protocol.v1",
    "huangsir.radiomics.research_protocol.expert.v1",
}

# Windows may briefly retain a sharing handle after Excel, an image previewer,
# antivirus software, or Streamlit has finished reading an artifact.  Retrying
# is deliberately narrow and bounded: permission/sharing/busy errors only,
# four total attempts, and no more than half a second of retry backoff.
FILE_OPERATION_MAX_ATTEMPTS = 4
FILE_OPERATION_RETRY_BUDGET_SECONDS = 0.5
FILE_OPERATION_RETRY_BASE_DELAY_SECONDS = 0.05
_WINDOWS_FILE_OCCUPIED_ERRORS = {5, 32, 33}  # access denied / sharing / lock violation

DERIVED_OUTPUT_DIRECTORIES = (
    "queue_match",
    "image_preprocess",
    "deep_training",
    "medical3d_foundation",
    "ai_requests",
    "habitat",
    "he_queue",
    "pathology_foundation",
    "report_queue",
    "report_nlp",
    "report_transformer",
    "twin_queue",
    "digital_twin",
    "analysis",
    "advanced_validation",
    "formal_report",
    "styled_figures",
    "figure_style_originals",
)
# 注意：客户可读的策展产物 `结果报告/` 与 `排查日志.txt` 故意**不**列入派生允许清单。
# 它们在完成 checkpoint **之后**才复制生成，若列为派生物，会被
# `_assert_no_unrecorded_derived_outputs` 当成「checkpoint 未记录的派生产物」而在
# 下一次运行时挡住隔离。改由策展步骤在每次成功运行时自行重建（rmtree+重写），
# 保持自洽，见 pipeline/core/result_report.py。
DERIVED_OUTPUT_FILES = (
    "queue_manifest.json",
    "imaging_profile.json",
    "channel_registry.json",
    "pipeline_file_contracts.json",
    "image_preprocess_config.json",
    "image_preprocess_request.json",
    "features.csv",
    "feature_extraction_summary.json",
    "feature_extraction_parameters.json",
    "deep_features.csv",
    "deep_feature_summary.json",
    "medical3d_queue.csv",
    "habitat_request.json",
    "habitat_features.csv",
    "habitat_feature_summary.json",
    "he_feature_request.json",
    "he_features.csv",
    "he_feature_summary.json",
    "report_feature_request.json",
    "report_features.csv",
    "report_feature_summary.json",
    "digital_twin_request.json",
    "twin_features.csv",
    "twin_feature_summary.json",
    "twin_longitudinal_backtest.csv",
    "fusion_table.csv",
    "fusion_summary.json",
    "figure_style_apply_request.json",
    "figure_style_render_manifest.json",
    "pipeline_error.json",
)


def utc_now() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


def json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_safe(item) for item in value]
    return str(value)


_RUNTIME_METADATA_KEYS = {
    "configPath",
    "createdAt",
    "expertConfigSavedAt",
    "implicitDefault",
    "requestPath",
    "savedAt",
    "updatedAt",
}


def _semantic_config_payload(value: Any) -> Any:
    """Remove persistence/UI metadata from a runtime configuration.

    Scientific values and explicit asset paths remain fingerprinted.  Timestamps
    and paths that merely point back to the just-persisted UI JSON must not make
    an otherwise identical preflight or checkpoint stale on the next rerun.
    """

    if isinstance(value, Mapping):
        return {
            str(key): _semantic_config_payload(item)
            for key, item in value.items()
            if str(key) not in _RUNTIME_METADATA_KEYS
        }
    if isinstance(value, (list, tuple, set)):
        return [_semantic_config_payload(item) for item in value]
    return json_safe(value)


def _is_retryable_file_occupation_error(exc: OSError) -> bool:
    """Return whether an OS error can represent a transient file occupation."""

    if isinstance(exc, PermissionError):
        return True
    if int(getattr(exc, "winerror", 0) or 0) in _WINDOWS_FILE_OCCUPIED_ERRORS:
        return True
    return int(getattr(exc, "errno", 0) or 0) in {
        errno.EACCES,
        errno.EBUSY,
        errno.EPERM,
    }


def _run_bounded_file_operation(
    operation: Callable[[], Any],
    path_description: object,
    action: str,
    validator: Optional[Callable[[], None]] = None,
) -> Any:
    """Retry one narrowly classified file operation with a hard attempt/time cap."""

    started = time.monotonic()
    attempt = 0
    while True:
        attempt += 1
        try:
            if validator is not None:
                validator()
            return operation()
        except OSError as exc:
            if not _is_retryable_file_occupation_error(exc):
                raise
            elapsed = max(0.0, time.monotonic() - started)
            remaining = max(0.0, FILE_OPERATION_RETRY_BUDGET_SECONDS - elapsed)
            if attempt >= FILE_OPERATION_MAX_ATTEMPTS or remaining <= 0.0:
                raise PipelineInputError(
                    "无法%s：%s。文件可能正被其他程序占用；"
                    "请关闭 Excel/图片查看器或正在预览该结果的程序后重试。系统错误：%s"
                    % (action, path_description, exc)
                ) from exc
            delay = min(
                FILE_OPERATION_RETRY_BASE_DELAY_SECONDS * (2 ** (attempt - 1)),
                remaining,
            )
            if delay > 0.0:
                time.sleep(delay)


def _replace_path_with_retry(
    source: Path,
    destination: Path,
    action: str,
    validator: Optional[Callable[[], None]] = None,
) -> None:
    source = Path(source)
    destination = Path(destination)
    _run_bounded_file_operation(
        lambda: os.replace(str(source), str(destination)),
        "%s -> %s" % (source, destination),
        action,
        validator=validator,
    )


def _unlink_path_with_retry(
    path: Path,
    action: str,
    missing_ok: bool = False,
    validator: Optional[Callable[[], None]] = None,
) -> None:
    target = Path(path)

    def unlink() -> None:
        try:
            target.unlink()
        except FileNotFoundError:
            if not missing_ok:
                raise

    _run_bounded_file_operation(
        unlink,
        target,
        action,
        validator=validator,
    )


def atomic_write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(".%s.%s.%s.tmp" % (path.name, os.getpid(), uuid.uuid4().hex))
    try:
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(json_safe(payload), handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        _replace_path_with_retry(temporary, path, "原子更新文件")
    finally:
        if temporary.exists():
            try:
                temporary.unlink()
            except OSError:
                pass


def _write_cleanup_audit(path: Path, payload: Mapping[str, Any]) -> None:
    """Durably persist cleanup intent/status before destructive work proceeds."""

    try:
        atomic_write_json(path, payload)
    except OSError as exc:
        raise PipelineInputError(
            "无法写入 checkpoint 清理审计记录，已停止删除产物：%s（%s）"
            % (path, exc)
        ) from exc


def _atomic_write_bytes(path: Path, payload: bytes) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(".%s.%s.%s.tmp" % (path.name, os.getpid(), uuid.uuid4().hex))
    try:
        with temporary.open("wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        _replace_path_with_retry(temporary, path, "原子更新文件")
    finally:
        if temporary.exists():
            try:
                temporary.unlink()
            except OSError:
                pass


def _is_reparse_point(path: Path) -> bool:
    """Return whether ``path`` is a Windows junction/symlink-like object."""

    try:
        attributes = int(getattr(path.lstat(), "st_file_attributes", 0) or 0)
    except OSError:
        return False
    return bool(attributes & 0x400)  # FILE_ATTRIBUTE_REPARSE_POINT


def _lexical_absolute_path(path_value: object) -> Path:
    """Return a normalised absolute path without resolving links/junctions."""

    return Path(os.path.abspath(os.path.expanduser(str(path_value))))


def _assert_path_ancestors_no_reparse(path: Path, label: str) -> None:
    """Inspect an absolute path from its filesystem anchor without resolving."""

    lexical_path = _lexical_absolute_path(path)
    anchor = Path(lexical_path.anchor)
    try:
        relative = lexical_path.relative_to(anchor)
    except ValueError as exc:
        raise PipelineInputError("%s 不是可验证的绝对路径：%s" % (label, lexical_path)) from exc
    current = anchor
    components = [current]
    for part in relative.parts:
        current = current / part
        components.append(current)
    for component in components:
        try:
            component_status = component.lstat()
        except FileNotFoundError:
            return
        except OSError as exc:
            raise PipelineInputError("无法读取 %s 路径元数据：%s（%s）" % (label, component, exc)) from exc
        attributes = int(getattr(component_status, "st_file_attributes", 0) or 0)
        if stat.S_ISLNK(component_status.st_mode) or bool(attributes & 0x400):
            raise PipelineInputError("%s 不能位于符号链接或 junction 之下：%s" % (label, component))


def _assert_output_path_no_reparse(
    path: Path,
    root: Path,
    label: str,
    expected_kind: str = "",
) -> None:
    """Reject existing reparse components without following the candidate.

    ``Path.resolve()`` is intentionally forbidden here: cleanup and runtime
    metadata checks must make their decision from the lexical Output tree, then
    inspect every existing component with ``lstat`` before any read, write, or
    deletion can follow it.
    """

    lexical_root = _lexical_absolute_path(root)
    lexical_path = _lexical_absolute_path(path)
    _assert_path_ancestors_no_reparse(lexical_root, "Pipeline Output")
    try:
        relative = lexical_path.relative_to(lexical_root)
    except ValueError as exc:
        raise PipelineInputError("%s 越出当前 Pipeline Output：%s" % (label, lexical_path)) from exc

    current = lexical_root
    components = [current]
    for part in relative.parts:
        current = current / part
        components.append(current)
    final_status = None
    for component in components:
        try:
            component_status = component.lstat()
        except FileNotFoundError:
            return
        except OSError as exc:
            raise PipelineInputError("无法读取 %s 路径元数据：%s（%s）" % (label, component, exc)) from exc
        attributes = int(getattr(component_status, "st_file_attributes", 0) or 0)
        if stat.S_ISLNK(component_status.st_mode) or bool(attributes & 0x400):
            raise PipelineInputError("%s 不能经过符号链接或 junction：%s" % (label, component))
        final_status = component_status

    if expected_kind == "file" and final_status is not None and not stat.S_ISREG(final_status.st_mode):
        raise PipelineInputError("%s 必须是普通文件：%s" % (label, lexical_path))
    if expected_kind == "directory" and final_status is not None and not stat.S_ISDIR(final_status.st_mode):
        raise PipelineInputError("%s 必须是目录：%s" % (label, lexical_path))


def _validate_known_runtime_paths(root: Path) -> None:
    """Validate every runtime path that this module may read or mutate."""

    lexical_root = _lexical_absolute_path(root)
    runtime = lexical_root / RUNTIME_DIR_NAME
    known_paths = (
        (lexical_root, "Pipeline Output", "directory"),
        (runtime, "Output runtime", "directory"),
        (runtime / OUTPUT_OWNERSHIP_FILE, "Output ownership marker", "file"),
        (runtime / "checkpoint.json", "Output checkpoint", "file"),
        (runtime / "preflight_report.json", "Output preflight report", "file"),
        (runtime / "history", "Output checkpoint history", "directory"),
        (runtime / "run.lock", "Output run.lock", "file"),
    )
    for candidate, label, expected_kind in known_paths:
        _assert_output_path_no_reparse(candidate, lexical_root, label, expected_kind)


def _validate_derived_output_roots(root: Path) -> None:
    """Reject pre-existing links at every allow-listed derived output root."""

    lexical_root = _lexical_absolute_path(root)
    for name in DERIVED_OUTPUT_DIRECTORIES:
        _assert_output_path_no_reparse(
            lexical_root / name,
            lexical_root,
            "Pipeline 派生目录",
            "directory",
        )
    for name in DERIVED_OUTPUT_FILES:
        _assert_output_path_no_reparse(
            lexical_root / name,
            lexical_root,
            "Pipeline 派生文件",
            "file",
        )


def _lexical_output_artifact(path_value: object, root: Path) -> Tuple[Path, Path]:
    """Return one absolute artifact and its lexical path below Output."""

    path_text = str(path_value or "").strip()
    artifact = Path(path_text).expanduser()
    if not path_text or not artifact.is_absolute():
        raise PipelineInputError("阶段产物必须使用绝对路径：%s" % path_text)
    lexical_root = _lexical_absolute_path(root)
    lexical_artifact = _lexical_absolute_path(artifact)
    try:
        relative = lexical_artifact.relative_to(lexical_root)
    except ValueError as exc:
        raise PipelineInputError("阶段产物越出当前 Pipeline Output：%s" % lexical_artifact) from exc
    if not relative.parts or relative.parts[0] == RUNTIME_DIR_NAME:
        raise PipelineInputError("不能把 Output 根/runtime 记为阶段产物：%s" % lexical_artifact)
    _assert_output_path_no_reparse(
        lexical_artifact,
        lexical_root,
        "Pipeline 阶段产物",
    )
    return lexical_artifact, relative


def safe_remove_output_path(path: Path, root: Path) -> bool:
    """Remove one owned regular file without traversing a directory tree."""

    target = Path(path)
    root = Path(root).resolve()
    try:
        target.absolute().relative_to(root)
    except ValueError as exc:
        raise PipelineInputError("拒绝清理 Output 之外的路径：%s" % target) from exc
    if target.absolute() == root:
        raise PipelineInputError("拒绝清理 Pipeline Output 根目录：%s" % target)
    if not target.exists() and not target.is_symlink():
        return False
    if target.is_symlink() or _is_reparse_point(target):
        try:
            if target.is_dir():
                os.rmdir(str(target))
            else:
                target.unlink()
        except OSError as exc:
            raise PipelineInputError("无法移除 Output 内链接或 junction：%s（%s）" % (target, exc)) from exc
        return True
    if target.is_file():
        target.unlink()
        return True
    if target.is_dir():
        raise PipelineInputError("拒绝递归删除目录；清理必须使用 checkpoint 逐文件清单：%s" % target)
    return False


def _legacy_hash_file_content(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Reproduce the v1 artifact digest for one-time ownership migration."""

    digest = hashlib.sha256()
    size = path.stat().st_size
    with path.open("rb") as handle:
        # v1 sampled large files to keep checkpointing inexpensive.  This is
        # intentionally *not* the stronger v2 algorithm; it exists only to
        # authenticate and quarantine an already-written v1 Output.
        if size <= chunk_size * 16:
            while True:
                chunk = handle.read(chunk_size)
                if not chunk:
                    break
                digest.update(chunk)
        else:
            digest.update(handle.read(chunk_size))
            handle.seek(max(0, size - chunk_size))
            digest.update(handle.read(chunk_size))
    return digest.hexdigest()


def _legacy_artifact_record(path: Path) -> Dict[str, Any]:
    if path.is_symlink() or _is_reparse_point(path):
        raise PipelineInputError("旧 Output 产物不能是符号链接或 junction：%s" % path)
    if path.is_file():
        status = path.stat()
        return {
            "kind": "file",
            "size": int(status.st_size),
            "digest": _legacy_hash_file_content(path),
            "valid": int(status.st_size) > 0,
        }
    if not path.is_dir():
        return {"kind": "missing", "size": 0, "digest": "", "valid": False}
    digest = hashlib.sha256()
    count = 0
    total = 0
    try:
        children = sorted(iter_files_no_reparse(path), key=lambda item: str(item).lower())
    except UnsafePathError as exc:
        raise PipelineInputError(str(exc)) from exc
    for child in children:
        status = child.stat()
        relative = str(child.relative_to(path)).replace("\\", "/")
        count += 1
        total += int(status.st_size)
        # The legacy directory fingerprint covered child metadata only.  v2
        # additionally stores a full per-file digest and exact entries, but
        # using that stronger format here would make genuine v1 checkpoints
        # impossible to authenticate for one-time quarantine.
        record = "%s\0%s\0%s" % (
            relative,
            int(status.st_size),
            int(getattr(status, "st_mtime_ns", int(status.st_mtime * 1000000000))),
        )
        digest.update(record.encode("utf-8", errors="surrogatepass"))
    return {
        "kind": "directory",
        "files": count,
        "size": total,
        "digest": digest.hexdigest(),
        "valid": count > 0,
    }


def _legacy_owned_artifact(path_value: object, root: Path) -> Path:
    path_text = str(path_value or "").strip()
    artifact = Path(path_text).expanduser()
    if not path_text or not artifact.is_absolute():
        raise PipelineInputError("旧 checkpoint 产物必须使用绝对路径：%s" % path_text)
    if not artifact.exists():
        raise PipelineInputError("旧 checkpoint 记录的产物已不存在：%s" % artifact)
    try:
        resolved = artifact.resolve()
        relative = resolved.relative_to(root)
    except (OSError, ValueError) as exc:
        raise PipelineInputError("旧 checkpoint 产物越出当前 Output：%s" % artifact) from exc
    if not relative.parts or relative.parts[0] == RUNTIME_DIR_NAME:
        raise PipelineInputError("旧 checkpoint 不能把 Output 根/runtime 记为阶段产物：%s" % artifact)
    return resolved


def _validate_legacy_output_migration(
    root: Path,
    checkpoint: Mapping[str, Any],
    task_id: str,
    experiment_id: str,
) -> Dict[str, Any]:
    """Validate a v1 Output without trusting it for scientific stage reuse."""

    if checkpoint.get("schema") != LEGACY_CHECKPOINT_SCHEMA:
        raise PipelineInputError("旧 Output checkpoint schema 不受支持。")
    if str(checkpoint.get("taskId", "") or "") != str(task_id):
        raise PipelineInputError("旧 Output 的 taskId 与当前任务不一致，不能自动认领。")
    if str(checkpoint.get("experimentId", "") or "") != str(experiment_id):
        raise PipelineInputError("旧 Output 的 experimentId 与当前路线不一致，不能自动认领。")
    legacy_root = str(checkpoint.get("outputRoot", "") or "").strip()
    if legacy_root and os.path.normcase(os.path.normpath(legacy_root)) != os.path.normcase(os.path.normpath(str(root))):
        raise PipelineInputError("旧 Output checkpoint 已绑定其他目录，拒绝复制后认领。")
    stages = checkpoint.get("stages", {})
    if not isinstance(stages, Mapping) or not stages:
        raise PipelineInputError("旧 Output checkpoint 没有可验证的阶段记录。")
    if not isinstance(checkpoint.get("stageOrder", []), list):
        raise PipelineInputError("旧 Output checkpoint.stageOrder 格式无效。")

    try:
        for _ in iter_files_no_reparse(root):
            pass
    except UnsafePathError as exc:
        raise PipelineInputError("旧 Output 含链接/junction，不能自动迁移：%s" % exc) from exc

    queue_manifest = root / "queue_manifest.json"
    queue_manifest_recorded = False
    valid_completed_stages = 0
    artifact_count = 0
    allowed_statuses = {"pending", "running", "completed", "failed", "interrupted", "invalidated"}
    for stage_id, stage in stages.items():
        if not isinstance(stage, Mapping):
            raise PipelineInputError("旧 checkpoint 阶段不是对象：%s" % stage_id)
        status = str(stage.get("status", "") or "")
        if status and status not in allowed_statuses:
            raise PipelineInputError("旧 checkpoint 阶段状态无效：%s/%s" % (stage_id, status))
        records = stage.get("artifacts", [])
        if not isinstance(records, list):
            raise PipelineInputError("旧 checkpoint 阶段 artifacts 不是列表：%s" % stage_id)
        stage_valid_records = 0
        for expected in records:
            if not isinstance(expected, Mapping):
                raise PipelineInputError("旧 checkpoint 含无效 artifact record：%s" % stage_id)
            artifact = _legacy_owned_artifact(expected.get("path", ""), root)
            current = _legacy_artifact_record(artifact)
            if (
                not bool(expected.get("valid", False))
                or not current.get("valid")
                or str(current.get("kind", "")) != str(expected.get("kind", ""))
                or int(current.get("size", 0) or 0) != int(expected.get("size", 0) or 0)
                or str(current.get("digest", "")) != str(expected.get("digest", ""))
            ):
                raise PipelineInputError("旧 checkpoint 产物签名已变化，不能自动认领：%s" % artifact)
            artifact_count += 1
            stage_valid_records += 1
            if os.path.normcase(str(artifact)) == os.path.normcase(str(queue_manifest.resolve())):
                queue_manifest_recorded = True
        if status == "completed" and stage_valid_records:
            valid_completed_stages += 1

    if valid_completed_stages <= 0 or artifact_count <= 0 or not queue_manifest_recorded:
        raise PipelineInputError("旧 Output 缺少已完成阶段及其可信 queue_manifest 产物，不能自动认领。")
    manifest = read_json(queue_manifest)
    if not isinstance(manifest, Mapping):
        raise PipelineInputError("旧 Output 的 queue_manifest.json 无法读取。")
    if str(manifest.get("taskId", "") or "") != str(task_id):
        raise PipelineInputError("旧 queue_manifest.taskId 与当前任务不一致。")
    if str(manifest.get("experimentId", "") or "") != str(experiment_id):
        raise PipelineInputError("旧 queue_manifest.experimentId 与当前路线不一致。")
    outputs = manifest.get("outputs", {})
    manifest_root_text = str(outputs.get("outputDir", "") or "") if isinstance(outputs, Mapping) else ""
    manifest_root = Path(manifest_root_text).expanduser()
    if not manifest_root_text or not manifest_root.is_absolute():
        raise PipelineInputError("旧 queue_manifest 缺少绝对 outputs.outputDir。")
    try:
        manifest_root_resolved = manifest_root.resolve()
    except OSError as exc:
        raise PipelineInputError("旧 queue_manifest.outputs.outputDir 无法解析。") from exc
    if os.path.normcase(str(manifest_root_resolved)) != os.path.normcase(str(root)):
        raise PipelineInputError("旧 queue_manifest 绑定其他 Output，拒绝复制后认领。")
    return {
        "schema": LEGACY_CHECKPOINT_SCHEMA,
        "runId": str(checkpoint.get("runId", "") or ""),
        "taskId": str(task_id),
        "experimentId": str(experiment_id),
        "validatedArtifacts": artifact_count,
        "validatedCompletedStages": valid_completed_stages,
    }


def _normalized_absolute_root(path_value: object) -> str:
    text = str(path_value or "").strip()
    path = Path(text).expanduser()
    if not text or not path.is_absolute():
        return ""
    return os.path.normcase(os.path.normpath(str(_lexical_absolute_path(path))))


def _output_evidence_context(
    payload: object,
    root: Path,
) -> Optional[Tuple[str, str]]:
    """Return task/route for one exact-root checkpoint/preflight/queue proof."""

    if not isinstance(payload, Mapping):
        return None
    schema = str(payload.get("schema", "") or "")
    evidence_root = ""
    if schema == CHECKPOINT_SCHEMA:
        if (
            not str(payload.get("implementationVersion", "") or "").strip()
            or not str(payload.get("runId", "") or "").strip()
            or not isinstance(payload.get("stages", {}), Mapping)
        ):
            return None
        evidence_root = _normalized_absolute_root(payload.get("outputRoot", ""))
    elif schema == PREFLIGHT_SCHEMA:
        if not str(payload.get("implementationVersion", "") or "").strip():
            return None
        evidence_root = _normalized_absolute_root(payload.get("outputRoot", ""))
    elif schema == "huangsir.radiomics.queue_manifest.v2":
        outputs = payload.get("outputs", {})
        if not isinstance(outputs, Mapping):
            return None
        evidence_root = _normalized_absolute_root(outputs.get("outputDir", ""))
    else:
        return None
    if evidence_root != _normalized_absolute_root(root):
        return None
    task = str(payload.get("taskId", "") or "").strip()
    experiment = str(payload.get("experimentId", "") or "").strip()
    if not task or not experiment:
        return None
    return task, experiment


def _read_output_evidence(root: Path) -> List[Mapping[str, Any]]:
    """Read only fixed, non-reparse evidence paths from an Output tree."""

    candidates = (
        (root / RUNTIME_DIR_NAME / "checkpoint.json", "Output checkpoint"),
        (root / RUNTIME_DIR_NAME / "preflight_report.json", "Output preflight report"),
        (root / "preflight_report.json", "Output preflight report"),
        (root / "queue_manifest.json", "Output queue manifest"),
    )
    payloads: List[Mapping[str, Any]] = []
    for path, label in candidates:
        _assert_output_path_no_reparse(path, root, label, "file")
        if not path.exists():
            continue
        payload = read_json(path)
        if isinstance(payload, Mapping):
            payloads.append(payload)
    return payloads


def _strict_json_mapping(payload: bytes, label: str) -> Dict[str, Any]:
    def reject_duplicate_keys(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
        result: Dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate key: %s" % key)
            result[key] = value
        return result

    def reject_non_finite(value: str) -> None:
        raise ValueError("non-finite number: %s" % value)

    try:
        decoded = payload.decode("utf-8")
        parsed = json.loads(
            decoded,
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=reject_non_finite,
        )
    except (UnicodeDecodeError, ValueError, json.JSONDecodeError, RecursionError) as exc:
        raise PipelineInputError("%s 不是可安全迁移的 UTF-8 JSON。" % label) from exc
    if not isinstance(parsed, dict):
        raise PipelineInputError("%s 的 JSON 根节点必须是对象。" % label)
    return parsed


def _legacy_protocol_only_payload(
    root: Path,
    task_id: str,
    experiment_id: str,
) -> Optional[Tuple[Dict[str, Any], bytes, os.stat_result]]:
    """Validate an exact-one-file legacy Output without trusting its science payload."""

    if not root.exists():
        return None
    protocol_path = root / "research_protocol.json"
    try:
        entries = list(root.iterdir())
    except OSError as exc:
        raise PipelineInputError("无法检查旧版 Output 目录内容：%s" % root) from exc
    if len(entries) != 1 or entries[0] != protocol_path:
        return None
    if not task_id or not experiment_id:
        raise PipelineInputError(
            "检测到旧版仅协议 Output，但当前操作没有完整的任务和路线上下文；"
            "请选择新的空 Output。"
        )

    _assert_output_path_no_reparse(
        protocol_path,
        root,
        "旧版 research_protocol.json",
        "file",
    )
    try:
        before = protocol_path.lstat()
    except OSError as exc:
        raise PipelineInputError("无法读取旧版 research_protocol.json 元数据。") from exc
    if int(getattr(before, "st_nlink", 1) or 1) != 1:
        raise PipelineInputError("旧版 research_protocol.json 不能是硬链接；请选择新的空 Output。")
    if before.st_size <= 0 or before.st_size > LEGACY_PROTOCOL_MAX_BYTES:
        raise PipelineInputError(
            "旧版 research_protocol.json 大小异常，无法自动迁移；请选择新的空 Output。"
        )
    try:
        source = protocol_path.read_bytes()
    except OSError as exc:
        raise PipelineInputError("无法读取旧版 research_protocol.json。") from exc
    if len(source) != before.st_size:
        raise PipelineInputError("旧版 research_protocol.json 在校验期间发生变化，已停止迁移。")

    payload = _strict_json_mapping(source, "旧版 research_protocol.json")
    schema = str(payload.get("schema", "") or "")
    if schema not in SUPPORTED_RESEARCH_PROTOCOL_SCHEMAS:
        raise PipelineInputError(
            "旧版 research_protocol.json 格式不受支持（%s）；请选择新的空 Output。"
            % (schema or "missing schema")
        )
    if str(payload.get("taskId", "") or "") != task_id:
        raise PipelineInputError("旧版研究方案与当前任务不一致，已拒绝自动迁移。")
    if str(payload.get("experimentId", "") or "") != experiment_id:
        raise PipelineInputError("旧版研究方案与当前科研路线不一致，已拒绝自动迁移。")

    protocol_id = str(payload.get("protocolId", "") or "")
    nested = payload.get("protocol", {})
    if not protocol_id or not isinstance(nested, Mapping):
        raise PipelineInputError("旧版研究方案缺少可验证的 protocolId 或 protocol 对象。")
    nested_id = str(nested.get("id", "") or "")
    nested_task = str(nested.get("taskId", "") or "")
    nested_experiment = str(nested.get("experimentId", "") or "")
    if nested_id and nested_id != protocol_id:
        raise PipelineInputError("旧版研究方案内外层 protocolId 不一致，已拒绝自动迁移。")
    if nested_task and nested_task != task_id:
        raise PipelineInputError("旧版研究方案内层任务身份不一致，已拒绝自动迁移。")
    if nested_experiment and nested_experiment != experiment_id:
        raise PipelineInputError("旧版研究方案内层路线身份不一致，已拒绝自动迁移。")
    if schema.endswith(".expert.v1"):
        if protocol_id != "expert_custom" or nested_id != "expert_custom":
            raise PipelineInputError("旧版专家研究方案身份不完整，已拒绝自动迁移。")
        if nested_task != task_id or nested_experiment != experiment_id:
            raise PipelineInputError("旧版专家研究方案缺少完整的内层任务身份。")
    else:
        from .protocols import protocol_by_id

        protocol_by_id(experiment_id, protocol_id, task_id)

    try:
        after = protocol_path.lstat()
        confirmed = protocol_path.read_bytes()
    except OSError as exc:
        raise PipelineInputError("旧版 research_protocol.json 在复核期间无法读取。") from exc
    identity_before = (
        getattr(before, "st_dev", None),
        getattr(before, "st_ino", None),
        before.st_size,
        getattr(before, "st_mtime_ns", None),
        getattr(before, "st_nlink", 1),
    )
    identity_after = (
        getattr(after, "st_dev", None),
        getattr(after, "st_ino", None),
        after.st_size,
        getattr(after, "st_mtime_ns", None),
        getattr(after, "st_nlink", 1),
    )
    if identity_before != identity_after or source != confirmed:
        raise PipelineInputError("旧版 research_protocol.json 在迁移校验期间发生变化，已停止迁移。")
    return payload, source, after


def _migrate_legacy_protocol_only_output(
    root: Path,
    checkpoint_path_value: Path,
    task_id: str,
    experiment_id: str,
) -> Optional[Dict[str, Any]]:
    candidate = _legacy_protocol_only_payload(root, task_id, experiment_id)
    if candidate is None:
        return None
    payload, source, status = candidate
    migrated_at = utc_now()
    source_digest = hashlib.sha256(source).hexdigest()
    history_dir = checkpoint_path_value.parent / "history"
    archive = history_dir / (
        "research_protocol_legacy_%s_%s.json"
        % (datetime.utcnow().strftime("%Y%m%d_%H%M%S"), uuid.uuid4().hex[:8])
    )
    migration: Dict[str, Any] = {
        "schema": LEGACY_PROTOCOL_MIGRATION_SCHEMA,
        "migratedAt": migrated_at,
        "sourceFile": "research_protocol.json",
        "sourceSchema": str(payload.get("schema", "") or ""),
        "sourceTaskId": task_id,
        "sourceExperimentId": experiment_id,
        "sourceProtocolId": str(payload.get("protocolId", "") or ""),
        "sourceSize": int(status.st_size),
        "sourceSha256": source_digest,
        "protocolArchive": "",
        "protocolSnapshot": payload,
    }
    checkpoint = {
        "schema": CHECKPOINT_SCHEMA,
        "implementationVersion": LEGACY_PROTOCOL_IMPLEMENTATION_VERSION,
        "runId": uuid.uuid4().hex,
        "outputRoot": str(root),
        "taskId": task_id,
        "experimentId": experiment_id,
        "status": "legacy_migrated",
        "createdAt": migrated_at,
        "stageOrder": [],
        "stages": {},
        "legacyMigration": migration,
    }
    # Persist the zero-stage checkpoint first. Even if the convenience archive
    # cannot be created, the original protocol remains recoverable from the
    # embedded snapshot and can never grant stage-resume or cleanup authority.
    atomic_write_json(checkpoint_path_value, checkpoint)
    try:
        _atomic_write_bytes(archive, source)
    except OSError:
        migration["archiveStatus"] = "checkpoint_snapshot_only"
    else:
        migration["archiveStatus"] = "archived"
        migration["protocolArchive"] = str(archive)
    atomic_write_json(checkpoint_path_value, checkpoint)
    return migration


def _output_is_marker_only(root: Path, marker: Path) -> bool:
    """Treat an empty Output plus its ownership marker as an empty claim."""

    if not root.exists():
        return True
    try:
        root_entries = list(root.iterdir())
    except OSError:
        return False
    runtime = root / RUNTIME_DIR_NAME
    if not root_entries:
        return True
    if len(root_entries) != 1 or root_entries[0] != runtime or not runtime.is_dir():
        return False
    try:
        runtime_entries = list(runtime.iterdir())
    except OSError:
        return False
    allowed_metadata = {marker, runtime / "run.lock"}
    return not runtime_entries or (
        all(entry in allowed_metadata for entry in runtime_entries)
        and (not marker.exists() or marker.is_file())
    )


def _output_is_bound_expert_configuration_only(root: Path, marker: Path) -> bool:
    """Allow repeat expert saves without trusting unrelated Output files.

    The first expert save claims an empty Output, then writes only the three
    user-selected configuration artifacts.  Those files are not checkpoint
    evidence, so a later save used to reject the very Output that the product
    had just created.  A valid task-bound ownership marker is sufficient for
    this narrow configuration-only state; arbitrary files and runtime payloads
    remain outside the allow-list and continue to fail closed.
    """

    if not root.exists():
        return False
    runtime = root / RUNTIME_DIR_NAME
    configuration_paths = {root / name for name in EXPERT_CONFIGURATION_FILES}
    try:
        root_entries = set(root.iterdir())
    except OSError:
        return False
    if not root_entries.intersection(configuration_paths):
        return False
    if not root_entries.issubset(configuration_paths | {runtime}):
        return False
    for path in configuration_paths.intersection(root_entries):
        _assert_output_path_no_reparse(path, root, "专家参数配置", "file")
    if runtime not in root_entries:
        return False
    try:
        runtime_entries = set(runtime.iterdir())
    except OSError:
        return False
    return runtime_entries.issubset({marker, runtime / "run.lock"})


def ensure_pipeline_output_ownership(
    output_dir: object,
    ownership_evidence: Optional[Mapping[str, Any]] = None,
    task_id: str = "",
    experiment_id: str = "",
) -> Path:
    """Claim an empty/known Pipeline Output before patient-derived writes."""

    raw_root = Path(str(output_dir)).expanduser()
    # Validate the lexical path before resolve(): a non-existent Output below
    # an ancestor junction would otherwise be canonicalised outside the user's
    # selected tree and silently claimed there.
    _assert_path_ancestors_no_reparse(raw_root, "Pipeline Output")
    if raw_root.exists() and (raw_root.is_symlink() or _is_reparse_point(raw_root)):
        raise PipelineInputError("拒绝把符号链接或 junction 作为 Pipeline Output：%s" % raw_root)
    root = raw_root.resolve()
    if root.parent == root:
        raise PipelineInputError("拒绝把文件系统根目录作为 Pipeline Output：%s" % root)
    if root.exists() and not root.is_dir():
        raise PipelineInputError("Pipeline Output 必须是目录：%s" % root)

    runtime = root / RUNTIME_DIR_NAME
    marker = runtime / OUTPUT_OWNERSHIP_FILE
    # A valid marker is not permission to skip runtime-path validation.  Check
    # checkpoint/history/run.lock (including broken links) before the early
    # return and before any metadata read can follow an attacker-controlled
    # reparse point.
    _validate_known_runtime_paths(root)
    marker_payload = read_json(marker) if marker.exists() else None
    normalized_root = _normalized_absolute_root(root)
    marker_valid = bool(
        marker_payload
        and marker_payload.get("schema") == OUTPUT_OWNERSHIP_SCHEMA
        and marker_payload.get("owner") == "huangsir-radiomics-pipeline"
        and _normalized_absolute_root(marker_payload.get("outputRoot", "")) == normalized_root
    )
    checkpoint_path_value = runtime / "checkpoint.json"
    marker_only = _output_is_marker_only(root, marker)
    requested_task = str(task_id or "").strip()
    requested_experiment = str(experiment_id or "").strip()
    if bool(requested_task) != bool(requested_experiment):
        raise PipelineInputError("Pipeline Output ownership 校验必须同时提供 taskId 与 experimentId。")
    marker_task = str(marker_payload.get("taskId", "") or "").strip() if marker_valid else ""
    marker_experiment = (
        str(marker_payload.get("experimentId", "") or "").strip() if marker_valid else ""
    )
    if bool(marker_task) != bool(marker_experiment):
        raise PipelineInputError("Output ownership marker 的任务/路线绑定不完整，拒绝继续覆盖。")
    if (
        marker_valid
        and not marker_only
        and requested_task
        and marker_task
        and (requested_task, requested_experiment) != (marker_task, marker_experiment)
    ):
        raise PipelineInputError(
            "Output ownership marker 已绑定其他任务/路线（%s/%s），当前为 %s/%s；拒绝跨任务覆盖。"
            % (marker_task, marker_experiment, requested_task, requested_experiment)
        )

    evidence_payloads: List[Mapping[str, Any]] = []
    if isinstance(ownership_evidence, Mapping):
        evidence_payloads.append(ownership_evidence)
    evidence_payloads.extend(_read_output_evidence(root))
    evidence_contexts = [
        context
        for context in (_output_evidence_context(payload, root) for payload in evidence_payloads)
        if context is not None
    ]
    expected_context: Optional[Tuple[str, str]] = None
    if requested_task:
        expected_context = (requested_task, requested_experiment)
    elif marker_task:
        expected_context = (marker_task, marker_experiment)
    else:
        unique_contexts = sorted(set(evidence_contexts))
        if len(unique_contexts) == 1:
            expected_context = unique_contexts[0]
    evidence_valid = bool(expected_context and expected_context in evidence_contexts)
    bound_task = expected_context[0] if expected_context else ""
    bound_experiment = expected_context[1] if expected_context else ""
    legacy_migration = None
    disk_checkpoint = read_json(checkpoint_path_value) if checkpoint_path_value.exists() else None
    if (
        not evidence_valid
        and isinstance(disk_checkpoint, Mapping)
        and disk_checkpoint.get("schema") == LEGACY_CHECKPOINT_SCHEMA
    ):
        if not str(task_id or "").strip() or not str(experiment_id or "").strip():
            raise PipelineInputError(
                "检测到旧版 Pipeline Output，但当前操作没有任务/路线上下文，不能安全自动认领。"
                "请先从原任务页面运行数据预检，或选择新的空 Output。"
            )
        try:
            legacy_migration = _validate_legacy_output_migration(
                root,
                disk_checkpoint,
                str(task_id),
                str(experiment_id),
            )
        except PipelineInputError as exc:
            raise PipelineInputError(
                "%s 请改用新的空 Output；如需旧结果，请先人工导出，系统不会自动覆盖。" % exc
            ) from exc
        evidence_valid = True
        bound_task = str(task_id)
        bound_experiment = str(experiment_id)
        history_dir = runtime / "history"
        history_dir.mkdir(parents=True, exist_ok=True)
        legacy_archive = history_dir / (
            "checkpoint_legacy_v1_%s_%s.json"
            % (datetime.utcnow().strftime("%Y%m%d_%H%M%S"), uuid.uuid4().hex[:8])
        )
        archived_payload = dict(disk_checkpoint)
        archived_payload.update(
            {
                "archivedAt": utc_now(),
                "archiveReason": "validated_legacy_v1_ownership_migration",
                "migratedOutputRoot": str(root),
            }
        )
        atomic_write_json(legacy_archive, archived_payload)
        legacy_migration["checkpointArchive"] = str(legacy_archive)
        atomic_write_json(
            checkpoint_path_value,
            {
                "schema": CHECKPOINT_SCHEMA,
                "implementationVersion": "legacy-v1-quarantined",
                "runId": uuid.uuid4().hex,
                "legacyRunId": str(disk_checkpoint.get("runId", "") or ""),
                "outputRoot": str(root),
                "taskId": str(task_id),
                "experimentId": str(experiment_id),
                "status": "legacy_migrated",
                "createdAt": utc_now(),
                "stageOrder": [],
                "stages": {},
                "legacyMigration": legacy_migration,
            },
        )
    if not evidence_valid and not marker_valid:
        protocol_migration = _migrate_legacy_protocol_only_output(
            root,
            checkpoint_path_value,
            requested_task,
            requested_experiment,
        )
        if protocol_migration is not None:
            legacy_migration = protocol_migration
            evidence_valid = True
            bound_task = requested_task
            bound_experiment = requested_experiment
    existing_entries = list(root.iterdir()) if root.exists() else []
    effectively_empty = _output_is_marker_only(root, marker)
    bound_expert_configuration_only = bool(
        marker_valid
        and requested_task
        and marker_task == requested_task
        and marker_experiment == requested_experiment
        and _output_is_bound_expert_configuration_only(root, marker)
    )
    if not effectively_empty and not evidence_valid and not bound_expert_configuration_only:
        raise PipelineInputError(
            "此 Output 含有无法确认归属的旧文件。为避免覆盖，系统没有写入；"
            "请选择新的空 Output，或先备份旧结果：%s"
            % "、".join(item.name for item in existing_entries[:8])
        )

    root.mkdir(parents=True, exist_ok=True)
    runtime.mkdir(parents=True, exist_ok=True)
    atomic_write_json(
        marker,
        {
            "schema": OUTPUT_OWNERSHIP_SCHEMA,
            "owner": "huangsir-radiomics-pipeline",
            "outputRoot": str(root),
            "taskId": bound_task,
            "experimentId": bound_experiment,
            "createdAt": (
                str(marker_payload.get("createdAt", "") or "") if marker_valid else utc_now()
            ) or utc_now(),
            "validatedAt": utc_now(),
            "legacyMigration": legacy_migration
            or (
                marker_payload.get("legacyMigration", {})
                if marker_valid and isinstance(marker_payload.get("legacyMigration", {}), Mapping)
                else {}
            ),
        },
    )
    return root


def purge_pipeline_derived_outputs(
    output_dir: object,
    preserve_preflight: bool = False,
    ownership_evidence: Optional[Mapping[str, Any]] = None,
) -> List[str]:
    """Delete only files explicitly fingerprinted by a v2 checkpoint.

    ``preserve_preflight`` remains part of the public call shape, but preflight
    metadata is never treated as deletion authorization.  It is overwritten
    atomically by the next preflight and is intentionally left in place here.
    """

    raw_root = Path(str(output_dir)).expanduser()
    root = ensure_pipeline_output_ownership(raw_root, ownership_evidence=ownership_evidence)
    if root.parent == root:
        raise PipelineInputError("拒绝把文件系统根目录作为 Pipeline Output 清理：%s" % root)
    if not root.exists():
        return []
    checkpoint = ownership_evidence
    if not isinstance(checkpoint, Mapping):
        checkpoint = read_json(root / RUNTIME_DIR_NAME / "checkpoint.json")
    if not isinstance(checkpoint, Mapping) or checkpoint.get("schema") != CHECKPOINT_SCHEMA:
        checkpoint = {"stages": {}}
    _assert_no_unrecorded_derived_outputs(checkpoint, root, preserve_preflight)
    return _purge_checkpoint_artifacts(checkpoint, root)


def read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    return payload if isinstance(payload, dict) else None


def runtime_dir(output_dir: object) -> Path:
    return Path(str(output_dir)) / RUNTIME_DIR_NAME


def checkpoint_path(output_dir: object) -> Path:
    return runtime_dir(output_dir) / "checkpoint.json"


def preflight_path(output_dir: object) -> Path:
    return runtime_dir(output_dir) / "preflight_report.json"


def _hash_file_content(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _emit_progress(
    callback: Optional[Callable[[str, int, int, str], None]],
    phase: str,
    completed: int,
    total: int,
    message: str,
) -> None:
    """Publish best-effort progress without making telemetry a pipeline gate."""

    if callback is None:
        return
    try:
        callback(str(phase), max(0, int(completed)), max(0, int(total)), str(message))
    except Exception:  # noqa: BLE001
        return


def _read_checkpoint_snapshot(
    path: Path,
    output_root: Path,
) -> Tuple[Dict[str, Any], Tuple[int, int, str]]:
    """Read one checkpoint payload and bind it to an exact file signature."""

    target = Path(path)
    root = Path(output_root)
    _assert_output_path_no_reparse(target, root, "checkpoint 快照", "file")
    payload_bytes = target.read_bytes()
    status = target.stat()
    signature = (
        int(status.st_size),
        int(
            getattr(
                status,
                "st_mtime_ns",
                int(status.st_mtime * 1000000000),
            )
        ),
        hashlib.sha256(payload_bytes).hexdigest(),
    )
    if len(payload_bytes) != signature[0]:
        raise PipelineInputError("checkpoint 在读取期间发生变化，系统已停止清理：%s" % target)
    try:
        decoded = json.loads(payload_bytes.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, TypeError):
        decoded = {}
    return (decoded if isinstance(decoded, dict) else {}), signature


def _validate_checkpoint_signature(
    path: Path,
    output_root: Path,
    expected_signature: Tuple[int, int, str],
) -> None:
    """Preserve a checkpoint replaced while a bounded unlink is retrying."""

    target = Path(path)
    root = Path(output_root)
    _assert_output_path_no_reparse(target, root, "checkpoint 删除前复核", "file")
    if not target.exists() and not target.is_symlink():
        return
    status = target.stat()
    current_signature = (
        int(status.st_size),
        int(
            getattr(
                status,
                "st_mtime_ns",
                int(status.st_mtime * 1000000000),
            )
        ),
        _hash_file_content(target),
    )
    if current_signature != expected_signature:
        raise PipelineInputError(
            "checkpoint 在删除重试前已变化，系统已保留并停止清理：%s" % target
        )


def fingerprint_path(
    path_value: object,
    progress_callback: Optional[Callable[[int, int], None]] = None,
) -> Dict[str, Any]:
    path_text = str(path_value or "").strip()
    if not path_text:
        return {"path": "", "kind": "missing", "exists": False, "digest": ""}
    path = Path(path_text).expanduser()
    try:
        path_status = inspect_path_no_reparse(path, allow_missing=True)
    except UnsafePathError as exc:
        raise PipelineInputError(str(exc)) from exc
    if path_status is None:
        return {"path": str(path.absolute()), "kind": "missing", "exists": False, "digest": ""}
    resolved = str(path.resolve())
    if stat.S_ISREG(path_status.st_mode):
        path_stat = path.stat()
        digest = _hash_file_content(path)
        if progress_callback is not None:
            progress_callback(1, 1)
        return {
            "path": resolved,
            "kind": "file",
            "exists": True,
            "size": int(path_stat.st_size),
            "mtimeNs": int(
                getattr(path_stat, "st_mtime_ns", int(path_stat.st_mtime * 1000000000))
            ),
            "digest": digest,
        }
    if not stat.S_ISDIR(path_status.st_mode):
        raise PipelineInputError("指纹目标既不是普通文件也不是普通目录：%s" % path)

    digest = hashlib.sha256()
    file_count = 0
    total_bytes = 0
    entries: List[Dict[str, Any]] = []
    try:
        children = sorted(iter_files_no_reparse(path), key=lambda item: str(item).lower())
    except UnsafePathError as exc:
        raise PipelineInputError(str(exc)) from exc
    if progress_callback is not None:
        progress_callback(0, len(children))
    for child in children:
        try:
            child_stat = child.stat()
            relative = str(child.relative_to(path)).replace("\\", "/")
        except OSError as exc:
            raise PipelineInputError("无法读取目录指纹文件元数据：%s（%s）" % (child, exc)) from exc
        file_count += 1
        total_bytes += int(child_stat.st_size)
        mtime_ns = int(
            getattr(child_stat, "st_mtime_ns", int(child_stat.st_mtime * 1000000000))
        )
        child_digest = _hash_file_content(child)
        entries.append(
            {
                "relativePath": relative,
                "size": int(child_stat.st_size),
                "mtimeNs": mtime_ns,
                "digest": child_digest,
            }
        )
        record = "%s\0%s\0%s\0%s" % (
            relative,
            int(child_stat.st_size),
            mtime_ns,
            child_digest,
        )
        digest.update(record.encode("utf-8", errors="surrogatepass"))
        if progress_callback is not None:
            progress_callback(file_count, len(children))
    return {
        "path": resolved,
        "kind": "directory",
        "exists": True,
        "files": file_count,
        "size": total_bytes,
        "digest": digest.hexdigest(),
        # Cleanup authorization is intentionally path-exact.  The aggregate
        # digest above detects stage staleness; this manifest is what permits a
        # future run to remove only files that the completed stage actually
        # recorded, never arbitrary later additions to an allow-listed folder.
        "entries": entries,
    }


_PRECOMPUTED_SOURCE_KEYS = {
    "deep",
    "deepsourcepath",
    "habitat",
    "habitatsourcepath",
    "he",
    "hesourcepath",
}
_PRECOMPUTED_TABLE_SUFFIXES = {".csv", ".xls", ".xlsx"}
_CONFIG_CONTENT_PATH_KEYS = {
    "habitatRegistrationEvidencePath",
    "habitatLabelCorrespondencePath",
}


def _fingerprint_path_with_dependencies(
    key: object,
    path_value: object,
    progress_callback: Optional[Callable[[int, int], None]] = None,
) -> Dict[str, Any]:
    """Fingerprint one path and the provenance closure of known table inputs."""

    record = fingerprint_path(path_value, progress_callback=progress_callback)
    normalized_key = str(key).strip().lower()
    path = Path(str(path_value or "")).expanduser()
    if (
        normalized_key not in _PRECOMPUTED_SOURCE_KEYS
        or record.get("kind") != "file"
        or path.suffix.lower() not in _PRECOMPUTED_TABLE_SUFFIXES
    ):
        return record
    dependencies = resolve_precomputed_provenance_dependencies(path)
    record["precomputedDependencies"] = {
        str(role): fingerprint_path(dependency)
        for role, dependency in sorted(dependencies.items())
    }
    return record


def _fingerprint_targets(inputs: Mapping[str, object]) -> List[Tuple[str, object]]:
    targets = [
        (str(key), value)
        for key, value in sorted(inputs.items())
        if str(value or "").strip()
    ]
    image_text = str(inputs.get("image", "") or "").strip()
    mask_text = str(inputs.get("mask", "") or "").strip()
    clinic_text = str(inputs.get("clinic", "") or "").strip()
    mapping_path = None
    if image_text and mask_text and clinic_text:
        mapping_path = find_mapping_file(
            Path(image_text).expanduser(),
            Path(mask_text).expanduser(),
            Path(clinic_text).expanduser(),
        )
    if mapping_path is not None:
        targets.append(("__deid_mapping__", mapping_path))
    return sorted(targets, key=lambda item: item[0])


def fingerprint_inputs(
    inputs: Mapping[str, object],
    progress_callback: Optional[Callable[[str, int, int, str], None]] = None,
) -> Tuple[str, Dict[str, Any]]:
    targets = _fingerprint_targets(inputs)
    target_count = max(1, len(targets))
    labels = {
        "clinic": "Clinic 表",
        "image": "Image 影像",
        "mask": "Mask 标注",
        "deep": "Deep Learning 输入",
        "habitat": "生境输入",
        "he": "HE 输入",
        "report": "报告输入",
        "multimodal": "多模态输入",
        "__deid_mapping__": "去标识映射",
    }
    details: Dict[str, Any] = {}
    for target_index, (key, value) in enumerate(targets):
        label = labels.get(str(key).strip().lower(), "输入数据")

        def publish_target_progress(
            completed: int,
            total: int,
            *,
            _target_index: int = target_index,
            _label: str = label,
        ) -> None:
            local_total = max(1, int(total or 0))
            local_completed = max(0, min(int(completed or 0), local_total))
            scaled_total = target_count * 1000
            scaled_completed = (_target_index * 1000) + int(
                1000 * float(local_completed) / float(local_total)
            )
            _emit_progress(
                progress_callback,
                "fingerprint",
                scaled_completed,
                scaled_total,
                "正在计算%s内容指纹（%d/%d 个文件）"
                % (_label, local_completed, int(total or 0)),
            )

        details[str(key)] = _fingerprint_path_with_dependencies(
            key,
            value,
            progress_callback=publish_target_progress,
        )
    if not targets:
        _emit_progress(progress_callback, "fingerprint", 1, 1, "输入内容指纹已完成")
    encoded = json.dumps(json_safe(details), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest(), details


def input_change_token(inputs: Mapping[str, object]) -> str:
    """Return a cheap token that invalidates UI caches when input files change.

    Content hashes remain authoritative in ``fingerprint_inputs``. This token
    only decides whether a previously computed UI context may be reused, so it
    binds paths to file size, mtime, ctime, and relative directory entries.
    """

    digest = hashlib.sha256()
    for key, path_value in _fingerprint_targets(inputs):
        path_text = str(path_value or "").strip()
        digest.update((str(key) + "\0" + path_text + "\0").encode("utf-8", errors="surrogatepass"))
        if not path_text:
            continue
        path = Path(path_text).expanduser()
        if (
            str(key).strip().lower() in _PRECOMPUTED_SOURCE_KEYS
            and path.suffix.lower() in _PRECOMPUTED_TABLE_SUFFIXES
        ):
            record = _fingerprint_path_with_dependencies(key, path)
            encoded = json.dumps(
                json_safe(record),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            )
            digest.update(b"precomputed-content\0")
            digest.update(encoded.encode("utf-8", errors="surrogatepass"))
            continue
        try:
            path_status = inspect_path_no_reparse(path, allow_missing=True)
            candidates = list(iter_files_no_reparse(path)) if path_status is not None else []
        except UnsafePathError as exc:
            raise PipelineInputError(str(exc)) from exc
        if not candidates:
            digest.update(b"missing\0")
            continue
        for child in candidates:
            try:
                child_stat = child.stat()
                relative = (
                    str(child.relative_to(path))
                    if path_status is not None and stat.S_ISDIR(path_status.st_mode)
                    else child.name
                )
            except (OSError, ValueError):
                digest.update((str(child) + "\0unreadable\0").encode("utf-8", errors="surrogatepass"))
                continue
            record = "%s\0%s\0%s\0%s\0" % (
                relative.replace("\\", "/"),
                int(child_stat.st_size),
                int(
                    getattr(child_stat, "st_mtime_ns", int(child_stat.st_mtime * 1000000000))
                ),
                int(
                    getattr(child_stat, "st_ctime_ns", int(child_stat.st_ctime * 1000000000))
                ),
            )
            digest.update(record.encode("utf-8", errors="surrogatepass"))
    return digest.hexdigest()


def fingerprint_config(config: Mapping[str, Any]) -> str:
    payload = _semantic_config_payload(config)
    config_files = {}
    for key in (
        "settingsPath",
        "preprocessConfigPath",
        "deepConfigPath",
        "weightPath",
        "weightsPath",
        "checkpoint",
        "checkpointPath",
        "deepSourcePath",
        "habitatSourcePath",
        "heSourcePath",
        "habitatRegistrationEvidencePath",
        "habitatLabelCorrespondencePath",
    ):
        path_value = config.get(key, "") if isinstance(config, Mapping) else ""
        if str(path_value or "").strip():
            config_files[key] = _fingerprint_path_with_dependencies(key, path_value)
    if config_files and isinstance(payload, dict):
        payload["__configFileFingerprints__"] = config_files
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def runtime_config_fingerprint(config: Mapping[str, Any]) -> str:
    """Public application contract for comparing current runtime settings."""

    return fingerprint_config(config)


def runtime_config_change_token(config: Mapping[str, Any]) -> str:
    """Cheap UI token for config values and referenced file metadata."""

    payload = _semantic_config_payload(config)
    path_tokens = {}
    for key in (
        "settingsPath",
        "preprocessConfigPath",
        "deepConfigPath",
        "weightPath",
        "weightsPath",
        "checkpoint",
        "checkpointPath",
        "deepSourcePath",
        "habitatSourcePath",
        "heSourcePath",
        "habitatRegistrationEvidencePath",
        "habitatLabelCorrespondencePath",
    ):
        value = config.get(key, "") if isinstance(config, Mapping) else ""
        if str(value or "").strip():
            if (
                key in _CONFIG_CONTENT_PATH_KEYS
                or str(key).strip().lower() in _PRECOMPUTED_SOURCE_KEYS
            ):
                path_tokens[key] = _fingerprint_path_with_dependencies(key, value)
            else:
                path_tokens[key] = input_change_token({key: value})
    if path_tokens and isinstance(payload, dict):
        payload["__configFileChangeTokens__"] = path_tokens
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


_QUEUE_DISPLAY_COUNT_KEYS = {
    "clinicalRows",
    "matched",
    "unmatched",
    "imageFiles",
    "maskFiles",
    "orphanImages",
    "orphanMasks",
    "clinicalFeatures",
    "numericClinicalFeatures",
    "categoricalClinicalFeatures",
    "minImageChannels",
    "maxImageChannels",
    "sequenceCount",
    "logicalImageChannels",
    "logicalMaskChannels",
}


def _queue_display_safe_scalar(value: object, max_length: int = 160) -> bool:
    if not isinstance(value, (str, int, float, bool)):
        return False
    if isinstance(value, float) and not math.isfinite(value):
        return False
    text = str(value)
    lowered = text.strip().casefold()
    slash_free = re.sub(r"ct/mri?", "", text, flags=re.IGNORECASE)
    if (
        len(text) > int(max_length)
        or any(character in text for character in ("\x00", "\r", "\n", "\t"))
        or lowered.startswith(("\\\\", "file://", "/", "~/", "../", "..\\"))
        or (len(text) >= 3 and text[0].isalpha() and text[1:3] in {":\\", ":/"})
        or re.search(r"[A-Za-z]:[\\/]", text) is not None
        or "\\" in text
        or "/" in slash_free
    ):
        return False
    normalized = lowered.replace("\\", "/")
    return not normalized.endswith((".nii", ".nii.gz", ".dcm", ".csv", ".xlsx"))


def _queue_manifest_display_snapshot(payload: Mapping[str, Any]) -> Dict[str, Any]:
    """Freeze the aggregate, path-free subset used by the persistent result board."""

    raw_counts = payload.get("counts", {})
    counts = {}
    if isinstance(raw_counts, Mapping):
        for key in _QUEUE_DISPLAY_COUNT_KEYS:
            value = raw_counts.get(key)
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                counts[key] = int(value)
    raw_profile = payload.get("imagingProfile", {})
    profile: Dict[str, Any] = {}
    if isinstance(raw_profile, Mapping):
        for key in (
            "schema",
            "version",
            "displayLabel",
            "confidenceLevel",
            "confidence",
            "status",
            "modality",
        ):
            value = raw_profile.get(key)
            if _queue_display_safe_scalar(value):
                profile[key] = value
        raw_route = raw_profile.get("route", {})
        if isinstance(raw_route, Mapping):
            profile["route"] = {
                key: value
                for key in (
                    "mode",
                    "preprocessProfileId",
                    "radiomicsProfileId",
                    "fallbackUsed",
                )
                for value in (raw_route.get(key),)
                if isinstance(value, (str, bool))
                and _queue_display_safe_scalar(value)
            }
        raw_roi = raw_profile.get("roi", {})
        if isinstance(raw_roi, Mapping):
            labels = raw_roi.get("labels", [])
            encoding = str(raw_roi.get("encoding", "") or "")
            profile["roi"] = {
                "encoding": encoding if _queue_display_safe_scalar(encoding, 64) else "unverified",
                "consistentLabels": bool(raw_roi.get("consistentLabels", False)),
                "labels": [
                    value
                    for value in (labels if isinstance(labels, list) else [])[:64]
                    if isinstance(value, (int, float)) and not isinstance(value, bool)
                ],
            }
        raw_channels = raw_profile.get("channels", {})
        if isinstance(raw_channels, Mapping):
            profile["channels"] = {
                key: int(value)
                for key in ("min", "max")
                for value in (raw_channels.get(key),)
                if isinstance(value, int) and not isinstance(value, bool) and value >= 0
            }
        raw_evidence = raw_profile.get("evidence", [])
        if isinstance(raw_evidence, list):
            evidence = []
            for item in raw_evidence[:12]:
                source = str(item.get("source", "") or "") if isinstance(item, Mapping) else ""
                if source and len(source) <= 80 and re.match(r"^[A-Za-z0-9_.-]+$", source):
                    evidence.append({"source": source})
            if evidence:
                profile["evidence"] = evidence
    return {
        "schema": "huangsir.radiomics.queue_display_snapshot.v1",
        "counts": counts,
        "imagingProfile": profile,
    }


def artifact_record(path_value: object) -> Dict[str, Any]:
    record = fingerprint_path(path_value)
    record["valid"] = bool(
        record.get("exists")
        and (
            (record.get("kind") == "file" and int(record.get("size", 0) or 0) > 0)
            or (record.get("kind") == "directory" and int(record.get("files", 0) or 0) > 0)
        )
    )
    path = Path(str(path_value or ""))
    if record.get("valid") and path.name == "queue_manifest.json":
        # The queue manifest intentionally uses a stable semantic digest for
        # checkpoint invalidation: later stages are allowed to append lifecycle
        # fields without changing the queue identity.  Preserve the actual byte
        # digest as separate evidence so UI previews/downloads can still
        # authenticate the exact checkpointed file instead of mistaking the
        # semantic identity for a content SHA-256.
        content_sha256 = str(record.get("digest", "") or "").strip().lower()
        payload = read_json(path)
        if not payload:
            record["valid"] = False
        else:
            outputs = payload.get("outputs", {}) if isinstance(payload.get("outputs", {}), Mapping) else {}
            stable_outputs = {
                key: outputs.get(key, "")
                for key in (
                    "outputDir",
                    "queueDir",
                    "matchedCohort",
                    "unmatchedCohort",
                    "clinicalFeatures",
                    "matchedClinical",
                    "imagingProfile",
                    "channelRegistry",
                )
            }
            identity = {
                "schema": payload.get("schema", ""),
                "taskId": payload.get("taskId", ""),
                "experimentId": payload.get("experimentId", ""),
                "inputs": payload.get("inputs", {}),
                "outputs": stable_outputs,
                "counts": payload.get("counts", {}),
                "clinicalSchema": payload.get("clinicalSchema", {}),
                "idMappingDiagnostics": payload.get("idMappingDiagnostics", {}),
                "channelRegistry": payload.get("channelRegistry", {}),
                "sequenceNames": payload.get("sequenceNames", []),
            }
            record["digest"] = fingerprint_config(identity)
            record["semantic"] = "queue_manifest_identity.v1"
            record["contentSha256"] = content_sha256
            record["displaySnapshot"] = _queue_manifest_display_snapshot(payload)
    return record


def artifact_records(paths: Iterable[object]) -> List[Dict[str, Any]]:
    return [artifact_record(path) for path in paths]


_CLI_FORMAL_REPORT_FILES = {
    "formal_report.html",
    "formal_report.docx",
    "formal_report.pdf",
    "formal_report_summary.json",
    "artifact_manifest.csv",
    "report_provenance.json",
}
_CLI_PREFLIGHT_MUTABLE_FILES = {"imaging_profile.json", "channel_registry.json"}


def _derived_relative_path_is_allowed(relative: Path) -> bool:
    return bool(
        relative.parts
        and (
            relative.parts[0] in DERIVED_OUTPUT_DIRECTORIES
            or (len(relative.parts) == 1 and relative.parts[0] in DERIVED_OUTPUT_FILES)
        )
    )


def _existing_cli_derived_files(output_root: Path) -> List[Path]:
    """Enumerate current allow-listed files without granting directory ownership."""

    files: Dict[str, Path] = {}
    for name in DERIVED_OUTPUT_DIRECTORIES:
        directory = output_root / name
        if not directory.exists() and not directory.is_symlink():
            continue
        _assert_output_path_no_reparse(
            directory,
            output_root,
            "CLI 派生目录",
            "directory",
        )
        try:
            children = iter_files_no_reparse(directory)
            for child in children:
                absolute, _relative = _lexical_output_artifact(child, output_root)
                files[os.path.normcase(str(absolute))] = absolute
        except UnsafePathError as exc:
            raise PipelineInputError("CLI 派生目录含不安全路径：%s" % exc) from exc
    for name in DERIVED_OUTPUT_FILES:
        if name in _CLI_PREFLIGHT_MUTABLE_FILES:
            continue
        candidate = output_root / name
        if not candidate.exists() and not candidate.is_symlink():
            continue
        absolute, _relative = _lexical_output_artifact(candidate, output_root)
        files[os.path.normcase(str(absolute))] = absolute
    return sorted(files.values(), key=lambda item: str(item).casefold())


def _cli_provenance_artifact_paths(output_root: Path) -> List[Path]:
    provenance_path = output_root / "formal_report" / "report_provenance.json"
    _assert_output_path_no_reparse(
        provenance_path,
        output_root,
        "CLI report provenance",
        "file",
    )
    provenance = read_json(provenance_path)
    if not isinstance(provenance, Mapping) or provenance.get("schema") != "huangsir.radiomics.report_provenance.v1":
        raise PipelineInputError("CLI 正式报告缺少最终 report_provenance.json，不能建立清理凭据。")
    artifacts = provenance.get("artifacts", [])
    if not isinstance(artifacts, list) or int(provenance.get("artifactCount", -1) or -1) != len(artifacts):
        raise PipelineInputError("CLI report provenance 的 artifactCount/列表不一致。")

    paths: Dict[str, Path] = {}
    for item in artifacts:
        if not isinstance(item, Mapping):
            raise PipelineInputError("CLI report provenance 含无效 artifact 记录。")
        relative_text = str(item.get("path", "") or "").strip().replace("/", os.sep)
        relative = Path(relative_text)
        if (
            not relative_text
            or relative.is_absolute()
            or bool(relative.drive)
            or any(part in {"", ".", ".."} for part in relative.parts)
        ):
            raise PipelineInputError("CLI report provenance 含不安全相对路径：%s" % relative_text)
        artifact, normalized_relative = _lexical_output_artifact(
            output_root / relative,
            output_root,
        )
        if not _derived_relative_path_is_allowed(normalized_relative):
            # Protocol/config files are intentionally preserved across reruns
            # and therefore never become deletion authority.
            continue
        if normalized_relative.parts[0] in _CLI_PREFLIGHT_MUTABLE_FILES:
            continue
        record = artifact_record(artifact)
        if not record.get("valid"):
            raise PipelineInputError("CLI provenance 记录的派生文件不存在或为空：%s" % artifact)
        expected_size = item.get("sizeBytes")
        if isinstance(expected_size, int) and not isinstance(expected_size, bool):
            if int(record.get("size", -1) or -1) != expected_size:
                raise PipelineInputError("CLI provenance 文件大小已变化：%s" % artifact)
        if str(item.get("hashStatus", "") or "") == "sha256":
            expected_digest = str(item.get("sha256", "") or "").strip().lower()
            if not _is_sha256(expected_digest) or _hash_file_content(artifact) != expected_digest:
                raise PipelineInputError("CLI provenance 文件哈希已变化：%s" % artifact)
        key = os.path.normcase(str(artifact))
        if key in paths:
            raise PipelineInputError("CLI report provenance 重复记录派生文件：%s" % artifact)
        paths[key] = artifact

    report_dir = output_root / "formal_report"
    for name in sorted(_CLI_FORMAL_REPORT_FILES):
        candidate = report_dir / name
        if not candidate.exists() and not candidate.is_symlink():
            continue
        artifact, _relative = _lexical_output_artifact(candidate, output_root)
        paths[os.path.normcase(str(artifact))] = artifact

    # The publication handoff package is a deterministic, contract-declared report
    # deliverable (formal_report/publication_package/** + publication_results.zip).
    # Its figures/tables/methods/manifest are bound in report_provenance.json, but
    # the copied formal_report.{html,docx,pdf} at the package root are not, so
    # without this any full CLI run that emits a publication package would fail
    # checkpoint creation.  Treat the whole package subtree and the zip as known
    # fixed report deliverables, exactly like the top-level report files above.
    publication_zip = report_dir / "publication_results.zip"
    if publication_zip.exists() or publication_zip.is_symlink():
        artifact, _relative = _lexical_output_artifact(publication_zip, output_root)
        paths[os.path.normcase(str(artifact))] = artifact
    package_dir = report_dir / "publication_package"
    if package_dir.is_dir() and not package_dir.is_symlink():
        _assert_output_path_no_reparse(
            package_dir,
            output_root,
            "CLI 论文交付包目录",
            "directory",
        )
        try:
            for child in iter_files_no_reparse(package_dir):
                artifact, _relative = _lexical_output_artifact(child, output_root)
                paths[os.path.normcase(str(artifact))] = artifact
        except UnsafePathError as exc:
            raise PipelineInputError("CLI 论文交付包含不安全路径：%s" % exc) from exc

    if os.path.normcase(str(provenance_path)) not in paths:
        raise PipelineInputError("CLI 正式报告 provenance 文件未进入固定报告产物清单。")
    return sorted(paths.values(), key=lambda item: str(item).casefold())


def write_completed_cli_checkpoint(
    output_dir: object,
    task_id: str,
    experiment_id: str,
    inputs: Mapping[str, object],
    config: Mapping[str, Any],
    preflight_report: Optional[Mapping[str, Any]] = None,
    require_report_provenance: bool = False,
) -> Dict[str, Any]:
    """Write one completed v2 checkpoint for a successful non-resumable CLI run.

    Every artifact is recorded as an individual regular file.  A later file
    added below an allow-listed derived directory is therefore unrecorded and
    blocks the next cleanup instead of being silently deleted.
    """

    root = ensure_pipeline_output_ownership(
        output_dir,
        task_id=str(task_id),
        experiment_id=str(experiment_id),
    )
    existing_files = _existing_cli_derived_files(root)
    if require_report_provenance:
        inventory = _cli_provenance_artifact_paths(root)
        inventory_keys = {os.path.normcase(str(path)) for path in inventory}
        missing_evidence = [
            path
            for path in existing_files
            if os.path.normcase(str(path)) not in inventory_keys
        ]
        if missing_evidence:
            raise PipelineInputError(
                "最终 report provenance 未覆盖全部 CLI 派生文件，拒绝建立宽泛清理授权：%s"
                % "、".join(str(path) for path in missing_evidence[:8])
            )
        inventory_source = "final_report_provenance_plus_fixed_report_files"
    else:
        # --skip-formal-report has no independent provenance file.  Snapshot
        # the current allow-listed files one by one; never record a directory.
        inventory = existing_files
        inventory_source = "exact_allowlisted_file_snapshot_without_formal_report"
    if not inventory:
        raise PipelineInputError("CLI 成功运行没有生成可记录的派生文件，拒绝写空 checkpoint。")

    records = artifact_records(inventory)
    invalid = [str(record.get("path", "") or "") for record in records if not record.get("valid")]
    if invalid:
        raise PipelineInputError("CLI 完成 checkpoint 含无效派生文件：%s" % "、".join(invalid[:8]))
    for record in records:
        artifact, relative = _lexical_output_artifact(record.get("path", ""), root)
        if not _derived_relative_path_is_allowed(relative):
            raise PipelineInputError("CLI 完成 checkpoint 试图记录非派生文件：%s" % artifact)
        if str(record.get("kind", "") or "") != "file":
            raise PipelineInputError("CLI 完成 checkpoint 只允许逐文件记录：%s" % artifact)

    input_digest = ""
    input_details: Dict[str, Any] = {}
    input_token = input_change_token(inputs)
    if (
        isinstance(preflight_report, Mapping)
        and preflight_report.get("schema") == PREFLIGHT_SCHEMA
        and str(preflight_report.get("inputFingerprint", "") or "")
        and str(preflight_report.get("inputChangeToken", "") or "") == input_token
    ):
        input_digest = str(preflight_report.get("inputFingerprint", "") or "")
        input_details = dict(preflight_report.get("inputDetails", {}) or {})
    else:
        input_digest, input_details = fingerprint_inputs(inputs)
    now = utc_now()
    stage_id = "cli_completed_run"
    checkpoint = {
        "schema": CHECKPOINT_SCHEMA,
        "implementationVersion": PIPELINE_IMPLEMENTATION_VERSION,
        "runId": uuid.uuid4().hex,
        "outputRoot": str(root),
        "taskId": str(task_id),
        "experimentId": str(experiment_id),
        "status": "completed",
        "createdAt": now,
        "updatedAt": now,
        "completedAt": now,
        "entrypoint": "cli",
        "inputFingerprint": input_digest,
        "inputDetails": input_details,
        "inputChangeToken": input_token,
        "configFingerprint": fingerprint_config(config),
        "configChangeToken": runtime_config_change_token(config),
        "config": json_safe(config),
        "inventorySource": inventory_source,
        "stageOrder": [stage_id],
        "stages": {
            stage_id: {
                "id": stage_id,
                "title": "CLI 完整运行产物",
                "uiStage": 0,
                "status": "completed",
                "completedAt": now,
                "artifacts": records,
                "result": {
                    "artifactCount": len(records),
                    "inventorySource": inventory_source,
                },
            }
        },
    }
    atomic_write_json(checkpoint_path(root), checkpoint)
    return {
        "schema": CHECKPOINT_SCHEMA,
        "status": "completed",
        "path": str(checkpoint_path(root)),
        "artifactCount": len(records),
        "inventorySource": inventory_source,
    }


def _artifact_path_is_owned(path_value: object, output_dir: object) -> bool:
    try:
        path = Path(str(path_value or "")).resolve()
        root = Path(str(output_dir)).resolve()
        relative = path.relative_to(root)
    except (OSError, ValueError):
        return False
    return bool(relative.parts) and relative.parts[0] != RUNTIME_DIR_NAME


def artifact_records_are_valid(
    records: Iterable[Mapping[str, Any]],
    output_dir: Optional[object] = None,
) -> bool:
    records = list(records)
    if not records:
        return True
    for expected in records:
        if output_dir is not None:
            try:
                _lexical_output_artifact(expected.get("path", ""), Path(str(output_dir)))
            except PipelineInputError:
                return False
            if not _artifact_path_is_owned(expected.get("path", ""), output_dir):
                return False
        current = artifact_record(expected.get("path", ""))
        if not current.get("valid"):
            return False
        if current.get("digest") != expected.get("digest"):
            return False
        if (
            expected.get("semantic") != "queue_manifest_identity.v1"
            and int(current.get("size", 0) or 0) != int(expected.get("size", 0) or 0)
        ):
            return False
    return True


def _is_sha256(value: object) -> bool:
    text = str(value or "").strip().lower()
    return len(text) == 64 and all(character in "0123456789abcdef" for character in text)


def _directory_record_files(
    record: Mapping[str, Any],
    artifact: Path,
    output_root: Path,
) -> List[Tuple[Path, Tuple[int, int, str]]]:
    """Validate a v2 directory manifest and return its exact file targets."""

    entries = record.get("entries")
    if not isinstance(entries, list) or not entries:
        raise PipelineInputError(
            "checkpoint 的目录产物缺少逐文件 entries，不能把整个目录视为可删除产物：%s。"
            "请保留该目录并改用新的空 Output，或人工核对后另行归档。" % artifact
        )

    files: List[Tuple[Path, Tuple[int, int, str]]] = []
    seen: Set[str] = set()
    aggregate = hashlib.sha256()
    total_size = 0
    for entry in entries:
        if not isinstance(entry, Mapping):
            raise PipelineInputError("checkpoint 目录 entries 含非对象记录：%s" % artifact)
        relative_text = str(entry.get("relativePath", "") or "").strip().replace("/", os.sep)
        relative = Path(relative_text)
        if (
            not relative_text
            or relative.is_absolute()
            or bool(relative.drive)
            or any(part in {"", ".", ".."} for part in relative.parts)
        ):
            raise PipelineInputError("checkpoint 目录 entries 含不安全相对路径：%s/%s" % (artifact, relative_text))
        size = entry.get("size")
        mtime_ns = entry.get("mtimeNs")
        child_digest = str(entry.get("digest", "") or "").strip().lower()
        if (
            not isinstance(size, int)
            or isinstance(size, bool)
            or size < 0
            or not isinstance(mtime_ns, int)
            or isinstance(mtime_ns, bool)
            or mtime_ns < 0
            or not _is_sha256(child_digest)
        ):
            raise PipelineInputError("checkpoint 目录 entries 的文件签名无效：%s/%s" % (artifact, relative_text))
        target, target_relative = _lexical_output_artifact(artifact / relative, output_root)
        try:
            target.relative_to(artifact)
        except ValueError as exc:
            raise PipelineInputError("checkpoint 目录 entry 越出其产物目录：%s" % target) from exc
        key = os.path.normcase(str(target))
        if key in seen:
            raise PipelineInputError("checkpoint 目录 entries 重复记录文件：%s" % target)
        seen.add(key)
        normalized_relative = str(target_relative.relative_to(artifact.relative_to(output_root))).replace("\\", "/")
        aggregate.update(
            ("%s\0%s\0%s\0%s" % (normalized_relative, size, mtime_ns, child_digest)).encode(
                "utf-8", errors="surrogatepass"
            )
        )
        total_size += int(size)
        files.append((target, (int(size), int(mtime_ns), child_digest)))

    record_file_count = record.get("files")
    record_total_size = record.get("size")
    if (
        not isinstance(record_file_count, int)
        or isinstance(record_file_count, bool)
        or not isinstance(record_total_size, int)
        or isinstance(record_total_size, bool)
        or record_file_count != len(files)
        or record_total_size != total_size
        or str(record.get("digest", "") or "").strip().lower() != aggregate.hexdigest()
    ):
        raise PipelineInputError("checkpoint 目录 entries 与聚合签名不一致，拒绝据此清理：%s" % artifact)
    return files


def _checkpoint_cleanup_plan(
    checkpoint: Mapping[str, Any],
    output_dir: object,
    recovery_roots: Optional[List[Path]] = None,
    validated_files: Optional[
        Dict[str, Tuple[Path, Tuple[int, int, str], str]]
    ] = None,
) -> Tuple[List[Path], List[Path]]:
    """Build an all-or-nothing exact cleanup plan from stage artifact records.

    The plan is fully validated before the first unlink.  Directory records
    authorize only the regular files listed in their v2 ``entries`` manifest;
    any later file in that directory aborts cleanup and remains untouched.
    """

    stages = checkpoint.get("stages", {}) if isinstance(checkpoint, Mapping) else {}
    if not isinstance(stages, Mapping):
        return [], []
    output_root = _lexical_absolute_path(output_dir)
    recorded_files: Dict[
        str,
        Tuple[Path, Tuple[int, int, str], str, Path],
    ] = {}
    recorded_directories: Dict[str, Path] = {}
    for stage in stages.values():
        if not isinstance(stage, Mapping):
            continue
        records = stage.get("artifacts", [])
        if not isinstance(records, list):
            raise PipelineInputError("checkpoint 阶段 artifacts 不是列表，拒绝清理。")
        for record in records:
            if not isinstance(record, Mapping):
                raise PipelineInputError("checkpoint 含无效 artifact record，拒绝清理。")
            path_text = str(record.get("path", "") or "").strip()
            if not path_text:
                continue
            artifact, relative = _lexical_output_artifact(path_text, output_root)
            top_level = relative.parts[0]
            kind = str(record.get("kind", "") or "")
            allowed = top_level in DERIVED_OUTPUT_DIRECTORIES or (
                len(relative.parts) == 1 and top_level in DERIVED_OUTPUT_FILES
            )
            if not allowed:
                raise PipelineInputError("checkpoint 记录了非 allowlist 阶段产物，拒绝清理：%s" % artifact)
            if kind == "directory":
                if top_level == "ai_requests":
                    raise PipelineInputError(
                        "ai_requests 必须逐文件记录，不能把目录作为清理授权：%s" % artifact
                    )
                if not artifact.exists() and not artifact.is_symlink():
                    # There is nothing left to authorize or preserve.  This
                    # also lets a manually removed legacy directory stop
                    # blocking an otherwise safe rerun.
                    continue
                recorded_directories[os.path.normcase(str(artifact))] = artifact
                for target, signature in _directory_record_files(record, artifact, output_root):
                    key = os.path.normcase(str(target))
                    previous = recorded_files.get(key)
                    if previous is not None and (previous[1] != signature or previous[2]):
                        raise PipelineInputError("checkpoint 对同一阶段文件记录了冲突签名：%s" % target)
                    recorded_files[key] = (target, signature, "", artifact)
            elif kind == "file":
                file_size = record.get("size")
                file_mtime = record.get("mtimeNs")
                if (
                    not isinstance(file_size, int)
                    or isinstance(file_size, bool)
                    or file_size < 0
                    or not isinstance(file_mtime, int)
                    or isinstance(file_mtime, bool)
                    or file_mtime < 0
                    or not _is_sha256(record.get("digest"))
                ):
                    raise PipelineInputError("checkpoint 文件产物缺少有效 digest，拒绝清理：%s" % artifact)
                signature = (
                    int(file_size),
                    int(file_mtime),
                    str(record.get("digest", "") or "").strip().lower(),
                )
                semantic = str(record.get("semantic", "") or "").strip()
                if semantic and semantic != "queue_manifest_identity.v1":
                    raise PipelineInputError(
                        "checkpoint 文件产物含未知语义签名，拒绝清理：%s" % artifact
                    )
                key = os.path.normcase(str(artifact))
                previous = recorded_files.get(key)
                if previous is not None and (
                    previous[1] != signature or previous[2] != semantic
                ):
                    raise PipelineInputError("checkpoint 对同一阶段文件记录了冲突签名：%s" % artifact)
                recorded_files[key] = (artifact, signature, semantic, artifact)
            elif artifact.exists() or artifact.is_symlink():
                raise PipelineInputError("checkpoint 产物类型不足以授权删除，已保留：%s" % artifact)

    # Validate the complete tree before deleting anything.  A directory may be
    # covered by several stage records, so compare against the union of every
    # recorded file rather than treating one record in isolation.
    recorded_keys = set(recorded_files)
    for directory in recorded_directories.values():
        if not directory.exists() and not directory.is_symlink():
            continue
        _assert_output_path_no_reparse(directory, output_root, "checkpoint 目录产物", "directory")
        try:
            current_files = list(iter_files_no_reparse(directory))
        except UnsafePathError as exc:
            raise PipelineInputError("阶段目录含链接/junction，拒绝清理：%s" % exc) from exc
        unknown = [
            child
            for child in current_files
            if os.path.normcase(str(_lexical_absolute_path(child))) not in recorded_keys
        ]
        if unknown:
            if recovery_roots is not None:
                recovery_roots.append(directory)
                continue
            raise PipelineInputError(
                "阶段目录含 checkpoint 未记录文件，系统已全部保留并停止覆盖：%s"
                % "、".join(str(item) for item in unknown[:8])
            )
    for target, signature, semantic, quarantine_root in recorded_files.values():
        if not target.exists() and not target.is_symlink():
            if (
                recovery_roots is not None
                and quarantine_root != target
                and quarantine_root.exists()
            ):
                recovery_roots.append(quarantine_root)
            continue
        _assert_output_path_no_reparse(target, output_root, "checkpoint 逐文件产物", "file")
        if semantic == "queue_manifest_identity.v1":
            current = artifact_record(target)
            if (
                current.get("semantic") != semantic
                or str(current.get("digest", "") or "").strip().lower() != signature[2]
            ):
                if recovery_roots is not None:
                    recovery_roots.append(quarantine_root)
                    continue
                raise PipelineInputError(
                    "checkpoint 记录的队列清单身份已变化，系统已保留并停止覆盖：%s" % target
                )
            continue
        current_status = target.stat()
        current_signature = (
            int(current_status.st_size),
            int(
                getattr(
                    current_status,
                    "st_mtime_ns",
                    int(current_status.st_mtime * 1000000000),
                )
            ),
            _hash_file_content(target),
        )
        if current_signature != signature:
            if recovery_roots is not None:
                recovery_roots.append(quarantine_root)
                continue
            raise PipelineInputError(
                "checkpoint 记录的阶段文件已被修改，系统已保留并停止覆盖：%s" % target
            )

    if validated_files is not None:
        validated_files.clear()
        validated_files.update(
            {
                key: (item[0], item[1], item[2])
                for key, item in recorded_files.items()
            }
        )

    return (
        [item[0] for item in recorded_files.values()],
        list(recorded_directories.values()),
    )


def _assert_no_unrecorded_derived_outputs(
    checkpoint: Mapping[str, Any],
    output_dir: object,
    preserve_preflight: bool,
) -> None:
    """Fail before global cleanup if any allow-listed output is unrecorded."""

    output_root = _lexical_absolute_path(output_dir)
    recorded_files, _recorded_directories = _checkpoint_cleanup_plan(checkpoint, output_root)
    recorded_keys = {os.path.normcase(str(path)) for path in recorded_files}
    preserved_files = (
        {"imaging_profile.json", "channel_registry.json"}
        if preserve_preflight
        else set()
    )
    unknown: List[Path] = []
    for name in DERIVED_OUTPUT_DIRECTORIES:
        directory = output_root / name
        if not directory.exists() and not directory.is_symlink():
            continue
        _assert_output_path_no_reparse(directory, output_root, "Pipeline 派生目录", "directory")
        try:
            for child in iter_files_no_reparse(directory):
                if os.path.normcase(str(_lexical_absolute_path(child))) not in recorded_keys:
                    unknown.append(child)
        except UnsafePathError as exc:
            raise PipelineInputError("Pipeline 派生目录含链接/junction，拒绝全局清理：%s" % exc) from exc
    for name in DERIVED_OUTPUT_FILES:
        target = output_root / name
        if name in preserved_files or (not target.exists() and not target.is_symlink()):
            continue
        _assert_output_path_no_reparse(target, output_root, "Pipeline 派生文件", "file")
        if os.path.normcase(str(target)) not in recorded_keys:
            unknown.append(target)
    if unknown:
        raise PipelineInputError(
            "Output 含 checkpoint 未记录的派生产物；为保护后来放入的用户文件，系统已停止全局清理：%s"
            % "、".join(str(item) for item in unknown[:8])
        )


def _quarantine_modified_checkpoint_files(
    files: Iterable[Path],
    output_dir: object,
) -> List[str]:
    """Atomically preserve modified stage files before an automatic rerun."""

    output_root = _lexical_absolute_path(output_dir)
    candidates: Dict[str, Path] = {}
    for path in files:
        candidate, _relative = _lexical_output_artifact(str(path), output_root)
        candidates[os.path.normcase(str(candidate))] = candidate
    ordered = sorted(candidates.values(), key=lambda item: (len(item.parts), str(item)))
    quarantine_roots: List[Path] = []
    for candidate in ordered:
        nested = False
        for existing in quarantine_roots:
            try:
                candidate.relative_to(existing)
                nested = True
                break
            except ValueError:
                continue
        if not nested:
            quarantine_roots.append(candidate)
    if not quarantine_roots:
        return []

    _validate_known_runtime_paths(output_root)
    history = output_root / RUNTIME_DIR_NAME / "history"
    history.mkdir(parents=True, exist_ok=True)
    _assert_output_path_no_reparse(history, output_root, "Output checkpoint history", "directory")

    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S_%f")
    batch_token = uuid.uuid4().hex[:12]
    manifest = history / ("artifact_quarantine_%s_%s.json" % (timestamp, batch_token))
    entries: List[Dict[str, Any]] = []
    for index, target in enumerate(quarantine_roots):
        try:
            target_status = inspect_path_no_reparse(target, allow_missing=True)
        except UnsafePathError as exc:
            raise PipelineInputError("被修改的阶段产物路径不安全：%s" % exc) from exc
        if target_status is None:
            raise PipelineInputError("准备保全时阶段产物已消失，已停止重跑：%s" % target)
        if stat.S_ISREG(target_status.st_mode):
            target_kind = "file"
        elif stat.S_ISDIR(target_status.st_mode):
            target_kind = "directory"
        else:
            raise PipelineInputError("被修改的阶段产物类型不安全，已停止重跑：%s" % target)
        _assert_output_path_no_reparse(
            target,
            output_root,
            "被修改的阶段产物",
            target_kind,
        )
        relative = str(target.relative_to(output_root)).replace("\\", "/")
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", target.name).strip("._")
        safe_name = (safe_name or "artifact")[:80]
        destination = history / (
            "artifact_quarantine_%s_%s_%03d_%s"
            % (timestamp, batch_token, index, safe_name)
        )
        _assert_output_path_no_reparse(destination, output_root, "阶段产物保全目标")
        entries.append(
            {
                "originalPath": str(target),
                "relativePath": relative,
                "quarantinePath": str(destination),
                "kind": target_kind,
                "state": "planned",
                "beforeMove": fingerprint_path(target),
            }
        )

    payload: Dict[str, Any] = {
        "schema": "huangsir.radiomics.artifact_quarantine.v1",
        "status": "preparing",
        "createdAt": utc_now(),
        "reason": "checkpoint_artifact_modified_before_automatic_rerun",
        "entries": entries,
    }
    atomic_write_json(manifest, payload)

    current_entry: Optional[Dict[str, Any]] = None
    try:
        for entry in entries:
            current_entry = entry
            source = Path(str(entry["originalPath"]))
            destination = Path(str(entry["quarantinePath"]))
            _assert_output_path_no_reparse(
                source,
                output_root,
                "被修改的阶段产物",
                str(entry["kind"]),
            )
            if destination.exists() or destination.is_symlink():
                raise PipelineInputError("阶段产物保全目标已存在，已停止重跑：%s" % destination)

            def validate_quarantine_move() -> None:
                _assert_output_path_no_reparse(
                    source,
                    output_root,
                    "被修改的阶段产物",
                    str(entry["kind"]),
                )
                _assert_output_path_no_reparse(
                    destination,
                    output_root,
                    "阶段产物保全目标",
                )
                if destination.exists() or destination.is_symlink():
                    raise PipelineInputError(
                        "阶段产物保全目标已存在，已停止重跑：%s" % destination
                    )

            _replace_path_with_retry(
                source,
                destination,
                "保全被修改的阶段产物",
                validator=validate_quarantine_move,
            )
            entry["state"] = "moved"
            entry["movedAt"] = utc_now()
            _assert_output_path_no_reparse(
                destination,
                output_root,
                "已保全的阶段产物",
                str(entry["kind"]),
            )
            entry["afterMove"] = fingerprint_path(destination)
            atomic_write_json(manifest, payload)
        payload["status"] = "completed"
        payload["completedAt"] = utc_now()
        atomic_write_json(manifest, payload)
    except Exception as exc:  # noqa: BLE001 - journal every partial forward move.
        if current_entry is not None and current_entry.get("state") == "planned":
            current_entry["state"] = "failed"
            current_entry["error"] = str(exc)
        payload["status"] = "partial"
        payload["failedAt"] = utc_now()
        payload["error"] = str(exc)
        try:
            atomic_write_json(manifest, payload)
        except OSError:
            pass
        raise PipelineInputError(
            "阶段产物保全未完整完成；已移动内容保留在 history，操作未启动。请检查 %s：%s"
            % (manifest, exc)
        ) from exc

    return [
        "quarantined:%s=>%s" % (entry["originalPath"], entry["quarantinePath"])
        for entry in entries
    ]


def _purge_checkpoint_artifacts(
    checkpoint: Mapping[str, Any],
    output_dir: object,
) -> List[str]:
    """Delete only files authorized by a fully validated checkpoint plan."""

    output_root = _lexical_absolute_path(output_dir)
    validated_files: Dict[str, Tuple[Path, Tuple[int, int, str], str]] = {}
    files, recorded_directories = _checkpoint_cleanup_plan(
        checkpoint,
        output_root,
        validated_files=validated_files,
    )
    purged: List[str] = []
    cleanup_directories: Dict[str, Path] = {
        os.path.normcase(str(path)): path for path in recorded_directories
    }
    for target in sorted(files, key=lambda item: len(str(item)), reverse=True):
        if not target.exists() and not target.is_symlink():
            continue
        _assert_output_path_no_reparse(target, output_root, "checkpoint 删除前复核", "file")
        validated = validated_files.get(os.path.normcase(str(target)))
        if validated is None:
            raise PipelineInputError("checkpoint 删除计划缺少逐文件复核记录：%s" % target)
        _recorded_target, signature, semantic = validated

        def validate_target_before_unlink() -> None:
            # Re-run every path and content check before every retry.  A process
            # that held the first Windows sharing lock may alter the file before
            # releasing it; that changed file must never inherit the checkpoint's
            # original deletion authority.
            _assert_output_path_no_reparse(
                target,
                output_root,
                "checkpoint 删除前复核",
                "file",
            )
            if semantic == "queue_manifest_identity.v1":
                current = artifact_record(target)
                matches = (
                    current.get("semantic") == semantic
                    and str(current.get("digest", "") or "").strip().lower()
                    == signature[2]
                )
            else:
                current_status = target.stat()
                matches = (
                    int(current_status.st_size),
                    int(
                        getattr(
                            current_status,
                            "st_mtime_ns",
                            int(current_status.st_mtime * 1000000000),
                        )
                    ),
                    _hash_file_content(target),
                ) == signature
            if not matches:
                raise PipelineInputError(
                    "checkpoint 阶段文件在删除前再次变化，系统已停止清理：%s"
                    % target
                )

        try:
            _unlink_path_with_retry(
                target,
                "清理 checkpoint 已记录阶段文件",
                validator=validate_target_before_unlink,
            )
        except OSError as exc:
            raise PipelineInputError("无法清理 checkpoint 已记录阶段文件：%s（%s）" % (target, exc)) from exc
        purged.append(str(target))
        parent = target.parent
        while parent != output_root:
            cleanup_directories[os.path.normcase(str(parent))] = parent
            parent = parent.parent

    # rmdir never removes unknown content.  It merely folds directories that
    # became empty after the exact file unlinks above.
    for directory in sorted(cleanup_directories.values(), key=lambda item: len(item.parts), reverse=True):
        if directory == output_root or not directory.exists():
            continue
        _assert_output_path_no_reparse(directory, output_root, "已清空阶段目录", "directory")
        try:
            if any(directory.iterdir()):
                continue
            directory.rmdir()
            purged.append(str(directory))
        except OSError as exc:
            raise PipelineInputError("无法移除已清空阶段目录：%s（%s）" % (directory, exc)) from exc
    return purged


class PipelineBusyError(PipelineInputError):
    pass


def _process_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            process_query_limited_information = 0x1000
            still_active = 259
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            kernel32.OpenProcess.restype = wintypes.HANDLE
            kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
            kernel32.GetExitCodeProcess.restype = wintypes.BOOL
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle.restype = wintypes.BOOL
            handle = kernel32.OpenProcess(process_query_limited_information, False, int(pid))
            if not handle:
                return False
            try:
                exit_code = wintypes.DWORD()
                if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                    return False
                return int(exit_code.value) == still_active
            finally:
                kernel32.CloseHandle(handle)
        except (AttributeError, OSError, ValueError):
            return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _process_start_identity(pid: int) -> str:
    """Return an OS-issued process creation identity, not merely a reusable PID."""

    if pid <= 0:
        return ""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            process_query_limited_information = 0x1000
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            kernel32.OpenProcess.restype = wintypes.HANDLE
            kernel32.GetProcessTimes.argtypes = [
                wintypes.HANDLE,
                ctypes.POINTER(wintypes.FILETIME),
                ctypes.POINTER(wintypes.FILETIME),
                ctypes.POINTER(wintypes.FILETIME),
                ctypes.POINTER(wintypes.FILETIME),
            ]
            kernel32.GetProcessTimes.restype = wintypes.BOOL
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle.restype = wintypes.BOOL
            handle = kernel32.OpenProcess(process_query_limited_information, False, int(pid))
            if not handle:
                return ""
            try:
                created = wintypes.FILETIME()
                exited = wintypes.FILETIME()
                kernel = wintypes.FILETIME()
                user = wintypes.FILETIME()
                if not kernel32.GetProcessTimes(
                    handle,
                    ctypes.byref(created),
                    ctypes.byref(exited),
                    ctypes.byref(kernel),
                    ctypes.byref(user),
                ):
                    return ""
                ticks = (int(created.dwHighDateTime) << 32) | int(created.dwLowDateTime)
                return "win-filetime:%d" % ticks
            finally:
                kernel32.CloseHandle(handle)
        except (AttributeError, OSError, TypeError, ValueError):
            return ""
    try:
        stat_text = Path("/proc/%d/stat" % int(pid)).read_text(encoding="ascii")
        # The command name is parenthesized and may contain spaces or closing
        # parentheses.  Fields after the final ')' start at field 3; Linux
        # process start time is field 22, hence offset 19 below.
        fields = stat_text.rsplit(")", 1)[1].strip().split()
        return "proc-start-ticks:%s" % fields[19]
    except (IndexError, OSError, UnicodeError, ValueError):
        return ""


def _normalize_pipeline_lock_phase(phase: object) -> str:
    value = str(phase or "running").strip().lower().replace("-", "_")
    if value in {
        "preparing",
        "fingerprint",
        "clinical",
        "queue",
        "nifti",
        "preprocess",
        "radiomics",
        "analysis",
        "finalizing",
        "running",
        "completed",
        "done",
        "error",
        "failed",
    }:
        return value
    match = re.fullmatch(r"stage_([0-9]{1,2})", value)
    if match:
        return "stage_%02d" % max(1, min(99, int(match.group(1))))
    return "running"


def _pipeline_lock_status_kind(phase: str, message: object, progress: int) -> str:
    if phase in {"error", "failed"}:
        return "error"
    if phase in {"completed", "done"} or progress >= 100:
        return "done"
    # The source text is used only as a terminal-state hint.  It is never
    # persisted, returned, or interpolated into the safe status message.
    hint = str(message or "").casefold()
    if any(marker in hint for marker in ("error", "failed", "异常", "失败", "错误", "已停止")):
        return "error"
    return "running"


def _safe_pipeline_lock_message(phase: str, source_message: object, progress: int) -> str:
    """Build persisted UI text from a whitelist; never store backend detail."""

    status = _pipeline_lock_status_kind(phase, source_message, progress)
    stage_match = re.fullmatch(r"stage_([0-9]{2})", phase)
    if stage_match:
        stage_index = int(stage_match.group(1))
        if status == "error":
            return "第 %d 阶段已停止，等待用户处理" % stage_index
        if status == "done":
            return "第 %d 阶段已完成" % stage_index
        return "第 %d 阶段正在执行" % stage_index

    if status == "error":
        return "Pipeline 已停止，等待用户处理"
    if status == "done":
        return "Pipeline 已完成"

    messages = {
        "preparing": "正在准备安全运行环境",
        "fingerprint": "正在计算输入内容指纹",
        "clinical": "正在核验临床数据与研究终点",
        "queue": "正在匹配分析队列",
        "nifti": "正在核验影像与 ROI",
        "preprocess": "正在标准化影像与 ROI",
        "radiomics": "正在提取影像组学特征",
        "analysis": "正在建模、验证与生成报告",
        "finalizing": "正在汇总运行前检查",
        "running": "Pipeline 正在执行",
    }
    safe_message = messages.get(phase, messages["running"])
    # Counts are accepted only for known count-bearing phases and only when
    # the callback used an explicit parenthesized unit.  Paths, filenames,
    # case identifiers, and all other backend text are discarded.
    unit_by_phase = {
        "fingerprint": "个文件",
        "nifti": "例",
        "preprocess": "例",
        "radiomics": "例",
    }
    unit = unit_by_phase.get(phase)
    if unit:
        count_match = re.search(
            r"[（(]\s*([0-9]{1,9})\s*/\s*([0-9]{1,9})\s*%s" % re.escape(unit),
            str(source_message or ""),
        )
        if count_match:
            completed = int(count_match.group(1))
            total = int(count_match.group(2))
            if 0 <= completed <= total and total > 0:
                suffix = "%d/%d %s" % (completed, total, unit)
                # Re-emit an optional ETA hint, but only digits + a fixed unit
                # word — so no path/filename/case text can ride along.
                eta_match = re.search(
                    r"约剩\s*([0-9]{1,4})\s*(分钟|秒)", str(source_message or "")
                )
                if eta_match:
                    suffix += "·约剩 %s %s" % (eta_match.group(1), eta_match.group(2))
                safe_message += "（%s）" % suffix
    return safe_message


def _pipeline_lock_payload_is_current(
    payload: Mapping[str, Any],
    heartbeat_timeout_seconds: int = PIPELINE_RUN_LOCK_HEARTBEAT_TIMEOUT_SECONDS,
) -> bool:
    pid_value = payload.get("pid")
    identity = payload.get("processStartIdentity")
    heartbeat = payload.get("heartbeatEpoch")
    if (
        payload.get("schema") != PIPELINE_RUN_LOCK_SCHEMA
        or not isinstance(pid_value, int)
        or isinstance(pid_value, bool)
        or pid_value <= 0
        or not isinstance(identity, str)
        or not identity.strip()
        or not isinstance(heartbeat, (int, float))
        or isinstance(heartbeat, bool)
    ):
        return False
    if not _process_alive(int(pid_value)):
        return False
    if _process_start_identity(int(pid_value)) != identity:
        return False
    age = time.time() - float(heartbeat)
    return -300.0 <= age <= max(1, int(heartbeat_timeout_seconds))


class PipelineRunGuard:
    def __init__(
        self,
        output_dir: object,
        stale_after_seconds: int = PIPELINE_RUN_LOCK_HEARTBEAT_TIMEOUT_SECONDS,
        task_id: str = "",
        experiment_id: str = "",
    ):
        self.output_dir = Path(str(output_dir))
        self.path = runtime_dir(self.output_dir) / "run.lock"
        self.stale_after_seconds = int(stale_after_seconds)
        self.task_id = str(task_id or "")
        self.experiment_id = str(experiment_id or "")
        self.token = uuid.uuid4().hex
        self._status_lock = threading.RLock()
        self._heartbeat_stop = threading.Event()
        self._heartbeat_thread = None  # type: Optional[threading.Thread]
        self._last_status_write_epoch = 0.0
        self._last_status_progress = 0
        self._last_status_phase = "preparing"

    def __enter__(self):
        self.output_dir = ensure_pipeline_output_ownership(
            self.output_dir,
            task_id=self.task_id,
            experiment_id=self.experiment_id,
        )
        self.path = runtime_dir(self.output_dir) / "run.lock"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        _assert_output_path_no_reparse(
            self.path,
            self.output_dir,
            "Output run.lock",
            "file",
        )
        if self.path.exists():
            # O_EXCL creates the directory entry before the first process has
            # necessarily flushed its JSON payload.  An empty/partial lock is
            # therefore busy, never stale: deleting it here would allow two
            # pipelines to run concurrently.  Corrupt and legacy-unidentified
            # locks also remain fail-closed for the same reason.
            payload = read_json(self.path)
            if not isinstance(payload, Mapping):
                raise PipelineBusyError(
                    "当前 Output 已存在尚未完成写入或格式无法确认的运行锁；为避免并发覆盖，系统不会自动删除。"
                )
            host_value = payload.get("host")
            lock_host = str(host_value or "").strip().casefold()
            current_host = socket.gethostname().strip().casefold()
            if lock_host and lock_host != current_host:
                raise PipelineBusyError(
                    "当前 Output 被另一台主机锁定（%s）；远端锁不能按本机 PID 自动清理，请确认远端任务结束后人工处理。"
                    % host_value
                )
            if lock_host == current_host and _pipeline_lock_payload_is_current(
                payload,
                heartbeat_timeout_seconds=self.stale_after_seconds,
            ):
                raise PipelineBusyError("当前项目已有 Pipeline 正在运行，请勿重复启动。")
            raise PipelineBusyError(
                "当前 Output 存在无法确认归属或已失去心跳的运行锁；系统不会自动删除，请确认没有任务运行后人工处理。"
            )

        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
        try:
            descriptor = os.open(str(self.path), flags)
        except FileExistsError as exc:
            raise PipelineBusyError("当前项目刚刚被另一个运行任务锁定。") from exc
        now_epoch = time.time()
        process_identity = _process_start_identity(os.getpid())
        payload = {
            "schema": PIPELINE_RUN_LOCK_SCHEMA,
            "token": self.token,
            "pid": os.getpid(),
            "processStartIdentity": process_identity,
            "host": socket.gethostname(),
            "taskId": self.task_id,
            "experimentId": self.experiment_id,
            "phase": "preparing",
            "message": "正在建立安全运行环境",
            "progress": 0,
            "createdAt": utc_now(),
            "createdEpoch": now_epoch,
            "heartbeatAt": utc_now(),
            "heartbeatEpoch": now_epoch,
            "updatedAt": utc_now(),
        }
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        self._last_status_write_epoch = now_epoch
        self._heartbeat_thread = threading.Thread(
            target=self._heartbeat_loop,
            name="pipeline-run-lock-heartbeat",
            daemon=True,
        )
        self._heartbeat_thread.start()
        return self

    def _heartbeat_loop(self) -> None:
        interval = min(
            PIPELINE_RUN_LOCK_HEARTBEAT_INTERVAL_SECONDS,
            max(1.0, float(self.stale_after_seconds) / 3.0),
        )
        while not self._heartbeat_stop.wait(interval):
            try:
                self._persist_heartbeat()
            except Exception:  # noqa: BLE001
                # A failed telemetry heartbeat must not abort scientific work;
                # readers will fail closed once the last heartbeat expires.
                continue

    def _persist_heartbeat(self) -> bool:
        with self._status_lock:
            _assert_output_path_no_reparse(
                self.path,
                self.output_dir,
                "Output run.lock",
                "file",
            )
            payload = read_json(self.path) or {}
            if payload.get("token") != self.token:
                return False
            now_epoch = time.time()
            payload.update({"heartbeatAt": utc_now(), "heartbeatEpoch": now_epoch})
            atomic_write_json(self.path, payload)
            return True

    def update_status(self, phase: object, message: object, progress: object) -> bool:
        """Publish a small lock-bound status snapshot for read-only UI recovery."""

        try:
            normalized_progress = max(0, min(100, int(float(progress))))
        except (TypeError, ValueError):
            normalized_progress = 0
        safe_phase = _normalize_pipeline_lock_phase(phase)
        safe_message = _safe_pipeline_lock_message(safe_phase, message, normalized_progress)
        status_kind = _pipeline_lock_status_kind(safe_phase, message, normalized_progress)
        now_epoch = time.time()
        force_write = bool(
            status_kind in {"done", "error"}
            or safe_phase != self._last_status_phase
            or abs(normalized_progress - self._last_status_progress)
            >= PIPELINE_RUN_LOCK_STATUS_WRITE_PROGRESS
            or now_epoch - self._last_status_write_epoch
            >= PIPELINE_RUN_LOCK_STATUS_WRITE_SECONDS
        )
        if not force_write:
            return True
        with self._status_lock:
            _assert_output_path_no_reparse(
                self.path,
                self.output_dir,
                "Output run.lock",
                "file",
            )
            payload = read_json(self.path) or {}
            if payload.get("token") != self.token:
                return False
            payload.update(
                {
                    "phase": safe_phase,
                    "message": safe_message,
                    "progress": normalized_progress,
                    "heartbeatAt": utc_now(),
                    "heartbeatEpoch": now_epoch,
                    "updatedAt": utc_now(),
                }
            )
            atomic_write_json(self.path, payload)
            self._last_status_write_epoch = now_epoch
            self._last_status_progress = normalized_progress
            self._last_status_phase = safe_phase
            return True

    def __exit__(self, exc_type, exc_value, traceback):
        self._heartbeat_stop.set()
        if self._heartbeat_thread is not None:
            self._heartbeat_thread.join(timeout=1.0)
        with self._status_lock:
            _assert_output_path_no_reparse(
                self.path,
                self.output_dir,
                "Output run.lock",
                "file",
            )
            payload = read_json(self.path) or {}
            if payload.get("token") == self.token:
                try:
                    self.path.unlink()
                except OSError:
                    pass
        return False


class PipelineCheckpointStore:
    def __init__(self, output_dir: object, task_id: str, experiment_id: str):
        self.output_dir = Path(str(output_dir))
        self.task_id = str(task_id)
        self.experiment_id = str(experiment_id)
        self.path = checkpoint_path(self.output_dir)
        self.state: Dict[str, Any] = {}

    def _save(self) -> None:
        self.state["updatedAt"] = utc_now()
        atomic_write_json(self.path, self.state)

    def _purge_recorded_artifacts(
        self,
        checkpoint: Mapping[str, Any],
        quarantine_modified: bool = False,
    ) -> List[str]:
        """Remove only exact files authorized by invalidated stage records."""

        quarantined: List[str] = []
        if quarantine_modified:
            recovery_roots: List[Path] = []
            _checkpoint_cleanup_plan(
                checkpoint,
                self.output_dir,
                recovery_roots=recovery_roots,
            )
            quarantined = _quarantine_modified_checkpoint_files(
                recovery_roots,
                self.output_dir,
            )
        return quarantined + _purge_checkpoint_artifacts(checkpoint, self.output_dir)

    def _archive_cleanup_evidence(self, checkpoint: Mapping[str, Any]) -> Mapping[str, Any]:
        """Exclude immutable Habitat versions from an archive cleanup view.

        ``habitat_versions/<runId>`` is an append-only result history, not a
        mutable Pipeline output alias.  The active Habitat stage nevertheless
        records a few versioned manifests so interrupted runs can validate and
        resume them.  Keep those records in the archived checkpoint for audit,
        but never turn them into deletion authority when rotating a run.
        """

        if self.experiment_id != "clinical_habitat":
            return checkpoint
        stages = checkpoint.get("stages", {})
        if not isinstance(stages, Mapping):
            return checkpoint

        cleanup_checkpoint = dict(checkpoint)
        cleanup_stages: Dict[str, Any] = {}
        immutable_root = os.path.normcase("habitat_versions")
        for stage_id, stage in stages.items():
            if not isinstance(stage, Mapping):
                cleanup_stages[str(stage_id)] = stage
                continue
            stage_copy = dict(stage)
            records = stage.get("artifacts", [])
            if not isinstance(records, list):
                cleanup_stages[str(stage_id)] = stage_copy
                continue
            cleanup_records = []
            for record in records:
                preserve = False
                if isinstance(record, Mapping):
                    path_text = str(record.get("path", "") or "").strip()
                    if path_text:
                        try:
                            _artifact, relative = _lexical_output_artifact(
                                path_text,
                                self.output_dir,
                            )
                        except PipelineInputError:
                            # Leave malformed/out-of-root records in the
                            # cleanup view so the normal safety checks reject
                            # them instead of silently weakening validation.
                            pass
                        else:
                            preserve = bool(
                                relative.parts
                                and os.path.normcase(relative.parts[0]) == immutable_root
                            )
                if not preserve:
                    cleanup_records.append(record)
            stage_copy["artifacts"] = cleanup_records
            cleanup_stages[str(stage_id)] = stage_copy
        cleanup_checkpoint["stages"] = cleanup_stages
        return cleanup_checkpoint

    def _archive_existing(self, reason: str) -> None:
        if not self.path.exists():
            return
        archive_dir = self.path.parent / "history"
        archive_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        archive = archive_dir / ("checkpoint_%s_%s.json" % (timestamp, uuid.uuid4().hex[:8]))
        payload, checkpoint_signature = _read_checkpoint_snapshot(
            self.path,
            self.output_dir,
        )
        payload["archivePlannedAt"] = utc_now()
        payload["archiveReason"] = reason
        payload["purgeStatus"] = "planned"
        payload["purgedArtifacts"] = []
        # The intent record must reach durable storage before any owned output
        # is removed.  If this write fails, purge is never entered.
        _write_cleanup_audit(archive, payload)
        cleanup_evidence = self._archive_cleanup_evidence(payload)
        payload["purgedArtifacts"] = sorted(
            set(
                purge_pipeline_derived_outputs(
                    self.output_dir,
                    preserve_preflight=True,
                    ownership_evidence=cleanup_evidence,
                )
            )
        )
        payload["archivedAt"] = utc_now()
        payload["purgeStatus"] = "completed"
        _write_cleanup_audit(archive, payload)
        _unlink_path_with_retry(
            self.path,
            "移除已归档 checkpoint",
            missing_ok=True,
            validator=lambda: _validate_checkpoint_signature(
                self.path,
                self.output_dir,
                checkpoint_signature,
            ),
        )

    def prepare(
        self,
        inputs: Mapping[str, object],
        config: Mapping[str, Any],
        stage_order: Iterable[str],
        input_snapshot: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Any]:
        self.output_dir = ensure_pipeline_output_ownership(
            self.output_dir,
            task_id=self.task_id,
            experiment_id=self.experiment_id,
        )
        self.path = checkpoint_path(self.output_dir)
        input_token = input_change_token(inputs)
        snapshot_current = bool(
            isinstance(input_snapshot, Mapping)
            and input_snapshot.get("schema") == PREFLIGHT_SCHEMA
            and input_snapshot.get("implementationVersion") == PIPELINE_IMPLEMENTATION_VERSION
            and str(input_snapshot.get("inputChangeToken", "") or "") == input_token
            and str(input_snapshot.get("inputFingerprint", "") or "")
            and isinstance(input_snapshot.get("inputDetails", {}), Mapping)
        )
        if snapshot_current:
            input_digest = str(input_snapshot.get("inputFingerprint", "") or "")
            input_details = dict(input_snapshot.get("inputDetails", {}) or {})
        else:
            input_digest, input_details = fingerprint_inputs(inputs)
        config_digest = fingerprint_config(config)
        config_token = runtime_config_change_token(config)
        existing = read_json(self.path)
        reusable = bool(
            existing
            and existing.get("schema") == CHECKPOINT_SCHEMA
            and existing.get("implementationVersion") == PIPELINE_IMPLEMENTATION_VERSION
            and os.path.normcase(os.path.normpath(str(existing.get("outputRoot", ""))))
            == os.path.normcase(os.path.normpath(str(self.output_dir.resolve())))
            and existing.get("taskId") == self.task_id
            and existing.get("experimentId") == self.experiment_id
            and existing.get("inputFingerprint") == input_digest
            and existing.get("configFingerprint") == config_digest
            and existing.get("configChangeToken") == config_token
        )
        completed_habitat_rerun = bool(
            reusable
            and existing
            and self.experiment_id == "clinical_habitat"
            and existing.get("status") == "completed"
        )
        if completed_habitat_rerun:
            # A completed Habitat result is a locally retained version, not a
            # cross-run cache.  A new click must rotate mutable aliases and
            # execute habitat_features again, while an interrupted/running
            # checkpoint with the same identity remains resumable below.
            self._archive_existing("completed_habitat_new_version")
            existing = None
            reusable = False
        elif existing and not reusable:
            self._archive_existing("input_configuration_or_implementation_changed")
            existing = None
        elif not existing:
            purge_pipeline_derived_outputs(self.output_dir, preserve_preflight=True)

        if reusable and existing is not None:
            self.state = existing
            previous_status = str(self.state.get("status", "unknown"))
            self.state["status"] = "running"
            self.state["resumed"] = True
            self.state["resumeCount"] = int(self.state.get("resumeCount", 0) or 0) + 1
            self.state["previousStatus"] = previous_status
            self.state["lastStartedAt"] = utc_now()
            self.state["stageOrder"] = list(stage_order)
        else:
            self.state = {
                "schema": CHECKPOINT_SCHEMA,
                "implementationVersion": PIPELINE_IMPLEMENTATION_VERSION,
                "runId": uuid.uuid4().hex,
                "outputRoot": str(self.output_dir.resolve()),
                "taskId": self.task_id,
                "experimentId": self.experiment_id,
                "status": "running",
                "createdAt": utc_now(),
                "lastStartedAt": utc_now(),
                "resumed": False,
                "resumeCount": 0,
                "inputFingerprint": input_digest,
                "inputDetails": input_details,
                "inputChangeToken": input_token,
                "configFingerprint": config_digest,
                "configChangeToken": config_token,
                "config": json_safe(config),
                "stageOrder": list(stage_order),
                "stages": {},
            }
        self._save()
        return {
            "resumed": bool(self.state.get("resumed")),
            "completedStages": sum(
                1 for item in (self.state.get("stages", {}) or {}).values() if item.get("status") == "completed"
            ),
            "runId": self.state.get("runId", ""),
        }

    def run_step(
        self,
        step_id: str,
        title: str,
        operation: Callable[[], Any],
        artifacts: Iterable[object] = (),
        ui_stage: int = 0,
    ) -> Tuple[Any, bool]:
        stages = self.state.setdefault("stages", {})
        previous = stages.get(step_id, {}) if isinstance(stages.get(step_id, {}), dict) else {}
        if (
            previous.get("status") == "completed"
            and "result" in previous
            and artifact_records_are_valid(previous.get("artifacts", []), output_dir=self.output_dir)
        ):
            previous["reusedAt"] = utc_now()
            previous["reuseCount"] = int(previous.get("reuseCount", 0) or 0) + 1
            stages[step_id] = previous
            self._save()
            return previous.get("result"), True

        fixed_artifacts = artifacts
        if not callable(artifacts):
            # Materialise a generator once so validation cannot consume it
            # before artifact recording after the operation.
            fixed_artifacts = tuple(artifacts)
            for artifact in fixed_artifacts:
                _lexical_output_artifact(artifact, self.output_dir)
        _validate_known_runtime_paths(self.output_dir)
        _validate_derived_output_roots(self.output_dir)

        stage_order = [str(item) for item in self.state.get("stageOrder", []) or []]
        affected_ids = [step_id]
        if step_id in stage_order:
            affected_ids = stage_order[stage_order.index(step_id) :]
        affected_stages = {
            stage_id: stages.get(stage_id, {})
            for stage_id in affected_ids
            if isinstance(stages.get(stage_id, {}), Mapping)
        }
        purged = self._purge_recorded_artifacts(
            {"stages": affected_stages},
            quarantine_modified=True,
        )
        invalidated_at = utc_now()
        for downstream_id in affected_ids[1:]:
            downstream = stages.get(downstream_id, {})
            if isinstance(downstream, Mapping) and downstream:
                stages[downstream_id] = {
                    "id": downstream_id,
                    "title": str(downstream.get("title", downstream_id)),
                    "uiStage": int(downstream.get("uiStage", 0) or 0),
                    "status": "invalidated",
                    "invalidatedAt": invalidated_at,
                    "invalidatedBy": step_id,
                    "artifacts": [],
                }

        attempt = int(previous.get("attempt", 0) or 0) + 1
        stages[step_id] = {
            "id": step_id,
            "title": title,
            "uiStage": int(ui_stage),
            "status": "running",
            "attempt": attempt,
            "startedAt": utc_now(),
            "artifacts": [],
            "purgedBeforeRun": purged,
        }
        self.state["status"] = "running"
        self.state["currentStep"] = step_id
        self._save()
        try:
            result = operation()
            resolved_artifacts = tuple(
                artifacts(result) if callable(artifacts) else fixed_artifacts
            )
            # Callable artifact resolvers cannot be evaluated before the stage
            # result exists.  Validate their lexical components before hashing
            # so a late-created junction is never followed while recording.
            for artifact in resolved_artifacts:
                _lexical_output_artifact(artifact, self.output_dir)
            records = artifact_records(resolved_artifacts)
            outside = [
                str(record.get("path", ""))
                for record in records
                if not _artifact_path_is_owned(record.get("path", ""), self.output_dir)
            ]
            if outside:
                raise PipelineInputError(
                    "阶段产物越出当前 Pipeline Output，拒绝记录或跨项目复用：%s"
                    % "、".join(outside[:8])
                )
            missing = [record.get("path", "") for record in records if not record.get("valid")]
            if missing:
                raise PipelineInputError("阶段产物没有完整写入：" + "、".join(str(item) for item in missing[:5]))
        except BaseException as exc:
            if exc.__class__.__name__ in {"RerunException", "StopException", "KeyboardInterrupt", "SystemExit"}:
                self.state["status"] = "interrupted"
            else:
                self.state["status"] = "failed"
            stages[step_id].update(
                {
                    "status": "failed" if self.state["status"] == "failed" else "interrupted",
                    "failedAt": utc_now(),
                    "errorType": exc.__class__.__name__,
                    "message": str(exc),
                }
            )
            self.state["lastError"] = {
                "stepId": step_id,
                "errorType": exc.__class__.__name__,
                "message": str(exc),
                "at": utc_now(),
            }
            self._save()
            raise

        stages[step_id].update(
            {
                "status": "completed",
                "completedAt": utc_now(),
                "artifacts": records,
                "result": json_safe(result),
            }
        )
        self.state["currentStep"] = ""
        self._save()
        return result, False

    def complete(self) -> None:
        self.state["status"] = "completed"
        self.state["completedAt"] = utc_now()
        self.state["currentStep"] = ""
        self._save()

    def fail(self, exc: BaseException, step_id: str = "runtime") -> None:
        if not self.state:
            self.state = read_json(self.path) or {
                "schema": CHECKPOINT_SCHEMA,
                "implementationVersion": PIPELINE_IMPLEMENTATION_VERSION,
                "runId": uuid.uuid4().hex,
                "outputRoot": str(self.output_dir.resolve()),
                "taskId": self.task_id,
                "experimentId": self.experiment_id,
                "createdAt": utc_now(),
                "stageOrder": [],
                "stages": {},
            }
        self.state["status"] = "failed"
        self.state["lastError"] = {
            "stepId": step_id,
            "errorType": exc.__class__.__name__,
            "message": str(exc),
            "at": utc_now(),
        }
        self._save()


def load_pipeline_checkpoint(output_dir: object) -> Optional[Dict[str, Any]]:
    return read_json(checkpoint_path(output_dir))


def pipeline_checkpoint_matches_context(
    checkpoint: object,
    task_id: str,
    experiment_id: str,
    input_fingerprint: str,
    config_fingerprint: str = "",
    config_change_token: str = "",
    output_dir: Optional[object] = None,
) -> bool:
    """Return whether a checkpoint is safe for the current pipeline runtime."""

    completed_artifacts_current = True
    if isinstance(checkpoint, Mapping) and output_dir is not None:
        stages = checkpoint.get("stages", {})
        if not isinstance(stages, Mapping):
            completed_artifacts_current = False
        else:
            for stage in stages.values():
                if not isinstance(stage, Mapping):
                    completed_artifacts_current = False
                    break
                if str(stage.get("status", "") or "") != "completed":
                    continue
                records = stage.get("artifacts", [])
                if not isinstance(records, list) or not artifact_records_are_valid(
                    records,
                    output_dir=output_dir,
                ):
                    completed_artifacts_current = False
                    break

    return bool(
        isinstance(checkpoint, Mapping)
        and checkpoint.get("schema") == CHECKPOINT_SCHEMA
        and checkpoint.get("implementationVersion") == PIPELINE_IMPLEMENTATION_VERSION
        and str(checkpoint.get("taskId", "") or "") == str(task_id)
        and str(checkpoint.get("experimentId", "") or "") == str(experiment_id)
        and (
            output_dir is None
            or os.path.normcase(os.path.normpath(str(checkpoint.get("outputRoot", ""))))
            == os.path.normcase(os.path.normpath(str(Path(str(output_dir)).resolve())))
        )
        and str(checkpoint.get("inputFingerprint", "") or "") == str(input_fingerprint or "")
        and (
            not config_fingerprint
            or str(checkpoint.get("configFingerprint", "") or "") == str(config_fingerprint)
        )
        and (
            not config_change_token
            or str(checkpoint.get("configChangeToken", "") or "") == str(config_change_token)
        )
        and bool(input_fingerprint)
        and completed_artifacts_current
    )


def _pipeline_run_lock_info(output_dir: object) -> Dict[str, Any]:
    """Return a privacy-safe snapshot of the current output run lock."""

    path = runtime_dir(output_dir) / "run.lock"
    base = {
        "exists": False,
        "active": False,
        "blocked": False,
        "state": "none",
        "phase": "",
        "message": "",
        "progress": 0,
        "startedAt": "",
        "updatedAt": "",
    }
    try:
        _assert_output_path_no_reparse(
            path,
            Path(str(output_dir)),
            "Output run.lock",
            "file",
        )
    except PipelineInputError:
        return dict(base, exists=True, blocked=True, state="unsafe")
    try:
        if not path.exists():
            return base
    except OSError:
        return dict(base, exists=True, blocked=True, state="unreadable")

    payload = read_json(path)
    if not isinstance(payload, Mapping):
        try:
            still_exists = path.exists()
        except OSError:
            still_exists = True
        return dict(base, exists=still_exists, blocked=still_exists, state="unconfirmed" if still_exists else "none")

    pid_value = payload.get("pid")
    token_value = payload.get("token")
    host_value = payload.get("host")
    identity_value = payload.get("processStartIdentity")
    heartbeat_value = payload.get("heartbeatEpoch")
    well_formed = bool(
        payload.get("schema") == PIPELINE_RUN_LOCK_SCHEMA
        and isinstance(token_value, str)
        and token_value.strip()
        and isinstance(host_value, str)
        and host_value.strip()
        and isinstance(pid_value, int)
        and not isinstance(pid_value, bool)
        and pid_value > 0
        and isinstance(identity_value, str)
        and identity_value.strip()
        and isinstance(heartbeat_value, (int, float))
        and not isinstance(heartbeat_value, bool)
    )
    if not well_formed:
        return dict(base, exists=True, blocked=True, state="unconfirmed")

    try:
        progress = max(0, min(100, int(float(payload.get("progress", 0) or 0))))
    except (TypeError, ValueError):
        progress = 0
    safe_phase = _normalize_pipeline_lock_phase(payload.get("phase", ""))
    details = {
        "exists": True,
        "phase": safe_phase,
        "message": _safe_pipeline_lock_message(
            safe_phase,
            payload.get("message", ""),
            progress,
        ),
        "progress": progress,
        "startedAt": str(payload.get("createdAt", "") or ""),
        "updatedAt": str(payload.get("updatedAt", "") or payload.get("createdAt", "") or ""),
    }
    current_host = socket.gethostname().strip().casefold()
    if str(host_value).strip().casefold() != current_host:
        return dict(base, **details, blocked=True, state="remote")
    if _pipeline_lock_payload_is_current(payload):
        return dict(base, **details, active=True, blocked=True, state="active")
    return dict(base, **details, blocked=True, state="unconfirmed")


def release_stale_run_lock(output_dir: object) -> Dict[str, Any]:
    """Delete a run.lock only when it is a same-host lock whose owner is gone.

    User-initiated recovery for the case where the previous Streamlit process
    crashed/was restarted and left a lock behind: the acquire path stays
    fail-closed and never auto-deletes, so without this the project is stuck.

    Safety is preserved: a lock is removed only when its ``host`` field is
    confirmed to match this machine AND it is no longer current
    (``_pipeline_lock_payload_is_current`` is False — dead PID, replaced
    process, or a heartbeat older than the timeout). Locks that are malformed,
    on another host, or still heartbeating are refused so a genuinely running
    (or remote) pipeline can never be cleared out from under itself.
    """

    path = runtime_dir(output_dir) / "run.lock"
    try:
        _assert_output_path_no_reparse(path, Path(str(output_dir)), "Output run.lock", "file")
    except PipelineInputError:
        return {"released": False, "reason": "unsafe"}
    try:
        if not path.exists():
            return {"released": False, "reason": "no_lock"}
    except OSError:
        return {"released": False, "reason": "unreadable"}
    payload = read_json(path)
    if not isinstance(payload, Mapping):
        return {"released": False, "reason": "unconfirmed"}
    host = str(payload.get("host", "") or "").strip().casefold()
    if not host or host != socket.gethostname().strip().casefold():
        return {"released": False, "reason": "remote_or_unknown_host"}
    if _pipeline_lock_payload_is_current(payload):
        return {"released": False, "reason": "active"}
    try:
        path.unlink()
    except FileNotFoundError:
        return {"released": True, "reason": "already_gone"}
    except OSError as exc:
        return {"released": False, "reason": "unlink_failed", "error": str(exc)}
    return {"released": True, "reason": "stale_lock_cleared"}


def checkpoint_resume_info(output_dir: object) -> Dict[str, Any]:
    checkpoint = load_pipeline_checkpoint(output_dir) or {}
    stages = checkpoint.get("stages", {}) if isinstance(checkpoint.get("stages", {}), dict) else {}
    completed = [item for item in stages.values() if isinstance(item, dict) and item.get("status") == "completed"]
    status = str(checkpoint.get("status", "none") or "none")
    return {
        "exists": bool(checkpoint),
        "status": status,
        "completedStages": len(completed),
        "totalStages": len(checkpoint.get("stageOrder", []) or []),
        "resumable": bool(completed) and status in {"running", "interrupted", "failed"},
        "runId": str(checkpoint.get("runId", "") or ""),
        "updatedAt": str(checkpoint.get("updatedAt", "") or ""),
        "currentStep": str(checkpoint.get("currentStep", "") or ""),
        "lastError": checkpoint.get("lastError", {}) if isinstance(checkpoint.get("lastError", {}), dict) else {},
        "runLock": _pipeline_run_lock_info(output_dir),
    }


def clear_pipeline_checkpoint(
    output_dir: object,
    archive: bool = True,
    preserve_preflight: bool = False,
    archive_reason: str = "manual_reset",
) -> None:
    path = checkpoint_path(output_dir)
    if not path.exists():
        purge_pipeline_derived_outputs(output_dir, preserve_preflight=preserve_preflight)
        return
    payload, checkpoint_signature = _read_checkpoint_snapshot(
        path,
        Path(str(output_dir)),
    )
    audit_path = None
    if archive:
        history = path.parent / "history"
        history.mkdir(parents=True, exist_ok=True)
        audit_path = history / (
            "checkpoint_manual_reset_%s_%s.json"
            % (datetime.utcnow().strftime("%Y%m%d_%H%M%S"), uuid.uuid4().hex[:8])
        )
        payload["archivePlannedAt"] = utc_now()
        payload["archiveReason"] = str(archive_reason or "manual_reset")
        payload["purgeStatus"] = "planned"
        payload["purgedArtifacts"] = []
        _write_cleanup_audit(audit_path, payload)
    purged = sorted(
        set(
            purge_pipeline_derived_outputs(
                output_dir,
                preserve_preflight=preserve_preflight,
                ownership_evidence=payload,
            )
        )
    )
    if audit_path is not None:
        payload["archivedAt"] = utc_now()
        payload["purgeStatus"] = "completed"
        payload["purgedArtifacts"] = purged
        _write_cleanup_audit(audit_path, payload)
    _unlink_path_with_retry(
        path,
        "移除已清理 checkpoint",
        missing_ok=True,
        validator=lambda: _validate_checkpoint_signature(
            path,
            Path(str(output_dir)),
            checkpoint_signature,
        ),
    )


def load_preflight_report(output_dir: object) -> Optional[Dict[str, Any]]:
    return read_json(preflight_path(output_dir))


def preflight_report_matches_inputs(
    report: object,
    inputs: Mapping[str, object],
    current_change_token: str = "",
    output_dir: Optional[object] = None,
) -> bool:
    """Return whether a cached preflight belongs to the currently selected inputs."""

    if not isinstance(report, Mapping):
        return False
    if report.get("schema") != PREFLIGHT_SCHEMA:
        return False
    if report.get("implementationVersion") != PIPELINE_IMPLEMENTATION_VERSION:
        return False
    if output_dir is not None and (
        os.path.normcase(os.path.normpath(str(report.get("outputRoot", ""))))
        != os.path.normcase(os.path.normpath(str(Path(str(output_dir)).resolve())))
    ):
        return False
    expected = str(report.get("inputChangeToken", "") or "")
    if not expected:
        return False
    current = str(current_change_token or input_change_token(inputs))
    return expected == current


def _path_is_within(path: Path, parent: Path) -> bool:
    try:
        common = os.path.normcase(os.path.commonpath([str(path.resolve()), str(parent.resolve())]))
        return common == os.path.normcase(str(parent.resolve()))
    except (OSError, ValueError):
        return False


def _lexical_path_is_within(path: Path, parent: Path) -> bool:
    try:
        child = os.path.normcase(os.path.abspath(os.path.expanduser(str(path))))
        ancestor = os.path.normcase(os.path.abspath(os.path.expanduser(str(parent))))
        return os.path.commonpath([child, ancestor]) == ancestor
    except (OSError, ValueError):
        return False


def output_input_overlap_names(inputs: Mapping[str, object], output_dir: object) -> List[str]:
    """List inputs that overlap Output in either ancestor direction."""

    output = Path(str(output_dir))
    overlaps = []
    for input_name, input_value in inputs.items():
        input_text = str(input_value or "").strip()
        if not input_text:
            continue
        input_path = Path(input_text)
        output_inside_input = _lexical_path_is_within(output, input_path) or _path_is_within(output, input_path)
        input_inside_output = _lexical_path_is_within(input_path, output) or _path_is_within(input_path, output)
        if output_inside_input or input_inside_output:
            overlaps.append(str(input_name))
    return sorted(set(overlaps))


def ensure_output_input_isolation(inputs: Mapping[str, object], output_dir: object) -> None:
    """Fail before any output write when patient inputs overlap Output."""

    overlaps = output_input_overlap_names(inputs, output_dir)
    if overlaps:
        raise PipelineInputError(
            "Output 与任何患者输入都不能互为祖先/子目录（%s）；否则会污染输入或误打包患者原始数据。"
            % "、".join(overlaps)
        )


def _add_check(
    checks: List[Dict[str, Any]],
    check_id: str,
    label: str,
    status: str,
    message: str,
    details: Optional[Mapping[str, Any]] = None,
) -> None:
    checks.append(
        {
            "id": check_id,
            "label": label,
            "status": status,
            "message": message,
            "details": json_safe(details or {}),
        }
    )


def _same_nifti_geometry(left: object, right: object) -> bool:
    return (
        left.GetSize() == right.GetSize()
        and tuple(round(float(value), 6) for value in left.GetSpacing())
        == tuple(round(float(value), 6) for value in right.GetSpacing())
        and tuple(round(float(value), 6) for value in left.GetOrigin())
        == tuple(round(float(value), 6) for value in right.GetOrigin())
        and tuple(round(float(value), 6) for value in left.GetDirection())
        == tuple(round(float(value), 6) for value in right.GetDirection())
    )


def _resample_mask_on_reference(sitk: object, mask: object, reference: object) -> object:
    """Grid a mask in the reference physical space without claiming registration."""

    return sitk.Resample(
        mask,
        reference,
        sitk.Transform(int(reference.GetDimension()), sitk.sitkIdentity),
        sitk.sitkNearestNeighbor,
        0.0,
        mask.GetPixelID(),
    )


def _binary_roi_extent(np: object, binary: object) -> Dict[str, int]:
    indices = np.argwhere(binary)
    if int(indices.size) == 0:
        return {"voxelCount": 0, "effectiveDimensions": 0}
    spans = indices.max(axis=0) - indices.min(axis=0) + 1
    return {
        "voxelCount": int(indices.shape[0]),
        "effectiveDimensions": int(np.count_nonzero(spans > 1)),
    }


def _binary_overlap(np: object, reference: object, candidate: object) -> Dict[str, float]:
    reference_count = int(np.count_nonzero(reference))
    candidate_count = int(np.count_nonzero(candidate))
    intersection = int(np.count_nonzero(reference & candidate))
    union = int(np.count_nonzero(reference | candidate))
    denominator = reference_count + candidate_count
    return {
        "referenceVoxelCount": reference_count,
        "candidateVoxelCount": candidate_count,
        "intersectionVoxelCount": intersection,
        "dice": round((2.0 * intersection / denominator) if denominator else 0.0, 6),
        "jaccard": round((intersection / union) if union else 0.0, 6),
        "referenceCoverage": round((intersection / reference_count) if reference_count else 0.0, 6),
        "candidateCoverage": round((intersection / candidate_count) if candidate_count else 0.0, 6),
    }


def _spatial_adapter_signature(adapter: Mapping[str, Any]) -> Tuple[Any, ...]:
    return (
        int(adapter.get("sourceSpatialDimension", 0) or 0),
        int(adapter.get("effectiveSpatialDimension", 0) or 0),
        bool(adapter.get("force2D", False)),
        adapter.get("force2DDimension"),
        adapter.get("singletonSitkAxis"),
    )


def _assess_voxelwise_group(
    np: object,
    sitk: object,
    patient_id: str,
    channels: Sequence[Mapping[str, Any]],
    require_voxelwise_fusion: bool,
    errors: List[str],
    warnings: List[str],
    group_label: str = "all",
) -> Optional[Dict[str, Any]]:
    if len(channels) <= 1:
        return None
    reference_channel = channels[0]
    reference_image = reference_channel["image"]
    reference_adapter = reference_channel.get("spatialAdapter", {})
    reference_adapter_signature = _spatial_adapter_signature(reference_adapter)
    masks_on_reference = []
    label = patient_id if group_label == "all" else "%s/%s" % (patient_id, group_label)
    for item in channels:
        item_adapter_signature = _spatial_adapter_signature(item.get("spatialAdapter", {}))
        if item_adapter_signature != reference_adapter_signature:
            message = (
                "%s 的通道 %s 与参考通道 %s 空间适配不同（%s vs %s）"
                % (
                    label,
                    item["channelId"],
                    reference_channel["channelId"],
                    item.get("spatialAdapter", {}).get("spatialAdapter", "unknown"),
                    reference_adapter.get("spatialAdapter", "unknown"),
                )
            )
            if require_voxelwise_fusion:
                errors.append(message + "，不能混合真 3D、原生 2D 或不同 singleton 平面")
            else:
                warnings.append(message + "；仅允许逐通道独立 Radiomics 提取")
            return None
        if int(item["image"].GetDimension()) != int(reference_image.GetDimension()):
            message = (
                "%s 的通道 %s 与参考通道 %s 空间维数不同（%dD vs %dD）"
                % (
                    label,
                    item["channelId"],
                    reference_channel["channelId"],
                    int(item["image"].GetDimension()),
                    int(reference_image.GetDimension()),
                )
            )
            if require_voxelwise_fusion:
                errors.append(message + "，不能进行同组体素级融合")
            else:
                warnings.append(message + "；仅允许逐通道独立 Radiomics 提取")
            return None
        try:
            candidate = (
                item["maskOnImage"]
                if _same_nifti_geometry(item["image"], reference_image)
                else _resample_mask_on_reference(sitk, item["maskOnImage"], reference_image)
            )
            candidate_array = np.asarray(sitk.GetArrayViewFromImage(candidate))
            candidate_binary = np.isfinite(candidate_array) & (candidate_array > 0)
        except Exception as exc:  # noqa: BLE001
            errors.append(
                "%s/%s 无法映射到参考通道 %s 的物理网格：%s"
                % (label, item["channelId"], reference_channel["channelId"], exc)
            )
            return None
        masks_on_reference.append((item["channelId"], candidate_binary))

    pair_metrics = []
    for left_index in range(len(masks_on_reference)):
        reference_id, reference_binary = masks_on_reference[left_index]
        for right_index in range(left_index + 1, len(masks_on_reference)):
            candidate_id, candidate_binary = masks_on_reference[right_index]
            metrics = _binary_overlap(np, reference_binary, candidate_binary)
            metrics.update(
                {
                    "referenceChannelId": reference_id,
                    "candidateChannelId": candidate_id,
                }
            )
            pair_metrics.append(metrics)
    reference_id, reference_binary = masks_on_reference[0]
    intersection = reference_binary.copy()
    for _, candidate_binary in masks_on_reference[1:]:
        intersection &= candidate_binary
    intersection_extent = _binary_roi_extent(np, intersection)
    minimum_dice = min((float(item["dice"]) for item in pair_metrics), default=1.0)
    result = {
        "patientId": patient_id,
        "fusionGroup": group_label,
        "referenceChannelId": reference_id,
        "strategy": "physical_grid_identity_resample_for_validation",
        "registrationPerformed": False,
        "pairMetrics": pair_metrics,
        "minimumDice": round(minimum_dice, 6),
        "intersection": intersection_extent,
    }
    if require_voxelwise_fusion:
        if minimum_dice < 0.5:
            errors.append(
                "%s 的同组跨通道 ROI 最低 Dice=%.3f，不足以安全进行体素级融合；请先完成医学配准并复核 ROI"
                % (label, minimum_dice)
            )
        elif minimum_dice < 0.8:
            warnings.append(
                "%s 的同组跨通道 ROI 最低 Dice=%.3f；体素级融合将使用交集，建议复核配准质量"
                % (label, minimum_dice)
            )
        if int(intersection_extent["voxelCount"]) <= 1 or int(intersection_extent["effectiveDimensions"]) < 2:
            errors.append("%s 的同组跨通道 ROI 交集过小或退化，不能进行体素级融合" % label)
    elif minimum_dice < 0.5:
        warnings.append(
            "%s 的跨通道 ROI 最低 Dice=%.3f；独立 Radiomics 可继续，但不能据此声称跨模态已配准"
            % (label, minimum_dice)
        )
    return result


def _probe_nifti_pairs(
    match_table,
    limit: Optional[int] = 0,
    require_voxelwise_fusion: bool = False,
    fusion_grouping: str = "all",
    progress_callback: Optional[Callable[[str, int, int, str], None]] = None,
) -> Dict[str, Any]:
    try:
        import SimpleITK as sitk
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError("NIfTI 完整性检查需要 SimpleITK，请先修复运行环境。") from exc

    all_matched = match_table[match_table["status"] == "matched"]
    resolved_limit = int(limit or 0)
    matched = all_matched.head(resolved_limit) if resolved_limit > 0 else all_matched
    mismatched_geometry = 0
    checked = 0
    assessments = []
    cross_channel_assessments = []
    errors = []
    warnings = []
    try:
        import numpy as np
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError("NIfTI ROI 与有限值检查需要 NumPy，请先修复运行环境。") from exc
    matched_total = int(len(matched))
    _emit_progress(
        progress_callback,
        "nifti",
        0,
        matched_total,
        "正在核验 NIfTI 几何、有限值与 ROI（0/%d 例）" % matched_total,
    )
    for sample_index, row in enumerate(matched.itertuples(index=False), start=1):
        # Packed 4D/vector files may be reused by several logical channels of
        # one case, but retaining the whole cohort would exhaust RAM.
        image_cache: Dict[str, Any] = {}
        mask_cache: Dict[str, Any] = {}
        plan = parse_channel_plan(row)
        if not plan:
            # Compatibility for manifests generated before channel_plan v1.
            plan = [
                {
                    "channel_id": "default",
                    "image_path": str(getattr(row, "image_path", "")),
                    "mask_path": str(getattr(row, "mask_path", "")),
                    "image_frame": None,
                    "image_component": None,
                    "mask_frame": None,
                    "mask_component": None,
                    "mask_binding": "legacy",
                    "modality": "unknown",
                    "confidence": 0.0,
                }
            ]
        patient_channels = []
        patient_id = str(getattr(row, "ID", ""))
        for channel in plan:
            image_value = str(channel.get("image_path", "") or "").strip()
            mask_value = str(channel.get("mask_path", "") or "").strip()
            if not image_value or not mask_value:
                errors.append("%s 缺少 Image/Mask 绑定" % channel.get("channel_id", "default"))
                continue
            image_path = Path(image_value)
            mask_path = Path(mask_value)
            try:
                if str(image_path) not in image_cache:
                    image_cache[str(image_path)] = sitk.ReadImage(str(image_path))
                if str(mask_path) not in mask_cache:
                    mask_cache[str(mask_path)] = sitk.ReadImage(str(mask_path))
                image = materialize_scalar_image(
                    sitk,
                    image_cache[str(image_path)],
                    channel.get("image_frame"),
                    channel.get("image_component"),
                )
                mask = materialize_scalar_image(
                    sitk,
                    mask_cache[str(mask_path)],
                    channel.get("mask_frame"),
                    channel.get("mask_component"),
                )
            except (Exception, ImagingProfileError) as exc:  # noqa: BLE001
                errors.append("%s 无法物化：%s" % (channel.get("channel_id", "default"), exc))
                continue
            if int(image.GetDimension()) not in {2, 3} or int(mask.GetDimension()) not in {2, 3}:
                errors.append("%s 必须物化为标量 2D/3D Image 与 Mask" % channel.get("channel_id", "default"))
                continue
            if int(image.GetDimension()) != int(mask.GetDimension()):
                errors.append("%s 的 Image/Mask 空间维数不一致" % channel.get("channel_id", "default"))
                continue
            if any(int(value) <= 0 for value in image.GetSize()) or any(float(value) <= 0 for value in image.GetSpacing()):
                errors.append("%s 的影像尺寸或 spacing 非法" % channel.get("channel_id", "default"))
                continue
            roi = inspect_roi_channel(sitk, mask)
            geometry_matches = _same_nifti_geometry(image, mask)
            roi.update(
                {
                    "patientId": patient_id,
                    "channelId": str(channel.get("channel_id", "default")),
                    "maskBinding": str(channel.get("mask_binding", "")),
                    "geometryMatchesImage": bool(geometry_matches),
                    "gridResampledForCheck": not geometry_matches,
                }
            )
            if not bool(roi.get("valid")):
                encoding = str(roi.get("encoding", "invalid"))
                if encoding == "probability":
                    errors.append("%s 使用概率 Mask；请先阈值化为二值或离散标签图" % channel.get("channel_id", "default"))
                elif encoding == "empty":
                    errors.append("%s 的 Mask 没有有效 ROI" % channel.get("channel_id", "default"))
                elif roi.get("invalidLabels"):
                    errors.append(
                        "%s 的 ROI label %s 体素过少、维度退化或超出 UInt32；每个 label 至少需 2 个体素并跨越 2 个有效维度"
                        % (channel.get("channel_id", "default"), roi.get("invalidLabels"))
                    )
                else:
                    errors.append("%s 的 Mask 不是离散 ROI 标签图" % channel.get("channel_id", "default"))

            try:
                mask_on_image = mask if geometry_matches else _resample_mask_on_reference(sitk, mask, image)
            except Exception as exc:  # noqa: BLE001
                errors.append(
                    "%s 无法按 Image 物理网格重采样 Mask：%s"
                    % (channel.get("channel_id", "default"), exc)
                )
                assessments.append(roi)
                checked += 1
                continue
            if not geometry_matches:
                mismatched_geometry += 1
            resampled_roi = inspect_roi_channel(sitk, mask_on_image)
            roi["resampledRoi"] = resampled_roi
            original_labels = sorted({int(value) for value in roi.get("labels", []) or []})
            resampled_labels = sorted({int(value) for value in resampled_roi.get("labels", []) or []})
            roi["originalLabels"] = original_labels
            roi["labels"] = resampled_labels
            if not bool(resampled_roi.get("valid")):
                resampled_reason = str(resampled_roi.get("reason", "") or "")
                errors.append(
                    "%s 的 Mask 在 Image 物理网格上重采样后没有可提取的有效 ROI%s；请检查坐标系或先完成医学配准"
                    % (
                        channel.get("channel_id", "default"),
                        ("（%s）" % resampled_reason) if resampled_reason else "",
                    )
                )
            missing_labels = sorted(set(original_labels) - set(resampled_labels))
            if missing_labels:
                roi["valid"] = False
                roi["labelsLostAfterResampling"] = missing_labels
                errors.append(
                    "%s 的 Mask 在 Image 物理网格上重采样后丢失 ROI label %s；请检查配准、体素间距或过小 ROI"
                    % (channel.get("channel_id", "default"), missing_labels)
                )

            image_array = np.asarray(sitk.GetArrayViewFromImage(image))
            mask_array = np.asarray(sitk.GetArrayViewFromImage(mask_on_image))
            try:
                image_adapter = resolve_channel_spatial_adapter(
                    channel,
                    image.GetSize(),
                    image_array.shape,
                )
                mask_adapter = resolve_channel_spatial_adapter(
                    channel,
                    mask_on_image.GetSize(),
                    mask_array.shape,
                )
            except ImagingProfileError as exc:
                errors.append(
                    "%s 的空间适配声明与物化 NIfTI 不一致：%s"
                    % (channel.get("channel_id", "default"), exc)
                )
                checked += 1
                continue
            if _spatial_adapter_signature(image_adapter) != _spatial_adapter_signature(mask_adapter):
                errors.append(
                    "%s 的 Image/Mask 空间适配不一致"
                    % channel.get("channel_id", "default")
                )
                checked += 1
                continue
            roi["spatialAdapter"] = image_adapter
            roi_binary = np.isfinite(mask_array) & (mask_array > 0)
            if image_array.shape != mask_array.shape:
                errors.append("%s 的 Image/Mask 物化数组形状不一致" % channel.get("channel_id", "default"))
            else:
                nonfinite_total = int(np.count_nonzero(~np.isfinite(image_array)))
                nonfinite_roi = int(np.count_nonzero((~np.isfinite(image_array)) & roi_binary))
                roi["imageFiniteCheck"] = {
                    "nonFiniteTotal": nonfinite_total,
                    "nonFiniteInsideRoi": nonfinite_roi,
                }
                if nonfinite_roi:
                    errors.append(
                        "%s 的 ROI 内存在 %d 个 NaN/Inf 影像体素"
                        % (channel.get("channel_id", "default"), nonfinite_roi)
                    )
                elif nonfinite_total:
                    warnings.append(
                        "%s 的 ROI 外存在 %d 个 NaN/Inf，预处理将明确置零并留档"
                        % (channel.get("channel_id", "default"), nonfinite_total)
                    )

            finite_values = image_array[np.isfinite(image_array)]
            if int(finite_values.size) <= 0:
                errors.append("%s 的 Image 没有有限数值" % channel.get("channel_id", "default"))
                image_minimum = 0.0
                image_maximum = 0.0
            else:
                image_minimum = float(finite_values.min())
                image_maximum = float(finite_values.max())
            weak_inference = infer_source_modality(
                image_path,
                channel.get("channel_id", "default"),
                intensity={"minimum": image_minimum, "maximum": image_maximum},
                spatial_dimension=int(image.GetDimension()),
                pixel_type=str(image.GetPixelIDTypeAsString()),
            )
            if float(weak_inference.get("confidence", 0.0) or 0.0) > float(channel.get("confidence", 0.0) or 0.0):
                roi["modality"] = weak_inference.get("modality", "unknown")
                roi["modalityConfidence"] = weak_inference.get("confidence", 0.0)
                roi["modalityEvidence"] = weak_inference.get("evidence", [])
            else:
                roi["modality"] = channel.get("modality", "unknown")
                roi["modalityConfidence"] = channel.get("confidence", 0.0)
                roi["modalityEvidence"] = channel.get("evidence", [])
            assessments.append(roi)
            if bool(resampled_roi.get("valid")) and image_array.shape == mask_array.shape:
                patient_channels.append(
                    {
                        "channelId": str(channel.get("channel_id", "default")),
                        "timepoint": str(channel.get("timepoint", "") or "").upper(),
                        "image": image,
                        "maskOnImage": mask_on_image,
                        "spatialAdapter": image_adapter,
                    }
                )
            checked += 1

        if fusion_grouping == "timepoint" and patient_channels:
            grouped_channels: Dict[str, List[Mapping[str, Any]]] = {}
            for item in patient_channels:
                timepoint = str(item.get("timepoint", "") or "").upper()
                if timepoint:
                    grouped_channels.setdefault(timepoint, []).append(item)
            for timepoint, grouped in sorted(grouped_channels.items()):
                assessment = _assess_voxelwise_group(
                    np,
                    sitk,
                    patient_id,
                    grouped,
                    require_voxelwise_fusion,
                    errors,
                    warnings,
                    group_label=timepoint,
                )
                if assessment:
                    cross_channel_assessments.append(assessment)
            if len(grouped_channels) > 1:
                warnings.append(
                    "%s 的纵向 ROI 仅在各 timepoint 内执行多序列交集门禁；基线/随访之间允许真实病灶变化，delta 特征不会强制 ROI 重叠。"
                    % patient_id
                )
            # The legacy all-channel assessment below remains correct for DL
            # and single-timepoint Habitat, but must not mix longitudinal ROIs.
            patient_channels = []

        if len(patient_channels) > 1:
            reference_channel = patient_channels[0]
            reference_image = reference_channel["image"]
            masks_on_reference = []
            incompatible_dimensions = False
            for item in patient_channels:
                if int(item["image"].GetDimension()) != int(reference_image.GetDimension()):
                    incompatible_dimensions = True
                    message = (
                        "%s 的通道 %s 与参考通道 %s 空间维数不同（%dD vs %dD）"
                        % (
                            patient_id,
                            item["channelId"],
                            reference_channel["channelId"],
                            int(item["image"].GetDimension()),
                            int(reference_image.GetDimension()),
                        )
                    )
                    if require_voxelwise_fusion:
                        errors.append(message + "，不能进行 DL/生境体素级融合")
                    else:
                        warnings.append(message + "；仅允许逐通道独立 Radiomics 提取")
                    break
                try:
                    candidate = (
                        item["maskOnImage"]
                        if _same_nifti_geometry(item["image"], reference_image)
                        else _resample_mask_on_reference(sitk, item["maskOnImage"], reference_image)
                    )
                    candidate_array = np.asarray(sitk.GetArrayViewFromImage(candidate))
                    candidate_binary = np.isfinite(candidate_array) & (candidate_array > 0)
                except Exception as exc:  # noqa: BLE001
                    errors.append(
                        "%s/%s 无法映射到参考通道 %s 的物理网格：%s"
                        % (patient_id, item["channelId"], reference_channel["channelId"], exc)
                    )
                    continue
                masks_on_reference.append((item["channelId"], candidate_binary))

            if not incompatible_dimensions and len(masks_on_reference) == len(patient_channels):
                pair_metrics = []
                for left_index in range(len(masks_on_reference)):
                    reference_id, reference_binary = masks_on_reference[left_index]
                    for right_index in range(left_index + 1, len(masks_on_reference)):
                        candidate_id, candidate_binary = masks_on_reference[right_index]
                        metrics = _binary_overlap(np, reference_binary, candidate_binary)
                        metrics.update(
                            {
                                "referenceChannelId": reference_id,
                                "candidateChannelId": candidate_id,
                            }
                        )
                        pair_metrics.append(metrics)
                reference_id, reference_binary = masks_on_reference[0]
                intersection = reference_binary.copy()
                for _, candidate_binary in masks_on_reference[1:]:
                    intersection &= candidate_binary
                intersection_extent = _binary_roi_extent(np, intersection)
                minimum_dice = min((float(item["dice"]) for item in pair_metrics), default=1.0)
                cross_item = {
                    "patientId": patient_id,
                    "referenceChannelId": reference_id,
                    "strategy": "physical_grid_identity_resample_for_validation",
                    "registrationPerformed": False,
                    "pairMetrics": pair_metrics,
                    "minimumDice": round(minimum_dice, 6),
                    "intersection": intersection_extent,
                }
                cross_channel_assessments.append(cross_item)
                if require_voxelwise_fusion:
                    if minimum_dice < 0.5:
                        errors.append(
                            "%s 的跨通道 ROI 最低 Dice=%.3f，不足以安全进行体素级融合；请先完成医学配准并复核 ROI"
                            % (patient_id, minimum_dice)
                        )
                    elif minimum_dice < 0.8:
                        warnings.append(
                            "%s 的跨通道 ROI 最低 Dice=%.3f；体素级融合将使用交集，建议复核配准质量"
                            % (patient_id, minimum_dice)
                        )
                    if (
                        int(intersection_extent["voxelCount"]) <= 1
                        or int(intersection_extent["effectiveDimensions"]) < 2
                    ):
                        errors.append(
                            "%s 的跨通道 ROI 交集过小或退化，不能进行 DL/生境体素级融合" % patient_id
                        )
                elif minimum_dice < 0.5:
                    warnings.append(
                        "%s 的跨通道 ROI 最低 Dice=%.3f；独立 Radiomics 可继续，但不能据此声称跨模态已配准"
                        % (patient_id, minimum_dice)
                    )
        _emit_progress(
            progress_callback,
            "nifti",
            sample_index,
            matched_total,
            "正在核验 NIfTI 几何、有限值与 ROI（%d/%d 例）"
            % (sample_index, matched_total),
        )
    return {
        "checkedPairs": checked,
        "checkedSamples": int(len(matched)),
        "totalMatchedSamples": int(len(all_matched)),
        "probeLimit": resolved_limit,
        "geometryMismatchPairs": mismatched_geometry,
        "channelAssessments": assessments,
        "crossChannelAssessments": cross_channel_assessments,
        "errors": errors,
        "warnings": list(dict.fromkeys(warnings)),
    }


def resolve_roi_label_selection(runtime_config: object) -> int:
    """Return the member-selected ROI label (0 = analyse every positive label)."""

    raw = runtime_config.get("roiLabel", "") if isinstance(runtime_config, Mapping) else ""
    if raw is None or str(raw).strip() == "":
        return 0
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise PipelineInputError("ROI label 选择必须是正整数。") from exc
    if value <= 0:
        raise PipelineInputError("ROI label 选择必须是正整数。")
    return value


def evaluate_roi_label_contract(roi_profile, assessments, roi_label_selection):
    """Decide the ROI-label preflight outcome (pure, so it is unit-testable).

    Real cohorts are heterogeneous: some patients have only a primary ROI while
    others also have a nodal ROI, so full label-set equality is often impossible.
    When the member picks one label, mixed full sets are fine as long as every
    checked patient actually contains that label; otherwise the strict
    equal-label-set contract still applies.

    Returns ``(status, message)`` where status is "pass"/"error"/"" (no check).
    """

    if roi_label_selection:
        missing = sorted(
            {
                str(item.get("patientId", ""))
                for item in (assessments or [])
                if item.get("patientId")
                and int(roi_label_selection)
                not in {int(value) for value in (item.get("labels") or [])}
            }
        )
        if missing:
            shown = "、".join(missing[:8]) + ("…" if len(missing) > 8 else "")
            return (
                "error",
                "选定的 ROI label=%d 在以下病例的 Mask 中不存在：%s。"
                "请改选所有病例都包含的标签，或补齐这些病例的该 ROI 后再运行。"
                % (roi_label_selection, shown),
            )
        return (
            "pass",
            "本次只分析 ROI label=%d；已确认全部受检病例都含该标签，其余标签不进入本次特征。"
            % roi_label_selection,
        )
    if isinstance(roi_profile, Mapping) and not bool(roi_profile.get("consistentLabels", True)):
        return (
            "error",
            "病例或通道之间的 ROI label 集合不一致；为避免特征列发生结构性缺失，"
            "请统一标签语义、拆分队列，或指定本次要分析的 ROI label"
            "（CLI --roi-label 或界面选择）后再运行。",
        )
    return "", ""


def run_pipeline_preflight(
    task_id: str,
    experiment_id: str,
    inputs: Mapping[str, object],
    output_dir: object,
    sequence_filter: object = "",
    nifti_probe_limit: Optional[int] = 0,
    runtime_config: Optional[Mapping[str, Any]] = None,
    progress_callback: Optional[Callable[[str, int, int, str], None]] = None,
) -> Dict[str, Any]:
    output = Path(str(output_dir))
    checks: List[Dict[str, Any]] = []
    clinical_table = None
    clinical_schema: Dict[str, Any] = {}
    imaging_profile: Dict[str, Any] = {}
    report_time_zero_contract: Dict[str, Any] = {}
    runtime_mapping = runtime_config if isinstance(runtime_config, Mapping) else {}
    clinic_value = str(inputs.get("clinic", "") or "").strip()
    overlapping_input_names = output_input_overlap_names(inputs, output)
    if overlapping_input_names:
        _add_check(
            checks,
            "output_outside_inputs",
            "输入输出隔离",
            "error",
            "Output 与任何患者输入都不能互为祖先/子目录（%s）；否则运行产物会污染队列，或报告/打包误收原始患者数据。"
            % "、".join(sorted(overlapping_input_names)),
        )
        return {
            "schema": PREFLIGHT_SCHEMA,
            "implementationVersion": PIPELINE_IMPLEMENTATION_VERSION,
            "createdAt": utc_now(),
            "taskId": task_id,
            "experimentId": experiment_id,
            "outputRoot": str(output.absolute()),
            "passed": False,
            "status": "failed",
            "counts": {"checks": len(checks), "errors": len(checks), "warnings": 0},
            "inputFingerprint": "",
            "inputDetails": {},
            "inputChangeToken": input_change_token(inputs),
            "runtimeConfigFingerprint": fingerprint_config(runtime_config) if runtime_config else "",
            "runtimeConfigChangeToken": runtime_config_change_token(runtime_config) if runtime_config else "",
            "clinicalSchema": {},
            "reportTimeZeroContract": {},
            "imagingProfile": {},
            "checks": checks,
            "persisted": False,
        }
    else:
        _add_check(
            checks,
            "output_outside_inputs",
            "输入输出隔离",
            "pass",
            "Output 与患者影像输入目录相互隔离。",
        )
    _emit_progress(progress_callback, "preparing", 1, 1, "正在确认输入与输出目录相互隔离")
    ensure_pipeline_output_ownership(output, task_id=task_id, experiment_id=experiment_id)
    input_digest, input_details = fingerprint_inputs(
        inputs,
        progress_callback=progress_callback,
    )
    input_token = input_change_token(inputs)
    _emit_progress(progress_callback, "clinical", 0, 1, "正在读取 Clinic 表并识别研究终点")
    try:
        clinical_table = read_clinical_table(Path(clinic_value))
        clinical_schema = detect_clinical_schema(
            clinical_table,
            task_id,
            survival_endpoint=runtime_mapping.get("survivalEndpoint", ""),
            positive_class=runtime_mapping.get("positiveClass", ""),
            classification_target=runtime_mapping.get("classificationTarget", ""),
            survival_time_unit=runtime_mapping.get("survivalTimeUnit", ""),
        )
        _add_check(
            checks,
            "clinical_table",
            "临床表格",
            "pass",
            "Clinic 表可读取，共 %d 例、%d 列。" % (len(clinical_table), len(clinical_table.columns)),
        )
    except PipelineInputError as exc:
        _add_check(checks, "clinical_table", "临床表格", "error", str(exc))

    if clinical_table is not None:
        if task_id == "survival":
            missing = list(clinical_schema.get("missingSurvivalColumns", []) or [])
            selection_error = str(
                clinical_schema.get("survivalEndpointSelectionError", "") or ""
            )
            if selection_error:
                _add_check(
                    checks,
                    "survival_schema",
                    "生存结局",
                    "error",
                    selection_error,
                )
            elif missing:
                _add_check(
                    checks,
                    "survival_schema",
                    "生存结局",
                    "error",
                    "至少需要一组完整的生存结局对（time + event，如 OS_time + OS_event，"
                    "PFS / DFS / DMFS / LRRFS / RFS / MFS / EFS 亦可）；当前未找到任何完整结局对。",
                )
            else:
                invalid_messages = []
                selected_endpoint = dict(clinical_schema.get("selectedSurvivalEndpoint", {}) or {})
                try:
                    validate_selected_survival_outcome(
                        clinical_table,
                        clinical_schema,
                    )
                except PipelineInputError as exc:
                    invalid_messages.append(str(exc))
                _add_check(
                    checks,
                    "survival_schema",
                    "生存结局",
                    "error" if invalid_messages else "pass",
                    "；".join(invalid_messages)
                    if invalid_messages
                    else "%s 结局对完整，时间为正数且事件编码为 0/1。"
                    % str(selected_endpoint.get("id", "生存")),
                )
                time_unit = str(
                    clinical_schema.get("survivalTimeUnit", "") or ""
                ).strip()
                _add_check(
                    checks,
                    "survival_time_unit",
                    "生存时间单位",
                    "pass" if time_unit else "warning",
                    (
                        "本次生存时间单位已声明为 %s。" % time_unit
                        if time_unit
                        else "未声明生存时间单位；系统不会根据列名或数值范围猜测。"
                        "本次可继续运行，但所有时间轴与正式报告将明确标记为单位未声明。"
                    ),
                )
                incomplete_endpoints = list(
                    clinical_schema.get("incompleteSurvivalEndpoints", []) or []
                )
                if incomplete_endpoints:
                    incomplete_text = "、".join(
                        "%s（缺 %s）"
                        % (
                            str(item.get("id", "") or "未知"),
                            "/".join(str(value) for value in (item.get("missing", []) or [])),
                        )
                        for item in incomplete_endpoints
                        if isinstance(item, Mapping)
                    )
                    _add_check(
                        checks,
                        "survival_incomplete_unused_endpoints",
                        "未使用的残缺生存终点",
                        "warning",
                        "本次仅分析 %s；检测到并已从特征中排除的残缺终点：%s。请确认这是预期字段。"
                        % (str(selected_endpoint.get("id", "生存")), incomplete_text or "未命名终点"),
                    )
        else:
            target = str(clinical_schema.get("classificationTarget", "") or "")
            classes = int(clinical_table[target].dropna().nunique()) if target and target in clinical_table.columns else 0
            selection_error = str(
                clinical_schema.get("classificationTargetSelectionError", "") or ""
            )
            if not selection_error:
                try:
                    validate_selected_classification_target(
                        clinical_table,
                        clinical_schema,
                    )
                except PipelineInputError as exc:
                    selection_error = str(exc)
            _add_check(
                checks,
                "classification_target",
                "分类标签",
                "pass" if not selection_error and target and classes >= 2 else "error",
                (
                    "识别标签列 %s，共 %d 类。" % (target, classes)
                    if not selection_error and target and classes >= 2
                    else selection_error or "没有识别到至少包含两类的分类标签列。"
                ),
            )

        # Tabular covariates are optional -- a pure radiomics model needs none --
        # so a thin or empty clinic table is a reminder, never a hard error.
        feature_columns = [
            str(column)
            for column in (clinical_schema.get("featureColumns", []) or [])
            if str(column) in clinical_table.columns
        ]
        if not feature_columns:
            _add_check(
                checks,
                "clinical_features",
                "临床特征",
                "warning",
                "未检测到任何临床特征列（表中只有 ID、结局与结构列）。本次可继续，但只能使用"
                "影像组学特征；如需临床或联合模型，请补充临床变量列（如年龄、性别、分期等）。",
            )
        else:
            row_count = int(len(clinical_table))
            sparse = []
            for column in feature_columns:
                missing_count = int(clinical_table[column].isna().sum())
                if row_count and missing_count * 2 >= row_count:
                    sparse.append(
                        "%s（缺失 %d/%d）" % (column, missing_count, row_count)
                    )
            if sparse:
                shown = "、".join(sparse[:12])
                if len(sparse) > 12:
                    shown += "…"
                _add_check(
                    checks,
                    "clinical_features",
                    "临床特征",
                    "warning",
                    "共检测到 %d 个临床特征列，其中以下列缺失过半，请确认是否补齐："
                    "%s。缺失值会缩小可用样本或降低模型稳定性。"
                    % (len(feature_columns), shown),
                )
            else:
                _add_check(
                    checks,
                    "clinical_features",
                    "临床特征",
                    "pass",
                    "检测到 %d 个临床特征列。" % len(feature_columns),
                )
    _emit_progress(progress_callback, "clinical", 1, 1, "Clinic 表与研究终点检查已完成")

    imaging_route = experiment_id not in {"clinical_he", "clinical_report", "digital_twin"}
    if imaging_route:
        image_dir = Path(str(inputs.get("image", "") or ""))
        mask_dir = Path(str(inputs.get("mask", "") or ""))
        try:
            if clinical_table is None:
                raise PipelineInputError("Clinic 表未通过，无法核对影像队列。")
            mapped_clinical, _ = apply_deid_mapping_if_available(clinical_table, Path(clinic_value), image_dir, mask_dir)
            known_patient_ids = mapped_clinical["ID"].tolist()
            image_index, image_diag = collect_nii_gz_files(
                image_dir,
                "Image",
                sequence_filter=sequence_filter,
                known_patient_ids=known_patient_ids,
            )
            mask_index, mask_diag = collect_nii_gz_files(
                mask_dir,
                "Mask",
                sequence_filter="",
                known_patient_ids=known_patient_ids,
            )
            duplicate_count = len(image_diag.get("duplicateIds", {})) + len(mask_diag.get("duplicateIds", {}))
            rejected_count = int(image_diag.get("rejectedNonNiiGzFileCount", 0) or 0) + int(mask_diag.get("rejectedNonNiiGzFileCount", 0) or 0)
            if duplicate_count:
                raise PipelineInputError("Image / Mask 存在重复患者 ID 或重复序列。")
            if rejected_count:
                raise PipelineInputError("Image / Mask 目录发现 %d 个非 .nii.gz 数据文件。" % rejected_count)
            explicit_filter = bool(
                str(sequence_filter or "").strip()
                and str(sequence_filter or "").strip().lower() not in {"all", "*"}
            )
            match_table = build_match_table(
                mapped_clinical,
                image_index,
                mask_index,
                allow_extra_masks=explicit_filter,
            )
            unexpected_extra = match_table[match_table["status"] == "extra_mask_channels"]
            if not unexpected_extra.empty:
                preview = "；".join(
                    "%s 多出 %s" % (row.ID, row.extra_mask_sequences)
                    for row in unexpected_extra.head(8).itertuples(index=False)
                )
                raise PipelineInputError("发现未绑定的额外 Mask，拒绝静默忽略：" + preview)
            filtered_extra_count = int(
                sum(bool(str(value or "").strip()) for value in match_table["extra_mask_sequences"].tolist())
            )
            if filtered_extra_count:
                _add_check(
                    checks,
                    "filtered_extra_masks",
                    "显式筛选后的未用 Mask",
                    "warning",
                    "显式序列筛选保留了 %d 个病例的未用 Mask；它们已留档但不会进入本次通道计划。"
                    % filtered_extra_count,
                )
            matched_count = int((match_table["status"] == "matched").sum())
            unmatched_count = int(len(match_table) - matched_count)
            incomplete_count = int((match_table["status"] == "incomplete_mask_channels").sum())
            if matched_count <= 0:
                raise PipelineInputError("Clinic、Image、Mask 没有匹配病例。")
            if incomplete_count:
                incomplete_rows = match_table.loc[
                    match_table["status"] == "incomplete_mask_channels",
                    ["ID", "missing_mask_sequences"],
                ]
                preview = "；".join(
                    "%s 缺 %s" % (row.ID, row.missing_mask_sequences)
                    for row in incomplete_rows.head(8).itertuples(index=False)
                )
                _add_check(
                    checks,
                    "channel_binding",
                    "通道与 Mask 绑定",
                    "error",
                    "%d 例存在未绑定 Mask 的逻辑通道，未静默丢弃：%s" % (incomplete_count, preview),
                    {"incompleteSamples": incomplete_count},
                )
            matched_channels = match_table.loc[match_table["status"] == "matched", "image_channel_count"].astype(int)
            min_channels = int(matched_channels.min())
            max_channels = int(matched_channels.max())
            signatures = {
                channel_plan_signature(parse_channel_plan(row))
                for row in match_table.loc[match_table["status"] == "matched"].itertuples(index=False)
            }
            if min_channels != max_channels or len(signatures) != 1:
                route_label = "Deep Learning " if experiment_id == "clinical_radiomics_dl" else ""
                raise PipelineInputError(
                    route_label
                    + "队列的逻辑通道/处理 profile 签名不一致；请统一通道名称、顺序、空间维数与模态路由，"
                    "或先按模态分层分析，不能把不同离散化语义混入同一特征列。"
                )
            habitat_mode = ""
            if experiment_id == "clinical_habitat":
                habitat_config = runtime_config.get("habitat", {}) if isinstance(runtime_config, Mapping) else {}
                if not isinstance(habitat_config, Mapping):
                    habitat_config = {}
                habitat_mode = str(
                    habitat_config.get("modeId", habitat_config.get("mode", "single_timepoint_traditional"))
                    or "single_timepoint_traditional"
                )
                if habitat_mode == "dual_timepoint_delta":
                    baseline_prefix = str(habitat_config.get("baselinePrefix", "T0") or "T0").strip().upper()
                    followup_prefix = str(habitat_config.get("followupPrefix", "T1") or "T1").strip().upper()
                    if (
                        not re.match(r"^T\d+$", baseline_prefix)
                        or not re.match(r"^T\d+$", followup_prefix)
                        or baseline_prefix == followup_prefix
                    ):
                        raise PipelineInputError(
                            "双时间点 Habitat 的 baselinePrefix/followupPrefix 必须是两个不同的 T+数字标识。"
                        )
                    expected_timepoints = {baseline_prefix, followup_prefix}
                    invalid_cases = []
                    for row in match_table.loc[match_table["status"] == "matched"].itertuples(index=False):
                        plan = parse_channel_plan(row)
                        timepoints = [str(item.get("timepoint", "") or "").strip().upper() for item in plan]
                        observed = {value for value in timepoints if value}
                        missing = sorted(expected_timepoints - observed)
                        unexpected = sorted(observed - expected_timepoints)
                        unlabeled = [
                            str(item.get("channel_id", "default") or "default")
                            for item, value in zip(plan, timepoints)
                            if not value
                        ]
                        if missing or unexpected or unlabeled:
                            invalid_cases.append(
                                "%s（缺少=%s，额外=%s，未标注=%s）"
                                % (
                                    str(getattr(row, "ID", "unknown")),
                                    missing or "无",
                                    unexpected or "无",
                                    unlabeled or "无",
                                )
                            )
                    if invalid_cases:
                        raise PipelineInputError(
                            "双时间点 Habitat 要求每例且每个逻辑通道都明确属于 %s/%s，不能静默丢弃未标注或第三时间点通道：%s。"
                            "请使用 sidecar ChannelTimepoints/Timepoint 或带分隔符的通道前缀；裸 T1/T2 按 MRI 序列解释。"
                            % (baseline_prefix, followup_prefix, "；".join(invalid_cases[:8]))
                        )
                else:
                    structured_timepoints = {
                        str(item.get("timepoint", "") or "").upper()
                        for row in match_table.loc[match_table["status"] == "matched"].itertuples(index=False)
                        for item in parse_channel_plan(row)
                        if str(item.get("timepoint", "") or "").strip()
                    }
                    if len(structured_timepoints) > 1:
                        raise PipelineInputError(
                            "单时间点 Habitat 检测到多个结构化 timepoint；请选择双时间点模式或显式筛选一个时间点。"
                        )
            _add_check(
                checks,
                "queue_consistency",
                "队列一致性",
                "warning" if unmatched_count else "pass",
                "匹配 %d 例，未匹配 %d 例；每例 %d-%d 个通道。" % (matched_count, unmatched_count, min_channels, max_channels),
                {"matched": matched_count, "unmatched": unmatched_count, "minChannels": min_channels, "maxChannels": max_channels},
            )
            _emit_progress(
                progress_callback,
                "queue",
                matched_count,
                max(1, int(len(match_table))),
                "队列匹配完成，正在逐例核验影像与 ROI（%d 例匹配）" % matched_count,
            )
            probe = _probe_nifti_pairs(
                match_table,
                nifti_probe_limit,
                require_voxelwise_fusion=experiment_id in {"clinical_radiomics_dl", "clinical_habitat"},
                fusion_grouping=(
                    "timepoint"
                    if experiment_id == "clinical_habitat" and habitat_mode == "dual_timepoint_delta"
                    else "all"
                ),
                progress_callback=progress_callback,
            )
            imaging_profile, _ = write_imaging_artifacts(
                output,
                match_table,
                roi_assessments=probe.get("channelAssessments", []),
            )
            integrity_errors = list(probe.get("errors", []) or [])
            integrity_warnings = list(probe.get("warnings", []) or [])
            integrity_status = "error" if integrity_errors else (
                "warning" if probe["geometryMismatchPairs"] or integrity_warnings else "pass"
            )
            if integrity_errors:
                integrity_message = "；".join(str(item) for item in integrity_errors[:12])
            elif probe["geometryMismatchPairs"]:
                integrity_message = (
                    "检查 %d 对均可读取；%d 对 Image/Mask 网格不同，已在共同物理坐标中验证最近邻重采样。"
                    "这不是医学配准，跨模态融合仍以 ROI 重合门禁为准。"
                    % (probe["checkedPairs"], probe["geometryMismatchPairs"])
                )
            else:
                integrity_message = "检查 %d 对 Image / Mask，尺寸、spacing、有限值与 ROI 均有效。" % probe["checkedPairs"]
            if integrity_warnings and not integrity_errors:
                integrity_message += " " + "；".join(str(item) for item in integrity_warnings[:6])
            _add_check(
                checks,
                "nifti_integrity",
                "NIfTI 完整性",
                integrity_status,
                integrity_message,
                probe,
            )
            roi_profile = imaging_profile.get("roi", {}) if isinstance(imaging_profile, Mapping) else {}
            roi_label_selection = resolve_roi_label_selection(runtime_config)
            roi_status, roi_message = evaluate_roi_label_contract(
                roi_profile,
                probe.get("channelAssessments", []),
                roi_label_selection,
            )
            if roi_status:
                _add_check(
                    checks,
                    "roi_label_contract",
                    "ROI 标签契约",
                    roi_status,
                    roi_message,
                    roi_profile,
                )
            cross_assessments = list(probe.get("crossChannelAssessments", []) or [])
            if cross_assessments:
                minimum_dice = min(float(item.get("minimumDice", 0.0) or 0.0) for item in cross_assessments)
                fusion_route = experiment_id in {"clinical_radiomics_dl", "clinical_habitat"}
                cross_status = "error" if fusion_route and minimum_dice < 0.5 else (
                    "warning" if minimum_dice < 0.8 else "pass"
                )
                _add_check(
                    checks,
                    "cross_channel_spatial_contract",
                    "跨通道空间契约",
                    cross_status,
                    (
                        "%d 例跨通道 ROI 已在参考物理网格验证，最低 Dice=%.3f；"
                        "%s"
                        % (
                            len(cross_assessments),
                            minimum_dice,
                            (
                                "DL/生境按 ROI 交集进行体素级融合；该检查不替代医学配准。"
                                if fusion_route
                                else "Radiomics 逐通道独立提取；该检查不代表已完成医学配准。"
                            ),
                        )
                    ),
                    {"minimumDice": minimum_dice, "samples": cross_assessments},
                )
            runtime_mapping = runtime_config if isinstance(runtime_config, Mapping) else {}
            expert_mapping = runtime_mapping.get("expertConfiguration", {})
            explicit_expert = bool(
                isinstance(expert_mapping, Mapping)
                and str(expert_mapping.get("savedAt", "") or "").strip()
            )
            radiomics_engine = str(runtime_mapping.get("radiomicsEngine", "pyradiomics") or "pyradiomics").lower()
            explicit_settings = bool(
                radiomics_engine != "fast"
                and str(runtime_mapping.get("settingsPath", "") or "").strip()
            )
            route_mapping = imaging_profile.get("route", {}) if isinstance(imaging_profile, Mapping) else {}
            if (
                isinstance(route_mapping, Mapping)
                and str(route_mapping.get("mode", "uniform")) == "per_channel"
                and radiomics_engine != "fast"
                and (explicit_expert or explicit_settings)
            ):
                _add_check(
                    checks,
                    "heterogeneous_expert_radiomics",
                    "异构通道专家参数",
                    "error",
                    "当前队列需要逐通道 CT/MR/超声参数，但检测到单一全局 Radiomics YAML。"
                    "请使用自动 profile，或为每个 profile 分层提供专家参数；不能用同一 binWidth 覆盖异构通道。",
                    route_mapping,
                )
            _add_check(
                checks,
                "imaging_profile",
                "模态与通道路由",
                "warning" if imaging_profile.get("warnings") else "pass",
                "%s；置信度 %s；预处理 %s。"
                % (
                    imaging_profile.get("displayLabel", "影像类型待确认"),
                    imaging_profile.get("confidenceLevel", "low"),
                    (imaging_profile.get("route", {}) or {}).get("preprocessProfileId", "generic"),
                ),
                imaging_profile,
            )
        except (PipelineInputError, ImagingProfileError) as exc:
            _add_check(checks, "imaging_queue", "影像与 Mask", "error", str(exc))
    else:
        route_key = {"clinical_he": "he", "clinical_report": "report", "digital_twin": "multimodal"}[experiment_id]
        route_label = {"he": "HE 数据", "report": "报告数据", "multimodal": "多模态数据"}[route_key]
        route_path = Path(str(inputs.get(route_key, "") or ""))
        try:
            route_status = inspect_path_no_reparse(route_path, allow_missing=True)
            if route_status is None:
                valid = False
            elif stat.S_ISREG(route_status.st_mode):
                valid = int(route_status.st_size) > 0 and (
                    experiment_id != "digital_twin"
                    or route_path.suffix.lower() in {".csv", ".xls", ".xlsx"}
                )
            elif stat.S_ISDIR(route_status.st_mode):
                candidates = iter_files_no_reparse(route_path)
                if experiment_id == "digital_twin":
                    valid = any(
                        path.suffix.lower() in {".csv", ".xls", ".xlsx"}
                        and path.stat().st_size > 0
                        for path in candidates
                    )
                else:
                    valid = next(iter(candidates), None) is not None
            else:
                valid = False
        except UnsafePathError:
            valid = False
        invalid_message = route_label + "不存在、为空或没有可读取文件。"
        if experiment_id == "digital_twin":
            invalid_message = route_label + "必须至少包含一个非空 CSV/XLS/XLSX 特征表。"
        _add_check(
            checks,
            "route_payload",
            route_label,
            "pass" if valid else "error",
            (route_label + "已就绪。") if valid else invalid_message,
        )
        if experiment_id == "clinical_report" and valid and clinical_table is not None:
            report_time_zero_contract = assess_report_time_zero_contract(
                clinical_table,
                route_path,
                runtime_mapping.get("reportTimeZero", {}),
            )
            contract_status = str(report_time_zero_contract.get("status", "") or "")
            _add_check(
                checks,
                "report_time_zero",
                "报告时零合同",
                (
                    "pass"
                    if contract_status == "verified"
                    else ("warning" if contract_status == "exploratory_unverified" else "error")
                ),
                str(
                    report_time_zero_contract.get("message", "")
                    or "报告时零合同未通过。"
                ),
                report_time_zero_contract,
            )

    _emit_progress(progress_callback, "finalizing", 0, 1, "正在汇总预检结论并写入可复核报告")
    runtime_config = dict(runtime_config or {})
    configured_files = [
        ("settingsPath", "Radiomics YAML", {".yaml", ".yml"}),
        ("preprocessConfigPath", "预处理 JSON", {".json"}),
        ("deepConfigPath", "Deep Learning JSON", {".json"}),
        ("weightPath", "Deep Learning 权重", set()),
        ("weightsPath", "Deep Learning 权重", set()),
        ("checkpoint", "Deep Learning 权重", set()),
        ("checkpointPath", "Deep Learning 权重", set()),
    ]
    for config_key, config_label, suffixes in configured_files:
        configured_value = str(runtime_config.get(config_key, "") or "").strip()
        if not configured_value:
            continue
        configured_path = Path(configured_value)
        valid_file = (
            configured_path.exists()
            and configured_path.is_file()
            and configured_path.stat().st_size > 0
            and (not suffixes or configured_path.suffix.lower() in suffixes)
        )
        if valid_file and config_key in {"preprocessConfigPath", "deepConfigPath"}:
            valid_file = isinstance(read_json(configured_path), dict)
        _add_check(
            checks,
            "runtime_file_" + config_key,
            config_label,
            "pass" if valid_file else "error",
            (
                "%s 已就绪：%s" % (config_label, configured_path)
                if valid_file
                else "%s 不存在、为空、扩展名错误或内容不可解析：%s" % (config_label, configured_path)
            ),
        )
    expert_config = runtime_config.get("expertConfiguration", {})
    if isinstance(expert_config, Mapping) and expert_config:
        try:
            from .expert_config import validate_expert_config

            model_family = str((runtime_config.get("deepLearning", {}) or {}).get("modelFamily", ""))
            sample_count = int(len(clinical_table)) if clinical_table is not None else None
            assessment = validate_expert_config(
                expert_config,
                task_id,
                experiment_id,
                sample_count=sample_count,
                model_family=model_family,
            )
            messages = list(assessment.get("errors", [])) or list(assessment.get("warnings", []))
            _add_check(
                checks,
                "expert_configuration",
                "专家参数安全墙",
                "error" if assessment.get("errors") else ("warning" if assessment.get("warnings") else "pass"),
                "；".join(messages) if messages else "专家参数已通过范围、组合关系和资源约束检查。",
                {
                    "errors": assessment.get("errors", []),
                    "warnings": assessment.get("warnings", []),
                },
            )
        except Exception as exc:  # noqa: BLE001
            _add_check(checks, "expert_configuration", "专家参数安全墙", "error", "专家参数无法校验：" + str(exc))

    try:
        runtime = runtime_dir(output)
        runtime.mkdir(parents=True, exist_ok=True)
        probe_path = runtime / (".write_probe_%s" % uuid.uuid4().hex)
        probe_path.write_text("ok", encoding="ascii")
        probe_path.unlink()
        disk = shutil.disk_usage(str(output))
        input_bytes = sum(int(item.get("size", 0) or 0) for item in input_details.values())
        recommended = max(512 * 1024 * 1024, int(input_bytes * 2.2))
        if int(disk.free) < 256 * 1024 * 1024:
            disk_status = "error"
        elif int(disk.free) < recommended:
            disk_status = "warning"
        else:
            disk_status = "pass"
        _add_check(
            checks,
            "output_storage",
            "输出与磁盘",
            disk_status,
            "输出目录可写，可用空间 %.1f GB，建议至少 %.1f GB。" % (disk.free / (1024 ** 3), recommended / (1024 ** 3)),
            {"freeBytes": int(disk.free), "recommendedBytes": recommended},
        )
    except Exception as exc:  # noqa: BLE001
        _add_check(checks, "output_storage", "输出与磁盘", "error", "输出目录不可写：" + str(exc))

    if input_change_token(inputs) != input_token:
        _add_check(
            checks,
            "input_changed_during_preflight",
            "预检期间输入稳定性",
            "error",
            "患者输入在预检过程中发生变化；请停止外部写入后重新预检。",
        )
    errors = [check for check in checks if check["status"] == "error"]
    warnings = [check for check in checks if check["status"] == "warning"]
    report = {
        "schema": PREFLIGHT_SCHEMA,
        "implementationVersion": PIPELINE_IMPLEMENTATION_VERSION,
        "createdAt": utc_now(),
        "taskId": task_id,
        "experimentId": experiment_id,
        "outputRoot": str(output.resolve()),
        "passed": not errors,
        "status": "failed" if errors else ("passed_with_warnings" if warnings else "passed"),
        "counts": {"checks": len(checks), "errors": len(errors), "warnings": len(warnings)},
        "inputFingerprint": input_digest,
        "inputDetails": input_details,
        "inputChangeToken": input_token,
        "runtimeConfigFingerprint": fingerprint_config(runtime_config) if runtime_config else "",
        "runtimeConfigChangeToken": runtime_config_change_token(runtime_config) if runtime_config else "",
        "clinicalSchema": clinical_schema,
        "reportTimeZeroContract": report_time_zero_contract,
        "imagingProfile": imaging_profile,
        "checks": checks,
    }
    atomic_write_json(preflight_path(output), report)
    atomic_write_json(output / "preflight_report.json", report)
    _emit_progress(progress_callback, "finalizing", 1, 1, "数据预检报告已生成")
    return report
