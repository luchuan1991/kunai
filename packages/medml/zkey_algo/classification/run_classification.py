# -*- coding: utf-8 -*-
"""
run_classification —— 深度学习分类训练引擎（开源实现）。

对齐 Onekey 平台 `zkey_algo.classification.run_classification.main` 的调用接口：
    clf_main(Args)  # Args 为 namedtuple，字段见 sol5/train.py 的 params。

训练完成后产出（供 sol5/eval.py 读取）：
    {model_root}/{model_name}/viz/BST_TRAIN_RESULTS.txt
    {model_root}/{model_name}/viz/BST_VAL_RESULTS.txt
    每行格式：`fname \\t pred_score \\t pred_label \\t gt`
    - pred_score 为「预测类别的置信度」（softmax 后 argmax 对应类概率）
    - pred_label 为 argmax 类别
    - gt 为真实标签
"""
import os
import random

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader, Dataset

IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


# --------------------------------------------------------------------------- #
# 数据读取
# --------------------------------------------------------------------------- #
def _read_labels(labels_file):
    with open(labels_file, encoding="utf-8") as f:
        return [ln.strip() for ln in f if ln.strip()]


def _read_split(fname, data_pattern, max2use=None):
    """读 split 文件（每行 `fname\\tlabel`），返回 [(abs_path, label), ...]"""
    items = []
    with open(fname, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split("\t") if "\t" in line else line.split()
            if len(parts) < 2:
                continue
            fn, lab = parts[0], int(float(parts[1]))
            items.append((os.path.join(data_pattern, fn), lab))
    if max2use:
        items = items[: int(max2use)]
    return items


class _ImageDataset(Dataset):
    def __init__(self, items, is_train=False, normalize="imagenet", in_channels=3):
        self.items = items
        self.is_train = is_train
        self.in_channels = in_channels
        try:
            from torchvision import transforms
        except Exception as e:  # pragma: no cover
            raise ImportError("缺少 torchvision，请先安装") from e

        mean, std = IMAGENET_MEAN, IMAGENET_STD
        if normalize not in ("imagenet", None):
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
        """加载多通道 npy（(H,W,C) uint8 或 float），返回 (C,224,224) 归一化张量。"""
        arr = np.load(path, allow_pickle=True)
        if arr.ndim == 2:
            arr = arr[..., None]
        # (H, W, C) -> (C, H, W)：最后一维是通道数（明显小于 H/W，兼容 2/3/5 等多通道）
        if arr.ndim == 3 and 1 < arr.shape[-1] <= 64 and arr.shape[-1] < arr.shape[0]:
            arr = arr.transpose(2, 0, 1)
        C = arr.shape[0]
        x = torch.from_numpy(arr.astype(np.float32))
        if float(x.max()) > 1.5:
            x = x / 255.0
        # resize 到 224
        if x.shape[-1] != 224 or x.shape[-2] != 224:
            x = F.interpolate(x.unsqueeze(0), size=(224, 224),
                              mode="bilinear", align_corners=False).squeeze(0)
        mean = list(self.mean[:C])
        std = list(self.std[:C])
        # 多通道（C > 3）：额外通道复用前 3 通道均值/标准差（灰度 CT 通道近似 0.5）
        if len(mean) < C:
            mean = mean + [0.5] * (C - len(mean))
            std = std + [0.5] * (C - len(std))
        mean = torch.tensor(mean, dtype=torch.float32).view(-1, 1, 1)
        std = torch.tensor(std, dtype=torch.float32).view(-1, 1, 1)
        x = (x - mean) / std
        if self.is_train and torch.rand(1).item() < 0.5:
            x = torch.flip(x, dims=[2])
        return x

    def __getitem__(self, idx):
        path, label = self.items[idx]
        if str(path).endswith(".npy"):
            x = self._load_npy(path)
        else:
            from PIL import Image
            img = Image.open(path).convert("RGB")
            x = self.tf(img)
        return x, torch.tensor(label, dtype=torch.long), os.path.basename(path)


# --------------------------------------------------------------------------- #
# 模型构建
# --------------------------------------------------------------------------- #
def build_model(model_name, num_classes, pretrained=True, in_channels=3,
                vit_settings=None):
    import torchvision
    from torchvision import models

    def _apply_pretrained(m, weights_enum=None):
        if not pretrained:
            return m
        try:
            if weights_enum is not None:
                return weights_enum.DEFAULT
        except Exception:
            pass
        return None

    name = (model_name or "resnet50").lower()

    # ResNet 系列
    resnets = {
        "resnet18": (models.resnet18, models.ResNet18_Weights),
        "resnet34": (models.resnet34, models.ResNet34_Weights),
        "resnet50": (models.resnet50, models.ResNet50_Weights),
        "resnet101": (models.resnet101, models.ResNet101_Weights),
        "resnet152": (models.resnet152, models.ResNet152_Weights),
    }
    if name in resnets:
        builder, wenum = resnets[name]
        weights = None
        if pretrained:
            try:
                weights = wenum.IMAGENET1K_V1
            except Exception:
                weights = None
        try:
            m = builder(weights=weights) if weights is not None else builder()
        except TypeError:
            try:
                m = builder(pretrained=pretrained)
            except Exception:
                m = builder()
        _rewrite_head(m, num_classes, name)
        return m

    # DenseNet 系列
    densenets = {
        "densenet121": (models.densenet121, models.DenseNet121_Weights),
        "densenet169": (models.densenet169, models.DenseNet169_Weights),
        "densenet201": (models.densenet201, models.DenseNet201_Weights),
        "densenet161": (models.densenet161, models.DenseNet161_Weights),
    }
    if name in densenets:
        builder, wenum = densenets[name]
        weights = None
        if pretrained:
            try:
                weights = wenum.IMAGENET1K_V1
            except Exception:
                weights = None
        try:
            m = builder(weights=weights) if weights is not None else builder()
        except TypeError:
            try:
                m = builder(pretrained=pretrained)
            except Exception:
                m = builder()
        nfeat = m.classifier.in_features
        m.classifier = nn.Linear(nfeat, num_classes)
        return m

    # VGG 系列
    vggs = ["vgg11", "vgg11_bn", "vgg13", "vgg13_bn", "vgg16", "vgg16_bn",
            "vgg19", "vgg19_bn"]
    if name in vggs:
        builder = getattr(models, name)
        try:
            m = builder(pretrained=pretrained)
        except Exception:
            m = builder()
        nfeat = m.classifier[6].in_features
        m.classifier[6] = nn.Linear(nfeat, num_classes)
        return m

    # AlexNet / SqueezeNet / MobileNet / GoogLeNet 等
    if name in ("alexnet", "squeezenet1_0", "squeezenet1_1", "googlenet",
                "mobilenet_v2", "mobilenet_v3_large", "mobilenet_v3_small",
                "shufflenet_v2_x0_5", "shufflenet_v2_x1_0", "shufflenet_v2_x1_5",
                "shufflenet_v2_x2_0"):
        builder = getattr(models, name)
        try:
            m = builder(pretrained=pretrained)
        except Exception:
            m = builder()
        _rewrite_head(m, num_classes, name)
        return m

    raise ValueError(f"不支持的模型名称: {model_name}")


def _rewrite_head(m, num_classes, name):
    if hasattr(m, "fc"):
        nfeat = m.fc.in_features
        m.fc = nn.Linear(nfeat, num_classes)
    elif hasattr(m, "classifier") and isinstance(m.classifier, nn.Sequential):
        last = m.classifier[-1]
        if hasattr(last, "in_features"):
            m.classifier[-1] = nn.Linear(last.in_features, num_classes)
    elif hasattr(m, "classifier") and hasattr(m.classifier, "in_features"):
        nfeat = m.classifier.in_features
        m.classifier = nn.Linear(nfeat, num_classes)
    elif hasattr(m, "head") and hasattr(m.head, "in_features"):
        nfeat = m.head.in_features
        m.head = nn.Linear(nfeat, num_classes)
    return m


def _adapt_in_channels(model, in_channels):
    """当输入通道数 != 3 时，适配第一层卷积（复制前 in_channels 个通道的权重）。"""
    if in_channels in (None, 3):
        return model
    for name, module in model.named_children():
        if isinstance(module, nn.Conv2d) and module.in_channels != in_channels:
            new_conv = nn.Conv2d(in_channels, module.out_channels,
                                 kernel_size=module.kernel_size, stride=module.stride,
                                 padding=module.padding, bias=module.bias is not None)
            with torch.no_grad():
                n = min(in_channels, module.in_channels)
                new_conv.weight[:, :n] = module.weight[:, :n]
                if module.bias is not None:
                    new_conv.bias.copy_(module.bias)
            setattr(model, name, new_conv)
            break
    return model


# --------------------------------------------------------------------------- #
# 推理 / 指标
# --------------------------------------------------------------------------- #
def _predict(model, loader, device):
    model.eval()
    results = []
    with torch.no_grad():
        for xs, ys, fnames in loader:
            xs = xs.to(device)
            out = model(xs)
            proba = torch.softmax(out, dim=1)
            pred_label = proba.argmax(dim=1)
            pred_score = proba.gather(1, pred_label.unsqueeze(1)).squeeze(1)
            for fn, ps, pl, gt in zip(
                    fnames, pred_score.cpu().numpy(),
                    pred_label.cpu().numpy(), ys.cpu().numpy()):
                results.append((fn, float(ps), int(pl), int(gt)))
    return results


def _predict_proba(model, loader, device):
    """返回完整 softmax 概率分布：[(fname, proba_array, gt), ...]（供多分类下游融合）。"""
    model.eval()
    results = []
    with torch.no_grad():
        for xs, ys, fnames in loader:
            xs = xs.to(device)
            out = model(xs)
            proba = torch.softmax(out, dim=1).cpu().numpy()
            for fn, p, gt in zip(fnames, proba, ys.cpu().numpy()):
                results.append((fn, p, int(gt)))
    return results


def _write_proba_results(preds, path, num_classes):
    """写每类概率 CSV：`fpath,label-0,label-1,...,label-{K-1}`。"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("fpath," + ",".join(f"label-{i}" for i in range(num_classes)) + "\n")
        for fn, p, _gt in preds:
            f.write(f"{fn}," + ",".join(f"{v:.6f}" for v in p) + "\n")


def _auc(preds):
    from sklearn.metrics import roc_auc_score
    gt = [p[3] for p in preds]
    classes = sorted(set(gt))
    if len(classes) < 2:
        return 0.0
    if len(classes) == 2:
        # pred_score 是预测类置信度，需还原为「正类(1)概率」
        score = [p[1] if p[2] == 1 else 1 - p[1] for p in preds]
        return float(roc_auc_score(gt, score))
    # 多分类：pred_score 只存了 argmax 类置信度，无法还原完整概率分布，
    # 退化为 top-1 准确率作为选择最优 epoch 的指标（多分类不适用二分类 AUC）
    correct = sum(1 for p in preds if p[2] == p[3])
    return float(correct) / max(1, len(preds))


def _write_results(preds, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for fn, ps, pl, gt in preds:
            f.write(f"{fn}\t{ps:.6f}\t{pl}\t{gt}\n")


# --------------------------------------------------------------------------- #
# 主训练入口
# --------------------------------------------------------------------------- #
def main(args):
    torch.manual_seed(0)
    np.random.seed(0)
    random.seed(0)

    labels = _read_labels(args.labels_file)
    num_classes = max(2, len(labels))

    train_items = _read_split(args.train, args.data_pattern, args.max2use)
    val_items = _read_split(args.valid, args.data_pattern, args.val_max2use)
    if not train_items:
        raise RuntimeError(f"训练集为空：{args.train} (data_pattern={args.data_pattern})")

    in_channels = int(getattr(args, "in_channels", 3) or 3)
    train_ds = _ImageDataset(train_items, is_train=True,
                             normalize=args.normalize_method, in_channels=in_channels)
    val_ds = _ImageDataset(val_items, is_train=False,
                           normalize=args.normalize_method, in_channels=in_channels)
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True,
                              num_workers=0, drop_last=False)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False,
                            num_workers=0)

    model = build_model(args.model_name, num_classes, pretrained=args.pretrained,
                        in_channels=in_channels,
                        vit_settings=getattr(args, "vit_settings", None))
    model = _adapt_in_channels(model, in_channels)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = model.to(device)
    print(f"[run_classification] model={args.model_name} device={device} "
          f"train={len(train_items)} val={len(val_items)} classes={num_classes}")

    if getattr(args, "optimizer", "sgd") == "sgd":
        optimizer = torch.optim.SGD(model.parameters(), lr=args.init_lr,
                                    momentum=0.9, weight_decay=1e-4)
    else:
        optimizer = torch.optim.Adam(model.parameters(), lr=args.init_lr)

    criterion = nn.CrossEntropyLoss()
    scheduler = torch.optim.lr_scheduler.StepLR(optimizer, step_size=max(1, args.epochs // 3),
                                                gamma=0.1)

    model_dir = os.path.join(args.model_root, args.model_name)
    viz_dir = os.path.join(model_dir, "viz")
    os.makedirs(model_dir, exist_ok=True)
    os.makedirs(viz_dir, exist_ok=True)

    best_auc, best_state = -1.0, None
    for epoch in range(1, int(args.epochs) + 1):
        model.train()
        running = 0.0
        for xs, ys, _ in train_loader:
            xs, ys = xs.to(device), ys.to(device)
            optimizer.zero_grad()
            out = model(xs)
            loss = criterion(out, ys)
            loss.backward()
            optimizer.step()
            running += float(loss.item()) * xs.size(0)
        scheduler.step()

        train_preds = _predict(model, train_loader, device)
        val_preds = _predict(model, val_loader, device)
        val_auc = _auc(val_preds)
        print(f"[run_classification] epoch {epoch}/{args.epochs} "
              f"loss={running / len(train_items):.4f} val_auc={val_auc:.4f}")

        # 写 per-epoch 日志（0 索引命名，供 sol36~39 Step 脚本按 Epoch-{0..epochs-1} 读取）
        _write_results(train_preds, os.path.join(model_dir, "train", f"Epoch-{epoch - 1}.txt"))
        _write_results(val_preds, os.path.join(model_dir, "valid", f"Epoch-{epoch - 1}.txt"))

        if val_auc >= best_auc:
            best_auc = val_auc
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}
            _write_results(train_preds, os.path.join(viz_dir, "BST_TRAIN_RESULTS.txt"))
            _write_results(val_preds, os.path.join(viz_dir, "BST_VAL_RESULTS.txt"))
            torch.save(best_state, os.path.join(model_dir, "best_model.pth"))
            # 每类概率（供多分类融合/指标），与 .txt 并存、不破坏 sol5 等二分类读取
            _write_proba_results(_predict_proba(model, train_loader, device),
                                 os.path.join(viz_dir, "BST_TRAIN_RESULTS.csv"), num_classes)
            _write_proba_results(_predict_proba(model, val_loader, device),
                                 os.path.join(viz_dir, "BST_VAL_RESULTS.csv"), num_classes)

    print(f"[run_classification] done. best_val_auc={best_auc:.4f} "
          f"model_dir={model_dir}")
    return best_auc
