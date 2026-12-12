"""格式转化（9 个）：DICOM / NIfTI / JPG / NPY 之间的互转。

统一约定
--------
* **保持目录结构**：输入 ``caseA/series1/*.dcm`` → 输出 ``out/caseA/series1.nii.gz``；
* **排序用自然序**：``2.jpg`` 必须排在 ``10.jpg`` 前面，否则重建的体数据层序错乱；
* **DICOM 像素要窗化**：直接读原始像素会得到几乎全黑的 JPG，必须按窗宽窗位或百分位拉伸；
* **不猜序列**：一个目录有多套序列时按 SeriesInstanceUID 分开输出，不合并。
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

from .registry import (IMAGE_EXT, ToolRun, iter_files, mirror_path, register,
                       require, stem_of)

DICOM_SUFFIX = {".dcm", ".dicom", ".ima"}
RASTER_SUFFIX = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}
NII_SUFFIX = {".nii", ".nii.gz", ".nrrd", ".mha", ".mhd"}


# ---------------------------------------------------------------------------
# 公共
# ---------------------------------------------------------------------------
def _natural_key(p: Path) -> list:
    """自然排序：数字段按数值比较（2 < 10），其余按字符串。"""
    return [int(t) if t.isdigit() else t.lower()
            for t in re.split(r"(\d+)", p.name)]


def _is_dicom_file(p: Path) -> bool:
    if p.suffix.lower() in DICOM_SUFFIX:
        return True
    try:                                  # 无扩展名的 DICOM 靠魔数判断
        with open(p, "rb") as f:
            f.seek(128)
            return f.read(4) == b"DICM"
    except OSError:
        return False


def _window_to_uint8(arr: np.ndarray, center: float | None = None,
                     width: float | None = None) -> np.ndarray:
    """把 CT/MR 原始像素映射到 0–255。

    有窗宽窗位就按窗口线性映射；没有就用 1%–99% 百分位拉伸 —— 直接 min-max
    会被个别极值点拉平，出来的 JPG 几乎全黑（实测过）。
    """
    a = arr.astype(np.float32)
    if center is not None and width not in (None, 0):
        lo, hi = float(center) - float(width) / 2, float(center) + float(width) / 2
    else:
        lo, hi = np.percentile(a, 1), np.percentile(a, 99)
    if not np.isfinite([lo, hi]).all() or hi <= lo:
        lo, hi = float(a.min()), float(a.max())
    if hi <= lo:
        return np.zeros_like(a, dtype=np.uint8)
    return (np.clip((a - lo) / (hi - lo), 0, 1) * 255).astype(np.uint8)


def _dicom_to_array(ds) -> tuple[np.ndarray, float | None, float | None]:
    """从一个 DICOM 数据集取像素与窗宽窗位（兼容 pydicom 3 的 pixel_array）。"""
    arr = ds.pixel_array.astype(np.float32)
    slope = float(getattr(ds, "RescaleSlope", 1) or 1)
    inter = float(getattr(ds, "RescaleIntercept", 0) or 0)
    arr = arr * slope + inter
    center = getattr(ds, "WindowCenter", None)
    width = getattr(ds, "WindowWidth", None)
    if isinstance(center, (list, tuple)):
        center = center[0]
    if isinstance(width, (list, tuple)):
        width = width[0]
    return arr, (float(center) if center is not None else None), \
                (float(width) if width is not None else None)


def _read_dicom_series(folder: Path):
    """读一个目录的 DICOM 序列；返回 (volume[z,y,x], spacing) 或 None。"""
    sitk = require("SimpleITK", "convert2nii")
    reader = sitk.ImageSeriesReader()
    names = reader.GetGDCMSeriesFileNames(str(folder))
    if not names:
        return None
    reader.SetFileNames(names)
    img = reader.Execute()
    vol = sitk.GetArrayFromImage(img)          # z, y, x
    return vol, img.GetSpacing(), img.GetOrigin(), img.GetDirection()


def _save_volume(vol: np.ndarray, dst: Path, spacing=(1.0, 1.0, 1.0),
                 origin=(0.0, 0.0, 0.0), direction=None) -> None:
    sitk = require("SimpleITK", "convert2nii")
    img = sitk.GetImageFromArray(vol)
    img.SetSpacing(tuple(float(s) for s in spacing))
    img.SetOrigin(tuple(float(o) for o in origin))
    if direction:
        img.SetDirection(tuple(float(d) for d in direction))
    dst.parent.mkdir(parents=True, exist_ok=True)
    sitk.WriteImage(img, str(dst), True)


# ---------------------------------------------------------------------------
# 1. 图像 / DICOM → JPG
# ---------------------------------------------------------------------------
@register(
    "convert2jpg", "图像/DICOM 转 JPG", "convert",
    "递归扫描输入目录，把可识别的图像（含 DICOM）转为 JPG，并保持原有目录结构输出。",
    params=[
        {"key": "input_dir", "label": "输入目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "quality", "label": "JPG 质量", "type": "int", "default": 92,
         "min": 50, "max": 100},
        {"key": "max_side", "label": "最长边限制(0=不限)", "type": "int", "default": 0},
        {"key": "recursive", "label": "递归子目录", "type": "bool", "default": True},
    ],
    needs=("pydicom", "cv2"),
)
def convert2jpg(input_dir: str, output_dir: str, quality: int = 92, max_side: int = 0,
                recursive: bool = True, run=None):
    """DICOM 或位图 → JPG。DICOM 走窗宽窗位，位图原样转码。"""
    pydicom = require("pydicom", "convert2jpg")
    cv2 = require("cv2", "convert2jpg")
    src_root, out_root = Path(input_dir), Path(output_dir)
    t = ToolRun("图像转 JPG", run, tool="convert2jpg")
    files = iter_files(src_root, IMAGE_EXT, recursive)

    def _write(arr: np.ndarray, dst: Path) -> None:
        u8 = _window_to_uint8(arr) if arr.dtype != np.uint8 else arr
        if max_side and max(u8.shape[:2]) > max_side:
            sc = max_side / max(u8.shape[:2])
            u8 = cv2.resize(u8, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA)
        dst.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(dst), u8, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
        t.ok(src_root, dst)

    for p in files:
        try:
            dst = mirror_path(p, src_root, out_root).with_suffix(".jpg")
            if dst.exists():
                t.skip(p, "同名输出已存在")
                continue
            if p.suffix.lower() in DICOM_SUFFIX or (
                    p.suffix.lower() not in RASTER_SUFFIX and _is_dicom_file(p)):
                ds = pydicom.dcmread(str(p), force=True)
                # RTSTRUCT / RTPLAN / SR 也在同一个目录里，它们没有像素；
                # 当成失败会让「6 张切片成功 + 1 个结构文件」变成一条红色错误，
                # 口径上应该算跳过。
                if not hasattr(ds, "PixelData"):
                    t.skip(p, f"非图像 DICOM（{getattr(ds, 'Modality', '?')}）没有像素，跳过")
                    continue
                arr, c, w = _dicom_to_array(ds)
                _write(_window_to_uint8(arr, c, w), dst)
            else:
                img = cv2.imread(str(p), cv2.IMREAD_UNCHANGED)
                if img is None:
                    t.skip(p, "不是可读图像")
                    continue
                if img.ndim == 3 and img.shape[2] == 4:
                    img = cv2.cvtColor(img, cv2.COLOR_BGRA2GRAY)
                _write(img, dst)
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)
    return t.finish(note=f"递归={recursive}；DICOM 按窗宽窗位映射到 8 位。")


# ---------------------------------------------------------------------------
# 2. DICOM / 其他体数据 → NII.GZ
# ---------------------------------------------------------------------------
@register(
    "convert2nii", "DICOM/图像 转 NII.GZ", "convert",
    "递归扫描输入目录，将 DICOM/nrrd/mhd 等体数据转为 nii.gz，并尽量保持目录结构。",
    params=[
        {"key": "input_dir", "label": "输入目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "recursive", "label": "递归子目录", "type": "bool", "default": True},
    ],
    needs=("SimpleITK",),
)
def convert2nii(input_dir: str, output_dir: str, recursive: bool = True, run=None):
    src_root, out_root = Path(input_dir), Path(output_dir)
    t = ToolRun("体数据转 NII.GZ", run, tool="convert2nii")
    files = iter_files(src_root, IMAGE_EXT, recursive)
    dicom_dirs: set[Path] = set()

    for p in files:
        # 必须用全名判断：Path.suffix 对 0.nii.gz 只返回 ".gz"，会把体数据判成位图
        low = p.name.lower()
        if any(low.endswith(s_) for s_ in NII_SUFFIX):   # 已是体数据：直接转格式
            try:
                dst = mirror_path(p, src_root, out_root)
                dst = dst.with_name(stem_of(p) + ".nii.gz")
                if dst.exists():
                    t.skip(p, "同名输出已存在")
                    continue
                vol = require("nibabel", "convert2nii").load(str(p))
                data = np.asanyarray(vol.dataobj)
                zooms = vol.header.get_zooms()[:3] if vol.ndim >= 3 else (1, 1, 1)
                _save_volume(data, dst, spacing=zooms if len(zooms) == 3 else (1, 1, 1))
                t.ok(src_root, dst)
            except Exception as exc:  # noqa: BLE001
                t.fail(p, exc)
        elif any(low.endswith(s_) for s_ in DICOM_SUFFIX) or _is_dicom_file(p):
            dicom_dirs.add(p.parent)
        else:
            t.skip(p, "不是体数据格式（位图请用 convert_jpg2nii）")

    # 每个含 DICOM 的目录当作一套序列
    for folder in sorted(dicom_dirs):
        try:
            got = _read_dicom_series(folder)
            if got is None:
                t.skip(folder, "目录内没有可识别序列")
                continue
            vol, spacing, origin, direction = got
            # folder == src_root 时 mirror_path 返回的就是 out_root 本身，
            # 再 with_name 会把用户选的输出目录改名，产物落到输出目录外面。
            rel = folder.relative_to(src_root) if folder != src_root else Path("")
            dst = out_root / rel / f"{folder.name}.nii.gz"
            if dst.exists():
                t.skip(folder, "同名输出已存在")
                continue
            _save_volume(vol, dst, spacing, origin, direction)
            t.ok(folder, dst)
        except Exception as exc:  # noqa: BLE001
            t.fail(folder, exc)
    return t.finish(note="DICOM 目录按序列读写，间距/原点/方向原样保留。")


# ---------------------------------------------------------------------------
# 3. 多通道 / 4D → 逐通道 NII.GZ
# ---------------------------------------------------------------------------
@register(
    "convert_each_channel_nii", "多通道数据转 NII.GZ", "convert",
    "递归扫描输入目录，将 DICOM 或其它可读图像转为 nii.gz；若为多通道/4D 数据，"
    "则按通道逐份保存，并尽量保持目录结构。",
    params=[
        {"key": "input_dir", "label": "输入目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
    ],
    needs=("SimpleITK",),
)
def convert_each_channel_nii(input_dir: str, output_dir: str, run=None):
    sitk = require("SimpleITK", "convert_each_channel_nii")
    src_root, out_root = Path(input_dir), Path(output_dir)
    t = ToolRun("逐通道转 NII.GZ", run, tool="convert_each_channel_nii")

    for p in iter_files(src_root, NII_SUFFIX | DICOM_SUFFIX):
        try:
            if any(p.name.lower().endswith(s_) for s_ in DICOM_SUFFIX):
                got = _read_dicom_series(p.parent)
                if got is None:
                    t.skip(p, "无序列")
                    continue
                vol = got[0]
                base = mirror_path(p.parent, src_root, out_root).with_name(
                    p.parent.name + ".nii.gz")
                _save_volume(vol, base, got[1], got[2], got[3])
                t.ok(p, base)
                continue

            img = sitk.ReadImage(str(p))
            arr = sitk.GetArrayFromImage(img)
            base = mirror_path(p, src_root, out_root).with_name(stem_of(p) + ".nii.gz")
            if arr.ndim == 4:
                for c in range(arr.shape[0]):
                    dst = base.with_name(f"{stem_of(p)}_ch{c}.nii.gz")
                    _save_volume(arr[c], dst, img.GetSpacing(), img.GetOrigin(),
                                 img.GetDirection())
                    t.ok(p, dst)
            elif arr.ndim == 3 and img.GetNumberOfComponentsPerPixel() > 1:
                for c in range(img.GetNumberOfComponentsPerPixel()):
                    dst = base.with_name(f"{stem_of(p)}_ch{c}.nii.gz")
                    _save_volume(arr[..., c], dst, img.GetSpacing())
                    t.ok(p, dst)
            else:
                _save_volume(arr, base, img.GetSpacing(), img.GetOrigin(),
                             img.GetDirection())
                t.ok(p, base)
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)
    return t.finish(note="4D 按第 1 维拆通道；vector 图像按 comp 拆通道。")


# ---------------------------------------------------------------------------
# 4. JPG/PNG/BMP 序列 → NII.GZ
# ---------------------------------------------------------------------------
@register(
    "convert_jpg2nii", "JPG/PNG/BMP 转 NII.GZ", "convert",
    "递归扫描输入目录，把子目录中的图片序列按自然序打包为 nii.gz；可选只转单张，不保留散图。",
    params=[
        {"key": "input_dir", "label": "输入目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "spacing", "label": "层间距(mm)", "type": "float", "default": 1.0,
         "help": "切片间距；不知实际值就填 1.0，并在方法学里注明"},
        {"key": "grayscale", "label": "按灰度读入", "type": "bool", "default": True},
    ],
    needs=("SimpleITK", "cv2"),
)
def convert_jpg2nii(input_dir: str, output_dir: str, spacing: float = 1.0,
                    grayscale: bool = True, run=None):
    cv2 = require("cv2", "convert_jpg2nii")
    src_root, out_root = Path(input_dir), Path(output_dir)
    t = ToolRun("图片序列转 NII.GZ", run, tool="convert_jpg2nii")

    # 按「父目录」分组：一个目录 = 一个体数据
    groups: dict[Path, list[Path]] = {}
    for p in iter_files(src_root, RASTER_SUFFIX):
        groups.setdefault(p.parent, []).append(p)

    for folder, files in sorted(groups.items()):
        try:
            files = sorted(files, key=_natural_key)
            flag = cv2.IMREAD_GRAYSCALE if grayscale else cv2.IMREAD_UNCHANGED
            slices = []
            for f in files:
                im = cv2.imread(str(f), flag)
                if im is None:
                    t.skip(f, "读图失败")
                    continue
                slices.append(im)
            if len(slices) < 2:
                t.skip(folder, f"仅 {len(slices)} 张，无法构成体数据")
                continue
            shapes = {s.shape for s in slices}
            if len(shapes) > 1:                  # 尺寸不一致无法堆叠
                t.skip(folder, f"切片尺寸不一致：{sorted(shapes)[:3]}")
                continue
            vol = np.stack(slices, axis=0)
            # folder == src_root 时 mirror_path 返回 out_root，with_name 会把输出目录改名
            if folder == src_root:
                dst = out_root / "volume.nii.gz"
            else:
                dst = out_root / folder.relative_to(src_root) / (folder.name + ".nii.gz")
            dst.parent.mkdir(parents=True, exist_ok=True)
            _save_volume(vol, dst, spacing=(float(spacing), 1.0, 1.0))
            t.ok(folder, dst)
        except Exception as exc:  # noqa: BLE001
            t.fail(folder, exc)
    return t.finish(note="同一子目录的图片视为一个体数据，按自然序堆叠。")


# ---------------------------------------------------------------------------
# 5. JPG 序列 → 多通道 NPY
# ---------------------------------------------------------------------------
@register(
    "convert_jpg2npy", "JPG 序列转多通道 NPY", "convert",
    "选择多个图像目录，按同名文件堆叠后，将样本灰度统一到统一尺寸并按通道堆叠保存为 .npy，"
    "适合 2.5D 输入数据准备。",
    params=[
        {"key": "input_dir", "label": "输入目录（其下每个子目录=一个通道）", "type": "dir",
         "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "size", "label": "统一边长", "type": "int", "default": 224},
        {"key": "max_samples", "label": "最多样本数(0=全部)", "type": "int", "default": 0},
    ],
    needs=("cv2",),
)
def convert_jpg2npy(input_dir: str, output_dir: str, size: int = 224,
                    max_samples: int = 0, run=None):
    cv2 = require("cv2", "convert_jpg2npy")
    src_root, out_root = Path(input_dir), Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    t = ToolRun("图片转多通道 NPY", run, tool="convert_jpg2npy")

    # 每个子目录是一个通道；通道内文件按名字对齐
    channels = [d for d in sorted(src_root.iterdir()) if d.is_dir()]
    if not channels:
        t.skip(src_root, "输入目录下没有通道子目录")
        return t.finish()

    per_ch: list[dict[str, Path]] = []
    for d in channels:
        mapping = {p.name: p for p in iter_files(d, RASTER_SUFFIX)}
        per_ch.append(mapping)
    common = set(per_ch[0])
    for m in per_ch[1:]:
        common &= set(m)
    names = sorted(common, key=lambda n: _natural_key(Path(n)))
    if max_samples:
        names = names[: int(max_samples)]
    if not names:
        t.skip(src_root, "各通道之间没有同名文件，无法对齐")
        return t.finish()

    stack, used = [], []
    for n in names:
        planes = []
        ok = True
        for m in per_ch:
            im = cv2.imread(str(m[n]), cv2.IMREAD_GRAYSCALE)
            if im is None:
                ok = False
                break
            planes.append(cv2.resize(im, (size, size), interpolation=cv2.INTER_AREA))
        if not ok:
            t.skip(Path(n), "某通道读图失败")
            continue
        stack.append(np.stack(planes, axis=0))     # C, H, W
        used.append(n)

    if not stack:
        return t.finish(note="没有样本可打包")
    arr = np.stack(stack, axis=0).astype(np.uint8)  # N, C, H, W
    dst = out_root / f"dataset_{size}_{arr.shape[1]}ch.npy"
    np.save(dst, arr)
    t.ok(src_root, dst)
    (out_root / "sample_names.csv").write_text(
        "sample,source_file\n" + "\n".join(
            f"{i},{n}" for i, n in enumerate(used)), encoding="utf-8")
    return t.finish(note=f"输出形状 N×C×H×W = {arr.shape}；通道数 {len(channels)}。")


# ---------------------------------------------------------------------------
# 6. NII → JPG/PNG 切片
# ---------------------------------------------------------------------------
@register(
    "convert_nii2jpg", "NII 转 JPG 图集", "convert",
    "将 3D NII.GZ 按切片导出为 2D 图片，可选轴、层间隔与窗宽窗位。",
    params=[
        {"key": "input_dir", "label": "输入目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "axis", "label": "切片轴", "type": "select", "default": "z",
         "choices": ["z", "y", "x"]},
        {"key": "step", "label": "层间隔", "type": "int", "default": 1},
        {"key": "window_center", "label": "窗位(可空)", "type": "float", "default": None},
        {"key": "window_width", "label": "窗宽(可空)", "type": "float", "default": None},
    ],
    needs=("SimpleITK", "cv2"),
)
def convert_nii2jpg(input_dir: str, output_dir: str, axis: str = "z", step: int = 1,
                    window_center: float | None = None, window_width: float | None = None,
                    run=None):
    cv2 = require("cv2", "convert_nii2jpg")
    sitk = require("SimpleITK", "convert_nii2jpg")
    src_root, out_root = Path(input_dir), Path(output_dir)
    t = ToolRun("NII 转图片", run, tool="convert_nii2jpg")
    ax = {"z": 0, "y": 1, "x": 2}[axis]

    for p in iter_files(src_root, NII_SUFFIX):
        try:
            arr = sitk.GetArrayFromImage(sitk.ReadImage(str(p)))
            if arr.ndim == 4:
                arr = arr[0]
            if arr.ndim != 3:
                t.skip(p, f"不是 3D（ndim={arr.ndim}）")
                continue
            base = mirror_path(p, src_root, out_root).with_name(stem_of(p))
            base.mkdir(parents=True, exist_ok=True)
            for i in range(0, arr.shape[ax], max(1, int(step))):
                sl = np.take(arr, i, axis=ax)
                u8 = _window_to_uint8(sl, window_center, window_width)
                cv2.imwrite(str(base / f"slice_{i:04d}.png"), u8)
                t.ok(p, base / f"slice_{i:04d}.png")
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)
    return t.finish(note="每层一个 PNG；无窗宽窗位时用 1%–99% 百分位拉伸。")


# ---------------------------------------------------------------------------
# 7. 多目录 NII 合并多通道
# ---------------------------------------------------------------------------
@register(
    "convert_nii_multichannel", "多目录 NII 合并为多通道", "convert",
    "选择多个 nii.gz 目录，按样本名取交集，对每个样本按固定三维尺寸重采样，"
    "并沿通道堆叠保存为多通道 NII。",
    params=[
        {"key": "input_dir", "label": "输入目录（其下每个子目录=一个模态）", "type": "dir",
         "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "size", "label": "统一边长(体素)", "type": "int", "default": 128},
        {"key": "interpolator", "label": "插值", "type": "select", "default": "linear",
         "choices": ["linear", "nearest", "bspline"]},
    ],
    needs=("SimpleITK",),
)
def convert_nii_multichannel(input_dir: str, output_dir: str, size: int = 128,
                             interpolator: str = "linear", run=None):
    sitk = require("SimpleITK", "convert_nii_multichannel")
    src_root, out_root = Path(input_dir), Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    t = ToolRun("多模态合并", run, tool="convert_nii_multichannel")
    interp = {"linear": sitk.sitkLinear, "nearest": sitk.sitkNearestNeighbor,
              "bspline": sitk.sitkBSpline}[interpolator]

    modals = [d for d in sorted(src_root.iterdir()) if d.is_dir()]
    if len(modals) < 2:
        t.skip(src_root, "至少需要两个模态子目录")
        return t.finish()

    per_modal: list[dict[str, Path]] = []
    for d in modals:
        per_modal.append({stem_of(p): p for p in iter_files(d, NII_SUFFIX)})
    common = set(per_modal[0])
    for m in per_modal[1:]:
        common &= set(m)
    if not common:
        t.skip(src_root, "各模态之间没有同名样本")
        return t.finish()

    target = (int(size), int(size), int(size))
    for name in sorted(common):
        try:
            planes = []
            for m in per_modal:
                img = sitk.ReadImage(str(m[name]))
                rs = sitk.ResampleImageFilter()
                rs.SetSize(target)
                rs.SetOutputSpacing(tuple(
                    (img.GetSize()[i] * img.GetSpacing()[i]) / target[i] for i in range(3)))
                rs.SetOutputOrigin(img.GetOrigin())
                rs.SetOutputDirection(img.GetDirection())
                rs.SetInterpolator(interp)
                plane = sitk.GetArrayFromImage(rs.Execute(img)).astype(np.float32)
                lo, hi = np.percentile(plane, [1, 99])
                planes.append(np.clip((plane - lo) / max(hi - lo, 1e-6), 0, 1))
            vol = np.stack(planes, axis=-1)          # z, y, x, C
            dst = out_root / f"{name}_mc.nii.gz"
            img = sitk.GetImageFromArray(vol, isVector=True)
            img.SetSpacing(tuple((1.0,) * 3))
            sitk.WriteImage(img, str(dst), True)
            t.ok(src_root, dst)
        except Exception as exc:  # noqa: BLE001
            t.fail(src_root / name, exc)
    return t.finish(note=f"模态数 {len(modals)}；每个模态先 1%–99% 归一化再堆叠。")


# ---------------------------------------------------------------------------
# 8. RTSTRUCT → NII.GZ
# ---------------------------------------------------------------------------
@register(
    "convert_rtstruct2nii", "RTSTRUCT 转 NII.GZ", "convert",
    "递归扫描 RTSTRUCT 的 DICOM 文件，调用 dcmrtstruct2nii 转为 nii.gz mask，"
    "同时保留原始目录结构输出。",
    params=[
        {"key": "input_dir", "label": "RTSTRUCT 目录", "type": "dir", "required": True},
        {"key": "dicom_dir", "label": "对应 CT/MR 目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "structures", "label": "只导出的结构(逗号分隔，空=全部)", "type": "text",
         "default": ""},
    ],
    needs=("dcmrtstruct2nii", "pydicom"),
    note="需要 dcmrtstruct2nii；结构名以 RTSTRUCT 内的 ROIName 为准。",
)
def convert_rtstruct2nii(input_dir: str, dicom_dir: str, output_dir: str,
                         structures: str = "", run=None):
    rt = require("dcmrtstruct2nii", "convert_rtstruct2nii")
    pydicom = require("pydicom", "convert_rtstruct2nii")
    # dcmrtstruct2nii 5.x 仍在调 pydicom.read_file，而 pydicom 3 把它删了。
    # 不装旧版 pydicom（3.x 的 save_as(enforce_file_format=) 平台其它地方要用），
    # 只在这里补一个同名别名，等价于 dcmread。
    if not hasattr(pydicom, "read_file"):
        pydicom.read_file = pydicom.dcmread
    src_root, out_root = Path(input_dir), Path(output_dir)
    t = ToolRun("RTSTRUCT 转 NII", run, tool="convert_rtstruct2nii")
    names = [s.strip() for s in str(structures).replace("，", ",").split(",") if s.strip()]

    for p in iter_files(src_root, {".dcm", ".dicom"}):
        try:
            ds = pydicom.dcmread(str(p), force=True)
            if getattr(ds, "Modality", "") != "RTSTRUCT":
                t.skip(p, "不是 RTSTRUCT")
                continue
            rel = p.relative_to(src_root).parent
            dst_dir = out_root / rel
            dst_dir.mkdir(parents=True, exist_ok=True)
            # v5 把入口改名成 dcmrtstruct2nii(rtstruct_file, dicom_file, ...)，
            # 旧版是 convert(rtstruct_input_path=..., dicom_input_path=...)；
            # 两个都认，避免升级一个包就把工具变成「一直失败」。
            if hasattr(rt, "dcmrtstruct2nii"):
                got = rt.dcmrtstruct2nii(
                    rtstruct_file=str(p), dicom_file=str(dicom_dir),
                    output_path=str(dst_dir), structures=names or None, gzip=True)
                for f in (got or []):
                    t.ok(p, Path(f))
            else:
                kwargs = {"rtstruct_input_path": str(p), "dicom_input_path": str(dicom_dir),
                          "output_path": str(dst_dir)}
                if names:
                    kwargs["structures"] = names
                rt.convert(**kwargs)
            for f in dst_dir.glob("*"):
                t.ok(p, f)
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)
    return t.finish(note="输出含 mask 与对应的 CT 图像各一份（dcmrtstruct2nii 的默认行为）。")


# ---------------------------------------------------------------------------
# 9. DICOM 序列 → NII.GZ（每序列一个）
# ---------------------------------------------------------------------------
@register(
    "convert_series2nii", "DICOM 序列转 NII.GZ", "convert",
    "递归扫描输入目录中的 DICOM 序列并逐一转为 nii.gz，同时保留原始目录结构输出。",
    params=[
        {"key": "input_dir", "label": "输入目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "merge_single", "label": "单序列目录直接输出同名文件", "type": "bool",
         "default": True},
    ],
    needs=("SimpleITK", "pydicom"),
)
def convert_series2nii(input_dir: str, output_dir: str, merge_single: bool = True,
                       run=None):
    sitk = require("SimpleITK", "convert_series2nii")
    src_root, out_root = Path(input_dir), Path(output_dir)
    t = ToolRun("DICOM 序列转 NII", run, tool="convert_series2nii")

    folders: dict[Path, int] = {}
    for p in iter_files(src_root, IMAGE_EXT):
        if p.suffix.lower() in DICOM_SUFFIX or _is_dicom_file(p):
            folders[p.parent] = folders.get(p.parent, 0) + 1

    reader = sitk.ImageSeriesReader()
    for folder, n in sorted(folders.items()):
        try:
            ids = reader.GetGDCMSeriesIDs(str(folder)) or [""]
            for sid in ids:
                names = reader.GetGDCMSeriesFileNames(str(folder), sid)
                if not names:
                    t.skip(folder, "序列为空")
                    continue
                reader.SetFileNames(names)
                img = reader.Execute()
                rel = folder.relative_to(src_root) if folder != src_root else Path("")
                suffix = "" if len(ids) == 1 and merge_single else f"_{sid[:8]}"
                name = (folder.name if folder != src_root else "series") + suffix
                dst = out_root / rel / f"{name}.nii.gz"
                dst.parent.mkdir(parents=True, exist_ok=True)
                if dst.exists():
                    t.skip(folder, "同名输出已存在")
                    continue
                sitk.WriteImage(img, str(dst), True)
                t.ok(folder, dst)
                t.res.add_metric(f"层数_{name[:18]}", int(img.GetSize()[2]))
        except Exception as exc:  # noqa: BLE001
            t.fail(folder, exc)
    if folders:
        t.res.add_table("输入目录", pd.DataFrame(
            [{"目录": str(k), "DICOM 文件数": v} for k, v in sorted(folders.items())]))
    return t.finish(note=f"共 {len(folders)} 个含 DICOM 的目录；多序列按 SeriesUID 分开输出。")
