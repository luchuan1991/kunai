# -*- coding: utf-8 -*-
"""
comp2 —— 深度学习数据划分 / 特征提取 / CAM 可视化（开源实现，torch 可选）。
"""
import os

import numpy as np

try:
    import torch
    HAS_TORCH = True
except Exception:
    HAS_TORCH = False


# --------------------------------------------------------------------------- #
# 数据划分（生成 split_info）
# --------------------------------------------------------------------------- #
def split_dataset4sol(X, y=None, cv=False, save_dir=".", test_size=0.2, n_trails=1,
                      random_state=0, map_ext=".png", shuffle=False):
    """生成 split_info/{train,val}-RND-{i}.txt 与 labels.txt，返回 [(train_df, val_df), ...]。

    兼容 sol5/sol8 等方案的原始调用：
        split_dataset4sol(data, data['label'], cv=False, save_dir='.', test_size=0.2, n_trails=1)

    X 为含 'ID'/'label' 列的 DataFrame（或任意有 'ID' 的对象）；y 可省略（默认取 X['label']）。
    map_ext 用于把 ID 扩展名映射（如 .nii.gz -> .png）。
    """
    import pandas as pd
    from sklearn.model_selection import train_test_split

    if not isinstance(X, pd.DataFrame):
        X = pd.DataFrame(X)
    X = X.reset_index(drop=True)
    if y is None:
        y = X["label"] if "label" in X.columns else None
    if y is None:
        raise ValueError("split_dataset4sol 需要 y 或 X 中的 'label' 列")
    y = pd.Series(y).reset_index(drop=True)

    def _map_id(s):
        s = str(s)
        if map_ext:
            stem = s.split(".")[0]
            return stem + map_ext
        return s

    split_dir = os.path.join(save_dir, "split_info")
    os.makedirs(split_dir, exist_ok=True)

    labels = sorted(pd.unique(y))
    with open(os.path.join(split_dir, "labels.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(str(l) for l in labels))

    results = []
    for i in range(int(n_trails)):
        stratify = None
        try:
            stratify = y.astype(int).values
        except Exception:
            stratify = None
        tr_idx, va_idx = train_test_split(
            np.arange(len(X)), test_size=test_size, random_state=random_state + i,
            stratify=stratify, shuffle=True)
        train_df = X.iloc[tr_idx].reset_index(drop=True)
        val_df = X.iloc[va_idx].reset_index(drop=True)

        tr_out = train_df.copy()
        va_out = val_df.copy()
        tr_out["ID"] = tr_out["ID"].map(_map_id)
        va_out["ID"] = va_out["ID"].map(_map_id)

        for df, tag in [(tr_out, "train"), (va_out, "val")]:
            cols = [c for c in ["ID", "label"] if c in df.columns]
            df[cols].to_csv(os.path.join(split_dir, f"{tag}-RND-{i}.txt"),
                            sep="\t", index=False, header=False)
        results.append((train_df, val_df))
    return results


def split_dataset2list_by_comp1(X, y, test_size=0.2, random_state=0):
    return split_dataset4sol(X, y, test_size=test_size, n_trails=1,
                             random_state=random_state)[0]


# --------------------------------------------------------------------------- #
# 深度学习初始化 / 特征提取 / CAM
# --------------------------------------------------------------------------- #
def _build_transformer(normalize="imagenet"):
    from torchvision import transforms
    if normalize == "imagenet":
        mean, std = [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]
    else:
        mean, std = [0.5, 0.5, 0.5], [0.5, 0.5, 0.5]
    return transforms.Compose([
        transforms.Resize(256),
        transforms.CenterCrop(224),
        transforms.ToTensor(),
        transforms.Normalize(mean=mean, std=std),
    ])


def init_from_zkey(model_root=None, model_name="resnet50", num_classes=2, **kwargs):
    """加载训练好的分类模型，返回 (model, transformer, device)。

    兼容 inference.py 的单参调用：init_from_zkey('models/resnet50/viz')，
    此时从 viz 目录反推 model_name 与 model_root。
    """
    if model_root is not None and os.path.basename(str(model_root)) == "viz":
        # 传入的是 viz 目录，反推
        viz = model_root
        model_name = os.path.basename(os.path.dirname(viz))
        model_root = os.path.dirname(os.path.dirname(viz))
    model_dir = os.path.join(model_root, model_name)
    viz_dir = os.path.join(model_dir, "viz")
    ckpt = os.path.join(model_dir, "best_model.pth")
    if not os.path.exists(ckpt):
        # 兼容：best 权重可能存为 model_best 等
        cands = [os.path.join(viz_dir, "best_model.pth"),
                 os.path.join(model_dir, "model_best.pth")]
        for c in cands:
            if os.path.exists(c):
                ckpt = c
                break

    from zkey_algo.classification import run_classification as rc
    # 从 checkpoint 自动推断输出维度（分类=类别数，生存=1），支持单输出生存模型
    state = None
    in_channels = 3
    if os.path.exists(ckpt):
        state = torch.load(ckpt, map_location="cpu")
        if isinstance(state, dict) and "state_dict" in state:
            state = state["state_dict"]
        if isinstance(state, dict):
            for key in ("fc.weight", "classifier.weight", "classifier.6.weight"):
                if key in state:
                    num_classes = state[key].shape[0]
                    break
            # 从首个 4D 卷积权重推断输入通道数（2.5D 多通道 .npy 模型如 in_channels=5）
            for key, val in state.items():
                if isinstance(val, torch.Tensor) and val.ndim == 4 and key.endswith(".weight"):
                    in_channels = int(val.shape[1])
                    break
    model = rc.build_model(model_name, num_classes, pretrained=False,
                           in_channels=in_channels)
    model = rc._adapt_in_channels(model, in_channels)
    if state is not None:
        model.load_state_dict(state)
    device = "cuda" if (torch.cuda.is_available() if HAS_TORCH else False) else "cpu"
    model = model.to(device).eval()
    transformer = _build_transformer()
    return model, transformer, device


def init_from_zkey3d(viz_dir=None, model_root=None, model_name=None, **kwargs):
    """加载训练好的 3D 模型（分类或生存），返回 (model, transformer, device)。

    兼容 sol39 Step1.4 的单参调用：``init_from_zkey3d(<model_root>/<name>/viz)``。
    从 viz/model_config.json 反推模型结构，加载 best_model.pth。
    transformer 为 monai Compose（EnsureChannelFirst + Resize + ScaleIntensity），
    供 ``monai.data.ImageDataset(image_files=..., transform=transformer)`` 使用。
    """
    if viz_dir is not None and os.path.basename(str(viz_dir)) == "viz":
        model_name = os.path.basename(os.path.dirname(viz_dir))
        model_root = os.path.dirname(os.path.dirname(viz_dir))
    elif model_name is not None and model_root is None:
        model_root = "dl_models"

    model_dir = os.path.join(model_root, model_name)
    viz = os.path.join(model_dir, "viz")

    # 从 model_config.json 读取结构
    cfg = {}
    cfg_path = os.path.join(viz, "model_config.json")
    if os.path.exists(cfg_path):
        import json
        try:
            with open(cfg_path, encoding="utf-8") as f:
                cfg = json.load(f)
        except Exception:
            cfg = {}
    num_classes = int(cfg.get("num_classes", 1))
    in_channels = int(cfg.get("in_channels", 1))
    roi_size = tuple(int(x) for x in cfg.get("roi_size", [64, 64, 48]))
    vit_settings = cfg.get("vit_settings") or None

    # 定位 checkpoint（survival3d 存 model_dir 下，classification3d 存 viz 下）
    ckpt = os.path.join(model_dir, "best_model.pth")
    if not os.path.exists(ckpt):
        ckpt = os.path.join(viz, "best_model.pth")
    if not os.path.exists(ckpt):
        raise FileNotFoundError(f"未找到 3D 模型权重：{model_dir} / {viz}")

    from zkey_algo.classification3d.models import build_model
    model = build_model(model_name, num_classes=num_classes, in_channels=in_channels,
                        vit_settings=vit_settings)

    state = torch.load(ckpt, map_location="cpu")
    if isinstance(state, dict) and "state_dict" in state:
        state = state["state_dict"]
    if isinstance(state, dict) and "state_dict" not in state:
        # 兼容：dict 内只有 state 参数，无嵌套 key
        keys = list(state.keys())
        if any(k.startswith(("conv", "layer", "classifier", "avgpool", "fc", "linear", "module.")) for k in keys):
            pass  # 直接作为 state_dict 使用
    model.load_state_dict(state, strict=False)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = model.to(device).eval()

    # monai transformer（array-based，供 ImageDataset 使用）
    from monai import transforms as mt
    transformer = mt.Compose([
        mt.EnsureChannelFirst(channel_dim="no_channel"),
        mt.Resize(roi_size, mode="trilinear", align_corners=False),
        mt.ScaleIntensity(minv=0.0, maxv=1.0),
    ])
    return model, transformer, device


def init_from_model(model_name="resnet50", num_classes=2, **kwargs):
    """加载 torchvision 预训练模型用于特征提取，返回 (model, transformer, device)。

    兼容原版 Onekey 调用：init_from_model(model_name='resnet50')。
    """
    from zkey_algo.classification import run_classification as rc
    model = rc.build_model(model_name, num_classes, pretrained=True)
    device = "cuda" if (torch.cuda.is_available() if HAS_TORCH else False) else "cpu"
    model = model.to(device).eval()
    transformer = _build_transformer()
    return model, transformer, device


# 当前样本 ID（供 print_feature_hook 读取）
_CURRENT_ID = None


def print_feature_hook(module, input, output, fp=None):
    """forward hook：把展平特征写到 fp（一行 `ID,feat0,feat1,...`）。

    注意：forward hook 返回非 None 会替换该模块输出，故这里只写文件、
    返回 None，避免污染后续前向（如 resnet 的 flatten 收到 numpy）。
    """
    feat = output.detach().cpu().float().numpy().reshape(-1)
    fid = _CURRENT_ID or ""
    if fp is not None:
        line = ",".join([str(fid)] + [f"{v:.6f}" for v in feat]) + "\n"
        fp.write(line)
        fp.flush()
    return None


def reg_hook_on_module(model, target_layer, hook_fn=print_feature_hook):
    """按名称定位模块并注册 hook，返回 handle。

    兼容两种调用顺序：
        reg_hook_on_module(model, target_layer, hook_fn)   # (model, 层名, hook)
        reg_hook_on_module(target_name, model, hook_fn)    # (层名, model, hook)
    """
    if isinstance(model, str):
        # 第一个参数是层名（str），第二个是 model
        target_name, model = model, target_layer
    else:
        target_name = target_layer
    mod = target_layer_mapping(model, target_name)
    return mod.register_forward_hook(hook_fn)


def _load_npy_tensor(path):
    """把多通道 ``.npy``（(H,W,C) uint8/float）转成 (1,C,224,224) 归一化张量。

    归一化对齐 run_classification._ImageDataset._load_npy（imagenet 前 3 通道
    mean/std，额外通道补 0.5/0.5）。
    """
    import torch.nn.functional as F
    arr = np.load(path, allow_pickle=True)
    if arr.ndim == 2:
        arr = arr[..., None]
    if arr.ndim == 3 and 1 < arr.shape[-1] <= 64 and arr.shape[-1] < arr.shape[0]:
        arr = arr.transpose(2, 0, 1)  # (H,W,C)->(C,H,W)
    C = arr.shape[0]
    x = torch.from_numpy(arr.astype(np.float32))
    if float(x.max()) > 1.5:
        x = x / 255.0
    if x.shape[-1] != 224 or x.shape[-2] != 224:
        x = F.interpolate(x.unsqueeze(0), size=(224, 224),
                          mode="bilinear", align_corners=False).squeeze(0)
    mean = [0.485, 0.456, 0.406][:C]
    std = [0.229, 0.224, 0.225][:C]
    if len(mean) < C:
        mean = mean + [0.5] * (C - len(mean))
        std = std + [0.5] * (C - len(std))
    mean = torch.tensor(mean, dtype=torch.float32).view(-1, 1, 1)
    std = torch.tensor(std, dtype=torch.float32).view(-1, 1, 1)
    x = (x - mean) / std
    return x.unsqueeze(0)


def extract(dataloader, model, transformer=None, device=None, fp=None, **kwargs):
    """对图片/多通道 npy 列表做前向，提取特征（配合 hook 写文件）；返回特征列表。

    dataloader 可为图片路径列表（str）或 (path, label) 列表；model 为待前向的模型。
    与 Onekey 原版调用顺序对齐：extract(samples, model, transformer, device, fp=...)。
    支持 ``.npy`` 多通道（2.5D）与常规图片（RGB）。
    """
    global _CURRENT_ID
    if not HAS_TORCH:
        raise ImportError("缺少 torch")
    from PIL import Image

    if device is None:
        device = "cuda" if torch.cuda.is_available() else "cpu"

    samples = dataloader
    feats = []
    for item in samples:
        if isinstance(item, (tuple, list)):
            path = item[0]
        else:
            path = item
        if str(path).endswith(".npy"):
            x = _load_npy_tensor(path).to(device)
        else:
            img = Image.open(path).convert("RGB")
            if transformer is None:
                transformer = _build_transformer()
            x = transformer(img).unsqueeze(0).to(device)
        _CURRENT_ID = os.path.basename(path)
        with torch.no_grad():
            model(x)
    _CURRENT_ID = None
    return feats


def extract3d(dataloader, samples=None, model=None, device=None, fp=None, **kwargs):
    """对 3D 体数据 dataloader 做前向，配合 forward hook 写特征。

    兼容 sol39 Step1.4 的调用顺序：
        extract3d(val_loader, test_samples, model, device, fp=outfile)
    其中 dataloader 来自 ``monai.data.ImageDataset(transform=transformer)``，
    batch 形状为 (B, C, H, W, D)；此处转置为 (B, C, D, H, W) 送入模型。
    samples 为图像路径列表（用于给 print_feature_hook 设置样本 ID）。
    """
    global _CURRENT_ID
    if not HAS_TORCH:
        raise ImportError("缺少 torch")
    if model is None:
        raise ValueError("extract3d 需要 model 参数")
    if device is None:
        device = "cuda" if torch.cuda.is_available() else "cpu"
    model.eval()
    feats = []
    idx = 0
    with torch.no_grad():
        for batch in dataloader:
            if isinstance(batch, (list, tuple)):
                x = batch[0]
            else:
                x = batch
            if isinstance(x, dict):
                x = x.get("image", x.get("img", next(iter(x.values()))))
            if not isinstance(x, torch.Tensor):
                continue
            if x.dim() == 5:
                x = x.permute(0, 1, 4, 2, 3).contiguous()  # (B,C,H,W,D)->(B,C,D,H,W)
            if samples is not None:
                for _ in range(int(x.size(0))):
                    if idx < len(samples):
                        _CURRENT_ID = os.path.basename(str(samples[idx]))
                    idx += 1
            model(x.to(device))
    _CURRENT_ID = None
    return feats


def feature_layer_mapping(model, target_layer=None):
    if not HAS_TORCH:
        raise ImportError("缺少 torch")
    def hook(module, input, output):
        model._last_feature = output
    if target_layer is None:
        return model.register_forward_hook(hook)
    return target_layer.register_forward_hook(hook)


def target_layer_mapping(model, target_name):
    """按名称（或部分匹配）定位模块。"""
    if isinstance(target_name, str):
        for name, module in model.named_modules():
            if name == target_name:
                return module
        for name, module in model.named_modules():
            if target_name in name:
                return module
    return model


def show_cam_on_image(img, cam, target_layer=None, use_rgb=True, reverse=False,
                      alpha=0.4, **kwargs):
    """把 Grad-CAM 激活图叠加到原图，返回 numpy uint8 图像（纯 numpy/matplotlib）。"""
    import matplotlib
    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt

    if hasattr(cam, "detach"):
        cam = cam.detach().cpu().numpy()
    cam = np.asarray(cam, dtype=np.float32)
    while cam.ndim > 2:
        if cam.shape[0] == 1:
            cam = cam[0]
        elif cam.shape[-1] in (1, 3):
            cam = cam[..., 0]
        else:
            cam = cam.mean(axis=0)
    cam = cam - float(cam.min())
    if float(cam.max()) > 1e-6:
        cam = cam / float(cam.max())
    if reverse:
        cam = 1.0 - cam

    from PIL import Image
    if isinstance(img, Image.Image):
        img_np = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
    else:
        img_np = np.asarray(img, dtype=np.float32) / 255.0

    H, W = img_np.shape[:2]
    from PIL import Image as _Img
    heat = _Img.fromarray(np.uint8(255 * cam)).resize((W, H), _Img.BILINEAR)
    heat = np.asarray(heat, dtype=np.float32) / 255.0
    jet = plt.cm.jet(heat)[..., :3].astype(np.float32)
    out = (1 - alpha) * img_np + alpha * jet
    out = np.clip(out * 255.0, 0, 255).astype(np.uint8)
    return out
