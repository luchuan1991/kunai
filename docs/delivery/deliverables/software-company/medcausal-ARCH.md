# medcausal 因果推断包升级 — 系统架构设计与任务分解

> 项目：kunai 医学 AI 平台 · `packages/medcausal/`
> 版本目标：`0.1.0`（骨架级）→ `0.2.0`（可发论文程度）
> 文档语言：中文
> 编写：架构师（高见远）
> 依据：`medcausal-PRD.md`（28 项需求 R-01~R-28）；Stallworthy et al. *Child Development* 2026（MSM+纵向 IPTW）；`docs/modules.md`；现有 6 源文件 + 2 元文件
> 交付形态：本文件是唯一架构交付物，mermaid 图（类图 / 时序图）内嵌于正文

---

## 1. 实现方案与框架选型

### 1.1 核心挑战与总体策略

| 挑战 | 应对 |
|------|------|
| **稳健方差统一**：旧 `ipw_estimate` 用 `np.var(w*y)/n`（错误方差），MSM/IPTW/AIPW/DiD 各模块都要稳健 SE | 下沉到 `_utils.py`：`_sandwich_se`（加权回归 sandwich）+ `_hajek_iptw_se`（Hájek 影响函数），全包唯一实现，避免各模块重复手写 |
| **纵向序贯 IPTW**：分时点倾向得分、稳定化、缩尾、加权 SMD、ESS，逻辑长且易错 | 独立 `msm.py`，复用 `_utils` 的 `_clip_ps/_trim_weights/_ess/_weighted_smd/_sandwich_se`，只写 MSM 特有编排 |
| **CATE 零新重依赖**：团队已拍板禁止 econml/grf/rpy2 | `cate.py` 用 sklearn 自实现 S/T/X-learner + 简化诚实森林（半样本拆分 + `RandomForestRegressor/ExtraTreesRegressor` 基学习器） |
| **MR-PRESSO 无重依赖近似** | `mr.py` 内近似实现（留一回归 + 标准化残差 + 参考分布），docstring 标注「近似实现」 |
| **DiD 交错处理** | `did.py` 手写 TWFE（含 Goodman-Bacon 分解）、Callaway–Sant'Anna、Sun–Abraham；Borusyak 留 P2 |
| **向后兼容硬约束** | `_UnpackableDict` 支撑 `mr_ivw/mr_egger` tuple 解包；旧签名首部参数不变；`evalue(risk_ratio=)` 关键字别名保留（`demo.py` 依赖） |

### 1.2 每个统计方法的底层库选型（哪些手写 / 哪些调库）

| 方法 | 手写 | 调库 |
|------|------|------|
| 倾向得分 | — | `sklearn.linear_model.LogisticRegression`（默认）；`model=` 可传任意 `sklearn` 估计器 |
| IPTW 权重 | 稳定化/缩尾/ESS/Hájek 估计量公式 | — |
| IPTW 稳健 SE | `_hajek_iptw_se`（影响函数） | `scipy.stats.norm`（z→p、CI 分位） |
| 加权 SMD | `_weighted_smd`（加权均值/合并方差/比例差） | — |
| PSM 最近邻 | 卡钳/比例/放回逻辑 | `sklearn.neighbors.NearestNeighbors` |
| 加权 MSM 拟合 | gaussian：闭式 WLS（numpy）；sandwich SE | binomial：`statsmodels.api.GLM`(family=Binomial, freq_weights)；sandwich SE 手写并用 `statsmodels` HC0 做交叉校验 |
| 中介分析 | 系数乘积/残差化/bootstrap | `sklearn.linear_model.LinearRegression` / `LogisticRegression`；`scipy.stats.norm` |
| E-value | 闭式公式（RR/SMD/HR） | — |
| MR（IVW/Egger/中位数/Q/LOO/F） | 全部闭式 + 加权中位数 bootstrap | `scipy.stats.chi2`（Cochran Q p）、`scipy.stats.norm` |
| MR-PRESSO | 留一回归 + 标准化残差 + 参考分布（近似） | `scipy.stats.norm` |
| DML | Neyman 正交得分 + 稳健 SE | `sklearn`（GBM/Logistic）+ `KFold` |
| AIPW | 影响函数 + 交叉拟合 | `sklearn`（结局/PS 模型）+ `_cross_fit_predict` |
| DiD | TWFE（组内去均值）/Bacon 分解/CS/Sun-Abraham 手写 | `statsmodels.api.OLS`（或 numpy 最小二乘）；`pandas` 用于 DataFrame 分组 |
| CATE | S/T/X-learner + 简化诚实森林 | `sklearn` 回归/分类器 + `KFold` |

> 依赖边界：`import medcausal` 仅触发 numpy + scipy + sklearn + statsmodels（模块内局部 import），**零新重依赖**。`pandas` 仅在 `did.py` 与「DataFrame 输入」路径按需 import。

### 1.3 架构模式

纯函数式 + 命名空间模块（非 OO）：每个方法模块是一个「函数集合」，内部私有工具统一下沉 `_utils.py`；模块间只做 `from medcausal._utils import ...` 单向依赖（无环）。所有效应函数统一返回 `dict`（除 `mr_ivw/mr_egger` 返回 `_UnpackableDict`、`evalue` 无 `ci_lower` 时返回 `float` 以兼容旧版）。

---

## 2. 文件列表及相对路径

> 路径相对 `packages/medcausal/`。

### 2.1 源文件

| 相对路径 | 职责（一句话） | 状态 |
|----------|---------------|------|
| `medcausal/_utils.py` | 共享私有工具：稳健方差/ESS/ps截断/缩尾/加权SMD/bootstrap/交叉拟合/多重比较/兼容 dict | **新建** |
| `medcausal/propensity.py` | 倾向得分、IPTW 权重与估计（修复方差）、SMD、PSM 匹配、重叠诊断 | 修改（R-06~R-11） |
| `medcausal/dml.py` | DML 双重机器学习（签名不变，内部 `_predict/_cross_fit_predict` 改 import `_utils`） | 修改 |
| `medcausal/mediation.py` | 中介分析：补 bootstrap SE/CI、协变量调整、二值结局 | 修改（R-12） |
| `medcausal/evalue.py` | E-value：补 SMD/HR 版 + CI 版 | 修改（R-13） |
| `medcausal/mr.py` | MR 七件套：IVW/Egger/加权中位数/Cochran Q/PRESSO/LOO/Steiger/F | 修改（R-14~R-18） |
| `medcausal/msm.py` | 纵向 MSM + 序贯 IPTW 全链路（R-01~R-05） | **新建** |
| `medcausal/aipw.py` | AIPW 双重稳健估计 + 交叉拟合 | **新建**（R-20） |
| `medcausal/did.py` | 交错 DiD：TWFE/Bacon/CS/Sun-Abraham/诊断 | **新建**（R-21~R-24） |
| `medcausal/cate.py` | CATE：S/T/X-learner + 简化诚实森林 | **新建**（R-25） |
| `medcausal/__init__.py` | 统一导出（旧 8 + 新增） | 修改（R-19） |
| `medcausal/demo.py` | 端到端演示（补 MSM/DiD/CATE/AIPW 段） | 修改 |

### 2.2 元文件与测试

| 相对路径 | 职责 | 状态 |
|----------|------|------|
| `pyproject.toml` | 版本升 `0.2.0`、更新 description/keywords；依赖不变 | 修改 |
| `README.md` | 补 MSM/DiD/CATE/AIPW 章节与 API 表 | 修改 |
| `tests/_simdata.py` | 已知真值仿真 DGP 生成器（供所有测试 import） | **新建** |
| `tests/conftest.py` | pytest fixture（固定 seed、共享 DGP） | **新建** |
| `tests/test_utils.py` | `_utils` 各函数单测 | **新建** |
| `tests/test_propensity.py` | R-06~R-11 单测 + 仿真覆盖率 | **新建** |
| `tests/test_mediation_evalue.py` | R-12/R-13 单测 | **新建** |
| `tests/test_mr.py` | R-14~R-18 单测 | **新建** |
| `tests/test_msm.py` | R-01~R-05 单测 + 时变混杂仿真 | **新建** |
| `tests/test_aipw_did_cate.py` | R-20~R-25 单测 | **新建** |
| `tests/test_backcompat.py` | 8 个旧导出向后兼容回归测试 | **新建** |

---

## 3. 共享知识（跨文件约定，CRITICAL）

> 工程师批量写代码必须统一遵守。以下每一项都有「单一事实来源」。

### 3.1 共享私有模块 `_utils.py` 的完整函数清单与签名（单一事实来源）

```python
# ========== 类型与校验 ==========
def _as_float_array(x, name: str = "输入") -> np.ndarray:
    """np.asarray(x, dtype=float)，空/NaN/非数值抛 ValueError（中文含 name）。返回至少 1 维。"""

def _check_lengths_equal(arrays: dict, ) -> None:
    """dict[str, np.ndarray]；第一维长度两两一致，不一致抛 ValueError（中文列出所有名字与长度）。"""

def _check_binary(x, name: str = "treatment") -> None:
    """取值必须 ∈ {0,1}，否则 ValueError（中文）。"""

def _check_ps(ps, eps: float = 1e-3) -> np.ndarray:
    """校验 ps ∈ [0,1]，越界自动截断；返回 _clip_ps(ps, eps)。"""

# ========== 数值稳定性 ==========
def _clip_ps(ps, eps: float = 1e-3) -> np.ndarray:
    """np.clip(ps, eps, 1 - eps)，防除零与 log 下溢。eps 为全局默认截断常量。"""

def _trim_weights(weights, trim_quantile: float = 0.95) -> tuple:
    """缩尾 w = np.minimum(w, quantile(w, trim_quantile))。返回 (w_trimmed, n_trimmed, trimmed_mask)。"""

def _ess(weights) -> float:
    """有效样本量 ESS = (Σw)² / Σw²。"""

def _safe_divide(num, den, fill: float = 0.0) -> np.ndarray:
    """|den| < 1e-8 处置为 fill，否则逐元素相除，防除零。"""

def _stabilize_iptw(treatment, ps, target: str = "ATE") -> np.ndarray:
    """稳定化 IPTW：分子 T·p̄+(1-T)(1-p̄)，分母 T·ps+(1-T)(1-ps)；p̄=mean(T)。
    target="ATT" 时处理组权重=1、对照组 ps/(1-ps)。返回 (n,)。"""

# ========== 稳健方差（唯一实现，全包复用） ==========
def _sandwich_se(X, weights, resid, cov_type: str = "HC0") -> np.ndarray:
    """加权回归稳健 SE：bread=(X'WX)^{-1}，meat=X'·diag(w²·resid²)·X（HC0；HC1 乘 n/(n-p)），
    V=bread·meat·bread，返回 sqrt(diag(V)) 形状 (p,)。"""

def _hajek_iptw_se(y, treatment, weights, target: str = "ATE") -> float:
    """Hájek IPTW 影响函数稳健 SE。
    μ1=ΣwTy/ΣwT, μ0=Σw(1-T)y/Σw(1-T)；
    ψ_i = T_i·w_i·(y_i-μ1)/π̄1 - (1-T_i)·w_i·(y_i-μ0)/π̄0，π̄1=ΣwT/n，π̄0=Σw(1-T)/n；
    SE = sqrt(Σψ²/n²)。修复旧版 np.var(w*y)/n 的错误。"""

def _z_to_p(z) -> float:
    """2*(1-Φ(|z|))，下界 1e-300 防 0。"""

def _ci_bounds(effect, se, alpha: float = 0.05) -> tuple:
    """effect ± z_{1-α/2}·se，z=scipy.stats.norm.ppf(1-α/2)。"""

# ========== 平衡性 ==========
def _weighted_smd(X, treatment, weights=None, binary_vars=None) -> np.ndarray:
    """加权 SMD（每协变量）：连续=加权均值差/加权合并标准差；binary_vars 标记二分类走加权比例差。
    weights=None 时退化为未加权 SMD（与旧 smd 行为逐位一致）。返回形状 (p,)。"""

def _check_balance(X, treatment, weights=None, smd_threshold=0.1,
                   core_threshold=0.05, core_mask=None) -> dict:
    """返回 {smd_unweighted, smd_weighted, balanced, failed_vars}。
    core_mask 标记核心混杂（其阈值用 core_threshold，其余 smd_threshold）。"""

# ========== bootstrap ==========
def _bootstrap(fn, *arrays, n_bootstrap: int = 1000, random_state: int = 42) -> np.ndarray:
    """对每个 array 按行（axis=0）有放回重采样，调用 fn(*resampled)，返回 (n_bootstrap,) 估计序列。
    fn 必须只依赖传入数组（闭包内绑定其它参数）。"""

def _percentile_ci(boot, alpha: float = 0.05) -> tuple:
    """百分位 bootstrap CI = (quantile(α/2), quantile(1-α/2))。"""

# ========== 交叉拟合（自 dml.py 下沉，aipw/cate 复用） ==========
def _predict_value(model, X) -> np.ndarray:
    """分类器返回 predict_proba[:,1]，回归器返回 predict。"""

def _cross_fit_predict(model, X, y, n_splits: int = 5, random_state: int = 42) -> np.ndarray:
    """K 折 out-of-fold 预测（sklearn KFold + clone）。"""

# ========== 多重比较 ==========
def _adjust_pvalues(pvals, method: str = "bonferroni") -> np.ndarray:
    """method ∈ {"bonferroni","holm","none"}。"""

# ========== 向后兼容 ==========
class _UnpackableDict(dict):
    """dict 子类：__iter__ 按 unpack_order 产出值，支持 tuple 解包。
    unpack_order 为键名列表，缺省为 dict 插入顺序。"""
    def __init__(self, *args, unpack_order=None, **kwargs): ...
    def __iter__(self): ...
```

### 3.2 数值稳定性约定（全局）

| 约定 | 值 / 规则 |
|------|-----------|
| ps 截断 | `np.clip(ps, eps, 1-eps)`，`eps=1e-3`（可配置） |
| 权重计算 | 先 log-scale 求和再 `np.exp` 防下溢（MSM 各时点权重相乘时用 `np.exp(np.sum(log_w, axis=1))`） |
| 除零保护 | `_safe_divide` 以 `1e-8` 为阈值；SMD 合并方差加 `1e-8` |
| p 值下界 | `1e-300`（`_z_to_p` 统一执行） |
| z 分位 | `scipy.stats.norm.ppf(0.975)` = 1.959964（`_ci_bounds` 统一，不用硬编码 1.96） |
| random_state | 默认 `42`，逐层下传（bootstrap / 交叉拟合 / PSM / PRESSO 抽样 / CATE 拆分） |

### 3.3 向后兼容约束清单（硬约束，逐条落实）

| # | 旧导出 | 旧签名/行为 | 升级后兼容方案 |
|---|--------|------------|---------------|
| 1 | `propensity_score` | `(X, treatment)` | 前 2 参不变，追加 `model=None, random_state=42` |
| 2 | `ipw_estimate` | `(y, treatment, ps, clip=0.05)` 返回 `(ate, (ci_low, ci_high))` tuple | **前 3 参不变**；`clip` 保留为**关键字专属弃用参数**（映射到 ps 截断 eps，触发 `FutureWarning`）；**返回 dict，不兼容 tuple 解包**（见下方结论） |
| 3 | `smd` | `(X, treatment)` | 前 2 参不变，追加 `weights=None, binary_vars=None`；`weights=None` 时数值与旧版逐位一致 |
| 4 | `dml_estimate` | `(y, treatment, X, ...)` 返回 dict | **签名与返回完全不变**，仅内部改 import `_utils` |
| 5 | `mediation_analysis` | `(treatment, mediator, outcome)` 返回 `{total_effect,NDE,NIE,prop_mediated}` | 前 3 参不变，追加 `covariates/binary_outcome/n_bootstrap/random_state`；**旧 4 个键名与值保留**，新增 se/ci/p 键 |
| 6 | `evalue` | `evalue(risk_ratio)` 返回 float | 参数改名 `estimate`，但**保留 `risk_ratio=` 关键字别名**（`demo.py` 依赖）；`ci_lower=None` 时仍返回 `float` |
| 7 | `mr_ivw` | `(beta_gy, se_gy, beta_gx, se_gx)` 返回 `(beta, se)` tuple | 返回 `_UnpackableDict`，`unpack_order=["beta","se"]`，`beta, se = mr_ivw(...)` 仍可用 |
| 8 | `mr_egger` | 同上返回 `(slope, intercept)` tuple | 返回 `_UnpackableDict`，`unpack_order=["beta","intercept"]`，`slope, intercept = mr_egger(...)` 仍可用 |

**关于 `ipw_estimate` 是否兼容 tuple 解包的明确结论：不兼容，返回纯 `dict`。**
理由：① PRD §5 仅要求 `mr_ivw/mr_egger`「返回值由 tuple 扩展为 dict 时保持可 tuple 解包」（其旧 tuple 是扁平的 `(beta,se)`）；② `ipw_estimate` 旧返回是**嵌套 tuple** `(ate, (ci_low, ci_high))`，非自然迭代顺序，用 `_UnpackableDict` 强行兼容会产生 `list(res)` 语义混乱；③ 统一 dict 返回是 PRD §4 的全局契约。迁移方式在 README 与 docstring 写明：
```python
res = ipw_estimate(y, t, ps)          # dict
ate, (lo, hi) = res["effect"], (res["ci_low"], res["ci_high"])
```

### 3.4 输入校验约定

- 所有向量输入一律 `x = _as_float_array(x, name="...")`（pandas/numpy 双输入：`np.asarray` 天然兼容 DataFrame/Series）。
- 长度不一致统一 `_check_lengths_equal({"y": y, "treatment": t, "ps": ps})`，抛 `ValueError`（中文列出变量名与长度）。
- 处理/暴露变量二元性用 `_check_binary`。
- `(n,T)` 纵向数据：接受 numpy `(n,T[,p])` 或 pandas DataFrame（按列顺序展开），`_as_float_array` 统一转 numpy。

### 3.5 结果 dict 键命名规范

| 场景 | 键（严格按此，勿自造别名） |
|------|---------------------------|
| 单效应 | `effect / se / ci_low / ci_high / z / p_value` |
| 多样本系数（MSM history） | `coefficients / se / ci_low / ci_high / p_value / intercept` |
| MR IVW/Egger | `beta / se / ci_low / ci_high / p_value`；Egger 追加 `beta_se / intercept / intercept_se / intercept_p` |
| 中介 | `total_effect / NDE / NIE / prop_mediated` + `se_te / se_nde / se_nie / se_prop` + `ci_low_nde / ci_high_nde / ci_low_nie / ci_high_nie` + `p_nde / p_nie / p_prop` |
| 权重/诊断 | `weights / unstabilized / ess / n_trimmed / trimmed_mask`、`smd_unweighted / smd_weighted / balanced / failed_vars` |
| 顶层编排 `msm_iptw` | `effect / se / ci_low / ci_high / p_value / weights / ess / n_trimmed / weight_summary / balance_table / positivity / contrast / report` |

> 数值一律 `float`/`np.ndarray` 返回，不返回 numpy 标量（统一 `float(...)` 包裹），保证可 JSON 序列化。

---

## 4. 核心数据结构与接口（完整函数签名）

### 4.1 `_utils.py`（见 3.1，此处不重复）

### 4.2 `propensity.py`（R-06~R-11）

```python
def propensity_score(X, treatment, model=None, random_state: int = 42) -> np.ndarray:
    """model=None 用 LogisticRegression(max_iter=1000, random_state=random_state)；
    传入估计器时需具备 predict_proba。返回 (n,) P(T=1|X)。"""

def ipw_weights(treatment, ps, stabilized: bool = False,
                trim_quantile: float = None, target: str = "ATE") -> dict:
    """返回 {weights, unstabilized, ess, n_trimmed, trimmed_mask}。"""

def ipw_estimate(y, treatment, ps, target: str = "ATE", stabilized: bool = False,
                 trim_quantile: float = None, robust_se: bool = True, *,
                 clip: float = None) -> dict:
    """返回 {effect, se, ci_low, ci_high, z, p_value, ess, n_trimmed}。
    robust_se=True 用 _hajek_iptw_se；clip 为弃用关键字（旧 ps 截断阈值）。"""

def smd(X, treatment, weights=None, binary_vars=None) -> np.ndarray:
    """包装 _weighted_smd；weights=None 时与旧版逐位一致。"""

def psm_match(X, treatment, ps=None, caliper: float = 0.2, ratio: int = 1,
              replace: bool = False, random_state: int = 42) -> dict:
    """返回 {matched_treated_idx, matched_control_idx, n_matched, caliper, balance}。"""

def check_overlap(ps, treatment, bins: int = 20, min_count: int = 10) -> dict:
    """返回 {overlap, positivity_violation, bin_counts, min_bin_count}。"""
```

### 4.3 `mediation.py`（R-12）

```python
def mediation_analysis(treatment, mediator, outcome, covariates=None,
                       binary_outcome: bool = False, n_bootstrap: int = 1000,
                       random_state: int = 42) -> dict:
    """covariates 传入时先对 T/M/Y 残差化；binary_outcome=True 走 logistic 乘积法（delta+bootstrap）。
    返回 {total_effect, NDE, NIE, prop_mediated,
          se_te, se_nde, se_nie, se_prop,
          ci_low_nde, ci_high_nde, ci_low_nie, ci_high_nie,
          p_nde, p_nie, p_prop}。"""
```

### 4.4 `evalue.py`（R-13）

```python
def evalue(estimate, ci_lower=None, scale: str = "rr", *,
           risk_ratio=None) -> Union[float, dict]:
    """兼容旧版：ci_lower=None 返回 float（点估计）；否则返回 {evalue, evalue_ci}。
    scale ∈ {"rr","or","hr","smd"}；risk_ratio 为旧关键字别名（弃用）。"""

def evalue_smd(smd, n1=None, n0=None, sd=None) -> float: ...
def evalue_hr(hr, ci_lower=None) -> dict: ...
def evalue_from_ci(ci_lower) -> float: ...
def interpret(evalue_val) -> str: ...
```

### 4.5 `mr.py`（R-14~R-18）

```python
def mr_ivw(beta_gy, se_gy, beta_gx, se_gx) -> _UnpackableDict:
    """unpack_order=["beta","se"]；键 {beta, se, ci_low, ci_high, p_value}。"""

def mr_egger(beta_gy, se_gy, beta_gx, se_gx) -> _UnpackableDict:
    """unpack_order=["beta","intercept"]；键 {beta, beta_se, intercept, intercept_se, intercept_p}。"""

def mr_weighted_median(beta_gy, se_gy, beta_gx, se_gx,
                       n_bootstrap: int = 1000, random_state: int = 42) -> dict:
    """返回 {beta, se, ci_low, ci_high, p_value}。"""

def mr_cochran_q(beta_gy, se_gy, beta_gx, se_gx) -> dict:
    """返回 {Q, df, p_value, I2}。"""

def mr_presso(beta_gy, se_gy, beta_gx, se_gx,
              n_dist: int = 1000, random_state: int = 42) -> dict:
    """近似实现（留一回归 + 标准化残差 + 参考分布）。
    返回 {global_test_p, rss_obs, n_outliers, outlier_idx, beta_corrected, se_corrected}。"""

def mr_leave_one_out(beta_gy, se_gy, beta_gx, se_gx) -> dict:
    """返回 {beta(k,), se(k,), ci_low(k,), ci_high(k,)}。"""

def mr_steiger(beta_gx, se_gx, beta_gy, se_gy, n=None) -> dict:
    """返回 {r2_exposure, r2_outcome, direction_correct, steiger_p}。n=None 时 r2_* 为 NaN，
    direction_correct 退化为 |beta_gx|>|beta_gy| 启发式。"""

def mr_fstat(beta_gx, se_gx, n) -> dict:
    """返回 {f_stat(k,), mean_f, strong_instruments: bool}（F>10 判定）。"""
```

### 4.6 `msm.py`（R-01~R-05，新）

```python
def exposure_histories(T: int) -> list:
    """枚举 2^T 种 0/1 历程元组，如 T=3 → [(0,0,0),...,(1,1,1)]。"""

def compute_iptw_weights(treatment_history, covariates, baseline_covariates=None,
                         stabilized: bool = True, trim_quantile: float = 0.95,
                         eps: float = 1e-3) -> dict:
    """序贯 IPTW：每时点 t 分母=P(A_t|Ā_{t-1}, L̄_{t-1}, V)，分子=P(A_t|Ā_{t-1})。
    返回 {weights(n,), unstabilized_weights(n,), time_weights(n,T),
          ps_history(n,T), n_trimmed, trimmed_mask(n,), ess}。"""

def weighted_msm(outcome, treatment_history, weights, exposure_coding: str = "cumulative",
                 baseline_covariates=None, family: str = "gaussian") -> dict:
    """cumulative → 单斜率（剂量反应）；history → 每时点系数。
    返回 {coefficients, se, ci_low, ci_high, p_value, intercept, cov}（cov 供 contrast 做 delta 法）。"""

def exposure_contrast(msm_result, treatment_history, ref_history=None, alt_history=None,
                      correction: str = "bonferroni") -> dict:
    """默认 ref=全 0、alt=全 1（连续暴露 ref=30 分位、alt=60 分位）。
    返回 {contrast_effect, se, ci_low, ci_high, p_value, p_adjusted, ref_history, alt_history}。"""

def all_exposure_contrasts(msm_result, treatment_history, correction: str = "bonferroni") -> dict:
    """辅助：枚举所有历程对（含内置默认对），多重比较校正。返回 {contrasts(list of dict), correction}。"""

def check_positivity(treatment_history, covariates=None, min_prop: float = 0.01) -> dict:
    """返回 {time_prevalence(T,), min_cell_count, positivity_ok}。"""

def check_balance(covariates, treatment, weights=None, smd_threshold: float = 0.1,
                  core_threshold: float = 0.05, core_confounder_mask=None) -> dict:
    """返回 {smd_unweighted, smd_weighted, balanced, failed_vars}。"""

def ess(weights) -> float:
    """有效样本量 (Σw)²/Σw²（薄封装 _ess，供外部 import）。"""

def msm_iptw(outcome, treatment_history, covariates, baseline_covariates=None,
             stabilized: bool = True, trim_quantile: float = 0.95,
             exposure_coding: str = "cumulative", family: str = "gaussian",
             smd_threshold: float = 0.1, core_smd_threshold: float = 0.05,
             random_state: int = 42) -> dict:
    """高层编排 R-01→R-04。返回 {effect, se, ci_low, ci_high, p_value,
        weights, ess, n_trimmed, weight_summary, balance_table, positivity, contrast, report}。"""
```

### 4.7 `aipw.py`（R-20）、`did.py`（R-21~R-24）、`cate.py`（R-25）

```python
def aipw_estimate(y, treatment, X, outcome_model=None, ps_model=None,
                  target: str = "ATE", cross_fit: bool = True, n_splits: int = 5,
                  random_state: int = 42) -> dict:
    """返回 {effect, se, ci_low, ci_high, z, p_value}。默认 outcome_model=GBM、ps_model=Logistic。"""

def twfe_did(data, y_col, unit_col, time_col, treat_time_col) -> dict:
    """返回 {att, se, ci_low, ci_high, p_value, bacon_decomposition}。"""

def callaway_santanna(data, y_col, unit_col, time_col, treat_time_col,
                      control_type: str = "notyet", random_state: int = 42) -> dict:
    """返回 {group_time_att(dict (g,t)->dict), overall_att(dict), event_study(dict)}。"""

def sun_abraham(data, y_col, unit_col, time_col, treat_time_col) -> dict:
    """返回 {att, se, ci_low, ci_high, p_value, event_study}。"""

def did_diagnostics(data, y_col, unit_col, time_col, treat_time_col) -> dict:
    """返回 {parallel_trend_p, placebo_p, event_study}。"""

def cate_estimate(y, treatment, X, method: str = "x_learner",
                  n_splits: int = 5, random_state: int = 42) -> dict:
    """method ∈ {"s_learner","t_learner","x_learner","honest_forest"}。
    返回 {cate(n,), ate, cate_se(n,), feature_importance(p,), method}。"""
```

### 4.8 模块间依赖（谁 import 谁）

```
_utils.py        （被所有人 import，零依赖）
propensity.py    → _utils
dml.py           → _utils（_predict_value/_cross_fit_predict 改由此来）
mediation.py     → _utils（_bootstrap/_percentile_ci/_z_to_p/_ci_bounds/_as_float_array）
evalue.py        → 纯 math（可选 _as_float_array）
mr.py            → _utils（_UnpackableDict/_z_to_p/_ci_bounds/_bootstrap/_percentile_ci/校验）
msm.py           → _utils（_clip_ps/_trim_weights/_ess/_sandwich_se/_weighted_smd/_check_balance/_adjust_pvalues/校验）
aipw.py          → _utils（_cross_fit_predict/_predict_value/_hajek_iptw_se/_z_to_p/_ci_bounds）+ propensity.propensity_score（默认 ps_model）
did.py           → _utils（_sandwich_se/_z_to_p/_ci_bounds/校验）+ pandas/statsmodels
cate.py          → _utils（_cross_fit_predict/_as_float_array/_z_to_p/_ci_bounds）
```

---

## 5. 任务列表（有序，按实现顺序）

> 共 5 个任务（对齐里程碑：T01=基础设施 M0 → T02=M1 → T03=M2 → T04=M3 → T05=M4 收口）。
> 依赖：T02、T03 仅依赖 T01（**可并行**，与 PRD「M1 与 M2 无强依赖」一致）；T04 依赖 T01+T02；T05 依赖 T02/T03/T04。

### T01 · 共享基础设施 `_utils.py` + 版本号 + 测试骨架（M0，P0）

- **任务 ID**：T01
- **涉及文件**：`medcausal/_utils.py`（新）、`pyproject.toml`（改：version=0.2.0、description/keywords）、`tests/_simdata.py`（新）、`tests/conftest.py`（新）、`tests/test_utils.py`（新）
- **要实现**：§3.1 中 `_utils.py` 全部 18 个函数 + `_UnpackableDict`；`_simdata.py` 提供 5 个已知真值 DGP（见下）；pyproject 版本号。
- **依赖**：无
- **验收要点**：
  - `_ess` 与手算 `(Σw)²/Σw²` 一致；`_clip_ps` 后值域 ∈ [eps,1-eps]；
  - `_hajek_iptw_se` 在仿真中（DGP-1）95%CI 覆盖率 90%–98%，且与旧 `np.var(w*y)/n` 数值显著不同；
  - `_sandwich_se` 与 `statsmodels` WLS HC0 在仿真中误差 <5%；
  - `_UnpackableDict(beta=1, se=2, unpack_order=["beta","se"])` 可 `a,b = d` 且 `d["se"]==2`；
  - `ruff` 零告警、`pytest tests/test_utils.py` 通过。
- **测试切入点**：`_sandwich_se/_hajek_iptw_se` 用 DGP-1（线性同方差，ATE 真值 2.0）跑 500 次 Monte Carlo 验证覆盖率与偏差。

### T02 · 升级 4 个既有模块（M1，P0）—— propensity + mediation + evalue + mr（+ dml 改 import）

- **任务 ID**：T02
- **涉及文件**：`medcausal/propensity.py`、`medcausal/mediation.py`、`medcausal/evalue.py`、`medcausal/mr.py`、`medcausal/dml.py`、`tests/test_propensity.py`、`tests/test_mediation_evalue.py`、`tests/test_mr.py`
- **要实现（函数 → 需求）**：
  - propensity：`propensity_score/ipw_weights/ipw_estimate/smd/psm_match/check_overlap` → R-06~R-11
  - mediation：`mediation_analysis`（bootstrap/协变量/二值）→ R-12
  - evalue：`evalue/evalue_smd/evalue_hr/evalue_from_ci/interpret` → R-13
  - mr：`mr_ivw/mr_egger/mr_weighted_median/mr_cochran_q/mr_presso/mr_leave_one_out/mr_steiger/mr_fstat` → R-14~R-18
  - dml：内部 `_predict/_cross_fit_predict` 改为 `from medcausal._utils import _predict_value, _cross_fit_predict`（签名/返回不变）
- **依赖**：T01
- **验收要点**：
  - `ipw_estimate` 返回 dict 且 `effect` 在仿真中偏差 <10%、覆盖率 90%–98%；`clip=` 关键字触发 FutureWarning 仍可用；
  - `smd` 加权后核心混杂 <0.05；`psm_match` 匹配后 SMD<0.1，无卡钳内匹配时 warning；
  - `mediation_analysis` 旧 4 键保留、bootstrap CI 覆盖真值；`evalue(risk_ratio=1.5)` 仍返回 float；
  - `mr_ivw`/`mr_egger` 可 tuple 解包；`mr_weighted_median` 在 >50% 有效 IV 仿真偏差 <10%；`mr_cochran_q` 无多效性 p≥0.05、多效性 p<0.05；`mr_presso` 能识别注入离群 IV；`mr_fstat` 输出 F>10 判定。
- **测试切入点**：DGP-2（PSM/IPTW，混杂强度可调）、DGP-3（中介 a=1.5,b=0.8 真值）、DGP-4（MR k=10 IV，注入 2 个多效性离群）。

### T03 · 新增 `msm.py` 纵向 MSM + 序贯 IPTW（M2，P0）

- **任务 ID**：T03
- **涉及文件**：`medcausal/msm.py`（新）、`tests/test_msm.py`（新）
- **要实现（函数 → 需求）**：§4.6 全部 8 函数 → R-01~R-05
- **依赖**：T01（复用 `_clip_ps/_trim_weights/_ess/_sandwich_se/_weighted_smd/_check_balance/_adjust_pvalues`）
- **验收要点**：
  - `compute_iptw_weights` 对 T 个时点返回 `(n,T)` 分时点权重 + `(n,)` 总权重；稳定化后均值≈1、最大值下降；缩尾后 `max(weights) ≤ quantile(trim_quantile)`；
  - `weighted_msm` `cumulative` 返回单斜率、`history` 返回 T 个系数；SE 与 statsmodels GEE/GLM 稳健 SE 误差 <5%；
  - `exposure_histories(3)` 返回 8 元组；`exposure_contrast` 默认全暴露 vs 全不暴露 + 校正 p；
  - `check_positivity` 阈值 1%、`check_balance` 核心 <0.05/其余 <0.1、`ess` 与手算一致；
  - `msm_iptw` 顶层 dict 含 §3.5 全部键，对含时变混杂仿真偏差 <10%。
- **测试切入点**：DGP-5（3 时点时变混杂，真值=全程暴露 vs 全程不暴露的 MSM 系数），校验偏差/覆盖率 + 权重诊断。

### T04 · 新增 `aipw.py` + `did.py` + `cate.py`（M3，P1）

- **任务 ID**：T04
- **涉及文件**：`medcausal/aipw.py`（新）、`medcausal/did.py`（新）、`medcausal/cate.py`（新）、`tests/test_aipw_did_cate.py`（新）
- **要实现（函数 → 需求）**：§4.7 全部 → R-20~R-25
- **依赖**：T01（`_cross_fit_predict` 等）、T02（`propensity_score` 作 aipw 默认 ps_model）
- **验收要点**：
  - `aipw_estimate` 结局/PS 仅一个正确时仍一致（偏差 <10%），双正确时覆盖率 90%–98%；
  - `twfe_did` 含 Bacon 分解表；`callaway_santanna` 返回 group-time ATT + overall + event study + 同时置信带；`sun_abraham` 与 CS 偏差 <5%；
  - `did_diagnostics` 输出平行趋势 p、安慰剂 p、事件研究序列（数据供画图，不依赖绘图库）；
  - `cate_estimate` 对含异质性处理效应仿真，CATE 与真值相关 >0.7。
- **测试切入点**：DGP-6（交错 DiD：3 组、处理时点错开、无预期效应的动态效应真值）；DGP-7（CATE 异质性：X 分两亚组、效应 1 vs 3）。

### T05 · 统一导出 + demo + README + 向后兼容回归（M4 收口，P0）

- **任务 ID**：T05
- **涉及文件**：`medcausal/__init__.py`、`medcausal/demo.py`、`README.md`、`tests/test_backcompat.py`
- **要实现（→ 需求）**：R-19 + 非功能需求（可复现/文档/演示/ruff/覆盖率）
- **依赖**：T02、T03、T04
- **验收要点**：
  - `__init__.py` 旧 8 导出不变，新增导出（`ipw_weights/psm_match/check_overlap/evalue_smd/evalue_hr/evalue_from_ci/mr_weighted_median/mr_cochran_q/mr_presso/mr_leave_one_out/mr_steiger/mr_fstat/msm_iptw/compute_iptw_weights/weighted_msm/exposure_contrast/aipw_estimate/twfe_did/callaway_santanna/sun_abraham/did_diagnostics/cate_estimate`）全部可 `from medcausal import xxx`；
  - `import medcausal` 不触发任何新重依赖（`sys.modules` 断言无 econml/grf/rpy2）；
  - `python -m medcausal.demo` 跑通全部 P0/P1 模块并打印可读结果，连续两次输出逐位一致；
  - `tests/test_backcompat.py` 覆盖 §3.3 的 8 条兼容约束；`ruff` 零告警；P0 模块覆盖率 ≥90%。
- **测试切入点**：`test_backcompat.py` 逐条断言旧签名/旧返回值语义；`demo()` 二次调用 diff 一致性。

---

## 6. 依赖包列表（确认零新依赖）

| 库 | 用途（具体函数） | 状态 |
|----|-----------------|------|
| `numpy` | 所有矩阵/向量运算、闭式估计、bootstrap 重采样 | 已有 |
| `scipy.stats` | `norm`（z→p、CI、PRESSO 参考分布、bootstrap 分位）、`chi2`（Cochran Q） | 已有 |
| `scikit-learn` | `LogisticRegression`（PS/中介二值/MSM 分子分母）、`LinearRegression`（中介）、`GradientBoostingRegressor`（DML/AIPW/CATE）、`RandomForestRegressor`/`ExtraTreesRegressor`（CATE 诚实森林）、`KFold`（交叉拟合）、`NearestNeighbors`（PSM） | 已有 |
| `statsmodels` | `GLM`（MSM binomial、TWFE 参考）、`OLS`（DiD）、与手写 sandwich SE 交叉校验 | 已有 |
| `pandas` | `did.py` 的 DataFrame 输入与分组（`groupby`）；其余模块经 `np.asarray` 天然兼容 | 已有 |

> **结论：零新依赖。** CATE 用 sklearn 自实现；MR-PRESSO 近似实现；均不引入 econml/grf/rpy2。`pandas/statsmodels` 仅在具体模块内 import，不污染 `import medcausal` 顶层。

---

## 7. 待明确事项（需主理人拍板，尽量少）

1. **`ipw_estimate` 旧第 4 位置参数 `clip` 的位置传参破坏**：旧代码 `ipw_estimate(y, t, ps, 0.05)`（位置传 float）在新签名下会被误读为 `target`。我采用「前 3 参不变 + `clip` 仅关键字保留并弃用」的最小破坏方案。**若要求 100% 不破坏旧位置调用，需额外做 `target` 类型嗅探（`isinstance(target, float)` 时视作 clip），我判断属过度工程，建议接受此破坏。**
2. **`evalue` 的 `risk_ratio=` 关键字别名**：现有 `demo.py` 调用 `evalue(risk_ratio=1.5)`，我决定保留该别名（弃用告警）。若无异议按此落地。
3. **`weighted_msm` 额外返回 `cov` 协方差矩阵**：`exposure_contrast` 的 delta 法 SE 需要完整 `cov`。我将其作为**文档化扩展键**加入 `weighted_msm` 返回（PRD §4.1 未列）。若坚持严格对齐 PRD 返回键，则需另起私有函数 `_weighted_msm_cov`。
4. **`mr_steiger` 的 `n=None` 降级**：`n` 缺失时 `r2_exposure/r2_outcome` 无法换算，我设计为 `n=None` 时返回 `NaN` 且方向判断退化为 `|beta_gx|>|beta_gy|` 启发式（docstring 明示）。是否可接受，或强制要求 `n` 必填？
5. **CATE 诚实森林「简化」边界**：采用「半样本拆分 + sklearn 树」近似诚实（训练/预测集分离保证诚实性，但非逐叶诚实分裂）。与团队已拍板一致，此处仅作记录。

> 以上第 1、3、4 点为新增歧义；第 2、5 点为既有拍板的落地确认。其余（连续暴露 60/30 分位、bootstrap 默认 1000、DiD 不含 Borusyak、MR-PRESSO 近似）已按主理人拍板执行。

---

## 附：mermaid 图（内嵌）

### 类图（模块即类，方法为公开 API，箭头为 import 依赖）

```mermaid
classDiagram
    class _utils {
        +_as_float_array(x, name) ndarray
        +_check_lengths_equal(arrays) None
        +_check_binary(x, name) None
        +_clip_ps(ps, eps) ndarray
        +_trim_weights(w, q) tuple
        +_ess(weights) float
        +_safe_divide(num, den) ndarray
        +_stabilize_iptw(t, ps, target) ndarray
        +_sandwich_se(X, w, resid) ndarray
        +_hajek_iptw_se(y, t, w, target) float
        +_z_to_p(z) float
        +_ci_bounds(e, se) tuple
        +_weighted_smd(X, t, w, bin) ndarray
        +_check_balance(X, t, w) dict
        +_bootstrap(fn, arrays) ndarray
        +_percentile_ci(boot) tuple
        +_cross_fit_predict(model, X, y) ndarray
        +_predict_value(model, X) ndarray
        +_adjust_pvalues(p, method) ndarray
        +_UnpackableDict
    }
    class propensity {
        +propensity_score(X, t, model, rs)
        +ipw_weights(t, ps, stab, trim, target)
        +ipw_estimate(y, t, ps, target, ...)
        +smd(X, t, weights, bin)
        +psm_match(X, t, ps, caliper, ...)
        +check_overlap(ps, t, bins, min)
    }
    class msm {
        +exposure_histories(T)
        +compute_iptw_weights(...)
        +weighted_msm(...)
        +exposure_contrast(...)
        +all_exposure_contrasts(...)
        +check_positivity(...)
        +check_balance(...)
        +ess(w)
        +msm_iptw(...)
    }
    class mediation { +mediation_analysis(...) }
    class mr {
        +mr_ivw() +mr_egger() +mr_weighted_median()
        +mr_cochran_q() +mr_presso() +mr_leave_one_out()
        +mr_steiger() +mr_fstat()
    }
    class evalue { +evalue() +evalue_smd() +evalue_hr() +evalue_from_ci() +interpret() }
    class dml { +dml_estimate() }
    class aipw { +aipw_estimate() }
    class did { +twfe_did() +callaway_santanna() +sun_abraham() +did_diagnostics() }
    class cate { +cate_estimate() }

    propensity ..> _utils
    msm ..> _utils
    mediation ..> _utils
    mr ..> _utils
    dml ..> _utils
    aipw ..> _utils
    aipw ..> propensity
    did ..> _utils
    cate ..> _utils
```

### 时序图（`msm_iptw` 高层编排主流程）

```mermaid
sequenceDiagram
    participant U as msm_iptw
    participant P as check_positivity
    participant W as compute_iptw_weights
    participant B as check_balance
    participant M as weighted_msm
    participant C as exposure_contrast
    participant UTL as _utils

    U->>P: check_positivity(A, L, min_prop=0.01)
    P-->>U: positivity{time_prevalence, positivity_ok}
    U->>W: compute_iptw_weights(A, L, V, stabilized, trim)
    W->>UTL: _clip_ps / _trim_weights / _ess
    W-->>U: weights, time_weights, ps_history, ess, n_trimmed
    U->>B: check_balance(L, A, weights)
    B->>UTL: _weighted_smd
    B-->>U: balance_table{smd_unweighted, smd_weighted, balanced}
    U->>M: weighted_msm(y, A, weights, coding, family)
    M->>UTL: _sandwich_se
    M-->>U: msm_result{coef, se, ci, p, cov}
    U->>C: exposure_contrast(msm_result, A)
    C->>UTL: _adjust_pvalues
    C-->>U: contrast{effect, se, ci, p_adjusted}
    U-->>U: 组装 dict + report 字符串
```

### 任务依赖图

```mermaid
graph TD
    T01[T01 基础设施 _utils + pyproject + 测试骨架] --> T02[T02 升级 propensity/mediation/evalue/mr/dml]
    T01 --> T03[T03 新增 msm.py 纵向MSM+IPTW]
    T02 --> T04[T04 新增 aipw/did/cate]
    T01 --> T04
    T02 --> T05[T05 收口 __init__/demo/README/向后兼容]
    T03 --> T05
    T04 --> T05
```
