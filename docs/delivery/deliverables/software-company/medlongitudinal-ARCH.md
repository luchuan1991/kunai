# medlongitudinal 纵向时序医学分析包 — 系统架构设计与任务分解

> 项目：kunai 医学 AI 平台 · `packages/medlongitudinal/`（**新建独立包**）
> 版本目标：`0.1.0`
> 文档语言：中文
> 编写：架构师（高见远）
> 依据：`medlongitudinal-PRD.md`（12 项需求 R1~R12，P0×7/P1×3/P2×2）；《Radiology 2026 纵向乳腺癌 AI 风险分数研究》
> 一致性样板：`medcausal-ARCH.md` + `medcausal/_utils.py`（`_UnpackableDict` 设计）+ `medcausal/pyproject.toml`
> 交付形态：本文件是唯一架构交付物，mermaid 图（类图/时序图/任务依赖图）内嵌于正文

---

## 1. 实现方案与框架选型

### 1.1 核心挑战与总体策略

| 挑战 | 应对 |
|------|------|
| **零重依赖边界（硬约束）**：`import medlongitudinal` 在只装 numpy 的环境下不得触发 `statsmodels`/`lifelines`/`torch`/`matplotlib`/`pandas` 任何 import | 所有业务模块**顶层只 import numpy + `medlongitudinal._utils`**；重依赖一律函数体内 `_lazy()` 局部 import；`pyproject.toml` 核心依赖仅 `numpy>=1.24`，其余进 extras |
| **轨迹特征向量化（性能硬指标）**：2000 患者 <2s，禁止逐患者 Python 循环 | 全部下沉 `_utils.py`，用 `np.bincount`（分组求和）+ 批量 3×3 正规方程求解 + `np.maximum.reduceat`（分组 argmax）单一向量化实现（详见 §3.6） |
| **两阶段联合模型 BLUP 衔接** | `mixed_effects.py` 提供私有 `_fit_lmm`（局部 import `statsmodels MixedLM`），返回 `fit.random_effects`（BLUP）供 `joint_model.py` 阶段 2 复用；阶段 2 局部 import `lifelines.CoxPHFitter` |
| **自然三次样条基（不引 R）** | `_utils._ns_basis` 手工实现截断幂基（Hastie 构造），纯 numpy（详见 §3.1） |
| **生存类效应尺度统一** | `effect` 一律取**系数尺度**（LMM/GEE=斜率差；Cox=log HR），`se/ci/p` 同尺度可 Wald 检验；Cox 另附 `hazard_ratio/hr_ci_low/hr_ci_high`（exp 变换） |
| **固定时点预测不引入 sklearn** | logistic 用 `statsmodels.api.Logit`（局部 import），AUC 用 `_utils._auc_roc`（numpy 秩和 Mann-Whitney 手写）；cox 用 `lifelines.CoxPHFitter` |
| **torch 懒加载** | `deep_temporal.py` 顶层零 torch import，`_get_torch()` 在调用时局部 import，缺失抛友好错误「需安装 medlongitudinal[torch]」 |

### 1.2 每个统计方法的底层库选型（手写 vs 调库）

| 方法 | 手写 | 调库（函数体内局部 import） |
|------|------|------|
| delta 绝对/相对变化（R1） | 首末/指定时点取值、成对差分、分母零 → NaN+告警 | pandas（返回 DataFrame） |
| 轨迹特征（R2） | 斜率/截距/速度/加速度/波动度/cv/AUC/转折点**全部 numpy 向量化**（§3.6） | pandas（返回 DataFrame） |
| LMM（R3） | design matrix 手工构造（`exog=[1,time,group,time×group,cov…]`、`exog_re=[1,time]`）；收敛失败降级重试 | `statsmodels.regression.mixed_linear_model.MixedLM` |
| GEE（R4） | design matrix 同上 | `statsmodels.genmod.generalized_estimating_equations.GEE`（`family=Gaussian`，`cov_struct=Exchangeable/Independence/Autoregressive`） |
| 时变 Cox（R5） | 计数过程 start/stop 解析 | `lifelines.CoxTimeVaryingFitter`（0.30.3） |
| 固定时点预测（R6） | 时点抽取、缺时点剔除计数、AUC/acc/sens/spec 手写 | `statsmodels.api.Logit`（logistic）或 `lifelines.CoxPHFitter`（cox） |
| 两阶段联合（R7） | 阶段 1 BLUP 提取 + 阶段 2 Cox 衔接编排 | MixedLM（阶段1）+ CoxPHFitter（阶段2） |
| 非线性混合（R8） | 多项式基（time²/time³）+ `_ns_basis` 样条基（numpy 手写） | MixedLM |
| 多期时序 DL（R9）+ 多任务（R12） | LSTM/GRU/TCN/Transformer 四架构；TCN 手写因果膨胀卷积；Transformer 用 `torch.nn.TransformerEncoder`；Cox 损失手写 | torch（可选 extra，懒加载） |
| 轨迹可视化（R10） | 绘图编排 | matplotlib（局部 import，返回 Axes） |

#### 1.2.1 LMM 用 statsmodels MixedLM 的细节（含 BLUP 提取）

- **拟合方式**：手工 design matrix，不走 `from_formula`（避免 formula/patsy 依赖、避免列名转义问题）：
  ```python
  from statsmodels.regression.mixed_linear_model import MixedLM
  X = np.column_stack([1, time, group, time*group, *cov])      # 固定效应 exog
  Z = np.column_stack([1, time]) if random_slope else np.ones((n,1))  # 随机效应 exog_re
  model = MixedLM(endog=value, exog=X, groups=sid, exog_re=Z)
  fit = model.fit()                                             # 默认 REML
  ```
- **固定效应提取**：`fit.params / fit.bse / fit.tvalues / fit.pvalues`；95%CI 用 `_ci_bounds(effect, se)`。`effect` = `time×group` 交互系数（`group=None` 时为 `time` 系数，下标定位见 §3.2 设计矩阵列序约定）。
- **随机效应方差分量**：`fit.cov_re`（2×2：`[[σ²_intercept, cov],[cov, σ²_slope]]`）、残差方差 `fit.scale`；组装进 `random_effects` 明细 dict（与 BLUP 区分：方差分量 vs 个体 BLUP）。
- **BLUP 提取（供两阶段联合模型复用）**：`fit.random_effects` 是 `dict[str_group → ndarray[1×q]]`（q=随机效应列数，截距+斜率时 q=2）；`_fit_lmm` 把它规范化为 `DataFrame(subject_id, b0, b1)` 返回。
- **收敛降级**：`fit.converged is False` 时重试 `model.fit(method="lbfgs", maxiter=1000)`；仍失败则抛 `RuntimeError`（附 `fit.summary()` 摘要截断 + statsmodels 原始报错），**绝不静默返回空**。

#### 1.2.2 GEE 用 statsmodels.GEE 的细节

```python
from statsmodels.genmod.generalized_estimating_equations import GEE
from statsmodels.genmod.families import Gaussian
from statsmodels.genmod.cov_struct import Exchangeable, Independence, Autoregressive
cov_struct = {"exchangeable": Exchangeable(), "independence": Independence(), "ar1": Autoregressive()}[corr_struct]
model = GEE(endog=value, exog=X, groups=sid, family=Gaussian(), cov_struct=cov_struct)
fit = model.fit()                      # 默认 robust（sandwich）SE
```
- `effect/se/ci/p` 取交互项；`params` DataFrame 全系数；`corr_struct` 元信息回填。
- GEE 默认 `cov_type="robust"`（对相关结构误指定稳健），与 LMM 结果交叉验证（|差值|<0.2）。

#### 1.2.3 时变 Cox 用 lifelines.CoxTimeVaryingFitter 的细节

```python
from lifelines import CoxTimeVaryingFitter
ctv = CoxTimeVaryingFitter()
ctv.fit(df, id_col="subject_id", event_col="event", start_col="start", stop_col="stop")
# 提取：ctv.summary（含 coef/se(exp(coef))/z/p/coef lower/upper 95%）
```
- **计数过程格式**：长格式每条记录 = 一个 `[start, stop)` 区间；同一患者区间首尾相接；`event` 仅在最后区间可为 1。
- **系数尺度还原**：`summary["coef"]` 已是 log HR；`effect=coef[covariates[0]]`；`se` 取 `summary["se(coef)"]`（lifelines 该列为系数尺度标准误）；`hazard_ratio=exp(coef)`、`hr_ci_low/high=exp(coef lower/upper 95%)`。**注意**：lifelines 的 `summary` 里 `coef lower/upper 95%` 已是系数尺度，exp 后即 HR 的 CI，不要二次变换。
- `covariates` 为列表时，`effect` 取**第一个协变量**（主时变协变量），其余进 `params` DataFrame。

#### 1.2.4 轨迹特征向量化方案（2000 患者 <2s，逐患者循环）

核心思路（完整算法见 §3.6）：`pd.factorize(subject_id)` 得整数编码 `sid∈[0,K)` → `sizes=np.bincount(sid)`、`offsets=cumsum`；所有 per-subject 统计量用 `np.bincount(sid, weights=...)` 分组求和、批量 `np.linalg.solve`（K×3×3）求二次系数、`np.maximum.reduceat` 分组 argmax 求转折点，**全程无逐患者 Python 循环**。

#### 1.2.5 自然三次样条基手写（numpy，不引 R）

`_ns_basis(x, knots)` 用截断幂基（Hastie et al. `ns` 构造）：K 个内结点 → K 个基函数（`N1=1, N2=x, N_{k+2}=d_k(x)-d_{K-1}(x)`），数据落在 `[knots[0], knots[-1]]` 之外线性外推，与 R `splines::ns` 同构（差常数归一化）。供 R8 非线性混合效应复用。

#### 1.2.6 两阶段联合模型的 BLUP 提取 + Cox 衔接

```python
# 阶段 1
stage1_fit = _fit_lmm(...)                       # mixed_effects.py 私有；返回 MixedLMResults + BLUP DataFrame
blup = stage1_fit["random_effects"]              # DataFrame(subject_id, b0, b1)
# 阶段 2
baseline = blup.merge(covariates, on="subject_id")   # 合并基线协变量 + duration/event
from lifelines import CoxPHFitter
cph = CoxPHFitter().fit(baseline_df, duration_col="duration", event_col="event")
# effect = cph.params_["b1"]（随机斜率的 log HR）；se 取 cph.summary 对应行；hazard_ratio=exp(effect)
```
**关键衔接**：BLUP 来自阶段 1 的 `fit.random_effects`（每患者 [截距效应, 斜率效应]），斜率效应即 `b1`；阶段 2 把 `b1`（+ 可选 `b0`、基线协变量）作为 Cox 协变量。docstring 明示：两阶段法忽略 BLUP 估计误差（naive 两阶段），与共享参数联合模型有系统偏差，仅供探索性预后分析。

### 1.3 架构模式

纯函数式 + 命名空间模块（非 OO）：每个方法模块是一组公开函数；共享工具统一下沉 `_utils.py`；模块间只做 `from medlongitudinal._utils import ...` 单向依赖（无环）。所有推断类函数统一返回 `dict`（`_result` 组装）；`_UnpackableDict` 仅作为 API 风格一致性组件提供（本包无旧 tuple 兼容包袱，暂不在返回路径强制使用）。`deep_temporal.py` 例外：DL 架构用 `nn.Module` 类（`LSTMModel/GRUModel/TCNModel/TransformerModel`）。

---

## 2. 文件列表及相对路径

> 路径相对 `packages/medlongitudinal/`。全部 **新建**。

### 2.1 源文件

| 相对路径 | 职责（一句话） | 需求 |
|----------|---------------|------|
| `medlongitudinal/__init__.py` | 统一导出全部公开 API；顶层仅 numpy/_utils，**不 import 重依赖** | 非功能 |
| `medlongitudinal/_utils.py` | 共享私有工具：校验/长宽转换/轨迹向量化/样条基/数值稳定/懒加载/`_result`/`_UnpackableDict` | 全包共用 |
| `medlongitudinal/delta.py` | delta-radiomics 绝对/相对变化 + 成对变化 | R1 |
| `medlongitudinal/trajectory.py` | 轨迹 6 类特征提取（向量化） | R2 |
| `medlongitudinal/mixed_effects.py` | LMM + 非线性混合效应 + 私有 `_fit_lmm`（BLUP 提取） | R3、R8 |
| `medlongitudinal/gee.py` | 广义估计方程 GEE | R4 |
| `medlongitudinal/survival.py` | 时变 Cox + 固定时点预测 | R5、R6 |
| `medlongitudinal/joint_model.py` | 两阶段联合模型 + 共享参数联合（P2 近似） | R7、R11 |
| `medlongitudinal/deep_temporal.py` | 多期时序 DL（LSTM/GRU/TCN/Transformer）+ 多任务头 | R9、R12 |
| `medlongitudinal/visualization.py` | 轨迹/均值趋势/delta 分布可视化（返回 Axes） | R10 |
| `medlongitudinal/demo.py` | 端到端演示（合成纵向队列 + 5 方法 + 可视化，确定性） | 非功能 |

### 2.2 元文件与测试

| 相对路径 | 职责 | 需求 |
|----------|------|------|
| `pyproject.toml` | hatchling 配置；核心依赖仅 numpy，extras：pandas/statsmodels/lifelines/torch/viz/full/dev；ruff line-length=100 | 非功能 |
| `README.md` | 快速开始、模块表、依赖边界说明、最小示例 | 非功能 |
| `tests/_simdata.py` | 已知真值仿真 DGP 生成器（delta/trajectory/LMM/GEE/TVC/fixed_tp/joint/nonlinear/seq） | 测试共用 |
| `tests/conftest.py` | pytest fixture（固定 seed=42、共享 DGP） | 测试共用 |
| `tests/test_utils.py` | `_utils` 各函数单测 + 轨迹向量化数值正确性 + 2000 患者性能断言 | — |
| `tests/test_delta_trajectory.py` | R1、R2 单测 | R1、R2 |
| `tests/test_mixed_effects_gee.py` | R3、R4、R8 单测 + 参考案例斜率差≈1.04 复现 | R3、R4、R8 |
| `tests/test_survival_joint.py` | R5、R6、R7、R11 单测 | R5、R6、R7、R11 |
| `tests/test_deep_visualization.py` | R9、R10、R12 单测（CPU 冒烟） | R9、R10、R12 |
| `tests/test_smoke.py` | `import medlongitudinal` 不触发重依赖（`sys.modules` 断言）+ demo 两次运行逐位一致 | 非功能 |

---

## 3. 共享知识（跨文件约定，CRITICAL）

> 工程师批量写代码必须统一遵守。以下每一项都有「单一事实来源」= `_utils.py`。

### 3.1 `_utils.py` 完整函数清单与签名（单一事实来源）

顶层 import 仅 `numpy`、`math`、`importlib`、`warnings`、`typing`（**不 import pandas/scipy/statsmodels/lifelines/torch/matplotlib**）。

```python
# ============ 类型与校验 ============
def _as_float_array(x, name: str = "输入") -> np.ndarray:
    """np.asarray(x, dtype=float)，空/NaN/非数值抛 ValueError（中文含 name）。返回至少 1 维。"""

def _check_lengths_equal(arrays: Dict[str, np.ndarray]) -> None:
    """dict[str, ndarray]；第一维长度两两一致，不一致抛 ValueError（中文列出名字与长度）。"""

def _check_binary(x, name: str = "分组") -> np.ndarray:
    """取值必须 ∈ {0,1}，否则 ValueError（中文）。返回 float 数组 (n,)。"""

def _as_codes(x) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """pd.factorize 语义：返回 (codes, sizes, offsets)。codes∈[0,K) 按首次出现序；sizes=np.bincount；offsets=cumsum 起始。
    供所有分组向量化入口复用（内部局部 import pandas 或手写 np.unique+searchsorted 兜底）。"""

# ============ 长/宽格式（pandas 局部 import） ============
def validate_long(data, subject_id: str = "subject_id", time: str = "time",
                  value: str = "value") -> "pd.DataFrame":
    """校验长格式：必须含 subject_id/time/value 三列；time/value 数值化；按 (subject_id,time) 排序；
    同一 (subject_id,time) 重复取均值并 warnings.warn；丢弃 value 为 NaN 的行并告警计数；返回排序去重后的 DataFrame。"""

def long_to_wide(data, subject_id: str = "subject_id", time: str = "time",
                 value: str = "value", feature: Optional[str] = None) -> "pd.DataFrame":
    """长→宽：每患者一行，列为 t_{time}（无 feature）或 MultiIndex (feature, time)（有 feature）。
    时点缺失置 NaN；返回 DataFrame，index=subject_id。"""

def wide_to_long(data, subject_id: str = "subject_id",
                 feature: Optional[str] = None) -> "pd.DataFrame":
    """宽→长：接受列名 t_{time} 或 MultiIndex (feature,time) 两种命名；返回长格式
    DataFrame(subject_id, time, value[, feature])。"""

# ============ 数值稳定性与显著性（纯 numpy/math，零 scipy） ============
def _safe_divide(num, den, fill: float = 0.0, eps: float = 1e-8) -> np.ndarray:
    """|den|<eps 处置为 fill，否则逐元素相除，防除零。"""

def _z_to_p(z) -> float:
    """双侧 p = erfc(|z|/√2)，下界 1e-300 防下溢为 0。（math.erfc，不依赖 scipy）"""

def _ci_bounds(effect, se, alpha: float = 0.05) -> Tuple[float, float]:
    """effect ± z_{1-α/2}·se；z = √2·erfcinv(α)（math.erfcinv，α=0.05 时 =1.959963984540054）。"""

def _auc_roc(y_true, y_score) -> float:
    """ROC AUC，numpy 秩和 Mann-Whitney 公式（y_true∈{0,1}）；空类或全同分返回 0.5。"""

def _confusion(y_true, y_pred) -> Dict[str, float]:
    """返回 {accuracy, sensitivity, specificity}；无正/负类时对应项 NaN。"""

def _trapz(y, x=None) -> float:
    """梯形积分兼容封装：优先 np.trapezoid，numpy<2 回退 np.trapz（getattr 探测）。供 AUC 与测试交叉校验。"""

# ============ 轨迹向量化核心（供 trajectory.py 调用） ============
def _group_ols_linear(t, y, sid, sizes) -> Tuple[np.ndarray, np.ndarray]:
    """分组 OLS 线性拟合：slope = Σ(t-t̄)(y-ȳ)/Σ(t-t̄)²，intercept = ȳ - slope·t̄。
    向量化：mean_t/bincount、mean_y/bincount、Sxx/Sxy=bincount；Sxx<1e-12 → slope=NaN。
    返回 (slope(K,), intercept(K,))。"""

def _group_velocity(t, y, sizes, offsets) -> np.ndarray:
    """velocity = (y_last − y_first)/(t_last − t_first)；时间跨度≈0 → NaN。返回 (K,)。"""

def _group_quadratic(t, y, sid, sizes) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """分组二次回归 y=b0+b1·t+b2·t²：批量正规方程。
    S0..S4=bincount(t^k)、Sy/Sty/St2y=bincount(t^k·y)；A(K,3,3)、b(K,3)；
    coef=np.linalg.solve(A,b)（批量）；n<3 或 A 奇异 → 对应行 NaN。
    返回 (b0, b1, b2)，acceleration = b2（PRD 定义的「二阶项系数」，非 2·b2）。"""

def _group_residual_std(t, y, sid, sizes, slope, intercept) -> np.ndarray:
    """线性拟合残差标准差：resid=y−(intercept+slope·t)；SSE=bincount(resid²)；
    fluctuation=sqrt(SSE/max(n−2,1))；n<3 → NaN。返回 (K,)。"""

def _group_cv(y, sid, sizes) -> np.ndarray:
    """变异系数 cv = std(y, ddof=0)/mean(y)；mean≈0 → NaN。返回 (K,)。"""

def _group_auc(t, y, sid, sizes) -> np.ndarray:
    """分段梯形积分：inc=0.5·diff(t)·(y[1:]+y[:-1])；跨患者边界(boundary=sid[:-1]!=sid[1:])置 0；
    auc=np.bincount(sid[:-1], weights=inc, minlength=K)。数学等价 np.trapezoid。返回 (K,)。"""

def _group_change_point(t, y, sid, sizes, offsets) -> np.ndarray:
    """转折点=一阶差分绝对值峰值「到达时点」：dy=diff(y)；跨边界置 -inf；
    分组 argmax 向量化：seg_max=maximum.reduceat(|dy|, offsets) → is_max 掩码 →
    rank（非 max 置 INT_MAX）→ minimum.reduceat 取每组首个 max 索引 j → change_point=t[j+1]；
    n<2 或 |dy| 全 0 → NaN。返回 (K,)。"""

def _group_stats(t, y, sid, sizes, offsets) -> Dict[str, np.ndarray]:
    """聚合入口：调用上述全部，返回 {slope, intercept, velocity, acceleration,
    fluctuation, cv, auc, change_point}，各 (K,) 数组。"""

# ============ 样条基（R8 用，numpy 手写） ============
def _ns_basis(x, knots) -> np.ndarray:
    """自然三次样条基（Hastie 截断幂构造）。knots=内结点升序，K=len(knots)：
    B[:,0]=1；B[:,1]=x；d_k(x)=((x−knots[k])₊³−(x−knots[K−1])₊³)/(knots[K−1]−knots[k])；
    B[:,k+2]=d_k(x)−d_{K−2}(x)，k=0..K−3。返回 (n, K)，[knots[0],knots[K−1]] 外线性外推。"""

def _poly_basis(x, degree: int) -> np.ndarray:
    """多项式基 [1, x, x², ..., x^degree]，返回 (n, degree+1)。（R8 poly_degree 用）"""

# ============ 依赖懒加载 ============
def _lazy(mod: str, pkg: str, extra: Optional[str] = None):
    """importlib.import_module(mod)；失败抛 ImportError 友好提示（中文，附 pip install 命令）。
    pkg=展示名，extra=optional-dependencies 组名（如 "torch"→medlongitudinal[torch]）。"""

def _get_pandas():
    """薄封装 _lazy("pandas", "pandas")，返回 pandas 模块。所有 DataFrame 构造统一经此。"""

# ============ 结果组装与兼容 ============
def _result(effect, se, ci_low, ci_high, p_value, **extra) -> dict:
    """统一组装 {effect, se, ci_low, ci_high, p_value} + extra；数值一律 float(...) 包裹（JSON 可序列化）。"""

class _UnpackableDict(dict):
    """dict 子类：__iter__ 按 unpack_order 产出值，支持 tuple 解包（与 medcausal 同设计）。
    unpack_order 为键名列表，缺省为插入顺序；__getitem__/items()/len() 仍是普通 dict 语义。"""
    def __init__(self, *args, unpack_order: Optional[Iterable[str]] = None, **kwargs): ...
    def __iter__(self): ...
```

### 3.2 统一 dict 键规范

| 场景 | 键（严格按此，勿自造别名） |
|------|---------------------------|
| 主效应（所有推断函数） | `effect / se / ci_low / ci_high / p_value`（**系数尺度**：LMM/GEE=斜率/斜率差，Cox=log HR） |
| 生存类（Cox）追加 | `hazard_ratio / hr_ci_low / hr_ci_high`（=exp(effect)/exp(ci)） |
| 明细系数表 | `fixed_effects`（LMM）/ `params`（GEE、Cox）/ `coefficients`（logistic 预测）——均为 DataFrame，列 snake_case |
| 随机效应 | LMM：`random_effects`（方差分量 dict：`intercept_var/slope_var/cov/residual_var`）；joint_model：`random_effects`（BLUP DataFrame：`subject_id/b0/b1`） |
| 信息准则 | `ic`（dict：`aic/bic/loglik`） |
| 预测性能 | `performance`（dict：`auc/accuracy/sensitivity/specificity`） |
| 底层对象 | `model`（可再 predict 的拟合对象） |
| 两阶段编排 | `stage1`（LMM 结果 dict）+ `stage2`（Cox 结果 dict） |

> 数值一律 `float`/`np.ndarray`/`pd.DataFrame` 返回，不返回 numpy 标量（统一 `float(...)` 包裹）。
> **设计矩阵列序约定**（LMM/GEE 共享，保证 `effect` 下标定位一致）：
> `[1, time, group, time×group, cov1, cov2, ...]`；`group=None` 时 `[1, time, cov1, ...]`。
> 交互项 `time×group` 系数下标 = `3`（有 group 时）；无 group 时 `effect` 取 `time` 下标 `1`。

### 3.3 依赖懒加载约定

- 顶层 import 白名单：`numpy`、`medlongitudinal._utils`、标准库。**其余一律函数体内 `_lazy()`**。
- pandas：`_get_pandas()`；statsmodels：`_lazy("statsmodels.regression.mixed_linear_model", "statsmodels")` 等按需；lifelines：`_lazy("lifelines", "lifelines", extra="lifelines")`；torch：`_get_torch()`（在 deep_temporal.py 内）；matplotlib：`_lazy("matplotlib.pyplot", "matplotlib", extra="viz")`。
- 友好报错模板：`"缺少 {pkg} 依赖，请执行 pip install medlongitudinal[{extra}]（或 pip install {pkg}）"`。
- **冒烟断言（test_smoke.py）**：`import medlongitudinal` 后断言 `"statsmodels" not in sys.modules`、`"lifelines" not in sys.modules`、`"torch" not in sys.modules`、`"matplotlib" not in sys.modules`、`"pandas" not in sys.modules`。

### 3.4 数值稳定性约定（全局）

| 约定 | 值 / 规则 |
|------|-----------|
| 相对变化分母零 | `_safe_divide(x_last − x_first, x_first, fill=np.nan)` 且 `warnings.warn`，不抛异常 |
| 斜率/速度分母零 | 阈值 `1e-12`，触发 NaN |
| p 值下界 | `1e-300`（`_z_to_p` 统一执行） |
| z 分位 | `math.sqrt(2)*math.erfcinv(0.05)` = 1.959963984540054（`_ci_bounds` 统一，不硬编码 1.96，也无需 scipy） |
| 梯形积分 | `_trapz` 兼容 `np.trapezoid`（numpy≥2）/`np.trapz`（numpy 1.x） |
| 收敛失败 | LMM/GEE 降级重试或抛 `RuntimeError`（附 statsmodels 摘要），不静默返回空 |
| 加速计算 | 轨迹用 `np.bincount`/`np.linalg.solve` 批量/`np.maximum.reduceat`，不逐患者循环 |

### 3.5 长/宽格式约定

- **长格式（默认主格式）**：列 `subject_id`（患者 ID）、`time`（数值，统一单位）、`value`（指标值）；可选 `feature`（多指标）、`group`（0/1）、`duration`/`event`（生存结局）、任意协变量列。
- **宽格式（可选）**：每患者一行，列 `t_{time}`（单指标）或 MultiIndex `(feature, time)`（多指标）；`wide_to_long` 两种命名兼容读取。
- 所有公开函数入口统一先 `validate_long(...)`；`time`/`value` 必须数值化；NaN 丢弃并告警计数。

### 3.6 轨迹向量化实现方案（详细算法，CRITICAL）

设输入已 `validate_long` 排序；`sid = codes`（0..K-1）、`sizes`、`offsets` 来自 `_as_codes`。`t`/`y` 为列向量 `(n,)`。

1. **分组均值**：`mean_t = np.bincount(sid, weights=t)/sizes`，`mean_y` 同理；`tc = t − mean_t[sid]`、`yc = y − mean_y[sid]`。
2. **斜率/截距（线性 OLS）**：`Sxx = bincount(sid, tc*tc)`、`Sxy = bincount(sid, tc*yc)`；`slope = where(Sxx>1e-12, Sxy/Sxx, nan)`；`intercept = mean_y − slope*mean_t`。
3. **速度**：`t_first=t[offsets]`、`t_last=t[offsets+sizes−1]`（`y` 同理）；`velocity=(y_last−y_first)/(t_last−t_first)`。
4. **加速度（二次项系数）**：`S0=sizes, S1=bincount(t), S2=bincount(t²), S3=bincount(t³), S4=bincount(t⁴)`；`Sy=bincount(y), Sty=bincount(t·y), St2y=bincount(t²·y)`；堆成 `A(K,3,3)` 对称阵、`rhs(K,3)`；`coef = np.linalg.solve(A, rhs)`（numpy 批量解 3×3，2000 组毫秒级）；`acceleration = coef[:,2]`。
5. **波动度**：`resid = y − (intercept + slope·t)`；`fluctuation = sqrt(bincount(resid²)/max(sizes−2,1))`。
6. **cv**：`std_g = sqrt(bincount(yc²)/sizes)`；`cv = std_g/mean_y`。
7. **AUC**：`inc = 0.5·diff(t)·(y[1:]+y[:-1])`；`inc[sid[:-1]!=sid[1:]] = 0`（跨患者边界置零）；`auc = bincount(sid[:-1], weights=inc, minlength=K)`。数学等价 `np.trapezoid`（非均匀时间步正确）。
8. **转折点**：`dy = diff(y)`；`ady = where(sid[:-1]!=sid[1:], -inf, |dy|)`；`seg_max = maximum.reduceat(ady, offsets)`；`is_max = (ady==seg_max[sid[:-1]]) & isfinite(ady)`；`rank = arange(n−1)`，`rank[~is_max]=INT_MAX`；`first = minimum.reduceat(rank, offsets)`（每组首个 argmax 的 diff 下标）；`change_point = t[first+1]`；`n<2` 或 `seg_max<=0` → NaN。
9. **单患者时点 <2**：slope/velocity/acceleration/fluctuation/auc/change_point 均 NaN（`sizes<2` 掩码），并 `warnings.warn` 一次汇总计数。

> 性能预算：K=2000、n≈10000 时上述全向量化路径（含 3×3 批量 solve 与 reduceat）在 <0.5s 内完成；test_utils 用 `time.perf_counter()` 断言 <2s。

### 3.7 random_state 与可复现约定

- 所有含随机性入口（LMM 无随机、GEE 无随机；logistic 切分、Cox 无随机、DL 训练、demo 合成数据）暴露 `random_state=42` 或 `seed=42`，逐层下传。
- `demo.py` 与 `tests/_simdata.py` 统一 `np.random.default_rng(42)`；`demo()` 连续两次输出逐位一致（test_smoke 断言）。

---

## 4. 核心接口（完整函数签名）

> 返回 dict 的键集合见各函数 docstring 说明；`_result` 统一组装主效应键。

### 4.1 `delta.py`（R1）

```python
def delta(data, subject_id: str = "subject_id", time: str = "time", value: str = "value",
          kind: str = "absolute", baseline="first", end="last") -> "pd.DataFrame":
    """末次 vs 首次（或指定 baseline/end 时点）的绝对/相对变化。
    kind ∈ {"absolute","relative","both"}；baseline/end ∈ {"first","last"} 或具体时点值。
    相对变化分母零 → NaN + warnings.warn（不中断队列）。
    返回列：subject_id, [x_base, x_end,] delta, [delta_pct]（both 时含两列）。"""

def pairwise_delta(data, subject_id: str = "subject_id", time: str = "time", value: str = "value",
                   pairs=None) -> "pd.DataFrame":
    """任意两时点成对变化；pairs=None 时输出所有两两组合（每患者 C(T,2) 行，后时点−前时点）。
    返回列：subject_id, time_a, time_b, delta, [delta_pct]。"""
```

### 4.2 `trajectory.py`（R2）

```python
def extract_trajectory_features(data, subject_id: str = "subject_id", time: str = "time",
                                value: str = "value", features=None,
                                min_points: int = 2) -> "pd.DataFrame":
    """每患者提取轨迹特征。features=None → 全部：slope, intercept, velocity, acceleration,
    fluctuation, cv, auc, change_point（向量化，2000 患者 <2s）。
    单患者时点 < min_points → 对应列 NaN + warnings.warn。
    返回 DataFrame(subject_id, [各特征列])。"""
```

### 4.3 `mixed_effects.py`（R3、R8）

```python
def _fit_lmm(y, X, Z, groups, random_state: int = 42) -> dict:
    """私有：局部 import MixedLM 拟合，返回 {fit, random_effects(DataFrame: subject_id,b0,b1),
    var_components(dict), fixed_df(DataFrame)}。收敛失败降级重试（lbfgs+maxiter）或抛 RuntimeError。
    供 linear_mixed_model 与 joint_model 复用（BLUP 单一事实来源）。"""

def linear_mixed_model(data, subject_id: str = "subject_id", time: str = "time",
                       value: str = "value", group=None, covariates=None,
                       random_intercept: bool = True, random_slope: bool = True) -> dict:
    """随机截距+随机斜率 LMM，固定效应含 time/group/time×group 交互。
    返回 {effect, se, ci_low, ci_high, p_value, fixed_effects(DataFrame),
          random_effects(dict 方差分量), ic(dict), model}。
    effect = time×group 交互系数（group=None 时 = time 系数）。"""

def nonlinear_mixed_model(data, subject_id: str = "subject_id", time: str = "time",
                          value: str = "value", group=None, poly_degree=None,
                          spline_knots=None, random_intercept: bool = True,
                          random_slope: bool = True, **kw) -> dict:
    """非线性混合效应：poly_degree（time 多项式）或 spline_knots（自然三次样条基，_ns_basis）。
    返回 {effect(主非线性项系数), se, ci_low, ci_high, p_value, fixed_effects, random_effects, ic, model}。"""
```

### 4.4 `gee.py`（R4）

```python
def gee(data, subject_id: str = "subject_id", time: str = "time", value: str = "value",
        group=None, covariates=None, family: str = "gaussian",
        corr_struct: str = "exchangeable") -> dict:
    """GEE 重复测量。corr_struct ∈ {"exchangeable","independence","ar1"}。
    返回 {effect, se, ci_low, ci_high, p_value, params(DataFrame), corr_struct(元信息), model}。
    依赖缺失（无 statsmodels）→ _lazy 抛友好错误。"""
```

### 4.5 `survival.py`（R5、R6）

```python
def time_varying_cox(data, subject_id: str = "subject_id", start: str = "start",
                     stop: str = "stop", event: str = "event", covariates=None) -> dict:
    """时变 Cox（lifelines.CoxTimeVaryingFitter，计数过程 start/stop）。
    返回 {effect(log HR), se, ci_low, ci_high, p_value, hazard_ratio, hr_ci_low, hr_ci_high,
          params(DataFrame), model}。effect = covariates[0] 系数。依赖缺失 → 友好错误。"""

def fixed_timepoint_predict(data, timepoint, subject_id: str = "subject_id",
                            feature_columns=None, outcome: str = "event",
                            model_type: str = "logistic", random_state: int = 42) -> dict:
    """固定时点特征预测远期结局。抽取 time==timepoint 的患者特征；缺该时点患者剔除并告警计数。
    model_type="logistic"（statsmodels Logit）→ 返回 {effect(主特征系数), se, ci_low, ci_high, p_value,
        coefficients(DataFrame), performance(auc/accuracy/sensitivity/specificity), model}；
    model_type="cox"（lifelines CoxPHFitter）→ performance 含 c_index。
    train_test_split(random_state) 固定切分，两次运行一致。"""
```

### 4.6 `joint_model.py`（R7、R11）

```python
def two_stage_joint_model(data, subject_id: str = "subject_id", time: str = "time",
                          value: str = "value", duration: str = "duration", event: str = "event",
                          random_intercept: bool = True, random_slope: bool = True,
                          covariates=None, time_covariates=None) -> dict:
    """两阶段联合模型：阶段1 LMM（BLUP 随机截距/斜率）+ 阶段2 Cox PH（随机斜率 + 基线协变量）。
    返回 {effect(随机斜率 log HR), se, ci_low, ci_high, p_value, hazard_ratio, hr_ci_low, hr_ci_high,
          stage1(LMM dict), stage2(Cox dict), random_effects(DataFrame: subject_id,b0,b1), model}。
    docstring 标注 naive 两阶段（忽略 BLUP 误差）。"""

def joint_model_shared(data, subject_id: str = "subject_id", time: str = "time",
                       value: str = "value", duration: str = "duration", event: str = "event",
                       alpha_grid=None, random_intercept: bool = True,
                       random_slope: bool = True, **kw) -> dict:
    """共享参数法联合模型（P2，纯 Python 近似，不接 R/JMbayes2）：
    阶段1 LMM 得 BLUP b_i 与轨迹 m_i(t)=b0_i+b1_i·t；阶段2 用 m_i(t) 构造时变协变量，
    经 CoxTimeVaryingFitter 或 profile 似然在 alpha_grid 上网格搜索关联参数 α。
    返回 {alpha, effect, se, ci_low, ci_high, p_value, hazard_ratio, hr_ci_low, hr_ci_high,
          stage1, stage2, random_effects, model}。
    docstring 标注「Python 近似实现，与 R JMbayes2 不逐位对齐」。"""
```

### 4.7 `deep_temporal.py`（R9、R12，torch 懒加载）

```python
def _get_torch():
    """局部 import torch；缺失抛 ImportError：「需安装 medlongitudinal[torch] 或 meddl-cpu 环境」。"""

class _TemporalEncoderBase(torch.nn.Module):
    """抽象基类：encode(X)->(B, hidden_dim)，前向 forward(X)->(B, num_classes) 由子类组合。"""

class LSTMModel(_TemporalEncoderBase):
    """nn.LSTM(input_dim→hidden_dim, num_layers, batch_first=True)，取最后时间步隐状态→head。"""

class GRUModel(_TemporalEncoderBase):
    """nn.GRU 同构 LSTM，取最后时间步隐状态→head。"""

class _CausalConv1d(torch.nn.Module):
    """因果膨胀卷积：Conv1d(padding=(kernel_size−1)*dilation, dilation=dilation)，截断尾部 padding。"""

class TCNModel(_TemporalEncoderBase):
    """TCN：_CausalConv1d 堆叠（dilation=1,2,4,...）+ 残差连接 + ReLU + 通道对齐；全局均值/末位池化→head。"""

class TransformerModel(_TemporalEncoderBase):
    """torch.nn.TransformerEncoder：输入 (B,T,D)→Linear→hidden→可选位置编码→TransformerEncoder→池化→head。"""

def build_temporal_model(arch: str = "lstm", input_dim=None, hidden_dim: int = 64,
                         num_layers: int = 1, num_classes: int = 1,
                         task: str = "regression", **kw) -> "torch.nn.Module":
    """arch ∈ {"lstm","gru","tcn","transformer"}；task ∈ {"regression","classification","survival"}。
    survival 输出 (B,1) 风险得分（log-partial-likelihood 损失）。
    未装 torch → _get_torch 抛友好错误（import 不报错，调用才报错）。"""

def build_multitask_model(arch: str = "lstm", input_dim=None, hidden_dim: int = 64,
                          num_layers: int = 1, num_classes: int = 2, **kw) -> "torch.nn.Module":
    """多任务头（R12）：共享 _TemporalEncoderBase 编码器 + 三头（分类 cls_head / 生存 surv_head 单输出 / 轨迹回归 traj_head）。
    损失 = λ1·CrossEntropy + λ2·CoxNLL + λ3·MSE（λ 可调）。未装 torch → 友好报错。"""

def train_temporal_model(model, train_loader, val_loader=None, epochs: int = 10,
                         lr: float = 1e-3, task: str = "regression", device=None, **kw) -> dict:
    """训练循环。task 决定损失：regression=MSE、classification=CrossEntropy/BCE、
    survival=Cox 负对数偏似然（手写 _cox_nll）。返回 {history, best_loss, model}。"""

def predict_temporal(model, X_seq, device=None) -> np.ndarray:
    """前向推理，X_seq:(B, T, input_dim)。分类返回类别/概率，回归返回连续值，survival 返回风险得分。"""
```

### 4.8 `visualization.py`（R10）

```python
def plot_trajectories(data, subject_id: str = "subject_id", time: str = "time",
                      value: str = "value", group=None, ax=None, **kw) -> "matplotlib.axes.Axes":
    """个体轨迹图（group 分组着色）。返回 Axes，不 plt.show()。"""

def plot_mean_trend(data, group, time: str = "time", value: str = "value",
                    ci: bool = True, ax=None) -> "matplotlib.axes.Axes":
    """分组均值趋势线（ci=True 加 ±1.96·SEM 置信带）。返回 Axes。"""

def plot_delta_distribution(data, ax=None, **kw) -> "matplotlib.axes.Axes":
    """delta 分布直方图（复用 delta(kind="both") 结果列）。返回 Axes。"""
```

### 4.9 模块间 import 依赖图

```
_utils.py          （被所有人 import；顶层仅 numpy/math/importlib/warnings）
delta.py           → _utils
trajectory.py      → _utils
mixed_effects.py   → _utils（statsmodels 局部）
gee.py             → _utils（statsmodels 局部）
survival.py        → _utils（lifelines/statsmodels 局部）
joint_model.py     → _utils + mixed_effects._fit_lmm（顶层 import 安全，因 mixed_effects 顶层无 statsmodels）
deep_temporal.py   → _utils（torch 局部）
visualization.py   → _utils（matplotlib 局部）
demo.py            → 所有公开 API（顶层经 __init__）
__init__.py        → 所有公开模块（顶层仅 numpy/_utils，无重依赖）
```

---

## 5. 任务列表（有序，按实现顺序）

> 共 **5 个任务**（对齐主理人 6 段拆分的逻辑，将「⑤+P1 模块」与「收口」合并为 T05，以满足「≤5 任务」硬约束）。
> 依赖：T02/T03/T04 仅依赖 T01（**可并行**）；T05 依赖 T02~T04。
> 每个任务均列出：涉及文件、实现函数/需求编号、依赖、验收要点（含已知真值 DGP 设计）。

### T01 · 共享基础设施 `_utils.py` + pyproject + 测试骨架（P0）

- **任务 ID**：T01
- **涉及文件**：`medlongitudinal/_utils.py`（新）、`pyproject.toml`（新）、`tests/_simdata.py`（新）、`tests/conftest.py`（新）、`tests/test_utils.py`（新）
- **要实现**：§3.1 中 `_utils.py` 全部函数（校验/长宽转换/轨迹向量化 `_group_*`/`_ns_basis`/`_poly_basis`/数值稳定/`_lazy`/`_get_pandas`/`_result`/`_UnpackableDict`）+ `_simdata.py` 9 个 DGP（见下）+ pyproject（核心 numpy + extras）+ conftest。
- **依赖**：无
- **验收要点**：
  - 轨迹向量化数值正确：X=[1,2,3],t=[0,1,2] → slope=1、velocity=1、acceleration≈0、fluctuation≈0、auc=3、change_point 按定义；X=[0,1,4],t=[0,1,2] → acceleration=b2>0、auc=0.5·1·(0+1)+0.5·1·(1+4)=3.0（`_trapz` 交叉校验误差 <1e-9）；
  - `_group_auc` 非均匀时间步与 `np.trapezoid` 逐患者一致；
  - 性能：`_group_stats` 在 2000 患者 × 5 时点数据 <2s（`time.perf_counter`）；
  - `_ns_basis` 基函数在结点处连续性 + 边界外线性（与手算/`splines::ns` 参考值 <1e-6）；
  - `_lazy` 缺失依赖抛友好错误；`_result` 数值全 `float`；
  - `ruff` 零告警、`pytest tests/test_utils.py` 通过；`import medlongitudinal._utils` 不触发 pandas/statsmodels。
- **DGP 设计**：`make_delta_data`（R1 的 2×3 案例）、`make_trajectory_linear`（X=[1,2,3]）、`make_trajectory_quad`（X=[0,1,4]）、`make_trajectory_noisy`（含噪声 cv/fluctuation）、`make_longitudinal_cohort`（LMM/GEE 共用：case 斜率 1.13、control 0.09、σ0=0.5/σ1=0.2/σ=0.3、100 患者 × 5 时点、seed=42）、`make_tvc_data`（log HR=ln2）、`make_fixed_tp_data`（强关联二分类）、`make_joint_data`（斜率越大生存越差）、`make_seq_data`（(B,T,D) 随机序列）。

### T02 · delta + trajectory（①②，P0）

- **任务 ID**：T02
- **涉及文件**：`medlongitudinal/delta.py`（新）、`medlongitudinal/trajectory.py`（新）、`tests/test_delta_trajectory.py`（新）
- **要实现（函数 → 需求）**：`delta`/`pairwise_delta` → R1；`extract_trajectory_features` → R2
- **依赖**：T01（`validate_long`/`long_to_wide`/`_group_stats`/`_safe_divide`）
- **验收要点**：
  - R1：2 患者 × 3 时点，`delta(kind="absolute")→[6,-4]`、`relative→[0.6,-0.4]`、`both` 两列；`baseline=6` 时用 t=6 作 X_base；`pairwise_delta()` 每患者 C(3,2)=3 行且符号正确（后−前）；分母零 → NaN + warn 不中断；返回 DataFrame 含 subject_id；
  - R2：线性 X=[1,2,3] → slope=velocity=1、acceleration≈0、fluctuation≈0、auc=3；二次 X=[0,1,4] → acceleration>0 且 slope≠velocity（velocity 用首末差、slope 用回归）；含噪 fluctuation>0、cv=std/mean 正确；auc 用梯形公式（非均匀步正确）；单患者 <2 时点 → NaN + 告警；**向量化**（复用 `_group_stats`，2000 患者 <2s 由 T01 测试兜底）。

### T03 · mixed_effects + gee（③，P0 + P1 非线性）

- **任务 ID**：T03
- **涉及文件**：`medlongitudinal/mixed_effects.py`（新）、`medlongitudinal/gee.py`（新）、`tests/test_mixed_effects_gee.py`（新）
- **要实现（函数 → 需求）**：`_fit_lmm`/`linear_mixed_model` → R3；`nonlinear_mixed_model` → R8；`gee` → R4
- **依赖**：T01（`_result`/`_z_to_p`/`_ci_bounds`/`_check_binary`/`validate_long`）
- **验收要点**：
  - R3 参考案例复现（`make_longitudinal_cohort`）：`effect`（time×group）∈ [0.94,1.14]、`p_value<0.001`、方向为正（case 1.13 vs control 0.09，斜率差≈1.04）；返回 `fixed_effects`（全系数 DataFrame）、`random_effects`（方差分量 dict）、`ic`（aic/bic/loglik）；`group=None` 时 effect=time 系数且键不变；收敛失败降级重试/明确报错；
  - R4：同数据 `gee(corr_struct="exchangeable")` effect ∈ [0.94,1.14]、p<0.001；与 LMM |差值|<0.2（交叉验证）；返回 params + corr_struct 元信息；无 statsmodels → 友好错误；
  - R8：二次轨迹合成数据 `poly_degree=2` 时 time² 项系数显著（p<0.05）方向正确；`spline_knots` 下拟合预测值 vs 真实曲线 MSE<0.05。
- **测试切入点**：`make_longitudinal_cohort`（真值 slope_diff=1.04）跑 LMM/GEE 双方法交叉验证；`make_trajectory_quad` 扩展为非线性 DGP（n=100、含随机截距/斜率）验证 R8。

### T04 · survival + joint_model（④，P0 + P2 预留）

- **任务 ID**：T04
- **涉及文件**：`medlongitudinal/survival.py`（新）、`medlongitudinal/joint_model.py`（新）、`tests/test_survival_joint.py`（新）
- **要实现（函数 → 需求）**：`time_varying_cox` → R5；`fixed_timepoint_predict` → R6；`two_stage_joint_model` → R7；`joint_model_shared` → R11
- **依赖**：T01（`_result`/`_auc_roc`/`_confusion`/`_lazy`）、T03（`_fit_lmm` BLUP 复用）
- **验收要点**：
  - R5：`make_tvc_data`（时变协变量每单位上升风险增倍，log HR=ln2）→ `effect` ∈ [ln2−0.15, ln2+0.15] 且 `hazard_ratio` ∈ [1.8,2.2]；返回 `hazard_ratio/hr_ci_low/hr_ci_high`；正确解析 start/stop/event 计数过程；无 lifelines → 友好错误；
  - R6：`make_fixed_tp_data`（特征与结局强关联）`model_type="logistic"` 训练集 `auc≥0.8`、返回 accuracy/coefficients；`random_state=42` 固定切分两次运行 auc 一致；返回 performance 四指标 + model 可 predict；缺时点患者剔除 + 告警计数；
  - R7：`make_joint_data`（纵向斜率越大生存越差）阶段 2 随机斜率 Cox 系数 `effect` 方向正确（斜率↑→风险↑→HR>1，见 §7 待明确 Q1）、`p_value<0.05`；返回 stage1/stage2/random_effects(BLUP DataFrame)；`hazard_ratio/hr_ci_low/hr_ci_high` 同步；random_state=42 可复现；
  - R11：`joint_model_shared` 签名确定、合成数据返回 `alpha` + 统一键；docstring 标注「Python 近似，与 JMbayes2 不逐位对齐」。
- **测试切入点**：`make_tvc_data`（分区间逆 CDF 生成，真值 β=ln2）、`make_joint_data`（b1_i→hazard exp(γ·b1_i)，γ 真值已知）、`make_fixed_tp_data`（logit 强关联）。

### T05 · deep_temporal + visualization + 收口（⑤ + P1 可视化 + __init__/demo/README，P1）

- **任务 ID**：T05
- **涉及文件**：`medlongitudinal/deep_temporal.py`（新）、`medlongitudinal/visualization.py`（新）、`medlongitudinal/__init__.py`（新）、`medlongitudinal/demo.py`（新）、`README.md`（新）、`tests/test_deep_visualization.py`（新）、`tests/test_smoke.py`（新）
- **要实现（函数 → 需求）**：`build_temporal_model`/`train_temporal_model`/`predict_temporal` + 四架构类 → R9；`build_multitask_model` → R12；`plot_trajectories`/`plot_mean_trend`/`plot_delta_distribution` → R10；`__init__.py` 统一导出 + `demo.py` 端到端 + README + 冒烟/一致性测试。
- **依赖**：T02、T03、T04（demo 串联全部方法）
- **验收要点**：
  - R9：`build_temporal_model(arch="lstm", input_dim=10)` 返回 `nn.Module`；随机 (B=4,T=8,10) 前向+反向不报错（CPU 冒烟）；`lstm/gru/tcn/transformer` 四架构均通过前向 shape 检查（输出 (B,num_classes) 或 (B,1)）；**未装 torch 时 import 不报错、调用抛友好错误**；`task` 支持 regression/classification/survival（survival 用 Cox 负对数偏似然损失）；
  - R12：`build_multitask_model` 返回共享编码器 + 三头 nn.Module；损失为三任务加权和；前向/反向冒烟通过；torch 缺失友好报错；
  - R10：三函数返回 `matplotlib.axes.Axes`、不 `plt.show()`；`plot_mean_trend(group=..., ci=True)` 绘制两组均值线 + 置信带；matplotlib 局部 import、缺失仅本模块报错；
  - 收口：`import medlongitudinal` 不触发 statsmodels/lifelines/torch/matplotlib/pandas（`sys.modules` 断言）；`python -m medlongitudinal.demo` 3 分钟内跑通且连续两次输出逐位一致；README 含最小可复制示例。
- **测试切入点**：`make_seq_data`（(4,8,10) 随机）四架构冒烟；`test_smoke` 做重依赖 import 断言 + demo 二次 diff 一致性。

---

## 6. 依赖包列表（确认零新依赖）

| 库 | 用途（具体函数） | 状态 | 声明位置 |
|----|-----------------|------|----------|
| `numpy` | 所有矩阵/向量运算、轨迹向量化（bincount/reduceat/batch-solve）、梯形积分、AUC 手写 | **核心（唯一）** | `dependencies` |
| `pandas` | DataFrame 返回/长宽转换（`_get_pandas` 懒加载） | 已有，懒加载 | extra `pandas` |
| `statsmodels` | `MixedLM`（LMM/BLUP）、`GEE`（GEE）、`Logit`（logistic 预测） | 已有，懒加载 | extra `statsmodels` |
| `lifelines` 0.30.3 | `CoxTimeVaryingFitter`（时变 Cox）、`CoxPHFitter`（固定时点/两阶段） | 已有，懒加载 | extra `lifelines` |
| `matplotlib` | 轨迹/均值趋势/delta 可视化（visualization.py 局部 import） | 已有，懒加载 | extra `viz` |
| `torch` | LSTM/GRU/TCN/Transformer/多任务头（deep_temporal.py 懒加载） | 已有，可选 | extra `torch` |

> **结论：零新依赖。** 核心仅 numpy；`_z_to_p`/`_ci_bounds` 用 `math.erfc/erfcinv` 手写（**不引 scipy**）；logistic 用 statsmodels Logit、AUC 用 numpy 秩和手写（**不引 sklearn**）；自然三次样条 `_ns_basis` 手写（**不引 R/rpy2**）；真实 joint model 纯 Python 近似（**不引 JMbayes2**）。`pandas` 虽为 DataFrame 返回载体，但**不在 import 触发路径**。

```toml
# pyproject.toml 依赖段（示意）
dependencies = ["numpy>=1.24"]

[project.optional-dependencies]
pandas = ["pandas>=2.0"]
statsmodels = ["statsmodels>=0.13"]
lifelines = ["lifelines==0.30.3"]
torch = ["torch>=2.0"]
viz = ["matplotlib>=3.6"]
full = ["numpy>=1.24", "pandas>=2.0", "statsmodels>=0.13", "lifelines==0.30.3", "matplotlib>=3.6"]
dev = ["pytest", "ruff", "black"]
```

---

## 7. 待明确事项（需主理人拍板，尽量少）

1. **PRD R7 验收标准的符号矛盾**：PRD 原文「阶段 2 随机斜率 Cox 系数 `effect < 0`（斜率越大风险越高）」——括号内「斜率越大→风险越高」意味着 HR>1、`effect>0`，与 `effect<0` 自相矛盾。**我的默认假设**：采用物理自洽口径「斜率越大 → 生存越差（风险越高）→ `effect(log HR)>0`、`hazard_ratio>1`」，DGP/测试按此断言。若主理人坚持 `effect<0`，则把 `make_joint_data` 反转为「斜率越小（越负）生存越差」即可。
2. **轨迹「加速度」= 二次项系数 b2（非 2·b2）**：按 PRD Q4「二次回归二阶项系数」字面执行（`acceleration = coef[:,2]`）。若按物理加速度（二阶导=2·b2）则需乘 2，二者仅差常数倍、不影响方向判断。默认按 b2 落地。
3. **`cv` 的 ddof**：采用 `cv = np.std(y, ddof=0)/np.mean(y)`（numpy 默认总体标准差）；`fluctuation` 采用 `sqrt(SSE/(n−2))`（无偏残差标准差）。若需样本标准差口径请指定。
4. **`change_point` 的时点归属**：默认取「峰值一阶差分到达时点 t_{j+1}」（差分发生后的时点）。若要求取差分起点 t_j，测试断言需同步调整（仅差一个时点步）。
5. **任务数说明**：主理人建议 6 段（T01~T06），我按「≤5 任务」硬约束将「⑤+P1 模块」与「收口」合并为单一 T05（内容不变，仅合并）。若坚持 6 任务可再将 T05 拆回 T05（deep+visualization）与 T06（收口）。

> 以上第 1 点为 PRD 既有笔误的落地确认；第 2/3/4 点为术语口径的显式化（工程师需按此统一实现+测试）；第 5 点为任务拆分边界说明。其余（生存类 effect=系数尺度+附 HR、P2 joint 纯 Python 近似、长格式默认+宽格式 MultiIndex 兼容、加速度=二次项系数）已按主理人拍板执行。

---

## 附：mermaid 图（内嵌）

### 类图（模块即类，公开 API 为方法，箭头为 import 依赖）

```mermaid
classDiagram
    class _utils {
        +validate_long(data, sid, t, v) DataFrame
        +long_to_wide(data, ...) DataFrame
        +wide_to_long(data, ...) DataFrame
        +_group_ols_linear(t, y, sid, sizes) tuple
        +_group_velocity(t, y, sizes, offsets) ndarray
        +_group_quadratic(t, y, sid, sizes) tuple
        +_group_residual_std(...) ndarray
        +_group_cv(y, sid, sizes) ndarray
        +_group_auc(t, y, sid, sizes) ndarray
        +_group_change_point(t, y, sid, sizes, offsets) ndarray
        +_ns_basis(x, knots) ndarray
        +_poly_basis(x, degree) ndarray
        +_result(effect, se, lo, hi, p, extra) dict
        +_lazy(mod, pkg, extra) module
        +_z_to_p(z) float
        +_ci_bounds(e, se) tuple
        +_auc_roc(y, score) float
        +_UnpackableDict
    }
    class delta {
        +delta(data, ...) DataFrame
        +pairwise_delta(data, ...) DataFrame
    }
    class trajectory {
        +extract_trajectory_features(data, ...) DataFrame
    }
    class mixed_effects {
        +_fit_lmm(y, X, Z, groups) dict
        +linear_mixed_model(data, ...) dict
        +nonlinear_mixed_model(data, ...) dict
    }
    class gee {
        +gee(data, ...) dict
    }
    class survival {
        +time_varying_cox(data, ...) dict
        +fixed_timepoint_predict(data, timepoint, ...) dict
    }
    class joint_model {
        +two_stage_joint_model(data, ...) dict
        +joint_model_shared(data, ...) dict
    }
    class deep_temporal {
        +build_temporal_model(arch, ...) Module
        +build_multitask_model(...) Module
        +train_temporal_model(model, loader, ...) dict
        +predict_temporal(model, X_seq) ndarray
    }
    class visualization {
        +plot_trajectories(data, ...) Axes
        +plot_mean_trend(data, group, ...) Axes
        +plot_delta_distribution(data, ...) Axes
    }

    delta ..> _utils
    trajectory ..> _utils
    mixed_effects ..> _utils
    gee ..> _utils
    survival ..> _utils
    joint_model ..> _utils
    joint_model ..> mixed_effects
    deep_temporal ..> _utils
    visualization ..> _utils
```

### 时序图（`two_stage_joint_model` 主流程，含 BLUP→Cox 衔接）

```mermaid
sequenceDiagram
    participant U as two_stage_joint_model
    participant ME as mixed_effects._fit_lmm
    participant LMM as MixedLM(statsmodels)
    participant COX as CoxPHFitter(lifelines)
    participant UTL as _utils

    U->>UTL: validate_long(data)
    UTL-->>U: 排序/去重后 DataFrame + sid/sizes/offsets
    U->>ME: _fit_lmm(y, X, Z, groups)
    ME->>LMM: MixedLM(endog, exog, groups, exog_re).fit()
    LMM-->>ME: fit(converged, params, cov_re, scale, random_effects)
    ME-->>U: {fit, random_effects(BLUP DataFrame: b0,b1), var_components, fixed_df}
    U->>U: stage1 = _result(...)+ fixed_effects/random_effects/ic
    U->>U: baseline = merge(BLUP, covariates, duration, event)
    U->>COX: CoxPHFitter().fit(baseline, duration_col, event_col)
    COX-->>U: cph(params_, summary_)
    U->>UTL: _ci_bounds(effect, se) / exp 变换 HR
    U-->>U: 组装 {effect, se, ci, p, hazard_ratio, hr_ci, stage1, stage2, random_effects, model}
```

### 任务依赖图

```mermaid
graph TD
    T01[T01 基础设施 _utils + pyproject + 测试骨架] --> T02[T02 delta + trajectory R1/R2]
    T01 --> T03[T03 mixed_effects + gee R3/R4/R8]
    T01 --> T04[T04 survival + joint_model R5/R6/R7/R11]
    T02 --> T05[T05 deep_temporal + visualization + 收口 R9/R10/R12]
    T03 --> T04
    T03 --> T05
    T04 --> T05
```
