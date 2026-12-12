"""
深度生存分析
"""
from torch import nn


class DeepSurvival(nn.Module):
    def __init__(self, input_dim, hidden_dims=[64, 32]):
        super().__init__()
        layers = []
        prev_dim = input_dim
        for dim in hidden_dims:
            layers.extend([
                nn.Linear(prev_dim, dim),
                nn.ReLU(),
                nn.Dropout(0.2)
            ])
            prev_dim = dim
        layers.append(nn.Linear(prev_dim, 1))  # 风险评分
        self.network = nn.Sequential(*layers)
        
    def forward(self, x):
        risk = self.network(x)
        return risk
