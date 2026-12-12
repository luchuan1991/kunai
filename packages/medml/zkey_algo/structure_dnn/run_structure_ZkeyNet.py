# -*- coding: utf-8 -*-
"""structure_dnn —— 结构化多模态融合 DNN（torch 开源重实现，去 onekey 化）。

替代原私有 ``zkey_algo.structure_dnn``：多分支（临床 / 影像组学 / 深度学习特征）
各自编码，再经融合 DNN 或 Transformer 做分类/回归任务。
"""
from __future__ import annotations

import os


def _build_branch(input_dim, hidden_units, dropout):
    import torch
    from torch import nn

    layers = []
    prev = int(input_dim)
    for h in hidden_units:
        layers.append(nn.Linear(prev, int(h)))
        layers.append(nn.ReLU())
        if dropout:
            layers.append(nn.Dropout(float(dropout)))
        prev = int(h)
    return nn.Sequential(*layers), prev


def _build_fusion(in_dim, hidden_units, dropout, out_dim):
    import torch
    from torch import nn

    layers = []
    prev = int(in_dim)
    for h in hidden_units:
        layers.append(nn.Linear(prev, int(h)))
        layers.append(nn.ReLU())
        if dropout:
            layers.append(nn.Dropout(float(dropout)))
        prev = int(h)
    layers.append(nn.Linear(prev, int(out_dim)))
    return nn.Sequential(*layers)


class StructuredNet:
    """多分支融合网络封装（含前向与训练）。"""

    def __init__(self, Args):
        import torch
        from torch import nn

        self.args = Args
        self.branches = {}
        for name, cfg in Args.input_settings.items():
            branch, out_dim = _build_branch(
                cfg.get("input_dim", 1), cfg.get("hidden_unit", [16]),
                cfg.get("dropout", 0.0))
            self.branches[name] = (branch, out_dim)

        total_dim = sum(out_dim for _, out_dim in self.branches.values())
        task = list(Args.task_settings.values())[0]
        self.num_classes = task.get("num_classes", 2)
        out_dim = self.num_classes if task.get("type") == "clf" else 1

        if getattr(Args, "trans_dim", None):
            self.proj = nn.Linear(total_dim, int(Args.trans_dim))
            self.transformer = nn.TransformerEncoderLayer(
                d_model=int(Args.trans_dim), nhead=8, batch_first=True,
                dim_feedforward=int(Args.trans_dim) * 4)
            self.fc = nn.Linear(int(Args.trans_dim), out_dim)
            self.use_transformer = True
        else:
            self.fusion = _build_fusion(
                total_dim, Args.fusion_settings.get("hidden_unit", [16]),
                Args.fusion_settings.get("dropout", 0.0), out_dim)
            self.use_transformer = False

        self.optimizer = self._make_optimizer()

    def _make_optimizer(self):
        import torch

        params = []
        for branch, _ in self.branches.values():
            params += list(branch.parameters())
        if self.use_transformer:
            params += list(self.transformer.parameters()) + list(self.fc.parameters())
        else:
            params += list(self.fusion.parameters())
        name = getattr(self.args, "optimizer", "sgd").lower()
        lr = float(getattr(self.args, "init_lr", 1e-4))
        if name == "adam":
            return torch.optim.Adam(params, lr=lr)
        return torch.optim.SGD(params, lr=lr, momentum=0.9)

    def forward(self, inputs):
        import torch

        outs = []
        for name, (branch, _) in self.branches.items():
            x = inputs[name]
            if not isinstance(x, torch.Tensor):
                x = torch.tensor(x, dtype=torch.float32)
            outs.append(branch(x))
        combined = torch.cat(outs, dim=-1)
        if self.use_transformer:
            h = self.transformer(self.proj(combined).unsqueeze(1))
            return self.fc(h.squeeze(1))
        return self.fusion(combined)

    def fit(self, inputs, targets, epochs=None):
        import torch
        from torch import nn

        epochs = epochs or int(getattr(self.args, "epochs", 8))
        if not isinstance(targets, torch.Tensor):
            targets = torch.tensor(targets, dtype=torch.long)
        loss_fn = nn.CrossEntropyLoss() if self.num_classes > 1 else nn.MSELoss()
        self.train()
        for _ in range(epochs):
            self.optimizer.zero_grad()
            out = self.forward(inputs)
            loss = loss_fn(out, targets)
            loss.backward()
            self.optimizer.step()
        return float(loss.item())

    def train(self, mode=True):
        import torch

        for branch, _ in self.branches.values():
            branch.train(mode)
        return self


def main(Args):
    """训练入口：构建 StructuredNet，加载各分支特征与标签，训练并保存。"""
    import numpy as np
    import pandas as pd
    import torch

    net = StructuredNet(Args)
    # 加载各分支特征（feature_file 可为 CSV 路径；无数据时跳过训练仅返回模型）
    inputs, targets, loaded = {}, None, False
    for name, cfg in Args.input_settings.items():
        f = cfg.get("feature_file")
        if f and os.path.exists(f):
            df = pd.read_csv(f)
            feat_cols = [c for c in df.columns if c not in ("ID", "label")]
            inputs[name] = torch.tensor(df[feat_cols].values, dtype=torch.float32)
            if targets is None and "label" in df.columns:
                targets = df["label"].values
            loaded = True
    if loaded and targets is not None:
        n = min(x.shape[0] for x in inputs.values())
        inputs = {k: v[:n] for k, v in inputs.items()}
        net.fit(inputs, np.asarray(targets)[:n])

    # 保存模型
    model_root = getattr(Args, "model_root", "zkey_models")
    os.makedirs(model_root, exist_ok=True)
    task = list(Args.task_settings.keys())[0]
    torch.save(net, os.path.join(model_root, f"{task}_structured_dnn.pt"))
    return net
