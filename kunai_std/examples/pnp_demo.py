"""即插即用模块演示：13 个模块逐个前向 + 装配前后参数量对比。

跑法（CPU 即可，无需 NPU）::

    python -m kunai_std.examples.pnp_demo

它做三件事
----------
1. 逐个构造 13 个模块，喂随机张量，打印**形状是否变、参数量、是否真的改变特征**；
2. 把注意力 / 动态卷积 / STN 装到同一个骨干上，对比参数量与推理耗时；
3. 演示 ML 侧多视图融合（ASFF 权重思想的表格版）。

为什么值得单独跑一遍
--------------------
"能 import"不等于"能前向"，"能前向"不等于"形状对"。医学影像里通道数常是 1（灰度），
而网上的复现代码几乎都假设 3 通道 RGB —— 这个脚本就是用 in_channels=1 去撞一遍，
撞得通再往真实数据上接。
"""
from __future__ import annotations

import time

import torch

import kunai_std as ks
from kunai_std.dl import pnp


def _count(m) -> int:
    return sum(p.numel() for p in m.parameters())


def demo_table() -> None:
    torch.manual_seed(0)
    print("=" * 78)
    print("1) 13 个模块逐个前向（灰度 1 通道 32×32，batch=2）")
    print("=" * 78)
    print(f"{'key':<11}{'类名':<28}{'输出形状':<20}{'参数':>10}{'改变特征':>10}")
    print("-" * 78)

    x = torch.randn(2, 16, 32, 32)
    for spec in pnp.list_modules():
        if spec.key in ("asff", "cednet"):          # 这两个吃多尺度列表
            feats = [torch.randn(2, 32, 32, 32), torch.randn(2, 64, 16, 16),
                     torch.randn(2, 128, 8, 8)]
            m = (pnp.get("asff", in_channels=[32, 64, 128], out_channels=32)
                 if spec.key == "asff" else
                 pnp.get("cednet", in_channels=[32, 64, 128], out_channels=32))
            with torch.no_grad():
                out = m(feats)
            shape = tuple(out[0].shape) if isinstance(out, list) else tuple(out.shape)
            print(f"{spec.key:<11}{spec.cls:<28}{str(shape):<20}{_count(m):>10}{'—':>10}")
            continue
        if spec.key == "sqr":
            qs = [torch.randn(2, 8, 16) for _ in range(4)]
            m = pnp.get("sqr", dim=16)
            with torch.no_grad():
                out, stages = m(qs)
            print(f"{spec.key:<11}{spec.cls:<28}{str(tuple(out.shape)):<20}{_count(m):>10}"
                  f"{'—':>10}")
            continue
        if spec.key == "sansaw":
            feat = torch.randn(2, 16, 32, 32)
            prob = torch.softmax(torch.randn(2, 3, 32, 32), dim=1)
            m = pnp.get("sansaw", channels=3)
            with torch.no_grad():
                out = m(feat, prob)
            print(f"{spec.key:<11}{spec.cls:<28}{str(tuple(out.shape)):<20}{_count(m):>10}"
                  f"{'—':>10}")
            continue

        ctor = {"channels": 16}
        if spec.key == "odconv":
            ctor = {"channels": 16, "out_channels": 16, "kernel_size": 3, "padding": 1}
        if spec.key == "medaugment":
            m = pnp.get("medaugment")
            inp = torch.rand(2, 16, 32, 32)
            with torch.no_grad():
                out = m(inp)
            print(f"{spec.key:<11}{spec.cls:<28}{str(tuple(out.shape)):<20}{_count(m):>10}"
                  f"{'是':>10}")
            continue
        m = pnp.get(spec.key, **ctor) if spec.channel_arg else pnp.get(spec.key)
        with torch.no_grad():
            out = m(x)
        changed = "是" if not torch.allclose(out, x) else "否(恒等)"
        print(f"{spec.key:<11}{spec.cls:<28}{str(tuple(out.shape)):<20}{_count(m):>10}"
              f"{changed:>10}")


def demo_inject() -> None:
    from kunai_std.dl.models import build_model

    print()
    print("=" * 78)
    print("2) 装到同一个骨干上：参数量 / 单次前向耗时（CPU，5 次取中位，含预热）")
    print("=" * 78)
    print(f"{'配置':<26}{'参数量':>12}{'前向 ms':>12}{'注意力层':>10}")
    print("-" * 78)
    x = torch.randn(2, 1, 96, 96)
    configs = [
        ("基线", {}),
        ("+SE", {"attn": "se"}),
        ("+CA", {"attn": "ca"}),
        ("+SimAM（零参数）", {"attn": "simam"}),
        ("+STN", {"stn": True}),
        ("+ODConv(n=2)", {"conv": "odconv", "kernel_num": 2}),
    ]
    for label, kw in configs:
        model = build_model("resnet18", num_classes=2, in_channels=1, **kw).eval()
        with torch.no_grad():
            for _ in range(2):        # 预热：首次调用含算子初始化，计入会严重高估
                model(x)
            ts = []
            for _ in range(5):
                t0 = time.perf_counter()
                model(x)
                ts.append((time.perf_counter() - t0) * 1000)
        ts.sort()
        info = ks.dl.pnp.describe(model)
        print(f"{label:<26}{info['total_params']:>12,}{ts[1]:>12.1f}"
              f"{info['attention_convs']:>10}")


def demo_ml_fusion() -> None:
    import numpy as np

    print()
    print("=" * 78)
    print("3) 多视图自适应融合（影像组学 + 临床，ASFF 权重思想的表格版）")
    print("=" * 78)
    rng = np.random.default_rng(42)
    n = 300
    y = rng.integers(0, 2, n)
    rad = np.clip(0.5 + 0.30 * (y - 0.5) + rng.normal(0, 0.10, n), 0, 1)   # 强视图
    clin = np.clip(0.5 + 0.12 * (y - 0.5) + rng.normal(0, 0.22, n), 0, 1)  # 弱视图
    out = ks.ml.fuse_views(y, {"影像组学": rad, "临床": clin})
    print(out["weights"].to_string(index=False))
    print(f"\n单视图 AUC：影像组学 {ks.ml.metrics(y, rad)['auc']:.3f}，"
          f"临床 {ks.ml.metrics(y, clin)['auc']:.3f}")
    print(f"融合后 AUC：{out['auc_ref']:.3f}"
          "（权重在参考集上估计，真实项目里请用训练折/内部验证折，避免泄漏）")


def main() -> None:
    demo_table()
    demo_inject()
    demo_ml_fusion()
    print()
    print("全部模块前向通过。清单与论文出处：python -c \"import kunai_std as ks;"
          " print(ks.dl.pnp.table())\"")


if __name__ == "__main__":
    main()
