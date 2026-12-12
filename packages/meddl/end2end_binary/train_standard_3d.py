"""
标准化端到端二分类训练程序
使用3D卷积神经网络处理CT图像进行二分类任务
"""
import argparse
import os

import matplotlib.pyplot as plt
import nibabel as nib
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.optim as optim
from sklearn.model_selection import train_test_split
from torch.utils.data import DataLoader, Dataset
from tqdm import tqdm

# 检查CUDA可用性
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
print(f"使用设备: {device}")

class CTImageDataset(Dataset):
    """
    CT图像数据集类，用于加载和预处理3D CT扫描数据
    """
    def __init__(self, image_dir, labels_df, transform=None, max_samples=None):
        self.image_dir = image_dir
        self.labels_df = labels_df
        self.transform = transform

        # 如果指定了最大样本数，则限制数据集大小以加快测试速度
        if max_samples and len(self.labels_df) > max_samples:
            self.labels_df = self.labels_df.iloc[:max_samples]

        # 确保图像文件存在
        self.valid_samples = []
        for _, row in self.labels_df.iterrows():
            img_path = os.path.join(self.image_dir, row['ID'])
            if os.path.exists(img_path):
                self.valid_samples.append(row)

        print(f"找到 {len(self.valid_samples)} 个有效的图像文件")

    def __len__(self):
        return len(self.valid_samples)

    def __getitem__(self, idx):
        row = self.valid_samples[idx]
        img_path = os.path.join(self.image_dir, row['ID'])

        # 加载NIfTI图像
        img = nib.load(img_path)
        img_data = img.get_fdata()

        # 简单的预处理：归一化到[0,1]范围
        img_data = (img_data - img_data.min()) / (img_data.max() - img_data.min() + 1e-8)

        # 确保数据是float32类型
        img_data = img_data.astype(np.float32)

        # 转换为PyTorch张量 (C, H, W, D)
        img_tensor = torch.FloatTensor(img_data).unsqueeze(0)  # 添加通道维度

        label = torch.LongTensor([int(row['label'])])[0]  # 标签为0或1

        return img_tensor, label

class Simple3DCNN(nn.Module):
    """
    简化的3D卷积神经网络
    """
    def __init__(self, num_classes=2, input_channels=1):
        super().__init__()

        self.conv1 = nn.Conv3d(input_channels, 8, kernel_size=3, padding=1)
        self.bn1 = nn.BatchNorm3d(8)
        self.pool1 = nn.MaxPool3d(2)

        self.conv2 = nn.Conv3d(8, 16, kernel_size=3, padding=1)
        self.bn2 = nn.BatchNorm3d(16)
        self.pool2 = nn.MaxPool3d(2)

        self.conv3 = nn.Conv3d(16, 32, kernel_size=3, padding=1)
        self.bn3 = nn.BatchNorm3d(32)
        self.pool3 = nn.MaxPool3d(2)

        self.global_avg_pool = nn.AdaptiveAvgPool3d((1, 1, 1))

        self.classifier = nn.Sequential(
            nn.Dropout(0.5),
            nn.Linear(32, 64),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(64, num_classes)
        )

        self.relu = nn.ReLU()

    def forward(self, x):
        x = self.relu(self.bn1(self.conv1(x)))
        x = self.pool1(x)

        x = self.relu(self.bn2(self.conv2(x)))
        x = self.pool2(x)

        x = self.relu(self.bn3(self.conv3(x)))
        x = self.pool3(x)

        x = self.global_avg_pool(x)
        x = x.view(x.size(0), -1)  # 展平

        x = self.classifier(x)
        return x

def train_model(model, train_loader, val_loader, num_epochs=10, learning_rate=0.001):
    """
    训练模型
    """
    criterion = nn.CrossEntropyLoss()
    optimizer = optim.Adam(model.parameters(), lr=learning_rate, weight_decay=1e-5)
    scheduler = optim.lr_scheduler.StepLR(optimizer, step_size=7, gamma=0.1)

    train_losses = []
    val_accuracies = []

    for epoch in range(num_epochs):
        print(f"\nEpoch [{epoch+1}/{num_epochs}]")

        # 训练阶段
        model.train()
        running_loss = 0.0
        for inputs, labels in tqdm(train_loader, desc=f"Training Epoch {epoch+1}"):
            inputs, labels = inputs.to(device), labels.to(device)

            optimizer.zero_grad()
            outputs = model(inputs)
            loss = criterion(outputs, labels)
            loss.backward()
            optimizer.step()

            running_loss += loss.item()

        epoch_train_loss = running_loss / len(train_loader)
        train_losses.append(epoch_train_loss)
        print(f"Training Loss: {epoch_train_loss:.4f}")

        # 验证阶段
        model.eval()
        correct = 0
        total = 0
        with torch.no_grad():
            for inputs, labels in val_loader:
                inputs, labels = inputs.to(device), labels.to(device)
                outputs = model(inputs)
                _, predicted = torch.max(outputs.data, 1)
                total += labels.size(0)
                correct += (predicted == labels).sum().item()

        val_accuracy = 100 * correct / total
        val_accuracies.append(val_accuracy)
        print(f'Validation Accuracy: {val_accuracy:.2f}%')

        scheduler.step()

    return train_losses, val_accuracies

def plot_results(train_losses, val_accuracies, output_dir):
    """
    绘制训练结果
    """
    plt.figure(figsize=(15, 5))

    # 绘制训练损失
    plt.subplot(1, 3, 1)
    plt.plot(train_losses)
    plt.title('Training Loss')
    plt.xlabel('Epoch')
    plt.ylabel('Loss')
    plt.grid(True)

    # 绘制验证准确率
    plt.subplot(1, 3, 2)
    plt.plot(val_accuracies)
    plt.title('Validation Accuracy')
    plt.xlabel('Epoch')
    plt.ylabel('Accuracy (%)')
    plt.grid(True)

    # 绘制综合图
    plt.subplot(1, 3, 3)
    ax1 = plt.gca()
    ax2 = ax1.twinx()

    ax1.plot(train_losses, 'b-', label='Training Loss')
    ax1.set_xlabel('Epoch')
    ax1.set_ylabel('Loss', color='b')

    ax2.plot(val_accuracies, 'r-', label='Validation Accuracy')
    ax2.set_ylabel('Accuracy %', color='r')

    plt.title('Training Progress')
    plt.grid(True)

    plt.tight_layout()

    # 保存图片
    plt.savefig(os.path.join(output_dir, 'training_results.png'), dpi=300, bbox_inches='tight')
    plt.show()

def main():
    parser = argparse.ArgumentParser(description='3D CNN for Medical Image Classification')
    parser.add_argument('--data_dir', type=str, default='/mnt/data/vscode/zcode/data/imaging/CT/images',
                        help='Path to CT images directory')
    parser.add_argument('--label_file', type=str, default='/mnt/data/vscode/zcode/data/imaging/CT/label.csv',
                        help='Path to label CSV file')
    parser.add_argument('--batch_size', type=int, default=2, help='Batch size (reduce if CUDA memory error)')
    parser.add_argument('--epochs', type=int, default=5, help='Number of training epochs')
    parser.add_argument('--learning_rate', type=float, default=0.001, help='Learning rate')
    parser.add_argument('--max_samples', type=int, default=20, help='Max samples to use for faster testing')
    parser.add_argument('--output_dir', type=str, default='./outputs', help='Output directory')

    args = parser.parse_args()

    print("开始3D医学图像二分类训练...")

    # 加载标签数据
    labels_df = pd.read_csv(args.label_file)
    print(f"加载了 {len(labels_df)} 个样本的标签")

    # 分割数据集
    train_df, temp_df = train_test_split(labels_df, test_size=0.4, stratify=labels_df['label'], random_state=42)
    val_df, test_df = train_test_split(temp_df, test_size=0.5, stratify=temp_df['label'], random_state=42)

    print(f"训练集: {len(train_df)}, 验证集: {len(val_df)}, 测试集: {len(test_df)}")

    # 创建数据集
    train_dataset = CTImageDataset(args.data_dir, train_df, max_samples=args.max_samples)
    val_dataset = CTImageDataset(args.data_dir, val_df, max_samples=min(len(val_df), args.max_samples//4))
    test_dataset = CTImageDataset(args.data_dir, test_df, max_samples=min(len(test_df), args.max_samples//4))

    # 创建数据加载器
    train_loader = DataLoader(train_dataset, batch_size=args.batch_size, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_dataset, batch_size=args.batch_size, shuffle=False, num_workers=0)
    test_loader = DataLoader(test_dataset, batch_size=args.batch_size, shuffle=False, num_workers=0)

    # 初始化模型
    model = Simple3DCNN(num_classes=2).to(device)
    print(f"模型参数数量: {sum(p.numel() for p in model.parameters() if p.requires_grad)}")

    # 训练模型
    train_losses, val_accuracies = train_model(
        model, train_loader, val_loader,
        num_epochs=args.epochs,
        learning_rate=args.learning_rate
    )

    # 在测试集上评估
    model.eval()
    correct = 0
    total = 0
    all_predictions = []
    all_labels = []

    with torch.no_grad():
        for inputs, labels in test_loader:
            inputs, labels = inputs.to(device), labels.to(device)
            outputs = model(inputs)
            _, predicted = torch.max(outputs, 1)
            total += labels.size(0)
            correct += (predicted == labels).sum().item()

            all_predictions.extend(predicted.cpu().numpy())
            all_labels.extend(labels.cpu().numpy())

    test_accuracy = 100 * correct / total
    print(f'\n测试集准确率: {test_accuracy:.2f}%')

    # 绘制结果
    plot_results(train_losses, val_accuracies, args.output_dir)

    # 保存模型
    model_path = os.path.join(args.output_dir, 'best_model.pth')
    torch.save(model.state_dict(), model_path)
    print(f"模型已保存到: {model_path}")

    # 保存训练历史
    history = {
        'train_losses': train_losses,
        'val_accuracies': val_accuracies,
        'test_accuracy': test_accuracy
    }
    import pickle
    with open(os.path.join(args.output_dir, 'training_history.pkl'), 'wb') as f:
        pickle.dump(history, f)

    print("训练完成!")

if __name__ == "__main__":
    main()
