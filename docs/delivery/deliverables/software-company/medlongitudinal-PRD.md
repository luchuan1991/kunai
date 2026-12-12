# medlongitudinal 纵向时序医学分析包 — PRD

> 项目：kunai 医学 AI 平台 · `packages/medlongitudinal/`（**新建独立包**）
> 方法来源：《Radiology丨时序纵向影像组学该怎么做？》— 拆解 *Radiology* 2026 纵向乳腺癌 AI 风险分数研究
> （Longitudinal Analysis of Changes in Deep Learning Image-based Breast Cancer Risk Scores over Time，IF 17.6）
> 资产库对齐：§99 Delta 影像组学 · §141 多任务头联合建模 · §422 纵向 VAR/mlVAR/CLPN · §964 T0 静态 + T1 动态两阶段预测
> 交付日期：2026-08-18 · PM：许清楚
> 状态：待架构师设计 → 工程师实现 → QA 验证
>
> ⚠️ 说明：目标路径 `E:\kunai\deliverables\software-company\medlongitudinal-PRD.md` 所在 E: 盘当前「No medium found」不可写，
> 本文件为**回退副本**（保存于 C:\Users\24030\）。待 E: 盘恢复后请主理人落盘到目标路径。

---

## 0. 项目信息

| 项 | 值 |
|----|----|
| Language | 中文（docstring/注释/README 中文） |
| Programming Language | Python ≥3.9（kunai 平台包，非前端） |
| Package Name | `medlongitudinal`（snake_case） |
| 路径 | `packages/medlongitudinal/` |
| 构建 | hatchling；ruff line-length=100 |
| 依赖边界 | 核心仅 `numpy`；`statsmodels`/`lifelines` 局部懒 import；`torch` 可选 extra |

**原始需求复述**：为 kunai 平台新建纵向时序医学分析包，覆盖「同一患者多个时间点数据如何变、变化多快、如何预测结局」的 5 大方法——① 变化影像组学（delta-radiomics）、② 轨迹特征提取、③ 混合效应模型 + GEE、④ 时变生存 + 固定时点预测 + 联合模型、⑤ 多期影像深度学习（可选 torch）。输入为「多时点特征矩阵」（不做影像特征提取），补齐 medstat 缺失的纵向统计空白。

---

## 1. 产品目标

**一句话**：一个面向医学纵向队列 / 多时点影像研究的 Python 包，把 5 大时序方法封装成「零重依赖、可复现、可一键 demo、返回统一 dict」的标准 API，让不会写代码的研究生/医生也能跑通纵向分析。

**3 条可衡量成功标准**：

1. **功能完整**：P0 全部 7 个能力（delta-radiomics、轨迹特征、LMM、GEE、时变 Cox、固定时点预测、两阶段联合模型）在仅 `numpy + statsmodels + lifelines` 下可用，≥ 60 条 pytest 用例全绿，其中含 1 条「参考案例数值复现」——病例组斜率 1.13/年 vs 对照组 0.09/年，斜率差 ≈1.04、p<0.001。
2. **零重依赖边界**：`import medlongitudinal` 在只装 numpy 的环境下**不触发**任何 `statsmodels`/`lifelines`/`torch` 的 import（CI 冒烟断言通过）。
3. **可交付可复现**：`python -m medlongitudinal.demo` 在 3 分钟内跑通端到端演示（合成纵向队列 + 5 方法 + 轨迹可视化），两次运行结果逐位一致；README 含可直接复制的最小示例。

---

## 2. 目标用户与用户故事

**目标用户**：医学研究生、临床医生、影像/组学研究者（无工程背景，需做纵向队列 / 多时点影像研究）。

| # | 用户故事 | 对应方法 |
|---|----------|----------|
| US1 | 作为**临床医生**，我想对同一批患者首末两次影像特征算 delta（绝对/相对变化）并提取变化轨迹（斜率/速度/加速度），以便快速筛选「变化最快」的候选标志物。 | ① delta-radiomics + ② 轨迹特征 |
| US2 | 作为**医学研究生**，我想用混合效应模型 / GEE 比较病例组 vs 对照组的指标随时间变化轨迹是否显著不同（含时间×分组交互），直接拿到斜率差、95% CI 和 p 值。 | ③ LMM + GEE |
| US3 | 作为**队列研究者**，我想把随时间变化的指标作为时变协变量预测生存（时变 Cox），或用某固定时点特征预测远期结局，量化「指标动态」的预后价值。 | ④ 时变 Cox + 固定时点预测 |
| US4 | 作为**进阶研究者**，我想用两阶段联合模型从纵向指标提取个体随机效应作为协变量进 Cox，或直接把多期特征序列喂给 LSTM/TCN/Transformer 预测结局。 | ④ 两阶段联合 + ⑤ 多期时序 DL |

---

## 3. 需求池

> 说明：所有「验收标准」均可直接转成 pytest 用例；阈值/统计量已具体到数值。合成数据统一用 `random_state=42`。

### 3.0 依赖边界（硬约束，架构师必须遵守）

| 依赖 | 定位 | import 方式 |
|------|------|-------------|
| `numpy` | 核心（必须） | 模块顶部 import |
| `statsmodels` | 可选重依赖（MixedLM / GEE / family） | 函数体内局部 import |
| `lifelines` 0.30.3 | 可选重依赖（CoxTimeVaryingFitter） | 函数体内局部 import |
| `torch` | 可选 extra（`deep_temporal.py`） | 函数体内局部 import，缺失时抛友好错误 |
| 禁止引入 | `pandas` 不作为 `import medlongitudinal` 的触发依赖（可与 statsmodels 一起懒加载）；不引入 R/rpy2、JMbayes2、econml | — |

---

### 3.1 P0（必须，7 项）

#### R1 — delta-radiomics 绝对/相对变化（①）
- **模块**：`delta.py` → `delta()`、`pairwise_delta()`
- **功能**：末次 vs 首次（或指定基线/终点时点）的绝对变化 `Δ = X_last − X_first` 与相对变化 `Δ% = (X_last − X_first) / X_first`；支持扩展到任意两时点成对变化。
- **方法**：文章 ①
- **验收标准**：
  1. 构造 2 患者 × 3 时点（t=[0,6,12]，X=[10,12,16] 与 [10,8,6]），`delta(kind="absolute")` 返回 `delta=[6, -4]`；`kind="relative"` 返回 `delta_pct=[0.6, -0.4]`；`kind="both"` 同时返回两列。
  2. 指定 `baseline=6` 时，用 t=6 的值作为 X_base 计算。
  3. `pairwise_delta()` 默认输出所有两两时点组合（每患者 C(3,2)=3 行），`delta` 列符号正确（后时点 − 前时点）。
  4. 分母为 0（X_first=0）时相对变化返回 `np.nan` 并 `warnings.warn`，**不抛异常中断队列**。
  5. 返回为 `pandas.DataFrame`（每患者一行，含 `subject_id` 列）。

#### R2 — 轨迹特征提取（②）
- **模块**：`trajectory.py` → `extract_trajectory_features()`
- **功能**：每患者对 `time` 提取 6 类轨迹特征：斜率（OLS 回归系数）、变化速度（首末差分/时间跨度）、加速度（二次项系数）、波动度（残差标准差 + 变异系数）、曲线下面积 AUC（trapezoid 积分）、转折点（最大一阶差分绝对值的时点）。
- **方法**：文章 ②
- **验收标准**：
  1. 线性序列 X=[1,2,3]、t=[0,1,2] → `slope=1.0`、`velocity=1.0`、`acceleration≈0`、`fluctuation≈0`、`auc=3.0`。
  2. 二次序列 X=[0,1,4]、t=[0,1,2] → `acceleration>0`（二次项系数>0），`slope` 与 `velocity` 区分开（velocity 用首末差，slope 用回归）。
  3. 含噪声时 `fluctuation = 残差标准差 > 0`，`cv = std/mean` 数值正确。
  4. `auc` 用 `numpy.trapezoid`（非均匀时间步也正确），与手工梯形公式误差 <1e-9。
  5. 单患者时点 <2 时返回 `np.nan` 并告警；特征实现**向量化**（不做逐患者 Python 循环，2000 患者 <2s）。

#### R3 — 线性混合效应模型 LMM（③）
- **模块**：`mixed_effects.py` → `linear_mixed_model()`
- **功能**：患者级随机截距 + 随机斜率，固定效应含 `time`、`group`、`time×group` 交互项；输出组间轨迹斜率差异。
- **方法**：文章 ③（参考案例：病例组 1.13/年 vs 对照组 0.09/年，斜率差 1.04，p<0.001）
- **验收标准**：
  1. **参考案例复现**：合成数据病例组斜率 1.13/年、对照组 0.09/年（含随机截距/斜率 + 噪声，`random_state=42`，每患者 ≥4 时点、≥50 患者），返回 `effect`（time×group 交互系数）∈ [0.94, 1.14]，`p_value < 0.001`，方向为正。
  2. 返回 dict 含统一键：`effect`、`se`、`ci_low`、`ci_high`、`p_value`（对应交互项），另附 `fixed_effects`（DataFrame，含全部固定效应系数/SE/z/p/CI）、`random_effects`（随机截距方差、随机斜率方差、残差方差、截距-斜率协方差）、`ic`（`aic`/`bic`/`loglik`）。
  3. 无分组（`group=None`）时 `effect` = `time` 的固定效应斜率，键与含义不变。
  4. 收敛失败时降级重试（增大 `maxiter`）或返回明确错误信息（含原 statsmodels 报错摘要），不静默返回空。

#### R4 — 广义估计方程 GEE（③）
- **模块**：`gee.py` → `gee()`
- **功能**：处理组间重复测量相关，比较总体均值变化；工作相关结构可选 exchangeable / independence / ar1。
- **方法**：文章 ③
- **验收标准**：
  1. 同 R3 合成数据，`gee(group="group", corr_struct="exchangeable")` 返回 `effect`（time×group 交互）∈ [0.94, 1.14]，`p_value < 0.001`。
  2. 与 R3 的 LMM 在同一数据上 `effect` 方向一致、数值接近（|差值| < 0.2），体现「两种方法交叉验证」。
  3. 返回统一键 `effect/se/ci_low/ci_high/p_value` + `params`（DataFrame）+ `corr_struct` 元信息。
  4. 依赖缺失（无 statsmodels）时抛友好错误，提示安装方式。

#### R5 — 时变生存模型 Cox（④）
- **模块**：`survival.py` → `time_varying_cox()`
- **功能**：时变协变量 Cox（`lifelines.CoxTimeVaryingFitter`，计数过程 start/stop 格式）。
- **方法**：文章 ④
- **验收标准**：
  1. 合成数据：时变协变量每单位上升使风险增倍（log HR = ln2），返回 `effect`（系数，log HR）∈ [ln2−0.15, ln2+0.15]，且 `hazard_ratio`（=exp(effect)）∈ [1.8, 2.2]。
  2. 返回统一键 `effect/se/ci_low/ci_high/p_value`（系数尺度），另附 `hazard_ratio`、`hr_ci_low`、`hr_ci_high`（exp 变换后的 HR 及 CI）。
  3. 正确解析计数过程格式：`subject_id` + `start` + `stop` + `event` + 时变协变量列。
  4. 依赖缺失（无 lifelines）时抛友好错误。

#### R6 — 固定时点预测（④）
- **模块**：`survival.py` → `fixed_timepoint_predict()`
- **功能**：用某固定时点特征预测远期结局（二分类 logistic / 生存 Cox），输出训练模型 + 性能指标。
- **方法**：文章 ④
- **验收标准**：
  1. 用 t=T0 时点特征预测远期二分类结局，`model_type="logistic"` 返回 `auc`、`accuracy`、`coefficients`（DataFrame）；合成数据（特征与结局强关联）训练集 `auc ≥ 0.8`。
  2. 支持 `train_test_split` 且 `random_state=42` 固定切分，两次运行 `auc` 一致。
  3. 返回统一键 + `performance`（dict：auc/acc/sensitivity/specificity）+ `model`（可再用于 `predict()`）。
  4. 缺失某患者该时点时该患者被剔除并告警计数。

#### R7 — 两阶段联合模型（④）
- **模块**：`joint_model.py` → `two_stage_joint_model()`
- **功能**：两阶段法——阶段 1 对纵向指标拟合 LMM 提取个体随机截距/随机斜率（BLUP）；阶段 2 将随机效应作为协变量（+基线协变量）拟合 Cox PH。
- **方法**：文章 ④
- **验收标准**：
  1. 合成数据（纵向斜率越大者生存越差），阶段 2 中随机斜率的 Cox 系数 `effect > 0`（斜率越大风险越高，HR>1），`p_value < 0.05`。
  2. 返回统一键 + `stage1`（LMM 结果 dict）+ `stage2`（Cox 结果 dict）+ `random_effects`（DataFrame，每患者 BLUP 的截距/斜率）。
  3. `hazard_ratio`/`hr_ci_low`/`hr_ci_high` 同步给出。
  4. 阶段 1 的 BLUP 与阶段 2 系数可复现（`random_state=42` 固定）。

---

### 3.2 P1（应该，3 项）

#### R8 — 非线性混合效应（③）
- **模块**：`mixed_effects.py` → `nonlinear_mixed_model()`
- **功能**：时间多项式（time²、time³）或样条基（自然三次样条，`numpy` 手工构造，不引入 R）的混合效应，捕捉非线性轨迹。
- **方法**：文章 ③（非线性扩展）
- **验收标准**：
  1. 二次轨迹合成数据，`poly_degree=2` 时 `time²` 项系数显著（p<0.05）且方向正确。
  2. 返回 `fixed_effects` 含各阶项系数 + 统一 `effect`（主非线性项）。
  3. 样条基（`spline_knots`）下拟合的预测值与真实曲线 MSE < 0.05。

#### R9 — 多期影像深度学习 RNN/TCN/Transformer（⑤，可选 torch）
- **模块**：`deep_temporal.py` → `build_temporal_model()` / `train_temporal_model()` / `predict_temporal()`
- **功能**：LSTM/GRU/TCN/Transformer 直接学习多期特征/影像序列；torch 懒加载，本机只写代码 + CPU 冒烟，实际训练在 2 号机 GPU。
- **方法**：文章 ⑤
- **验收标准**：
  1. `build_temporal_model(arch="lstm", input_dim=10)` 返回 `nn.Module`；随机输入 `(B=4, T=8, 10)` 前向 + 反向传播不报错（CPU 冒烟）。
  2. `arch` 支持 `lstm`/`gru`/`tcn`/`transformer` 四种，均通过前向 shape 检查（输出 `(B, num_classes)` 或 `(B,1)`）。
  3. **未安装 torch 时** `import medlongitudinal` 不报错；调用 `build_temporal_model` 抛友好错误「需安装 medlongitudinal[torch] 或 meddl-cpu 环境」。
  4. `task` 支持 `regression`/`classification`/`survival`（survival 输出 log-partial-likelihood 损失）。

#### R10 — 轨迹可视化辅助数据
- **模块**：`visualization.py` → `plot_trajectories()` / `plot_mean_trend()` / `plot_delta_distribution()`
- **功能**：个体轨迹图、分组均值趋势（±CI）、delta 分布图，返回 matplotlib Axes，供 demo/报告使用。
- **方法**：辅助（不新增统计）
- **验收标准**：
  1. 三函数均返回 `matplotlib.axes.Axes`，不 `plt.show()`（可嵌入 notebook）。
  2. `plot_mean_trend(group=..., ci=True)` 正确绘制两组均值线 + 置信带。
  3. matplotlib 作为局部 import，缺失时仅本模块报错、不影响核心统计模块。

---

### 3.3 P2（可选，2 项）

#### R11 — 真实 joint model（共享参数法，JMbayes2 等价）
- **模块**：`joint_model.py` → `joint_model_shared()`
- **功能**：随机效应共享参数法（非两阶段近似），纵向子模型与生存子模型共享随机效应，估计关联参数 α。
- **方法**：文章 ④（真实联合）
- **验收标准**（本期仅预留接口/文档，不强制数值）：函数签名确定；合成数据返回关联参数 `alpha` + 统一键；docstring 标注「Python 近似实现，与 R JMbayes2 不逐位对齐」。

#### R12 — 多任务头联合建模（分类 + 生存 + 轨迹）
- **模块**：`deep_temporal.py` → `build_multitask_model()`（或 `multi_task.py`）
- **功能**：共享时序编码器 + 三个头（分类 + 生存 + 轨迹回归），一次训练多目标（对齐资产库 §141）。
- **方法**：资产库 §141
- **验收标准**（预留）：返回多任务 `nn.Module`；损失为三任务加权和；前向/反向冒烟通过；torch 缺失时友好报错。

---

## 4. API 设计概要

### 4.0 统一返回 dict 规范（与 medcausal 一致）

所有推断类函数返回 dict，**主效应统一键**：

| 键 | 类型 | 含义 |
|----|------|------|
| `effect` | float | 主效应点估计（系数尺度：LMM/GEE 为斜率/斜率差；Cox 为 log HR） |
| `se` | float | 效应标准误（与 effect 同尺度） |
| `ci_low` / `ci_high` | float | 95% CI 下/上界（与 effect 同尺度） |
| `p_value` | float | Wald 检验双侧 p 值 |

派生/明细键：`hazard_ratio` + `hr_ci_low`/`hr_ci_high`（Cox 专属，exp 变换）；`fixed_effects`/`params`/`coefficients`（DataFrame 明细）；`random_effects`（方差分量或 BLUP）；`ic`（aic/bic/loglik）；`model`（底层拟合对象）；`performance`（预测性能）。列名一律 snake_case。建议复用 medcausal 的 `_UnpackableDict`（属性访问式 dict）以提升体验。

### 4.1 `delta.py`

```python
def delta(data, subject_id="subject_id", time="time", value="value",
          kind="absolute", baseline="first", end="last") -> pd.DataFrame
# 返回列: subject_id, [x_base, x_end,] delta, [delta_pct]

def pairwise_delta(data, subject_id="subject_id", time="time", value="value",
                   pairs=None) -> pd.DataFrame
# 返回列: subject_id, time_a, time_b, delta, [delta_pct]
```

### 4.2 `trajectory.py`

```python
def extract_trajectory_features(data, subject_id="subject_id", time="time",
                                value="value",
                                features=None, min_points=2) -> pd.DataFrame
# features=None 时全部: slope, intercept, velocity, acceleration,
#                     fluctuation, cv, auc, change_point
```

### 4.3 `mixed_effects.py`

```python
def linear_mixed_model(data, subject_id="subject_id", time="time", value="value",
                       group=None, covariates=None,
                       random_intercept=True, random_slope=True) -> dict

def nonlinear_mixed_model(data, subject_id="subject_id", time="time", value="value",
                          group=None, poly_degree=None, spline_knots=None, **kw) -> dict
```

### 4.4 `gee.py`

```python
def gee(data, subject_id="subject_id", time="time", value="value",
        group=None, covariates=None, family="gaussian",
        corr_struct="exchangeable") -> dict
```

### 4.5 `survival.py`

```python
def time_varying_cox(data, subject_id="subject_id", start="start", stop="stop",
                     event="event", covariates=None) -> dict

def fixed_timepoint_predict(data, timepoint, subject_id="subject_id",
                            feature_columns=None, outcome="event",
                            model_type="logistic", random_state=42) -> dict
```

### 4.6 `joint_model.py`

```python
def two_stage_joint_model(data, subject_id="subject_id", time="time", value="value",
                          duration="duration", event="event",
                          random_intercept=True, random_slope=True,
                          covariates=None, time_covariates=None) -> dict

def joint_model_shared(data, ...) -> dict   # P2，预留
```

### 4.7 `deep_temporal.py`（torch 可选）

```python
def build_temporal_model(arch="lstm", input_dim=None, hidden_dim=64, num_layers=1,
                         num_classes=1, task="regression", **kw) -> "nn.Module"
def train_temporal_model(model, train_loader, val_loader=None, epochs=10, ...) -> dict
def predict_temporal(model, X_seq) -> np.ndarray   # X_seq: (B, T, input_dim)
```

### 4.8 `visualization.py`

```python
def plot_trajectories(data, subject_id="subject_id", time="time", value="value",
                      group=None, ax=None, **kw) -> "Axes"
def plot_mean_trend(data, group, time="time", value="value", ci=True, ax=None) -> "Axes"
def plot_delta_distribution(data, ax=None, **kw) -> "Axes"
```

### 4.9 `_utils.py`（共享私有工具）

```python
def validate_long(data, subject_id, time, value) -> pd.DataFrame   # 校验/排序/去重
def long_to_wide(data, subject_id, time, value, feature=None) -> pd.DataFrame
def wide_to_long(data, ...) -> pd.DataFrame
def _result(effect, se, ci_low, ci_high, p_value, **extra) -> dict  # 统一组装
def _lazy(mod, pkg, extra=None) -> None          # 依赖懒加载 + 友好报错
class _UnpackableDict(dict): ...                  # 复用 medcausal 风格
```

---

## 5. 非功能需求

1. **零重依赖边界**：`import medlongitudinal` 不触发 `statsmodels`/`lifelines`/`torch`/`matplotlib`（CI 有冒烟断言）；`numpy` 为唯一核心依赖。
2. **可复现**：所有含随机性入口（拟合/切分/合成数据）暴露 `random_state=42`；`demo.py` 两次运行逐位一致。
3. **数值稳定**：delta 相对变化分母为 0 → NaN + 告警不中断；LMM/GEE 收敛失败 → 降级重试/明确报错；AUC 用 `numpy.trapezoid` 处理非均匀时间步。
4. **dict 键命名与 medcausal 一致**：`effect/se/ci_low/ci_high/p_value` 主键；DataFrame 列 snake_case；docstring 明确列出返回键。
5. **纵向数据输入格式（患者 ID × 时点）**：**长格式为默认主格式**——列 `subject_id`（患者 ID）、`time`（数值，统一单位）、`value`（指标值），可选 `feature`（多指标）、`group`、`duration`/`event`；**宽格式可选**——每患者一行，列为 `t_{time}` 或 MultiIndex `(feature, time)`，提供 `long_to_wide`/`wide_to_long` 互转。
6. **性能**：轨迹特征向量化（2000 患者 <2s）；单包 demo <3 分钟。
7. **工程规范**：hatchling 构建 + ruff line-length=100；每包自带 README + 可运行 demo + pyproject.toml；每个公开函数 docstring 标注「对应文章方法①~⑤」。
8. **协同边界（避免重复造轮子）**：
   - 与 `medradiomics`：本包**不做**影像特征提取，输入是多时点特征矩阵。
   - 与 `medstat`：本包补纵向统计空白（MixedLM/GEE），不重复横断面检验。
   - 与 `medcausal`：本包回答「指标如何随时间演变及预测结局」，medcausal 回答「暴露的因果效应」（MSM/IPTW），互补不重叠。
   - 与 `meddl`：`deep_temporal.py` 只做时序架构（RNN/TCN/Transformer 处理多期特征序列），不重复 backbone。
   - 资产库 §422（VAR/CLPN）本期**不纳入**，属未来方向，PRD 明确不扩 scope。

---

## 6. 待确认问题（请主理人拍板）

| # | 问题 | 我的假设（若未回复即按此执行） |
|---|------|-------------------------------|
| Q1 | 生存类 `effect` 取**系数尺度（log HR）**，另附 `hazard_ratio`；这与 medcausal 的 `effect`=自然尺度点估计语义略有差异。 | 按「effect=系数尺度 + 附 HR」执行（保证 se/CI/p 与 effect 同尺度、可 Wald 检验）。 |
| Q2 | P2「真实 joint model」是纯 Python 共享参数法**近似**，还是接 R/JMbayes2？ | 本期做纯 Python 近似（预留接口），**不引入 R 依赖**；docstring 标注与 JMbayes2 不对齐。 |
| Q3 | 宽格式多指标（多 feature × 多 time）列命名用 `{feature}__t{time}` 还是 MultiIndex `(feature, time)`？ | 长格式用 `feature` 列（可选）；宽格式用 MultiIndex `(feature, time)`，两种命名兼容读取。 |
| Q4 | 轨迹「加速度」统一定义：二阶差分均值 vs 二次回归二阶项系数？ | 用**二次回归二阶项系数**（更稳健），`change_point` 用一阶差分绝对值峰值时点。 |

> 以上 4 项均已给出默认假设，若主理人无异议即可直接进入架构设计，不必等待回复。
