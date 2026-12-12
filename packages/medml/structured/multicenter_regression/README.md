# 结构化数据 · 多中心回归

> CSV临床/组学数据的多中心连续值预测建模全流程

---

## 适用场景

- 连续结局预测：肿瘤大小、评分、生物标志物浓度
- 多中心回归泛化验证
- 量表评分（中医证候、生活质量）回归分析

---

## 目录结构

```
multicenter_regression/
├── data/
│   ├── raw/            # 原始 CSV（只读，禁止修改）
│   └── processed/      # 标准化后的数据
├── notebooks/          # EDA 探索分析 Notebook
├── src/
│   ├── __init__.py
│   ├── data/
│   │   └── 计算无监督ITH Score.py   # ITH异质性评分辅助特征
│   ├── models/
│   │   └── Comp2-结构化数据-回归.py  # 多中心回归建模
│   └── visualization/
│       ├── 机器学习-SHAP value.py    # SHAP可解释性
│       ├── 机器学习-特征重要性及公式.py
│       └── 列线图-Nomogram.py
├── models/             # 训练好的模型（.pkl）
├── config.yaml
└── requirements.txt
```

---

## 标准数据格式

```csv
ID,feature1,feature2,...,label,center
patient001,1.2,3.4,...,23.5,A
patient002,2.1,1.5,...,18.2,B
```

- `label`：连续型目标变量（如肿瘤体积 cm³、评分值）
- `center`：中心编号（多中心验证时需要）

---

## 标准建模流程

```
CSV 数据
  ↓ data/raw/ → 标准化 → data/processed/
  ↓ 特征筛选（相关系数 + Lasso回归）
  ↓ src/models/Comp2-结构化数据-回归.py（Ridge / SVR / XGBoost / RF回归）
  ↓ 效能评估（R² / MAE / RMSE）
  ↓ 多中心外部验证
```

---

## 评估指标

| 指标 | 说明 | 理想值 |
|------|------|--------|
| R² | 决定系数 | 越接近1越好 |
| MAE | 平均绝对误差 | 越小越好 |
| RMSE | 均方根误差 | 越小越好 |
| MAPE | 平均绝对百分比误差 | 越小越好 |

---

## 建模算法

| 算法 | 适用场景 |
|------|---------|
| Ridge / Lasso 回归 | 线性关系、可解释性强 |
| SVR | 小样本非线性 |
| 随机森林回归 | 稳健性、特征重要性 |
| XGBoost 回归 | 高精度、大样本 |

---

## 环境安装

```bash
pip install -r requirements.txt
```
