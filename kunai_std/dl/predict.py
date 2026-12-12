"""推理与特征提取：把训练好的模型变成"可交付的表"。

两个高频需求
------------
1. **批量推理**：给一个目录，输出"文件名 + 各类概率 + 预测类别"的 CSV，
   直接能进病历系统或进统计软件算 AUC。
2. **深度特征**：把倒数第二层向量导出成 CSV，供传统 ML / 融合建模使用
   （这就是 kunai sol11/sol28 里 "DL 特征 + 组学特征 + 临床" 的第一步）。
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from ..core.config import RunContext
from ..core.result import Result


def predict_folder(
    checkpoint: str | Path,
    data_dir: str | Path,
    run: RunContext | None = None,
    batch_size: int = 16,
    device: str = "auto",
) -> Result:
    """对目录内所有图像批量预测，输出概率表。"""
    import torch

    from .data import ImageFolderDataset, scan_folder
    from .train import load_checkpoint

    model, classes, meta = load_checkpoint(checkpoint, device)
    index = scan_folder(data_dir)
    ds = ImageFolderDataset(index, size=meta.get("size", 224),
                            in_channels=meta.get("in_channels", 3), train=False)
    loader = torch.utils.data.DataLoader(ds, batch_size=batch_size, shuffle=False, num_workers=0)

    dev = next(model.parameters()).device
    rows = []
    with torch.no_grad():
        offset = 0
        for x, _ in loader:
            p = torch.softmax(model(x.to(dev)).float(), dim=1).cpu().numpy()
            for i in range(p.shape[0]):
                row = {"文件": index.paths[offset + i].name}
                if len(classes) == 2:
                    row[f"P({classes[1]})"] = round(float(p[i, 1]), 6)
                    row["预测"] = classes[1] if p[i, 1] >= 0.5 else classes[0]
                else:
                    for j, c in enumerate(classes):
                        row[f"P({c})"] = round(float(p[i, j]), 6)
                    row["预测"] = classes[int(p[i].argmax())]
                rows.append(row)
            offset += p.shape[0]

    table = pd.DataFrame(rows)
    res = Result.create("批量推理", run, n=int(len(table)), classes=len(classes))
    res.add_table("predictions", table)
    if len(classes) == 2:
        pos = table[f"P({classes[1]})"]
        res.add_metric("mean_prob", round(float(pos.mean()), 4))
        res.add_metric("n_positive", int((pos >= 0.5).sum()))
    res.add_text(f"共预测 {len(table)} 张，类别：{classes}。")
    res.save()
    return res


def extract_features(
    data_dir: str | Path,
    backbone: str = "resnet18",
    in_channels: int = 3,
    size: int = 224,
    run: RunContext | None = None,
    checkpoint: str | Path | None = None,
    batch_size: int = 16,
    device: str = "auto",
    attn: str | None = None,
    conv: str | None = None,
    stn: bool = False,
) -> Result:
    """抽取深度特征（全局平均池化向量），输出 CSV 供后续建模。

    不给 ``checkpoint`` 时用 ImageNet 预训练权重，可用 ``attn`` / ``conv`` / ``stn``
    装配即插即用模块后再抽——"注意力特征 vs 原始特征"下接传统 ML，
    是一条很稳的消融实验路线（同一批病例，只换特征）。
    """
    import torch

    from ..core.device import resolve
    from .data import ImageFolderDataset, scan_folder
    from .models import build_model

    info = resolve(device)
    dev = torch.device(info.spec)
    if checkpoint:
        from .train import load_checkpoint

        model, classes, _ = load_checkpoint(checkpoint, device)
    else:
        model = build_model(backbone, num_classes=2, in_channels=in_channels,
                            attn=attn, conv=conv, stn=stn).to(dev).eval()
        classes = ["class0", "class1"]

    # 用 identity 替换分类头，取出池化向量
    feat_model = _as_feature_extractor(model)
    feat_model.to(dev).eval()

    index = scan_folder(data_dir)
    ds = ImageFolderDataset(index, size=size, in_channels=in_channels, train=False)
    loader = torch.utils.data.DataLoader(ds, batch_size=batch_size, shuffle=False, num_workers=0)

    feats = []
    with torch.no_grad():
        for x, _ in loader:
            feats.append(feat_model(x.to(dev)).float().cpu())
    matrix = torch.cat(feats).numpy()

    cols = [f"f{i:04d}" for i in range(matrix.shape[1])]
    table = pd.DataFrame(matrix, columns=cols)
    table.insert(0, "文件", [p.name for p in index.paths])
    table.insert(1, "标签", [classes[l] for l in index.labels] if index.labels else "")

    res = Result.create(f"深度特征提取（{backbone}）", run,
                        n=int(len(table)), dim=int(matrix.shape[1]), device=info.spec)
    res.add_table("features", table.round(5))
    res.add_text(
        f"输出 {matrix.shape[0]} 例 × {matrix.shape[1]} 维特征，"
        "可直接与影像组学特征按 ID 合并后建模。"
    )
    res.save()
    return res


def _as_feature_extractor(model):
    """把分类模型改造成输出池化特征。支持 Sequential 兜底网络与 torchvision 骨干。"""
    import torch

    if isinstance(model, torch.nn.Sequential):
        # 兜底网络最后两层是 Flatten + Linear，去掉 Linear
        return torch.nn.Sequential(*list(model.children())[:-1])

    if hasattr(model, "backbone"):  # STN 包装器：往里递归一层
        _as_feature_extractor(model.backbone)
        return model

    for attr in ("fc", "classifier"):
        if hasattr(model, attr):
            setattr(model, attr, torch.nn.Identity())
            return model
    # densenet 的 classifier 是 Linear，已处理；其他结构原样返回
    return model
