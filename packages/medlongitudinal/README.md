# medlongitudinal 纵向时序医学分析包

面向医学纵向队列 / 多时点影像研究的 Python 包，把 5 大时序方法封装成
「零重依赖、可复现、可一键 demo、返回统一 dict」的标准 API。

方法来源：*Radiology* 2026 纵向乳腺癌 AI 风险分数研究。

## 依赖边界（硬约束）

| 依赖 | 用途 | import 方式 |
|------|------|------------|
| `numpy` | 核心（唯一） | 顶层 import |
| `pandas` | DataFrame / 长宽转换 | 函数体内懒加载 |
| `statsmodels` | MixedLM / GEE / Logit | 函数体内懒加载 |
| `lifelines` | CoxTimeVaryingFitter / CoxPHFitter | 函数体内懒加载 |
| `torch` | LSTM/GRU/TCN/Transformer | 函数体内懒加载（可选 extra） |
| `matplotlib` | 可视化 | 函数体内懒加载 |

`import medlongitudinal` **不触发** 上述任何重依赖 import（核心仅 numpy）。

## 安装

```bash
# 仅核心（numpy）
pip install -e .

# 全部功能
pip install -e ".[full,torch]"
```

## 快速开始

```python
import pandas as pd
import numpy as np
import medlongitudinal as ml

# 构造长格式纵向数据（患者 ID × 时点）
data = pd.DataFrame({
    "subject_id": ["A", "A", "A", "B", "B", "B"],
    "time": [0, 1, 2, 0, 1, 2],
    "value": [1.0, 2.0, 3.0, 1.0, 1.2, 1.5],
    "group": [1, 1, 1, 0, 0, 0],
})

# R1 delta 绝对/相对变化
d = ml.delta(data, kind="both")

# R2 轨迹特征（斜率/速度/加速度/波动度/cv/AUC/转折点）
feat = ml.extract_trajectory_features(data)

# R3 混合效应模型（time×group 交互）
res = ml.linear_mixed_model(data, group="group")
print(res["effect"], res["ci_low"], res["ci_high"], res["p_value"])
```

## 模块一览

| 模块 | 函数 | 需求 |
|------|------|------|
| `delta.py` | `delta` / `pairwise_delta` | R1 |
| `trajectory.py` | `extract_trajectory_features` | R2 |
| `mixed_effects.py` | `linear_mixed_model` / `nonlinear_mixed_model` | R3 / R8 |
| `gee.py` | `gee` | R4 |
| `survival.py` | `time_varying_cox` / `fixed_timepoint_predict` | R5 / R6 |
| `joint_model.py` | `two_stage_joint_model` / `joint_model_shared` | R7 / R11 |
| `deep_temporal.py` | `build_temporal_model` / `build_multitask_model` / `train_temporal_model` / `predict_temporal` | R9 / R12 |
| `visualization.py` | `plot_trajectories` / `plot_mean_trend` / `plot_delta_distribution` | R10 |

## 统一返回 dict 键

- 主效应（系数尺度）：`effect / se / ci_low / ci_high / p_value`
- 生存类追加：`hazard_ratio / hr_ci_low / hr_ci_high`（exp 变换）
- 明细系数：`fixed_effects`（LMM）/ `params`（GEE、Cox）/ `coefficients`（logistic）
- 随机效应：`random_effects`（方差分量 dict 或 BLUP DataFrame）
- 信息准则：`ic`（aic/bic/loglik）
- 预测性能：`performance`（auc/accuracy/sensitivity/specificity 或 c_index）
- 底层对象：`model`（可再 predict 的拟合对象）

## 端到端演示

```bash
python -m medlongitudinal.demo
```

两次运行输出逐位一致（seed=42 确定性）。

## 数据格式

- **长格式（默认）**：列 `subject_id`、`time`、`value`，可选 `feature`、`group`、
  `duration`/`event`、任意协变量列。
- **宽格式（可选）**：每患者一行，列 `t_{time}` 或 MultiIndex `(feature, time)`。

## 已知边界

- 两阶段联合模型为 naive 两阶段（忽略 BLUP 估计误差），仅供探索性预后分析。
- `joint_model_shared` 为 Python 近似实现，与 R `JMbayes2` 不逐位对齐。
