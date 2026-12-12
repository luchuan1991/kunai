# # 🧊 3D深度学习分类 (CT/MRI)# > 3D ResNet/MedicalNet预训练，适用于体积影像直接分类

import torch; import torch.nn as nn; import numpy as np

# 3D CNN 基础模块
class Simple3DCNN(nn.Module):
    def __init__(self, in_channels=1, num_classes=2):
        super().__init__()
        self.conv1 = nn.Conv3d(in_channels, 32, kernel_size=3, padding=1)
        self.conv2 = nn.Conv3d(32, 64, kernel_size=3, padding=1)
        self.conv3 = nn.Conv3d(64, 128, kernel_size=3, padding=1)
        self.pool = nn.MaxPool3d(2)
        self.gap = nn.AdaptiveAvgPool3d(1)
        self.fc = nn.Linear(128, num_classes)
    
    def forward(self, x):
        x = self.pool(torch.relu(self.conv1(x)))
        x = self.pool(torch.relu(self.conv2(x)))
        x = self.pool(torch.relu(self.conv3(x)))
        x = self.gap(x).flatten(1)
        return self.fc(x)

model = Simple3DCNN()
x = torch.randn(2, 1, 64, 64, 64)  # [B, C, D, H, W]
out = model(x)
print(f'Input shape: {x.shape}')
print(f'Output shape: {out.shape} (logits for {out.shape[1]} classes)')
print(f'Total params: {sum(p.numel() for p in model.parameters()):,}')

