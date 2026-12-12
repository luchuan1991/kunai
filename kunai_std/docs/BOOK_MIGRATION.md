# 两本方法学专著 → kunai_std 落地映射

> 覆盖：《临床预测模型构建方法学（压缩版）》24 章 + 《R语言医学数据分析实战》14 章。
> 原则：**不新开"复现"包**，所有方法落到已有组件（`stats` 为主，`ml/dl/radiomics/agent`
> 各司其职），统一 `Result` 产物（`tables/ figures/ metrics.json summary.md`），
> 统一 CLI（`kunai-std stats <动作>`），并有已知真值测试（`tests/test_books.py`）。
>
> 版本：2026-11-22 · 统计能力 50+ 项（当前 51，含并行新增的量表/混合模型等）· 本次新增/扩展 19 个模块

---

## 1. 总览

```mermaid
flowchart LR
    A["临床预测模型方法学<br/>24 章"] --> S["kunai_std.stats"]
    B["R 语言医学数据分析实战<br/>14 章"] --> S
    S --> C1["建模与筛选<br/>logit/ols/cox/multinom<br/>penalized/vselect/poisson"]
    S --> C2["评价与验证<br/>prediction/calibration<br/>nri_idi/survpred/competing"]
    S --> C3["多变量方法<br/>cluster/discriminant<br/>dimreduce/scale"]
    S --> C4["数据与呈现<br/>missing/dataops/diagnostic/viz"]
    C1 & C2 & C3 & C4 --> R["统一 Result<br/>runs/RUN_ID/"]
    R --> CLI["kunai-std stats ..."]
```

**判断迁移是否成功，只看三条**：

1. `kunai-std list` 里能看到对应能力（本次新增的 19 项 stats 能力全部 ✓）；
2. `kunai-std stats <动作> --data 数据.csv ...` 能产出表 + 图 + `summary.md`；
3. `pytest kunai_std/tests/test_books.py` 的 19 个已知真值测试全部通过。

---

## 2. 《临床预测模型构建方法学》章节映射

| 章 | 内容 | 落点（Python） | CLI | 状态 |
|----|------|----------------|-----|------|
| 1 | 预测模型理论与实践（TRIPOD） | 本文 §5 自检清单 | — | 文档化 |
| 2 | 多因素变量筛选原则 | `variable_selection`（单因素→VIF→逐步 AIC→LASSO） | `stats vselect` | 新增 |
| 3 | Logistic 回归 + 列线图 | `logit`、`nomogram` | `stats logit` / `stats nomogram` | 已有 |
| 4 | Cox 回归 + 列线图 | `survival_analysis`、`nomogram_cox` | `stats survival` / `stats nomogram_ex --time --event` | 扩展 |
| 5 | Logistic C-statistic | `prediction_model`（AUC + Bootstrap CI） | `stats predict` | 已有 |
| 6 | Cox C-index | `c_index`（Harrell + Bootstrap CI） | `stats surveval` | 新增 |
| 7 | NRI（分类/连续） | `nri_binary`、`nri_idi` | `stats nri` | 新增 |
| 8 | IDI | `nri_binary`（IDI 分量）、`nri_idi` | `stats nri` | 新增 |
| 9 | 二分类 DCA | `prediction_model`（净获益曲线） | `stats predict` | 已有 |
| 10 | 生存 DCA | `survival_dca`、`survival_prediction` | `stats surveval` | 新增 |
| 11 | Logistic 外部验证 + HL 检验 | `calibration_binary`、`hosmer_lemeshow` | `stats calibration` | 新增 |
| 12 | Cox 校准（pec 思路） | `calibration_survival`、`brier_survival` | `stats surveval` | 新增 |
| 13 | Fine-Gray 与竞争风险 | `cif_estimate`、`finegray_fit`、`competing_risk` | `stats competing` | 新增 |
| 14 | 竞争风险列线图 | `competing_risk`（CIF 列线图 + 映射表） | `stats competing` | 新增 |
| 15 | 异常值 + 缺失值 | `detect_outliers`、`missing_report`、`impute_mice`、`impute_and_pool` | `stats missing --mode ...` / `stats outlier` | 新增 |
| 16 | 岭回归与 LASSO | `penalized_regression`（线性/Logistic/Cox，CV 选 λ） | `stats penalized` | 新增 |
| 17 | 多分类 Logistic | `multinom`（RRR + 混淆矩阵） | `stats multinom` | 新增 |
| 18 | 增强列线图 nomogramEx / Formula | `nomogram_ex`（逐水平得分 + 公式 + 映射表） | `stats nomogram_ex` | 新增 |
| 19–24 | 模型评价、多中心、机遇与展望 | §5 自检清单 + 解读文字 | — | 文档化 |

**关键口径**

- C-statistic == AUC；本包统一用秩统计量（Mann–Whitney），Cox 的 C-index 用 Harrell 可比对子。
- NRI = NRI病例 + NRI对照；连续 NRI 不设分层（与 `nricens` 的 cut=0 同义），必须报 Bootstrap CI。
- 生存 NRI/DCA 的删失用 KM 逆概率加权（IPW），不是简单删掉删失者。
- Fine-Gray 的竞争事件**不能**当删失；CIF 用 Aalen–Johansen，sHR 用加权偏似然（Breslow 基线）。
- 校准斜率在训练集自评常 <1，外部验证才以 1 为目标。

---

## 3. 《R语言医学数据分析实战》章节映射

| 章 | 内容 | 落点（Python） | CLI | 状态 |
|----|------|----------------|-----|------|
| 1 | R 语言与数据结构 | `read_table`、`data_profile` | `stats dataops --op profile` | 已有/扩展 |
| 2 | 创建数据集 | `data_profile`、`frequency_table` | `stats dataops --op freq` | 扩展 |
| 3 | 数据框操作（排序/筛选/合并/重编码） | `dataops` 系列（`reshape_long/wide`、`cut_column`、`aggregate_by`、`filter_rows`、`duplicates`） | `stats dataops --op ...` | 新增 |
| 4 | 数据可视化（ggplot2） | `viz`（hist/box/violin/bar±SE/scatter+fit/line/corr/qq/ecdf/paired） | `stats viz --kind ...` | 新增 |
| 5 | 基本统计分析 | `describe_data`、`batch_compare`、`hypothesis_test`、`corr_matrix` | `stats describe/batch/test/corr` | 已有 |
| 6 | 线性回归 | `ols`、`linear_adjusted` | `stats ols` / `stats linear_adjust` | 已有 |
| 7 | Logistic 回归 | `logit`、`logistic_adjusted` | `stats logit` | 已有 |
| 8 | Poisson 回归（含过离散） | `poisson_regression`（Poisson / 负二项，offset） | `stats poisson` | 新增 |
| 9 | 生存分析 | `survival_analysis`、`nelson_aalen`、`life_table`、`c_index` | `stats survival` / `stats lifetable` / `stats surveval` | 扩展 |
| 10 | 聚类分析 | `cluster_analysis`（Ward / K-means / PAM + 轮廓系数） | `stats cluster` | 新增 |
| 11 | 判别分析 | `discriminant_analysis`（LDA / QDA / 朴素贝叶斯 + CV） | `stats discriminant` | 新增 |
| 12 | 主成分与因子分析 | `pca_analysis`；EFA/CFA 统一走 `scale.efa/cfa` | `stats pca --mode pca\|fa` | 新增 |
| 13 | 临床诊断试验评价 | `diagnostic_test`（DeLong AUC、切点、LR±）、`agreement`（Kappa/PABAK/McNemar） | `stats diagnostic` / `stats agreement` | 新增 |
| 14 | Meta 分析 | `meta_analysis`（固定/随机效应、I²、森林图） | `stats meta` | 已有 |

**与 R 的差异（有意为之）**

| R 包 | 本包实现 | 说明 |
|------|---------|------|
| `glmnet` | 近端梯度 + 回溯线搜索 | 同一弹性网目标函数；λ 路径与 CV 口径一致 |
| `mice` | 链式方程 + PMM/正态 + Rubin 合并 | 后验抽样传播插补不确定性 |
| `missForest` | 迭代 PMM（缺 sklearn 时） | 需要随机森林时另装 `scikit-learn`（可选依赖） |
| `pROC`/`ROCR` | DeLong 解析方差 | 与 `pROC::ci.auc(method="delong")` 同式 |
| `cmprsk::crr` | Fine–Gray 加权偏似然 | 竞争事件不删失；Breslow 基线 |
| `cluster::pam` | BUILD + SWAP 简化实现 | k-medoids 目标一致，收敛判据为代价不再下降 |

---

## 4. 命令速查（复制即用）

```bash
# 预测模型三件套
kunai-std stats predict    --data d.csv --y 结局 --prob 预测概率
kunai-std stats calibration --data d.csv --y 结局 --prob 预测概率
kunai-std stats nri        --data d.csv --y 结局 --p-old 旧概率 --p-new 新概率

# 生存与竞争风险
kunai-std stats surveval   --data d.csv --time 随访月 --event 事件 --risk 风险评分 --horizon 36
kunai-std stats competing  --data d.csv --time 随访月 --status 状态 --group 分组 --horizon 36

# 建模与筛选
kunai-std stats penalized  --data d.csv --y 结局 --xs 年龄,性别,CRP --family binomial --alpha 1
kunai-std stats vselect    --data d.csv --y 结局 --xs 年龄,性别,CRP --force-in 年龄
kunai-std stats nomogram_ex --data d.csv --y 结局 --xs 年龄,性别,CRP
kunai-std stats nomogram_ex --data d.csv --xs 年龄,CRP --time 随访月 --event 事件   # Cox 列线图

# R 书对应能力
kunai-std stats poisson    --data d.csv --y 住院次数 --xs 年龄,CRP --offset 随访人年
kunai-std stats cluster    --data d.csv --vars IL6,CRP,TNF --k 3
kunai-std stats diagnostic --data d.csv --gold 金标准 --test 指标
kunai-std stats missing    --data d.csv --mode impute --y 结局 --xs 年龄,CRP --m 5
```

---

## 5. 模型报告自检（第 1、19–24 章落地形式）

投稿前逐条打勾，缺一项就说明方法学没写全：

1. **研究目的与类型**：开发 / 验证 / 更新？TRIPOD 类型写清楚。
2. **样本与事件数**：EPV（每变量事件数）≥10？报告缺失比例与处理方式。
3. **变量筛选**：单因素阈值、逐步法准则、LASSO 的 λ 规则（1se 优先）；三者不一致的变量要解释。
4. **模型性能**：区分度（AUC/C-index + CI）、校准（斜率/截距/HL/Brier）、临床效用（DCA 阈值区间）。
5. **内部验证**：Bootstrap（≥500 次）或交叉验证；禁止只报回代结果。
6. **外部验证**：独立中心/时间段；报告校准而非仅 AUC。
7. **增量价值**：新增指标必须给 NRI/IDI + CI，并说明临床可操作的新阈值。
8. **竞争风险**：老年/晚期队列若存在竞争事件，必须用 CIF + Fine-Gray，不能 1−KM。
9. **可复现**：`run_id`、随机种子、软件版本、代码/参数附录。
10. **伦理**：去标识化、IRB 批件号；本包 `scan_phi` 可做第一道检查。

---

## 6. R 与 Python 的分工（双引擎）

用户原则：**R 更权威的方法就用 R，不必用 Python 重写**。本库据此把方法分两类：

| 类别 | 方法 | 引擎策略 | 理由 |
|------|------|---------|------|
| R 优先 | 多重插补（mice）、惩罚回归（glmnet）、Fine-Gray（cmprsk::crr） | `--engine auto`：有 R 用 R；无 R 回退 Python，并记录 `metrics.engine` | 这三处 R 的边界处理（PMM donor、λ 路径热启动、crr 方差）是审稿人默认口径 |
| Python 足够 | KM/Cox、Logistic、Poisson、NRI/IDI、DeLong、聚类、PCA、DCA、校准 | 全 Python（R 只用于交叉核对） | 公式确定、无外部状态；零依赖才能在内网裸机跑 |

**用法**

```bash
kunai-std stats penalized --data d.csv --y y --xs 年龄,CRP --engine auto    # 默认
kunai-std stats missing   --data d.csv --mode impute --y y --xs 年龄,CRP --engine r
kunai-std stats competing --data d.csv --time t --status s --covariates 年龄 --engine r
```

**服务器准备（信息科执行一次）**

```r
install.packages(c("mice", "glmnet", "survival", "cmprsk"), repos="https://cloud.r-project.org")
```

Windows 还需把 `C:/Program Files/R/R-4.x.x/bin` 加入 PATH，或设 `KUNAI_RSCRIPT`。
检查：`python -c "from kunai_std.stats.r_backend import r_doctor; print(r_doctor())"`。

**诚实说明**：本次交付的开发机未安装 R，R 分支只做了**引擎契约测试**（可用性探测、
缺包报错、强制/回退逻辑），未做数值实测；Python 分支有 19 项已知真值测试。
R 装好后 `pytest kunai_std/tests/test_rbridge.py` 会自动启用两引擎一致性测试。

**注意**：`engine="auto"` 回退时会在 `metrics.engine` 写 `python`，论文方法学必须
按实际引擎描述（不要写成用了 mice/glmnet）。

---

## 7. 已知边界（明确未做，避免误解）

| 未做 | 原因 | 替代路径 |
|------|------|---------|
| 有序 Logistic（proportional odds） | 本批书未涉及；平行线检验需要额外实现 | 多分类 `multinom` 或二分类拆分，并在限制中说明 |
| 零膨胀 Poisson /  hurdle 模型 | 书只到 Poisson/负二项 | `poisson` 会给出零膨胀提示，必要时分层或两阶段建模 |
| missForest 随机森林插补 | 零依赖原则；sklearn 为可选依赖 | `impute_mice(method="pmm")`；装了 sklearn 可自行替换 |
| R 图形语法 1:1 复刻 | 目标是期刊图而非复刻 ggplot 主题 | `stats viz` 统一 300 dpi/去边框风格 |
| 书中数据与截图 | 版权与数据合规 | 全部用模拟数据做已知真值测试 |

---

## 8. 测试与验真

```bash
pytest kunai_std/tests/test_books.py -q       # 19 项：NRI/IDI、CIF 真值、C-index、
                                             # LASSO 变量恢复、MICE 系数恢复、聚类 ARI 等
pytest kunai_std/tests/test_rbridge.py -q     # 5 项：引擎契约 +（装 R 后）两引擎一致性
python -m kunai_std.tests.run_all             # 无 pytest 环境时的兜底
```

测试不是"跑通即过"，而是拿模拟数据的**已知真值**卡结果：CIF 与解析解误差 <0.04、
LASSO 必须选中真变量、MICE 合并系数与真值误差 <0.25、三群聚类 ARI>0.9。
