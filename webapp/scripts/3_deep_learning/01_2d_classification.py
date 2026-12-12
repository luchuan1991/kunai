# # 🖼️ 2D深度学习图像分类 (ResNet-50迁移学习)# > 迁移学习 Fine-tune ResNet-50，适用于舌象/病理/皮肤镜/X线等2D医学图像## ## 依赖# ```bash# pip install torch torchvision pillow matplotlib# ```

import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import DataLoader, TensorDataset
from torchvision import models, transforms
import numpy as np
import matplotlib.pyplot as plt
from sklearn.metrics import roc_auc_score, classification_report, confusion_matrix
import seaborn as sns

# 设备选择
device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
print(f'Using device: {device}')
if torch.cuda.is_available():
    print(f'GPU: {torch.cuda.get_device_name(0)}')
    print(f'Memory: {torch.cuda.get_device_properties(0).total_mem / 1e9:.1f} GB')

# 生成演示图像数据 (3通道 224x224)
np.random.seed(42); n_samples = 500
# 模拟图像数据：类别0纹理平滑，类别1纹理粗糙
X = np.random.randn(n_samples, 3, 224, 224).astype(np.float32)
y = np.zeros(n_samples, dtype=np.int64)
for i in range(n_samples):
    if i < n_samples // 2:
        X[i] += 0.5  # 类别1偏亮
        y[i] = 1

X_train, X_test = X[:400], X[400:]
y_train, y_test = y[:400], y[400:]

train_ds = TensorDataset(torch.tensor(X_train), torch.tensor(y_train))
test_ds = TensorDataset(torch.tensor(X_test), torch.tensor(y_test))
train_loader = DataLoader(train_ds, batch_size=32, shuffle=True)
test_loader = DataLoader(test_ds, batch_size=32)
print(f'Train: {len(train_ds)}, Test: {len(test_ds)}')

# 构建ResNet-50迁移学习模型
def create_model(num_classes=2):
    model = models.resnet50(weights=models.ResNet50_Weights.DEFAULT if hasattr(models, 'ResNet50_Weights') else None)
    # 冻结早期层
    for param in list(model.parameters())[:-20]:
        param.requires_grad = False
    model.fc = nn.Sequential(
        nn.Dropout(0.5),
        nn.Linear(model.fc.in_features, 256),
        nn.ReLU(),
        nn.Dropout(0.3),
        nn.Linear(256, num_classes)
    )
    return model.to(device)

model = create_model()
total_params = sum(p.numel() for p in model.parameters())
trainable_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
print(f'Total params: {total_params:,}')
print(f'Trainable params: {trainable_params:,}')

# 训练循环
criterion = nn.CrossEntropyLoss()
optimizer = optim.Adam(model.parameters(), lr=1e-4)
scheduler = optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=10)

train_losses, test_accs = [], []
for epoch in range(10):
    model.train()
    total_loss = 0
    for X_b, y_b in train_loader:
        X_b, y_b = X_b.to(device), y_b.to(device)
        optimizer.zero_grad()
        loss = criterion(model(X_b), y_b)
        loss.backward()
        optimizer.step()
        total_loss += loss.item()
    scheduler.step()
    
    # 验证
    model.eval()
    correct = 0
    with torch.no_grad():
        for X_b, y_b in test_loader:
            X_b, y_b = X_b.to(device), y_b.to(device)
            pred = model(X_b).argmax(dim=1)
            correct += (pred == y_b).sum().item()
    acc = correct / len(test_ds)
    train_losses.append(total_loss/len(train_loader))
    test_accs.append(acc)
    print(f'Epoch {epoch+1:2d}/10 | Loss: {total_loss/len(train_loader):.4f} | Test Acc: {acc:.4f}')

# 训练曲线
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4))
ax1.plot(train_losses, 'b-', marker='o')
ax1.set_xlabel('Epoch'); ax1.set_ylabel('Loss'); ax1.set_title('Training Loss')
ax2.plot(test_accs, 'g-', marker='s')
ax2.set_xlabel('Epoch'); ax2.set_ylabel('Accuracy'); ax2.set_title('Test Accuracy')
plt.tight_layout(); plt.show()

