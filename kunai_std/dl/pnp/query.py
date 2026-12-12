"""查询式检测头的训练策略：SQR（Selective Query Recollection, arXiv:2212.07593）。

它为什么"不是模块"
------------------
其余 12 个都是改结构的模块；SQR 改的是**训练信号的组织方式**：
DETR 类检测器有 6 层解码器，逐层输出 query。原做法只在最后一层算损失，
中间层的 query 质量很差却不被监督。SQR 把各层 query **选择性回收**——
把前几层的 query 累积起来喂给后面的层，并让每一层都产生监督信号，
相当于"逐步加难的课程学习"，收敛更快、小目标更敏感。

在医学影像里的价值
------------------
结节/淋巴结/病灶检测普遍是**小目标 + 标注少**，DETR 类模型最难收敛的正是这种场景，
SQR 的逐层监督对这种设定收益比自然图像更明显。

本实现是"与检测器解耦"的最小版：只负责 query 的累积与融合，
不绑定任何具体 DETR 变体，接 YOLO 之外的任意 query-based 头都行。
"""
from __future__ import annotations

from collections.abc import Sequence

import torch
from torch import nn


class SelectiveQueryRecollection(nn.Module):
    """逐层回收并融合 query。

    用法（伪代码）::

        sqr = SelectiveQueryRecollection(dim=256)
        stage_qs = [decoder_layer(q, feats) for ...]   # 每层输出 (B, N, C)
        final_q, per_stage = sqr(stage_qs)
        for q in per_stage:                            # 每层都算一次检测损失
            loss = criterion(head(q), targets)

    Args:
        dim: query 特征维度。
        fusion: ``"concat"``（拼接后线性映射，默认）或 ``"add"``（直接相加，无参数）。
        dropout: 融合后的 dropout（小样本检测建议 0.1）。

    Returns:
        ``(final_queries, per_stage_queries)``：后者长度等于输入层数，
        第 i 项是"第 i 层及之前所有层累积后"的 query，可直接当第 i 层的监督目标。
    """

    def __init__(self, dim: int, fusion: str = "concat", dropout: float = 0.0) -> None:
        super().__init__()
        if fusion not in ("concat", "add"):
            raise ValueError("fusion 只支持 'concat' 或 'add'")
        self.fusion = fusion
        self.dim = dim
        self.fuse: nn.ModuleList | None = None
        self.drop = nn.Dropout(dropout) if dropout > 0 else nn.Identity()

    def _ensure(self, n_stages: int, device) -> None:
        """按层数惰性建融合层（层数在第一次 forward 时才确定）。"""
        if self.fusion == "add" or self.fuse is not None:
            return
        self.fuse = nn.ModuleList(
            nn.Sequential(nn.Linear(2 * self.dim, self.dim), nn.LayerNorm(self.dim))
            for _ in range(max(n_stages - 1, 0))
        ).to(device)

    def forward(self, stage_queries: Sequence[torch.Tensor]) -> tuple[torch.Tensor, list[torch.Tensor]]:
        if not stage_queries:
            raise ValueError("stage_queries 不能为空")
        self._ensure(len(stage_queries), stage_queries[0].device)
        acc = stage_queries[0]
        out = [self.drop(acc)]
        for i, q in enumerate(stage_queries[1:]):
            if self.fusion == "add":
                acc = acc + q
            else:
                assert self.fuse is not None
                acc = self.fuse[i](torch.cat([q, acc], dim=-1))
                acc = acc + q  # 残差：保证回收不会让 query 比本层原始输出更差
            out.append(self.drop(acc))
        return out[-1], out
