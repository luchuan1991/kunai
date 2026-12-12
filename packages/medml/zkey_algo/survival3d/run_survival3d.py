# -*- coding: utf-8 -*-
"""
run_survival3d —— 3D 深度学习生存分析训练引擎（开源实现）。

对齐 Onekey 平台 ``zkey_algo.survival3d.run_survival3d.main`` 的调用接口：
    sur_main(Args)   # Args 为 namedtuple，字段见 sol39 Step1.2 的 params。

输入 split 文件为「3 列 TSV（无表头）」：
    fname \\t event \\t duration
即 sol39 Step0 生成的 ``split_info/train-RND-{idx}.txt`` / ``val-RND-{idx}.txt``。
``data_pattern`` 为 3D nii.gz 目录（如 crop3d/），完整路径 = data_pattern + fname
（fname 缺省扩展名时自动尝试补 ``.nii.gz`` / ``.nii``）。

训练完成后产出（供 sol39 Step4.1 的 get_dl() 读取）：
    {model_root}/{model_name}/viz/BST_TRAIN_RESULTS.txt
    {model_root}/{model_name}/viz/BST_VAL_RESULTS.txt
    每行格式：`fname \\t risk \\t event \\t duration`（fname 为完整路径，
    供 Step4.1 用 os.path.basename 还原 ID）
    - risk 为模型输出的风险分数（越大风险越高）
    - 权重保存为 {model_root}/{model_name}/best_model.pth（按 val C-index 选最优）

模型：复用 ``zkey_algo.classification3d.models.build_model``（num_classes=1 即单输出 risk），
损失为 Cox 负对数偏似然（Breslow 近似，复用 2D survival 实现）。
"""
import os
import random

import numpy as np
import torch
import torch.nn.functional as F
from torch.utils.data import DataLoader, Dataset

from zkey_algo.classification3d.models import build_model
from zkey_algo.classification3d.run_classification3d import Normalize3D
from zkey_algo.survival.run_survival import cox_nll


# --------------------------------------------------------------------------- #
# 数据读取
# --------------------------------------------------------------------------- #
def _resolve_path(data_pattern, fn):
    """把 split 文件里的样本 ID 解析为磁盘路径，自动补 NIfTI 扩展名。"""
    if os.path.isabs(fn):
        p = fn
    else:
        p = os.path.join(data_pattern or "", fn)
    if os.path.exists(p):
        return p
    for ext in (".nii.gz", ".nii"):
        if os.path.exists(p + ext):
            return p + ext
    return p


def _read_split(fname, data_pattern):
    """读 survival split 文件（每行 `fname\\tevent\\tduration`），返回 [(full_path, event, duration), ...]"""
    items = []
    with open(fname, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split("\t") if "\t" in line else line.split()
            if len(parts) < 3:
                continue
            fn = parts[0]
            event = int(float(parts[1]))
            duration = float(parts[2])
            items.append((_resolve_path(data_pattern, fn), event, duration))
    return items


class _Survival3DDataset(Dataset):
    """3D nii.gz 体数据 + 生存标签 (event, duration)。"""

    def __init__(self, items, roi_size=(64, 64, 48), normalize="zscore",
                 in_channels=1, max2use=None):
        self.items = items[:max2use] if max2use else items
        self.roi_size = tuple(int(x) for x in roi_size)  # (H, W, D)
        self.norm = Normalize3D(normalize)
        self.in_channels = in_channels

    def __len__(self):
        return len(self.items)

    def _load_volume(self, path):
        try:
            import nibabel as nib
            return nib.load(path).get_fdata()
        except Exception:
            import SimpleITK as sitk
            return sitk.GetArrayFromImage(sitk.ReadImage(path))

    def __getitem__(self, idx):
        path, event, duration = self.items[idx]
        vol = self._load_volume(path)
        if len(vol.shape) != 3:
            raise ValueError(f"非 3D 数据：{path} shape={vol.shape}")
        vol = self.norm(vol.astype(np.float32))
        # (H, W, D) -> (1, 1, H, W, D) -> resize -> (C, D, H, W)
        t = torch.from_numpy(vol).float().unsqueeze(0).unsqueeze(0)
        t = F.interpolate(t, size=self.roi_size, mode="trilinear", align_corners=False)
        t = t.squeeze(0).squeeze(0).permute(2, 0, 1).unsqueeze(0).contiguous()
        if self.in_channels > 1:
            t = t.repeat(self.in_channels, 1, 1, 1)
        return t, torch.tensor(event, dtype=torch.float32), \
            torch.tensor(duration, dtype=torch.float32), path


# --------------------------------------------------------------------------- #
# 推理 / 指标
# --------------------------------------------------------------------------- #
def _predict(model, loader, device):
    model.eval()
    results = []
    with torch.no_grad():
        for xs, evs, dus, paths in loader:
            xs = xs.to(device)
            risk = model(xs).squeeze(1).clamp(min=-20.0, max=20.0)
            for p, r, e, d in zip(paths, risk.cpu().numpy(),
                                  evs.cpu().numpy(), dus.cpu().numpy()):
                results.append((p, float(r), int(e), float(d)))
    return results


def _cindex(preds):
    try:
        from lifelines.utils import concordance_index
    except Exception:
        return 0.0
    if len(preds) < 2:
        return 0.0
    dur = np.array([p[3] for p in preds])
    risk = np.array([p[1] for p in preds])
    ev = np.array([p[2] for p in preds])
    if len(np.unique(ev)) < 2:
        return 0.0
    return float(concordance_index(dur, -risk, ev))


def _write_results(preds, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for fn, r, e, d in preds:
            f.write(f"{fn}\t{r:.6f}\t{e}\t{d:.4f}\n")


def _save_checkpoint(model, model_dir, cfg):
    import json
    os.makedirs(model_dir, exist_ok=True)
    torch.save({"state_dict": {k: v.cpu().clone() for k, v in model.state_dict().items()},
                "config": cfg}, os.path.join(model_dir, "best_model.pth"))
    viz = os.path.join(model_dir, "viz")
    os.makedirs(viz, exist_ok=True)
    with open(os.path.join(viz, "model_config.json"), "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


# --------------------------------------------------------------------------- #
# 主训练入口
# --------------------------------------------------------------------------- #
def main(args):
    torch.manual_seed(0)
    np.random.seed(0)
    random.seed(0)

    train_items = _read_split(args.train, args.data_pattern)
    val_items = _read_split(args.val, args.data_pattern) if getattr(args, "val", None) else []
    if not train_items:
        raise RuntimeError(f"训练集为空：{args.train} (data_pattern={args.data_pattern})")

    roi_size = tuple(int(x) for x in getattr(args, "roi_size", [64, 64, 48]))
    in_channels = int(getattr(args, "in_channels", 1) or 1)
    model_name = getattr(args, "model_name", "resnet10")
    normalize = getattr(args, "normalize_method", "zscore")
    max2use = getattr(args, "max2use", None)
    epochs = int(getattr(args, "epochs", 30))
    batch_size = int(getattr(args, "batch_size", 4))
    init_lr = float(getattr(args, "init_lr", 1e-3))
    optimizer_name = str(getattr(args, "optimizer", "adam")).lower()
    model_root = getattr(args, "model_root", "dl_models")
    vit_settings = getattr(args, "vit_settings", None)
    model_config = dict(getattr(args, "model_config", {}) or {})
    iters_verbose = int(getattr(args, "iters_verbose", 4))
    val_interval = int(getattr(args, "val_interval", 1))

    train_ds = _Survival3DDataset(train_items, roi_size, normalize, in_channels, max2use)
    val_ds = _Survival3DDataset(val_items, roi_size, normalize, in_channels, max2use) if val_items else None
    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False, num_workers=0) if val_ds else None

    # 模型：num_classes=1 即单输出 risk
    build_kwargs = dict(model_config)
    model = build_model(model_name, num_classes=1, in_channels=in_channels,
                        vit_settings=vit_settings, **build_kwargs)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = model.to(device)
    n_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"[run_survival3d] model={model_name} device={device} roi_size={roi_size} "
          f"train={len(train_items)} val={len(val_items)} epochs={epochs} params={n_params:,}")

    if optimizer_name == "sgd":
        optimizer = torch.optim.SGD(model.parameters(), lr=init_lr, momentum=0.9,
                                    weight_decay=1e-4)
    else:
        optimizer = torch.optim.Adam(model.parameters(), lr=init_lr)

    model_dir = os.path.join(model_root, model_name)
    viz_dir = os.path.join(model_dir, "viz")
    os.makedirs(viz_dir, exist_ok=True)

    cfg = {"model_name": model_name, "num_classes": 1, "in_channels": in_channels,
           "roi_size": list(roi_size), "vit_settings": vit_settings or {},
           "model_config": model_config}

    best_cindex = -1.0
    for epoch in range(1, epochs + 1):
        model.train()
        running = 0.0
        for it, (xs, evs, dus, _) in enumerate(train_loader, 1):
            xs, evs, dus = xs.to(device), evs.to(device), dus.to(device)
            optimizer.zero_grad()
            risk = model(xs).squeeze(1)
            loss = cox_nll(risk, dus, evs)
            loss.backward()
            optimizer.step()
            running += float(loss.item()) * xs.size(0)
            if iters_verbose and it % iters_verbose == 0:
                print(f"  [epoch {epoch}/{epochs} it {it}/{len(train_loader)}] loss={loss.item():.4f}")

        train_preds = _predict(model, train_loader, device)
        val_preds = _predict(model, val_loader, device) if val_loader else train_preds
        val_ci = _cindex(val_preds)
        print(f"[run_survival3d] epoch {epoch}/{epochs} loss={running / len(train_items):.4f} "
              f"val_cindex={val_ci:.4f}")

        if val_ci >= best_cindex:
            best_cindex = val_ci
            _write_results(train_preds, os.path.join(viz_dir, "BST_TRAIN_RESULTS.txt"))
            _write_results(val_preds, os.path.join(viz_dir, "BST_VAL_RESULTS.txt"))
            _save_checkpoint(model, model_dir, cfg)

    print(f"[run_survival3d] done. best_val_cindex={best_cindex:.4f} model_dir={model_dir}")
    return best_cindex
