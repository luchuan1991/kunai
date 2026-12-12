# -*- coding: utf-8 -*-
"""
开源 3D 分类评估/特征提取（替代加密 eval_classification3d）。

提供：
- ``init_from_zkey3d(viz_dir)``     —— 从训练产出目录加载模型，返回 (model, class_names, device)
- ``extract_features(...)``         —— 3D 深度特征提取（全局池化向量）
- ``gradcam3d(...)``                —— 3D Grad-CAM 切片可视化

依赖公开库 torch + monai + nibabel/SimpleITK，无加密组件。
"""
import json
import os

import numpy as np
import torch
import torch.nn.functional as F

from .models import build_model

__all__ = ["init_from_zkey3d", "extract_features", "gradcam3d"]


def init_from_zkey3d(viz_dir, device=None):
    """加载训练保存的模型。

    参数：
        viz_dir —— 训练时保存的目录（含 best_model.pth / model_config.json / labels.txt）
    返回：
        (model, class_names, device)
    """
    cfg_path = os.path.join(viz_dir, "model_config.json")
    if os.path.exists(cfg_path):
        with open(cfg_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    else:
        cfg = {}
    model_name = cfg.get("model_name", os.path.basename(os.path.dirname(viz_dir)))
    num_classes = int(cfg.get("num_classes", 2))
    in_channels = int(cfg.get("in_channels", 1))
    vit_settings = cfg.get("vit_settings") or None

    model = build_model(model_name, num_classes=num_classes, in_channels=in_channels,
                        vit_settings=vit_settings)

    ckpt = os.path.join(viz_dir, "best_model.pth")
    if not os.path.exists(ckpt):
        # 兼容可能的其它命名
        for cand in ("best.pth", "model.pth", "final.pth"):
            if os.path.exists(os.path.join(viz_dir, cand)):
                ckpt = os.path.join(viz_dir, cand)
                break
    if os.path.exists(ckpt):
        state = torch.load(ckpt, map_location="cpu")
        if isinstance(state, dict) and "state_dict" in state:
            state = state["state_dict"]
        model.load_state_dict(state)
        print(f"[eval3d] 已加载模型 {ckpt}")
    else:
        print(f"[eval3d] 警告：未找到权重 {ckpt}，返回随机初始化模型")

    if device is None:
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = model.to(device).eval()

    labels_path = os.path.join(viz_dir, "labels.txt")
    class_names = []
    if os.path.exists(labels_path):
        with open(labels_path, "r", encoding="utf-8") as f:
            class_names = [ln.strip() for ln in f if ln.strip()]
    if not class_names:
        class_names = [str(i) for i in range(num_classes)]
    return model, class_names, device


# --------------------------------------------------------------------------- #
# 3D 深度特征提取
# --------------------------------------------------------------------------- #
def _find_pool_layer(model):
    """定位全局池化层（AdaptiveAvgPool3d / avgpool），返回模块名或 None。"""
    for name, module in model.named_modules():
        low = name.lower()
        if isinstance(module, torch.nn.AdaptiveAvgPool3d):
            return name
        if "avgpool" in low or "global_pool" in low or "pool" in low:
            if "maxpool" not in low and "conv" not in low:
                return name
    # fallback：倒数第二个顶层子模块
    children = list(model.named_children())
    if children:
        return children[-1][0]
    return None


def extract_features(model, sample_paths, device, hook_layer=None, pca_components=None):
    """对 3D 体数据做前向，提取全局池化后的深度特征。

    参数：
        model         —— eval 状态的模型
        sample_paths  —— nii.gz 路径列表
        device        —— torch.device
        hook_layer    —— 指定 hook 层名；缺省自动定位池化层
        pca_components—— 若 >0 且特征维更大，则 PCA 降维
    返回：
        (ids, features) —— ids 为样本名列表，features 为 (N, dim) numpy 数组
    """
    import monai.transforms as mt

    layer_name = hook_layer or _find_pool_layer(model)
    captured = {}

    def _hook(m, inp, out):
        captured["out"] = out

    target = None
    for name, module in model.named_modules():
        if name == layer_name or (layer_name and layer_name in name and "pool" in name.lower()):
            target = module
            break
    if target is None:
        target = model

    handle = target.register_forward_hook(_hook)

    ids, feats = [], []
    with torch.no_grad():
        for p in sample_paths:
            try:
                import nibabel as nib
                vol = nib.load(p).get_fdata()  # (H,W,D)
            except Exception:
                import SimpleITK as sitk
                vol = sitk.GetArrayFromImage(sitk.ReadImage(p))  # (D,H,W)
            t = torch.from_numpy(vol.astype(np.float32)).unsqueeze(0).unsqueeze(0)  # (1,1,H,W,D)
            # 归一化 + resize 到模型输入尺寸（与训练一致 64x64x48）
            mu, std = t.mean(), t.std()
            t = (t - mu) / (std + 1e-6)
            t = F.interpolate(t, size=(64, 64, 48), mode="trilinear", align_corners=False)
            t = t.permute(0, 1, 4, 2, 3).to(device)  # (1,1,H,W,D) -> (1,1,D,H,W)
            _ = model(t)
            feat = captured.get("out")
            if feat is None:
                continue
            feat = feat.detach().cpu().float()
            if feat.dim() == 5:  # (1,C,D,H,W) -> 全局池化
                feat = F.adaptive_avg_pool3d(feat, 1)
            feat = feat.reshape(feat.size(0), -1)[0].numpy()
            ids.append(os.path.basename(p))
            feats.append(feat)

    handle.remove()
    feats = np.asarray(feats, dtype=np.float32)
    if pca_components and feats.size and feats.shape[1] > pca_components:
        from sklearn.decomposition import PCA
        feats = PCA(n_components=pca_components).fit_transform(feats)
    return ids, feats


# --------------------------------------------------------------------------- #
# 3D Grad-CAM
# --------------------------------------------------------------------------- #
def gradcam3d(model, sample_paths, device, target_layer="layer4", save_dir="gradcam",
              roi_size=(64, 64, 48)):
    """3D Grad-CAM：对每个样本生成逐切片热力图 PNG。"""
    from monai.visualize import GradCAM

    os.makedirs(save_dir, exist_ok=True)
    cam = GradCAM(nn_module=model, target_layers=target_layer)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    for p in sample_paths:
        try:
            import nibabel as nib
            vol = nib.load(p).get_fdata()
        except Exception:
            import SimpleITK as sitk
            vol = sitk.GetArrayFromImage(sitk.ReadImage(p))
        t = torch.from_numpy(vol.astype(np.float32)).unsqueeze(0).unsqueeze(0)
        mu, std = t.mean(), t.std()
        t = (t - mu) / (std + 1e-6)
        t = F.interpolate(t, size=tuple(roi_size), mode="trilinear", align_corners=False)
        t = t.permute(0, 1, 4, 2, 3).to(device)  # (1,1,H,W,D) -> (1,1,D,H,W)
        result = cam(x=t)
        arr = result.cpu().numpy()
        while arr.ndim > 2:
            arr = arr[0]
        name = os.path.basename(p).replace(".nii.gz", "").replace(".nii", "")
        for s in range(arr.shape[0]):
            plt.figure(figsize=(5, 5))
            plt.imshow(arr[s], cmap="jet")
            plt.axis("off")
            plt.savefig(os.path.join(save_dir, f"{name}_slice{s:03d}.png"),
                        bbox_inches="tight", pad_inches=0)
            plt.close()
    print(f"[eval3d] Grad-CAM 已保存至 {save_dir}")
