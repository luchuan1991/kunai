"""
dataset.py - Data split generation for sol4: 传统组学-单中心-多模态-临床
Section:
  Step0: 生成数据划分 (Generate Data Splits)
"""

# ===== Step0: 生成数据划分 (Generate Data Splits) =====
import pandas as pd
from config import get_param  # unified config loader

# label_path指定你单中心的label文件路径
label_path = get_param('label_file', 'E:/kunai/data/structured/label.csv')
data = pd.read_csv(label_path)

# 数据划分由train.py中的split_dataset调用完成，此处可用于预处理或生成group.csv
# 运行train.py后，group.csv将自动生成在当前目录。
print(f"数据集大小: {data.shape}")
print(data['label'].value_counts())
