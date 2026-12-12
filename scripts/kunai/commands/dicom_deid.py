"""DICOM 影像去标识化（PHI 标签剥离）。

按 DICOM PS3.15「Basic Application Level Confidentiality Profile」的标签子集，
清除/伪匿名化患者与机构等可识别信息。pydicom 为可选依赖（pip install pydicom）。

安全设计：
  - 默认 dry-run，仅报告每个文件可脱敏的标签数；--apply 才写盘。
  - 推荐 --out-dir 输出匿名化副本，避免覆盖原始影像。
  - --hash-ids 用 SHA-256 对 PatientID 做确定性伪匿名化，保留同一患者跨检查的可关联性（科研常用）。
  - 涉及真实患者数据仍需 IRB 审批与完整去标识化方案（见平台 README 合规红线）。
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

try:
    import pydicom
except ImportError:  # pragma: no cover
    pydicom = None  # type: ignore

# DICOM PS3.15 Table E.1-1 核心需脱敏标签子集：(group, element) -> 说明
CONFIDENTIAL_TAGS = {
    (0x0008, 0x0050): "AccessionNumber",
    (0x0008, 0x0080): "InstitutionName",
    (0x0008, 0x0081): "InstitutionAddress",
    (0x0008, 0x0090): "ReferringPhysicianName",
    (0x0008, 0x1010): "StationName",
    (0x0008, 0x1048): "PhysicianOfRecord",
    (0x0008, 0x1050): "PerformingPhysicianName",
    (0x0008, 0x1060): "NameOfPhysiciansReadingStudy",
    (0x0008, 0x1070): "OperatorsName",
    (0x0010, 0x0010): "PatientName",
    (0x0010, 0x0020): "PatientID",
    (0x0010, 0x0030): "PatientBirthDate",
    (0x0010, 0x0040): "PatientSex",
    (0x0010, 0x1000): "OtherPatientIDs",
    (0x0010, 0x1001): "OtherPatientNames",
    (0x0010, 0x1005): "PatientBirthName",
    (0x0010, 0x1010): "PatientAge",
    (0x0010, 0x2154): "PatientTelephoneNumbers",
    (0x0010, 0x4000): "PatientComments",
    # 日期/时间标签（默认清除，--keep-date 可保留）
    (0x0008, 0x0020): "StudyDate",
    (0x0008, 0x0021): "SeriesDate",
    (0x0008, 0x0022): "AcquisitionDate",
    (0x0008, 0x0023): "ContentDate",
    (0x0008, 0x002A): "AcquisitionDateTime",
    (0x0008, 0x0030): "StudyTime",
    (0x0008, 0x0031): "SeriesTime",
    (0x0008, 0x0032): "AcquisitionTime",
    (0x0008, 0x0033): "ContentTime",
}

# 日期/时间标签：默认清除，--keep-date 可保留
_DATE_TAGS = {
    (0x0008, 0x0020),  # StudyDate
    (0x0008, 0x0021),  # SeriesDate
    (0x0008, 0x0022),  # AcquisitionDate
    (0x0008, 0x0023),  # ContentDate
    (0x0008, 0x002A),  # AcquisitionDateTime
    (0x0008, 0x0030),  # StudyTime
    (0x0008, 0x0031),  # SeriesTime
    (0x0008, 0x0032),  # AcquisitionTime
    (0x0008, 0x0033),  # ContentTime
    (0x0010, 0x0030),  # PatientBirthDate
}

_PATIENT_ID = (0x0010, 0x0020)


def _pseudo_id(original: str) -> str:
    """对 PatientID 做确定性伪匿名化（保留队列内关联，去除真实标识）。"""
    digest = hashlib.sha256(original.encode("utf-8", "ignore")).hexdigest()[:12].upper()
    return f"P{digest}"


def anonymize_dataset(ds, tags, hash_ids: bool = False, keep_date: bool = False) -> int:
    """对单个 Dataset 脱敏，返回修改的标签数。"""
    modified = 0
    for tag_key in tags:
        if tag_key not in ds:
            continue
        if tag_key == _PATIENT_ID and hash_ids:
            ds[tag_key].value = _pseudo_id(str(ds[tag_key].value))
        elif tag_key in _DATE_TAGS and keep_date:
            continue
        else:
            ds[tag_key].value = ""
        modified += 1
    return modified


def _parse_tags(text: str) -> list[tuple[int, int]]:
    """解析 '0010,0010;0010,0020' 形式的十六进制标签列表。"""
    tags: list[tuple[int, int]] = []
    for part in text.split(";"):
        part = part.strip()
        if not part:
            continue
        group, element = part.split(",")
        tags.append((int(group, 16), int(element, 16)))
    return tags


def _collect_dicoms(paths: list[str]) -> list[Path]:
    found: set[Path] = set()
    for raw in paths:
        p = Path(raw)
        if p.is_file():
            found.add(p)
            continue
        for ext in ("*.dcm", "*.DCM", "*.dicom", "*.ima"):
            found.update(p.rglob(ext))
    return sorted(found)


def run(args: argparse.Namespace, logger) -> int:
    if pydicom is None:
        logger.error("未安装 pydicom（可执行 pip install pydicom / uv sync --extra dicom）")
        return 2
    files = _collect_dicoms(args.dicom_dir)
    if not files:
        logger.warning("未找到 DICOM 文件")
        return 0

    tags = _parse_tags(args.tags) if args.tags else list(CONFIDENTIAL_TAGS.keys())
    logger.info("脱敏标签 %d 个，DICOM 文件 %d 个", len(tags), len(files))

    total = 0
    for f in files:
        try:
            ds = pydicom.dcmread(str(f))
        except Exception as exc:  # noqa: BLE001
            logger.warning("跳过（读取失败）%s: %s", f, exc)
            continue
        n = anonymize_dataset(ds, tags, hash_ids=args.hash_ids, keep_date=args.keep_date)
        total += n
        if not args.apply:
            logger.info("[dry-run] %s（可脱敏 %d 个标签）", f, n)
            continue
        if args.out_dir:
            out = Path(args.out_dir) / f.name
            Path(args.out_dir).mkdir(parents=True, exist_ok=True)
        else:
            out = f
        ds.save_as(str(out))
        logger.info("[apply] %s -> %s（脱敏 %d 个标签）", f, out, n)

    logger.info("共 %d 个文件，%d 处标签可脱敏", len(files), total)
    return 0


def build_parser(subparsers: argparse._SubParsersAction, parents=None) -> argparse.ArgumentParser:
    p = subparsers.add_parser("dicom-deid", help="DICOM 影像去标识化（需 pydicom）", parents=parents or [])
    p.add_argument("dicom_dir", nargs="+", help="DICOM 文件或目录（可多个）")
    p.add_argument("--apply", action="store_true", help="写回（默认 dry-run）")
    p.add_argument("--out-dir", help="输出目录（写匿名化副本，推荐；默认原地覆盖）")
    p.add_argument("--tags", help="自定义标签列表（十六进制，分号分隔，如 0010,0010;0010,0020）")
    p.add_argument("--hash-ids", action="store_true", help="PatientID 用 SHA-256 伪匿名化")
    p.add_argument("--keep-date", action="store_true", help="保留日期标签（默认清除）")
    p.set_defaults(func=run)
    return p
