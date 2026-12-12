# 结构化数据 · 多中心分类

> CSV临床/组学数据的多中心二分类与多分类建模全流程

---

## 适用场景

- 临床指标（年龄、性别、BMI、分期等）预测二分类结局
- 实验室检查、肿瘤标志物多中心验证
- 多中心数据多分类（3类及以上）
- 单中心建模 + 外部中心验证

---

## 目录结构

```
multicenter_classification/
├── data/
│   ├── raw/            # 原始 CSV（只读，禁止修改）
│   └── processed/      # 标准化/批次校正后的数据
├── notebooks/          # EDA 探索分析 Notebook
├── src/
│   ├── __init__.py
│   ├── data/
│   │   ├── cleaning.py                 # 数据清洗、标准化、分割
│   │   ├── data_loader.py              # 数据加载工具
│   │   ├── utils.py                    # 通用工具函数
│   │   ├── icc.py                      # ICC筛选（影像组学）
│   │   ├── lasso.py                    # Lasso特征选择
│   │   └── 计算无监督ITH Score.py      # ITH异质性评分辅助特征
│   ├── models/
│   │   ├── Comp2-结构化数据-二分类.py          # 单中心二分类（最常用）
│   │   ├── Comp2-结构化数据-多分类.py          # 单中心多分类
│   │   ├── Comp2-结构化数据-多中心二分类.py    # 多中心二分类验证
│   │   └── Comp2-结构化数据-多中心-多分类.py   # 多中心多分类验证
│   └── visualization/
│       ├── comparison.py               # 人机对比评估
│       ├── config.py                   # 评估配置
│       ├── utils.py                    # 评估工具函数
│       ├── 机器学习-SHAP value.py             # SHAP可解释性
│       ├── 机器学习-特征重要性及公式.py         # 特征重要性排序
│       └── 列线图-Nomogram.py                 # Nomogram列线图
├── models/             # 训练好的模型（.pkl）
├── config.yaml         # 路径与超参数配置
└── requirements.txt    # 依赖
```

---

## 快速选择脚本

| 我有的数据 | 任务目标 | 用哪个脚本 |
|-----------|---------|-----------|
| 单中心 CSV，二分类 | 标准分类建模 | `src/models/Comp2-结构化数据-二分类.py` |
| 单中心 CSV，多分类（≥3类） | 多分类建模 | `src/models/Comp2-结构化数据-多分类.py` |
| 多中心 CSV，二分类 | 多中心验证 | `src/models/Comp2-结构化数据-多中心二分类.py` |
| 多中心 CSV，多分类 | 多中心多分类验证 | `src/models/Comp2-结构化数据-多中心-多分类.py` |

---

## 标准数据格式

```csv
ID,feature1,feature2,...,label,center
patient001,1.2,3.4,...,1,A
patient002,2.1,1.5,...,0,B
```

- `label`：分类标签（二分类：0/1；多分类：0/1/2/...）
- `center`：中心编号（多中心验证时需要）

---

## 标准建模流程

```
CSV 数据
  ↓ data/raw/ 存放原始数据
  ↓ src/data/cleaning.py 标准化 + 缺失值处理 → data/processed/
  ↓ src/data/lasso.py 特征筛选（Lasso）
  ↓ src/models/ 建模（LR / SVM / XGBoost / RF）
  ↓ 效能评估（AUC / ACC / F1）
  ↓ src/visualization/ 可视化（SHAP / Nomogram / 人机对比）
  ↓ 多中心外部验证
```

---

## 建模算法

| 算法 | 优势 | 适用场景 |
|------|------|---------|
| Logistic回归 | 可解释性强 | 临床预测模型、列线图 |
| SVM | 小样本效果好 | 高维特征、非线性 |
| 随机森林 | 鲁棒性强 | 特征重要性、缺失值 |
| XGBoost | 性能优秀 | 高精度竞赛场景 |
| LightGBM | 速度快 | 大规模数据 |

---

## 输出结果

- `models/best_model.pkl`：最佳模型文件
- `results/model_performance.csv`：AUC、准确率、F1、敏感度、特异度
- `results/roc_curve.png`：ROC曲线（含多中心对比）
- `results/confusion_matrix.png`：混淆矩阵
- `results/shap_beeswarm.png`：SHAP特征贡献图
- `results/nomogram.png`：列线图

---

## 环境安装

```bash
pip install -r requirements.txt
```
