# -*- coding: utf-8 -*-
"""
run_survival —— 2D 深度学习生存分析训练引擎（开源实现）。

对齐 Onekey 平台 `zkey_algo.survival.run_survival.main` 的调用接口：
    sur_main(Args)   # Args 为 namedtuple，字段见 sol26/train.py 的 params。

输入 split 文件为「3 列 TSV（无表头）」：
    fname \\t event \\t duration
即 sol26/dataset.py Step0 生成的 `split_info/train-RND-{idx}.txt` / `val-RND-{idx}.txt`。

训练完成后产出（供 sol26/eval.py 的 get_dl() 读取）：
    {model_root}/{model_name}/viz/BST_TRAIN_RESULTS.txt
    {model_root}/{model_name}/viz/BST_VAL_RESULTS.txt
    每行格式：`fname \\t risk \\t event \\t duration`
    - risk 为模型输出的风险分数（越大风险越高）
    - 权重保存为 {model_root}/{model_name}/best_model.pth（按 val C-index 选最优 epoch）

模型：复用 `zkey_algo.classification.run_classification.build_model`，
把分类头改写为「单输出 risk」（num_classes=1）。损失为 Cox 负对数偏似然（Breslow 近似）。
"""
import os
import random

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader, Dataset

from zkey_algo.classification import run_classification as rc


# --------------------------------------------------------------------------- #
# 数据读取
# --------------------------------------------------------------------------- #
def _read_split_survival(fname, data_pattern):
    """读 survival split 文件（每行 `fname\\tevent\\tduration`），返回 [(abs_path, event, duration), ...]"""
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
            items.append((os.path.join(data_pattern, fn), event, duration))
    return items


class _SurvivalDataset(Dataset):
    """2D 图像 + 生存标签 (event, duration)。"""

    def __init__(self, items, is_train=False, normalize="imagenet", in_channels=3):
        self.items = items
        self.is_train = is_train
        self.in_channels = in_channels
        try:
            from torchvision import transforms
        except Exception as e:  # pragma: no cover
            raise ImportError("缺少 torchvision，请先安装") from e

        if normalize in ("imagenet", None):
            mean, std = [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]
        else:
            mean, std = [0.5, 0.5, 0.5], [0.5, 0.5, 0.5]
        self.mean = list(mean)
        self.std = list(std)

        if is_train:
            self.tf = transforms.Compose([
                transforms.RandomResizedCrop(224),
                transforms.RandomHorizontalFlip(),
                transforms.ToTensor(),
                transforms.Normalize(mean=mean, std=std),
            ])
        else:
            self.tf = transforms.Compose([
                transforms.Resize(256),
                transforms.CenterCrop(224),
                transforms.ToTensor(),
                transforms.Normalize(mean=mean, std=std),
            ])

    def __len__(self):
        return len(self.items)

    def _load_npy(self, path):
        """加载多通道 npy（(H,W,C) 或 (C,H,W)），返回 (C,224,224) 归一化张量。"""
        arr = np.load(path, allow_pickle=True)
        if arr.ndim == 2:
            arr = arr[..., None]
        if arr.ndim == 3 and 1 < arr.shape[-1] <= 64 and arr.shape[-1] < arr.shape[0]:
            arr = arr.transpose(2, 0, 1)
        C = arr.shape[0]
        x = torch.from_numpy(arr.astype(np.float32))
        if float(x.max()) > 1.5:
            x = x / 255.0
        if x.shape[-1] != 224 or x.shape[-2] != 224:
            x = F.interpolate(x.unsqueeze(0), size=(224, 224),
                              mode="bilinear", align_corners=False).squeeze(0)
        mean = list(self.mean[:C])
        std = list(self.std[:C])
        if len(mean) < C:
            mean = mean + [0.5] * (C - len(mean))
            std = std + [0.5] * (C - len(std))
        mean = torch.tensor(mean, dtype=torch.float32).view(-1, 1, 1)
        std = torch.tensor(std, dtype=torch.float32).view(-1, 1, 1)
        x = (x - mean) / std
        return x

    def __getitem__(self, idx):
        path, event, duration = self.items[idx]
        if str(path).endswith(".npy"):
            x = self._load_npy(path)
        else:
            from PIL import Image
            img = Image.open(path).convert("RGB")
            x = self.tf(img)
        return x, torch.tensor(event, dtype=torch.float32), \
            torch.tensor(duration, dtype=torch.float32), os.path.basename(path)


# --------------------------------------------------------------------------- #
# Cox 负对数偏似然（Breslow 近似）
# --------------------------------------------------------------------------- #
def cox_nll(risk, duration, event):
    """risk: (B,) 风险分数（越大风险越高）；duration: (B,)；event: (B,) 0/1。"""
    risk = torch.clamp(risk, min=-20.0, max=20.0)  # 防止发散导致 exp 爆炸
    order = torch.argsort(duration, descending=True)
    risk = risk[order]
    event = event[order]
    exp_risk = torch.exp(risk - risk.max())  # 数值稳定
    cumsum = torch.cumsum(exp_risk, dim=0)
    log_cumsum = torch.log(cumsum + 1e-12)
    terms = (log_cumsum - risk) * event
    n_events = event.sum().clamp(min=1.0)
    return terms.sum() / n_events


# --------------------------------------------------------------------------- #
# 推理 / 指标
# --------------------------------------------------------------------------- #
def _predict_survival(model, loader, device):
    model.eval()
    results = []
    with torch.no_grad():
        for xs, evs, dus, fnames in loader:
            xs = xs.to(device)
            risk = model(xs).squeeze(1).clamp(min=-20.0, max=20.0)
            for fn, r, e, d in zip(fnames, risk.cpu().numpy(),
                                   evs.cpu().numpy(), dus.cpu().numpy()):
                results.append((fn, float(r), int(e), float(d)))
    return results


def _cindex(preds):
    """按 lifelines 约定：concordance_index(duration, -risk, event)。"""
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


# --------------------------------------------------------------------------- #
# 主训练入口
# --------------------------------------------------------------------------- #
def main(args):
    torch.manual_seed(0)
    np.random.seed(0)
    random.seed(0)

    train_items = _read_split_survival(args.train, args.data_pattern)
    val_items = _read_split_survival(args.valid, args.data_pattern)
    test_file = getattr(args, "test", None)
    test_items = _read_split_survival(test_file, args.data_pattern) if test_file else []
    if not train_items:
        raise RuntimeError(f"训练集为空：{args.train} (data_pattern={args.data_pattern})")

    in_channels = int(getattr(args, "in_channels", 3) or 3)
    train_ds = _SurvivalDataset(train_items, is_train=True,
                                normalize=args.normalize_method, in_channels=in_channels)
    val_ds = _SurvivalDataset(val_items, is_train=False,
                              normalize=args.normalize_method, in_channels=in_channels)
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True,
                              num_workers=0, drop_last=False)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False,
                            num_workers=0)

    model = rc.build_model(args.model_name, 1, pretrained=args.pretrained,
                           in_channels=in_channels,
                           vit_settings=getattr(args, "vit_settings", None))
    model = rc._adapt_in_channels(model, in_channels)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = model.to(device)
    print(f"[run_survival] model={args.model_name} device={device} "
          f"train={len(train_items)} val={len(val_items)} epochs={args.epochs}")

    if getattr(args, "optimizer", "sgd") == "sgd":
        optimizer = torch.optim.SGD(model.parameters(), lr=args.init_lr,
                                    momentum=0.9, weight_decay=1e-4)
    else:
        optimizer = torch.optim.Adam(model.parameters(), lr=args.init_lr)

    scheduler = torch.optim.lr_scheduler.StepLR(
        optimizer, step_size=max(1, int(args.epochs) // 3), gamma=0.1)

    model_dir = os.path.join(args.model_root, args.model_name)
    viz_dir = os.path.join(model_dir, "viz")
    os.makedirs(model_dir, exist_ok=True)
    os.makedirs(viz_dir, exist_ok=True)

    best_cindex, best_state = -1.0, None
    for epoch in range(1, int(args.epochs) + 1):
        model.train()
        running = 0.0
        for xs, evs, dus, _ in train_loader:
            xs, evs, dus = xs.to(device), evs.to(device), dus.to(device)
            optimizer.zero_grad()
            risk = model(xs).squeeze(1)
            loss = cox_nll(risk, dus, evs)
            loss.backward()
            optimizer.step()
            running += float(loss.item()) * xs.size(0)
        scheduler.step()

        train_preds = _predict_survival(model, train_loader, device)
        val_preds = _predict_survival(model, val_loader, device)
        val_ci = _cindex(val_preds)
        print(f"[run_survival] epoch {epoch}/{args.epochs} "
              f"loss={running / len(train_items):.4f} val_cindex={val_ci:.4f}")

        if val_ci >= best_cindex:
            best_cindex = val_ci
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}
            _write_results(train_preds, os.path.join(viz_dir, "BST_TRAIN_RESULTS.txt"))
            _write_results(val_preds, os.path.join(viz_dir, "BST_VAL_RESULTS.txt"))
            torch.save(best_state, os.path.join(model_dir, "best_model.pth"))

    # 用最优权重对测试集（若有）推理，写 BST_TEST_RESULTS.txt，供 eval 汇总
    if test_items and best_state is not None:
        model.load_state_dict(best_state)
        model.eval()
        test_ds = _SurvivalDataset(test_items, is_train=False,
                                   normalize=args.normalize_method, in_channels=in_channels)
        test_loader = DataLoader(test_ds, batch_size=args.batch_size, shuffle=False,
                                 num_workers=0)
        test_preds = _predict_survival(model, test_loader, device)
        _write_results(test_preds, os.path.join(viz_dir, "BST_TEST_RESULTS.txt"))
        print(f"[run_survival] 已对 test({len(test_items)}) 推理，"
              f"test_cindex={_cindex(test_preds):.4f}")

    print(f"[run_survival] done. best_val_cindex={best_cindex:.4f} "
          f"model_dir={model_dir}")
    return best_cindex
