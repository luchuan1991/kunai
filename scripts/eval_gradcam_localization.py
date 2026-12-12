"""Grad-CAM 定位能力的定量验证：热力图到底落在不在病灶上。

指标口径
--------
* **能量富集倍数** = (掩膜内能量占比) / (病灶面积占比)。
  1.0 意味着"和随机撒点一样"，这是唯一一个能直接判断"有没有定位"的数；
  单纯看 IoU 会被"病灶本来就很小"带偏。
* **top-k 精确率**：热力最高的 10% 像素里有多少在病灶内。
* **质心距离**：热力质心到病灶质心的像素距离（按 64 网格归一化便于跨尺寸比较）。

为什么一定跑两个尺寸
--------------------
Grad-CAM 的分辨率上限 = 最后特征图尺寸。ResNet18 下采样 32 倍：
输入 64 → 特征图 2×2（插值回来就是四块色块），输入 224 → 7×7。
不对比就分不清"模型没看病灶"和"热力图根本没分辨率"。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kunai_std.dl.data import load_image          # noqa: E402
from kunai_std.dl.gradcam import GradCAM, _load_cam_mask, localization_metrics  # noqa: E402
from kunai_std.dl.train import load_checkpoint   # noqa: E402

CK = sys.argv[1] if len(sys.argv) > 1 else None
if not CK:
    import glob

    # 只挑在 data/dl_demo 上训练的那一个（pytest 里的小模型也会写 runs 目录）
    cands = []
    for p in glob.glob("_data/_outputs/runs/*图像分类训练*/best.pth"):
        params = Path(p).parent / "params.json"
        if params.exists() and "dl_demo" in params.read_text(encoding="utf-8"):
            cands.append(p)
    CK = sorted(cands)[-1]

EVAL = Path("data/dl_demo/cam_eval")
model, classes, meta = load_checkpoint(CK, "cpu")
print(f"checkpoint: {CK}\nclasses={classes} 训练尺寸={meta.get('size')}")

rows = []
for size in (64, 224):
    for img in sorted((EVAL / "images").glob("*.png")):
        case = img.stem
        mask_path = EVAL / "masks" / f"{case}.png"
        x = load_image(img, meta.get("in_channels", 3), size)[None]
        cam_fn = GradCAM(model)
        try:
            cam = cam_fn(x, None)
            fm = cam_fn.fm_shape
            import torch

            with torch.no_grad():
                prob = torch.softmax(model(x).float(), dim=1)[0].numpy()
        finally:
            cam_fn.close()

        m = _load_cam_mask(mask_path, cam.shape)
        loc = localization_metrics(cam, m)
        area = float(m.mean())
        ys, xs = np.nonzero(m)
        w = cam / cam.sum()
        gy = (w * np.arange(cam.shape[0])[:, None]).sum()
        gx = (w * np.arange(cam.shape[1])[None, :]).sum()
        dist = float(np.hypot(gy - ys.mean(), gx - xs.mean()) / size * 64)

        rows.append({
            "输入尺寸": size, "病例": case, "特征图": f"{fm[0]}×{fm[1]}",
            "预测": classes[int(np.argmax(prob))],
            "P(病灶)": round(float(prob[1]), 4),
            "峰值命中": bool(loc["peak_in_mask"]),
            "能量占比": loc["energy_in_mask"],
            "病灶面积占比": round(area, 4),
            "能量富集倍数": loc["energy_enrichment"],
            "top10%精确率": loc["top_precision"],
            "top10%富集倍数": loc["top_enrichment"],
            "IoU": loc["cam_iou"],
            "质心距离": round(dist, 1),
        })

df = pd.DataFrame(rows)
out = Path("_outputs/可解释性定位"); out.mkdir(parents=True, exist_ok=True)
df.to_csv(out / "逐例定位指标.csv", index=False, encoding="utf-8-sig")

summ = df.groupby("输入尺寸").agg(
    例数=("病例", "size"),
    特征图=("特征图", "first"),
    峰值命中率=("峰值命中", "mean"),
    能量占比均值=("能量占比", "mean"),
    能量富集倍数均值=("能量富集倍数", "mean"),
    top10精确率均值=("top10%精确率", "mean"),
    top10富集倍数均值=("top10%富集倍数", "mean"),
    IoU均值=("IoU", "mean"),
    质心距离均值=("质心距离", "mean"),
    判对率=("预测", lambda s: float((s == "病灶").mean())),
).round(3).reset_index()
summ.to_csv(out / "尺寸对比汇总.csv", index=False, encoding="utf-8-sig")
print(summ.to_string(index=False))
