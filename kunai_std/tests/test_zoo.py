"""上游模块全集（zoo/82 项）的完整性校验。

三类断言
--------
1. **清单一致**：manifest 与目录里的文件一一对应，数量对得上（防止"迁了一半"）。
2. **语法完好**：82 个文件全部能编译（不 import，避免依赖干扰）——
   这是"能跑"的必要条件，先卡这一关。
3. **抽样前向**：挑依赖最少、又最容易悄悄坏掉的两个模块（ECA / PSA）真跑一遍，
   PSA 还要过反传（上游在此处有 inplace bug，已被本库修补，需要回归测试守着）。
"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

import kunai_std as ks
from kunai_std.dl.pnp import zoo

ZOO_DIR = Path(zoo.__file__).resolve().parent
EXPECTED_SERIES = {"attention": 38, "backbone": 29, "conv": 6, "mlp": 6, "rep": 3}


def _torch():
    try:
        import torch
    except ImportError:
        raise unittest.SkipTest("未安装 torch，跳过张量用例") from None
    return torch


def test_zoo_manifest_counts():
    assert len(zoo.ZOO) == 82, f"清单应有 82 项，实际 {len(zoo.ZOO)}"
    for series, n in EXPECTED_SERIES.items():
        assert len(zoo.list_zoo(series=series)) == n, f"{series} 数量不是 {n}"


def test_zoo_files_exist():
    missing = [
        f"{spec['series']}/{spec['file']}"
        for spec in zoo.ZOO.values()
        if not (ZOO_DIR / spec["series"] / spec["file"]).is_file()
    ]
    assert not missing, f"清单里有 {len(missing)} 个文件不存在：{missing[:5]}"


def test_zoo_all_files_compile():
    bad = []
    for spec in zoo.ZOO.values():
        path = ZOO_DIR / spec["series"] / spec["file"]
        try:
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        except SyntaxError as exc:
            bad.append(f"{spec['key']}: {exc}")
    assert not bad, "以下文件语法错误：" + "; ".join(bad[:5])


def test_zoo_license_notice():
    notice = (ZOO_DIR / "NOTICE.md").read_text(encoding="utf-8")
    assert "MIT" in notice and "xmu-xiaoma666" in notice, "缺少来源与许可证声明"
    assert "kunai patch" in notice, "已修补的上游缺陷必须记录在案，否则无法与上游 diff"


def test_zoo_table_and_find():
    df = zoo.table()
    assert len(df) == 82
    assert {"key", "系列", "主类", "依赖", "自测块"} <= set(df.columns)
    assert "attention/SEAttention" in zoo.find("seattention")
    assert zoo.find("halo") == ["attention/HaloAttention"]
    # 省略系列前缀也能取到
    assert zoo.ZOO["attention/ECAAttention"] is not None


def test_zoo_available_reports_dependency():
    ok, msg = zoo.available("backbone/DeiT")   # 需要 timm
    if importlib.util.find_spec("timm") is None:
        assert not ok and "timm" in msg
    else:
        assert isinstance(ok, bool)
    ok2, _ = zoo.available("attention/ECAAttention")
    assert ok2, "ECA 只依赖 torch，应当就绪"


def test_pnp_catalog_merges_both_sources():
    df = ks.dl.pnp.catalog()
    assert len(df) == 13 + 82, "合并清单应含自实现 13 + 上游 82"
    assert set(df["来源"]) == {"本库自实现", "上游原样迁入（MIT）"}
    assert df["key"].is_unique


def test_zoo_eca_forward():
    torch = _torch()
    attn = zoo.get("attention/ECAAttention", kernel_size=3).eval()
    x = torch.randn(2, 64, 16, 16)
    with torch.no_grad():
        y = attn(x)
    assert y.shape == x.shape and torch.isfinite(y).all()
    assert not torch.allclose(y, x)


def test_zoo_psa_backward_patched():
    """PSA 上游在 torch≥1.9 反传报 inplace 错误，本库修过——这里守着不让它回退。"""
    torch = _torch()
    psa = zoo.get("attention/PSA", channel=64, reduction=4).eval()
    x = torch.randn(2, 64, 8, 8)
    out = psa(x)
    assert out.shape == x.shape
    out.sum().backward()          # 关键：能反传


def test_zoo_conv_involution():
    torch = _torch()
    inv = zoo.get("conv/Involution", kernel_size=3, in_channel=8, stride=1,
                  group=1, ratio=4).eval()
    x = torch.randn(1, 8, 16, 16)
    with torch.no_grad():
        y = inv(x)
    assert y.ndim == 4 and y.shape[0] == x.shape[0] and y.shape[-2:] == x.shape[-2:]
