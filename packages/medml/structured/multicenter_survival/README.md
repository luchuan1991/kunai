# 结构化数据 · 多中心生存分析

> CSV临床/组学数据的多中心生存预测建模全流程（Cox / RSF / Lasso-Cox）

---

## 适用场景

- 预测总生存期（OS）、无进展生存期（PFS）、无病生存期（DFS）
- 多中心 Cox 回归 + 外部 C-index 验证
- Lasso-Cox 特征筛选 + 风险分层
- Kaplan-Meier 生存曲线绘制与 Log-rank 检验

---

## 目录结构

```
multicenter_survival/
├── data/
│   ├── raw/            # 原始生存数据 CSV（只读）
│   └── processed/      # 清洗后数据
├── notebooks/          # EDA 探索分析 Notebook
├── src/
│   ├── __init__.py
│   ├── data/
│   │   └── 计算无监督ITH Score.py   # ITH辅助特征（可选）
│   ├── models/         # 放置生存分析脚本（待补充）
│   └── visualization/
│       ├── 机器学习-SHAP value.py
│       ├── 机器学习-特征重要性及公式.py
│       └── 列线图-Nomogram.py       # 生存列线图
├── models/             # 训练好的模型文件
├── config.yaml
└── requirements.txt
```

---

## 标准数据格式

```csv
ID,duration,event,age,gender,stage,biomarker,center
P001,24,1,55,1,3,120.5,A
P002,36,0,48,0,2,98.3,B
P003,12,1,62,1,4,145.2,A
```

- `duration`：生存时间（月）
- `event`：事件发生=1，删失=0
- `center`：中心编号（多中心验证时需要）

---

## 标准建模流程

```
生存数据 CSV
  ↓ data/raw/ → 清洗 → data/processed/
  ↓ 单因素Cox筛选（p<0.05）
  ↓ Lasso-Cox 特征压缩
  ↓ 多因素Cox / 随机生存森林 (RSF) 建模
  ↓ C-index / IBS 评估
  ↓ Kaplan-Meier 高低风险分层（Log-rank检验）
  ↓ 多中心外部验证（中心B C-index）
  ↓ Nomogram 列线图可视化
```

---

## 主要方法

| 方法 | 说明 | 适用场景 |
|------|------|---------|
| Kaplan-Meier | 描述性生存曲线，Log-rank检验 | 分组比较 |
| Cox比例风险 | 评估协变量HR，多因素控制 | 临床预测模型 |
| Lasso-Cox | L1正则化自动特征选择 | 高维特征降维 |
| 随机生存森林 | 非参数，无比例风险假设 | 非线性、交互效应 |

---

## 评估指标

| 指标 | 说明 | 理想值 |
|------|------|--------|
| C-index | 一致性指数（类似AUC） | >0.7 为良好 |
| IBS | 综合Brier分数 | 越小越好 |
| Log-rank p | 生存曲线组间差异 | <0.05 显著 |

---

## 环境安装

```bash
pip install -r requirements.txt
# 主要依赖：lifelines, scikit-survival
```
