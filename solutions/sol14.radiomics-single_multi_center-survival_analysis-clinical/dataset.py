"""
Dataset splitting for sol14: Survival analysis with Cox regression.
读生存数据（ID, event, duration, group），生成 split_info/label-RND-0.csv。
"""
import os

import pandas as pd

from config import get_param  # unified config loader

# Step0: 读生存数据，统一 group 值（val -> test），生成 split_info
label_path = get_param('survival_file', 'E:/kunai/data/imaging/CT/survival.csv')
data = pd.read_csv(label_path)
# 统一 group：val -> test（对齐 config 的 subsets: [train, test]）
data['group'] = data['group'].replace('val', 'test')
data['ID'] = data['ID'].map(
    lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or f"{x}".endswith('.nii')) else x)
os.makedirs('split_info', exist_ok=True)
data.to_csv('split_info/label-RND-0.csv', index=False)
print(f"split_info/label-RND-0.csv 生成完成，共 {len(data)} 条，group 分布：")
print(data['group'].value_counts().to_dict())
