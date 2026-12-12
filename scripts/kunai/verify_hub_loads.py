# -*- coding: UTF-8 -*-
"""
verify_hub_loads.py — 权重大本营"全量 load() 实测"脚本（GPU 环境运行）

用途：在具备 torch 的环境（远程 2 号机）对 pretrain/ 全部模型执行真实加载，
     验证「MANIFEST 索引 + loader 建模 + 权重装配」链路，输出逐项 PASS/FAIL。

用法（远程 2 号机，需 torch + meddl 已安装或位于 kunai 仓库内）：
  python scripts/verify_hub_loads.py                 # 全量（torchvision + meddl 可自动构建的）
  python scripts/verify_hub_loads.py --keys resnet50 unet_basic   # 指定 key
  python scripts/verify_hub_loads.py --cpu           # 强制 CPU（默认取 GPU 0）

输出：
  每个 key 一行：✅ PASS（耗时） / ❌ FAIL（原因） / ⏭ SKIP（需手动参数）
  退出码：全部 PASS = 0，存在 FAIL = 1，仅 SKIP = 0（SKIP 属"需人工装配"，不算失败）

说明：
  - vit3d 为 keyword-only 参数模型，本脚本给出可复现的示例参数进行加载，
    若与你训练时的配置不一致会 FAIL，此时按报错调整 --vit3d-* 参数即可；
  - 自定义/手动权重（sam/mtcnn/rcan/patchgan/lenet/sx_res18）不做自动加载，
    报告 SKIP，由业务侧按 MANIFEST.notes 装配。
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pretrain"))
sys.path.insert(0, str(ROOT / "packages" / "meddl"))

import load_pretrained as L  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--keys", nargs="*", default=None, help="指定 key 子集，默认全量")
    ap.add_argument("--cpu", action="store_true", help="强制 CPU（默认自动选 GPU）")
    ap.add_argument("--vit3d-image-size", type=int, default=224)
    ap.add_argument("--vit3d-patch", type=int, default=16)
    ap.add_argument("--vit3d-frames", type=int, default=16)
    ap.add_argument("--vit3d-frame-patch", type=int, default=2)
    ap.add_argument("--vit3d-num-classes", type=int, default=4)
    ap.add_argument("--vit3d-dim", type=int, default=192)
    ap.add_argument("--vit3d-depth", type=int, default=12)
    ap.add_argument("--vit3d-heads", type=int, default=3)
    ap.add_argument("--vit3d-mlp-dim", type=int, default=768)
    args = ap.parse_args()

    keys = args.keys or [m["key"] for m in L.list_models()
                         if m["builder"] in ("torchvision", "meddl")]
    map_location = "cpu" if args.cpu else "cuda:0"

    print(f"torch: {_torch_version()} | device: {map_location} | keys: {len(keys)}")
    print("=" * 78)

    n_pass = n_fail = n_skip = 0
    for key in keys:
        meta = L.get_meta(key)
        builder = meta.get("builder")
        if builder == "manual":
            print(f"  ⏭ SKIP  {key:<22} (manual，需按 MANIFEST.notes 装配)")
            n_skip += 1
            continue

        kw = {}
        if key == "vit3d":
            kw = dict(image_size=args.vit3d_image_size,
                      image_patch_size=args.vit3d_patch,
                      frames=args.vit3d_frames,
                      frame_patch_size=args.vit3d_frame_patch,
                      num_classes=args.vit3d_num_classes,
                      dim=args.vit3d_dim, depth=args.vit3d_depth,
                      heads=args.vit3d_heads, mlp_dim=args.vit3d_mlp_dim)
        elif key == "unet_basic":
            kw = dict(in_ch=1, num_classes=2)

        t0 = time.time()
        try:
            model = L.load(key, map_location=map_location, **kw)
            dt = time.time() - t0
            n_params = sum(p.numel() for p in model.parameters()) / 1e6
            print(f"  ✅ PASS  {key:<22} {meta['architecture']:<30} "
                  f"{n_params:.1f}M 参数 | {dt:.1f}s")
            n_pass += 1
        except Exception as e:  # noqa: BLE001
            dt = time.time() - t0
            print(f"  ❌ FAIL  {key:<22} {type(e).__name__}: {str(e)[:80]} ({dt:.1f}s)")
            n_fail += 1

    print("=" * 78)
    print(f"PASS={n_pass}  FAIL={n_fail}  SKIP={n_skip}")
    if n_fail:
        print("存在 FAIL：请按上述报错调整参数或核对 MANIFEST 溯源。")
    return 1 if n_fail else 0


def _torch_version() -> str:
    try:
        import torch
        return torch.__version__
    except ImportError:
        return "torch 未安装"


if __name__ == "__main__":
    sys.exit(main())
