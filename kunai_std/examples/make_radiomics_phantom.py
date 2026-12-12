"""生成影像组学演示数据：合成 NIfTI（含已知体积的球体）+ 临床表。

用途
----
1. 没有真实数据时验证流水线（``kunai-std radiomics run --root <out> ...``）
2. 单元测试的固定输入（体积/球形度可解析验证）
3. 给医生演示"从影像到报告"的完整流程，不含任何患者信息

合成规则：3D 球体，半径 12 mm，体素 1×1×1 mm → 理论体积 4/3·π·12³ ≈ 7238 mm³。
球内强度 80±10，背景 -50；再叠加一个 8 mm 的"高密度小结节"制造异质性，
使熵/GLCM 特征不为常数。
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd

from ..core.config import load
from ..radiomics.datasets import Volume, write_nifti


def sphere_volume(radius_mm: float) -> float:
    return 4.0 / 3.0 * math.pi * radius_mm**3


def make_case(seed: int, radius_mm: float = 12.0, spacing=(1.0, 1.0, 1.0), noise: float = 10.0):
    rng = np.random.default_rng(seed)
    size = int(radius_mm * 2.6)
    grid = np.indices((size, size, size), dtype=float)
    center = np.array([size / 2.0] * 3)
    dist = np.sqrt(((grid - center.reshape(3, 1, 1, 1)) ** 2).sum(axis=0)) * spacing[0]

    mask = (dist <= radius_mm).astype(np.int16)
    data = np.full((size, size, size), -50.0, dtype=np.float32)
    body = dist <= radius_mm
    data[body] = 80.0 + rng.normal(0, noise, int(body.sum()))

    # 高密度小结节：制造纹理差异
    nod = (dist <= radius_mm * 0.35)
    data[nod] = 140.0 + rng.normal(0, noise * 0.6, int(nod.sum()))

    return Volume(data, tuple(spacing), (0.0, 0.0, 0.0)), Volume(mask, tuple(spacing))


def main() -> int:
    ap = argparse.ArgumentParser(description="生成影像组学演示数据")
    ap.add_argument("--out", default=str(load().data_dir / "radiomics_demo"))
    ap.add_argument("--n", type=int, default=24, help="病例数")
    args = ap.parse_args()

    root = Path(args.out)
    (root / "images").mkdir(parents=True, exist_ok=True)
    (root / "masks").mkdir(parents=True, exist_ok=True)

    rows = []
    for i in range(1, args.n + 1):
        radius = 8.0 + (i % 5) * 1.5
        noise = 6.0 + (i % 3) * 4.0
        img, msk = make_case(seed=1000 + i, radius_mm=radius, noise=noise)
        cid = f"P{i:03d}"
        write_nifti(img, root / "images" / f"{cid}.nii.gz", dtype=np.float32)
        write_nifti(msk, root / "masks" / f"{cid}.nii.gz", dtype=np.int16)
        # 结局由半径与噪声共同决定，制造可检出的关联
        risk = 0.6 * (radius - 10) / 3 + 0.05 * (noise - 8) + np.random.default_rng(i).normal(0, 0.3)
        rows.append({
            "ID": cid,
            "label": int(risk > 0.15),
            "年龄": int(45 + (i * 7) % 30),
            "性别": "男" if i % 2 else "女",
            "真半径mm": round(radius, 2),
            "理论体积mm3": round(sphere_volume(radius), 1),
        })

    clinical = pd.DataFrame(rows)
    clinical.to_csv(root / "clinical.csv", index=False, encoding="utf-8-sig")
    print(f"已生成 {len(rows)} 例 → {root}")
    print(f"  影像：{root/'images'}  掩膜：{root/'masks'}  临床：{root/'clinical.csv'}")
    print(f"  球体理论体积（r=12mm）：{sphere_volume(12):.1f} mm³，可用于校验 VoxelVolume")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
