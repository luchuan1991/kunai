"""
preprocess_multichannel.py —— sol25 数据预处理：3D CT (nii.gz + ROI mask) → 5 通道 npy。

「多通道万能图像融合 vs 2D」：对每一例 CT，用 ROI mask 定位肿瘤，
取肿瘤面积最大的 z 层为中心，取 z-2, z-1, z, z+1, z+2 共 5 个连续层作为 5 个通道
（越界层 clamp 到最近有效层），5 层共用同一 ROI bounding box 裁剪（保证空间对齐），
resize 到 224×224，逐层 min-max 归一化到 uint8 后堆叠保存为 `{stem}.npy`
（shape = (224, 224, 5)，与 sol8 的 (H, W, C) 约定一致）。

用法：
  python preprocess_multichannel.py
  python preprocess_multichannel.py --out-size 224 --margin 8
"""

# -*- coding: utf-8 -*-
def _KP(value):
    """把历史 kunai 绝对路径重写为当前仓库根下的路径。

    自包含实现：向上查找 kunai_paths.py 并委托其 legacy_to_current。
    找不到时原样返回，不改变原有行为。
    """
    try:
        import sys as _sys
        from pathlib import Path as _Path
        _here = _Path(__file__).resolve()
        for _p in [_here, *_here.parents]:
            if (_p / "kunai_paths.py").is_file():
                if str(_p) not in _sys.path:
                    _sys.path.insert(0, str(_p))
                from kunai_paths import legacy_to_current
                return legacy_to_current(value)
    except Exception:
        pass
    return value
import argparse
import os

import nibabel as nib
import numpy as np
import pandas as pd
from PIL import Image

DEFAULT_IMAGES = _KP("E:/kunai/data/imaging/CT/images")
DEFAULT_MASKS = _KP("E:/kunai/data/imaging/CT/masks")
DEFAULT_LABEL = _KP("E:/kunai/data/imaging/CT/label.csv")
DEFAULT_OUT = _KP("E:/kunai/data/imaging/CT/crop25d")


def _normalize_uint8(arr):
    arr = arr.astype(np.float32)
    lo, hi = float(np.min(arr)), float(np.max(arr))
    if hi - lo < 1e-6:
        return np.zeros_like(arr, dtype=np.uint8)
    return ((arr - lo) / (hi - lo) * 255.0).astype(np.uint8)


def _resize_uint8(u8, out_size):
    return np.asarray(
        Image.fromarray(u8, mode="L").resize((out_size, out_size), Image.BILINEAR),
        dtype=np.uint8)


def make_five_channel(img_3d, mask_3d, margin=8, out_size=224, n_ch=5):
    """返回 (out_size, out_size, n_ch) uint8 多通道图像。"""
    z_sums = mask_3d.sum(axis=(0, 1))
    z_center = int(np.argmax(z_sums))
    nz = mask_3d.shape[2]

    # 5 个连续层：z_center-2 .. z_center+2，越界 clamp
    half = n_ch // 2
    z_indices = [min(max(z_center + dz, 0), nz - 1)
                 for dz in range(-half, half + 1)]

    # 用中心层 mask 计算 bbox，所有通道共用
    m2d = mask_3d[:, :, z_center]
    ys, xs = np.nonzero(m2d)
    if len(xs) == 0:
        raise ValueError("empty mask")
    x0, x1 = int(xs.min()) - margin, int(xs.max()) + margin + 1
    y0, y1 = int(ys.min()) - margin, int(ys.max()) + margin + 1
    H, W = m2d.shape
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(W, x1), min(H, y1)
    if x1 - x0 < 16:
        cx = (x0 + x1) // 2
        x0, x1 = max(0, cx - 8), min(W, cx + 8)
    if y1 - y0 < 16:
        cy = (y0 + y1) // 2
        y0, y1 = max(0, cy - 8), min(H, cy + 8)

    channels = []
    for z in z_indices:
        ch = _resize_uint8(_normalize_uint8(img_3d[y0:y1, x0:x1, z]), out_size)
        channels.append(ch)
    return np.stack(channels, axis=-1)   # (out_size, out_size, n_ch)


def run(args):
    label = pd.read_csv(args.label)
    os.makedirs(args.out, exist_ok=True)

    rows, skipped = [], []
    for _, row in label.iterrows():
        fid = str(row["ID"])                      # 形如 0.nii.gz
        stem = fid.split(".")[0]                  # 0
        img_path = os.path.join(args.images, fid)
        msk_path = os.path.join(args.masks, fid)
        if not os.path.exists(img_path) or not os.path.exists(msk_path):
            skipped.append(fid)
            continue
        img = nib.load(img_path).get_fdata()
        msk = nib.load(msk_path).get_fdata()
        if int((msk > 0).sum()) == 0:
            skipped.append(fid + "(empty mask)")
            continue
        try:
            multi_ch = make_five_channel(img, msk, margin=args.margin,
                                         out_size=args.out_size, n_ch=args.n_ch)
        except Exception as e:
            skipped.append(f"{fid}({e})")
            continue
        out_name = f"{stem}.npy"
        np.save(os.path.join(args.out, out_name), multi_ch)
        rows.append([out_name, row["label"]])

    out_label = pd.DataFrame(rows, columns=["ID", "label"])
    out_label.to_csv(os.path.join(args.out, "label_25d.csv"), index=False)
    print(f"[multichannel] 成功 {len(rows)} 例，跳过 {len(skipped)} 例")
    if skipped:
        print("[multichannel] 跳过样本:", skipped[:10])
    print("[multichannel] 输出目录:", args.out)
    print("[multichannel] label 分布:", out_label["label"].value_counts().to_dict())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", default=DEFAULT_IMAGES)
    ap.add_argument("--masks", default=DEFAULT_MASKS)
    ap.add_argument("--label", default=DEFAULT_LABEL)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--margin", type=int, default=8)
    ap.add_argument("--out-size", type=int, default=224)
    ap.add_argument("--n-ch", type=int, default=5)
    run(ap.parse_args())
