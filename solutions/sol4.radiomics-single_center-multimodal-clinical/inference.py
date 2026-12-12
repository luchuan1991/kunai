"""
inference.py - Inference for sol4: 传统组学-单中心-多模态-临床
Section:
  Step2: 模型推理 (Model Inference)
"""

# ===== Step2: 模型推理 (Model Inference) =====
import os

import joblib
from config import get_param  # unified config loader

# 加载训练好的模型并对新数据进行推理
model_dir = get_param('model_dir', 'models')
results_dir = get_param('results_dir', 'results')
labels = [get_param('task_column', 'label')]

# 加载测试数据
# 请根据实际情况替换为你的测试数据文件路径
# test_data = pd.read_csv('your_test_data.csv')
# X_test = test_data.drop(labels + ['ID'], axis=1, errors='ignore')

# 遍历所有保存的模型并进行推理
model_names = ['SVM', 'KNN', 'RandomForest', 'ExtraTrees', 'XGBoost', 'LightGBM', 'MLP', 'LR']
for label in labels:
    for mn in model_names:
        model_path = os.path.join(model_dir, f'Rad_{mn}_{label}.pkl')
        if os.path.exists(model_path):
            model = joblib.load(model_path)
            print(f"已加载模型: {model_path}")
            # pred = model.predict_proba(X_test)
            # pd.DataFrame(pred, columns=[f'{label}-{i}' for i in range(pred.shape[1])]).to_csv(
            #     f'{results_dir}/inference_{mn}_{label}.csv', index=False)
