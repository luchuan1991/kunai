# sol40 通用表格数据工具箱

把两个医学案例抽象成通用、可复现的表格数据脚本，面向不会写代码的医生和医学研究生。各模块互不依赖，列名可通过命令行参数配置，不绑定任何疾病专名。

## 模块一览

- `survival_km/run_km.py`：通用生存分析。读入含生存时间、事件、分组的表，绘制多组 Kaplan-Meier 曲线（含 95% 置信区间）并做 log-rank 检验。
- `survival_km/run_cox.py`：通用 Cox 多因素回归。单因素 Cox 筛选 → LASSO-Cox 筛选 → 多因素 Cox 回归，计算 C-index 与 time-dependent AUC，并绘制 HR 森林图。
- `binary_clf/run_binary_clf.py`：通用二分类机器学习全流程。分层拆分、特征筛选、标准化、8 模型训练与指标对比，全程防数据泄漏。

## 目录结构

```
sol40.structured_data-survival_analysis-binary_classification/
├── README.md
├── survival_km/
│   ├── run_km.py
│   └── run_cox.py
├── binary_clf/
│   └── run_binary_clf.py
└── data/                         # 示例数据（由造数脚本生成）
    ├── survival_demo.csv
    └── binary_demo.csv
```

造数脚本在 `_archive/sol40_make_data.py`（临时脚本统一归档，不散落在方案根目录）。

## 环境要求

- Python：`C:/Users/24030/.workbuddy/binaries/python/envs/kunai-sol/Scripts/python.exe`
- 依赖：lifelines 0.30.3、scikit-learn 1.9.0、xgboost 3.4.0、lightgbm、pandas、numpy、matplotlib、seaborn
- 运行时环境变量：`PYTHONPATH=E:/kunai/packages/medml`（供 `utils.*` 兼容层导入）、`MPLBACKEND=Agg`（无界面画图）

## 快速开始

先生成示例数据：

```
"C:/Users/24030/.workbuddy/binaries/python/envs/kunai-sol/Scripts/python.exe" E:/kunai/_archive/sol40_make_data.py
```

其中 `survival_demo.csv` 为 300 行 × 7 列（`duration,event,group,age,bio1,bio2,noise`），`age/bio1/bio2/noise` 为带真实 Cox 关系的数值协变量；`binary_demo.csv` 为 2000 行 × 21 列。

### 模块 1：生存分析

```
cd "E:/kunai/solutions/sol40.structured_data-survival_analysis-binary_classification"
PYTHONPATH=E:/kunai/packages/medml MPLBACKEND=Agg "C:/Users/24030/.workbuddy/binaries/python/envs/kunai-sol/Scripts/python.exe" survival_km/run_km.py --data data/survival_demo.csv --duration duration --event event --group group --out survival_km/out
```

### 模块 2：Cox 多因素回归

```
cd "E:/kunai/solutions/sol40.structured_data-survival_analysis-binary_classification"
PYTHONPATH=E:/kunai/packages/medml MPLBACKEND=Agg "C:/Users/24030/.workbuddy/binaries/python/envs/kunai-sol/Scripts/python.exe" survival_km/run_cox.py --data data/survival_demo.csv --duration duration --event event --out survival_km/out_cox
```

### 模块 3：二分类

```
cd "E:/kunai/solutions/sol40.structured_data-survival_analysis-binary_classification"
PYTHONPATH=E:/kunai/packages/medml MPLBACKEND=Agg "C:/Users/24030/.workbuddy/binaries/python/envs/kunai-sol/Scripts/python.exe" binary_clf/run_binary_clf.py --data data/binary_demo.csv --label label --k 10 --test-size 0.2 --out binary_clf/out
```

## 参数说明

### survival_km/run_km.py

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--data` | `data/survival_demo.csv` | 输入 csv/tsv 路径，tsv/txt 自动用制表符 |
| `--duration` | `duration` | 生存时间列名 |
| `--event` | `event` | 事件列名，取值 0/1（0 删失，1 事件） |
| `--group` | `group` | 分组列名 |
| `--out` | `out` | 输出目录 |

### survival_km/run_cox.py

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--data` | `data/survival_demo.csv` | 输入 csv/tsv 路径，tsv/txt 自动用制表符 |
| `--duration` | `duration` | 生存时间列名 |
| `--event` | `event` | 事件列名，取值 0/1（0 删失，1 事件） |
| `--covariates` | 空（自动） | 逗号分隔协变量列名；不填则自动取所有数值列并排除 duration/event/group/ID |
| `--pvalue` | `0.05` | 单因素 Cox 筛选阈值 |
| `--time-points` | 空（自动） | 逗号分隔 time-AUC 时间点；不填则取事件时间的中位数、25%、75% 分位（去重后最多 3 个） |
| `--out` | `out_cox` | 输出目录 |

### binary_clf/run_binary_clf.py

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--data` | `data/binary_demo.csv` | 输入 csv 路径 |
| `--label` | `label` | 标签列名，需二分类（非 0/1 会提示并映射） |
| `--k` | `10` | SelectKBest 保留特征数 |
| `--test-size` | `0.2` | 测试集比例 |
| `--out` | `out` | 输出目录 |

## 输出文件

生存分析（`run_km.py`，在 `--out` 目录）：

- `km_curve.png`：多组 KM 曲线，含 95% 置信区间阴影与 risk table（可用时）
- `km_summary.txt`：各组样本数、事件数、删失数、中位生存时间，以及 log-rank p 值（≥2 组时）

Cox 多因素回归（`run_cox.py`，在 `--out` 目录）：

- `cox_summary.txt`：单因素 Cox 表（协变量/HR/95% CI/p）、LASSO 筛选特征、多因素 Cox 表（coef/HR/95% CI/p）、C-index 与各时间点 time-AUC
- `forest_plot.png`：多因素 Cox 的 HR 森林图（含 95% CI，HR=1 处标竖虚线）

二分类（`run_binary_clf.py`，在 `--out` 目录）：

- `model_results.csv`：8 模型指标，按 AUC 降序
- `report.md`：中文报告，含数据概况、指标对比表、最佳模型与结论
- `confusion_matrices.png`：每行 4 列的动态布局混淆矩阵（8 模型即 2×4）
- `feature_importance.png`：RandomForest 特征重要性排序（筛选后特征）

## 模型说明

二分类共 8 个模型：LR（逻辑回归）、RandomForest（随机森林）、XGBoost、KNN（K 近邻）、SVM（支持向量机）、ExtraTrees（极端随机树）、LightGBM、MLP（多层感知机）。特征重要性仅针对 RandomForest 绘制。

## 防泄漏说明

二分类流程中，特征筛选（SelectKBest）与标准化（StandardScaler）都只在训练集上 `fit`，测试集仅做 `transform`。缺失值填补同样只用训练集中位数。分层拆分保证训练集与测试集的标签比例一致。

## 可复现说明

示例数据由 `_archive/sol40_make_data.py` 用固定随机种子生成，拆分使用 `random_state=42`，模型内置固定随机种子，多次运行结果一致。换成自己的数据时，只要列名对应即可复用脚本。
