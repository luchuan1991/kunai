# -*- coding: utf-8 -*-
"""
inference.py —— sol8 模型可视化 Grad-CAM（纯 torch 实现，无 monai 依赖）。

对每个已训练模型，抽取若干样本做 Grad-CAM 热力图，
叠加到两通道原图上保存为 png。

用法：python main.py --mode infer
"""
import os
import random
from glob import glob

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from config import get_param


def _load_model(model_root, task_type, model_name, in_channels, num_classes=2):
    import torch
    from zkey_algo.classification.run_classification import build_model, _adapt_in_channels
    model_dir = os.path.join(model_root, task_type, model_name)
    ckpt = os.path.join(model_dir, "best_model.pth")
    model = build_model(model_name, num_classes, pretrained=False)
    model = _adapt_in_channels(model, in_channels)
    if os.path.exists(ckpt):
        state = torch.load(ckpt, map_location="cpu")
        if isinstance(state, dict) and "state_dict" in state:
            state = state["state_dict"]
        model.load_state_dict(state)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    return model.to(device).eval(), device


def _gradcam(model, x, target_layer):
    """对单个输入 x (1,C,H,W) 计算 Grad-CAM，返回 (H,W) 激活图。"""
    import torch
    acts, grads = {}, {}
    def fwd_hook(m, i, o):
        acts["a"] = o
    def bwd_hook(m, gi, go):
        grads["g"] = go[0]
    h1 = target_layer.register_forward_hook(fwd_hook)
    h2 = target_layer.register_full_backward_hook(bwd_hook)
    x = x.clone()
    x.requires_grad_(True)
    out = model(x)
    score = out[:, 1].sum()   # 正类 logit
    model.zero_grad()
    score.backward()
    w = grads["g"].mean(dim=(2, 3), keepdim=True)   # (1,C,1,1)
    cam = (w * acts["a"]).sum(dim=1).squeeze(0)     # (H,W)
    cam = torch.relu(cam)
    cam = cam - cam.min()
    if cam.max() > 1e-6:
        cam = cam / cam.max()
    h1.remove(); h2.remove()
    return cam.detach().cpu().numpy()


def run(config_path="config.yaml"):
    import torch

    os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "True")
    compare_settings = get_param("compare_settings", None)
    model_root = get_param("model_root", "dl_models")

    for task_type, dp, ic in zip(compare_settings["task_types"],
                                 compare_settings["data_patterns"],
                                 compare_settings["in_channels"]):
        for model_name in compare_settings["model_names"]:
            model, device = _load_model(model_root, task_type, model_name, ic)
            # 定位最后卷积层
            target_layer = None
            for name in ("layer4", "features", "conv5"):
                if hasattr(model, name):
                    sub = getattr(model, name)
                    if isinstance(sub, torch.nn.Module):
                        # 取该模块内最后一个 conv
                        last_conv = None
                        for m in sub.modules():
                            if isinstance(m, torch.nn.Conv2d):
                                last_conv = m
                        target_layer = last_conv
                    break
            if target_layer is None:
                print(f"[infer] {model_name} 无可用 conv 层，跳过")
                continue

            samples = [f for f in glob(os.path.join(dp, "*.npy"))]
            random.seed(0)
            random.shuffle(samples)
            samples = samples[:4]

            viz_dir = os.path.join(model_root, task_type, model_name, "Grad-CAM")
            os.makedirs(viz_dir, exist_ok=True)

            for sp in samples:
                arr = np.load(sp)
                if arr.ndim == 2:
                    arr = arr[..., None]
                if arr.shape[-1] in (2, 3) and arr.shape[0] not in (2, 3):
                    arr = arr.transpose(2, 0, 1)
                C = arr.shape[0]
                x = torch.from_numpy(arr.astype(np.float32))
                if float(x.max()) > 1.5:
                    x = x / 255.0
                xb = x.unsqueeze(0).to(device)
                cam = _gradcam(model, xb, target_layer)

                # 可视化：每通道 + 热力图叠加
                fig, axes = plt.subplots(1, C + 1, figsize=(4 * (C + 1), 4), facecolor="white")
                for i in range(C):
                    axes[i].imshow(x[i].cpu().numpy(), cmap="gray")
                    axes[i].set_title(f"ch{i}")
                    axes[i].axis("off")
                axes[C].imshow(x.mean(dim=0).cpu().numpy(), cmap="gray")
                axes[C].imshow(cam, cmap="jet", alpha=0.5)
                axes[C].set_title("Grad-CAM")
                axes[C].axis("off")
                out_name = os.path.basename(sp).replace(".npy", "_gradcam.png")
                plt.savefig(os.path.join(viz_dir, out_name), bbox_inches="tight")
                plt.close(fig)

            print(f"[infer] {model_name} Grad-CAM 已写出 {viz_dir}")
