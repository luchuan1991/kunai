"""Grad-CAM 定位指标的判别力与"分辨率陷阱"。

为什么需要这些测试
------------------
叠加图"看着挺准"极不可靠。真正能回答"模型看的是不是病灶"的是**能量富集倍数**
（落在病灶内的热力比例 ÷ 病灶面积占比）：1.0 就等于随机撒点。

更隐蔽的陷阱是分辨率：Grad-CAM 的分辨率上限是最后特征图的尺寸。ResNet18 下采样 32 倍，
输入 64 时特征图只有 2×2 —— 插值回原图就是四块色块，但图看起来"有热力"。
实测同一模型：64 输入能量富集 0.92（随机），224 输入 2.34、top-10% 富集 9.6。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from kunai_std.dl.gradcam import (  # noqa: E402
    GradCAM,
    _load_cam_mask,
    gradcam,
    localization_metrics,
)


def _mask(h=32, w=32, y0=12, y1=20, x0=12, x1=20):
    m = np.zeros((h, w), dtype=bool)
    m[y0:y1, x0:x1] = True
    return m


def _skip_without_torchvision(backbone: str) -> None:
    """本组用例断言的"特征图 2×2 / 7×7"是 **ResNet18（下采样 32 倍）** 的固有权值。

    没装 torchvision 时 ``build_model`` 会降级成内置 ``_small_cnn``（下采样 8 倍），
    输入 64 得到 8×8——热力图其实可用，此时断言"必须告警"反而是错的。
    这种"环境缺依赖导致测试前提不成立"的情况要 skip 并说清原因，
    不能靠改断言把测试变成永远成立的空话。
    """
    import importlib.util

    if importlib.util.find_spec("torchvision") is None:
        pytest.skip(f"未安装 torchvision，{backbone} 不可用"
                    "（会降级为 _small_cnn，下采样 8 倍，特征图过小的前提不成立）")


def test_random_heatmap_has_enrichment_near_one():
    """均匀热力 = 随机撒点：富集倍数必须≈1，不能因为病灶小就判"没定位"。"""
    m = _mask()
    cam = np.ones((32, 32))
    loc = localization_metrics(cam, m)
    assert abs(loc["energy_enrichment"] - 1.0) < 1e-6
    # 均匀热力下 top-k 等于随便挑 k 个像素，精确率没有意义（不应期待≈面积占比）
    assert 0.0 <= loc["top_precision"] <= 1.0
    # 全图都 ≥0.5 → IoU 退化为"病灶面积占比"（交集=病灶，并集=全图）
    assert abs(loc["cam_iou"] - m.mean()) < 1e-6


def test_heatmap_on_lesion_has_high_enrichment():
    m = _mask()
    cam = m.astype(float) * 10 + 0.01          # 热力几乎全落在病灶内
    loc = localization_metrics(cam, m)
    assert loc["energy_enrichment"] > 10
    # top-10% 有 102 个像素，而病灶只有 64 个 → 精确率上限 64/102
    assert loc["top_precision"] > 0.6
    assert loc["top_enrichment"] > 5
    assert loc["peak_in_mask"] is True
    assert loc["cam_iou"] > 0.8


def test_heatmap_away_from_lesion_is_penalized():
    m = _mask()
    cam = np.zeros((32, 32))
    cam[0:6, 0:6] = 1.0                        # 热力跑到角落
    loc = localization_metrics(cam, m)
    assert loc["energy_enrichment"] < 0.05
    assert loc["peak_in_mask"] is False


def test_peak_is_brittle_but_enrichment_is_not():
    """峰值是单像素判据：最大点挪一格就变 False，但富集倍数几乎不变。"""
    m = _mask()
    cam = m.astype(float) * 5
    cam[19, 19] = 6.0                           # 峰值在病灶内
    ok = localization_metrics(cam, m)
    cam2 = cam.copy()
    cam2[19, 19], cam2[19, 20] = 5.0, 6.0       # 峰值挪到病灶外一格
    bad = localization_metrics(cam2, m)
    assert ok["peak_in_mask"] is True and bad["peak_in_mask"] is False
    rel = abs(ok["energy_enrichment"] - bad["energy_enrichment"]) / ok["energy_enrichment"]
    assert rel < 0.03, "峰值挪一格对富集倍数的影响应小于 3%"


def test_shape_mismatch_rejected():
    with pytest.raises(ValueError, match="尺寸不一致"):
        localization_metrics(np.zeros((16, 16)), _mask(32, 32))


def test_load_mask_png_and_resize(tmp_path):
    m = (_mask(64, 64, 20, 40, 20, 40).astype(np.uint8) * 255)
    p = tmp_path / "m.png"
    Image.fromarray(m, "L").save(p)
    out = _load_cam_mask(p, (32, 32))
    assert out.shape == (32, 32)
    assert out.any()


def test_load_mask_missing_file():
    with pytest.raises(ValueError, match="掩膜文件不存在"):
        _load_cam_mask("data/没有这个掩膜.png", (32, 32))


def test_gradcam_warns_when_feature_map_too_small(tmp_path):
    """输入 64 + resnet18 → 特征图 2×2，必须告警，否则用户会把四块色块当定位。"""
    _skip_without_torchvision("resnet18")
    import torch

    from kunai_std.dl.models import build_model

    model = build_model("resnet18", num_classes=2, in_channels=1)
    ckpt = tmp_path / "best.pth"
    torch.save({"model": model.state_dict(), "classes": ["正常", "病灶"],
                "backbone": "resnet18", "in_channels": 1, "size": 64,
                "attn": None, "attn_every": 1, "conv": None, "stn": False}, ckpt)
    img = tmp_path / "a.png"
    Image.fromarray(np.random.default_rng(0).integers(0, 255, (64, 64), dtype=np.uint8),
                    "L").save(img)

    res = gradcam(str(ckpt), str(img), device="cpu")
    assert res.metrics["feature_map"] == "2×2"
    assert any("特征图" in (w or "") for w in res.warnings), res.warnings

    res2 = gradcam(str(ckpt), str(img), device="cpu", size=224)
    assert res2.metrics["feature_map"] == "7×7"
    assert not [w for w in (res2.warnings or []) if "特征图" in (w or "")]


def test_gradcam_with_mask_reports_enrichment(tmp_path):
    torch = pytest.importorskip("torch", reason="未安装 torch（dl 组），跳过")

    from kunai_std.dl.models import build_model

    model = build_model("resnet18", num_classes=2, in_channels=1)
    ckpt = tmp_path / "best.pth"
    torch.save({"model": model.state_dict(), "classes": ["正常", "病灶"],
                "backbone": "resnet18", "in_channels": 1, "size": 64,
                "attn": None, "attn_every": 1, "conv": None, "stn": False}, ckpt)
    rng = np.random.default_rng(1)
    img = tmp_path / "a.png"
    Image.fromarray(rng.integers(0, 255, (64, 64), dtype=np.uint8), "L").save(img)
    msk = tmp_path / "m.png"
    m = np.zeros((64, 64), dtype=np.uint8)
    m[24:40, 24:40] = 255
    Image.fromarray(m, "L").save(msk)

    res = gradcam(str(ckpt), str(img), device="cpu", mask=str(msk), size=224)
    m2 = res.metrics
    assert "energy_enrichment" in m2 and "top_enrichment" in m2
    assert "localization" in res.tables
    assert any("定位评价" in t for t in res.text)
