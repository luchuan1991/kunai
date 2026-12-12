# medcausal 因果推断包升级 PRD

> 项目：kunai 医学 AI 平台 · `packages/medcausal/`
> 版本目标：`0.1.0`（骨架级）→ `0.2.0`（可发论文程度）
> 文档语言：中文
> 编写：产品经理（许清楚）
> 依据：Stallworthy et al., *Child Development* 2026, 97(2):331–351, DOI 10.1093/chidev/aacaf024（MSM+IPTW）；资产库《医学AI通用技术资产库.md》第 23 / 45 / 61 / 65 章；`docs/modules.md`。

---

## 1. 项目信息

| 项 | 值 |
|----|----|
| 语言 | 中文（文档 / docstring / demo 输出） |
| 编程语言 | Python ≥3.9，numpy 为核心，scipy / pandas / statsmodels / scikit-learn 为已声明的重依赖 |
| 包名 | `medcausal`（已存在，路径 `packages/medcausal/medcausal/`） |
| 构建 | hatchling，`ruff line-length=100` |
| 原始需求 | 把 medcausal 从骨架级升级到可发论文程度：方法学严谨、完整、可复现、可引用，补齐纵向因果（MSM+IPTW）、交错 DiD、AIPW、CATE，并修复/升级现有 5 个模块的统计缺陷 |

---

## 2. 产品定义

### 2.1 产品目标（一句话）

> 让不会写代码的医学研究生/医生，用一次函数调用即可在纵向或横断面观察性数据上，产出「效应量 + 标准误 + 95%CI + p 值 + 全套诊断（平衡性/正性/敏感度）」的、可直接写进 SCI 论文与回复审稿人的因果推断结果。

### 2.2 可衡量成功标准

1. **方法学覆盖**：升级后 `medcausal` 覆盖资产库第 23/45/61/65 章规定的全部 P0 方法（MSM+纵向 IPTW、PSM 四法、AIPW、因果中介、E-value、MR 七件套），且每个估计量在**数值仿真（已知真值）上偏差 < 10%、95%CI 覆盖率落在 90%–98%**。
2. **可复现 / 可引用**：所有含随机性的函数暴露 `random_state`；`python -m medcausal.demo` 一键跑通全部模块；每个效应函数返回的 dict 键值可直接组装论文三线表（无需再手工算 SE/CI/p）。
3. **工程合规**：保持「核心零重依赖（仅 numpy）」边界——`import medcausal` 不触发 scipy/sklearn/statsmodels/pandas 之外的任何新重依赖；`ruff` 零告警（line-length=100）；现有 `__init__.py` 导出 100% 向后兼容（旧函数签名不破坏）；核心模块测试覆盖率 ≥ 90%。

### 2.3 目标用户与用户故事

- **用户画像 A（研究生/规培医生）**：拿到纵向随访队列（如多次随访的暴露史 + 结局），想回答「持续暴露 vs 从未暴露」的因果效应，但分不清时变混杂和中介阻断。
- **用户画像 B（临床医生）**：横断面观察性数据，想做 PSM/IPTW/AIPW 平衡组间混杂，写进论文方法学部分并附平衡性表。
- **用户画像 C（做 MR 的学生）**：有 GWAS 汇总统计量，需要 IVW + 加权中位数 + MR-PRESSO + 留一法 + Steiger + F 统计量整套敏感度分析过审稿。
- **用户画像 D（政策/干预评估研究者）**：干预是分时点逐步实施的（交错处理），想估计动态效应并画事件研究图。

| # | 用户故事（As a… I want… so that…） |
|---|-----------------------------------|
| US-1 | 作为队列随访研究者，我想对纵向暴露历程（如 3 个随访时点的二分类暴露）拟合边际结构模型 MSM，以便估计「全程暴露 vs 全程不暴露」的因果效应并自动获得稳定化权重、ESS 与平衡性诊断。 |
| US-2 | 作为临床医生，我想对横断面数据一键跑 PSM + IPTW + AIPW 并输出加权/匹配后 SMD<0.1 的平衡表，以便在论文方法学部分证明混杂已校正。 |
| US-3 | 作为孟德尔随机化研究者，我想一次拿到 IVW/Egger/加权中位数/MR-PRESSO/留一法/Steiger/F 统计量的完整结果表，以便满足审稿人要求的全部敏感度分析。 |
| US-4 | 作为政策评估研究者，我想对交错实施的干预用 Callaway–Sant'Anna / Sun–Abraham 估计分组-时期 ATT 与事件研究，以便规避传统 TWFE 的负权重偏倚并给出动态效应图。 |
| US-5 | 作为想量化结论稳健性的作者，我想对连续结局/HR 也计算 E-value 并对中介效应给出 bootstrap CI，以便在讨论中回应「未测量混杂」与「中介是否显著」的质疑。 |

---

## 3. 需求池（Requirements Pool）

> 优先级：**P0 = Must have**（本次必须交付）；**P1 = Should have**（本次应交付）；**P2 = Nice to have**（可选/后续）。
> 「依据」列中：`§23/§45/§61/§65` = 资产库章节号；`文章` = Stallworthy 2026（MSM+IPTW）。

### 3.1 P0 — 必须交付

| 编号 | 模块（文件） | 功能 | 依据 | 验收标准（可转测试用例） |
|------|-------------|------|------|------------------------|
| R-01 | `msm.py`（新） | 序贯 IPTW 权重：分时点拟合倾向得分，分母用「当期前全部时不变 + 滞后时变混杂」，分子用「暴露历史」，各时点权重相乘；支持稳定化与 95 分位缩尾 | 文章要点 3/4/5；§45-1 | `compute_iptw_weights()` 对 T 个时点返回 `(n,T)` 分时点权重 + `(n,)` 总权重；稳定化后权重均值≈1、最大值下降；缩尾后 `max(weights) ≤ trim_quantile 分位数`；分母倾向得分含时变混杂、分子仅含暴露历史 |
| R-02 | `msm.py`（新） | 加权 MSM 拟合：结局对暴露历程的加权回归，支持 `exposure_coding ∈ {cumulative, history}`；稳健（sandwich）标准误 | 文章要点 8；§45-1 | `weighted_msm()` 返回 `coefficients/se/ci_low/ci_high/p_value/intercept`；`cumulative` 返回单斜率（剂量-反应），`history` 返回每时点系数（敏感期/时序检验）；SE 用稳健方差（与 statsmodels GEE/GLM 稳健 SE 在仿真中误差 < 5%） |
| R-03 | `msm.py`（新） | 暴露历程对比：枚举历程（3 时点→8 种）、任意两历程对比 + 多重比较校正 | 文章要点 1/8；§45-12 | `exposure_histories(T)` 返回 2^T 个历程元组；`exposure_contrast()` 返回「参照历程 vs 对比历程」的效应差/比 + SE + CI + 校正后 p（默认 Bonferroni/Holm）；默认内置「全暴露 vs 全不暴露」 |
| R-04 | `msm.py`（新） | 识别假设诊断：正性重叠 + 平衡性（加权 SMD）+ ESS + 权重摘要 | 文章要点 6/7/9；§45-2 | `check_positivity()` 返回每时点暴露率 + 最小细胞计数 + `positivity_ok: bool`（阈值默认 1%）；`check_balance()` 返回加权前后 SMD，核心混杂 <0.05、其余 <0.1 判定 `balanced: bool`；`ess()` 返回 `(Σw)²/Σw²` 与 ESS/n |
| R-05 | `msm.py`（新） | 高层编排 `msm_iptw()`：一次调用完成 R-01→R-04，返回结构化结果 + 可打印报告 | 文章全文；§45-1 | 返回 dict 含 `effect/se/ci_low/ci_high/p_value`、`weights/ess/n_trimmed/weight_summary`、`balance_table`、`positivity`、`contrast`、`report`（str）；对已知真值仿真（含时变混杂）偏差 <10% |
| R-06 | `propensity.py`（升级） | 修正 `ipw_estimate` 的**错误方差**（现为 `np.var(w*y)/n`），改用稳健 sandwich/Hájek 方差；支持 ATT/ATE | §45-2 | 返回 `effect/se/ci_low/ci_high/z/p_value/ess/n_trimmed`；`target="ATT"` 时处理组权重=1；SE 在仿真中 95%CI 覆盖率 90%–98% |
| R-07 | `propensity.py`（升级） | 权重工具：稳定化权重 + 缩尾 + ESS | §45-2 | `ipw_weights(treatment, ps, stabilized, trim_quantile)` 返回 `weights/unstabilized/ess/n_trimmed/trimmed_mask`；`ess()` 与手算一致 |
| R-08 | `propensity.py`（升级） | 加权 SMD（原 `smd` 无权重参数） | §45-2 | `smd(X, treatment, weights=None)` 权重缺省时行为与旧版一致（向后兼容）；加权后 SMD 在仿真中下降、核心混杂 <0.05 |
| R-09 | `propensity.py`（升级） | PSM 最近邻匹配（含卡钳 caliper、ratio、是否放回） | §45-2；§23-3 | `psm_match()` 返回 `matched_treated_idx/matched_control_idx/n_matched/caliper/balance`；匹配后 SMD<0.1；无卡钳内匹配时给出警告 |
| R-10 | `propensity.py`（升级） | 重叠/正性诊断 | §45-2；文章要点 9 | `check_overlap(ps, treatment)` 返回 `overlap: bool`、PS 分布分箱统计、`positivity_violation: bool`（最小分箱计数阈值默认 10） |
| R-11 | `propensity.py`（升级） | 倾向得分支持自定义/ML 模型（GBM/随机森林） | §45-3 | `propensity_score(X, treatment, model=None)` 传入 `sklearn` 估计器时可用；默认 logistic 行为与旧版一致 |
| R-12 | `mediation.py`（升级） | 中介分析补 bootstrap SE/CI、协变量调整、二值结局 | §45-8 | `mediation_analysis(treatment, mediator, outcome, covariates=None, binary_outcome=False, n_bootstrap=1000, random_state=42)` 返回 `total_effect/NDE/NIE/prop_mediated` **及其各自 se/ci_low/ci_high/p_value**；`covariates` 传入时先对 T/M/Y 回归残差化；`binary_outcome=True` 走 logistic（乘积法 + delta/bootstrap） |
| R-13 | `evalue.py`（升级） | E-value 补连续结局（SMD）版 + HR 版 + CI 版 | §45-11 | `evalue_smd(smd, n1, n0)`、`evalue_hr(hr)` 返回点估计 E-value；`evalue(estimate, ci_lower=None)` 在给 CI 下界时同时返回点估计与 CI 的 E-value（dict）；`evalue_from_ci` 从 `__init__` 导出 |
| R-14 | `mr.py`（升级） | 加权中位数（docstring 已承诺未实现） | §23-7；§65-3 | `mr_weighted_median()` 返回 `beta/se/ci_low/ci_high/p_value`；仿真中对 >50% 有效 IV 的情形与真值偏差 <10% |
| R-15 | `mr.py`（升级） | Cochran Q 异质性检验 + I² | §65-3 | `mr_cochran_q()` 返回 `Q/df/p_value/I2`；无多效性仿真中 p≥0.05、多效性仿真中 p<0.05 |
| R-16 | `mr.py`（升级） | MR-PRESSO（全局检验 + 离群校正） | §65-3；§23-7 | `mr_presso()` 返回 `global_test_p/rss_obs/n_outliers/outlier_idx/beta_corrected/se_corrected`；含离群 IV 仿真中能识别离群点并校正 |
| R-17 | `mr.py`（升级） | 留一法 + Steiger 方向检验 + F 统计量（工具强度） | §23-6/7；§65-1 | `mr_leave_one_out()` 返回每个 SNP 剔除后的 `beta/se/ci_low/ci_high`（k 行）；`mr_steiger()` 返回 `r2_exposure/r2_outcome/direction_correct: bool/steiger_p`；`mr_fstat(beta_gx, se_gx, n)` 返回 `f_stat/mean_f`，输出 `F>10` 判定 |
| R-18 | `mr.py`（升级） | Egger 补截距 SE + p（原仅返回 slope/intercept） | §23-7 | `mr_egger()` 返回 `beta/beta_se/intercept/intercept_se/intercept_p`，向后兼容（前两元素仍为 slope/intercept） |
| R-19 | `__init__.py`（升级） | 导出新模块 + 保持旧导出 | 工程约束 | 旧 8 个导出不变；新增导出全部可 `from medcausal import xxx`；`import medcausal` 不触发任何新重依赖 |

### 3.2 P1 — 应该交付

| 编号 | 模块（文件） | 功能 | 依据 | 验收标准 |
|------|-------------|------|------|---------|
| R-20 | `aipw.py`（新） | AIPW 双重稳健估计（结局模型 + PS 模型，交叉拟合） | §45-5 | `aipw_estimate(y, treatment, X, outcome_model, ps_model, cross_fit=True, target="ATE")` 返回 `effect/se/ci_low/ci_high/z/p_value`；结局模型或 PS 模型仅一个正确时仍一致（仿真验证偏差 <10%） |
| R-21 | `did.py`（新） | 传统 TWFE + Goodman-Bacon 分解诊断 | §61-1 | `twfe_did(data, y_col, unit_col, time_col, treat_time_col)` 返回 `att/se/ci/p_value` + Bacon 分解表（各 2×2 组的权重与估计） |
| R-22 | `did.py`（新） | Callaway–Sant'Anna 分组-时期 ATT + 事件研究 | §61-2/5 | `callaway_santanna(...)` 返回 `group_time_att`（分组×时期）、`overall_att`、`event_study`（相对时期效应 + 同时置信带）；`control_type ∈ {nevertreated, notyet}` |
| R-23 | `did.py`（新） | Sun–Abraham 交互加权估计量 | §61-3 | `sun_abraham(...)` 返回 `att/se/ci/p_value` + `event_study`；与 CS 在标准仿真中结果一致（偏差 <5%） |
| R-24 | `did.py`（新） | DiD 诊断三件套：平行趋势 + 安慰剂 + 事件研究 | §61-5 | `did_diagnostics(...)` 返回平行趋势检验 p、安慰剂检验 p、事件研究序列；提供画图辅助数据（非绘图依赖） |
| R-25 | `cate.py`（新） | 处理效应异质性 CATE（S-learner/T-learner/X-learner + 简化诚实因果森林） | §23-4；§45-9 | `cate_estimate(y, treatment, X, method="x_learner")` 返回 `cate(n,)/ate/cate_se/feature_importance`；对含异质性处理效应的仿真，CATE 与真值相关 >0.7 |

### 3.3 P2 — 可选交付

| 编号 | 模块（文件） | 功能 | 依据 | 验收标准 |
|------|-------------|------|------|---------|
| R-26 | `tmle.py`（新） | TMLE 目标最大似然（波动函数微调） | §45-6 | `tmle_estimate(y, treatment, X, ...)` 返回 `effect/se/ci/p_value`；与 AIPW 在仿真中一致 |
| R-27 | `gcomp.py`（新） | G-computation / G-estimation（结构嵌套模型） | §45-1 | `g_computation()` / `g_estimation()` 返回 `effect/se/ci/p_value`，支持时变暴露 |
| R-28 | `mr.py`（扩展） | 非线性 MR（分数多项式/剂量-反应） | §65-7 | `mr_nonlinear()` 返回分段/多项式因果曲线估计，标注为前沿方法 |

---

## 4. API 设计概要

> 命名规范：函数 `snake_case`；模块文件 `snake_case.py`。所有效应函数统一返回 `dict`，键统一为 `effect / se / ci_low / ci_high / z / p_value`（MSM/中介等多样本效应为复数键 `coefficients / se / ci_low / ci_high / p_value`）。所有含随机性的函数带 `random_state: int = 42`。

### 4.1 `msm.py`（新）

```python
def exposure_histories(T: int) -> list[tuple]:
    """枚举 T 个二分类时点的 2^T 种暴露历程，如 T=3 → [('h','h','h'), ..., ('l','l','l')]"""

def compute_iptw_weights(
    treatment_history,          # (n, T) 0/1，n=个体，T=时点
    covariates,                 # 时变混杂 (n, T, p)
    baseline_covariates=None,   # 时不变混杂 (n, q)
    stabilized: bool = True,
    trim_quantile: float = 0.95,
    eps: float = 1e-3,          # ps 截断下限，防除零
) -> dict:
    """返回 {weights(n,), unstabilized_weights(n,), time_weights(n,T),
             ps_history(n,T), n_trimmed, trimmed_mask(n,), ess}"""

def weighted_msm(
    outcome,                    # (n,)
    treatment_history,          # (n, T)
    weights,                    # (n,)
    exposure_coding: str = "cumulative",   # "cumulative" | "history"
    baseline_covariates=None,   # 可选额外调整
    family: str = "gaussian",   # "gaussian" | "binomial"
) -> dict:
    """返回 {coefficients(1,) 或 (T,), se, ci_low, ci_high, p_value, intercept}"""

def exposure_contrast(
    msm_result: dict,
    treatment_history,          # 用于取参照/对比历程
    ref_history=None,           # 默认全 0；连续暴露给低参照值
    alt_history=None,           # 默认全 1；连续暴露给高参照值
    correction: str = "bonferroni",   # "bonferroni" | "holm" | "none"
) -> dict:
    """返回 {contrast_effect, se, ci_low, ci_high, p_value, p_adjusted,
             ref_history, alt_history}"""

def check_positivity(
    treatment_history, covariates=None, min_prop: float = 0.01
) -> dict:
    """返回 {time_prevalence(T,), min_cell_count, positivity_ok: bool}"""

def check_balance(
    covariates,                 # (n, p) 或 (n, T, p)
    treatment,                  # (n,) 或 (n, T)
    weights=None,
    smd_threshold: float = 0.1,
    core_threshold: float = 0.05,
    core_confounder_mask=None,  # 标记核心混杂
) -> dict:
    """返回 {smd_unweighted, smd_weighted, balanced: bool, failed_vars}"""

def ess(weights) -> float:
    """有效样本量 (Σw)²/Σw²"""

def msm_iptw(
    outcome, treatment_history, covariates, baseline_covariates=None,
    stabilized=True, trim_quantile=0.95, exposure_coding="cumulative",
    family="gaussian", smd_threshold=0.1, core_smd_threshold=0.05,
    random_state=42,
) -> dict:
    """高层编排。返回 {effect, se, ci_low, ci_high, p_value,
        weights, ess, n_trimmed, weight_summary, balance_table,
        positivity, contrast, report}"""
```

### 4.2 `propensity.py`（升级）

```python
def propensity_score(X, treatment, model=None, random_state=42) -> np.ndarray:
    # 兼容旧签名；model=None 时用 LogisticRegression(max_iter=1000)

def ipw_weights(treatment, ps, stabilized=False, trim_quantile=None,
                target="ATE") -> dict:
    # {weights, unstabilized, ess, n_trimmed, trimmed_mask}

def ipw_estimate(y, treatment, ps, target="ATE", stabilized=False,
                 trim_quantile=None, robust_se=True) -> dict:
    # 兼容旧签名（前 3 参不变）；返回 {effect, se, ci_low, ci_high, z, p_value,
    #   ess, n_trimmed}；修复方差为稳健 sandwich 估计

def smd(X, treatment, weights=None, binary_vars=None) -> np.ndarray:
    # 兼容旧签名；weights 支持加权 SMD；binary_vars 标二分类变量

def psm_match(X, treatment, ps=None, caliper=0.2, ratio=1,
              replace=False, random_state=42) -> dict:
    # {matched_treated_idx, matched_control_idx, n_matched, balance}

def check_overlap(ps, treatment, bins=20, min_count=10) -> dict:
    # {overlap, positivity_violation, bin_counts, min_bin_count}
```

### 4.3 `mediation.py`（升级）

```python
def mediation_analysis(
    treatment, mediator, outcome,
    covariates=None, binary_outcome=False,
    n_bootstrap=1000, random_state=42,
) -> dict:
    # 返回 {total_effect, NDE, NIE, prop_mediated,
    #       se_te, se_nde, se_nie, se_prop,
    #       ci_low_nde, ci_high_nde, ci_low_nie, ci_high_nie,
    #       p_nde, p_nie, p_prop}
```

### 4.4 `evalue.py`（升级）

```python
def evalue(estimate, ci_lower=None, scale="rr") -> dict:
    # 兼容旧版：无 ci_lower 时返回 float（点估计）；给 ci_lower 时返回
    # {evalue, evalue_ci}；scale ∈ {"rr","or","hr","smd"}

def evalue_smd(smd, n1=None, n0=None, sd=None) -> float:
    # 连续结局 E-value（Mathur 等 SMD 转换公式）

def evalue_hr(hr, ci_lower=None) -> dict:

def evalue_from_ci(ci_lower) -> float:   # 保留并导出
def interpret(evalue_val) -> str:         # 保留
```

### 4.5 `mr.py`（升级）

```python
def mr_ivw(beta_gy, se_gy, beta_gx, se_gx) -> dict:
    # 兼容旧版（仍可 tuple 解包）；返回 {beta, se, ci_low, ci_high, p_value}

def mr_egger(beta_gy, se_gy, beta_gx, se_gx) -> dict:
    # {beta, beta_se, intercept, intercept_se, intercept_p}
    # 兼容：tuple 解包前两元素仍为 (slope, intercept)

def mr_weighted_median(beta_gy, se_gy, beta_gx, se_gx,
                       n_bootstrap=1000, random_state=42) -> dict:

def mr_cochran_q(beta_gy, se_gy, beta_gx, se_gx) -> dict:
    # {Q, df, p_value, I2}

def mr_presso(beta_gy, se_gy, beta_gx, se_gx,
              n_dist=1000, random_state=42) -> dict:
    # {global_test_p, rss_obs, n_outliers, outlier_idx, beta_corrected, se_corrected}

def mr_leave_one_out(beta_gy, se_gy, beta_gx, se_gx) -> dict:
    # {beta(k,), se(k,), ci_low(k,), ci_high(k,)}

def mr_steiger(beta_gx, se_gx, beta_gy, se_gy, n=None) -> dict:
    # {r2_exposure, r2_outcome, direction_correct, steiger_p}

def mr_fstat(beta_gx, se_gx, n) -> dict:
    # {f_stat(k,), mean_f}
```

### 4.6 `aipw.py`（新，P1）

```python
def aipw_estimate(y, treatment, X, outcome_model=None, ps_model=None,
                  target="ATE", cross_fit=True, n_splits=5,
                  random_state=42) -> dict:
    # {effect, se, ci_low, ci_high, z, p_value}
```

### 4.7 `did.py`（新，P1）

```python
def twfe_did(data, y_col, unit_col, time_col, treat_time_col) -> dict:
    # {att, se, ci_low, ci_high, p_value, bacon_decomposition}

def callaway_santanna(data, y_col, unit_col, time_col, treat_time_col,
                      control_type="notyet") -> dict:
    # {group_time_att, overall_att, event_study, se, ci}

def sun_abraham(data, y_col, unit_col, time_col, treat_time_col) -> dict:
    # {att, se, ci_low, ci_high, p_value, event_study}

def did_diagnostics(...) -> dict:
    # {parallel_trend_p, placebo_p, event_study}
```

### 4.8 `cate.py`（新，P1）

```python
def cate_estimate(y, treatment, X, method="x_learner",
                  n_splits=5, random_state=42) -> dict:
    # {cate(n,), ate, cate_se, feature_importance, method}
```

---

## 5. 非功能需求

| 类别 | 要求 |
|------|------|
| 依赖边界 | 核心路径保持零重依赖（仅 numpy）；scipy/sklearn/statsmodels/pandas 为既有重依赖，**不得新增** econml/grf/rpy2 等运行时必需依赖。CATE 用 sklearn 自实现（S/T/X-learner + 诚实树），如后续需精确因果森林，作为可选 extra 引入并懒加载。 |
| 可复现 | 所有随机性（bootstrap/交叉拟合/PSM/MR-PRESSO 抽样/模拟）显式暴露 `random_state`，默认 42；demo 运行两次输出逐位一致。 |
| 数值稳定性 | 倾向得分截断到 `[eps, 1-eps]`（eps 默认 1e-3）；权重计算用 log-scale 再 exp 防下溢；除零加 `1e-8` 保护；p 值下界 `1e-300` 防 0。 |
| 向后兼容 | 现有 8 个导出（`propensity_score/ipw_estimate/smd/dml_estimate/mediation_analysis/evalue/mr_ivw/mr_egger`）的函数签名**首部参数不变**，旧调用方式不破坏；`mr_ivw/mr_egger` 返回值由 tuple 扩展为 dict 时保持可 tuple 解包。 |
| 输入契约 | 向量输入统一 `np.asarray(..., dtype=float)` 校验；长度不一致抛 `ValueError`（含明确中文信息）；`(n,T)` 纵向数据支持 numpy 与 pandas DataFrame 两种传入。 |
| 文档/演示 | 每个新模块自带 docstring + `README.md` 章节 + `demo.py` 扩展段；`python -m medcausal.demo` 跑通全部 P0/P1 模块并打印可读结果。 |
| 代码规范 | `ruff line-length=100` 零告警；`pyproject.toml` 版本升至 `0.2.0`，更新 `keywords`/`description`。 |
| 测试 | P0 模块单元测试覆盖 ≥90%；每个验收标准对应至少 1 条 `pytest` 用例（含已知真值仿真）。 |

---

## 6. 待确认问题（Open Questions）

> 已尽量自行假设并注明；以下为需主理人/用户拍板的少数点。

1. **参照历程的默认对比**：MSM 暴露对比默认「全暴露 vs 全不暴露」，连续暴露默认「60 vs 30 分位」参照值（依据文章要点 10）。是否需要用户显式传入自定义参照/对比历程？——**假设**：默认内置常用对比 + 允许 `exposure_contrast(ref_history=..., alt_history=...)` 覆盖，暂不做 GUI。
2. **CATE 因果森林的依赖取舍**：精确因果森林（如 econml/grf）会引入重依赖。**假设**：P1 先用 sklearn 自实现 S/T/X-learner + 简化诚实森林，不引入新依赖；精确因果森林列为 P2 + 可选 extra。是否接受？
3. **MR-PRESSO 实现精度**：MR-PRESSO 的离群分布理论较复杂。**假设**：用「留一回归 + 标准化残差 + 参考分布」做近似实现，docstring 标注「近似实现」；若要求与 R 包 `MR-PRESSO` 完全对齐，需引入额外工作量。
4. **DiD 是否需要 Borusyak 插补估计量**：资产库 §61-4 提到但未列入 P0/P1。**假设**：本期 P1 仅做 TWFE + CS + Sun–Abraham，Borusyak 留待 P2。是否认可？
5. **bootstrap 默认次数**：默认 1000（论文常规），上限可配至 5000。是否需要统一为 5000 以求 CI 更稳？——**假设**：默认 1000、可配，避免 demo/测试过慢。

---

## 7. 交付物与里程碑建议

| 阶段 | 内容 | 对应需求 |
|------|------|---------|
| M1 | 升级 `propensity` + `mediation` + `evalue` + `mr` 五个既有模块（修复方差、补齐统计量） | R-06 ~ R-18 |
| M2 | 新增 `msm.py`（MSM + 纵向 IPTW 全链路） | R-01 ~ R-05 |
| M3 | 新增 `aipw.py`、`did.py`、`cate.py` | R-20 ~ R-25 |
| M4 | 统一导出 + demo + README + 仿真测试 + 版本号 0.2.0 | R-19 + 非功能需求 |

> 说明：M1 与 M2 无强依赖可并行；M3 依赖 M1 的权重/稳健方差基础设施；M4 收口。
