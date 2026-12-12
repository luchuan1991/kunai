# -*- coding: utf-8 -*-
"""
开源 3D 分割评估/推理（替代加密 zkey_algo.segmentation3D.modelzoo.eval_3dsegmentation）。

提供：
  - init(model_name, model_path, num_classes) -> (model, transform, device)
  - inference(data, model, transform, device, roi_size, save_dir) 保存预测 mask

依赖：torch + monai + nibabel（公开库）。
"""
import os

import numpy as np
import torch
import torch.nn.functional as F

from .run_3dsegmentation import build_seg_model

__all__ = ["init", "inference"]


def init(model_name, model_path=None, num_classes=2, in_channels=1):
    """加载训练好的 3D 分割模型，返回 (model, transform, device)。"""
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    roi_size = getattr(model_name, "roi_size", None)
    model = build_seg_model(model_name, num_classes=num_classes, in_channels=in_channels,
                            roi_size=roi_size or (48, 48, 16))
    if model_path and os.path.exists(model_path):
        state = torch.load(model_path, map_location="cpu")
        if isinstance(state, dict) and "state_dict" in state:
            state = state["state_dict"]
        try:
            model.load_state_dict(state)
        except Exception as e:
            print(f"[seg3d] 权重加载失败（{e}），使用随机初始化")
    model = model.to(device).eval()
    return model, "zscore", device


def _load_nii(path):
    import nibabel as nib
    img = nib.load(path)
    return img.get_fdata().astype(np.float32), img.affine, img.header


def inference(data, model, transform=None, device=None, roi_size=(48, 48, 16),
              save_dir="infer", **kwargs):
    """对 nii 样本列表做分割推理，保存预测 mask（.nii.gz）到 save_dir。"""
    device = device or torch.device("cuda" if torch.cuda.is_available() else "cpu")
    roi_size = tuple(int(x) for x in roi_size)  # (H, W, D)
    os.makedirs(save_dir, exist_ok=True)

    import nibabel as nib

    for path in data:
        vol, affine, header = _load_nii(path)  # (H,W,D)
        orig_shape = vol.shape
        mu, std = vol.mean(), vol.std()
        std = std if std > 1e-6 else 1.0
        vol = (vol - mu) / std
        t = torch.from_numpy(vol).unsqueeze(0).unsqueeze(0)  # (1,1,H,W,D)
        t = F.interpolate(t, size=roi_size, mode="trilinear", align_corners=False)
        t = t.contiguous()  # 保持 (1,1,H,W,D) 的 batch+channel 维

        model.eval()
        with torch.no_grad():
            logits = model(t.to(device))
        pred = logits.argmax(dim=1)  # (1,H,W,D)
        # 回原始尺寸 (H, W, D)
        pred = F.interpolate(pred.float().unsqueeze(0), size=orig_shape, mode="nearest")
        pred = pred.squeeze(0).squeeze(0).cpu().numpy().astype(np.uint8)  # (H,W,D)

        out_path = os.path.join(save_dir, os.path.basename(path))
        if not out_path.endswith(".nii.gz"):
            out_path = out_path + ".nii.gz"
        nib.save(nib.Nifti1Image(pred, affine, header), out_path)

    print(f"[seg3d] 推理完成：{len(data)} 个样本 -> {save_dir}")
    return save_dir
