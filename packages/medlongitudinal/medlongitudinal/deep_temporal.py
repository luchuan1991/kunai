"""多期时序深度学习模块（对应需求 R9 多期时序 DL、R12 多任务头）。

支持 LSTM / GRU / TCN / Transformer 四架构；torch **懒加载**：
模块顶层零 torch import，``_get_torch()`` 在调用时局部 import，缺失抛友好错误
「需安装 medlongitudinal[torch] 或 meddl-cpu 环境」。

顶层仅 import numpy + ``medlongitudinal._utils``。
"""

from __future__ import annotations

import importlib
from typing import Optional

import numpy as np

__all__ = [
    "_get_torch",
    "build_temporal_model",
    "build_multitask_model",
    "train_temporal_model",
    "predict_temporal",
]

_ARCHS = ("lstm", "gru", "tcn", "transformer")


def _get_torch():
    """局部 import torch；缺失抛 ImportError：「需安装 medlongitudinal[torch] 或 meddl-cpu 环境」。"""
    try:
        return importlib.import_module("torch")
    except ImportError as exc:
        raise ImportError(
            "需安装 medlongitudinal[torch] 或 meddl-cpu 环境："
            "pip install medlongitudinal[torch]（或 pip install torch）"
        ) from exc


# ============================================================================
# 四架构模型（在工厂函数内定义，避免顶层 torch import）
# ============================================================================


def _build_single(arch: str, input_dim: int, hidden_dim: int, num_layers: int,
                  num_classes: int, task: str, **kw):
    """构造单任务时序模型（返回 nn.Module）。内部局部 import torch。"""
    torch = _get_torch()
    nn = torch.nn

    out_dim = 1 if task == "survival" else num_classes

    class _LSTMModel(nn.Module):
        def __init__(self):
            super().__init__()
            self.rnn = nn.LSTM(input_dim, hidden_dim, num_layers, batch_first=True)
            self.head = nn.Linear(hidden_dim, out_dim)

        def forward(self, x):
            out, _ = self.rnn(x)
            return self.head(out[:, -1, :])

    class _GRUModel(nn.Module):
        def __init__(self):
            super().__init__()
            self.rnn = nn.GRU(input_dim, hidden_dim, num_layers, batch_first=True)
            self.head = nn.Linear(hidden_dim, out_dim)

        def forward(self, x):
            out, _ = self.rnn(x)
            return self.head(out[:, -1, :])

    class _CausalConv1d(nn.Module):
        """因果膨胀卷积：padding=(kernel_size-1)*dilation，截断尾部 padding。"""

        def __init__(self, in_ch, out_ch, kernel_size, dilation):
            super().__init__()
            self.conv = nn.Conv1d(
                in_ch, out_ch, kernel_size,
                padding=(kernel_size - 1) * dilation, dilation=dilation,
            )

        def forward(self, x):
            out = self.conv(x)
            return out[..., : x.shape[-1]]

    class _TCNModel(nn.Module):
        def __init__(self):
            super().__init__()
            layers = []
            in_ch = input_dim
            for i in range(max(num_layers, 1)):
                dilation = 2 ** i
                out_ch = hidden_dim
                layers.append(_CausalConv1d(in_ch, out_ch, kernel_size=3, dilation=dilation))
                in_ch = out_ch
            self.convs = nn.ModuleList(layers)
            self.align = (
                nn.Conv1d(input_dim, hidden_dim, 1) if input_dim != hidden_dim else nn.Identity()
            )
            self.head = nn.Linear(hidden_dim, out_dim)

        def forward(self, x):
            h = x.transpose(1, 2)  # (B, input_dim, T)
            residual = self.align(h)
            for conv in self.convs:
                h = torch.relu(conv(h))
            h = (h + residual).mean(dim=-1)  # 残差 + 全局均值池化
            return self.head(h)

    class _TransformerModel(nn.Module):
        def __init__(self):
            super().__init__()
            nhead = int(kw.get("nhead", 4))
            if hidden_dim % nhead != 0:
                raise ValueError(f"hidden_dim（{hidden_dim}）必须能被 nhead（{nhead}）整除")
            self.input_proj = nn.Linear(input_dim, hidden_dim)
            layer = nn.TransformerEncoderLayer(
                d_model=hidden_dim, nhead=nhead, batch_first=True,
                dim_feedforward=int(kw.get("dim_feedforward", 256)),
            )
            self.encoder = nn.TransformerEncoder(layer, num_layers=max(num_layers, 1))
            self.head = nn.Linear(hidden_dim, out_dim)

        def forward(self, x):
            h = self.input_proj(x)
            h = self.encoder(h)
            return self.head(h.mean(dim=1))

    factories = {
        "lstm": _LSTMModel,
        "gru": _GRUModel,
        "tcn": _TCNModel,
        "transformer": _TransformerModel,
    }
    model = factories[arch]()
    model.task = task  # 供 predict_temporal 判断
    model.num_classes = num_classes
    return model


def build_temporal_model(arch: str = "lstm", input_dim=None, hidden_dim: int = 64,
                         num_layers: int = 1, num_classes: int = 1,
                         task: str = "regression", **kw):
    """构造单任务时序模型（R9）。

    arch ∈ {"lstm","gru","tcn","transformer"}；task ∈ {"regression","classification","survival"}。
    survival 输出 (B,1) 风险得分（配合 Cox 负对数偏似然损失）。
    未装 torch → 调用时抛友好错误（import 不报错）。

    参数:
        arch: 架构名。
        input_dim: 每时点特征维数（必填）。
        hidden_dim: 隐层维数。
        num_layers: 层数。
        num_classes: 输出维数（回归/分类）；survival 忽略（固定 1）。
        task: 任务类型。

    返回:
        torch.nn.Module。
    """
    if arch not in _ARCHS:
        raise ValueError(f"未知 arch：{arch}（可选 {_ARCHS}）")
    if task not in ("regression", "classification", "survival"):
        raise ValueError(f"未知 task：{task}（可选 regression/classification/survival）")
    if input_dim is None:
        raise ValueError("必须指定 input_dim")
    input_dim = int(input_dim)
    return _build_single(arch, input_dim, hidden_dim, num_layers, num_classes, task, **kw)


def _build_encoder(torch, arch: str, input_dim: int, hidden_dim: int, num_layers: int, **kw):
    """构造共享时序编码器（不含头），返回 nn.Module，forward(X)->(B, hidden_dim)。"""
    nn = torch.nn
    nhead = int(kw.get("nhead", 4))

    class _LSTMEncoder(nn.Module):
        def __init__(self):
            super().__init__()
            self.rnn = nn.LSTM(input_dim, hidden_dim, num_layers, batch_first=True)

        def forward(self, x):
            out, _ = self.rnn(x)
            return out[:, -1, :]

    class _GRUEncoder(nn.Module):
        def __init__(self):
            super().__init__()
            self.rnn = nn.GRU(input_dim, hidden_dim, num_layers, batch_first=True)

        def forward(self, x):
            out, _ = self.rnn(x)
            return out[:, -1, :]

    class _TCNEncoder(nn.Module):
        def __init__(self):
            super().__init__()
            layers = []
            in_ch = input_dim
            for i in range(max(num_layers, 1)):
                layers.append(
                    nn.Conv1d(
                        in_ch, hidden_dim, 3,
                        padding=(3 - 1) * (2 ** i), dilation=2 ** i,
                    )
                )
                in_ch = hidden_dim
            self.convs = nn.ModuleList(layers)
            self.align = (
                nn.Conv1d(input_dim, hidden_dim, 1) if input_dim != hidden_dim else nn.Identity()
            )

        def forward(self, x):
            h = x.transpose(1, 2)
            residual = self.align(h)
            for conv in self.convs:
                h = torch.relu(conv(h))[..., : x.shape[-1]]
            return (h + residual).mean(dim=-1)

    class _TransformerEncoder(nn.Module):
        def __init__(self):
            super().__init__()
            if hidden_dim % nhead != 0:
                raise ValueError(f"hidden_dim（{hidden_dim}）必须能被 nhead（{nhead}）整除")
            self.input_proj = nn.Linear(input_dim, hidden_dim)
            layer = nn.TransformerEncoderLayer(
                d_model=hidden_dim, nhead=nhead, batch_first=True,
                dim_feedforward=int(kw.get("dim_feedforward", 256)),
            )
            self.encoder = nn.TransformerEncoder(layer, num_layers=max(num_layers, 1))

        def forward(self, x):
            return self.encoder(self.input_proj(x)).mean(dim=1)

    factories = {
        "lstm": _LSTMEncoder,
        "gru": _GRUEncoder,
        "tcn": _TCNEncoder,
        "transformer": _TransformerEncoder,
    }
    return factories[arch]()


def build_multitask_model(arch: str = "lstm", input_dim=None, hidden_dim: int = 64,
                          num_layers: int = 1, num_classes: int = 2, **kw):
    """多任务头模型（R12）：共享时序编码器 + 三头（分类/生存/轨迹回归）。

    返回 nn.Module，forward(X) → (cls_logits, surv_risk, traj_pred)。
    损失 = λ1·CrossEntropy + λ2·CoxNLL + λ3·MSE（λ 可调）。未装 torch → 友好报错。

    参数:
        arch: 架构名。
        input_dim: 每时点特征维数（必填）。
        hidden_dim: 隐层维数。
        num_layers: 层数。
        num_classes: 分类头类别数。

    返回:
        torch.nn.Module。
    """
    torch = _get_torch()
    nn = torch.nn
    if arch not in _ARCHS:
        raise ValueError(f"未知 arch：{arch}（可选 {_ARCHS}）")
    if input_dim is None:
        raise ValueError("必须指定 input_dim")

    class _MultitaskModel(nn.Module):
        def __init__(self):
            super().__init__()
            self.encoder = _build_encoder(
                torch, arch, int(input_dim), hidden_dim, num_layers, **kw
            )
            self.cls_head = nn.Linear(hidden_dim, int(num_classes))
            self.surv_head = nn.Linear(hidden_dim, 1)
            self.traj_head = nn.Linear(hidden_dim, int(kw.get("traj_dim", 1)))

        def forward(self, x):
            h = self.encoder(x)
            return self.cls_head(h), self.surv_head(h), self.traj_head(h)

    model = _MultitaskModel()
    model.task = "multitask"
    model.num_classes = int(num_classes)
    return model


# ============================================================================
# 训练 / 预测
# ============================================================================


def _cox_nll(risk, duration, event):
    """Cox 负对数偏似然（Breslow，供 survival 任务手写）。"""
    torch = _get_torch()
    risk = risk.float().reshape(-1)
    duration = duration.float().reshape(-1)
    event = event.float().reshape(-1)
    order = torch.argsort(duration, descending=True)
    r = risk[order]
    e = event[order]
    exp_r = torch.exp(r - r.max())
    cum = torch.cumsum(exp_r, dim=0)
    ll = ((r - torch.log(cum)) * e).sum() / e.sum().clamp(min=1.0)
    return -ll


def train_temporal_model(model, train_loader, val_loader=None, epochs: int = 10,
                         lr: float = 1e-3, task: str = "regression", device=None, **kw) -> dict:
    """训练循环（R9）。

    task 决定损失：regression=MSE、classification=CrossEntropy/BCE、
    survival=Cox 负对数偏似然（手写 ``_cox_nll``）。batch 格式 ``(X, y)``：
    regression/classification 的 y 为标签张量；survival 的 y 为 ``(duration, event)`` 元组。

    返回:
        dict：history（train_loss/val_loss 列表）、best_loss、model。
    """
    torch = _get_torch()
    if device is None:
        device = "cuda" if torch.cuda.is_available() else "cpu"
    model = model.to(device)

    if task == "regression":
        loss_fn = torch.nn.MSELoss()
    elif task == "classification":
        n_cls = int(getattr(model, "num_classes", 2))
        loss_fn = (
            torch.nn.BCEWithLogitsLoss()
            if n_cls == 1
            else torch.nn.CrossEntropyLoss()
        )
    elif task == "survival":
        loss_fn = _cox_nll
    else:
        raise ValueError(f"未知 task：{task}")

    opt = torch.optim.Adam(model.parameters(), lr=float(lr))
    history = {"train_loss": [], "val_loss": []}
    best_loss = float("inf")

    for _ in range(int(epochs)):
        model.train()
        epoch_loss = 0.0
        n_batch = 0
        for batch in train_loader:
            x, y = batch
            x = x.to(device)
            if task == "survival":
                duration, event = y
                duration = duration.to(device)
                event = event.to(device)
                risk = model(x)
                loss = loss_fn(risk, duration, event)
            else:
                y = y.to(device)
                out = model(x)
                if task == "classification" and int(getattr(model, "num_classes", 2)) > 1:
                    y = y.long()
                loss = loss_fn(out, y)
            opt.zero_grad()
            loss.backward()
            opt.step()
            epoch_loss += float(loss.detach().cpu())
            n_batch += 1
        avg = epoch_loss / max(n_batch, 1)
        history["train_loss"].append(avg)
        if avg < best_loss:
            best_loss = avg

        if val_loader is not None:
            model.eval()
            v_loss = 0.0
            n_v = 0
            with torch.no_grad():
                for batch in val_loader:
                    x, y = batch
                    x = x.to(device)
                    if task == "survival":
                        duration, event = y
                        duration = duration.to(device)
                        event = event.to(device)
                        v_loss += float(loss_fn(model(x), duration, event).cpu())
                    else:
                        y = y.to(device)
                        out = model(x)
                        if task == "classification" and int(getattr(model, "num_classes", 2)) > 1:
                            y = y.long()
                        v_loss += float(loss_fn(out, y).cpu())
                    n_v += 1
            history["val_loss"].append(v_loss / max(n_v, 1))

    return {"history": history, "best_loss": float(best_loss), "model": model}


def predict_temporal(model, X_seq, device=None) -> np.ndarray:
    """前向推理。X_seq:(B, T, input_dim)。

    分类返回类别（argmax），回归返回连续值，survival 返回风险得分。返回 numpy 数组。

    参数:
        model: 已训练模型。
        X_seq: 输入序列 (B, T, input_dim)。
        device: 推理设备。

    返回:
        np.ndarray。
    """
    torch = _get_torch()
    model.eval()
    x = torch.as_tensor(np.asarray(X_seq, dtype=np.float32))
    if device is not None:
        x = x.to(device)
        model = model.to(device)
    with torch.no_grad():
        out = model(x)
    if getattr(model, "task", "regression") == "classification":
        preds = torch.argmax(out, dim=-1)
        return preds.cpu().numpy()
    return out.cpu().numpy()
