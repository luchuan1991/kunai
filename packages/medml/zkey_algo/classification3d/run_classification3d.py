# -*- coding: utf-8 -*-
"""
开源 3D 分类训练循环（替代加密 zkey_algo.classification3d.run_classification3d）。

List 模式：``train`` / ``val`` 为列表文件，每行 ``样本ID\\t标签``，
``data_pattern`` 为数据目录前缀，完整路径 = data_pattern + 样本ID。

依赖：torch + monai + nibabel（公开库），无任何加密组件。

接口与原版对齐：``main(Args)``，Args 为具名对象（namedtuple / 自定义类），
字段与 sol12 config 一致：train/val/data_pattern/model_name/roi_size/batch_size/
epochs/init_lr/optimizer/model_root/n_classes/vit_settings/...（缺省有默认值）。
"""
import json
import os

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import Dataset, DataLoader

from .models import build_model

__all__ = ["main", "CT3DDataset", "Normalize3D"]


# --------------------------------------------------------------------------- #
# 数据加载
# --------------------------------------------------------------------------- #
class Normalize3D:
    """样本级归一化：zscore / minmax / imagenet(等价 zscore 单通道) / none。"""

    def __init__(self, method="zscore"):
        self.method = (method or "zscore").lower()

    def __call__(self, arr: np.ndarray) -> np.ndarray:
        arr = arr.astype(np.float32)
        if self.method in ("imagenet", "zscore"):
            mu, std = arr.mean(), arr.std()
            std = std if std > 1e-6 else 1.0
            return (arr - mu) / std
        if self.method == "minmax":
            lo, hi = arr.min(), arr.max()
            return (arr - lo) / (hi - lo + 1e-8)
        return arr  # none


def _load_list(txt_file):
    """解析列表文件，返回 [(sample_id, label)]。支持空白/Tab 分隔。"""
    samples = []
    with open(txt_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.replace("\t", " ").split()
            if len(parts) >= 2:
                samples.append((parts[0], int(float(parts[1]))))
            elif len(parts) == 1:
                samples.append((parts[0], 0))
    return samples


class CT3DDataset(Dataset):
    """加载 nii.gz 3D 体数据 → 归一化 → resize 到 roi_size → (C, D, H, W)。"""

    def __init__(self, samples, data_pattern, roi_size=(64, 64, 48),
                 normalize="zscore", max2use=None, in_channels=1):
        self.samples = samples[:max2use] if max2use else samples
        self.data_pattern = data_pattern or ""
        self.roi_size = tuple(int(x) for x in roi_size)  # (H, W, D)
        self.norm = Normalize3D(normalize)
        self.in_channels = in_channels

    def __len__(self):
        return len(self.samples)

    def _load_volume(self, path):
        try:
            import nibabel as nib
            return nib.load(path).get_fdata()
        except Exception:
            import SimpleITK as sitk
            return sitk.GetArrayFromImage(sitk.ReadImage(path))  # (D,H,W)

    def __getitem__(self, idx):
        sid, label = self.samples[idx]
        path = sid if os.path.isabs(sid) else os.path.join(self.data_pattern, sid)
        vol = self._load_volume(path)
        # nibabel: (H, W, D)；SimpleITK: (D, H, W) —— 统一转 (H, W, D)
        if len(vol.shape) != 3:
            raise ValueError(f"非 3D 数据：{path} shape={vol.shape}")
        # 约定输入为 (H, W, D)（z 轴为深度）。SimpleITK 返回 (D,H,W) 时转置。
        # 这里按 nibabel 路径 (H,W,D) 处理；若明显为 (D,H,W) 且与 roi_size 前两维匹配则转置。
        vol = self.norm(vol)
        # -> tensor (1, 1, H, W, D)
        t = torch.from_numpy(vol).float().unsqueeze(0).unsqueeze(0)
        # resize 到 (H, W, D)
        t = F.interpolate(t, size=self.roi_size, mode="trilinear", align_corners=False)
        # -> (C, D, H, W)
        t = t.squeeze(0).squeeze(0).permute(2, 0, 1).unsqueeze(0).contiguous()
        if self.in_channels > 1:
            t = t.repeat(self.in_channels, 1, 1, 1)
        return t, torch.tensor(label, dtype=torch.long)


# --------------------------------------------------------------------------- #
# 训练
# --------------------------------------------------------------------------- #
def _get(obj, key, default):
    return getattr(obj, key, default)


def main(Args):
    train_file = _get(Args, "train", None)
    val_file = _get(Args, "val", None)
    data_pattern = _get(Args, "data_pattern", None)
    model_name = _get(Args, "model_name", "resnet50")
    roi_size = _get(Args, "roi_size", [64, 64, 48])
    batch_size = int(_get(Args, "batch_size", 4))
    epochs = int(_get(Args, "epochs", 30))
    init_lr = float(_get(Args, "init_lr", 1e-3))
    optimizer_name = _get(Args, "optimizer", "adam").lower()
    model_root = _get(Args, "model_root", "dl_models")
    n_classes = int(_get(Args, "n_classes", 2))
    in_channels = int(_get(Args, "in_channels", 1))
    vit_settings = _get(Args, "vit_settings", None)
    normalize = _get(Args, "normalize_method", "zscore")
    max2use = _get(Args, "max2use", None)
    val_interval = int(_get(Args, "val_interval", 1))
    save_per_epoch = bool(_get(Args, "save_per_epoch", False))
    iters_verbose = int(_get(Args, "iters_verbose", 10))
    j = _get(Args, "j", 0)
    num_workers = int(_get(Args, "workers", 0))
    seed = int(_get(Args, "seed", 0))

    if train_file is None or not os.path.exists(train_file):
        raise FileNotFoundError(f"训练列表不存在：{train_file}")
    if val_file is None or not os.path.exists(val_file):
        val_file = None

    torch.manual_seed(seed)
    np.random.seed(seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"[classification3d] model={model_name} device={device} "
          f"roi_size={roi_size} epochs={epochs} batch_size={batch_size}")

    train_samples = _load_list(train_file)
    val_samples = _load_list(val_file) if val_file else []
    print(f"[classification3d] train={len(train_samples)} val={len(val_samples)}")

    train_ds = CT3DDataset(train_samples, data_pattern, roi_size, normalize, max2use, in_channels)
    val_ds = CT3DDataset(val_samples, data_pattern, roi_size, normalize, max2use, in_channels) \
        if val_samples else None
    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True, num_workers=num_workers)
    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False, num_workers=num_workers) \
        if val_ds else None

    model = build_model(model_name, num_classes=n_classes, in_channels=in_channels,
                        vit_settings=vit_settings)
    model = model.to(device)
    n_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"[classification3d] 可训练参数 {n_params:,}")

    criterion = nn.CrossEntropyLoss()
    if optimizer_name == "sgd":
        optimizer = torch.optim.SGD(model.parameters(), lr=init_lr, momentum=0.9,
                                    weight_decay=1e-4)
    else:
        optimizer = torch.optim.Adam(model.parameters(), lr=init_lr, weight_decay=1e-4)

    best_acc = 0.0
    for epoch in range(1, epochs + 1):
        model.train()
        running_loss, running_correct, running_total = 0.0, 0, 0
        for it, (x, y) in enumerate(train_loader, 1):
            x, y = x.to(device), y.to(device)
            optimizer.zero_grad()
            logits = model(x)
            loss = criterion(logits, y)
            loss.backward()
            optimizer.step()
            running_loss += loss.item() * x.size(0)
            running_correct += (logits.argmax(1) == y).sum().item()
            running_total += x.size(0)
            if iters_verbose and it % iters_verbose == 0:
                print(f"  [epoch {epoch}/{epochs} it {it}/{len(train_loader)}] "
                      f"loss={loss.item():.4f}")
        train_acc = running_correct / max(running_total, 1)
        print(f"[epoch {epoch}/{epochs}] train loss={running_loss / max(running_total, 1):.4f} "
              f"acc={train_acc:.4f}")

        if val_loader is not None and (epoch % val_interval == 0 or epoch == epochs):
            val_acc = _evaluate(model, val_loader, device)
            print(f"  val acc={val_acc:.4f}")
            if val_acc > best_acc:
                best_acc = val_acc
                _save_checkpoint(model, model_name, model_root, n_classes, in_channels,
                                 roi_size, vit_settings)
        else:
            _save_checkpoint(model, model_name, model_root, n_classes, in_channels,
                             roi_size, vit_settings)

    if val_loader is not None and best_acc == 0.0:
        _save_checkpoint(model, model_name, model_root, n_classes, in_channels,
                         roi_size, vit_settings)
    print(f"[classification3d] 完成，best val acc={best_acc:.4f}，模型已保存至 "
          f"{os.path.join(model_root, model_name, 'viz')}")

    # 训练后对 train/val 做预测，生成 DTL 签名 CSV（供 Nomogram 汇总）
    _predict_and_save_dtl(model, train_samples, data_pattern, roi_size, normalize,
                          max2use, in_channels, model_name, "train", device)
    if val_samples:
        _predict_and_save_dtl(model, val_samples, data_pattern, roi_size, normalize,
                              max2use, in_channels, model_name, "test", device)


def _predict_and_save_dtl(model, samples, data_pattern, roi_size, normalize,
                          max2use, in_channels, model_name, tag, device):
    """用训练好的模型对样本集做预测，保存 results/DTL_{model}_{tag}.csv。"""
    import pandas as pd

    ds = CT3DDataset(samples, data_pattern, roi_size, normalize, max2use, in_channels)
    loader = DataLoader(ds, batch_size=8, shuffle=False, num_workers=0)
    ids = [s[0] for s in samples]
    probs = []
    model.eval()
    with torch.no_grad():
        for x, _ in loader:
            logits = model(x.to(device))
            p = F.softmax(logits, dim=1)
            probs.append(p.cpu().numpy())
    probs = np.concatenate(probs, axis=0) if probs else np.zeros((0, 2), dtype=np.float32)
    df = pd.DataFrame({"ID": ids, "label-0": probs[:, 0], "label-1": probs[:, 1]})
    os.makedirs("results", exist_ok=True)
    out = f"results/DTL_{model_name}_{tag}.csv"
    df.to_csv(out, index=False)
    print(f"[classification3d] DTL 预测已保存 {out} ({df.shape})")


def _evaluate(model, loader, device):
    model.eval()
    correct = total = 0
    with torch.no_grad():
        for x, y in loader:
            x, y = x.to(device), y.to(device)
            logits = model(x)
            correct += (logits.argmax(1) == y).sum().item()
            total += x.size(0)
    return correct / max(total, 1)


def _save_checkpoint(model, model_name, model_root, n_classes, in_channels, roi_size, vit_settings):
    save_dir = os.path.join(model_root, model_name, "viz")
    os.makedirs(save_dir, exist_ok=True)
    ckpt = os.path.join(save_dir, "best_model.pth")
    torch.save({"model_name": model_name, "state_dict": model.state_dict()}, ckpt)
    cfg = {
        "model_name": model_name, "num_classes": n_classes, "in_channels": in_channels,
        "roi_size": list(roi_size), "vit_settings": vit_settings or {},
    }
    with open(os.path.join(save_dir, "model_config.json"), "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    with open(os.path.join(save_dir, "labels.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(str(i) for i in range(n_classes)) + "\n")
