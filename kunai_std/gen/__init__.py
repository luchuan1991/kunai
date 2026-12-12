"""生成式建模线（G3）：条件扩散合成，评估口径固定为「下游可用性」。"""
from .train import GenConfig, train_diffusion

__all__ = ["GenConfig", "train_diffusion"]
