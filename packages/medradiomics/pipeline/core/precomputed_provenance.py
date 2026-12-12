from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import math
import os
import re
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd

from medradiomics.pipeline.core.queue_match import ID_COLUMN, PipelineInputError
from medradiomics.pipeline.core.safe_paths import UnsafePathError, require_regular_file_no_reparse


PRECOMPUTED_PROVENANCE_SCHEMA = "huangsir.radiomics.precomputed_feature_provenance.v1"
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class PrecomputedTableSnapshot:
    """One immutable, identity-bound read of a precomputed feature table."""

    path: Path
    canonical_path: Path
    data: bytes
    sha256: str
    identity: Tuple[int, int, int, int, int, int]
    suffix: str


def _stat_time_ns(status: os.stat_result, name: str) -> int:
    value = getattr(status, name + "_ns", None)
    if value is not None:
        return int(value)
    return int(float(getattr(status, name, 0.0) or 0.0) * 1000000000)


def _stat_identity(status: os.stat_result) -> Tuple[int, int, int, int, int, int]:
    """Return stable object/content metadata available on Python 3.7."""

    return (
        int(getattr(status, "st_dev", 0) or 0),
        int(getattr(status, "st_ino", 0) or 0),
        int(getattr(status, "st_mode", 0) or 0),
        int(getattr(status, "st_size", -1)),
        _stat_time_ns(status, "st_mtime"),
        _stat_time_ns(status, "st_ctime"),
    )


def _absolute_lexical(path: Path) -> Path:
    return Path(os.path.abspath(str(Path(path).expanduser())))


def _safe_table_path(path_value: object, label: str) -> Tuple[Path, Path]:
    """Resolve one ordinary table without following any reparse component."""

    declared = Path(str(path_value)).expanduser()
    if ".." in declared.parts:
        raise PipelineInputError("%s路径包含 .. 穿越，已拒绝：%s" % (label, declared))
    lexical = _absolute_lexical(declared)
    try:
        require_regular_file_no_reparse(lexical)
        canonical_root = lexical.parent.resolve(strict=True)
        canonical = lexical.resolve(strict=True)
        canonical.relative_to(canonical_root)
    except (UnsafePathError, OSError, RuntimeError, ValueError) as exc:
        raise PipelineInputError(
            "%s路径不安全（必须是当前目录内、无符号链接/junction 的普通文件）：%s"
            % (label, lexical)
        ) from exc
    return lexical, canonical


def read_precomputed_table_snapshot(
    path_value: object,
    label: str = "预计算特征表",
) -> PrecomputedTableSnapshot:
    """Read table bytes once while binding the opened object to its pathname.

    Parsing and the provenance digest both consume ``snapshot.data``.  The
    pathname is checked before open, against the open handle, after read, and
    again by :func:`verify_precomputed_table_snapshot` when validation ends.
    """

    path, canonical = _safe_table_path(path_value, label)
    suffix = path.suffix.lower()
    if suffix not in {".csv", ".xlsx", ".xls"}:
        raise PipelineInputError("%s只支持 .csv / .xlsx / .xls：%s" % (label, path))
    try:
        before = path.lstat()
        before_identity = _stat_identity(before)
        with path.open("rb") as handle:
            opened_before = _stat_identity(os.fstat(handle.fileno()))
            if opened_before != before_identity:
                raise PipelineInputError("%s在打开前被替换，已拒绝读取：%s" % (label, path))
            data = handle.read()
            opened_after = _stat_identity(os.fstat(handle.fileno()))
        if opened_after != opened_before:
            raise PipelineInputError("%s在读取期间发生变化，已拒绝使用：%s" % (label, path))
        require_regular_file_no_reparse(path)
        after_identity = _stat_identity(path.lstat())
    except PipelineInputError:
        raise
    except (UnsafePathError, OSError) as exc:
        raise PipelineInputError("%s无法安全读取：%s（%s）" % (label, path, exc)) from exc
    if after_identity != before_identity:
        raise PipelineInputError("%s路径身份在读取期间被替换，已拒绝使用：%s" % (label, path))
    if len(data) != int(before.st_size):
        raise PipelineInputError("%s读取字节数与文件身份不一致，已拒绝使用：%s" % (label, path))
    return PrecomputedTableSnapshot(
        path=path,
        canonical_path=canonical,
        data=bytes(data),
        sha256=hashlib.sha256(data).hexdigest(),
        identity=before_identity,
        suffix=suffix,
    )


def verify_precomputed_table_snapshot(
    snapshot: PrecomputedTableSnapshot,
    label: str = "预计算特征表",
) -> None:
    """Fail closed if the current path no longer names the validated bytes."""

    current = read_precomputed_table_snapshot(snapshot.path, label=label)
    if os.path.normcase(str(current.canonical_path)) != os.path.normcase(
        str(snapshot.canonical_path)
    ):
        raise PipelineInputError("%s验证期间路径解析结果发生变化：%s" % (label, snapshot.path))
    if current.identity != snapshot.identity:
        raise PipelineInputError("%s验证期间文件身份被替换：%s" % (label, snapshot.path))
    if not hmac.compare_digest(current.sha256, snapshot.sha256):
        raise PipelineInputError("%s验证期间文件内容 SHA-256 发生变化：%s" % (label, snapshot.path))


def _decode_csv_snapshot(snapshot: PrecomputedTableSnapshot, label: str) -> str:
    last_error: Optional[Exception] = None
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return snapshot.data.decode(encoding)
        except UnicodeDecodeError as exc:
            last_error = exc
    raise PipelineInputError(
        "%s编码无法识别：%s（%s）" % (label, snapshot.path, last_error)
    )


def _parse_table_snapshot(snapshot: PrecomputedTableSnapshot, label: str) -> pd.DataFrame:
    """Parse only the already captured bytes; never reopen the table path."""

    try:
        if snapshot.suffix == ".csv":
            return pd.read_csv(io.StringIO(_decode_csv_snapshot(snapshot, label)))
        engine = "openpyxl" if snapshot.suffix == ".xlsx" else "xlrd"
        return pd.read_excel(io.BytesIO(snapshot.data), engine=engine)
    except (OSError, ValueError, ImportError) as exc:
        raise PipelineInputError("%s无法解析：%s（%s）" % (label, snapshot.path, exc)) from exc


def load_precomputed_feature_table(
    path_value: object,
    label: str = "预计算特征表",
) -> Tuple[pd.DataFrame, PrecomputedTableSnapshot]:
    snapshot = read_precomputed_table_snapshot(path_value, label=label)
    return _parse_table_snapshot(snapshot, label), snapshot


def provenance_sidecar_path(table_path: Path) -> Path:
    """Return the one canonical sidecar name for a precomputed feature table.

    ``features.csv`` and ``features.xlsx`` both use ``features.provenance.json``.
    Keeping one deterministic adjacent filename prevents a directory-level
    metadata file from being silently applied to the wrong table.
    """

    path = Path(table_path)
    return path.with_name(path.stem + ".provenance.json")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        while True:
            block = handle.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def _read_raw_header(snapshot: PrecomputedTableSnapshot, label: str) -> List[str]:
    """Read the unmangled header from the same immutable table bytes."""

    if snapshot.suffix == ".csv":
        row = next(csv.reader(io.StringIO(_decode_csv_snapshot(snapshot, label))), [])
        return [str(value).strip() for value in row]
    if snapshot.suffix in {".xlsx", ".xls"}:
        engine = "openpyxl" if snapshot.suffix == ".xlsx" else "xlrd"
        try:
            header = pd.read_excel(
                io.BytesIO(snapshot.data),
                header=None,
                nrows=1,
                engine=engine,
            )
        except (OSError, ValueError, ImportError) as exc:
            raise PipelineInputError(
                "%s表头无法解析：%s（%s）" % (label, snapshot.path, exc)
            ) from exc
        if header.empty:
            return []
        return [
            "" if pd.isna(value) else str(value).strip()
            for value in header.iloc[0].tolist()
        ]
    raise PipelineInputError("%s只支持 .csv / .xlsx / .xls：%s" % (label, snapshot.path))


def _require_unique_columns(
    snapshot: PrecomputedTableSnapshot,
    table: pd.DataFrame,
    label: str,
) -> None:
    raw_columns = _read_raw_header(snapshot, label)
    path = snapshot.path
    if not raw_columns:
        raise PipelineInputError("预计算特征表没有表头：%s" % path)
    empty = [index + 1 for index, value in enumerate(raw_columns) if not value]
    if empty:
        raise PipelineInputError("预计算特征表存在空列名（第 %s 列）：%s" % (empty[0], path))
    folded = [value.casefold() for value in raw_columns]
    counts = Counter(folded)
    duplicates = sorted({raw_columns[index] for index, value in enumerate(folded) if counts[value] > 1})
    if duplicates:
        raise PipelineInputError(
            "预计算特征表存在重复列名（列名大小写也必须唯一）：%s。请先修正表头并重新生成 provenance。"
            % "、".join(duplicates[:8])
        )
    normalized = [str(value).strip() for value in table.columns]
    normalized_folded = [value.casefold() for value in normalized]
    if len(set(normalized_folded)) != len(normalized_folded):
        raise PipelineInputError("预计算特征表读取后出现重复列名：%s" % path)


def _require_numeric_features(table: pd.DataFrame, feature_columns: List[str], label: str) -> None:
    for column in feature_columns:
        original = table[column]
        numeric = pd.to_numeric(original, errors="coerce")
        invalid = original.notna() & numeric.isna()
        if bool(invalid.any()):
            raise PipelineInputError("%s特征列不是纯数值：%s" % (label, column))
        if not bool(numeric.notna().any()):
            raise PipelineInputError("%s特征列全部为空：%s" % (label, column))
        finite = numeric.dropna().map(lambda value: math.isfinite(float(value)))
        if not bool(finite.all()):
            raise PipelineInputError("%s特征列包含 NaN 之外的无穷值：%s" % (label, column))


def _read_sidecar(path: Path, label: str) -> Dict[str, object]:
    if not path.is_file():
        raise PipelineInputError(
            "%s缺少正式来源 sidecar：%s。请在特征表旁提供 <表名>.provenance.json；"
            "至少声明 schema、route、kind、formalValidationEligible、featureTable、"
            "extractionConfiguration、normalization（Deep/HE 的 model 必须绑定实际资产文件；"
            "Habitat 另需 mapIndex、algorithmAsset，以及 mapIndex 内每张 NIfTI 地图的"
            " SHA-256/size 绑定）。"
            "无 sidecar 的 ID+数值表不会进入正式验证。" % (label, path)
        )
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PipelineInputError("%s provenance JSON 无法读取：%s（%s）" % (label, path, exc)) from exc
    if not isinstance(payload, dict):
        raise PipelineInputError("%s provenance 顶层必须是 JSON object：%s" % (label, path))
    return payload


def _sha256_value(value: object, field: str, label: str) -> str:
    text = str(value or "").strip().lower()
    if text.startswith("sha256:"):
        text = text.split(":", 1)[1]
    if not _SHA256_PATTERN.fullmatch(text):
        raise PipelineInputError("%s provenance.%s 必须是 64 位 SHA-256：%s" % (label, field, text or "<空>"))
    return text


def _require_equal(actual: object, expected: object, field: str, label: str) -> None:
    if actual != expected:
        raise PipelineInputError(
            "%s provenance.%s 与当前运行配置不一致；sidecar=%s，当前=%s。"
            % (
                label,
                field,
                json.dumps(actual, ensure_ascii=False, sort_keys=True),
                json.dumps(expected, ensure_ascii=False, sort_keys=True),
            )
        )


def _same_file_identity(left: Path, right: Path, field: str, label: str) -> bool:
    """Compare physical file identity, including Windows hard links."""

    try:
        return Path(left).samefile(Path(right))
    except OSError as exc:
        raise PipelineInputError(
            "%s provenance.%s.file 无法安全确认文件身份：%s"
            % (label, field, left)
        ) from exc


def _resolve_bound_file(
    table_path: Path,
    sidecar_path: Path,
    payload: object,
    field: str,
    label: str,
) -> Dict[str, object]:
    """Resolve one non-empty adjacent asset without trusting lexical identity."""

    if not isinstance(payload, dict):
        raise PipelineInputError(
            "%s provenance.%s 必须是绑定实际资产文件名与 SHA-256 的 JSON object。"
            % (label, field)
        )
    asset_file = str(payload.get("file", "") or "").strip()
    relative = Path(asset_file)
    if not asset_file or relative.is_absolute() or ".." in relative.parts:
        raise PipelineInputError(
            "%s provenance.%s.file 必须是特征表目录内的相对路径。"
            % (label, field)
        )
    try:
        asset_root = table_path.parent.resolve(strict=True)
        # strict resolution follows symlinks/junctions and fails closed on
        # broken or cyclic reparse paths before containment is evaluated.
        asset_path = (table_path.parent / relative).resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise PipelineInputError(
            "%s provenance.%s.file 无法安全解析（可能是损坏的 reparse 路径）：%s"
            % (label, field, asset_file)
        ) from exc
    try:
        asset_path.relative_to(asset_root)
    except ValueError as exc:
        raise PipelineInputError(
            "%s provenance.%s.file 逃逸特征表目录：%s"
            % (label, field, asset_file)
        ) from exc
    if not asset_path.is_file():
        raise PipelineInputError(
            "%s provenance.%s.file 不存在或不可读取：%s"
            % (label, field, asset_path)
        )
    if _same_file_identity(asset_path, table_path, field, label) or _same_file_identity(
        asset_path,
        sidecar_path,
        field,
        label,
    ):
        raise PipelineInputError(
            "%s provenance.%s.file 不能复用特征表或 sidecar 本身作为算法/模型资产。"
            % (label, field)
        )
    try:
        if asset_path.stat().st_size <= 0:
            raise PipelineInputError(
                "%s provenance.%s.file 是空文件：%s" % (label, field, asset_path)
            )
    except OSError as exc:
        raise PipelineInputError(
            "%s provenance.%s.file 无法读取：%s" % (label, field, asset_path)
        ) from exc
    declared_hash = _sha256_value(payload.get("sha256"), field + ".sha256", label)
    return {"path": str(asset_path), "declaredSha256": declared_hash}


def _validate_bound_file(
    table_path: Path,
    sidecar_path: Path,
    payload: object,
    field: str,
    label: str,
) -> Dict[str, object]:
    """Validate one non-empty, adjacent asset and return its actual digest."""

    resolved = _resolve_bound_file(table_path, sidecar_path, payload, field, label)
    asset_path = Path(str(resolved["path"]))
    declared_hash = str(resolved["declaredSha256"])
    try:
        actual_hash = sha256_file(asset_path)
    except OSError as exc:
        raise PipelineInputError(
            "%s provenance.%s.file 无法读取：%s" % (label, field, asset_path)
        ) from exc
    if not hmac.compare_digest(declared_hash, actual_hash):
        raise PipelineInputError(
            "%s %s SHA-256 与实际资产不一致（实际 %s）。"
            % (label, field, actual_hash)
        )
    return {"path": str(asset_path), "sha256": actual_hash}


def _habitat_map_index_column(
    table: pd.DataFrame,
    aliases: List[str],
    field: str,
    label: str,
) -> str:
    lookup = {str(column).strip().casefold(): str(column) for column in table.columns}
    for alias in aliases:
        match = lookup.get(str(alias).strip().casefold())
        if match:
            return match
    raise PipelineInputError(
        "%s 缺少 %s 列；可接受列名：%s。"
        % (label, field, "、".join(aliases))
    )


def _read_habitat_map_index(path: Path, label: str) -> pd.DataFrame:
    suffix = path.suffix.lower()
    try:
        if suffix == ".csv":
            try:
                return pd.read_csv(path, encoding="utf-8-sig")
            except UnicodeDecodeError:
                return pd.read_csv(path, encoding="gbk")
        if suffix == ".xlsx":
            return pd.read_excel(path, engine="openpyxl")
        if suffix == ".xls":
            return pd.read_excel(path, engine="xlrd")
    except (OSError, ValueError) as exc:
        raise PipelineInputError("%s 无法读取：%s（%s）" % (label, path, exc)) from exc
    raise PipelineInputError("%s 只支持 .csv / .xlsx / .xls：%s" % (label, path))


def _strict_positive_integer(value: object, field: str, label: str) -> int:
    if pd.api.types.is_bool(value):
        raise PipelineInputError("%s %s 必须是大于 0 的有限整数。" % (label, field))
    try:
        missing = bool(pd.isna(value))
    except (TypeError, ValueError):
        missing = False
    if missing:
        raise PipelineInputError("%s %s 必须是大于 0 的有限整数。" % (label, field))
    try:
        numeric = Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise PipelineInputError("%s %s 必须是大于 0 的有限整数。" % (label, field)) from exc
    if not numeric.is_finite() or numeric != numeric.to_integral_value() or numeric <= 0:
        raise PipelineInputError("%s %s 必须是大于 0 的有限整数。" % (label, field))
    return int(numeric)


def resolve_habitat_map_index_dependencies(
    map_index_path: Path,
    *,
    verify_content: bool = False,
    label: str = "Habitat map index",
) -> Dict[str, Path]:
    """Resolve every NIfTI map referenced by a protected Habitat map index.

    The protected index must record an exact SHA-256 and byte size for every
    map.  Checkpoint callers use the returned closure to fingerprint the live
    bytes; formal-validation callers additionally request comparison with the
    declarations protected by the map-index hash in the sidecar.
    """

    path = Path(map_index_path)
    table = _read_habitat_map_index(path, label)
    table.columns = [str(column).strip() for column in table.columns]
    map_column = _habitat_map_index_column(
        table,
        ["habitatMap", "habitat_map", "mapPath", "map_path", "map"],
        "地图路径",
        label,
    )
    hash_column = _habitat_map_index_column(
        table,
        [
            "habitatMapSha256",
            "habitat_map_sha256",
            "mapSha256",
            "map_sha256",
        ],
        "地图 SHA-256",
        label,
    )
    size_column = _habitat_map_index_column(
        table,
        [
            "habitatMapSizeBytes",
            "habitat_map_size_bytes",
            "mapSizeBytes",
            "map_size_bytes",
        ],
        "地图字节数",
        label,
    )
    if table.empty:
        raise PipelineInputError("%s 为空，无法绑定实际 Habitat map。" % label)
    try:
        map_root = path.parent.resolve(strict=True)
    except OSError as exc:
        raise PipelineInputError("%s 所在目录无法安全解析：%s" % (label, path.parent)) from exc

    dependencies: Dict[str, Path] = {}
    seen_paths = set()
    for position, (_, row) in enumerate(table.iterrows(), 1):
        raw_map = row[map_column]
        try:
            missing_map = bool(pd.isna(raw_map))
        except (TypeError, ValueError):
            missing_map = False
        map_text = "" if missing_map else str(raw_map).strip()
        if not map_text:
            raise PipelineInputError("%s 第 %d 行存在空地图路径。" % (label, position))
        candidate = Path(map_text)
        if not candidate.is_absolute():
            candidate = path.parent / candidate
        try:
            candidate = candidate.resolve(strict=True)
            candidate.relative_to(map_root)
        except (OSError, RuntimeError, ValueError) as exc:
            raise PipelineInputError(
                "%s 第 %d 行地图无法安全解析或逃逸索引目录：%s"
                % (label, position, map_text)
            ) from exc
        lowered_name = candidate.name.casefold()
        if not (lowered_name.endswith(".nii") or lowered_name.endswith(".nii.gz")):
            raise PipelineInputError(
                "%s 第 %d 行地图必须是 .nii 或 .nii.gz：%s"
                % (label, position, candidate)
            )
        if not candidate.is_file():
            raise PipelineInputError("%s 引用的地图不存在：%s" % (label, candidate))
        normalized_path = str(candidate).casefold()
        if normalized_path in seen_paths:
            raise PipelineInputError("%s 多行引用了同一地图文件：%s" % (label, candidate))
        seen_paths.add(normalized_path)

        declared_hash = _sha256_value(
            row[hash_column],
            "mapIndex.%s[row=%d]" % (hash_column, position),
            label,
        )
        declared_size = _strict_positive_integer(
            row[size_column],
            "mapIndex.%s[row=%d]" % (size_column, position),
            label,
        )
        try:
            actual_size = int(candidate.stat().st_size)
        except OSError as exc:
            raise PipelineInputError("%s 地图无法读取：%s" % (label, candidate)) from exc
        if actual_size <= 0:
            raise PipelineInputError("%s 地图是空文件：%s" % (label, candidate))
        if verify_content and actual_size != declared_size:
            raise PipelineInputError(
                "%s 地图 sizeBytes 与实际文件不一致：%s（声明 %d，实际 %d）。"
                % (label, candidate, declared_size, actual_size)
            )
        if verify_content:
            try:
                actual_hash = sha256_file(candidate)
            except OSError as exc:
                raise PipelineInputError("%s 地图无法读取：%s" % (label, candidate)) from exc
            if not hmac.compare_digest(declared_hash, actual_hash):
                raise PipelineInputError(
                    "%s 地图 SHA-256 与实际文件不一致：%s（实际 %s）。"
                    % (label, candidate, actual_hash)
                )
        dependencies["habitatMap:%06d" % position] = candidate
    return dependencies


def resolve_precomputed_provenance_dependencies(table_path: Path) -> Dict[str, Path]:
    """Resolve the sidecar and every declared asset needed by one table.

    This is intentionally a path-closure operation for checkpointing.  It uses
    the same containment and physical-identity rules as formal validation;
    actual content hashes are computed once by the caller's fingerprint layer.
    """

    path = Path(table_path)
    sidecar = provenance_sidecar_path(path)
    payload = _read_sidecar(sidecar, "预计算特征表")
    if payload.get("schema") != PRECOMPUTED_PROVENANCE_SCHEMA:
        raise PipelineInputError(
            "预计算特征表 provenance.schema 必须为 %s：%s"
            % (PRECOMPUTED_PROVENANCE_SCHEMA, sidecar)
        )
    if not isinstance(payload.get("formalValidationEligible"), bool):
        raise PipelineInputError(
            "预计算特征表 provenance.formalValidationEligible 必须是 JSON boolean；"
            "它仅表示生产方声明，不授予本系统正式验证资格。"
        )
    feature_table = payload.get("featureTable", {})
    if not isinstance(feature_table, dict):
        raise PipelineInputError("预计算特征表 provenance.featureTable 必须是 JSON object。")
    if str(feature_table.get("file", "") or "") != path.name:
        raise PipelineInputError(
            "预计算特征表 provenance.featureTable.file 未绑定当前文件：%s" % path
        )
    _sha256_value(feature_table.get("sha256"), "featureTable.sha256", "预计算特征表")

    route = str(payload.get("route", "") or "").strip().lower()
    kind = str(payload.get("kind", "") or "").strip().lower()
    expected_kinds = {
        "deep": "deep_features",
        "he": "he_features",
        "habitat": "habitat_features",
    }
    if route not in expected_kinds or kind != expected_kinds[route]:
        raise PipelineInputError(
            "预计算特征表 provenance route/kind 不受支持：%s/%s。" % (route or "<空>", kind or "<空>")
        )

    dependencies = {"provenanceSidecar": sidecar}
    he_engine = ""
    if route == "he":
        extraction = payload.get("extractionConfiguration")
        if not isinstance(extraction, dict) or not extraction:
            raise PipelineInputError(
                "预计算 HE 特征 provenance.extractionConfiguration 必须是非空 JSON object。"
            )
        he_engine = str(extraction.get("engine", "") or "").strip().lower()
    if route == "deep" or (route == "he" and he_engine != "handcrafted_pathomics"):
        model = payload.get("model", {})
        if not isinstance(model, dict):
            raise PipelineInputError("预计算特征表 provenance.model 必须是 JSON object。")
        fingerprint_field = (
            "weightsSha256" if model.get("weightsSha256") else "trustedAssetFingerprint"
        )
        fingerprint = _sha256_value(
            model.get(fingerprint_field),
            "model." + fingerprint_field,
            "预计算特征表",
        )
        bound_model = _resolve_bound_file(
            path,
            sidecar,
            {"file": model.get("assetFile"), "sha256": fingerprint},
            "model.asset",
            "预计算特征表",
        )
        dependencies["modelAsset"] = Path(str(bound_model["path"]))
    elif route == "habitat":
        bound_map = _resolve_bound_file(
            path,
            sidecar,
            payload.get("mapIndex"),
            "mapIndex",
            "预计算特征表",
        )
        bound_algorithm = _resolve_bound_file(
            path,
            sidecar,
            payload.get("algorithmAsset"),
            "algorithmAsset",
            "预计算特征表",
        )
        map_path = Path(str(bound_map["path"]))
        algorithm_path = Path(str(bound_algorithm["path"]))
        if _same_file_identity(algorithm_path, map_path, "algorithmAsset", "预计算特征表"):
            raise PipelineInputError(
                "预计算特征表 provenance.algorithmAsset.file 不能复用 mapIndex 数据索引作为算法资产。"
            )
        dependencies["mapIndex"] = map_path
        dependencies["algorithmAsset"] = algorithm_path
        dependencies.update(
            resolve_habitat_map_index_dependencies(
                map_path,
                verify_content=False,
                label="预计算特征表 Habitat map index",
            )
        )
    return dependencies


def validate_precomputed_feature_provenance(
    table_path: Path,
    table: pd.DataFrame,
    table_snapshot: PrecomputedTableSnapshot,
    *,
    label: str,
    expected_route: str,
    expected_kind: str,
    expected_extraction_configuration: Dict[str, object],
    expected_normalization: Dict[str, object],
    expected_model_id: str = "",
    expected_embedding_dimension: Optional[int] = None,
    require_model_asset: bool = False,
    required_artifact_field: str = "",
    required_asset_field: str = "",
) -> Dict[str, object]:
    """Validate an adjacent cryptographic provenance contract, fail closed.

    The sidecar binds the exact table bytes, ordered schema, feature dimension,
    route, readable model/algorithm asset files, and effective extraction
    configuration. Habitat validation additionally binds every indexed NIfTI
    map's exact size and SHA-256. These checks prove local integrity and asset
    binding only. A sidecar's self-declared eligibility and locally supplied
    model/algorithm bytes never grant system-wide formal-validation status.
    """

    path = _absolute_lexical(Path(table_path))
    if not isinstance(table_snapshot, PrecomputedTableSnapshot):
        raise PipelineInputError("%s校验缺少不可变特征表快照。" % label)
    if os.path.normcase(str(path)) != os.path.normcase(str(table_snapshot.path)):
        raise PipelineInputError("%s快照未绑定当前特征表路径：%s" % (label, path))
    _require_unique_columns(table_snapshot, table, label)
    normalized_columns = [str(column).strip() for column in table.columns]
    if ID_COLUMN not in normalized_columns:
        raise PipelineInputError("%s缺少 %s 列：%s" % (label, ID_COLUMN, path))
    feature_columns = [column for column in normalized_columns if column != ID_COLUMN]
    if not feature_columns:
        raise PipelineInputError("%s没有可用特征列：%s" % (label, path))
    _require_numeric_features(table, feature_columns, label)

    sidecar = provenance_sidecar_path(path)
    payload = _read_sidecar(sidecar, label)
    if payload.get("schema") != PRECOMPUTED_PROVENANCE_SCHEMA:
        raise PipelineInputError(
            "%s provenance.schema 必须为 %s：%s" % (label, PRECOMPUTED_PROVENANCE_SCHEMA, sidecar)
        )
    producer_eligibility = payload.get("formalValidationEligible")
    if not isinstance(producer_eligibility, bool):
        raise PipelineInputError(
            "%s provenance.formalValidationEligible 必须是 JSON boolean；"
            "它仅表示生产方声明，不授予本系统正式验证资格。" % label
        )
    if str(payload.get("route", "") or "") != expected_route:
        raise PipelineInputError(
            "%s provenance.route 不匹配：需要 %s，实际 %s。禁止跨路线复用预计算表。"
            % (label, expected_route, payload.get("route", "<空>"))
        )
    if str(payload.get("kind", "") or "") != expected_kind:
        raise PipelineInputError(
            "%s provenance.kind 不匹配：需要 %s，实际 %s。" % (label, expected_kind, payload.get("kind", "<空>"))
        )

    feature_table = payload.get("featureTable", {})
    if not isinstance(feature_table, dict):
        raise PipelineInputError("%s provenance.featureTable 必须是 JSON object。" % label)
    if str(feature_table.get("file", "") or "") != path.name:
        raise PipelineInputError(
            "%s provenance.featureTable.file 必须精确绑定当前文件名：需要 %s，实际 %s。"
            % (label, path.name, feature_table.get("file", "<空>"))
        )
    declared_hash = _sha256_value(feature_table.get("sha256"), "featureTable.sha256", label)
    # Authenticate the exact bytes already parsed by the loader. Reopening the
    # pathname here would allow a different version to be parsed and certified.
    actual_hash = table_snapshot.sha256
    if not hmac.compare_digest(declared_hash, actual_hash):
        raise PipelineInputError(
            "%s特征表 SHA-256 与 provenance 不一致（实际 %s）；文件可能在生成 sidecar 后被修改。"
            % (label, actual_hash)
        )
    if str(feature_table.get("idColumn", "") or "") != ID_COLUMN:
        raise PipelineInputError("%s provenance.featureTable.idColumn 必须为 %s。" % (label, ID_COLUMN))
    declared_columns = feature_table.get("featureColumns")
    if not isinstance(declared_columns, list) or any(not isinstance(value, str) for value in declared_columns):
        raise PipelineInputError("%s provenance.featureTable.featureColumns 必须是有序字符串数组。" % label)
    if declared_columns != feature_columns:
        raise PipelineInputError(
            "%s实际特征列与 provenance 不一致；列名和顺序都必须精确匹配。" % label
        )
    dimension_field = "embeddingDimension" if expected_model_id else "featureDimension"
    try:
        declared_dimension = int(feature_table.get(dimension_field))
    except (TypeError, ValueError):
        raise PipelineInputError(
            "%s provenance.featureTable.%s 必须是正整数。" % (label, dimension_field)
        )
    if declared_dimension != len(feature_columns):
        raise PipelineInputError(
            "%s provenance 维度为 %d，但实际有 %d 个特征列。"
            % (label, declared_dimension, len(feature_columns))
        )
    if expected_embedding_dimension is not None and declared_dimension != int(expected_embedding_dimension):
        raise PipelineInputError(
            "%s embedding 维度与当前模型配置不一致：sidecar=%d，当前=%d。"
            % (label, declared_dimension, int(expected_embedding_dimension))
        )

    asset_fingerprint = ""
    asset_fingerprint_field = ""
    model_asset_path = ""
    model = payload.get("model", {})
    if expected_model_id or require_model_asset:
        if not isinstance(model, dict):
            raise PipelineInputError("%s provenance.model 必须是 JSON object。" % label)
        model_id = str(model.get("modelId", "") or "")
        if not model_id:
            raise PipelineInputError("%s provenance.model.modelId 不能为空。" % label)
        if expected_model_id and model_id != expected_model_id:
            raise PipelineInputError(
                "%s provenance 模型不匹配：需要 %s，实际 %s。" % (label, expected_model_id, model_id)
            )
        fingerprint_field = "weightsSha256" if model.get("weightsSha256") else "trustedAssetFingerprint"
        asset_fingerprint = _sha256_value(model.get(fingerprint_field), "model." + fingerprint_field, label)
        asset_fingerprint_field = fingerprint_field
        asset_file = str(model.get("assetFile", "") or "").strip()
        bound_model_asset = _validate_bound_file(
            path,
            sidecar,
            {"file": asset_file, "sha256": asset_fingerprint},
            "model.asset",
            label,
        )
        model_asset_path = str(bound_model_asset["path"])
        if not hmac.compare_digest(asset_fingerprint, str(bound_model_asset["sha256"])):
            raise PipelineInputError(
                "%s provenance.model.%s 与实际模型资产 SHA-256 不一致。"
                % (label, fingerprint_field)
            )

    extraction = payload.get("extractionConfiguration")
    if not isinstance(extraction, dict) or not extraction:
        raise PipelineInputError("%s provenance.extractionConfiguration 必须是非空 JSON object。" % label)
    _require_equal(extraction, expected_extraction_configuration, "extractionConfiguration", label)
    normalization = payload.get("normalization")
    if not isinstance(normalization, dict) or not normalization:
        raise PipelineInputError("%s provenance.normalization 必须是非空 JSON object。" % label)
    _require_equal(normalization, expected_normalization, "normalization", label)

    artifact_meta: Dict[str, object] = {}
    bound_artifact_path = ""
    if required_artifact_field:
        artifact = payload.get(required_artifact_field)
        bound_artifact = _validate_bound_file(
            path,
            sidecar,
            artifact,
            required_artifact_field,
            label,
        )
        artifact_meta = {
            required_artifact_field + "Path": str(bound_artifact["path"]),
            required_artifact_field + "Sha256": str(bound_artifact["sha256"]),
        }
        bound_artifact_path = str(bound_artifact["path"])

    if required_asset_field:
        bound_asset = _validate_bound_file(
            path,
            sidecar,
            payload.get(required_asset_field),
            required_asset_field,
            label,
        )
        if bound_artifact_path and _same_file_identity(
            Path(str(bound_asset["path"])),
            Path(bound_artifact_path),
            required_asset_field,
            label,
        ):
            raise PipelineInputError(
                "%s provenance.%s.file 不能复用 %s 数据索引作为算法资产。"
                % (label, required_asset_field, required_artifact_field)
            )
        artifact_meta.update(
            {
                required_asset_field + "Path": str(bound_asset["path"]),
                required_asset_field + "Sha256": str(bound_asset["sha256"]),
            }
        )

    verify_precomputed_table_snapshot(table_snapshot, label=label)
    readiness_warning = (
        "预计算 sidecar 与本地模型/算法资产仅完成哈希完整性和资产绑定；"
        "生产方自声明不能替代受信注册、独立复核或外部验证，因此本次仅限探索性使用。"
    )
    return {
        "formalValidationEligible": False,
        "producerFormalValidationDeclared": producer_eligibility is True,
        "integrityVerified": True,
        "assetBound": bool(model_asset_path or artifact_meta),
        "researchReadiness": "exploratory_only",
        "readinessGate": "precomputed_source_requires_independent_trust",
        "readinessGates": ["precomputed_source_requires_independent_trust"],
        "readinessWarnings": [readiness_warning],
        "provenanceSchema": PRECOMPUTED_PROVENANCE_SCHEMA,
        "provenancePath": str(sidecar),
        "featureTableSha256": actual_hash,
        "featureColumns": feature_columns,
        "featureDimension": len(feature_columns),
        "provenanceRoute": expected_route,
        "provenanceKind": expected_kind,
        "modelId": expected_model_id or str(model.get("modelId", "") if isinstance(model, dict) else ""),
        "modelAssetFingerprint": asset_fingerprint,
        "modelAssetFingerprintType": asset_fingerprint_field,
        "modelAssetPath": model_asset_path,
        "extractionConfiguration": extraction,
        "normalization": normalization,
        **artifact_meta,
    }
