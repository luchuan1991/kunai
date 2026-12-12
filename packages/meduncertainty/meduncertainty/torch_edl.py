"""可选依赖：PyTorch 可微 EDL 训练损失层。

仅在 ``torch`` 可用时提供；import 失败时不影响核心（numpy）包的功能。
配合 ``meduncertainty.edl`` 的推理函数，可端到端训练 EDL 模型。

用法：
    from meduncertainty.torch_edl import EDLLoss
    criterion = EDLLoss(num_classes=K, lambda_reg=0.2, annealing=True)
    loss = criterion(logits, targets)        # targets: (n,) long
"""

try:
    import torch

    _TORCH_AVAILABLE = True
except Exception:  # pragma: no cover - 取决于运行环境
    torch = None
    _TORCH_AVAILABLE = False

__all__ = ["TORCH_AVAILABLE", "EDLLoss"]

TORCH_AVAILABLE = _TORCH_AVAILABLE


def _evidence_t(logits):
    """softplus（数值稳定）。"""
    return torch.log1p(torch.exp(logits.clamp(-30.0, 30.0)))


if _TORCH_AVAILABLE:

    class EDLLoss(torch.nn.Module):
        """可微 EDL 训练损失（Sensoy 2018）。

        参数：
            num_classes: 类别数 K
            lambda_reg:  证据正则系数
            annealing:   True 时 λ 随步数线性退火（训练早期弱化正则）
        forward(logits, target) → 标量损失
            logits: (n, K) 网络原始输出
            target: (n,)  整数类标
        """

        def __init__(self, num_classes: int, lambda_reg: float = 0.2, annealing: bool = True):
            super().__init__()
            self.K = num_classes
            self.lambda_reg = float(lambda_reg)
            self.annealing = bool(annealing)
            self._step = 0

        def forward(self, logits, target):
            self._step += 1
            e = _evidence_t(logits)
            alpha = e + 1.0
            S = alpha.sum(dim=1, keepdims=True)
            o = torch.zeros_like(alpha)
            o.scatter_(1, target.unsqueeze(1).long(), 1.0)

            # 误差项
            err = ((alpha - o) / S) ** 2
            # 证据正则项 KL(Dir(α) ‖ Dir(1))
            kl = (
                torch.lgamma(alpha).sum(1)
                - torch.lgamma(S.squeeze(1))
                + ((alpha - 1.0) * (torch.digamma(alpha) - torch.digamma(S))).sum(1)
            )
            kl = torch.clamp(kl, min=0.0)

            lam = self.lambda_reg
            if self.annealing:
                lam = min(self.lambda_reg, self.lambda_reg * self._step)
            loss = err.sum(1) + lam * kl
            return loss.mean()

else:

    class EDLLoss:  # type: ignore
        """占位类：未安装 torch 时触发明确异常。"""

        def __init__(self, *args, **kwargs):
            raise ImportError(
                "torch 未安装，无法使用 EDLLoss；请执行 `pip install torch` "
                "或安装 meduncertainty 的 [torch] 可选依赖。"
            )
