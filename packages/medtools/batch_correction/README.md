# 批次效应校正

> ComBat多中心数据标准化，消除批次间系统性差异

---

## 什么是批次效应

在多中心研究中，不同医院/设备/时间采集的数据存在系统性差异：
- **影像数据**：不同CT/MRI设备的扫描参数、重建算法
- **组学特征**：不同勾画者、不同软件版本提取的特征
- **临床数据**：不同实验室的检测标准、试剂批次

批次效应会导致：
- 模型在外部中心性能下降
- 特征分布不一致
- 统计分析结果偏倚

---

## ComBat算法

ComBat（Combining Batches）是最常用的批次效应校正方法：
- 基于经验贝叶斯框架
- 保留生物学差异，消除技术性差异
- 适用于影像组学、基因组学、代谢组学

---

## 使用流程

### 1. 准备数据

```csv
ID,feature1,feature2,...,batch,label
P001,1.2,3.4,...,center1,0
P002,2.1,1.5,...,center1,1
P003,1.8,2.9,...,center2,0
```

- `batch`列：标识数据来源（center1/center2/center3）
- 至少需要2个批次

### 2. 运行ComBat校正

```python
from neuroCombat import neuroCombat
import pandas as pd

# 读取数据
data = pd.read_csv('features.csv')
features = data.drop(['ID', 'batch', 'label'], axis=1).T  # 转置为 (特征×样本)
batch = data['batch'].values

# ComBat校正
data_combat = neuroCombat(dat=features, batch=batch)['data']

# 保存校正后的数据
corrected = pd.DataFrame(data_combat.T, columns=features.index)
corrected.insert(0, 'ID', data['ID'])
corrected['label'] = data['label']
corrected.to_csv('features_corrected.csv', index=False)
```

### 3. 验证校正效果

- **PCA可视化**：校正前后各批次的分布
- **统计检验**：批次间特征分布差异（t检验/ANOVA）
- **建模验证**：校正后模型在外部中心的性能提升

---

## 注意事项

1. **先校正，再划分训练/测试集**
2. **保留生物学协变量**：年龄、性别等应作为协变量输入
3. **样本量要求**：每个批次至少10个样本
4. **不适用场景**：批次与标签完全混淆（如center1全是阳性，center2全是阴性）

---

## 输入输出

**输入**：
- `features.csv`：多中心特征矩阵（含batch列）
- `batch_info.csv`：批次信息（可选）

**输出**：
- `features_corrected.csv`：校正后的特征
- `pca_before_after.png`：校正前后PCA对比
- `batch_effect_test.csv`：批次效应检验结果

---

## 依赖

```bash
pip install neuroCombat
```
