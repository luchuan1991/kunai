"""
特征融合模块
"""
import torch
from torch import nn


class AttentionFusion(nn.Module):
    def __init__(self, feature_dims):
        super().__init__()
        self.fusion_layers = nn.ModuleList([
            nn.Linear(dim, 64) for dim in feature_dims
        ])
        self.attention = nn.MultiheadAttention(embed_dim=64, num_heads=8)
        self.classifier = nn.Linear(64, 1)
        
    def forward(self, features):
        # 特征变换
        transformed = [layer(feat) for layer, feat in zip(self.fusion_layers, features)]
        # 连接
        combined = torch.stack(transformed, dim=0)  # [num_features, batch, 64]
        # 注意力融合
        fused, _ = self.attention(combined, combined, combined)
        # 分类
        output = self.classifier(fused.mean(dim=0))
        return output
