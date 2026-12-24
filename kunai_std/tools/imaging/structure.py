"""Kunai 研究数据契约。检测只读，结构化按文件执行，保留输入顺序和原始值。"""
from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from typing import Iterable

from .registry import ToolRun, register

TABLES = {".csv", ".tsv", ".xlsx"}
IMAGES = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".svs", ".dcm", ".nii", ".nii.gz", ".nrrd"}
INPUTS = TABLES | IMAGES | {".json", ".jsonl", ".txt", ".md", ".markdown"}
DIRS = [{"key": "input_dir", "label": "输入目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True}]


def suffix(name: str) -> str:
    return ".nii.gz" if name.lower().endswith(".nii.gz") else Path(name).suffix.lower()


def decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("gb18030")


def delimiter(text, ext):
    try:
        return csv.Sniffer().sniff(text[:8192], delimiters=",\t;|").delimiter
    except csv.Error:
        header = next((line for line in text.splitlines() if line.strip()), "")
        candidates = [sep for sep in ",\t;|" if len(next(csv.reader([header], delimiter=sep))) > 1]
        if len(candidates) == 1:
            return candidates[0]
        return "\t" if ext == ".tsv" else ","


def read_rows(ext, raw, issues=None):
    if ext == ".xlsx":
        from openpyxl import load_workbook

        book = load_workbook(io.BytesIO(raw), read_only=True, data_only=False)
        try:
            if len(book.worksheets) != 1:
                raise ValueError("多工作表请先拆分，避免漏读")
            yield from book.worksheets[0].values
        finally:
            book.close()
        return
    text = decode(raw)
    sep = delimiter(text, ext)
    if issues is not None and (ext == ".tsv" or sep != ","):
        issues.append("统一为逗号分隔表")
    yield from csv.reader(io.StringIO(text, newline=""), delimiter=sep, strict=True)


def normalize(rows: Iterable) -> tuple[list, list, list]:
    def value(v):
        return "" if v is None else str(v)

    data = []
    width = 0
    empty = 0
    for row in rows:
        if len(row) > 4096 or len(data) >= 500000:
            raise ValueError("表格过大，请分批处理")
        row = list(map(value, row))
        if any(cell.strip() for cell in row):
            data.append(row)
            width = max(width, len(row))
        else:
            empty += 1
    if len(data) < 2:
        raise ValueError("没有表头或数据行")
    issues = []
    if empty:
        issues.append(f"移除 {empty} 个空行")
    if len({len(row) for row in data}) != 1:
        issues.append("行宽不一致，短行末尾补空值")
        for row in data:
            row.extend([""] * (width - len(row)))
    header = data.pop(0)
    if all(not v.strip() or re.fullmatch(r"[+-]?\d+(\.\d+)?", v.strip()) for v in header):
        data.insert(0, header)
        header = [""] * width
        issues.append("未识别到文字表头，保留首行")
    names, seen = [], set()
    for index, label in enumerate(header, 1):
        base = re.sub(r"\s+", " ", label.strip()) or f"field_{index}"
        name = base
        count = 1
        while name.casefold() in seen:
            count += 1
            name = f"{base}_{count}"
        seen.add(name.casefold())
        names.append(name)
    if names != header:
        issues.append("规范空白、缺失或重复的字段名")
    return names, data, issues


def image_record(name: str, raw: bytes) -> dict:
    import hashlib

    ext = suffix(name)
    row = {"image_id": hashlib.sha256(raw).hexdigest(), "format": ext.lstrip("."), "bytes": len(raw)}
    if ext == ".dcm":
        import pydicom

        ds = pydicom.dcmread(io.BytesIO(raw), stop_before_pixels=True)
        row.update(modality=str(ds.get("Modality", "")), width=ds.get("Columns", ""),
                   height=ds.get("Rows", ""), frames=ds.get("NumberOfFrames", 1),
                   spacing=str(ds.get("PixelSpacing", "")))
    elif ext in {".nii", ".nii.gz"}:
        import gzip
        import nibabel as nib

        stream = gzip.GzipFile(fileobj=io.BytesIO(raw)) if ext.endswith(".gz") else io.BytesIO(raw)
        header = nib.Nifti1Header.from_fileobj(stream)
        row.update(shape="×".join(map(str, header.get_data_shape())),
                   spacing="×".join(map(str, header.get_zooms())))
    elif ext == ".nrrd":
        lines = raw[:8192].decode("ascii", "ignore").splitlines()
        if not lines or not lines[0].startswith("NRRD"):
            raise ValueError("无效的 NRRD 文件")
        row["shape"] = next(line.split(":", 1)[1].strip() for line in lines if line.startswith("sizes:"))
    elif ext in {".tif", ".tiff", ".svs"}:
        import tifffile

        with tifffile.TiffFile(io.BytesIO(raw)) as image:
            page = image.pages[0]
            row.update(width=page.imagewidth, height=page.imagelength, pages=len(image.pages))
    else:
        from PIL import Image

        with Image.open(io.BytesIO(raw)) as image:
            row.update(width=image.width, height=image.height, mode=image.mode)
            image.verify()
    return row


def document_rows(text):
    rows = []
    for i, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if line:
            pair = re.fullmatch(r"([^:：]{1,50})[:：]\s*(.+)", line)
            rows.append([i, pair[1].strip() if pair else "", pair[2] if pair else line])
    if not rows:
        raise ValueError("未提取到有效正文")
    return ["line_number", "field", "content"], rows


def records(name, raw, text=None):
    ext = suffix(name)
    if ext in TABLES:
        format_issues = []
        names, rows, issues = normalize(read_rows(ext, raw, format_issues))
        return names, rows, issues + format_issues
    if ext in IMAGES:
        record = image_record(name, raw)
        return list(record), [list(record.values())], ["生成影像尺寸、格式和内容校验索引"]
    if ext in {".json", ".jsonl"}:
        body = decode(raw)
        docs = json.loads(body) if ext == ".json" else [json.loads(v) for v in body.splitlines() if v.strip()]
        if isinstance(docs, dict):
            docs = [docs]
        if not isinstance(docs, list) or not docs or not all(isinstance(d, dict) and d for d in docs):
            raise ValueError("需要 JSON 对象或对象列表")
        keys = list(dict.fromkeys(k for d in docs for k in d))
        if len(keys) * len(docs) > 3000000:
            raise ValueError("JSON 表格过大，请分批处理")
        def cell(v):
            return json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v
        names, rows, issues = normalize([keys, *[[cell(d.get(k)) for k in keys] for d in docs]])
        return names, rows, ["将 JSON 记录整理为字段表", *issues]
    names, rows = document_rows(text if text is not None else decode(raw))
    return names, rows, ["按原文行号提取字段与正文"]


def csv_bytes(header, rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(header)
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8-sig")


def _annotation(obj, raw):
    if not isinstance(obj, dict):
        return None
    if {"shapes", "imagePath", "imageWidth", "imageHeight"} <= obj.keys():
        result = coco([obj])
        return json.dumps(result, ensure_ascii=False, allow_nan=False).encode(), {
            "tool": "convert_labelme2coco", "standard": False, "schema": "COCO",
            "issues": ["矩形或多边形标注转 COCO"], "rows": len(result["annotations"])}
    if not {"images", "annotations", "categories"} <= obj.keys():
        return None

    def ids(key):
        rows = obj[key]
        if not isinstance(rows, list):
            raise ValueError("标注格式错误")
        keys = {row["id"] for row in rows if type(row["id"]) is int}
        if len(keys) != len(rows):
            raise ValueError("标注编号缺失或重复")
        return keys

    images, categories = ids("images"), ids("categories")
    ids("annotations")
    if not images or any(not row.get("file_name") for row in obj["images"]):
        raise ValueError("图像信息缺失")
    if any(not row.get("name") for row in obj["categories"]):
        raise ValueError("类别名称缺失")
    for row in obj["annotations"]:
        if row["image_id"] not in images or row["category_id"] not in categories:
            raise ValueError("标注引用的图像或类别不存在")
    return raw, {"tool": "structure_data", "standard": True, "schema": "COCO",
                 "issues": [], "rows": len(obj["annotations"])}


def structure(name, raw, text=None):
    if suffix(name) == ".json":
        annotation = _annotation(json.loads(decode(raw)), raw)
        if annotation:
            return annotation
    header, rows, issues = records(name, raw, text)
    return csv_bytes(header, rows), {"schema": "kunai.table.v1", "standard": not issues,
                                    "issues": issues, "rows": len(rows), "columns": len(header),
                                    "tool": "structure_data"}


@register("structure_data", "科研数据结构化", "generate",
          "整理表头和分隔符，提取文本与 JSON 记录，为影像生成可核验的元数据索引。", params=DIRS)
def structure_data(input_dir: str, output_dir: str, run=None):
    task = ToolRun("structure_data", run)
    root, dest = Path(input_dir), Path(output_dir)
    for src in sorted(root.rglob("*")):
        if not src.is_file() or suffix(src.name) not in INPUTS or src.is_relative_to(dest):
            continue
        try:
            payload, report = structure(src.name, src.read_bytes())
            ext = ".json" if report["schema"] == "COCO" else ".csv"
            output = dest / (str(src.relative_to(root)) + ext)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(payload)
            task.ok(src, output)
        except Exception as exc:
            task.fail(src, exc)
    return task.finish()


def coco(items):
    import math

    images, annotations, labels = [], [], {}
    for i, obj in enumerate(items, 1):
        w, h = int(obj["imageWidth"]), int(obj["imageHeight"])
        if min(w, h) <= 0:
            raise ValueError("图片尺寸无效")
        images.append({"id": i, "file_name": Path(obj["imagePath"].replace("\\", "/")).name,
                       "width": w, "height": h})
        for shape in obj["shapes"]:
            label = str(shape["label"]).strip()
            points = [(float(x), float(y)) for x, y in shape["points"]]
            kind = shape.get("shape_type") or "polygon"
            if kind == "rectangle":
                (x, y), (a, b) = points
                points = [(x, y), (a, y), (a, b), (x, b)]
            elif kind != "polygon":
                raise ValueError(f"仅支持多边形和矩形标注，当前类型 {kind}")
            if not label or len(points) < 3 or any(not (0 <= x <= w and 0 <= y <= h) for x, y in points):
                raise ValueError("缺少标注类别或坐标无效")
            xs, ys = zip(*points)
            area = abs(math.fsum(x * b - y * a for (x, y), (a, b)
                                 in zip(points, points[1:] + points[:1]))) / 2
            if not area:
                raise ValueError("标注面积为零")
            annotations.append({"id": len(annotations) + 1, "image_id": i,
                                "category_id": labels.setdefault(label, len(labels) + 1),
                                "bbox": [min(xs), min(ys), max(xs)-min(xs), max(ys)-min(ys)],
                                "segmentation": [[c for pair in points for c in pair]],
                                "area": area, "iscrowd": 0})
    return {"images": images, "annotations": annotations,
            "categories": [{"id": v, "name": k} for k, v in labels.items()]}


@register("convert_labelme2coco", "LabelMe 标注转 COCO", "convert",
          "合并矩形与多边形标注，生成分割轮廓、面积、边界框和类别索引。", params=DIRS)
def convert_labelme2coco(input_dir: str, output_dir: str, run=None):
    task = ToolRun("convert_labelme2coco", run)
    files = sorted(Path(input_dir).glob("*.json"))
    if not files:
        raise ValueError("请选择包含 LabelMe 标注的目录")
    result = coco(json.loads(p.read_text(encoding="utf-8-sig")) for p in files)
    dst = Path(output_dir) / "instances.json"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    task.ok(Path(input_dir), dst)
    task.res.add_metric("标注数", len(result["annotations"]))
    return task.finish()


@register("standardize", "影像强度标准化", "preprocess",
          "逐幅计算 Z 分数，输出浮点 NIfTI，保留方向、原点和体素间距。",
          params=DIRS, needs=("SimpleITK",))
def standardize(input_dir: str, output_dir: str, run=None):
    import SimpleITK as sitk

    task = ToolRun("standardize", run)
    for src in Path(input_dir).iterdir():
        if suffix(src.name) not in {".nii", ".nii.gz", ".nrrd"}:
            continue
        try:
            image = sitk.ReadImage(str(src), sitk.sitkFloat32)
            stat = sitk.StatisticsImageFilter()
            stat.Execute(image)
            if stat.GetSigma() <= 0:
                raise ValueError("常量图像无法标准化")
            dst = Path(output_dir) / (src.name + ".z.nii.gz")
            dst.parent.mkdir(parents=True, exist_ok=True)
            sitk.WriteImage(sitk.Normalize(image), str(dst))
            task.ok(src, dst)
        except Exception as exc:
            task.fail(src, exc)
    return task.finish()
