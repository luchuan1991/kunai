"""影像组学（HuangSir 迁移）测试：解析可验证的量 + 端到端流水线。

数值测试的锚点
--------------
合成球体半径 r、体素 1mm³，理论体积 ``4/3πr³``。体素化会有偏差：
* 体积偏高约 1–4%（边界体素被计入）
* 表面积偏高更多（阶梯效应），因此球形度低于解析值 1.0

所以断言用"范围"而不是"等于"，并把偏差写进文档（避免有人拿它和 pyradiomics 对数值）。
"""
from __future__ import annotations

import math
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import kunai_std as ks  # noqa: E402
from kunai_std.examples import make_radiomics_phantom as gen  # noqa: E402


def _tmp_run():
    cfg = ks.KuaiConfig(out_dir=Path(tempfile.mkdtemp(prefix="kunai_rx_")))
    ks.reset(cfg)


def _case(radius=10.0, seed=7):
    return gen.make_case(seed=seed, radius_mm=radius)


def test_nifti_roundtrip():
    _tmp_run()
    img, msk = _case()
    d = Path(tempfile.mkdtemp(prefix="kunai_nii_"))
    p = ks.radiomics.write_nifti(img, d / "img.nii.gz", dtype=np.float32)
    q = ks.radiomics.write_nifti(msk, d / "mask.nii.gz", dtype="int16")
    back = ks.radiomics.read_nifti(p)
    back_m = ks.radiomics.read_nifti(q)
    assert back.shape == img.shape
    assert np.allclose(back.spacing, img.spacing)
    assert np.allclose(back.data, img.data, atol=1e-4)
    assert back_m.data.dtype.kind in "iu"
    assert int(back_m.data.sum()) == int(msk.data.sum())


def test_shape_features_match_analytic():
    _tmp_run()
    r = 10.0
    img, msk = _case(radius=r)
    f = ks.radiomics.extract_case(img, msk)
    vol = f["original_shape_VoxelVolume"]
    theo = 4 / 3 * math.pi * r**3
    assert abs(vol - theo) / theo < 0.06, (vol, theo)      # 体素化偏差 <6%
    assert 0.5 < f["original_shape_Sphericity"] <= 1.0      # 阶梯效应导致 <1
    assert f["original_shape_Maximum3DDiameter"] >= 2 * r * 0.9
    assert f["original_shape_VoxelCount"] == int(msk.data.sum())


def test_first_order_and_glcm_sane():
    _tmp_run()
    img, msk = _case()
    f = ks.radiomics.extract_case(img, msk)
    assert 60 < f["original_firstorder_Mean"] < 110           # 球内 80，结节 140
    assert f["original_firstorder_Entropy"] > 1.0              # 有异质性
    assert 0 <= f["original_firstorder_Uniformity"] <= 1
    assert f["original_glcm_Contrast"] > 0
    assert "original_glcm_JointEntropy" in f
    assert len([k for k in f if k.startswith("original_")]) > 45


def test_roi_regions_and_habitat():
    _tmp_run()
    img, msk = _case()
    regions = ks.radiomics.multi_region(msk.data, msk.spacing, rings=(3.0, 5.0))
    assert set(regions) == {"tumor", "ring_3", "ring_5"}
    assert regions["ring_3"].sum() > 0 and regions["ring_5"].sum() > 0
    assert not (regions["tumor"] & regions["ring_3"]).any()   # 互斥
    _, stats = ks.radiomics.habitat_partition(img, regions["tumor"], k=3)
    total = sum(h["fraction"] for h in stats["habitats"])
    assert abs(total - 1.0) < 1e-6
    assert len(stats["habitats"]) == 3


def test_preprocess_resample_keeps_mask_integer():
    _tmp_run()
    img, msk = _case()
    img2, msk2 = ks.radiomics.preprocess_case(img, msk, target_spacing=(2.0, 2.0, 2.0))
    assert np.allclose(img2.spacing, (2.0, 2.0, 2.0))
    assert msk2.data.shape == img2.data.shape
    assert set(np.unique(msk2.data)).issubset({0, 1})
    assert msk2.data.sum() < msk.data.sum()  # 2mm 体素 → 体素数减少


def test_pipeline_end_to_end():
    _tmp_run()
    data = Path(tempfile.mkdtemp(prefix="kunai_rxdata_"))
    old = sys.argv
    sys.argv = ["gen", "--out", str(data), "--n", "40"]
    try:
        gen.main()
    finally:
        sys.argv = old

    cfg = ks.radiomics.RadiomicsConfig(
        root=str(data), clinical=str(data / "clinical.csv"),
        outcome="label", model="logit_np", max_features=8,
    )
    res = ks.radiomics.run_pipeline(cfg)
    assert res.metrics["n_features"] > 40
    assert res.metrics["engine"] == "builtin"
    assert (res.run.dir / "step1_features" / "features.csv").is_file()
    assert (res.run.dir / "step2_table" / "feature_table.csv").is_file()
    assert Path(res.metrics["report"]).is_file()
    assert res.metrics.get("test_auc") is not None


def test_parity_ledger():
    cov = ks.radiomics.coverage()
    assert cov["total"] == 212
    assert cov["usable_of_implemented"] >= 0.8
    md = ks.radiomics.write_markdown(Path(tempfile.mkdtemp()) / "PARITY.md")
    text = md.read_text(encoding="utf-8")
    assert "HuangSir 功能迁移对照表" in text and "传统影像主流程" in text


def test_cli_radiomics_helpers():
    _tmp_run()
    from kunai_std.cli import main

    assert main(["radiomics", "parity"]) == 0
