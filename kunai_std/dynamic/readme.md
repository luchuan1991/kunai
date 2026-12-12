# `dynamic`

动态预测：患者—次面板、时间验证、滚动更新、多定义稳健性、联合建模。对应博士后在站课题的核心方法学需求：

- 文件数：5，代码行数约 789

## 文件与职责

| 文件 | 行数 | 职责 |
|---|---|---|
| `__init__.py` | 21 | 动态预测：患者—次面板、时间验证、滚动更新、多定义稳健性、联合建模。对应博士后在站课题的核心方法学需求： |
| `joint.py` | 171 | 纵向指标与生存结局的联合建模（联合模型 / 两步法）。要回答的问题 |
| `landmark.py` | 244 | 动态预测与时间验证：模型不是训一次用一辈子。临床部署的真实问题是：模型在 2024 年训练，2025 年换了一批患者、换了透析机、 |
| `panel.py` | 198 | 患者—次（patient–visit）面板：把重复测量构造成可动态预测的样本。为什么单独一层 |
| `robustness.py` | 155 | 多定义稳健性：同一结局换几种定义，结论还成立吗。文档里 IDH 有三种定义（收缩压降≥20 或 MAP 降≥10 伴症状；最低收缩压<90 且需干预； |

## 主要接口

| 接口 | 类型 | 所在文件 | 用途 |
|---|---|---|---|
| `joint_model` | 函数 | `joint.py` | 两步法：纵向指标 → 个体截距/斜率 → Cox。 |
| `st_norm_sf` | 函数 | `joint.py` | — |
| `temporal_split` | 函数 | `landmark.py` | 按时间切分：早期训练、晚期验证。 |
| `dynamic_eval` | 函数 | `landmark.py` | 时间验证 + 动态 AUC 曲线（可带滚动重训）。 |
| `rolling_refit` | 函数 | `landmark.py` | 逐段重训的明细：每段的训练量、验证 AUC。 |
| `window_features` | 函数 | `panel.py` | 生成"只看过去"的窗口特征。关键实现：先 ``shift(1)`` 再 ``rolling(window)``。顺序反了就会把当次值算进窗口， |
| `build_patient_visit` | 函数 | `panel.py` | 构造"患者—次"建模表（文档里 4.5 万条观测的那一层）。 |
| `panel_summary` | 函数 | `panel.py` | 快速体检：每人观测数分布与事件率。 |
| `multi_definition` | 函数 | `robustness.py` | 同一批特征、多套结局定义并行建模，比较区分度与定义间一致性。 |

## 依赖

`numpy`、`pandas`、`scipy`

## 对外导出（`__init__.__all__`）

`build_patient_visit`、`window_features`、`panel_summary`、`temporal_split`、`dynamic_eval`、`rolling_refit`、`multi_definition`、`joint_model`

## 使用约定

- 所有分析函数返回统一的 `Result`，产物落在 `<out>/runs/<run_id>/`（tables / figures / summary.md / metrics.json）。
- 统计与机器学习模块默认不引入重依赖；需要 torch / R 的能力会显式提示。
- 图表语言用 `ks.set_language('zh'|'en')` 切换，字体由 `core/fonts.py` 统一。
