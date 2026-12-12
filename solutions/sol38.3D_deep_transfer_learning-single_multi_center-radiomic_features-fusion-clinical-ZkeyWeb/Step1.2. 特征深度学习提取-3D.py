# # Step1.2 特征深度学习提取-3D（开源适配版）
# 使用 zkey_algo.classification3d.eval_classification3d 加载训练好的 3D 模型，
# 提取全局池化向量，PCA 压缩到 8 维，产出 features/{model}_compress_features.csv。

import os

import pandas as pd
from zkey_algo import get_param_in_cwd
from zkey_algo.classification3d.eval_classification3d import init_from_zkey3d, extract_features
from zkey_algo.custom.components.comp1 import compress_df_feature

model_name = get_param_in_cwd('model_name')
model_root = get_param_in_cwd('model_root', 'dl_models')
data_pattern = get_param_in_cwd('data_pattern')
os.makedirs('features', exist_ok=True)

# 加载训练好的模型
model, class_names, device = init_from_zkey3d(os.path.join(model_root, model_name, 'viz'))

# 样本 = label 文件中的 ID（与下游特征表一致）
label_data = pd.read_csv(get_param_in_cwd('label_file', 'split_info/label-RND-0.csv'))
label_data['ID'] = label_data['ID'].map(
    lambda x: f"{x}.nii.gz" if not (str(x).endswith('.nii.gz') or str(x).endswith('.nii')) else x)
ids = label_data['ID'].tolist()
sample_paths = [os.path.join(data_pattern, i) for i in ids]

# 提取原始深度特征（全局池化向量）
_, features = extract_features(model, sample_paths, device, pca_components=None)
if features.size == 0:
    raise RuntimeError('[Step1.2] 3D 特征提取为空，请检查模型与数据')

features_df = pd.DataFrame(features, columns=[f'DL_{i}' for i in range(features.shape[1])])
features_df['ID'] = ids
cols = ['ID'] + [f'DL_{i}' for i in range(features.shape[1])]
features_df = features_df[cols]
features_df.to_csv(f'features/{model_name}_features.csv', index=False)
features_df.to_csv('features/dl_features.csv', index=False)

# PCA 压缩到 8 维
cm_features = compress_df_feature(features=features_df, dim=8, prefix='DL_', not_compress='ID')
cm_features.to_csv(f'features/{model_name}_compress_features.csv', index=False)
cm_features.to_csv('features/compress_features.csv', index=False)

print(f'[Step1.2] dl_features: {features_df.shape}, compress: {cm_features.shape}')
