---
name: kunai-ml-line
description: 机器学习能力线的选型与避坑：队列划分、特征筛选、分类建模、模型比较、可解释性、多视图融合、调参队列。触发词：机器学习、建模、训练、分类模型、随机森林、XGBoost、LightGBM、SVM、特征筛选、特征选择、模型比较、模型评价、AUC、可解释性、SHAP、置换重要性、多模态融合、多组学融合、融合建模、调参、网格搜索、交叉验证、防泄漏、数据泄漏。
category: kunai-line
line: ml
version: 1.0.0
disable-model-invocation: false
---

# kunai-ml-line — 机器学习能力线

完整子命令与参数：`kunai-std ml --help`。不要手抄命令清单，registry 是唯一真相。

## 命令怎么敲（registry ≠ CLI）

`registry`（`kunai_std/core/registry.py`）登记的是**能力清单**，是唯一真相；
但 **CLI 只暴露其中一部分子命令**，个别能力的 CLI 名字还与 registry 不同。
照 registry 名直接敲 `kunai-std ml <名字>` **可能报未知命令**。

正确的做法：

1. **先看 CLI 实际有什么**：`kunai-std ml --help`（这是命令名的唯一权威）
2. **CLI 里没有的能力走 Python API**：
   ```python
   import kunai_std as ks
   ks.ml.<函数名>(...)      # 函数名见 registry 的 entry 字段
   ```
3. **不确定就走智能体**：让 `kunai-std agent plan "<你的问题>"` 给出建议工具。

本技能正文里用到的命令名取自 registry，**敲之前先在 `--help` 里确认一次**。

## 先分清两种"建模"

| 目的 | 走哪条线 | 说明 |
|---|---|---|
| 解释某个暴露的效应 | **stats 线**（`uni_multivar` / `logistic` / `cox_reg`） | 要 OR/HR 和 CI，不要 AUC |
| 预测结局 | **本线**（`train` / `workflow`） | 要 AUC、校准、DCA |

用机器学习模型去报"某变量的 OR 值"是常见错误 —— 树模型的特征重要性不是效应量。

## 决策树

### 只想跑一个基线

`train` —— 默认 `logit_np`，**零依赖**（复用统计线的 Newton 解），不装 sklearn 也能跑。
这是临床预测模型最常见的基线，先跑通它再考虑复杂模型。

### 要投稿级完整流程

`workflow` —— 三法筛选 → 多模型训练 → 进阶分析，出 10 张投稿级图。
省事但要检查它替你做的每个决定。

### 要自己控制每一步

```
split  →  features  →  train  →  evaluate  →  explain
（划分）   （筛选）     （建模）   （评价）     （解释）
```

### 要比较多个模型

`compare` —— **同一划分**下比 Precision/Recall/F1/AUC + ROC 叠加。
不同划分下比 AUC 是无效比较（划分随机性会淹没模型差异）。

### 要调参

`grid` —— 模型 × 超参的交叉验证选型 + 留出集报告。
调参队列（`ml.queue` / `kunai-std tune`）支持暂停、续跑、失败重试，进程被杀也能续。

### 多模态 / 多组学融合

`fusion` —— 影像组学 / 转录组 / 临床各训一模型后按 AUC-softmax 加权。
**权重只在参考折上估**，这是防泄漏的关键。不要在全体数据上估权重再报融合 AUC。

## 红线（违反会让结论失效）

1. **编码器只在训练集 `fit`，验证集只 `transform`。** 全量标准化后再划分 = 数据泄漏，AUC 会虚高。
2. **同一划分下才能比较模型。** 换划分比 AUC 是噪声比信号。
3. **融合权重不能看测试集。** `fusion` 用 `scores_ref` 定权重、`scores_test` 只评价。
4. **EPV<10 时变量数过多。** `train` 会自动报 EPV 并警告，这是临床预测模型的常见硬伤。
5. **调参队列有成功有失败记 `partial`，不报 `success`。** 方法学段必须写明失败的组数，
   否则等于隐藏搜索空间里的失败。
6. **树模型的特征重要性 ≠ 效应量。** 要效应量走 stats 线。
7. **`grid` 选出的最优参数若与次优差距 <0.01，属噪声**，不要声称"最优"。

## 依赖分级（实测）

| 模型 | 需要装 |
|---|---|
| `logit_np` | 无（numpy/pandas/scipy） |
| `logistic` `svm` `rf` `et` `knn` `mlp` `gbdt` | `pip install -e ".[ml]"`（sklearn） |
| `xgb` `lgbm` | 另装 xgboost / lightgbm |

**没装 sklearn 也能做机器学习** —— `logit_np` + 全部评价/解释功能都在，
这是临床预测模型最常见的基线。

## 什么时候该换线

- **图像数据** → `dl` 线（分类/特征抽取/Grad-CAM）或 `radiomics` 线（手工特征）。
- **需要统计推断**（P 值、CI、假设检验） → 回 stats 线。ml 线的 `evaluate` 只给 Bootstrap CI。
- **多模态重活**（病理弱监督、WSI） → 走主仓 `medradiomics` / `meddl`，用本库的 `Result` 串起来。

## 产出

每次运行落 `runs/<run_id>/`：`tables/` `figures/` `metrics.json` `summary.md`。
模型可存（`save_model=True`），但**默认不存**，避免大文件堆积。
