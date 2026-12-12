from __future__ import annotations

import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Tuple

from .queue_match import PipelineInputError
from .safe_paths import UnsafePathError, inspect_path_no_reparse


@dataclass(frozen=True)
class _PathBinding:
    path: Path
    canonical: Path
    identity: Tuple[int, int, int, int, int, int]


def _time_ns(status: os.stat_result, name: str) -> int:
    value = getattr(status, name + "_ns", None)
    if value is not None:
        return int(value)
    return int(float(getattr(status, name, 0.0) or 0.0) * 1000000000)


def _identity(status: os.stat_result) -> Tuple[int, int, int, int, int, int]:
    return (
        int(getattr(status, "st_dev", 0) or 0),
        int(getattr(status, "st_ino", 0) or 0),
        int(getattr(status, "st_mode", 0) or 0),
        int(getattr(status, "st_size", -1)),
        _time_ns(status, "st_mtime"),
        _time_ns(status, "st_ctime"),
    )


def _capture_binding(path_value: object, expected: str, label: str) -> _PathBinding:
    raw = Path(str(path_value)).expanduser()
    if ".." in raw.parts:
        raise PipelineInputError("%s包含 .. 路径穿越，已拒绝：%s" % (label, raw))
    path = Path(os.path.abspath(str(raw)))
    try:
        before = inspect_path_no_reparse(path, allow_missing=False)
        if expected == "file" and not stat.S_ISREG(before.st_mode):
            raise PipelineInputError("%s不是普通文件：%s" % (label, path))
        if expected == "directory" and not stat.S_ISDIR(before.st_mode):
            raise PipelineInputError("%s不是普通目录：%s" % (label, path))
        canonical = path.resolve(strict=True)
        after = inspect_path_no_reparse(path, allow_missing=False)
    except PipelineInputError:
        raise
    except (UnsafePathError, OSError, RuntimeError) as exc:
        raise PipelineInputError(
            "%s路径不安全（拒绝符号链接/junction/reparse）：%s" % (label, path)
        ) from exc
    if _identity(before) != _identity(after):
        raise PipelineInputError("%s身份在校验期间发生变化：%s" % (label, path))
    return _PathBinding(path=path, canonical=canonical, identity=_identity(before))


def _same_binding(left: _PathBinding, right: _PathBinding) -> bool:
    try:
        same_object = left.path.samefile(right.path)
    except OSError as exc:
        raise PipelineInputError("无法确认 Output 物理身份。") from exc
    return bool(
        same_object
        and os.path.normcase(str(left.canonical))
        == os.path.normcase(str(right.canonical))
    )


def _verify_stable(binding: _PathBinding, expected: str, label: str) -> None:
    current = _capture_binding(binding.path, expected, label)
    if current.identity != binding.identity or os.path.normcase(
        str(current.canonical)
    ) != os.path.normcase(str(binding.canonical)):
        raise PipelineInputError("%s身份在校验返回前发生变化：%s" % (label, binding.path))


def _read_stable_manifest_json(
    binding: _PathBinding,
    label: str,
) -> Mapping[str, object]:
    """Read and parse exactly the file object captured by ``binding``."""

    try:
        with binding.path.open("rb") as handle:
            opened_before = _identity(os.fstat(handle.fileno()))
            if opened_before != binding.identity:
                raise PipelineInputError("%s在读取前已被替换：%s" % (label, binding.path))
            raw = handle.read()
            opened_after = _identity(os.fstat(handle.fileno()))
        if opened_after != opened_before:
            raise PipelineInputError("%s在读取期间发生变化：%s" % (label, binding.path))
        current = _capture_binding(
            binding.path,
            "file",
            label + " 稳定读取",
        )
    except PipelineInputError:
        raise
    except OSError as exc:
        raise PipelineInputError("%s无法稳定读取：%s" % (label, binding.path)) from exc
    if current.identity != binding.identity or os.path.normcase(
        str(current.canonical)
    ) != os.path.normcase(str(binding.canonical)):
        raise PipelineInputError("%s在读取后身份发生变化：%s" % (label, binding.path))
    try:
        payload = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PipelineInputError("%s不是有效 UTF-8 JSON：%s" % (label, binding.path)) from exc
    if not isinstance(payload, Mapping):
        raise PipelineInputError("%s顶层必须是 JSON object：%s" % (label, binding.path))
    return payload


def output_dir_from_manifest(manifest: Mapping[str, object]) -> Path:
    """Return the Output directory explicitly owned by a queue manifest."""

    outputs = manifest.get("outputs", {})
    output_value = outputs.get("outputDir", "") if isinstance(outputs, Mapping) else ""
    if not str(output_value or "").strip():
        raise PipelineInputError("队列清单缺少 outputs.outputDir。")
    return Path(str(output_value))


def same_physical_or_resolved_path(left: object, right: object) -> bool:
    """Compare existing ordinary paths without following reparse aliases."""

    left_path = Path(str(left))
    right_path = Path(str(right))
    left_type = "directory" if left_path.is_dir() else "file"
    right_type = "directory" if right_path.is_dir() else "file"
    if left_type != right_type:
        return False
    return _same_binding(
        _capture_binding(left_path, left_type, "左侧 Output 身份"),
        _capture_binding(right_path, right_type, "右侧 Output 身份"),
    )


def validate_manifest_output_binding(
    manifest_path: object,
    manifest: Mapping[str, object],
    output_dir: object,
    operation: str = "写入",
) -> Path:
    """Reject a manifest paired with a different run's Output before writes.

    The manifest's declared ``outputs.outputDir``, the selected output override,
    and the canonical ``queue_manifest.json`` must all identify the same
    physical run.  The returned path is safe for the caller to mutate only after
    this function succeeds.
    """

    manifest_file = Path(str(manifest_path))
    selected_output = Path(str(output_dir))
    bound_output = output_dir_from_manifest(manifest)
    operation_label = str(operation or "写入")
    try:
        selected_binding = _capture_binding(
            selected_output,
            "directory",
            "--output-dir",
        )
        bound_binding = _capture_binding(
            bound_output,
            "directory",
            "queue_manifest.outputs.outputDir",
        )
    except PipelineInputError as exc:
        raise PipelineInputError("拒绝{0}：{1}".format(operation_label, exc)) from exc
    if not _same_binding(bound_binding, selected_binding):
        raise PipelineInputError(
            "拒绝{0}：--output-dir 与 queue_manifest.outputs.outputDir 不一致，"
            "不能清理或覆盖其他运行的结果。".format(operation_label)
        )
    expected_manifest = selected_binding.path / "queue_manifest.json"
    try:
        manifest_binding = _capture_binding(
            manifest_file,
            "file",
            "queue_manifest.json",
        )
        expected_manifest_binding = _capture_binding(
            expected_manifest,
            "file",
            "Output 内 canonical queue_manifest.json",
        )
    except PipelineInputError as exc:
        raise PipelineInputError("拒绝{0}：{1}".format(operation_label, exc)) from exc
    if not _same_binding(manifest_binding, expected_manifest_binding):
        raise PipelineInputError(
            "拒绝{0}：queue_manifest.json 不属于当前 Output，不能跨运行写入结果。".format(
                operation_label
            )
        )
    try:
        current_manifest = _read_stable_manifest_json(
            manifest_binding,
            "queue_manifest.json",
        )
    except PipelineInputError as exc:
        raise PipelineInputError("拒绝{0}：{1}".format(operation_label, exc)) from exc
    if current_manifest != manifest:
        raise PipelineInputError(
            "拒绝{0}：queue_manifest.json 当前内容与调用方已解析的 manifest 不一致；"
            "文件可能在读取后被替换，不能继续写入。".format(operation_label)
        )
    # Recheck every authority-bearing path immediately before returning write
    # permission. Callers still invoke this before their first mutation.
    _verify_stable(selected_binding, "directory", "--output-dir")
    _verify_stable(bound_binding, "directory", "queue_manifest.outputs.outputDir")
    _verify_stable(manifest_binding, "file", "queue_manifest.json")
    _verify_stable(
        expected_manifest_binding,
        "file",
        "Output 内 canonical queue_manifest.json",
    )
    return selected_binding.path


__all__ = [
    "output_dir_from_manifest",
    "same_physical_or_resolved_path",
    "validate_manifest_output_binding",
]
