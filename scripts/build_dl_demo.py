"""深度学习线演示数据：小尺寸分类图像 + 小体积分割数据。

刻意做小（64×64、32×32×8），CPU 上 1–2 个 epoch 就能收敛，
但保留真实结构：
- 分类：病灶类有一个高信号团块，正常类只有噪声 → 模型必须学到"团块"而不是记样本；
- 分割：球体病灶位置随机 → 模型不能靠"中心亮就是病灶"蒙对；
- 类别目录用中文（ImageFolder 约定），顺带验证中文类名不会踩坑。
"""
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path("data/dl_demo")
rng = np.random.default_rng(20261124)


def make_class_images(n: int, lesion: bool) -> list[Image.Image]:
    imgs = []
    for _ in range(n):
        base = rng.normal(42, 6, (64, 64))
        if lesion:
            cy, cx = rng.integers(20, 44, 2)
            r = rng.integers(6, 10)
            yy, xx = np.mgrid[0:64, 0:64]
            blob = 165 * np.exp(-(((yy - cy) ** 2 + (xx - cx) ** 2) / (2 * (r / 1.6) ** 2)))
            base = base + blob
        arr = np.clip(base, 0, 255).astype(np.uint8)
        imgs.append(Image.fromarray(arr, mode="L"))
    return imgs


for split, n in (("train", 60), ("val", 20)):
    for cls, lesion in (("正常", False), ("病灶", True)):
        d = OUT / "cls" / split / cls
        d.mkdir(parents=True, exist_ok=True)
        for i, im in enumerate(make_class_images(n, lesion)):
            im.save(d / f"{cls}_{i:03d}.png")
        print(f"{d}  {n} 张")

# 分割：32×32×8，球体病灶随机位置
import nibabel as nib

seg = OUT / "seg"
(seg / "images").mkdir(parents=True, exist_ok=True)
(seg / "masks").mkdir(parents=True, exist_ok=True)
n_case = 10
yy, xx, zz = np.mgrid[0:32, 0:32, 0:8]
for c in range(n_case):
    img = rng.normal(50, 8, (32, 32, 8))
    msk = np.zeros((32, 32, 8), dtype=np.uint8)
    cy, cx, cz = rng.integers(10, 22), rng.integers(10, 22), rng.integers(2, 6)
    r = rng.integers(3, 6)
    sph = ((yy - cy) ** 2 + (xx - cx) ** 2 + (zz - cz) ** 2) <= r ** 2
    msk[sph] = 1
    img[sph] += 120
    aff = np.eye(4)
    nib.save(nib.Nifti1Image(img.astype(np.float32), aff), seg / "images" / f"case{c + 1:02d}.nii.gz")
    nib.save(nib.Nifti1Image(msk, aff), seg / "masks" / f"case{c + 1:02d}.nii.gz")
print(f"{seg}  {n_case} 例，形状 32×32×8")
