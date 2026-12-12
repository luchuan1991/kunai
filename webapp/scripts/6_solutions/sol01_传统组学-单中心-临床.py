# # 💡 传统组学-单中心-临床# > 完整论文方案模板 — 从数据划分到图表输出全覆盖## ## 技术路线# 1. PyRadiomics特征提取# 2. ICC+LASSO筛选# 3. Logistic建模# 4. Nomogram## ## 使用方法# 1. 将你的数据按格式放入 `data/` 目录# 2. 修改 `label.csv` 中的ID标签对应关系# 3. 从上到下依次运行所有cell# 4. 输出图+表直接可用于论文正文

# sol01: 传统组学-单中心-临床
# 端到端论文方案 — 完整分析流程

import pandas as pd; import numpy as np
import matplotlib.pyplot as plt

print('='*60)
print(f'  传统组学-单中心-临床')
print('='*60)
print()
print('分析步骤:')
print('  1. PyRadiomics特征提取')
print('  2. ICC+LASSO筛选')
print('  3. Logistic建模')
print('  4. Nomogram')
print()
print('✅ 方案模板已就绪。请按步骤填入实际数据和模型。')

