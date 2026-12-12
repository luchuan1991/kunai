# medml — 机器学习 / 影像组学模块

> kunai 的传统机器学习与影像组学能力层。对应资产库相关章节（影像组学 / 结构化建模 / 可解释性）。

## 模块

| 模块 | 功能 | 位置 |
|------|------|------|
| `structured/` | 多中心结构化数据建模（分类 / 回归 / 生存分析），可复用代码在 `src/` 下 | `packages/medml/structured/` |
| `config.yaml` | 全局配置（特征列、模型超参、输出路径） | 包根目录 |
| `requirements*.txt` | 基础 / 完整依赖清单 | 包根目录 |
| `validate_system.sh` | 运行自检脚本 | 包根目录 |

`structured/` 下三个子项目共享同一套 `src/` 结构：

- `multicenter_classification/src/`：数据清洗、特征工程（Lasso / 单变量 F 检验 / 随机森林重要性）、模型（Logistic / RF / SVM / 深度学习）、评估与 SHAP 可解释。
- `multicenter_regression/src/`：回归建模与评估。
- `multicenter_survival/src/`：生存分析建模与评估。

## 快速开始

```python
import medml

# 访问结构化建模子模块（首次访问时按需加载，不触发重依赖）
from medml.structured.multicenter_classification.src.models import standard_classification
```

脚本化运行（推荐，自带伪数据）：

```bash
cd packages/medml
pip install -r requirements_basic.txt
python structured/multicenter_classification/run_analysis.py   # 或包内对应 main.py
```

## 依赖

`torch` / `scikit-learn` / `pyradiomics` / `lifelines` / `shap` / `xgboost` / `lightgbm` /
`neuroCombat` / `pingouin`（核心）；`zkey_algo` 为私有核心算法库（可选，见 `CONTRIBUTING.md`）。

## 设计约定

- `import medml` 不触发任何重依赖；`medml.structured` 在首次访问时懒加载。
- 影像组学特征提取走 `pyradiomics`；模型可解释走 `shap`。
- 与 `meddl`（深度学习）、`medtools`（IO / 可视化）配合形成"组学 → 建模 → 可视化"闭环。
