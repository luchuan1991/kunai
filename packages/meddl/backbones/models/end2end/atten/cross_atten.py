# -*- coding: UTF-8 -*-
import torch
import torch.nn as nn
import torch.nn.functional as F


class CrossAttentionModule(nn.Module):
    def __init__(self, a_dim, b_dim, hidden_dim=None):
        """
        Args:
            a_dim: 输入向量a的维度
            b_dim: 输入向量b的维度
            hidden_dim: 隐藏层维度，如果为None则使用b_dim
        """
        super(CrossAttentionModule, self).__init__()
        self.a_dim = a_dim
        self.b_dim = b_dim
        self.hidden_dim = hidden_dim if hidden_dim is not None else b_dim

        # FC层将a转换为与b相同的shape
        self.fc = nn.Linear(a_dim, self.hidden_dim)

        # 注意力权重计算
        self.attention_weights = nn.Linear(self.hidden_dim, b_dim)

    def forward(self, a, b):
        """
        Args:
            a: 输入向量a, shape: (batch_size, a_dim)
            b: 输入向量b, shape: (batch_size, b_dim)

        Returns:
            b_original: 原始b向量
            b_weighted: 加权后的b特征
            attention_weights: 注意力权重
        """

        # 1. 将a通过FC层转换为与b相同的shape
        a_transformed = self.fc(a)  # (batch_size, hidden_dim)

        # 2. 计算注意力权重
        attention_scores = self.attention_weights(a_transformed)  # (batch_size, b_dim)
        attention_weights = F.softmax(attention_scores, dim=-1)  # (batch_size, b_dim)

        # 3. 对b进行加权
        b_weighted = b * attention_weights  # (batch_size, b_dim)
        b = torch.concat([b, b_weighted], dim=1)

        return b


class DualCrossAttentionModule(nn.Module):
    def __init__(self, a_dim, b_dim, hidden_dim=None, with_sub: bool = False):
        super(DualCrossAttentionModule, self).__init__()
        self.a2b = CrossAttentionModule(a_dim, b_dim, hidden_dim)
        self.b2a = CrossAttentionModule(b_dim, a_dim, hidden_dim)
        self.with_sub = with_sub

    def forward(self, a, b):
        if self.with_sub:
            fusion = torch.concat([self.a2b(a, b), b - a, self.b2a(b, a)], dim=1)
        else:
            fusion = torch.concat([self.a2b(a, b), self.b2a(b, a)], dim=1)
        return fusion


# 测试代码
if __name__ == "__main__":
    # 设置随机种子以便复现
    torch.manual_seed(42)

    # 定义输入维度
    batch_size = 4
    a_dim = 10
    b_dim = 8

    # 创建模型
    model = CrossAttentionModule(a_dim, b_dim)
    dual_model = DualCrossAttentionModule(a_dim, b_dim)
    # 创建随机输入
    a = torch.randn(batch_size, a_dim)
    b = torch.randn(batch_size, b_dim)

    print(f"输入a的shape: {a.shape}")
    print(f"输入b的shape: {b.shape}")

    # 前向传播
    b_original = model(a, b)
    dual = dual_model(a, b)

    print(f"atten: {b_original.shape}, dual: {dual.shape}")
