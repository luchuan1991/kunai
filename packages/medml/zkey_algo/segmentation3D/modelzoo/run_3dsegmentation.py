# -*- coding: utf-8 -*-
"""
开源 3D 分割训练引擎（替代加密 zkey_algo.segmentation3D.modelzoo.run_3dsegmentation）。

数据格式：``train`` 目录下含 images/ 与 masks/ 两个子目录，均为 *.nii.gz，
按 basename 一一对应。valid 为 None 时用 val_size 从训练集切分验证集。

接口与原版对齐：``main(params)``，params 为具名对象，字段：
train/valid/val_size/roi_size/num_classes/model_name/init_lr/batch_size/
epochs/optimizer/val_interval/save_dir/iters_verbose/gpu/max2use。

依赖：torch + monai + nibabel（公开库）。
"""
import glob
import os

import numpy as np
import torch
import torch.nn.functional as F
from torch.utils.data import DataLoader, Dataset

__all__ = ["main", "build_seg_model", "Seg3DDataset"]


def _get(obj, key, default):
    return getattr(obj, key, default)


# --------------------------------------------------------------------------- #
# 模型工厂
# --------------------------------------------------------------------------- #
def build_seg_model(model_name, num_classes=2, in_channels=1, roi_size=(48, 48, 16)):
    """按名称构建 monai 3D 分割模型。失败时回退 UNet。"""
    name = (model_name or "Unet").lower()
    try:
        if name == "vnet":
            from monai.networks.nets import VNet
            return VNet(in_channels=in_channels, out_channels=num_classes,
                        act=("elu", {"inplace": True}))
        if name == "unetr":
            from monai.networks.nets import UNETR
            return UNETR(in_channels=in_channels, out_channels=num_classes,
                         img_size=tuple(int(x) for x in roi_size), spatial_dims=3,
                         norm_name="instance")
        if name == "segresnet":
            from monai.networks.nets import SegResNet
            return SegResNet(in_channels=in_channels, out_channels=num_classes,
                             spatial_dims=3)
    except Exception as e:  # 尺寸/参数不匹配等，回退 UNet
        print(f"[seg3d] 模型 {name} 构建失败（{e}），回退 UNet")
    from monai.networks.nets import UNet
    return UNet(spatial_dims=3, in_channels=in_channels, out_channels=num_classes,
                channels=(16, 32, 64, 128, 256), strides=(2, 2, 2, 2), num_res_units=2)


# --------------------------------------------------------------------------- #
# 数据加载
# --------------------------------------------------------------------------- #
def _load_nii(path):
    import nibabel as nib
    return nib.load(path).get_fdata()


def _pair_dir(train_dir):
    """返回配对的 (image_files, mask_files)。"""
    imgs = sorted(glob.glob(os.path.join(train_dir, "images", "*.nii.gz")))
    msks = sorted(glob.glob(os.path.join(train_dir, "masks", "*.nii.gz")))
    msk_map = {}
    for m in msks:
        base = os.path.basename(m)
        key = base[:-len(".nii.gz")] if base.endswith(".nii.gz") else base
        msk_map[key] = m
    paired_imgs, paired_msks = [], []
    for i in imgs:
        base = os.path.basename(i)
        key = base[:-len(".nii.gz")] if base.endswith(".nii.gz") else base
        if key in msk_map:
            paired_imgs.append(i)
            paired_msks.append(msk_map[key])
    return paired_imgs, paired_msks


class Seg3DDataset(Dataset):
    """加载 nii image/mask → 归一化 → resize 到 roi_size → (C,D,H,W)。"""

    def __init__(self, image_files, mask_files, roi_size=(48, 48, 16)):
        self.image_files = image_files
        self.mask_files = mask_files
        self.roi_size = tuple(int(x) for x in roi_size)  # (H, W, D)

    def __len__(self):
        return len(self.image_files)

    def __getitem__(self, idx):
        img = _load_nii(self.image_files[idx]).astype(np.float32)  # (H,W,D)
        msk = _load_nii(self.mask_files[idx]).astype(np.float32)   # (H,W,D)
        mu, std = img.mean(), img.std()
        std = std if std > 1e-6 else 1.0
        img = (img - mu) / std
        img_t = torch.from_numpy(img).unsqueeze(0).unsqueeze(0)      # (1,1,H,W,D)
        msk_t = torch.from_numpy(msk).unsqueeze(0).unsqueeze(0)      # (1,1,H,W,D)
        img_t = F.interpolate(img_t, size=self.roi_size, mode="trilinear", align_corners=False)
        msk_t = F.interpolate(msk_t, size=self.roi_size, mode="nearest")
        # monai 3D 约定 (B, C, H, W, D)：img 返回 (C,H,W,D)，mask 返回 (1,H,W,D) 供 one-hot
        img_t = img_t.squeeze(0).contiguous()
        msk_t = msk_t.squeeze(0).long().contiguous()
        return img_t, msk_t  # (1,H,W,D), (1,H,W,D)


# --------------------------------------------------------------------------- #
# 训练
# --------------------------------------------------------------------------- #
def _mean_dice(pred_logits, gt, num_classes):
    pred = pred_logits.argmax(dim=1)
    if gt.dim() == 5:
        gt = gt.squeeze(1)
    dices = []
    for c in range(num_classes):
        p = (pred == c).float()
        g = (gt == c).float()
        inter = (p * g).sum()
        d = (2 * inter + 1e-5) / (p.sum() + g.sum() + 1e-5)
        dices.append(d.item())
    return float(np.mean(dices))


def main(params):
    train_dir = _get(params, "train", None)
    valid_dir = _get(params, "valid", None)
    val_size = float(_get(params, "val_size", 0.1))
    roi_size = _get(params, "roi_size", [48, 48, 16])
    num_classes = int(_get(params, "num_classes", 2))
    model_name = _get(params, "model_name", "Unet")
    init_lr = float(_get(params, "init_lr", 1e-3))
    batch_size = int(_get(params, "batch_size", 4))
    epochs = int(_get(params, "epochs", 50))
    optimizer_name = (_get(params, "optimizer", "Adamax") or "Adamax").lower()
    val_interval = int(_get(params, "val_interval", 4))
    save_dir = _get(params, "save_dir", ".")
    iters_verbose = int(_get(params, "iters_verbose", 10))
    max2use = _get(params, "max2use", None)

    if train_dir is None or not os.path.isdir(train_dir):
        raise FileNotFoundError(f"训练数据目录不存在：{train_dir}")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"[seg3d] model={model_name} device={device} roi={roi_size} "
          f"epochs={epochs} batch={batch_size}")

    images, masks = _pair_dir(train_dir)
    if max2use:
        images, masks = images[:int(max2use)], masks[:int(max2use)]
    n = len(images)
    if n == 0:
        raise FileNotFoundError(f"{train_dir} 下未找到配对的 images/masks (*.nii.gz)")

    # train/val 切分
    rng = np.random.RandomState(0)
    idx = rng.permutation(n)
    n_val = max(1, int(round(n * val_size)))
    val_idx, tr_idx = idx[:n_val], idx[n_val:]
    tr_imgs = [images[i] for i in tr_idx]
    tr_msks = [masks[i] for i in tr_idx]
    va_imgs = [images[i] for i in val_idx]
    va_msks = [masks[i] for i in val_idx]
    print(f"[seg3d] train={len(tr_imgs)} val={len(va_imgs)}")

    train_ds = Seg3DDataset(tr_imgs, tr_msks, roi_size)
    val_ds = Seg3DDataset(va_imgs, va_msks, roi_size)
    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_ds, batch_size=1, shuffle=False, num_workers=0)

    model = build_seg_model(model_name, num_classes, roi_size=roi_size).to(device)
    n_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"[seg3d] 可训练参数 {n_params:,}")

    from monai.losses import DiceCELoss
    criterion = DiceCELoss(to_onehot_y=True, softmax=True, squared_pred=True)
    if optimizer_name == "sgd":
        optimizer = torch.optim.SGD(model.parameters(), lr=init_lr, momentum=0.9, weight_decay=1e-4)
    elif optimizer_name == "adam":
        optimizer = torch.optim.Adam(model.parameters(), lr=init_lr, weight_decay=1e-4)
    else:  # Adamax
        optimizer = torch.optim.Adamax(model.parameters(), lr=init_lr, weight_decay=1e-4)

    best_dice = -1.0
    for epoch in range(1, epochs + 1):
        model.train()
        running_loss = 0.0
        for it, (x, y) in enumerate(train_loader, 1):
            x, y = x.to(device), y.to(device)
            optimizer.zero_grad()
            logits = model(x)
            loss = criterion(logits, y)
            loss.backward()
            optimizer.step()
            running_loss += loss.item() * x.size(0)
            if iters_verbose and it % iters_verbose == 0:
                print(f"  [epoch {epoch}/{epochs} it {it}/{len(train_loader)}] loss={loss.item():.4f}")
        avg_loss = running_loss / max(len(tr_imgs), 1)
        print(f"[epoch {epoch}/{epochs}] train loss={avg_loss:.4f}")

        if epoch % val_interval == 0 or epoch == epochs:
            model.eval()
            val_dices = []
            with torch.no_grad():
                for x, y in val_loader:
                    x, y = x.to(device), y.to(device)
                    logits = model(x)
                    val_dices.append(_mean_dice(logits, y, num_classes))
            mean_dice = float(np.mean(val_dices)) if val_dices else 0.0
            print(f"  val mean-dice={mean_dice:.4f}")
            if mean_dice > best_dice:
                best_dice = mean_dice
                _save(model, model_name, save_dir)

    if best_dice < 0:
        _save(model, model_name, save_dir)
    out_ckpt = os.path.join(save_dir, model_name, f"{model_name}.pth")
    print(f"[seg3d] 完成，best val dice={best_dice:.4f}，模型已保存 {out_ckpt}")


def _save(model, model_name, save_dir):
    out_dir = os.path.join(save_dir, model_name)
    os.makedirs(out_dir, exist_ok=True)
    torch.save({"model_name": model_name, "state_dict": model.state_dict()},
               os.path.join(out_dir, f"{model_name}.pth"))
