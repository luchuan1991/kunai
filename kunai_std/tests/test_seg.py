"""分割流水线的可离线验证部分：指标、后处理、切片筛选、数据配对。

torch 部分（U-Net/训练/推理）在本机无法验证，测试里显式跳过并说明原因；
服务器装好 torch_npu 后跑 `python -m kunai_std.tests.run_all` 会自动纳入。

数值校验不用"跑通即通过"：
- Dice 完全重合=1、完全不相交=0（定义直接可算）
- HD95：同一球体平移 2 体素 → 表面距离恒为 2 mm，HD95 必须等于 2
"""
from __future__ import annotations

import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

import kunai_std as ks

ROOT = Path(__file__).resolve().parents[2]


def _ball(n: int = 32, r: float = 8.0, center=None):
    c = center or (n // 2, n // 2, n // 2)
    zz, yy, xx = np.meshgrid(np.arange(n), np.arange(n), np.arange(n), indexing="ij")
    return ((xx - c[0]) ** 2 + (yy - c[1]) ** 2 + (zz - c[2]) ** 2) <= r ** 2


def test_dice_iou_definitions():
    a = np.zeros((10, 10, 10), dtype=bool)
    a[2:6, 2:6, 2:6] = True
    assert ks.dl.dice(a, a) == 1.0
    assert ks.dl.iou(a, a) == 1.0

    b = np.zeros_like(a)
    b[7:9, 7:9, 7:9] = True
    assert ks.dl.dice(a, b) == 0.0
    assert ks.dl.iou(a, b) == 0.0

    empty = np.zeros_like(a)
    assert ks.dl.dice(empty, empty) == 1.0        # 空对空视为一致
    assert ks.dl.dice(empty, a) == 0.0

    # 半重叠：A 是 4×4×4=64，B 取 A 的一半 + 外扩同等体积 → Dice=0.5
    half = np.zeros_like(a)
    half[2:6, 2:6, 2:4] = True                    # 32 体素
    other = np.zeros_like(a)
    other[2:6, 2:6, 2:4] = True                   # 相同 32
    other[6:8, 6:8, 6:8] = True                   # 另加 8 → 40
    d = ks.dl.dice(half, other)
    assert abs(d - 2 * 32 / (32 + 40)) < 1e-9


def test_hausdorff95_shift_by_two_voxels():
    a = _ball(32, 8.0)
    b = np.zeros_like(a)
    b[:, :, :] = np.roll(a, 2, axis=2)            # 沿 z 平移 2 体素
    hd = ks.dl.hausdorff95(a, b, spacing=(1.0, 1.0, 1.0))
    assert 1.9 <= hd <= 2.1, hd

    hd_same = ks.dl.hausdorff95(a, a.copy(), spacing=(1.0, 1.0, 1.0))
    assert hd_same == 0.0

    # spacing 0.5 → 同样 2 体素位移 = 1 mm
    hd_half = ks.dl.hausdorff95(a, b, spacing=(0.5, 0.5, 0.5))
    assert 0.9 <= hd_half <= 1.1, hd_half

    assert np.isnan(ks.dl.hausdorff95(a, np.zeros_like(a)))


def test_postprocess_removes_specks_and_fills_holes():
    m = np.zeros((30, 30, 30), dtype=bool)
    m[5:20, 5:20, 5:20] = True
    m[10:14, 10:14, 10:14] = False                # 内部空洞
    m[27, 27, 27] = True                          # 孤立噪点
    out = ks.dl.postprocess(m, keep_largest=True, fill=True)
    assert out[27, 27, 27] == False               # 噪点被去掉
    assert out[12, 12, 12] == True                # 洞被填上
    assert int(out.sum()) == 15 ** 3

    small = ks.dl.postprocess(m, min_size=10 ** 6)
    assert small.sum() == 0                       # 小于最小体积 → 全清空


def test_foreground_slices_last_axis_and_margin():
    m = np.zeros((20, 20, 40), dtype=np.uint8)
    m[5:10, 5:10, 18:22] = 1                      # 层在最后一维
    idx = ks.dl.foreground_slices(m, margin=2)
    assert idx[0] == 16 and idx[-1] == 23         # 18-2 .. 21+2
    assert ks.dl.foreground_slices(m, margin=0) == [18, 19, 20, 21]
    assert ks.dl.foreground_slices(np.zeros_like(m)) == []

    # 传 axis=0 时沿第一维（x）切，前景占据 x=5..9，与 axis=-1 结果不同
    assert ks.dl.foreground_slices(m, margin=0, axis=0) == [5, 6, 7, 8, 9]


def test_case_metrics_probability_input():
    a = _ball(24, 6.0)
    prob = a.astype(np.float32) * 0.9
    m = ks.dl.case_metrics(prob, a, spacing=(1, 1, 1))
    assert m["dice"] == 1.0 and m["hd95"] == 0.0
    assert m["pred_voxels"] == m["gt_voxels"]


def test_prepare_cases_pairs_and_counts():
    from kunai_std.radiomics.datasets import Volume, write_nifti

    tmp = Path(tempfile.mkdtemp(prefix="kunai_seg_"))
    (tmp / "images").mkdir()
    (tmp / "masks").mkdir()
    rng = np.random.default_rng(0)
    for i in range(3):
        img = rng.normal(0, 1, (24, 24, 16)).astype(np.float32)
        msk = np.zeros((24, 24, 16), dtype=np.uint8)
        msk[8:14, 8:14, 6 + i:9 + i] = 1
        write_nifti(Volume(img, (1.0, 1.0, 1.0)), tmp / "images" / f"c{i}.nii.gz",
                    dtype=np.float32)
        write_nifti(Volume(msk, (1.0, 1.0, 1.0)), tmp / "masks" / f"c{i}.nii.gz",
                    dtype=np.uint8)

    df = ks.dl.prepare_cases(tmp, slice_margin=2)
    assert len(df) == 3
    assert (df["shape_match"]).all()
    assert df["total_slices"].iloc[0] == 16
    assert (df["fg_slices"] > 0).all()
    assert (df["gt_voxels"] > 0).all()

    # 多一个只有影像的病例 → 默认报错，strict=False 时忽略
    write_nifti(Volume(np.zeros((24, 24, 16), np.float32), (1.0, 1.0, 1.0)),
                tmp / "images" / "orphan.nii.gz", dtype=np.float32)
    try:
        ks.dl.prepare_cases(tmp)
    except ValueError as exc:
        assert "不配对" in str(exc)
    else:
        raise AssertionError("影像与掩膜不配对时应报错")
    assert len(ks.dl.prepare_cases(tmp, slice_margin=2, strict=False)) == 3


def test_segmentation_needs_torch_clearly():
    """没有 torch 时必须给出可执行的提示，而不是 ImportError 堆栈。"""
    try:
        import torch  # noqa: F401
    except Exception:
        try:
            ks.dl.build_unet()
        except RuntimeError as exc:
            msg = str(exc)
            assert "torch_npu" in msg or "PyTorch" in msg
        else:
            raise AssertionError("无 torch 时应抛 RuntimeError")
    else:
        model = ks.dl.build_unet(base=8, depth=2)
        n = sum(p.numel() for p in model.parameters())
        assert n > 0
