# medcausal — 因果推断模块

> 对应资产库第二十三、四十五、六十一、六十五章。因果推断方法从"相关"到"因果"的工具层。
> 版本 0.2.0（可发论文程度）。

一次函数调用即可产出「效应量 + 标准误 + 95%CI + p 值 + 全套诊断（平衡性/正性/敏感度）」，
可直接写进 SCI 论文三线表。所有含随机性的函数暴露 `random_state`（默认 42），可复现。

## 模块

| 模块 | 功能 | 需求 |
|------|------|------|
| `msm.py` | 纵向边际结构模型 + 序贯 IPTW（分时点权重/稳定化/缩尾/ESS/正性/平衡性/历程对比） | R-01~R-05 |
| `propensity.py` | 倾向得分、IPTW（修复方差）、加权 SMD、PSM 匹配、重叠诊断 | R-06~R-11 |
| `mediation.py` | 因果中介（bootstrap SE/CI、协变量调整、二值结局） | R-12 |
| `evalue.py` | E-value 敏感度（RR/OR/HR/SMD/CI 版） | R-13 |
| `mr.py` | 孟德尔随机化七件套（IVW/Egger/加权中位数/Q/PRESSO/LOO/Steiger/F） | R-14~R-18 |
| `dml.py` | DML 双重机器学习（Neyman 正交 + 交叉拟合） | — |
| `aipw.py` | AIPW 双重稳健估计（交叉拟合） | R-20 |
| `did.py` | 交错 DiD（TWFE+Bacon / Callaway–Sant'Anna / Sun–Abraham / 诊断） | R-21~R-24 |
| `cate.py` | CATE 异质性（S/T/X-learner + 简化诚实森林） | R-25 |
| `demo.py` | 端到端演示（全模块） | — |

## 快速开始

```python
from medcausal.demo import demo
demo()
```

或命令行：

```bash
python -m medcausal.demo
```

连续运行两次输出逐位一致（可复现）。

## 核心 API

### 倾向得分 / IPTW（propensity）

```python
from medcausal import propensity_score, ipw_weights, ipw_estimate, smd, psm_match, check_overlap

ps = propensity_score(X, treatment)            # 默认 logistic，可传自定义 sklearn 模型
res = ipw_estimate(y, treatment, ps)           # dict: effect/se/ci_low/ci_high/z/p_value/ess
w = ipw_weights(treatment, ps, stabilized=True)  # weights/ess/n_trimmed/trimmed_mask
s = smd(X, treatment, weights=w["weights"])    # 加权 SMD（<0.1 均衡）
m = psm_match(X, treatment, ps=ps, caliper=0.2)
o = check_overlap(ps, treatment)
```

> 旧版 `ipw_estimate(y, t, ps)` 返回嵌套 tuple `(ate, (lo, hi))`，现改为纯 dict，迁移：
> `ate, (lo, hi) = res["effect"], (res["ci_low"], res["ci_high"])`。旧 `clip=` 关键字保留（弃用）。

### 纵向 MSM + 序贯 IPTW（msm）

```python
from medcausal import msm_iptw, compute_iptw_weights, weighted_msm, exposure_contrast

# treatment_history: (n, T) 0/1；covariates: (n, T, p) 时变混杂
res = msm_iptw(outcome, treatment_history, covariates, baseline_covariates=V)
res["effect"], res["se"], res["contrast"], res["balance_table"], res["report"]
```

### AIPW / DiD / CATE

```python
from medcausal import aipw_estimate, twfe_did, callaway_santanna, sun_abraham, did_diagnostics, cate_estimate

aipw_estimate(y, treatment, X, cross_fit=True)                 # 双重稳健
twfe_did(df, "y", "unit", "time", "treat_time")                # TWFE + Bacon 分解
callaway_santanna(df, "y", "unit", "time", "treat_time")       # 分组-时期 ATT + 事件研究
sun_abraham(df, "y", "unit", "time", "treat_time")             # 交互加权
did_diagnostics(df, "y", "unit", "time", "treat_time")         # 平行趋势/安慰剂
cate_estimate(y, treatment, X, method="x_learner")             # S/T/X-learner + 诚实森林
```

### 中介 / E-value / MR

```python
from medcausal import mediation_analysis, evalue, evalue_smd, mr_ivw, mr_egger, mr_presso, mr_fstat

mediation_analysis(treatment, mediator, outcome, n_bootstrap=1000)
evalue(1.5)                     # float；evalue(1.5, ci_lower=1.2) -> {"evalue","evalue_ci"}
beta, se = mr_ivw(beta_gy, se_gy, beta_gx, se_gx)   # 仍可 tuple 解包
slope, intercept = mr_egger(beta_gy, se_gy, beta_gx, se_gx)
mr_presso(beta_gy, se_gy, beta_gx, se_gx)           # 近似实现
```

## 完整 API 表

| 函数 | 说明 |
|------|------|
| `propensity_score(X, t, model=None, random_state=42)` | 倾向得分 P(T=1\|X) |
| `ipw_weights(t, ps, stabilized, trim_quantile, target)` | IPTW 权重 + ESS + 缩尾 |
| `ipw_estimate(y, t, ps, target, stabilized, trim_quantile, robust_se)` | IPTW 因果效应（Hájek 稳健 SE） |
| `smd(X, t, weights, binary_vars)` | 标准化均差（加权支持） |
| `psm_match(X, t, ps, caliper, ratio, replace)` | 最近邻匹配 |
| `check_overlap(ps, t, bins, min_count)` | 重叠/正性诊断 |
| `mediation_analysis(t, m, y, covariates, binary_outcome, n_bootstrap)` | 因果中介 |
| `evalue(estimate, ci_lower, scale)` | E-value |
| `evalue_smd(smd)` / `evalue_hr(hr)` / `evalue_from_ci(lo)` | E-value 变体 |
| `mr_ivw` / `mr_egger` / `mr_weighted_median` | MR 主方法 |
| `mr_cochran_q` / `mr_presso` / `mr_leave_one_out` / `mr_steiger` / `mr_fstat` | MR 敏感度/诊断 |
| `dml_estimate(y, t, X, model_y, model_t, n_splits)` | 双重机器学习 |
| `exposure_histories(T)` / `compute_iptw_weights` / `weighted_msm` | MSM 组件 |
| `exposure_contrast` / `all_exposure_contrasts` | 暴露历程对比 + 多重比较 |
| `check_positivity` / `check_balance` / `ess` | 识别假设诊断 |
| `msm_iptw(outcome, A, L, ...)` | 纵向 MSM 高层编排 |
| `aipw_estimate(y, t, X, ...)` | AIPW 双重稳健 |
| `twfe_did` / `callaway_santanna` / `sun_abraham` / `did_diagnostics` | 交错 DiD |
| `cate_estimate(y, t, X, method)` | CATE 异质性 |

## 向后兼容

- 旧 8 个导出（`propensity_score / ipw_estimate / smd / dml_estimate / mediation_analysis /
  evalue / mr_ivw / mr_egger`）函数签名首部参数不变。
- `mr_ivw` / `mr_egger` 返回可 tuple 解包的 dict 子类（`beta, se = mr_ivw(...)` 仍可用）。
- `evalue(risk_ratio=1.5)` 旧关键字别名保留（弃用告警）。
- `ipw_estimate` 旧 `clip=` 保留为关键字专属弃用参数；返回值由嵌套 tuple 改为纯 dict。

## 依赖

numpy / scipy / scikit-learn 为核心路径；pandas（仅 did 的 DataFrame 输入）与
statsmodels（仅 MSM binomial 交叉校验）在模块内按需局部 import。
**零新重依赖**：不引入 econml / grf / rpy2。

## 测试

```bash
PYTHONPATH=. python -m pytest tests/ -q
```
