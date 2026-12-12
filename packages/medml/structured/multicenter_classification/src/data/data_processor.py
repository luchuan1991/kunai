"""
数据预处理和清洗脚本
"""
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.preprocessing import StandardScaler, MinMaxScaler
import os

# 设置输出目录
os.makedirs('img', exist_ok=True)
os.makedirs('data/processed', exist_ok=True)

def load_and_clean_data(feature_path, label_path):
    """加载并清洗数据"""
    print("正在加载数据...")

    # 加载数据
    feature_data = pd.read_csv(feature_path)
    label_data = pd.read_csv(label_path)

    print(f"原始特征数据形状: {feature_data.shape}")
    print(f"原始标签数据形状: {label_data.shape}")

    # 检查缺失值
    print(f"\n特征数据缺失值: {feature_data.isnull().sum().sum()}")
    print(f"标签数据缺失值: {label_data.isnull().sum().sum()}")

    # 合并数据
    merged_data = pd.merge(feature_data, label_data, on=['ID'], how='inner')
    print(f"合并后数据形状: {merged_data.shape}")

    # 移除ID列和标签列进行数据检查
    X = merged_data.drop(['ID', 'label'], axis=1)
    y = merged_data['label']

    print(f"特征维度: {X.shape}")
    print(f"标签分布:\n{y.value_counts()}")

    # 描述性统计
    print(f"\n数据基本统计信息:")
    print(X.describe())

    return merged_data, X, y

def visualize_data_distribution(X, y):
    """可视化数据分布"""
    fig, axes = plt.subplots(2, 2, figsize=(15, 12))

    # 1. 标签分布
    ax = axes[0, 0]
    y.value_counts().plot(kind='bar', ax=ax)
    ax.set_title('Label Distribution')
    ax.set_xlabel('Label')
    ax.set_ylabel('Count')
    ax.tick_params(axis='x', rotation=0)

    # 2. 特征统计（前20个特征的均值分布）
    ax = axes[0, 1]
    feature_means = X.iloc[:, :20].mean()
    feature_means.plot(kind='hist', bins=20, ax=ax)
    ax.set_title('Distribution of Feature Means (First 20 Features)')
    ax.set_xlabel('Mean Value')
    ax.set_ylabel('Frequency')

    # 3. 特征方差分布
    ax = axes[1, 0]
    feature_vars = X.var()
    ax.hist(feature_vars, bins=50)
    ax.set_title('Distribution of Feature Variances')
    ax.set_xlabel('Variance')
    ax.set_ylabel('Frequency')

    # 4. 样本数量统计
    ax = axes[1, 1]
    ax.pie([len(y[y==0]), len(y[y==1])], labels=['Class 0', 'Class 1'], autopct='%1.1f%%')
    ax.set_title('Class Proportion')

    plt.tight_layout()
    plt.savefig('img/data_distribution.png', dpi=300, bbox_inches='tight')
    plt.savefig('img/data_distribution.svg', dpi=300, bbox_inches='tight')
    print("数据分布图已保存到 img/data_distribution.*")

def preprocess_features(X, method='standard'):
    """特征预处理"""
    print(f"\n使用 {method} 方法进行特征预处理...")

    if method == 'standard':
        scaler = StandardScaler()
    elif method == 'minmax':
        scaler = MinMaxScaler()
    else:
        raise ValueError("Method must be 'standard' or 'minmax'")

    X_processed = scaler.fit_transform(X)
    X_processed = pd.DataFrame(X_processed, columns=X.columns)

    print(f"预处理后数据形状: {X_processed.shape}")
    print("预处理完成")

    return X_processed, scaler

def correlation_analysis(X, threshold=0.9):
    """相关性分析，去除高相关性特征"""
    print(f"\n进行相关性分析 (阈值: {threshold})...")

    # 计算相关性矩阵
    corr_matrix = X.corr()

    # 找到高度相关的特征对
    upper_triangle = corr_matrix.where(
        np.triu(np.ones(corr_matrix.shape), k=1).astype(bool)
    )

    high_corr_pairs = []
    for col in upper_triangle.columns:
        for idx in upper_triangle.index:
            if abs(upper_triangle.loc[idx, col]) > threshold:
                high_corr_pairs.append((idx, col, upper_triangle.loc[idx, col]))

    print(f"发现 {len(high_corr_pairs)} 对高度相关的特征")

    # 选择要移除的特征
    to_drop = set()
    for feat1, feat2, corr_val in high_corr_pairs:
        to_drop.add(feat2)  # 移除第二个特征

    print(f"计划移除 {len(to_drop)} 个高相关性特征")

    # 保留非高相关性特征
    selected_features = [col for col in X.columns if col not in to_drop]
    X_filtered = X[selected_features]

    print(f"过滤后特征数量: {len(selected_features)}")

    return X_filtered, selected_features

def save_processed_data(processed_data, output_path):
    """保存预处理后的数据"""
    processed_data.to_csv(output_path, index=False)
    print(f"预处理后的数据已保存到: {output_path}")

def main():
    # 路径设置
    feature_path = '/mnt/data/vscode/zcode/data/structured/rad_features.csv'
    label_path = '/mnt/data/vscode/zcode/data/structured/label.csv'

    # 加载和清洗数据
    merged_data, X, y = load_and_clean_data(feature_path, label_path)

    # 可视化数据分布
    visualize_data_distribution(X, y)

    # 相关性分析
    X_filtered, selected_features = correlation_analysis(X, threshold=0.9)
    print(f"经过相关性过滤后保留的特征: {len(selected_features)}")

    # 特征预处理
    X_processed, scaler = preprocess_features(X_filtered, method='standard')

    # 保存预处理后的数据
    processed_data = pd.concat([
        merged_data[['ID', 'label']].reset_index(drop=True),
        X_processed.reset_index(drop=True)
    ], axis=1)

    save_processed_data(processed_data, 'data/processed/processed_data.csv')

    # 保存scaler对象
    import joblib
    joblib.dump(scaler, 'data/processed/scaler.pkl')

    print("\n数据预处理完成!")
    print(f"- 原始特征数量: {X.shape[1]}")
    print(f"- 相关性过滤后: {len(selected_features)}")
    print(f"- 最终特征数量: {X_processed.shape[1]}")
    print(f"- 处理后的数据保存在: data/processed/processed_data.csv")
    print(f"- Scaler对象保存在: data/processed/scaler.pkl")

if __name__ == "__main__":
    main()