"""影像数据处理（3 个）：N4 偏置场校正、重采样、尺寸对齐。

三个工具都在做「让不同来源的影像可比」这件事：
* **N4**：消除 MRI 表面线圈造成的低频强度不均，否则同一组织在不同位置灰度不同，
  影像组学特征会被场强梯度污染；
* **resample**：把物理间距统一（如各向同性 1mm），否则同样的 3×3 卷积核在不同
  层厚上对应的物理尺度不同；
* **resize**：把 mask 对到参考图像网格，尺寸不一致时可选同步 spacing —— 直接
  拉伸 mask 会让边界与解剖错位，这是分割评测里最常见的隐形错误。

共同约定：输出保持输入目录结构，mask 一律用最近邻插值（否则会出现 0.37 这种
不存在的标签值）。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .registry import ToolRun, iter_files, mirror_path, register, require, stem_of

NII_SUFFIX = {".nii", ".nii.gz", ".nrrd", ".mha", ".mhd"}


def _spacing_tuple(v) -> tuple[float, float, float]:
    if isinstance(v, (list, tuple)) and len(v) == 3:
        return tuple(float(x) for x in v)
    if isinstance(v, str):
        parts = [s.strip() for s in v.replace("，", ",").split(",") if s.strip()]
        if len(parts) == 3:
            return tuple(float(x) for x in parts)
    raise ValueError("spacing 需为 3 个数，例如 1,1,1")


def _write(img, dst: Path) -> None:
    sitk = require("SimpleITK", "写入 NIfTI")
    dst.parent.mkdir(parents=True, exist_ok=True)
    sitk.WriteImage(img, str(dst), True)


def _pick_out_name(p: Path, root: Path, out_root: Path) -> Path:
    return mirror_path(p, root, out_root).with_name(stem_of(p) + ".nii.gz")


# ---------------------------------------------------------------------------
# 1. N4 偏置场校正
# ---------------------------------------------------------------------------
@register(
    "nn_bias_field_correction", "N4 偏置场校正", "preprocess",
    "递归扫描输入目录中的 3D 图像数据，对每个 nii 文件执行 N4 Bias Field Correction，"
    "并保持目录结构输出到新目录。",
    params=[
        {"key": "input_dir", "label": "输入目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "shrink", "label": "降采样倍数", "type": "int", "default": 4,
         "help": "越大越快、越粗；常规 2–4"},
        {"key": "iterations", "label": "各级迭代次数", "type": "text", "default": "50,50,50,50"},
        {"key": "mask_mode", "label": "掩膜", "type": "select", "default": "otsu",
         "choices": ["otsu", "nonzero", "none"]},
    ],
    needs=("SimpleITK",),
    note="仅对 MRI 有意义；CT 的 HU 已是定量值，做 N4 反而会改变密度语义。",
)
def nn_bias_field_correction(input_dir: str, output_dir: str, shrink: int = 4,
                             iterations: str = "50,50,50,50", mask_mode: str = "otsu",
                             run=None):
    sitk = require("SimpleITK", "N4 校正")
    src_root, out_root = Path(input_dir), Path(output_dir)
    t = ToolRun("N4 偏置场校正", run, tool="nn_bias_field_correction")
    iters = [int(s) for s in str(iterations).replace("，", ",").split(",") if s.strip()]
    if not iters:
        iters = [50, 50, 50, 50]

    for p in iter_files(src_root, NII_SUFFIX):
        try:
            img = sitk.ReadImage(str(p), sitk.sitkFloat32)
            if img.GetDimension() != 3:
                t.skip(p, f"仅支持 3D（当前 {img.GetDimension()}D）")
                continue
            arr = sitk.GetArrayFromImage(img)
            if arr.size == 0 or float(arr.std()) < 1e-8:
                t.skip(p, "图像为常数（全黑/全白），无需校正")
                continue

            mask = None
            if mask_mode == "otsu":
                mask = sitk.OtsuThreshold(img, 0, 1, 200)
            elif mask_mode == "nonzero":
                mask = sitk.Cast(img > 0, sitk.sitkUInt8)
            filt = sitk.N4BiasFieldCorrectionImageFilter()
            filt.SetMaximumNumberOfIterations(iters)
            filt.SetNumberOfControlPoints([4, 4, 4])
            small = img
            if shrink > 1:
                small = sitk.Shrink(img, [int(shrink)] * 3)
            if mask is not None:
                m_small = mask
                if shrink > 1:
                    m_small = sitk.Shrink(mask, [int(shrink)] * 3)
                filt.Execute(small, m_small)
            else:
                filt.Execute(small)
            # 把估计出的对数偏置场插值回原分辨率再相减
            log_bias = filt.GetLogBiasFieldAsImage(img)
            corrected = sitk.Exp(sitk.Cast(log_bias, sitk.sitkFloat32))
            out = img / corrected
            out.CopyInformation(img)
            dst = _pick_out_name(p, src_root, out_root)
            if dst.exists():
                t.skip(p, "同名输出已存在")
                continue
            _write(out, dst)
            t.ok(p, dst)
            t.res.add_metric(f"std_{stem_of(p)[:14]}", round(float(sitk.GetArrayFromImage(out).std()), 3))
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)
    return t.finish(note=f"shrink={shrink}，迭代 {iters}，掩膜 {mask_mode}。")


# ---------------------------------------------------------------------------
# 2. 重采样
# ---------------------------------------------------------------------------
@register(
    "resample", "图像重采样", "preprocess",
    "递归扫描输入目录中的 nii 图像，按目标间距（或指定尺寸）重采样，并保持目录结构输出。",
    params=[
        {"key": "input_dir", "label": "输入目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "spacing", "label": "目标间距(mm)，如 1,1,1", "type": "text",
         "default": "1,1,1"},
        {"key": "size", "label": "目标尺寸(可空，如 128,128,128)", "type": "text",
         "default": ""},
        {"key": "interpolator", "label": "插值", "type": "select", "default": "linear",
         "choices": ["linear", "nearest", "bspline"]},
        {"key": "is_mask", "label": "输入是掩膜(自动最近邻)", "type": "bool",
         "default": False},
    ],
    needs=("SimpleITK",),
)
def resample(input_dir: str, output_dir: str, spacing: str = "1,1,1", size: str = "",
             interpolator: str = "linear", is_mask: bool = False, run=None):
    sitk = require("SimpleITK", "重采样")
    src_root, out_root = Path(input_dir), Path(output_dir)
    t = ToolRun("图像重采样", run, tool="resample")

    target_spacing = _spacing_tuple(spacing) if spacing else None
    target_size = None
    if str(size).strip():
        parts = [s.strip() for s in str(size).replace("，", ",").split(",") if s.strip()]
        if len(parts) != 3:
            raise ValueError("size 需为 3 个整数，例如 128,128,128")
        target_size = tuple(int(float(x)) for x in parts)

    # 掩膜必须最近邻，否则出现非整数的伪标签
    interp_name = "nearest" if is_mask else interpolator
    interp = {"linear": sitk.sitkLinear, "nearest": sitk.sitkNearestNeighbor,
              "bspline": sitk.sitkBSpline}[interp_name]

    for p in iter_files(src_root, NII_SUFFIX):
        try:
            img = sitk.ReadImage(str(p))
            if img.GetDimension() != 3:
                t.skip(p, f"仅支持 3D（当前 {img.GetDimension()}D）")
                continue
            dst = _pick_out_name(p, src_root, out_root)
            if dst.exists():
                t.skip(p, "同名输出已存在")
                continue
            # 用 ResampleImageFilter 显式设置：sitk.Resample 的重载在不同版本间
            # 参数个数不一致（实测 2.5 上 9 参重载直接 TypeError）
            rf = sitk.ResampleImageFilter()
            rf.SetInterpolator(interp)
            rf.SetOutputOrigin(img.GetOrigin())
            rf.SetOutputDirection(img.GetDirection())
            rf.SetSize(tuple(int(x) for x in (target_size or img.GetSize())))
            if target_size:
                out_spacing = tuple(
                    img.GetSize()[i] * img.GetSpacing()[i] / target_size[i] for i in range(3))
            else:
                out_spacing = tuple(float(x) for x in (target_spacing or img.GetSpacing()))
            rf.SetOutputSpacing(out_spacing)
            rf.SetDefaultPixelValue(0.0)
            out = rf.Execute(img)
            _write(out, dst)
            t.ok(p, dst)
            t.res.add_metric(f"shape_{stem_of(p)[:12]}", str(out.GetSize()))
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)
    return t.finish(note=f"插值 {interp_name}"
                         + ("；按目标尺寸反算 spacing" if target_size else "；按目标 spacing"))


# ---------------------------------------------------------------------------
# 3. 尺寸对齐（mask → 参考图像）
# ---------------------------------------------------------------------------
@register(
    "resize", "尺寸对齐 Resize", "preprocess",
    "将 resize 目录中的 mask 按图像重采样到参考图像尺寸；尺寸不一致时按阈值可选同步 spacing。",
    params=[
        {"key": "input_dir", "label": "待对齐目录(mask)", "type": "dir", "required": True},
        {"key": "reference_dir", "label": "参考图像目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "threshold", "label": "二值化阈值", "type": "float", "default": 0.5},
        {"key": "sync_spacing", "label": "尺寸不一致时同步 spacing", "type": "bool",
         "default": True},
    ],
    needs=("SimpleITK",),
    note="mask 一律最近邻插值；参考图按同名（去扩展名）匹配。",
)
def resize(input_dir: str, reference_dir: str, output_dir: str, threshold: float = 0.5,
           sync_spacing: bool = True, run=None):
    sitk = require("SimpleITK", "尺寸对齐")
    src_root, ref_root, out_root = Path(input_dir), Path(reference_dir), Path(output_dir)
    t = ToolRun("尺寸对齐", run, tool="resize")

    refs = {stem_of(p): p for p in iter_files(ref_root, NII_SUFFIX)}
    if not refs:
        raise FileNotFoundError(f"参考目录没有 nii 文件：{ref_root}")

    for p in iter_files(src_root, NII_SUFFIX):
        try:
            key = stem_of(p)
            ref_path = refs.get(key)
            if ref_path is None:
                t.skip(p, "参考目录中没有同名图像")
                continue
            mask = sitk.ReadImage(str(p))
            ref = sitk.ReadImage(str(ref_path))
            need_resize = mask.GetSize() != ref.GetSize()
            need_spacing = mask.GetSpacing() != ref.GetSpacing()
            if not need_resize and not need_spacing:
                dst = _pick_out_name(p, src_root, out_root)
                if dst.exists():
                    t.skip(p, "同名输出已存在")
                    continue
                _write(sitk.Cast(mask, sitk.sitkUInt8), dst)
                t.ok(p, dst)
                continue
            if need_spacing and not sync_spacing:
                t.skip(p, "尺寸/间距不一致且未允许同步 spacing")
                continue
            out = sitk.Resample(mask, ref, sitk.Transform(), sitk.sitkNearestNeighbor,
                                0, mask.GetPixelID())
            # 阈值二值化：最近邻插值后仍可能出现 0/1 之外的浮点（源 mask 若为概率图）
            if threshold and threshold > 0:
                out = sitk.Cast(out >= float(threshold), sitk.sitkUInt8)
            dst = _pick_out_name(p, src_root, out_root)
            _write(out, dst)
            t.ok(p, dst)
            t.res.add_metric(f"shape_{key[:12]}", f"{mask.GetSize()}→{ref.GetSize()}")
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)
    if t.skipped:
        t.res.add_table("未匹配清单", pd.DataFrame(t.skipped))
    return t.finish(note=f"阈值 {threshold}；同步 spacing={sync_spacing}。")
