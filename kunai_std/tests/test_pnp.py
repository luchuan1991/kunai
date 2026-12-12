"""即插即用模块的形状 / 数值校验。

原则：**跑通不算通过，形状与数值都要对**。每个模块都要回答三个问题：
输入输出是否同形状（能不能"即插即用"）、是否真的改变了特征（不是恒等空转）、
初始化是否破坏预训练权重（恒等初始化）。

无 torch 的环境自动跳过 torch 用例（用 ``unittest.SkipTest``，``run_all`` 会记 SKIP 而不是 FAIL）。
"""
from __future__ import annotations

import unittest

import numpy as np

import kunai_std as ks
from kunai_std.dl import pnp

EXPECTED_KEYS = {
    "gam", "stn", "se", "odconv", "fan", "ca", "asff",
    "cednet", "simam", "triplet", "sqr", "medaugment", "sansaw",
}


def _torch():
    try:
        import torch
    except ImportError:
        raise unittest.SkipTest("未安装 torch，跳过张量用例") from None
    return torch


# ---------------------------------------------------------------------------
# 清单与注册表（无 torch 也能跑）
# ---------------------------------------------------------------------------
def test_pnp_catalog():
    specs = pnp.list_modules()
    assert len(specs) == 13, f"清单应有 13 个模块，实际 {len(specs)}"
    assert {s.key for s in specs} == EXPECTED_KEYS
    for s in specs:
        assert s.paper and s.code, f"{s.key} 缺论文或源码出处"
        assert s.assembly in {"挂卷积后", "替换卷积", "前置", "替换 neck",
                              "接检测头", "接 dataloader", "挂分割瓶颈"}
    # 注意力子集必须是全集的子集
    assert set(pnp.ATTENTION_KEYS) <= EXPECTED_KEYS


def test_pnp_table():
    df = pnp.table()
    assert len(df) == 13
    assert {"key", "模块", "论文", "装配"} <= set(df.columns)
    # 两处已更正的命名必须落在文档里，避免二手清单继续传播
    assert "CEDNet" in df.loc[df["key"] == "cednet", "模块"].item()
    assert "非 CFNet" in df.loc[df["key"] == "cednet", "论文"].item()


def test_pnp_unknown_key():
    try:
        pnp.get("not_a_module", channels=8)
    except KeyError as exc:
        assert "未知模块" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("非法 key 应当抛 KeyError")


# ---------------------------------------------------------------------------
# 注意力：形状不变 + 确实起作用
# ---------------------------------------------------------------------------
def test_pnp_attention_shapes():
    torch = _torch()
    x = torch.randn(2, 16, 12, 12)
    for key in pnp.ATTENTION_KEYS:
        m = pnp.get(key, channels=16).eval()
        with torch.no_grad():
            y = m(x)
        assert y.shape == x.shape, f"{key} 改变了形状：{tuple(y.shape)}"
        assert torch.isfinite(y).all(), f"{key} 输出了 NaN/Inf"
        assert not torch.allclose(y, x), f"{key} 是恒等映射，没起作用"


def test_pnp_simam_zero_params():
    _torch()
    m = pnp.get("simam")
    assert sum(p.numel() for p in m.parameters()) == 0


def test_pnp_fan_head_divisible():
    _torch()
    m = pnp.get("fan", channels=12, num_heads=8)  # 12 不能被 8 整除 → 自动降头数
    assert 12 % m.heads == 0 and m.heads >= 1


# ---------------------------------------------------------------------------
# STN / ODConv：初始化必须不破坏原网络
# ---------------------------------------------------------------------------
def test_pnp_stn_identity_at_init():
    torch = _torch()
    stn = pnp.get("stn", channels=1).eval()
    x = torch.randn(3, 1, 24, 24)
    with torch.no_grad():
        y = stn(x)
    assert y.shape == x.shape
    assert torch.allclose(y, x, atol=1e-4), "STN 初始化不是恒等变换"


def test_pnp_stn_projective():
    torch = _torch()
    stn = pnp.get("stn", channels=2, mode="projective").eval()
    x = torch.randn(1, 2, 16, 16)
    with torch.no_grad():
        y = stn(x)
    assert y.shape == x.shape and torch.isfinite(y).all()


def test_pnp_odconv_identity_at_init():
    torch = _torch()
    from kunai_std.dl.pnp.conv import odconv_from_conv

    conv = torch.nn.Conv2d(8, 12, 3, padding=1)
    od = odconv_from_conv(conv, kernel_num=4).eval()
    x = torch.randn(2, 8, 10, 10)
    with torch.no_grad():
        y_ref = conv(x)
        y_od = od(x)
    assert y_od.shape == y_ref.shape
    assert torch.allclose(y_od, y_ref, atol=1e-4), "ODConv 初始化偏离原卷积（预训练权重会被破坏）"
    # 参数量 ≈ 标准卷积 × kernel_num
    base = conv.weight.numel()
    assert od.weight.numel() == base * 4


def test_pnp_odconv_attention_sharpens():
    torch = _torch()
    od = pnp.get("odconv", channels=8, out_channels=8, kernel_size=3, padding=1)
    # 打破零点初始化，模拟训练后（不同核被区分开）
    with torch.no_grad():
        torch.nn.init.normal_(od.weight, std=0.1)
        torch.nn.init.normal_(od.fc_out.weight, std=0.05)
    x = torch.randn(4, 8, 8, 8)
    y = od(x)
    assert y.shape == (4, 8, 8, 8) and torch.isfinite(y).all()


# ---------------------------------------------------------------------------
# 多尺度融合
# ---------------------------------------------------------------------------
def _pyramid(torch):
    return [torch.randn(2, 32, 16, 16), torch.randn(2, 64, 8, 8), torch.randn(2, 128, 4, 4)]


def test_pnp_asff():
    torch = _torch()
    feats = _pyramid(torch)
    m = pnp.get("asff", in_channels=[32, 64, 128], out_channels=32).eval()
    with torch.no_grad():
        y = m(feats)
    assert y.shape == (2, 32, 16, 16), f"ASFF 输出应回到参考尺度，实际 {tuple(y.shape)}"
    assert torch.isfinite(y).all()


def test_pnp_cedfusion():
    torch = _torch()
    feats = _pyramid(torch)
    m = pnp.get("cednet", in_channels=[32, 64, 128], out_channels=24).eval()
    with torch.no_grad():
        outs = m(feats)
    assert len(outs) == 3, "CEDNet 式级联融合每级都应输出"
    sizes = [(2, 24, 16, 16), (2, 24, 8, 8), (2, 24, 4, 4)]
    for o, s in zip(outs, sizes, strict=True):
        assert o.shape == s, f"层级输出尺寸不符：{tuple(o.shape)} != {s}"


# ---------------------------------------------------------------------------
# SQR / MedAugment / SAN-SAW
# ---------------------------------------------------------------------------
def test_pnp_sqr():
    torch = _torch()
    qs = [torch.randn(2, 6, 16) for _ in range(4)]
    m = pnp.get("sqr", dim=16).eval()
    with torch.no_grad():
        final, stages = m(qs)
    assert final.shape == (2, 6, 16)
    assert len(stages) == 4, "每层都应产生监督目标"


def test_pnp_sqr_add_mode():
    torch = _torch()
    qs = [torch.randn(1, 4, 8) for _ in range(3)]
    m = pnp.get("sqr", dim=8, fusion="add").eval()
    with torch.no_grad():
        final, _ = m(qs)
    assert final.shape == (1, 4, 8)


def test_pnp_medaugment():
    torch = _torch()
    aug = pnp.get("medaugment")
    x = torch.rand(4, 1, 32, 32)
    y = aug(x)
    assert y.shape == x.shape
    assert float(y.min()) >= 0.0 and float(y.max()) <= 1.0, "增强后应仍在 [0,1]"
    assert not torch.allclose(y, x), "增强没有生效"
    single = aug(torch.rand(1, 24, 24))               # 支持 (C,H,W)
    assert single.shape == (1, 24, 24)


def test_pnp_sansaw():
    torch = _torch()
    feat = torch.randn(2, 16, 8, 8)
    prob = torch.softmax(torch.randn(2, 3, 8, 8), dim=1)
    san = pnp.get("sansaw", channels=3, use_whitening=False).eval()
    saw = pnp.get("sansaw", channels=3).eval()
    with torch.no_grad():
        y1 = san(feat, prob)
        y2 = saw(feat, prob)
    for y in (y1, y2):
        assert y.shape == feat.shape
        assert torch.isfinite(y).all(), "SAN/SAW 出现 NaN（协方差正则不足）"


# ---------------------------------------------------------------------------
# 装配：注入 → 前向 → state_dict 复现
# ---------------------------------------------------------------------------
def test_pnp_inject_attention():
    torch = _torch()
    from kunai_std.dl.models import build_model

    model = build_model("resnet18", num_classes=2, in_channels=1, attn="ca")
    info = ks.dl.pnp.describe(model)
    assert info["attention_convs"] > 0, "没有卷积被注入 CA"
    with torch.no_grad():
        y = model(torch.randn(2, 1, 32, 32))
    assert y.shape == (2, 2)


def test_pnp_inject_reproducible_state_dict():
    torch = _torch()
    from kunai_std.dl.models import build_model

    m1 = build_model("resnet18", num_classes=2, in_channels=1, attn="se").eval()
    m2 = build_model("resnet18", num_classes=2, in_channels=1, attn="se").eval()
    m2.load_state_dict(m1.state_dict())  # 装配配置一致 → 键必须完全一致
    x = torch.randn(2, 1, 32, 32)        # batch>1：BN 在 train 模式下不接受 batch=1
    with torch.no_grad():
        assert torch.allclose(m1(x), m2(x), atol=1e-6), "同一装配配置下 state_dict 不可复现"


def test_pnp_inject_stn_and_odconv():
    torch = _torch()
    from kunai_std.dl.pnp.inject import enhance_model

    net = torch.nn.Sequential(
        torch.nn.Conv2d(1, 16, 3, padding=1), torch.nn.ReLU(),
        torch.nn.Conv2d(16, 32, 3, padding=1), torch.nn.ReLU(),
        torch.nn.AdaptiveAvgPool2d(1), torch.nn.Flatten(), torch.nn.Linear(32, 2),
    )
    net = enhance_model(net, stn=True, conv="odconv", in_channels=1, kernel_num=2)
    info = ks.dl.pnp.describe(net)
    assert info["stn"] == 1 and info["odconv"] >= 1
    with torch.no_grad():
        y = net(torch.randn(2, 1, 16, 16))
    assert y.shape == (2, 2)


# ---------------------------------------------------------------------------
# ML 侧：多视图自适应融合（ASFF 思想的表格版）
# ---------------------------------------------------------------------------
def test_ml_fuse_views():
    rng = np.random.default_rng(7)
    y = rng.integers(0, 2, 240)
    strong = np.clip(0.5 + 0.28 * (y - 0.5) + rng.normal(0, 0.08, 240), 0, 1)
    weak = np.clip(0.5 + 0.10 * (y - 0.5) + rng.normal(0, 0.25, 240), 0, 1)

    out = ks.ml.fuse_views(y, {"影像组学": strong, "临床": weak})
    w = out["weights"].set_index("视图")["权重"]
    assert abs(float(w.sum()) - 1.0) < 1e-3, "权重未归一化"
    assert w["影像组学"] > w["临床"], "强视图应获得更高权重"
    assert out["auc_ref"] >= ks.ml.metrics(y, weak)["auc"], "融合不应差于最弱视图"


def test_ml_fuse_views_missing_weight():
    rng = np.random.default_rng(1)
    y = rng.integers(0, 2, 60)
    s = np.clip(0.5 + 0.2 * (y - 0.5), 0, 1)
    try:
        ks.ml.fuse_scores({"a": s}, {"b": 1.0})
    except KeyError as exc:
        assert "缺这些视图" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("视图与权重不匹配时应抛 KeyError")
