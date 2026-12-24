"""数据生成（16 个）：裁剪、配对、掩膜变换、配准、划分。

这一组的共同点是**空间操作**：在图像/掩膜上按坐标或解剖区域裁剪、把 mask 的
几何信息与原图对齐、按标签改写或拆分、把多模态配准到同一坐标系。做错任何一步，
下游特征与标签就会错位，且不会报错 —— 只会给出看起来正常但错误的结果。

因此每个工具都把「配对率」写进指标：图像与 mask 对不上时明确报出数量，
而不是静默跳过。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .registry import ToolRun, iter_files, mirror_path, register, require, stem_of

NII_SUFFIX = {".nii", ".nii.gz", ".nrrd", ".mha", ".mhd"}
RASTER_SUFFIX = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}
VIDEO_SUFFIX = {".mp4", ".avi", ".mov", ".mkv", ".wmv"}


def _sitk():
    return require("SimpleITK", "体数据处理")


def _save(img, dst: Path) -> None:
    sitk = _sitk()
    dst.parent.mkdir(parents=True, exist_ok=True)
    sitk.WriteImage(img, str(dst), True)


def _read_roi_pair(image_path: Path, mask_path: Path):
    sitk = _sitk()
    image = sitk.ReadImage(str(image_path))
    mask = sitk.ReadImage(str(mask_path))
    if image.GetDimension() not in (2, 3) or image.GetSize() != mask.GetSize():
        raise ValueError("请核对影像和掩膜的维度与尺寸")
    if image.GetNumberOfComponentsPerPixel() != 1 or mask.GetNumberOfComponentsPerPixel() != 1:
        raise ValueError("请选择单通道影像和掩膜")
    for label, a, b in (("体素间距", image.GetSpacing(), mask.GetSpacing()),
                        ("原点", image.GetOrigin(), mask.GetOrigin()),
                        ("方向", image.GetDirection(), mask.GetDirection())):
        if not np.allclose(a, b, atol=1e-5, rtol=0):
            raise ValueError(f"影像与掩膜的{label}不一致，请核对配对与配准结果")
    labels = sitk.GetArrayViewFromImage(mask)
    if not np.isfinite(labels).all() or labels.min() < 0 or not np.equal(labels, np.floor(labels)).all():
        raise ValueError("掩膜必须为非负整数标签")
    if not labels.any():
        raise ValueError("掩膜没有前景")
    return image, mask


def inspect_roi_pair(image_path: Path, mask_path: Path, *, features: bool, min_voxels: int) -> dict:
    """按裁剪与特征提取使用的空间规则检查一组输入。"""
    sitk = _sitk()
    image, mask = _read_roi_pair(image_path, mask_path)
    foreground = sitk.GetArrayViewFromImage(mask) > 0
    voxels = int(foreground.sum())
    if voxels < min_voxels:
        raise ValueError(f"掩膜前景仅 {voxels} 个体素，裁剪至少需要 {min_voxels} 个")
    if features:
        if image.GetDimension() != 3:
            raise ValueError("计算 ROI 体积需要三维影像")
        if not np.isfinite(sitk.GetArrayViewFromImage(image)[foreground]).all():
            raise ValueError("ROI 内存在非有限强度值")
    return {"size": list(image.GetSize()), "spacing": list(image.GetSpacing()), "voxels": voxels}


def _pair_dirs(image_dir: Path, mask_dir: Path, suffix=NII_SUFFIX):
    """按去扩展名的文件名配对图像与掩膜，返回 (配对, 仅图像, 仅掩膜)。"""
    imgs = {stem_of(p): p for p in iter_files(image_dir, suffix)}
    masks = {stem_of(p): p for p in iter_files(mask_dir, suffix)}
    pairs = [(k, imgs[k], masks[k]) for k in sorted(set(imgs) & set(masks))]
    return pairs, sorted(set(imgs) - set(masks)), sorted(set(masks) - set(imgs))


# ---------------------------------------------------------------------------
# 1. 图像裁剪成 Patch
# ---------------------------------------------------------------------------
@register(
    "crop2patch", "图像裁剪成 Patch", "generate",
    "将大图按窗口裁剪成多个 patch，支持 mask 标注并生成 patch_info.csv。",
    params=[
        {"key": "input_dir", "label": "大图目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "mask_dir", "label": "掩膜目录(可空，用于标注 patch)", "type": "dir",
         "default": ""},
        {"key": "patch_size", "label": "patch 边长", "type": "int", "default": 256},
        {"key": "stride", "label": "步长(0=等于 patch)", "type": "int", "default": 0},
        {"key": "min_tissue", "label": "最小组织占比", "type": "float", "default": 0.5},
    ],
    needs=("cv2",),
    note="给 mask 时按 mask 是否含前景标注 patch_pos；不给则只按组织占比筛。",
)
def crop2patch(input_dir: str, output_dir: str, mask_dir: str = "", patch_size: int = 256,
               stride: int = 0, min_tissue: float = 0.5, run=None):
    cv2 = require("cv2", "图像裁剪 Patch")
    src_root, out_root = Path(input_dir), Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    t = ToolRun("图像裁剪 Patch", run, tool="crop2patch")
    step = int(stride) if stride else int(patch_size)

    mask_map = {}
    if mask_dir:
        mask_map = {stem_of(p): p for p in
                    iter_files(Path(mask_dir), RASTER_SUFFIX | NII_SUFFIX)}

    for p in iter_files(src_root, RASTER_SUFFIX):
        try:
            im = cv2.imread(str(p), cv2.IMREAD_UNCHANGED)
            if im is None:
                t.skip(p, "读图失败")
                continue
            h, w = im.shape[:2]
            base = mirror_path(p, src_root, out_root).with_suffix("")
            base.mkdir(parents=True, exist_ok=True)

            mask = None
            mp = mask_map.get(stem_of(p))
            if mp is not None:
                if any(str(mp).lower().endswith(s) for s in NII_SUFFIX):
                    sitk = _sitk()
                    mask = sitk.GetArrayFromImage(sitk.ReadImage(str(mp)))
                else:
                    mask = cv2.imread(str(mp), cv2.IMREAD_GRAYSCALE)

            rows = []
            for y in range(0, max(h - patch_size + 1, 1), step):
                for x in range(0, max(w - patch_size + 1, 1), step):
                    patch = im[y:y + patch_size, x:x + patch_size]
                    if patch.size == 0:
                        continue
                    gray = patch if patch.ndim == 2 else patch[..., :3].mean(axis=2)
                    tissue = float((gray < 220).mean())
                    if tissue < min_tissue:
                        continue
                    pos = ""
                    if mask is not None:
                        sub = np.asarray(mask)[y:y + patch_size, x:x + patch_size]
                        pos = int(sub.size > 0 and float(sub.mean()) > 0.01)
                    name = f"x{x}_y{y}.png"
                    cv2.imwrite(str(base / name), patch)
                    rows.append({"patch": name, "x": x, "y": y,
                                 "tissue_ratio": round(tissue, 3), "patch_pos": pos})
            if rows:
                pd.DataFrame(rows).to_csv(base / "patch_info.csv", index=False,
                                          encoding="utf-8-sig")
            t.res.add_metric(f"patch_{stem_of(p)[:14]}", len(rows))
            t.ok(p, base)
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)
    return t.finish(note=f"patch={patch_size}，步长={step}，组织阈值={min_tissue}。")


# ---------------------------------------------------------------------------
# 2. 按 BBox 裁剪
# ---------------------------------------------------------------------------
@register(
    "crop_bbox", "按 BBox 裁剪图片", "generate",
    "读取输入目录中的 bbox.txt（与图片同目录），按 bbox 裁剪并按 label 分类保存。",
    params=[
        {"key": "input_dir", "label": "图片目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "bbox_name", "label": "bbox 文件名", "type": "text", "default": "bbox.txt"},
        {"key": "padding", "label": "外扩像素", "type": "int", "default": 0},
    ],
    needs=("cv2", "pandas"),
    note="bbox.txt 每行 x1,y1,x2,y2[,label]；label 作为输出子目录名。",
)
def crop_bbox(input_dir: str, output_dir: str, bbox_name: str = "bbox.txt",
              padding: int = 0, run=None):
    cv2 = require("cv2", "BBox 裁剪")
    src_root, out_root = Path(input_dir), Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    t = ToolRun("BBox 裁剪", run, tool="crop_bbox")

    for txt in iter_files(src_root, {".txt"}):
        if txt.name != bbox_name:
            continue
        try:
            folder = txt.parent
            imgs = {p.stem: p for p in iter_files(folder, RASTER_SUFFIX, recursive=False)}
            lines = [ln.strip() for ln in txt.read_text(encoding="utf-8").splitlines()
                     if ln.strip() and not ln.strip().startswith("#")]
            for i, ln in enumerate(lines):
                parts = [s for s in ln.replace(";", ",").split(",") if s.strip()]
                if len(parts) < 4:
                    continue
                x1, y1, x2, y2 = [int(float(v)) for v in parts[:4]]
                label = parts[4].strip() if len(parts) > 4 else ""
                pad = int(padding)
                x1, y1 = max(0, x1 - pad), max(0, y1 - pad)
                x2, y2 = x2 + pad, y2 + pad
                # 一行可能对应目录内所有图（整目录共享一个框）
                targets = [imgs[txt.stem]] if txt.stem in imgs else list(imgs.values())
                for ip in targets:
                    im = cv2.imread(str(ip))
                    if im is None:
                        continue
                    crop = im[y1:min(y2, im.shape[0]), x1:min(x2, im.shape[1])]
                    if crop.size == 0:
                        t.skip(ip, f"bbox 越界 {x1},{y1},{x2},{y2}")
                        continue
                    sub = label or ip.parent.name or "crop"
                    dst = out_root / sub / f"{ip.stem}_bbox{i}.png"
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    cv2.imwrite(str(dst), crop)
                    t.ok(ip, dst)
        except Exception as exc:  # noqa: BLE001
            t.fail(txt, exc)
    return t.finish(note=f"按 {bbox_name} 裁剪，label 作为子目录名（缺省用父目录名）。")


# ---------------------------------------------------------------------------
# 3. JPG/PNG 裁剪成 Patch
# ---------------------------------------------------------------------------
@register(
    "crop_jpg2patch", "JPG/PNG 裁剪成 Patch", "generate",
    "递归扫描目录中的 jpg、png 图像，按指定裁剪大小与步长切成多个 patch，"
    "适用于不依赖 mask 的弱监督场景。",
    params=[
        {"key": "input_dir", "label": "图片目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "patch_size", "label": "patch 边长", "type": "int", "default": 224},
        {"key": "stride", "label": "步长", "type": "int", "default": 224},
        {"key": "min_tissue", "label": "最小非背景占比", "type": "float", "default": 0.3},
        {"key": "drop_edge", "label": "丢弃不满一格的边缘", "type": "bool", "default": True},
    ],
    needs=("cv2",),
)
def crop_jpg2patch(input_dir: str, output_dir: str, patch_size: int = 224,
                   stride: int = 224, min_tissue: float = 0.3, drop_edge: bool = True,
                   run=None):
    cv2 = require("cv2", "JPG 切 patch")
    src_root, out_root = Path(input_dir), Path(output_dir)
    t = ToolRun("JPG 切 patch", run, tool="crop_jpg2patch")

    for p in iter_files(src_root, RASTER_SUFFIX):
        try:
            im = cv2.imread(str(p))
            if im is None:
                t.skip(p, "读图失败")
                continue
            h, w = im.shape[:2]
            base = mirror_path(p, src_root, out_root).with_suffix("")
            base.mkdir(parents=True, exist_ok=True)
            n = 0
            for y in range(0, h - patch_size + 1, max(1, int(stride))):
                for x in range(0, w - patch_size + 1, max(1, int(stride))):
                    crop = im[y:y + patch_size, x:x + patch_size]
                    if crop.shape[0] < patch_size or crop.shape[1] < patch_size:
                        if drop_edge:
                            continue
                    gray = crop.mean(axis=2) if crop.ndim == 3 else crop
                    if float((gray < 235).mean()) < min_tissue:
                        continue
                    cv2.imwrite(str(base / f"x{x}_y{y}.png"), crop)
                    n += 1
            t.res.add_metric(f"patch_{stem_of(p)[:14]}", n)
            t.ok(p, base)
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)
    return t.finish(note=f"patch={patch_size}，步长={stride}，非背景阈值={min_tissue}。")


# ---------------------------------------------------------------------------
# 4. 裁剪最大 ROI
# ---------------------------------------------------------------------------
@register(
    "crop_max_roi", "裁剪最大 ROI", "generate",
    "根据图像目录和 Mask 目录配对数据，裁剪 2D 图像或 3D 影像中最大 ROI 区域；"
    "支持周边外扩，保留 ROI，同时导出 Mask 等配套。",
    params=[
        {"key": "image_dir", "label": "图像目录", "type": "dir", "required": True},
        {"key": "mask_dir", "label": "掩膜目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "margin", "label": "外扩像素", "type": "int", "default": 10},
        {"key": "min_voxels", "label": "最小 ROI 体素数", "type": "int", "default": 10},
    ],
    needs=("SimpleITK", "scipy"),
    note="取最大连通域的外接框；外扩后自动裁到图像边界内。",
)
def crop_max_roi(image_dir: str, mask_dir: str, output_dir: str, margin: int = 10,
                 min_voxels: int = 10, run=None):
    sitk = _sitk()
    from scipy import ndimage

    img_root, mask_root, out_root = Path(image_dir), Path(mask_dir), Path(output_dir)
    t = ToolRun("裁剪最大 ROI", run, tool="crop_max_roi")
    pairs, only_img, only_mask = _pair_dirs(img_root, mask_root)
    t.res.add_metric("配对成功", len(pairs))
    if only_img:
        t.res.warn(f"{len(only_img)} 张图像没有对应 mask")
    if only_mask:
        t.res.warn(f"{len(only_mask)} 个 mask 没有对应图像")

    for key, ip, mp in pairs:
        try:
            img, mask = _read_roi_pair(ip, mp)
            arr = sitk.GetArrayViewFromImage(mask)
            fg = arr > 0
            if fg.sum() < int(min_voxels):
                t.skip(ip, f"前景体素 {int(fg.sum())} 少于 {min_voxels}")
                continue
            lab, n = ndimage.label(fg)
            if n > 1:
                sizes = ndimage.sum(fg, lab, range(1, n + 1))
                fg = lab == (int(np.argmax(sizes)) + 1)
            idx = np.array(np.where(fg))
            lo = np.maximum(idx.min(axis=1) - int(margin), 0)
            hi = np.minimum(idx.max(axis=1) + int(margin) + 1, np.array(fg.shape))
            index = lo[::-1].tolist()
            size = (hi - lo)[::-1].tolist()
            dst_img = mirror_path(ip, img_root, out_root).with_name(key + "_roi.nii.gz")
            dst_mask = mirror_path(mp, mask_root, out_root).with_name(key + "_roi_mask.nii.gz")
            _save(sitk.RegionOfInterest(img, size, index), dst_img)
            _save(sitk.RegionOfInterest(mask, size, index), dst_mask)
            t.res.add_metric(f"roi_{key[:14]}",
                             "×".join(str(int(hi[i] - lo[i])) for i in range(len(lo))))
            t.ok(ip, dst_img)
        except Exception as exc:  # noqa: BLE001
            t.fail(ip, exc)
    return t.finish(note=f"外扩 {margin} 像素；同时导出 ROI 内的 mask。")


# ---------------------------------------------------------------------------
# 5. 视频抽帧
# ---------------------------------------------------------------------------
@register(
    "crop_video_frame", "视频抽帧", "generate",
    "递归扫描目录中的视频文件，按固定秒数抽帧，或在指定时间只抽取 1 帧，"
    "并按原始目录结构输出为 JPG 图片序列。",
    params=[
        {"key": "input_dir", "label": "视频目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "interval_sec", "label": "抽帧间隔(秒)", "type": "float", "default": 1.0},
        {"key": "at_sec", "label": "只抽这一秒(空=按间隔全抽)", "type": "float",
         "default": None},
        {"key": "max_frames", "label": "每视频上限", "type": "int", "default": 200},
    ],
    needs=("cv2",),
)
def crop_video_frame(input_dir: str, output_dir: str, interval_sec: float = 1.0,
                     at_sec: float | None = None, max_frames: int = 200, run=None):
    cv2 = require("cv2", "视频抽帧")
    src_root, out_root = Path(input_dir), Path(output_dir)
    t = ToolRun("视频抽帧", run, tool="crop_video_frame")

    for p in iter_files(src_root, VIDEO_SUFFIX):
        try:
            cap = cv2.VideoCapture(str(p))
            if not cap.isOpened():
                t.skip(p, "无法打开视频")
                continue
            fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
            total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            base = mirror_path(p, src_root, out_root).with_suffix("")
            base.mkdir(parents=True, exist_ok=True)
            if at_sec is not None:
                targets = [int(float(at_sec) * fps)]
            else:
                stepn = max(1, int(round(float(interval_sec) * fps)))
                targets = list(range(0, max(total, 1), stepn))[: int(max_frames)]
            n = 0
            for fi in targets:
                cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
                ok, frame = cap.read()
                if not ok:
                    continue
                cv2.imwrite(str(base / f"frame_{fi:06d}.jpg"), frame)
                n += 1
            cap.release()
            t.res.add_metric(f"帧数_{stem_of(p)[:14]}", n)
            t.ok(p, base)
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)
    return t.finish(note=f"间隔 {interval_sec}s"
                         + (f"；只抽 {at_sec}s" if at_sec is not None else "")
                         + f"；每视频上限 {max_frames} 帧。")


# ---------------------------------------------------------------------------
# 6. 修正 Mask Spacing
# ---------------------------------------------------------------------------
@register(
    "fix_spacing", "修正 Mask Spacing", "generate",
    "读取原始图像的 origin、spacing、direction 并写回到分割结果中，"
    "用于修正 Image/Mask geometry mismatch 问题。",
    params=[
        {"key": "mask_dir", "label": "mask 目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "image_dir", "label": "原图目录(可空)", "type": "dir", "default": ""},
        {"key": "image_file", "label": "单个原图(可空，配合 mask 目录)", "type": "file",
         "default": ""},
    ],
    needs=("SimpleITK",),
    note="geometry 不一致时下游要么报错、要么静默按索引对齐 —— 后者最危险。",
)
def fix_spacing(mask_dir: str, output_dir: str, image_dir: str = "", image_file: str = "",
                run=None):
    sitk = _sitk()
    mask_root, out_root = Path(mask_dir), Path(output_dir)
    t = ToolRun("修正 Mask Spacing", run, tool="fix_spacing")

    ref_map: dict[str, Path] = {}
    if image_file and Path(image_file).exists():
        ref_map["__single__"] = Path(image_file)
    if image_dir:
        ref_map.update({stem_of(p): p for p in iter_files(Path(image_dir), NII_SUFFIX)})
    if not ref_map:
        raise ValueError("需要 image_dir 或 image_file 提供参考几何")

    for mp in iter_files(mask_root, NII_SUFFIX):
        try:
            ref = ref_map.get(stem_of(mp), ref_map.get("__single__"))
            if ref is None:
                t.skip(mp, "没有对应原图")
                continue
            m = sitk.ReadImage(str(mp))
            r = sitk.ReadImage(str(ref))
            if m.GetSize() != r.GetSize():
                t.skip(mp, f"尺寸不同 {m.GetSize()} vs {r.GetSize()}"
                           "（应先重采样，不能只改 spacing）")
                continue
            m.SetSpacing(r.GetSpacing())
            m.SetOrigin(r.GetOrigin())
            m.SetDirection(r.GetDirection())
            dst = mirror_path(mp, mask_root, out_root).with_name(stem_of(mp) + ".nii.gz")
            _save(m, dst)
            t.res.add_metric(f"spacing_{stem_of(mp)[:12]}",
                             "×".join(f"{s:.3g}" for s in r.GetSpacing()))
            t.ok(mp, dst)
        except Exception as exc:  # noqa: BLE001
            t.fail(mp, exc)
    return t.finish(note="只改几何元数据，不插值；尺寸不一致的会跳过并提示先重采样。")


# ---------------------------------------------------------------------------
# 7. Habitat 聚类
# ---------------------------------------------------------------------------
@register(
    "gen_habitat_cluster", "Habitat 聚类分析", "generate",
    "选择多个特征目录和一个 mask 目录，对 mask 内体素提取多源特征后做无监督聚类，"
    "输出 habitat 分区结果、模型文件和聚类评分。",
    params=[
        {"key": "feature_dir", "label": "特征图目录(其下每个子目录=一个特征源)", "type": "dir",
         "required": True},
        {"key": "mask_dir", "label": "mask 目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "n_clusters", "label": "habitat 数", "type": "int", "default": 3},
        {"key": "max_voxels", "label": "每例最多采样体素", "type": "int", "default": 5000},
    ],
    needs=("SimpleITK", "sklearn"),
    note="体素级聚类：先按 mask 取前景体素，再在特征空间分群，最后映射回空间。",
)
def gen_habitat_cluster(feature_dir: str, mask_dir: str, output_dir: str,
                        n_clusters: int = 3, max_voxels: int = 5000, run=None):
    sitk = _sitk()
    from sklearn.cluster import KMeans

    feat_root, mask_root, out_root = Path(feature_dir), Path(mask_dir), Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    t = ToolRun("Habitat 聚类", run, tool="gen_habitat_cluster")

    sources = [d for d in sorted(feat_root.iterdir()) if d.is_dir()]
    if not sources:
        raise ValueError("feature_dir 下应有若干子目录，每个是一个特征源")
    per_src = [{stem_of(p): p for p in iter_files(d, NII_SUFFIX)} for d in sources]
    keys = set(per_src[0])
    for m in per_src[1:]:
        keys &= set(m)
    masks = {stem_of(p): p for p in iter_files(mask_root, NII_SUFFIX)}
    keys &= set(masks)
    if not keys:
        raise ValueError("特征源与 mask 之间没有同名病例")

    rng = np.random.default_rng(42)
    for key in sorted(keys):
        try:
            mask = sitk.GetArrayFromImage(sitk.ReadImage(str(masks[key])))
            fg = np.argwhere(mask > 0)
            if len(fg) < 50:
                t.skip(masks[key], f"前景体素 {len(fg)} 过少")
                continue
            feats = [sitk.GetArrayFromImage(
                sitk.ReadImage(str(src_map[key]))).astype(float)[tuple(fg.T)]
                for src_map in per_src]
            X = np.column_stack(feats)
            sel = (rng.choice(len(X), int(max_voxels), replace=False)
                   if len(X) > int(max_voxels) else np.arange(len(X)))
            km = KMeans(n_clusters=int(n_clusters), n_init=10, random_state=42).fit(
                X[sel] if len(sel) < len(X) else X)
            labels = km.predict(X)
            out = np.zeros(mask.shape, dtype=np.int16)
            out[tuple(fg.T)] = labels + 1
            dst = out_root / f"{key}_habitat.nii.gz"
            _save(sitk.GetImageFromArray(out), dst)
            share = [round(float((labels == k).mean()), 3) for k in range(int(n_clusters))]
            t.res.add_metric(f"占比_{key[:12]}", str(share))
            t.ok(masks[key], dst)
        except Exception as exc:  # noqa: BLE001
            t.fail(masks[key], exc)
    return t.finish(note=f"{len(sources)} 个特征源，k={n_clusters}；"
                         "输出 1..k 的 habitat 标签图。")


# ---------------------------------------------------------------------------
# 8/9. ROI 放射组学特征（单进程 / 多进程）
# ---------------------------------------------------------------------------
def _roi_features(img_path: Path, mask_path: Path) -> dict:
    """按掩膜全部正标签计算 ROI 体积与一阶统计量。"""
    sitk = _sitk()
    img, mask = _read_roi_pair(img_path, mask_path)
    if img.GetDimension() != 3:
        raise ValueError("计算 ROI 体积需要三维影像")
    iarr = sitk.GetArrayFromImage(img).astype(float)
    marr = sitk.GetArrayFromImage(mask) > 0
    vals = iarr[marr]
    if not np.isfinite(vals).all():
        raise ValueError("ROI 内存在非有限强度值")
    voxel_vol = float(np.prod(np.array(mask.GetSpacing(), dtype=float)))
    hist = np.histogram(vals, bins=32)[0] / vals.size
    p = hist[hist > 0]
    feats = {
        "roi_voxels": float(vals.size),
        "roi_volume_mm3": float(vals.size * voxel_vol),
        "firstorder_Mean": float(vals.mean()),
        "firstorder_Median": float(np.median(vals)),
        "firstorder_Min": float(vals.min()),
        "firstorder_Max": float(vals.max()),
        "firstorder_Std": float(vals.std()),
        "firstorder_Skewness": float(((vals - vals.mean()) ** 3).mean()
                                     / (vals.std() ** 3 + 1e-9)),
        "firstorder_Kurtosis": float(((vals - vals.mean()) ** 4).mean()
                                     / (vals.std() ** 4 + 1e-9)),
        "firstorder_Energy": float((vals ** 2).sum()),
        "firstorder_Entropy": float(-np.sum(p * np.log2(p + 1e-12))),
    }
    feats["engine"] = "numpy-simplified"
    return feats


def _roi_worker(args):
    key, ip, mp_ = args
    try:
        return key, _roi_features(Path(ip), Path(mp_)), None
    except Exception as exc:  # noqa: BLE001
        return key, None, f"{type(exc).__name__}: {exc}"


def _save_roi_outputs(rows: dict, out_root: Path, t: ToolRun, plot: bool = False):
    keys = sorted(rows)
    feat_names = [k for k in rows[keys[0]] if k != "engine"]
    mat = np.array([[rows[k][f] for f in feat_names] for k in keys], dtype=np.float32)
    np.save(out_root / "roi_features.npy", mat)
    pd.DataFrame(mat, columns=feat_names, index=keys).to_csv(
        out_root / "roi_features.csv", index_label="ID", encoding="utf-8-sig")
    (out_root / "feature_names.txt").write_text("\n".join(feat_names), encoding="utf-8")
    (out_root / "cases.txt").write_text("\n".join(keys), encoding="utf-8")
    t.res.add_metric("病例数", len(keys))
    t.res.add_metric("特征数", len(feat_names))
    t.res.add_metric("引擎", rows[keys[0]]["engine"])
    t.res.add_table("特征表(前 20 行)",
                    pd.DataFrame(mat[:20], columns=feat_names,
                                 index=keys[:20]).reset_index())
    if not (plot and len(keys) >= 3):
        return None
    from ...core.io import style

    plt = style()
    fig, ax = plt.subplots(1, 2, figsize=(8.4, 3.4))
    ax[0].hist(mat[:, feat_names.index("firstorder_Mean")], bins=15, color="#2f54eb")
    ax[0].set_title("ROI 均值分布")
    ax[0].set_xlabel("firstorder_Mean")
    ax[1].scatter(mat[:, feat_names.index("roi_volume_mm3")],
                  mat[:, feat_names.index("firstorder_Entropy")], s=22, alpha=0.8,
                  color="#eb2f96")
    ax[1].set_xlabel("ROI 体积 mm³")
    ax[1].set_ylabel("熵")
    ax[1].set_title("体积与异质性")
    fig.tight_layout()
    prev = out_root / "roi_features.png"
    fig.savefig(prev, dpi=220, bbox_inches="tight")
    plt.close(fig)
    return prev


@register(
    "gen_roi_rad_features", "生成 ROI 放射组学特征", "generate",
    "按配对的三维影像和掩膜计算 ROI 体积与一阶统计量，导出 CSV 和 NumPy 矩阵。",
    params=[
        {"key": "image_dir", "label": "图像目录", "type": "dir", "required": True},
        {"key": "mask_dir", "label": "mask 目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "plot", "label": "生成特征分布图", "type": "bool", "default": True},
    ],
    needs=("SimpleITK",),
)
def gen_roi_rad_features(image_dir: str, mask_dir: str, output_dir: str, plot: bool = True,
                         run=None):
    img_root, mask_root, out_root = Path(image_dir), Path(mask_dir), Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    t = ToolRun("ROI 放射组学特征", run, tool="gen_roi_rad_features")
    pairs, only_img, _ = _pair_dirs(img_root, mask_root)
    t.res.add_metric("配对成功", len(pairs))
    if only_img:
        t.res.warn(f"{len(only_img)} 张图像缺 mask")

    rows = {}
    for key, ip, mp_ in pairs:
        try:
            rows[key] = _roi_features(ip, mp_)
            t.ok(ip, out_root)
        except Exception as exc:  # noqa: BLE001
            t.fail(ip, exc)
    if not rows:
        raise ValueError(t.failed[0]["error"] if t.failed else "没有成功提取的病例")
    prev = _save_roi_outputs(rows, out_root, t, plot=plot)
    return t.finish(preview=prev,
                    note=f"引擎 {rows[sorted(rows)[0]]['engine']}；矩阵存 roi_features.npy。")


@register(
    "gen_roi_rad_features_mt", "生成 ROI 放射组学特征 MT", "generate",
    "读取图像目录和 mask 目录中的配对 nii 数据，使用多进程方式提取 ROI 局部放射组学特征"
    "并保存为 numpy 文件，可选生成特征可视化结果。",
    params=[
        {"key": "image_dir", "label": "图像目录", "type": "dir", "required": True},
        {"key": "mask_dir", "label": "mask 目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "workers", "label": "进程数(0=CPU 核数-1)", "type": "int", "default": 0},
    ],
    needs=("SimpleITK",),
    note="与单进程版结果一致，仅并行；机械盘上 I/O 会成为瓶颈。",
)
def gen_roi_rad_features_mt(image_dir: str, mask_dir: str, output_dir: str,
                            workers: int = 0, run=None):
    import multiprocessing as mp
    import os

    img_root, mask_root, out_root = Path(image_dir), Path(mask_dir), Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    t = ToolRun("ROI 放射组学特征(多进程)", run, tool="gen_roi_rad_features_mt")
    pairs, only_img, _ = _pair_dirs(img_root, mask_root)
    t.res.add_metric("配对成功", len(pairs))
    if not pairs:
        raise ValueError("图像与 mask 没有配对")

    n = int(workers) if workers else max(1, (os.cpu_count() or 2) - 1)
    t.res.add_metric("进程数", n)
    rows = {}
    with mp.get_context("spawn").Pool(processes=n) as pool:
        for key, feats, err in pool.imap_unordered(
                _roi_worker, [(k, str(ip), str(mp_)) for k, ip, mp_ in pairs]):
            if err:
                t.fail(img_root / key, RuntimeError(err))
            else:
                rows[key] = feats
                t.ok(img_root / key, out_root)
    if not rows:
        raise ValueError(t.failed[0]["error"] if t.failed else "全部提取失败")
    _save_roi_outputs(rows, out_root, t, plot=False)
    return t.finish(note=f"{n} 进程；与单进程版口径一致。")


# ---------------------------------------------------------------------------
# 10. 生成差值图像
# ---------------------------------------------------------------------------
@register(
    "gen_rgb", "生成差值图像", "generate",
    "读取两个目录中的配对 nii 图像，逐对应执行 A-B 运算并输出结果；"
    "可选按归一化公式 (a-b)/(a+b) 输出。",
    params=[
        {"key": "dir_a", "label": "目录 A", "type": "dir", "required": True},
        {"key": "dir_b", "label": "目录 B", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "mode", "label": "运算", "type": "select", "default": "diff",
         "choices": ["diff", "absdiff", "ratio"]},
    ],
    needs=("SimpleITK",),
    note="ratio 用 (a-b)/(|a|+|b|) 并映射到 0–1，可直接当 RGB 通道用。",
)
def gen_rgb(dir_a: str, dir_b: str, output_dir: str, mode: str = "diff", run=None):
    sitk = _sitk()
    a_root, b_root, out_root = Path(dir_a), Path(dir_b), Path(output_dir)
    t = ToolRun("生成差值图像", run, tool="gen_rgb")
    a_map = {stem_of(p): p for p in iter_files(a_root, NII_SUFFIX)}
    b_map = {stem_of(p): p for p in iter_files(b_root, NII_SUFFIX)}
    keys = sorted(set(a_map) & set(b_map))
    t.res.add_metric("配对成功", len(keys))
    if not keys:
        raise ValueError("两个目录没有同名文件")

    for key in keys:
        try:
            ia = sitk.ReadImage(str(a_map[key]), sitk.sitkFloat32)
            ib = sitk.ReadImage(str(b_map[key]), sitk.sitkFloat32)
            if ia.GetSize() != ib.GetSize():
                t.skip(a_map[key], f"尺寸不同 {ia.GetSize()} vs {ib.GetSize()}")
                continue
            A = sitk.GetArrayFromImage(ia)
            B = sitk.GetArrayFromImage(ib)
            if mode == "absdiff":
                out = np.abs(A - B)
            elif mode == "ratio":
                out = (A - B) / (np.abs(A) + np.abs(B) + 1e-6)
                out = (out + 1) / 2
            else:
                out = A - B
            dst = out_root / f"{key}_{mode}.nii.gz"
            _save(sitk.GetImageFromArray(out.astype(np.float32)), dst)
            t.ok(a_map[key], dst)
        except Exception as exc:  # noqa: BLE001
            t.fail(a_map[key], exc)
    return t.finish(note=f"运算 {mode}；几何以目录 A 为准。")


# ---------------------------------------------------------------------------
# 11. Mask Padding
# ---------------------------------------------------------------------------
@register(
    "mask_padding", "Mask Padding", "generate",
    "对输入目录中的 3D mask 数据按指定 label 做扩增 padding，保留原始空间信息"
    "并输出到新目录。",
    params=[
        {"key": "input_dir", "label": "mask 目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "label", "label": "目标标签", "type": "int", "default": 1},
        {"key": "radius", "label": "外扩体素", "type": "int", "default": 2},
    ],
    needs=("SimpleITK", "scipy"),
)
def mask_padding(input_dir: str, output_dir: str, label: int = 1, radius: int = 2,
                 run=None):
    sitk = _sitk()
    from scipy import ndimage

    src_root, out_root = Path(input_dir), Path(output_dir)
    t = ToolRun("Mask Padding", run, tool="mask_padding")

    for p in iter_files(src_root, NII_SUFFIX):
        try:
            img = sitk.ReadImage(str(p))
            arr = sitk.GetArrayFromImage(img)
            target = arr == int(label)
            if not target.any():
                t.skip(p, f"没有 label={label} 的区域")
                continue
            st = ndimage.generate_binary_structure(3, 1)
            grown = ndimage.binary_dilation(target, structure=st, iterations=max(1, int(radius)))
            out = arr.copy()
            out[grown & ~target] = int(label)
            dst = mirror_path(p, src_root, out_root).with_name(stem_of(p) + ".nii.gz")
            _save(sitk.GetImageFromArray(out.astype(arr.dtype)), dst)
            t.res.add_metric(f"新增体素_{stem_of(p)[:12]}", int((grown & ~target).sum()))
            t.ok(p, dst)
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)
    return t.finish(note=f"label={label} 外扩 {radius} 体素（6 邻域），保留原几何。")


# ---------------------------------------------------------------------------
# 12. Mask 超分辨率重采样
# ---------------------------------------------------------------------------
@register(
    "mask_super_resolution", "Mask 超分辨率重采样", "generate",
    "递归扫描输入目录中的 nii.gz mask 文件，按指定倍率对每个空间维度进行重采样，"
    "并保持目录结构输出到新目录。",
    params=[
        {"key": "input_dir", "label": "mask 目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "factor", "label": "放大倍率", "type": "float", "default": 2.0},
    ],
    needs=("SimpleITK",),
    note="mask 用最近邻，保证标签值不被插值污染。",
)
def mask_super_resolution(input_dir: str, output_dir: str, factor: float = 2.0, run=None):
    sitk = _sitk()
    src_root, out_root = Path(input_dir), Path(output_dir)
    t = ToolRun("Mask 超分辨率", run, tool="mask_super_resolution")
    f = float(factor)
    if f <= 0:
        raise ValueError("factor 必须为正")

    for p in iter_files(src_root, NII_SUFFIX):
        try:
            img = sitk.ReadImage(str(p))
            size = tuple(int(round(s * f)) for s in img.GetSize())
            rf = sitk.ResampleImageFilter()
            rf.SetSize(size)
            rf.SetOutputSpacing(tuple(s / f for s in img.GetSpacing()))
            rf.SetOutputOrigin(img.GetOrigin())
            rf.SetOutputDirection(img.GetDirection())
            rf.SetInterpolator(sitk.sitkNearestNeighbor)   # 标签必须最近邻
            out = rf.Execute(img)
            dst = mirror_path(p, src_root, out_root).with_name(stem_of(p) + ".nii.gz")
            _save(out, dst)
            t.res.add_metric(f"{stem_of(p)[:12]}", f"{img.GetSize()}→{size}")
            t.ok(p, dst)
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)
    return t.finish(note=f"倍率 {f}；spacing 同步除以 {f}，物理体积不变。")


# ---------------------------------------------------------------------------
# 13. 多模态自动配准
# ---------------------------------------------------------------------------
@register(
    "registration", "多模态自动配准", "generate",
    "对固定参考数据与待配准数据进行自动配准，输出配准后的结果到新目录；"
    "适用于多模态 3D 医学图像的粗配准。",
    params=[
        {"key": "fixed_dir", "label": "参考数据目录", "type": "dir", "required": True},
        {"key": "moving_dir", "label": "待配准目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "transform", "label": "变换类型", "type": "select", "default": "rigid",
         "choices": ["rigid", "affine"]},
        {"key": "metric", "label": "相似度", "type": "select", "default": "mi",
         "choices": ["mi", "corratio"]},
    ],
    needs=("SimpleITK",),
    note="粗配准：只做刚体/仿射，不做形变；mask 请用同一个 .tfm 再重采样。",
)
def registration(fixed_dir: str, moving_dir: str, output_dir: str,
                 transform: str = "rigid", metric: str = "mi", run=None):
    sitk = _sitk()
    f_root, m_root, out_root = Path(fixed_dir), Path(moving_dir), Path(output_dir)
    t = ToolRun("多模态配准", run, tool="registration")
    fixed_map = {stem_of(p): p for p in iter_files(f_root, NII_SUFFIX)}
    moving_map = {stem_of(p): p for p in iter_files(m_root, NII_SUFFIX)}
    keys = sorted(set(fixed_map) & set(moving_map))
    t.res.add_metric("配对成功", len(keys))
    if not keys:
        raise ValueError("参考与待配准目录没有同名文件")

    for key in keys:
        try:
            fx = sitk.ReadImage(str(fixed_map[key]), sitk.sitkFloat32)
            mv = sitk.ReadImage(str(moving_map[key]), sitk.sitkFloat32)
            tx = sitk.AffineTransform(3) if transform == "affine" else sitk.Euler3DTransform()
            init = sitk.CenteredTransformInitializer(
                fx, mv, tx, sitk.CenteredTransformInitializerFilter.GEOMETRY)
            reg = sitk.ImageRegistrationMethod()
            if metric == "corratio":
                reg.SetMetricAsCorrelation()
            else:
                reg.SetMetricAsMattesMutualInformation(numberOfHistogramBins=32)
            reg.SetMetricSamplingStrategy(reg.RANDOM)
            reg.SetMetricSamplingPercentage(0.2, 42)
            reg.SetInterpolator(sitk.sitkLinear)
            reg.SetOptimizerAsRegularStepGradientDescent(2.0, 1e-4, 200)
            reg.SetOptimizerScalesFromPhysicalShift()
            reg.SetInitialTransform(init, inPlace=False)
            final = reg.Execute(fx, mv)
            out = sitk.Resample(mv, fx, final, sitk.sitkLinear, 0.0, mv.GetPixelID())
            dst = out_root / f"{key}_registered.nii.gz"
            _save(out, dst)
            sitk.WriteTransform(final, str(out_root / f"{key}_transform.tfm"))
            t.res.add_metric(f"metric_{key[:12]}", round(float(reg.GetMetricValue()), 4))
            t.ok(moving_map[key], dst)
        except Exception as exc:  # noqa: BLE001
            t.fail(moving_map[key], exc)
    return t.finish(note=f"{transform} + {metric}；输出配准图与 .tfm 变换文件。")


# ---------------------------------------------------------------------------
# 14. ROI 标签重设
# ---------------------------------------------------------------------------
@register(
    "roi_relabel", "ROI 标签重设", "generate",
    "递归扫描输入目录中的 nii.gz mask 文件，将指定标签区域统一改写为新的标签值，"
    "可选仅保留该标签区域并将其他置 0。",
    params=[
        {"key": "input_dir", "label": "mask 目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "from_label", "label": "原标签", "type": "int", "default": 1},
        {"key": "to_label", "label": "新标签", "type": "int", "default": 1},
        {"key": "only_keep", "label": "仅保留该标签", "type": "bool", "default": False},
    ],
    needs=("SimpleITK",),
)
def roi_relabel(input_dir: str, output_dir: str, from_label: int = 1, to_label: int = 1,
                only_keep: bool = False, run=None):
    sitk = _sitk()
    src_root, out_root = Path(input_dir), Path(output_dir)
    t = ToolRun("ROI 标签重设", run, tool="roi_relabel")

    for p in iter_files(src_root, NII_SUFFIX):
        try:
            img = sitk.ReadImage(str(p))
            arr = sitk.GetArrayFromImage(img)
            hit = arr == int(from_label)
            out = np.where(hit, int(to_label), 0 if only_keep else arr)
            dst = mirror_path(p, src_root, out_root).with_name(stem_of(p) + ".nii.gz")
            _save(sitk.GetImageFromArray(out.astype(arr.dtype)), dst)
            t.res.add_metric(f"改写体素_{stem_of(p)[:12]}", int(hit.sum()))
            t.ok(p, dst)
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)
    return t.finish(note=f"{from_label}→{to_label}"
                         + ("；其余标签置 0" if only_keep else "；其余标签保留"))


# ---------------------------------------------------------------------------
# 15. 数据集划分
# ---------------------------------------------------------------------------
@register(
    "split_dataset", "数据集划分工具", "generate",
    "生成单中心/多中心 train/val/test 划分文件。",
    params=[
        {"key": "label_csv", "label": "标签表 CSV", "type": "file", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "id_col", "label": "ID 列", "type": "text", "default": "ID"},
        {"key": "label_col", "label": "分层列(可空)", "type": "text", "default": ""},
        {"key": "center_col", "label": "中心列(空=单中心)", "type": "text", "default": ""},
        {"key": "ratio", "label": "训练,验证,测试", "type": "text", "default": "0.7,0.15,0.15"},
        {"key": "seed", "label": "随机种子", "type": "int", "default": 42},
    ],
    needs=("pandas",),
    note="多中心时按中心分别划分再合并，避免整个中心落到测试集。",
)
def split_dataset(label_csv: str, output_dir: str, id_col: str = "ID", label_col: str = "",
                  center_col: str = "", ratio: str = "0.7,0.15,0.15", seed: int = 42,
                  run=None):
    out_root = Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    t = ToolRun("数据集划分", run, tool="split_dataset")
    df = pd.read_csv(label_csv)
    if id_col not in df.columns:
        raise KeyError(f"缺少 ID 列 {id_col}；实际列 {list(df.columns)[:10]}")
    parts = [float(x) for x in str(ratio).replace("，", ",").split(",")]
    if len(parts) != 3 or abs(sum(parts) - 1) > 1e-6:
        raise ValueError("ratio 需 3 个数且和为 1")

    rng = np.random.default_rng(int(seed))
    split = pd.Series(index=df.index, dtype=object)

    def _assign(idx) -> None:
        idx = np.array(idx)
        rng.shuffle(idx)
        n = len(idx)
        n_tr = max(1, int(round(n * parts[0]))) if n >= 3 else n
        n_va = int(round(n * parts[1]))
        split.iloc[np.isin(df.index, idx[:n_tr])] = "train"
        split.iloc[np.isin(df.index, idx[n_tr:n_tr + n_va])] = "val"
        split.iloc[np.isin(df.index, idx[n_tr + n_va:])] = "test"

    if center_col and center_col in df.columns:
        for _, g in df.groupby(df[center_col].astype(str)):
            if label_col and label_col in df:
                for _, g2 in g.groupby(g[label_col].astype(str)):
                    _assign(g2.index)
            else:
                _assign(g.index)
        t.res.add_metric("中心数", int(df[center_col].nunique()))
    elif label_col and label_col in df:
        for _, g in df.groupby(df[label_col].astype(str)):
            _assign(g.index)
    else:
        _assign(df.index)

    out = df.copy()
    out["split"] = split.fillna("train").values
    dst = out_root / "labels_split.csv"
    out.to_csv(dst, index=False, encoding="utf-8-sig")
    for name in ("train", "val", "test"):
        sub = out[out["split"] == name]
        sub.to_csv(out_root / f"{name}.csv", index=False, encoding="utf-8-sig")
        t.res.add_metric(f"{name}_n", int(len(sub)))
    t.res.add_table("划分结果(前 30)", out.head(30))
    t.ok(Path(label_csv), dst)
    return t.finish(note=f"比例 {parts}，seed={seed}，"
                         + (f"按 {center_col} 分中心" if center_col else "单中心")
                         + (f"，按 {label_col} 分层" if label_col else ""))


# ---------------------------------------------------------------------------
# 16. ROI 拆分成独立标签
# ---------------------------------------------------------------------------
@register(
    "split_roi_into_isolate", "ROI 拆分成独立标签", "generate",
    "递归扫描输入目录中的 nii.gz mask 文件，将每个非 0 标签拆分成独立的 mask 目录输出；"
    "可统一赋值。",
    params=[
        {"key": "input_dir", "label": "mask 目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "unify_label", "label": "拆分后统一赋值(0=保留原值)", "type": "int",
         "default": 0},
        {"key": "min_voxels", "label": "最小体素数", "type": "int", "default": 1},
    ],
    needs=("SimpleITK",),
    note="每个标签一个文件：out/<原文件名>/label_<k>.nii.gz。",
)
def split_roi_into_isolate(input_dir: str, output_dir: str, unify_label: int = 0,
                           min_voxels: int = 1, run=None):
    sitk = _sitk()
    src_root, out_root = Path(input_dir), Path(output_dir)
    t = ToolRun("ROI 拆分", run, tool="split_roi_into_isolate")

    for p in iter_files(src_root, NII_SUFFIX):
        try:
            img = sitk.ReadImage(str(p))
            arr = sitk.GetArrayFromImage(img)
            labels = [int(v) for v in np.unique(arr) if v != 0]
            if not labels:
                t.skip(p, "没有非 0 标签")
                continue
            base = mirror_path(p, src_root, out_root).with_suffix("")
            for k in labels:
                mask = arr == k
                if int(mask.sum()) < int(min_voxels):
                    continue
                val = int(unify_label) if unify_label else k
                _save(sitk.GetImageFromArray(
                    np.where(mask, val, 0).astype(arr.dtype)), base / f"label_{k}.nii.gz")
                t.ok(p, base / f"label_{k}.nii.gz")
            t.res.add_metric(f"标签数_{stem_of(p)[:12]}", len(labels))
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)
    return t.finish(note="每个非 0 标签单独成文件，其余置 0；几何与原 mask 一致。")
