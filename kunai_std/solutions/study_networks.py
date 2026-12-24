"""本地队列上的小型 CPU 训练实验。缓存图像输入，模型在每次运行时重新训练。"""
from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path

import numpy as np
import torch
from torch import nn

from . import workspace


def _ct_input(image_path, mask_path):
    import nibabel as nib
    from scipy.ndimage import zoom

    image = nib.load(image_path).get_fdata(dtype=np.float32)
    mask = np.asarray(nib.load(mask_path).dataobj) > 0
    if image.shape != mask.shape or not mask.any() or not np.isfinite(image).all():
        raise ValueError(f"无法读取配对体积与标注 {image_path.name}")
    lo, hi = np.percentile(image, [1, 99.5])
    image = np.clip((image - float(lo)) / max(float(hi-lo), 1e-6), 0, 1)
    # 分割只读取全图，病灶中心裁剪仅供有人工标注的分类及生存任务。
    scale = np.array([48, 48, 16]) / image.shape
    full = zoom(image, scale, order=1).transpose(2, 0, 1)
    target = np.zeros((16, 48, 48), dtype=bool)
    ix, iy, iz = np.floor((np.argwhere(mask) + 0.5) * scale).astype(int).T
    target[iz, ix, iy] = True
    z = int(mask.sum(axis=(0, 1)).argmax())
    center = np.argwhere(mask[:, :, z]).mean(axis=0).astype(int)
    crop = np.pad(image, ((24, 24), (24, 24), (4, 4)), mode="edge")
    x, y = center
    region = crop[x:x+48, y:y+48, z:z+8]
    block = region.reshape(24, 2, 24, 2, 8).mean(axis=(1, 3)).transpose(2, 0, 1)
    return {"block": block, "full": full, "target": target}


def _tile_features(path):
    from .study import _thumbnail

    rgb = np.asarray(_thumbnail(path).resize((256, 256)), dtype=np.float32) / 255
    tiles = rgb.reshape(8, 32, 8, 32, 3).transpose(0, 2, 1, 3, 4).reshape(64, -1, 3)
    return {"tiles": np.column_stack([tiles.mean(1), tiles.std(1)])}


def _inputs(root, ids, pathology):
    folder = root / ("multi_modal_omics/pathology" if pathology else "CT")
    paths = []
    digest = hashlib.sha256(str(folder).encode())
    for key in ids:
        files = [folder / (key.removesuffix(".nii.gz") + ".svs")] if pathology else [
            folder / name / key for name in ("images", "masks")]
        for path in files:
            stat = path.stat()
            digest.update(f"{path.name}:{stat.st_size}:{stat.st_mtime_ns}".encode())
        paths.append(files)
    version = 1 if pathology else 2
    cache = workspace.STATE / "_features" / f"tensor-v{version}-{digest.hexdigest()}.npz"
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        rows = [_tile_features(*pair) if pathology else _ct_input(*pair) for pair in paths]
        with tempfile.TemporaryDirectory(dir=cache.parent) as tmp:
            stage = Path(tmp) / "input.npz"
            np.savez(stage, **{k: np.stack([r[k] for r in rows]) for k in rows[0]})
            os.replace(stage, cache)
    return np.load(cache, allow_pickle=False)


class TileEncoder(nn.Module):
    def __init__(self, transformer):
        super().__init__()
        self.project = nn.Linear(6, 12)
        self.context = nn.TransformerEncoderLayer(12, 3, 24, dropout=0, batch_first=True) if transformer else nn.Identity()
        self.attention = nn.Linear(12, 1)

    def forward(self, tiles):
        hidden = self.context(self.project(tiles).tanh())
        weights = self.attention(hidden).softmax(dim=1)
        return (weights * hidden).sum(dim=1)


def _encoder(key):
    if key in ("mil", "transformer"):
        return TileEncoder(key == "transformer")
    if key == "cnn3":
        return nn.Sequential(nn.Conv3d(1, 6, 3, stride=2, padding=1), nn.BatchNorm3d(6), nn.ReLU(),
                             nn.Conv3d(6, 12, 3, stride=2, padding=1), nn.BatchNorm3d(12), nn.ReLU(),
                             nn.AdaptiveAvgPool3d(1), nn.Flatten())
    channels = 1 if key == "cnn2" else 3
    return nn.Sequential(nn.Conv2d(channels, 8, 3, padding=1), nn.BatchNorm2d(8), nn.ReLU(),
                         nn.MaxPool2d(2), nn.Conv2d(8, 12, 3, padding=1), nn.BatchNorm2d(12),
                         nn.ReLU(), nn.AdaptiveAvgPool2d(1), nn.Flatten())


def _cox_loss(risk, duration, event):
    # Breslow 同时事件使用同一个风险集，分母包含事件时刻仍在随访的所有人。
    at_risk = duration[None, :] >= duration[:, None]
    log_total = torch.logsumexp(risk[None, :].masked_fill(~at_risk, -torch.inf), dim=1)
    return (log_total - risk)[event].mean()


def learn(key, root, data, train):
    pathology = key in ("mil", "transformer")
    with _inputs(root, data.index, pathology) as arrays:
        if pathology:
            inputs = torch.from_numpy(arrays["tiles"])
        else:
            block = torch.from_numpy(arrays["block"])
            inputs = {"cnn2": block[:, 4:5], "cnn25": block[:, 3:6], "cnn3": block[:, None]}[key]
    sample = data.loc[train]
    survival = "duration" in sample
    if survival:
        event = torch.tensor(sample.event.values, dtype=torch.bool)
        duration = torch.tensor(sample.duration.values, dtype=torch.float64)
        if not event.any() or not torch.isfinite(duration).all():
            raise ValueError("训练队列缺少有效的随访时间或目标事件")
        outputs = 1
    else:
        classes, labels = np.unique(sample.label, return_inverse=True)
        labels = torch.tensor(labels, dtype=torch.long)
        outputs = len(classes)
    history = []
    with torch.random.fork_rng(devices=[]):
        torch.random.default_generator.manual_seed(42)
        encoder = _encoder(key)
        model = nn.Sequential(encoder, nn.Linear(12, outputs))
        optimizer = torch.optim.Adam(model.parameters(), lr=0.008)
        x = inputs[train]
        for _ in range(12):
            optimizer.zero_grad()
            logits = model(x)
            if survival:
                loss = _cox_loss(logits[:, 0], duration, event)
            else:
                loss = nn.functional.cross_entropy(logits, labels)
            loss.backward()
            optimizer.step()
            history.append(round(loss.item(), 6))
        model.eval()
        with torch.no_grad():
            embeddings = encoder(inputs).numpy()
    objective = "Cox 部分似然（Breslow）" if survival else "交叉熵"
    return embeddings, dict(model=key, loss=objective, history=history, seed=42,
                            optimizer="Adam", lr=0.008, train=len(sample), torch=str(torch.__version__))


def segment(root, cohort):
    from ..dl.segmentation import SegConfig, _loss_fn, build_unet, dice

    train = cohort.group.eq("train").to_numpy()
    if not train.any() or train.all() or not cohort.group.isin(["train", "val"]).all():
        raise ValueError("分割示例需要独立的 train 和 val 分组")
    with _inputs(root, cohort.index, False) as arrays:
        full = torch.from_numpy(arrays["full"])
        masks = arrays["target"]
    if not masks.any(axis=(1, 2, 3)).all():
        raise ValueError("下采样后存在空掩膜，请检查图像与标注")
    history = []
    with torch.random.fork_rng(devices=[]):
        torch.random.default_generator.manual_seed(42)
        model = build_unet(base=4, depth=2)
        opt = torch.optim.Adam(model.parameters(), lr=0.004)
        loss_fn = _loss_fn(SegConfig(loss="dice_bce", pos_weight=12.0))
        # 每轮仅在训练队列按例抽取最大病灶层和随机层，推理覆盖留出队列所有层。
        patients = torch.from_numpy(np.flatnonzero(train)).repeat(2)
        largest = torch.from_numpy(masks[train].sum((2, 3)).argmax(1))
        targets = torch.from_numpy(masks)
        for _ in range(6):
            layers = torch.cat([largest, torch.randint(16, largest.shape)])
            total = 0.0
            for batch in torch.randperm(len(patients)).split(32):
                p, z = patients[batch], layers[batch]
                opt.zero_grad()
                loss = loss_fn(model(full[p, z, None]), targets[p, z, None].float())
                loss.backward()
                opt.step()
                total += loss.item() * len(batch)
            history.append(round(total / len(patients), 6))
        model.eval()
        with torch.no_grad():
            images = full[~train].flatten(0, 1).unsqueeze(1)
            outputs = torch.cat([model(x) > 0 for x in images.split(64)])
            pred = outputs.numpy().reshape(masks[~train].shape)
    fixed = np.broadcast_to(masks[train].mean(0) >= 0.05, pred.shape)
    rows = []
    for name, predictions in [("空间先验", fixed), ("2D U-Net", pred)]:
        scores = [dice(p, gt) for p, gt in zip(predictions, masks[~train])]
        rows.append([name, np.mean(scores), np.std(scores), int(np.sum(np.array(scores) == 0))])
    return dict(source="Kunai 医工研究示例库 · CT/images + masks",
                method="全图缩放至 48×48×16，原标注前景投影至同一网格。按原表分组，训练集掩膜频率 5% 为空间先验。"
                       "2D U-Net 在最大病灶层及随机层训练 6 轮，Adam 学习率 0.004，Dice + 加权 BCE（正类权重 12），随机种子 42。"
                       "留出集逐层预测，固定阈值 0.5，按患者计算体积 Dice",
                summary=f"训练 {train.sum()} 例，留出 {(~train).sum()} 例。U-Net 与空间先验的平均 Dice 差 {rows[1][1]-rows[0][1]:+.3f}",
                columns=["模型", "平均 Dice", "标准差", "零重叠例数"], rows=rows,
                training=[dict(model="unet", name="2D U-Net", loss="Dice + 加权 BCE", history=history,
                               seed=42, train=int(train.sum()), optimizer="Adam", lr=0.004, torch=str(torch.__version__))])

