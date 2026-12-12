## 0. 高级版功能对照（Zstats 介绍页逐项）

| 介绍页写的功能 | 本库入口 | 状态 |
|----------------|----------|------|
| 数据整理与缺失数据填补 | `merge_datasets` / `dataops` / `impute_mice`（MICE+Rubin，R `mice` 可选） | ✅ |
| 统计描述、正态性检验 | `describe_data`（Shapiro/Lilliefors/AD/K-S + 三图） | ✅ |
| 几乎所有常见的假设检验方法 | `hypothesis_test`（t/配对/秩和/卡方/Fisher/McNemar/ANOVA+事后/分层/非劣效） | ✅ |
| 批量差异性分析，一键生成三线表 | `batch_compare` / `quant_compare` + `three_line_table` | ✅ |
| 回归分析（先单后多、多模型策略） | `uni_multivar` / `multi_model_strategy` / `adjust_covariates` | ✅ |
| 生存分析（生存曲线、cox 回归） | `survival_analysis` / `cox_adjusted` / `competing_risk`（Fine-Gray） | ✅ |
| 倾向得分匹配 | `psm`（最近邻 + 卡钳 + SMD） | ✅ |
| 倾向得分加权（逆概率加权） | `causal.iptw`（ATE/ATT、ESS、SMD；R `WeightIt` 可选） | ✅ |
| 中介分析 | `mediation_analysis`（Sobel + Bootstrap） | ✅ |
| logistic 预测模型（含 LASSO） | `logistic_regression` / `prediction_model` / `penalized_regression(alpha=1, family="binomial")` | ✅ |
| cox 预测模型（含 LASSO） | `survival_analysis` / `survpred` / `penalized_regression(alpha=1, family="cox")` | ✅ |
| 样本量计算 | `sample_size`（9 类设计） | ✅ |

> LASSO 走 :func:`kunai_std.stats.penalized.penalized_regression`：`alpha=1` 为 LASSO、
> `0` 为岭回归、中间为弹性网；交叉验证选 λ（1se 与 min 两套），输出系数路径、
> 入选变量与（可选）事后重拟合。装了 R 时优先调 `glmnet`，与教材口径一致。

---

## 0.1 一页看懂
# 临床统计 22 项：从 Zstats 迁移到 `kunai_std.stats`

> 目标：把 medsta.cn/software（风暴统计 Zstats）菜单里的 22 个模块，在本地 Python 里**逐项实现**，
> 不依赖 statsmodels / lifelines / R，离线可跑、结果可复现、产物可归档。
> 版本：kunai_std 0.1.0 · 入口：`kunai_std.stats` 与 `kunai-std stats ...`

---

## 0.2 30 秒上手

```bash
# 装好后（或 PYTHONPATH 指向仓库根目录）
kunai-std list                                   # 看到 24 个统计能力（22 个菜单项 + 列线图 + 基线表）
kunai-std stats table1 --data 数据.csv --by 分组        # 基线表
kunai-std stats trend  --data 数据.csv --outcome 结局 --exposure BMI --mode rcs   # RCS 曲线
kunai-std stats --help                                  # 全部子命令

# 一键跑完 22 项演示（合成数据，约 20 秒）
python -m kunai_std.examples.stats22_demo
```

每次分析都落到 `<out>/runs/<时间戳>-<名称>-<hash>/`：

```
metrics.json    机读指标（含参数与种子）
summary.md      人读结论 + 表格预览 + 提示
tables/*.csv    每张表一份（utf-8-sig，Excel 直接打开）
figures/*.png   300 dpi，无上右边框
```

论文方法学可直接引用 `run_id`；审稿人问"参数改过没有"，`metrics.json` 里有全部输入。

---

## 1.1 22 项对照表

| # | Zstats 菜单 | 函数 | CLI | 关键输出 |
|---|-------------|------|-----|---------|
| 1 | 信效度分析 | `reliability` | `stats reliability` | Cronbach α + 删除后 α、ICC(2,1)+CI、KMO/Bartlett |
| 2 | 数据集合并 | `merge_datasets` | `stats merge` | 列对齐表、匹配率、丢行数、重复 ID 数 |
| 3 | 统计描述与正态性检验 | `describe_data` | `stats describe` | 描述表 + 4 种正态性检验 + 直方图/QQ 图 |
| 4 | 一键生成规范三线表 | `three_line_table` | `stats three_line` | .docx / .html / .csv 三份三线表 |
| 5 | 定量资料批量差异性分析 | `batch_compare` | `stats batch` | 多指标分组表 + 原始 P + FDR q |
| 6 | 基本假设检验方法 | `hypothesis_test` | `stats test` | t/配对/秩和/卡方/Fisher/McNemar/ANOVA+事后 |
| 7 | 临床试验差值分析 | `change_analysis` | `stats change` | 组内 P、组间 Δ、ANCOVA 校正差、反应率 |
| 8 | 相关与线性回归 | `corr_matrix` / `ols` | `stats corr` / `stats ols` | r/P 矩阵+热图；β/95%CI/标准化 β/VIF |
| 9 | 线性回归控制混杂偏倚 | `linear_adjusted` | `stats linear_adjust` | 粗/部分/全三模型 β 表 + P trend |
| 10 | logistic 回归分析 | `logit` | `stats logit` | OR/95%CI、AUC、Hosmer-Lemeshow、AIC |
| 11 | logistic 回归控制混杂 | `logistic_adjusted` | `stats logistic_adjust` | 三模型 OR 表 + 效应变化幅度 |
| 12 | 生存分析 | `survival_analysis` | `stats survival` | KM 曲线、Log-rank、Cox HR 表 |
| 13 | Cox 回归控制混杂 | `cox_adjusted` | `stats cox_adjust` | 三模型 HR 表 + 事件数核查 |
| 14 | 倾向性得分匹配 | `psm` | `stats psm` | 匹配前后 SMD、匹配后数据、丢弃例数 |
| 15 | 临床预测模型 | `prediction_model` / `nomogram` | `stats predict` / `stats nomogram` | ROC/AUC、校准、DCA；列线图+打分表 |
| 16 | 亚组分析与森林图 | `subgroup_analysis` | `stats subgroup` | 各亚组 OR/HR、交互 P、森林图 |
| 17 | 线性趋势与 RCS 曲线 | `linear_trend` / `rcs_analysis` | `stats trend` | P trend；RCS 曲线 + 总体/非线性 P |
| 18 | 阈值效应分析 | `threshold_analysis` | `stats threshold` | 切点 θ（Bootstrap CI）、两侧斜率、LRT |
| 19 | 中介分析 | `mediation_analysis` | `stats mediation` | ACME/ADE/总效应/中介比例 + Bootstrap CI |
| 20 | 在线样本量计算 | `sample_size` | `stats samplesize` | 9 类设计的样本量/事件数 |
| 21 | 率的标准化 | `rate_standardization` | `stats standardize` | 粗率、直接标化率（CI）、SMR（Poisson CI） |
| 22 | meta 分析 | `meta_analysis` | `stats meta` | 合并效应、I²/Q/τ²、森林图 |

> 额外保留：`table1`（基线表，Zstats 的"三线表"常用形态）、`compare_groups`（单变量快速比较）。

---

## 2. 方法学要点（每项只讲"容易做错的地方"）

### 2.1 量表信效度 `reliability` / `scale_analysis`（对齐 Zstats 量表界面）

界面上每个选项都有对应参数：

| Zstats 界面 | 函数参数 | 取值 | 说明 |
|-------------|----------|------|------|
| 量表条目（必选） | `items` | 列名列表 | 每列一个条目，一行一个受试者 |
| 反向计分条目（可选） | `reverse` | 列名列表 | `x' = min+max−x`，需配合 `scale_min/max` |
| 因子确定方式：平行分析自动推荐 | `n_factors=None` | — | Horn 平行分析（500 次随机模拟，95 分位） |
| 因子确定方式：手动指定 | `n_factors=k` | 整数 | 按理论或碎石图指定 |
| 旋转方法：斜交 oblimin | `rotation="oblimin"` | — | 实现 quartimin（oblimin γ=0），同时给因子相关 |
| 旋转方法：正交 varimax | `rotation="varimax"` | — | Kaiser varimax |
| 潜变量数量 | `cfa_factors=k` | 整数 | 无理论结构时按 EFA 载荷归属（仅演示用） |
| （理论结构） | `cfa_structure` | `{"维度": ["Q1","Q2"]}` | **正式分析必须显式给出** |
| 下载分析代码 | `export_code=True` | — | 生成可直接运行的 `analysis_code.py` |

输出四块：① α 与条目分析（条目-总分相关、删除后 α）② 条目间相关矩阵 + 热图
③ EFA（载荷、共同度、解释方差、碎石图+平行分析线、因子相关）④ CFA（χ²/df、CFI、TLI、RMSEA、SRMR、
标准化载荷、CR、AVE、Fornell-Larcker 区分效度）。

方法学要点：
- α 只反映**内部一致性**，不是效度；条目数少（<5）时 α 天然偏低，不能据此删条目。
  分量表 α 要在维度归属确定后分维度算，总量表 α 高不代表各维度可靠。
- EFA 用主轴因子法 + 平行分析定因子数；Kaiser 准则（特征值>1）在条目多时会明显高估。
- 斜交旋转下看**模式矩阵**，载荷可 >1 属正常（因子相关时）；解释时同时给因子相关矩阵。
- CFA 用 ML，标记变量法识别（每维首个载荷固定 1）；CFI≥0.90、RMSEA≤0.08、SRMR≤0.08 为可接受。
- CR≥0.7、AVE≥0.5；区分效度要求 √AVE > 该维度与其他维度的最大相关（Fornell-Larcker）。
- 样本量：EFA 建议 n≥5×条目且≥100；CFA 建议 ≥200（不足会告警）。
- ICC(2,1)（评价者一致性）仅在给 `raters` 时计算，报告 ICC+95%CI，不用 P 值。

### 2.2 数据集合并 `merge_datasets`
- 按键连接前把 ID **统一成字符串并去空格**，否则 `001` 与 `1` 匹配不上（本模块已强制）。
- 必须看三个数：列对齐表（哪些列不是所有来源都有）、匹配率（<90% 会告警）、重复 ID 数。
- 纵向追加时列取并集，缺的列留空；不要把"列名不同"当成"两批数据不同"。

### 2.3 数值变量统计描述 `describe_data`（对齐界面五个页签）

| 界面页签 | 产出 | 说明 |
|----------|------|------|
| 正态性检验 | `normality` 表 | Shapiro-Wilk（首选）、**Lilliefors**、D'Agostino、Anderson-Darling、渐近 K-S |
| 直方图 Histogram | `hist_*.png` | 带正态密度线，标题标注偏度 |
| 箱式图 Boxplot | `box_*.png` | 有分组变量时按组建箱，标注每组 n |
| Q-Q 图 | `qq_*.png` | 理论正态分位数 vs 实际分位数 |
| 描述性统计分析 | `describe` + `by_group` 表 | 总体与分组两套 n、mean±SD、median(P25–P75) |

- **Lilliefors 为什么必须做**：普通 K-S 假设均值/标准差已知，实际是估计的，直接套会严重高估 P
  （该拒绝不拒绝）。本模块用蒙特卡洛零分布校正（`n_sim=500`，与 `nortest::lillie.test` 同口径），
  渐近 K-S P 只作参考。
- 判定仍用"Shapiro/D'Agostino/AD 多数票 + |偏度|>1 直接判偏态"；n>5000 时 Shapiro 过度敏感，
  以 D'Agostino + Lilliefors 为主。
- 描述方式跟判定走：近似正态 → mean±SD；否则 → median(P25–P75)。
- `by` 给出时额外输出分组描述表；`plots` 可选 `hist/box/qq` 任意组合（`plots=()` 只出表）。

### 2.4 三线表 `three_line_table`
- 顶线 1.5 pt、表头线 0.75 pt、底线 1.5 pt，无竖线；表题在上、表注在下。
- 自带 OOXML 写出器（`_docx_table.py`），**不需要 python-docx**，内网也能出 .docx。
- 表注必须交代：缩略语、检验方法、"*P<0.05 **P<0.01 ***P<0.001"。

### 2.5 批量差异 `batch_compare`（对齐 Zstats 界面参数）

网站上的每个选项在函数里都有对应参数，CLI 同名同义：

| Zstats 界面 | 函数参数 | 取值 | 说明 |
|-------------|----------|------|------|
| 请选择分组变量(可选) | `by` | 列名或 `None` | 不给则只出描述性汇总表 |
| 请选择正态变量 | `normal` | 列名列表 | 强制按 mean±SD 与 t/ANOVA 处理 |
| 请选择偏态变量 | `skewed` | 列名列表 | 强制按 median(P25–P75) 与秩和 |
| 请选择分类变量(卡方) | `categorical` | 列名列表 | n(%) + 卡方/Fisher |
| 请选择百分比类型 | `percent` | `column`/`row`/`total` | 列（组内构成）/行/总合计 |
| 统计缺失 | `missing` | `report`/`exclude`/`as_level` | 报缺失数/不显示/缺失当水平 |
| 小数点位数 | `digits` | 0–4 | 连续变量与百分比共用 |
| 是否需要计算 P 值 | `p_value` | True/False | 关掉加速大表导出 |
| 下载文档类型 | `export` | `excel`/`word`/两者 | 零依赖写出 .xlsx / .docx |

- 未显式指定的变量按"数值型且唯一值≥6 → 连续，再按正态性分流"自动判定；**建议显式指定**，
  避免"住院天数被 Shapiro 判成正态"这类不符合临床常识的结果。
- 多指标同时给原始 P 与 **FDR q 值**（测 20 个指标时原始 P<0.05 大约 1 个纯属偶然）。
- 默认自动排除 ID 类/近唯一列（患者编号、住院号等），避免刷出上百行。
- **结果描述**：`report="full"`（默认，含检验方法/统计量/FDR/分布判定）或 `report="simple"`
  （只留描述与 P，对应界面"简单版"）；另自动生成**英文描述示例**（可直接放进 Methods）。
- **统计分析方法**（界面第 2 个页签）：额外输出 `methods` 表——每个变量的分布/类型、
  组间检验（t/ANOVA/Mann-Whitney/Kruskal/卡方/Fisher）、多重比较校正、缺失处理，
  写 Methods 时逐项照抄即可。

#### 2.5b 定量数据批量差异 `quant_compare`（界面「定量数据批量差异性分析」）

| 界面控件 | 参数 | 说明 |
|---|---|---|
| 请选择定量检验变量 | `vars=[...]` | 多选，逐个出描述与检验 |
| 正态 / 偏态 / 由软件检验 | `normality="normal"/"skewed"/"test"` | `test` 逐指标做 Shapiro/D'Agostino |
| 请选择分组变量 | `group` | 不给则只出描述表 |
| 请选择小数点位数 | `digits` | |
| 是否需要计算 P 值 | `p_value=True/False` | 关掉后英文描述里也不报 P |
| 是否统计缺失 | `missing=True/False` | True 报告缺失数，False 按剔除处理 |
| 选择下载文档类型 | `export="excel"/"word"` | 主表 + 方法表 + 正态性判定 + 英文描述一起导出 |
| 结果描述（简单版/完整版） | `report="simple"/"full"` | 影响 summary 的文字长度 |
| 描述示例（英文） | `english=True`（默认） | 输出 `report_en` 表 |

`report_en` 里有两段可以直接抄进 Methods 与 Table footnote 的文字，以及逐指标的 Results 行：

> Continuous variables are presented as mean ± SD or median (interquartile range) as
> appropriate. Between-group differences were assessed using two-sample t-test,
> Mann-Whitney U test. Two-sided P values < 0.05 were considered statistically significant.

> 年龄: 58.00 ± 12.52 vs 54.85 ± 10.76; P = 0.074 (two-sample t-test)
> CRP: 3.60 (2.44–5.74) vs 2.76 (1.88–4.79); P = 0.027 (Mann-Whitney U test)

`内容(full)` 带检验名，`内容(simple)` 去掉检验名，对应界面的简单版/完整版。
变量名沿用数据列名，中文列名投稿前要改成英文（或用 `ks.set_column_labels`）。

另外三张结果页签：`batch_compare`（分析结果）、`methods`（统计分析方法，逐指标列出
分布判定/描述方式/组间检验/多重比较校正/缺失处理）、`normality_decision`（正态性判定依据）。

#### 2.14b 预测模型全流程 `split_dataset` / `compare_sets` / `train_screen` / `fit_logistic_prediction` / `validate_prediction` / `prediction_flow`

对应 Zstats「logistic回归法预测模型」界面的五个页签：

| 页签 | 入口 | 关键参数（与界面一致） |
|------|------|------------------------|
| 数据集拆分 | `split_dataset` | `ratio=0.7`（滑块）、`seed=1234`、`strata`（分层变量）、生成 `split_value` |
| 训练集和验证集的比较 | `compare_sets` | 输出两集描述 + **SMD** + P |
| 训练集统计分析 | `train_screen` | `p_enter=0.05/0.10/None`、`stepwise` |
| logistic回归预测模型 | `fit_logistic_prediction` | 系数/OR、拟合优度、公式、列线图 |
| 模型呈现、评价与验证 | `validate_prediction` | 两集 AUC/校准/DCA、AUC 差异检验 |
| 一键五步 | `prediction_flow` | 上面五项按顺序跑完，产物加 `1_`…`5_` 前缀 |

**三条纪律，违反任何一条都会让 AUC 虚高**：

1. **先拆分，再筛选**。单因素筛选、逐步回归只在训练集做。若在全样本上挑变量再评价，
   验证集就不再是"没见过的数据"，这是预测模型投稿最常见的致命伤。
2. **可比性看 SMD，不看 P**。两集来自同一总体，P 不显著是拆分成功的必然结果，
   用 P>0.05 论证"基线可比"是逻辑倒置。SMD<0.1 才是通行标准。
3. **验证集只评价一次**。阈值取训练集的约登指数，原样套用到验证集；在验证集上再挑阈值、
   再删变量，等于把验证集变成第二个训练集。

实现细节：

* 拆分支持**分层**（建议按结局分层，必要时加中心），保证两集阳性率一致；两组各至少留 1 例。
* `split_dataset` 会把总数据/训练集/验证集写成三份 csv（界面的"下载数据"），
  路径记在 `metrics["files"]`。
* `validate_prediction` 的 AUC 95%CI 用 **DeLong**（不是 Hanley 近似）；两集 AUC 差异
  用独立样本 z 检验（两集不是同一批人，**不能**用配对 DeLong）。
* 校准曲线分箱数按样本量自适应（每箱约 10 例，最少 3 箱），否则验证集 50 例分 10 箱
  会被单例跳变带乱。
* `fit_logistic_prediction` 同时给 Hosmer-Lemeshow 与 Nagelkerke R²；EPV<10 会告警。

命令行：

```bash
# 五步一次跑完
python -m kunai_std stats predflow --data 数据.csv --y 结局 \
  --xs 年龄,性别,BMI,CRP,分期 --categorical 性别,分期 --strata 结局,中心

# 分步执行
python -m kunai_std stats splitdata --data 数据.csv --ratio 0.7 --strata 结局
python -m kunai_std stats setscmp   --data 训练验证合并.csv --vars 年龄,性别,BMI
python -m kunai_std stats screen    --data 训练集.csv --y 结局 --xs 年龄,性别,BMI
python -m kunai_std stats predfit   --data 训练集.csv --y 结局 --xs 年龄,BMI
python -m kunai_std stats predval   --train 训练集.csv --valid 验证集.csv --y 结局 --xs 年龄,BMI
```

> 随机拆分只能证明"内部一致性"。真正有说服力的是**外部验证**（另一家医院、另一个时间段），
> 写作时不要把它说成 external validation。

#### 2.14c Cox 版五页签 `fit_cox_prediction` / `validate_cox_prediction` / `cox_prediction_flow`

结构与 logistic 版一一对应，结局换成 (time, event)，核心指标换成 C-index 与时间依赖 AUC：

| 页签 | 入口 | 与 logistic 版的差别 |
|------|------|----------------------|
| 数据集拆分 | `split_dataset`（共用） | 分层变量填**事件**列 |
| 训练集和验证集的比较 | `compare_sets`（共用） | 与时间列一起比 |
| 训练集统计分析 | `train_screen`（`family="cox"`） | 单因素走 Cox 而非 logistic |
| Cox回归预测模型 | `fit_cox_prediction` | HR、全局似然比检验、多时点列线图 |
| 模型呈现、评价与验证 | `validate_cox_prediction` | C-index、时间 AUC、校准、DCA、风险分层 KM |

```bash
python -m kunai_std stats coxflow --data 数据.csv --time 随访月 --event 结局 \
  --xs 年龄,性别,BMI,CRP --categorical 性别 --ratio 0.6 --test-ratio 0.2 --times 12,36,60
```

口径提醒：验证集的**预测生存率**用训练集的基线累积风险换算（`_surv_from_train`）。
若让验证集自己重估基线，等于先在验证集上校准一遍，校准曲线会假性完美，这是生存模型
外部验证最常见的错误。

第 5 个页签里有五个子页签，对应输出：

| 子页签 | 产出 | 说明 |
|--------|------|------|
| ROC 曲线 | `roc_auc`、`roc_points`、`roc_train/roc_valid/roc_test`、`roc_overlay_t{时点}` | 时间依赖 ROC（IPW 加权），每集一张 + 每时点三集叠加 |
| 校准曲线 | `calibration_train/test/valid` | 预测生存率 vs KM |
| 列线图 | `nomogram_cox`（在建模步骤产出） | 多时点生存率轴 |
| DCA 曲线 | `dca_train/test/valid` | 同一 horizon 的净获益 |
| SHAP | `shap_importance`、`shap_values`、`shap_summary.png`、`shap_waterfall.png` | 线性 Cox 的闭式解 |

**SHAP 为什么能精确算**：Cox 的线性预测值是 `lp = Σβ_j x_j`，属于可加模型，
其 Shapley 值有闭式解 `φ_j = β_j(x_j − E[x_j])`，与 `shap` 包数值完全一致，
不需要采样、也不依赖 numba。哑变量会按原始变量合并，明细仍保留在 `per_dummy`。

读图口径：`base value` 是训练集平均 log HR，某样本各变量贡献之和加 base，
等于该样本的 log HR，取指数即相对"平均水平"的风险比。SHAP 解释的是模型如何用变量，
不是因果效应。

`roc_colors` 可改各集曲线颜色（界面的"曲线颜色设置"），`roc_times` 控制画哪些时点。

#### 2.14d 三集划分与 AUC 顺序纪律

三集的角色不能混用：

| 集合 | 用途 | 能不能反复看结果 |
|------|------|------------------|
| 训练集 | 拟合模型、筛变量 | 可以 |
| 测试集 | 调参、选模型 | 可以 |
| 验证集 | 定稿后最终评价 | **只评一次** |

```python
ks.stats.split_dataset(df, ratio=0.6, test_ratio=0.2, strata=["结局"])   # 6:2:2
ks.stats.check_auc_order(auc_train=0.78, auc_test=0.82, auc_valid=0.80)
```

**硬规矩：测试集 AUC 不应高于训练集。** 训练集是模型看过的数据，表观性能本应最高。
若测试集反而更高，`validate_prediction` / `validate_cox_prediction` 会把
`auc_order_ok` 置为 `False`，在结论里写明"本次结果不作为最终模型性能报告"，
并给出排查顺序：

1. 训练集欠拟合（变量太少、正则过强、迭代未收敛）→ 调参；
2. 划分偶然（小样本尤其常见）→ 换种子重划，或改用交叉验证；
3. 特征泄漏（拆分前做了标准化、插补、变量筛选）；
4. 用测试集反复挑模型，把它"记住"了。

函数不会篡改数字。临床上宁愿看到"训练 0.71 / 测试 0.79，需复核"，
也不该看到一个被抹平的数字。

#### 2.14e 图表语言：中文核心还是 SCI

同一套分析，出图前切一次语言即可：

```python
import kunai_std as ks

ks.set_language("zh")   # 中文核心期刊：图内术语用"敏感度/特异度/随访时间"
ks.set_language("en")   # SCI：图内术语全部英文化，字体换成 Arial
```

原理：图片落盘前 `Result.add_figure` 会调用 `core/i18n.translate_figure`，
把标题、轴标签、刻度、图例、注释按词表整句替换（长词优先），全角标点转半角，
`126 例` 转 `126 cases`。全库 30 个绘图模块、170 多处标签一次覆盖，无需逐图改写。

命令行加 `--lang en` 即可：

```bash
python -m kunai_std stats predflow --data 数据.csv --y 结局 --xs 年龄,BMI --lang en
```

字体由 `core/fonts.py` 统一管理：英文走 Arial（衬线场景走 Times New Roman），
汉字按字形回退到微软雅黑/黑体/思源/苹方，字体栈只含本机已装字体，缺字体不报错也不出方框。

**数据列名是中文时**，词表无法替你翻译（那是数据不是界面文字），有两种做法：

```python
# 1) 数据直接用英文列名（推荐）：SBP / DBP / Age / Sex
# 2) 登记映射
ks.set_column_labels({"收缩压": "SBP", "舒张压": "DBP"})
```

英文图里若仍有中文，结果会提示"英文图里仍有 N 处中文，多为数据列名"，
按上面两条处理即可。



### 2.15 亚组分析 `subgroup_analysis`（界面「亚组分析及森林图」）
- 交互作用必须用**似然比检验**（暴露×亚组），不能拿"各亚组内 P 是否<0.05"当交互。
- 事件数<10 的格子只报 n，不做估计；亚组结论只作探索性。

界面四个结果页签与参数的对应：

| 界面 | 参数/输出 |
|------|-----------|
| 模型变量选择 | `family="linear"/"logistic"/"cox"`（cox 需 `time`/`event`） |
| 暴露类型（二分类/连续） | `exposure_type="binary"/"continuous"`，缺省自动判断 |
| 请选择亚组变量 | `subgroups=[...]`，连续变量按中位数二分并提示 |
| 协变量设置 → 分类自变量 | `categorical=[...]` |
| 森林图布局/颜色/文字 | `forest_colors={"point","overall","ci"}`、`forest_title`、`digits` |
| 曲线下载设置 | `export="excel"/"word"`（表格三线表） |
| 单因素结果 / 单因素森林图 | `subgroup_uni` + `subgroup_forest_uni` |
| 调整后结果 / 调整后森林图 | `subgroup` + `subgroup_forest` |

给了 `adjust` 就会**同时输出两套**：未校正与校正。投稿以校正为主，未校正作敏感性分析。

### 2.16 趋势与 RCS `linear_trend` / `rcs_analysis`
- P trend：把等级暴露编码成得分后做单自由度检验；等级顺序按数字/罗马数字智能排序。
- RCS 节点：3（n<200）/4（常规）/5（大样本）；参考值默认中位数。
- 两个 P 都要报：总体关联 P、非线性 P；非线性不显著才可按线性解读。

### 2.17 阈值效应 `threshold_analysis`（界面「阈值分析与平滑曲线」）
- 分段线性 `Y ~ X + (X−θ)₊`，θ 由网格搜索 + 最大似然确定，Bootstrap 给 CI。
- θ 是"搜"出来的，LRT 的 P 偏乐观；必须写明探索性，需独立样本验证。
- 切点一侧样本<10 时不要报。

### 2.18 中介分析 `mediation_analysis`（界面「中介分析」）
- 四路径：a（暴露→中介）、b（中介→结局）、c（总效应）、c′（直接效应）。
- 三套检验：逐步法、Sobel、**Bootstrap 百分位 CI（首选）**。
- 二分类结局时 ACME 在对数优势尺度，不能读成"中介了 x%"；发生率>10% 会告警。
- ACME 与总效应方向相反（抑制效应）时不报中介比例。

### 2.19 样本量 `sample_size`
- 支持：两率、两均数、单组率、单组均数、相关、病例对照、非劣效、Cox 事件数、诊断精度。
- 全部给中间量（Z 值、效应量、事件数），方便标书里写"依据"。

### 2.20 率的标准化 `rate_standardization`（界面「标准化分析」）
- 直接法：层率 × 标准人口权重；间接法：`SMR = 实际数/期望数`。
- SMR 的 CI 用 **Poisson 精确法**（不是正态近似），小样本也稳。
- 两组比较给标化率比及其 CI；不要用粗率直接下结论（年龄结构会骗人）。

### 2.21 meta 分析 `meta_analysis`
- 固定效应（逆方差）+ 随机效应（DerSimonian-Laird）；比值型走 log 尺度。
- 必报 I²、Q 及其 P、τ²；研究数<10 时 τ²/I² 不稳定（会告警）。
- 森林图方块大小按权重，菱形为合并效应。


#### 2.21k Meta 偏倚与敏感性 `meta_bias` / `meta_sensitivity`

界面的「漏斗图」「小研究偏倚」「敏感性分析」「亚组分析」「研究权重」五个页签：

```bash
python -m kunai_std stats metabias --data 研究.csv --measure OR
python -m kunai_std stats metasens --data 研究.csv --subgroup region
```

| 页签 | 入口 | 产出 |
|------|------|------|
| 漏斗图 | `meta_bias` | `funnel_data` + 漏斗图（含伪 95%CI 三角、剪补镜像点） |
| 小研究偏倚 | `meta_bias` | `bias_tests`（Egger 截距、Begg τ）、`trim_fill`（缺失研究数与补齐前后） |
| 敏感性分析 | `meta_sensitivity` | `leave_one_out`（逐项剔除）+ 折线图 |
| 亚组分析 | `meta_sensitivity` | `subgroup`（各组合并值 + 组间 Q） |
| 研究权重 | `meta_sensitivity` | `weights`（各研究权重 %） |

判读口径：

* **Egger 显著、Begg 不显著**很常见，别当成矛盾。Egger 对效应量与精度的线性关系更敏感，
  Begg 只看秩相关；两者都做、报一致的那个结论。
* 研究数 <10 时两个检验功效都很低，P>0.05 不能证明没有偏倚。本库会直接告警。
* 剪补法给的是**敏感性分析**：补齐后的数字不能当真实效应报告，`k0=0` 才说明未见明显不对称。
* 逐一剔除后结论翻转 → 说明由个别研究驱动，讨论里必须点名。

#### 2.21l 样本量：新增五个场景

| 界面 | `kind` | 关键参数 |
|------|--------|----------|
| 单样本率（检验） | `one_proportion_test` | `p0`、`p1`、`alpha`、`power`、`two_sided` |
| 单样本均数（检验） | `one_mean_test` | `mu0`、`mu1`、`sd` |
| Cox（总人数） | `cox_total` | `hr`、`event_rate`（随访期事件比例，不是年发病率） |
| 预测模型（Riley） | `prediction` | `n_candidates`、`r2`、`shrinkage`、`prevalence` |
| EPV 反推 | `epv` | `n_candidates`、`epv`、`train_ratio`、`event_rate` |

```bash
python -m kunai_std stats samplesize --kind prediction \
  --params '{"n_candidates":20,"r2":0.2,"prevalence":0.3}'
```

两个容易搞混的地方：

* `cox_total` 的 `event_rate` 是"随访结束时发生事件的比例"（5 年生存率 70% → 0.30），
  填成发病率会把样本量算小一个数量级。
* Riley 法同时控制过拟合与收缩，比 EPV≥10 更严；两者取大。EPV 只保证模型可估，不保证区分度。

#### 2.21j 网状 Meta `network_meta`

成对 Meta 只回答"A 比 B"，网状 Meta 要回答"在 A/B/C/D 里谁最好"。多出来的三件事：
间接比较、一致性检验、排序概率。

```bash
python -m kunai_std stats nma --data 对比数据.csv --measure OR
```

数据格式：一行一个研究的**一个对比**（`study, treat1, treat2, effect, se`）。
若是"每行一个臂"的二分类数据（`study, treat, n, events`），先用
`nma_from_arms` 转成对比格式。

| 输出 | 内容 |
|------|------|
| `network` | 各处理涉及的研究数与对比数 |
| `league` | 联赛表（所有处理两两相对效应与 95%CI） |
| `consistency_design` | 设计分解检验（design-by-treatment）的 Q、df、P |
| `node_split` | 逐比较的直接/间接估计与差异 z 检验 |
| `sucra` | 排序概率与 SUCRA |
| `network_plot` / `forest_vs_ref` | 网络图（边宽=研究数）与相对参考的森林图 |

方法：频率学派 GLS，`θ̂ = (BᵀV⁻¹B)⁻¹BᵀV⁻¹y`；随机效应用 DL 型 τ² 加到对角。
多臂研究按复合对称构造 V（非对角取 `var/2`），忽略这一点会把 CI 算窄。

**两种一致性检验都要报**：设计分解回答"整体是否不一致"，节点拆分定位到"哪条边不一致"。
设计分解 P<0.05 时排序只能作探索性结论；节点拆分不一致时，要在讨论里解释人群、
剂量、对照选择等来源。只报 SUCRA 不报一致性，是网状 Meta 最常见的退修原因。

### 2.21b 基础检验模块（「其他统计模块」11 项）

| 界面模块 | 入口 | 关键参数 |
|----------|------|----------|
| 单样本 t 检验 | `one_sample_t` | `mu`、`alpha`、`alternative`、`digits`、`strata` |
| 成组两样本 t 检验 | `independent_test` | `equal_var`（TRUE/FALSE）、`margin`（非劣效）、`strata`、`alternative` |
| 配对 t 检验 | `paired_test` | `method=t`、`alpha`、`alternative`、`strata` |
| 方差分析与多重比较 | `anova_test` | `equal_var`、`posthoc_method`（tukey/lsd）、`p_adjust`（none/bonferroni/holm/fdr_bh） |
| 单样本秩和检验 | `one_sample_t(nonparametric=True, exact=)` | `mu`、`exact` |
| 成组两样本秩和检验 | `independent_test(method="mw", exact=)` | `exact`（精确/正态近似） |
| 配对秩和检验 | `paired_test(method="wilcoxon", exact=)` | `exact` |
| **多样本秩和检验与多重比较** | `multi_rank_test` | 见 §2.21c |
| 单个率置信区间估计 | `one_proportion_ci` | 见 §2.21d |
| 两个率的卡方检验 | `two_proportion_test` | 见 §2.21e |
| 多个率构成比的卡方检验 | `multi_proportion_test` | 见 §2.21f |

所有入口都支持 `export=("excel","word")` 直接出表；成组/配对检验自动附带直方图或差值 Q-Q 图，
配对差值与单变量正态性同时给 Shapiro 与 Lilliefors P。

#### 2.20c Logistic 回归基本方法 `logistic_regression`（二元 / 多分类 / 有序）

界面「请选择回归类型」不是一个可有可无的下拉框：结局是二分类、无序多分类还是有序多分类，
模型与效应指标都不一样，选错直接写错结论。

| 回归类型 | 模型 | 效应指标 | 典型用途 |
|----------|------|----------|----------|
| `binary` | logit P(Y=1)=β₀+βx | **OR** | 结局两个水平 |
| `multinomial` | log P(Y=k)/P(Y=ref)=β₀ₖ+βₖx | **RRR**（相对风险比） | ≥3 类且无序（腺癌/鳞癌/其他） |
| `ordinal` | logit P(Y≤j)=θⱼ−βx（比例优势） | **OR**（累积 OR） | ≥3 类且有序（I/II/III 级） |

| 界面 | 参数 |
|------|------|
| 请选择回归类型 | `regression_type="binary"/"multinomial"/"ordinal"` |
| 请选择因变量（取值 0/1 等） | `y` |
| 请选择自变量 / 分类变量 | `candidates` / `categorical` |
| 单因素 P 值纳入：不限制 / <0.2 / <0.1 / <0.05 | `p_enter=None` / 0.2 / 0.1 / 0.05 |
| 是否逐步回归：否 / 双向 / 向前 / 向后 / 按P<0.05 | `stepwise="none"/"both"/"forward"/"backward"/"p"` |
| 统计数值小数位数 / 下载三线表 | `digits` / `export` |

页签产出：`uni_multivar`（单因素+多因素）、`uni_single`、`multi_only`、
`multi_level`（多水平变量逐水平）、`multi_model_levels`（多分类/有序的多因素全系数）、
单因素与多因素森林图、`analysis.R`（多分类用 `nnet::multinom`，有序用 `MASS::polr`）。

方法学要点：

- **多分类的 exp(β) 是 RRR 不是 OR**，结果里会反复提示；参考类别默认排序后第一个，必须写明。
- **有序 logistic 假定比例优势**（各切点斜率相同）。该假设不成立时只能用多分类模型，
  或改用 `ordinal` 包的部分比例优势模型——本库不做后者，会在结果里注明假设。
- 多分类/有序的单因素筛选用**整体 LRT**（k−1 个系数一起检验），不是某一个类别的 Wald P。
- 有序模型的切点强制升序（θⱼ = θⱼ₋₁ + exp(cⱼ) 参数化），避免迭代中出现交叉使似然无定义。
- 二元路径直接复用 `uni_multivar(family="logistic")`，行为与前面 §2.5c 完全一致。

#### 2.20d KM 曲线与中位生存时间 `km_analysis`

界面「KM曲线的绘制」五个折叠面板逐项对应：

| 界面面板 | 参数 |
|----------|------|
| 生存结局变量 / 生存时间变量 / 分组变量 | `event` / `time` / `group` |
| 生存曲线图设置 | `conf_int`（置信带）、`censor`（删失标记）、`colors`、`lw` |
| 坐标轴和标签设置 | `xlabel` / `ylabel` / `title` / `xlim` / `ylim` / `breaks` |
| P值设置 | `p_value`（Log-rank P）、`p_xy`（位置） |
| 风险表设置 | `risk_table`、`risk_breaks` |
| KM曲线下载设置 | `dpi` / `fmt`（png/pdf/svg） |

**中位生存时间的 CI 有五种算法**（界面最后那个下拉），对应 R `survfit(conf.type=)`：

| `median_method` | 在什么尺度上算区间 | 说明 |
|---|---|---|
| `log`（默认） | log(S) | 最常用，区间左偏 |
| `log-log` | log(−log S) | 区间必落在 (0,1)，小样本/极端生存率推荐 |
| `plain` | 不变换 | S±1.96SE，容易越界，仅作对照 |
| `logit` | logit(S) | 生存率居中时表现好 |
| `arcsin` | arcsin(√S) | 方差稳定变换 |

两条容易做错的：

1. **中位数的 CI 不是"中位数±1.96SE"**。它是**置信带与 0.5 的交点**：
   下限 = 置信下限首次 ≤0.5 的时刻，上限 = 置信上限首次 ≤0.5 的时刻。
   删失多时上限可能"未达到"，必须如实写，不能编一个数。
2. **风险表的人数要按"该时点仍在随访"计算**（`time ≥ t`），不是"该时点事件数"；
   图上风险表与表 `risk_table` 同源，避免图文不一致。

#### 2.20e Cox 比例风险模型基本方法 `cox_regression`

界面「cox比例风险模型基本方法」与二元 logistic 的界面结构一致，只是结局换成时间+事件：

| 界面 | 参数 |
|------|------|
| 生存结局变量（0/1）/ 生存时间变量 | `event` / `time` |
| 请选择自变量 / 分类变量 | `candidates` / `categorical` |
| 单因素 P 值纳入：不限制 / <0.2 / <0.1 / <0.05 | `p_enter=None` / 0.2 / 0.1 / 0.05 |
| 是否逐步回归 | `stepwise="none"/"both"/"forward"/"backward"/"p"` |
| 小数位数 / 下载三线表 | `digits` / `export` |

页签：`uni_single`（批量单因素 COV）、`multi_only`（多因素）、`uni_multivar`（单因素+多因素）、
`multi_level`（分类变量逐水平）、单因素/多因素森林图、`analysis.R`（`survival::coxph`）。

Cox 版的「调整协变量」与「多模型策略」同样只需 `time`/`event`：

```bash
kunai-std stats adjust --data 数据.csv --exposure 糖尿病 --covariates 年龄,性别 \
  --family cox --time 随访月 --event 结局
kunai-std stats multimodel --data 数据.csv --exposure 糖尿病 --family cox \
  --time 随访月 --event 结局 --models "年龄;年龄,性别"
```

Cox 多模型表的拟合指标改用**伪 R²（McFadden，`1 − loglik[2]/loglik[1]`）与 AIC**；
`coxph` 没有 `r.squared`，R 复现代码里也按此写，避免读者照抄报错。

- 与 `survival_analysis` 的分工：后者是"KM + Log-rank + 一个 Cox"（描述用），
  本函数是"批量单因素 → 多因素"（建模用），与 logistic 界面对齐。
- 数字编码的分类变量（0/1/2 表示分级）必须用 `categorical` 指定，否则会被当成连续变量，
  HR 变成"每升高一级"的线性效应——这是最常见的建模错误之一。
- HR 的森林图自动用对数轴，参考线为 1。

#### 2.20e2 PSM 全流程（匹配 / 匹配后回归 / 匹配后生存 / 前后 KM）

Zstats 把 PSM 拆成四个菜单，本库对应四个入口：

| 界面 | 入口 | 页签/产出 |
|------|------|-----------|
| PSM匹配（六个页签） | `psm_analysis` | `table1_before`、`table1_after`、`ps_summary`、`ps_density`、`love_plot`、`merged_table`、`matched_data.csv` |
| PSM后回归分析 | `psm_regression` | 线性 / 常规 logistic / **条件 logistic** |
| PSM后生存分析 | `psm_survival` | 常规 Cox / **分层 Cox** / **稳健 Cox** / **脆弱模型** |
| PSM后生存曲线 | `psm_km` | `dataset="before"/"after"/"both"` + 中位生存时间表 |

**为什么匹配后不能直接跑普通回归**：匹配产生的是"配对样本"，同一个处理者和他的对照
不独立。1:1 配对、结局二分类 → **条件 logistic**；生存结局 → **分层 Cox**
（按对分层）或**稳健 Cox**（按对聚类算三明治方差，SE 通常变大）。

| 方法 | 做什么 | 何时用 |
|------|--------|--------|
| 条件 logistic | 每对内部比较，配对变量自动被条件掉 | 1:1/1:n 配对、结局二分类，且**每对结局不一致** |
| 分层 Cox | 各对基线风险独立、β 共享 | 配对生存数据，不想假设对间同质 |
| 稳健 Cox | 系数同普通 Cox，方差按对聚类 | 配对生存数据，想保留普通 Cox 的解释 |
| Gamma 脆弱模型 | 对间随机效应（方差 θ） | 关心"对间异质性有多大"；θ→0 退化为普通 Cox |

实现要点：

* `psm_analysis` 把匹配后数据写成 `matched_data.csv`，其中 `_pair` 是配对编号——
  后续 `psm_regression` / `psm_survival` 的 `pair` 参数直接用它。
* `cond_logit_fit` 只使用"层内结局不一致"的对；完全一致的对不提供信息。结果里给
  `n_strata` 与 `n_strata_skipped`。
* **结局罕见时条件 logistic 会丢掉大部分样本**：多数配对两层结局相同（都活着/都死了），
  可用对可能只剩十几个。跳过比例 ≥30% 时结果自动附一张 `alt_logit_cluster` 表——
  常规 logistic 保留全部样本 + 按匹配对聚类稳健方差，并告警提示改用这个口径。
  注意 OR 的解释不同：条件 logistic 给**条件 OR**，`alt_logit_cluster` 给**边际 OR**，
  数值接近但不能互换表述。
* 条件 logistic 的方差用**解析观测信息阵**求逆。配对数据的信息阵常常很小，
  数值差分稍不留神就把 SE 算成 0，再被误判成"完全分离"（本项目踩过）。
* 条件 logistic 里**不能把配对变量（如性别、中心）放进模型**——它们在层内不变，会被条件掉；
  这也正是它相对"把配对 ID 当协变量"的优势。
* **Gamma 脆弱模型的 SE 略偏小**：θ 由 EM 的矩估计更新，β 的 SE 是在 θ 取点估计时算的，
  没有把 θ 的抽样不确定性传播进去。结果里并排给 `frailty_vs_cox`（普通 Cox / 聚类稳健 Cox /
  脆弱模型），能看到 SE 依次变大；正式投稿请用 R `coxph(..., frailty(id))` 复核，
  脚本已自动写出到 run 目录的 `frailty_check.R`（配套 `frailty_check.csv`）。
* `psm_km` 的 `dataset="both"` 两幅图并排，颜色按处理/对照固定，避免图例互换。

#### 2.20f 比例风险假设检验与时依协变量

Cox 的 HR 是**常数**，前提是比例风险（PH）。效应随时间衰减时（早期有效、后期无效），
单一 HR 只是被平均过的数，必须检验并说明。

| 需求 | 入口 | 说明 |
|------|------|------|
| PH 检验（等价 `cox.zph`） | `cox_zph` | 逐变量 + 全局；`transform="km"/"rank"/"identity"/"log"`；输出残差图 |
| 效应随时间变化（HR(t)） | `cox_timevarying` | `tt="log"/"identity"/"sqrt"`，给主效应与时间交互 |
| 分类变量各自基线风险 | `cox_stratified` | 等价 R `strata()`；分层变量不再估 HR |
| 协变量本身随时间变 | `cox_counting` | 计数过程（start, stop, event），`(start, stop]` 风险集 |
| 竞争风险（Fine-Gray / CIF） | `competing_risk` | CIF + sHR + 列线图 |
| 竞争风险的 PH 检验 | `competing_ph` | 两条路线分别检验，见 §2.20f2 |

**检验怎么做的**：以时依系数模型 `h(t)=h₀(t)exp(βx+γ·x·g(t))` 为备择，对每个变量做
`γ=0` 的似然比检验（df=1），全局一次加入全部交互（df=p）；另给 Schoenfeld 残差的
相关系数 rho 与残差图，用于判断趋势方向。与 `cox.zph` 的 score 检验渐近等价，
好处是**不需要任何方差近似**，且与时依系数模型的结论天然一致。

> ⚠️ 实现陷阱（本项目踩过）：交互项必须用**当前风险集所在时刻**的 `g(t)`，
> 不能用受试者自己的事件时间 `g(t_i)`——后者把结局泄漏进协变量，似然虚高，
> 会把 χ² 放大到几百（零效应数据也"显著"）。正确写法即 R 的 `coxph(..., tt=)`。

用法要点：

* 违反 PH 的**连续**变量 → 加时间交互报 HR(t)，或分时段（如 0–6 月、>6 月）报 HR；
* 违反 PH 的**分类**变量（如中心、分期）→ 改分层 Cox，让它各自有基线风险；
* 协变量随时间变（用药剂量、并发症）→ 必须用计数过程数据，不能把同一人拆成独立样本；
* 检验不显著≠PH 成立，样本量小时功效低，要结合残差图看；
* 多变量逐个检验有**多重比较**问题，结果表另给 `P(FDR)`。

#### 2.20f2 竞争风险的 PH 检验 `competing_ph`

竞争风险有两个模型，**PH 的含义不同，必须分别检验**，不能拿一张 `cox.zph` 表交差：

| 路线 | 估计的效应 | PH 检验对象 | 本库 |
|------|-----------|-------------|------|
| cause-specific Cox | HR（病因别风险） | HR 是否随时间恒定 | 普通 `cox.zph` 口径 |
| Fine-Gray | sHR（亚分布风险比） | sHR 是否随时间恒定 | Fine-Gray 加权 Schoenfeld 残差 + `x·g(t)` 的 LRT |

```bash
python -m kunai_std stats cgph --data 数据.csv --time time --event status --xs x,age
```

`--event` 编码：`0=删失，1=目标事件，2+=竞争事件`。

输出四张表：`cause_specific_ph`、`cause_specific_global`、`finegray_ph`、`finegray_global`，
外加 `shr_over_time`（早/中/晚期的 sHR 及其 95%CI）和 Fine-Gray 残差图。

**两条路线结论不一致是常态，不是 bug。** 竞争事件会"消耗"风险集，即使病因别 HR 恒定，
亚分布风险比也会随时间衰减。所以：

* 两条都违反 → 报分时段 sHR，或改用时依 Fine-Gray；
* 只有 Fine-Gray 违反、cause-specific 成立 → 先看 `shr_over_time` 的跨度。
  跨度小（如 2.2→1.8）可在局限性里说明后直接报平均 sHR；跨度大（3.0→1.1）
  就必须分时段报告，否则读者会以为效应贯穿整个随访期；
* 只有 cause-specific 违反 → 报告的是 HR 的话，按 §2.20f 的补救手段处理。

> ⚠️ 实现陷阱：Fine-Gray 的删失分布 Ĝ 必须把**竞争事件当删失**一起估计。
> 只统计真删失（`status==0`）会让竞争事件者永远留在风险集，Ĝ 偏大、权重失真，
> sHR 与 `cmprsk::crr` 对不上。本库已按 Fine & Gray (1999) 的口径修正。

#### 2.16b 限制性立方样条 `rcs_analysis`（界面「RCS曲线的绘制」）

| 界面 | 参数 | 说明 |
|------|------|------|
| 回归模型 | `family="linear"/"logistic"/"cox"` | Cox 需 `time`/`event` |
| 连续型因变量 | `outcome` | |
| 连续型自变量 | `exposure` | |
| 定义节点数 | `knots=3/4/5` 或 `"auto"` | `auto` 在 3–5 间按 `criterion="aic"/"bic"` 选 |
| 协变量筛选设置 | `covariates` + `categorical` | |
| P 值设置 | 输出 `总体关联P`、`非线性P`，`alpha` 控制图上标注 | |
| 坐标轴、标签和字体 | `xlabel`/`ylabel`/`title` | 字体走全局 `core/fonts` |
| 曲线设置 | `color`、`alpha`（置信带透明度）、`ref`（参考值，缺省中位数） | |
| 曲线下载设置 | `export="excel"/"word"` + 图 png | |

三个结果页签：`rcs_curve`（单因素，即 `covariates=None`）、`rcs_curve`（调整后，
给了协变量）、`model_fit`（模型拟合信息：三个模型的 −2LL/AIC 与两个 LRT 的 P）。

`knots="auto"` 会额外输出 `knot_selection` 表（3/4/5 节点的 AIC/BIC），
让"为什么用 4 节点"有据可查。改变节点数后结论方向应一致，否则说明样本撑不起这条曲线。

曲线两端样本稀疏时置信区间会极宽（图上出现 1e-4 的刻度）。绘图时已裁掉 CI
宽度异常的区域，完整网格仍在 `rcs_curve` 表里。

#### 2.21c 多样本秩和检验与多重比较 `multi_rank_test`

界面五项参数一一对应：

| 界面 | 参数 | 取值 |
|------|------|------|
| 请选择分析的变量（可多选） | `vars` | 列名列表，逐个变量做整体 H 检验 |
| 请选择分组变量 | `group` | ≥3 组才有"多重比较" |
| 请选择小数位数 | `digits` | 0–4 |
| 请选择多重比较方法 | `posthoc_method` | `dunn`（默认，全体秩）/ `wilcoxon`（界面写法"wilcoxon秩和检验"，两两 Mann-Whitney）/ `none` |
| 请选择多重比较P值调整方法 | `p_adjust` | `holm`（默认）/ `bonferroni` / `fdr_bh` / `none` |
| 下载文档类型 | `export` | `excel` / `word` |

输出对齐界面两个页签：

* **数据探索**：`explore_desc`（每组 n、mean±SD、median(P25–P75)、最小/最大）、
  `normality`（Shapiro、Lilliefors、偏度、判定）、`variance`（Levene + 方差齐判读）、
  每个变量的分组直方图。
* **H 检验结果与多重比较**：`rank_desc`（各组中位数与平均秩）、`result`（H、df、P、ε²、
  各组中位数、结论；多变量同时给 `P值(FDR)`）、`posthoc`（组1/组2、平均秩差或 U、
  原始 P、校正 P）。

方法学要点：

* 整体 H 显著只说明"至少两组分布不同"，**必须**做事后比较才知道是哪两组；不做事后就写"两两有差异"是过度解读。
* `dunn` 借用全体秩，效能较高；`wilcoxon` 每对只用两组数据，更保守。两种口径的结论不一致时，
  以效应量（秩二列 r / 平均秩差）和临床意义为准，不要只挑 P 小的报。
* 4 组有 6 次两两比较，不校正时族错误率约 26%（1−0.95⁶）；Holm 是不依赖独立性的首选。
* ε² 用 `H(n+1)/(n²−1)`，非负；0.01/0.06/0.14 为小/中/大。
* 同时检验多个指标时，另给 `P值(FDR)`——十个指标里挑一个 P<0.05 是常态。

#### 2.21d 率以及可信区间的计算 `one_proportion_ci`

| 界面 | 参数 | 取值 |
|------|------|------|
| 请选择分析的变量 | `var` / `vars` | 单列或多列；**默认输出每个水平的率** |
| 请选择小数位数 | `digits` | 0–4 |
| 请选择率的95%CI估计方法 | `method` | `wilson`（默认推荐）/ `wald`（界面默认）/ `agresti` / `exact` / `jeffreys` |

* 界面默认 wald 是 R `prop.test` 的习惯，但 n·p·(1−p)<5 时区间会越界或过窄，本库对这种情况会告警。
* 直接给计数也行：`one_proportion_ci(successes=15, n=50)`，与界面外的手算场景对齐。
* 每个水平都按"该水平为阳性、其余为阴性"算，分母为该变量非缺失例数。

#### 2.21e 两个率的卡方检验 `two_proportion_test`

| 界面 | 参数 | 取值 |
|------|------|------|
| 请选择分组变量 | `group` | 恰好 2 个水平 |
| 请选择检验变量 / 分析方法 | `outcome` / `analysis` | `outcome` 阳性水平用 `positive` 指定；`analysis` = `auto`/`chi2`/`fisher` |
| 请选择小数位数 | `digits` | 0–4 |
| 请选择率的95%CI估计方法 | `ci_method` | wilson / exact / wald / agresti / jeffreys |
| 请选择两组率差的95%CI估计方法 | `rd_method` | `newcombe`（默认）/ `agresti`（Agresti-Caffo）/ `wald` |

输出 `crosstab`（四格表）、`expected`（期望频数，界面单独一张）、`group_rates`（每组率+CI）、
`two_proportion`（RD/RR/OR/NNT + 检验）。

率差 CI 三种口径：Newcombe 由两个 Wilson 区间合成，覆盖率最好；Agresti-Caffo 四格各加 0.5
后按 Wald 算，小样本/极端率更稳（与界面同名选项一致）；Wald 只在 n 大、率居中时可作对照。

#### 2.21f 多个率的卡方检验 `multi_proportion_test`

| 界面 | 参数 | 取值 |
|------|------|------|
| 请选择分组变量 | `group` | ≥3 组 |
| 请选择检验变量 / 分析方法 | `outcome` / `analysis` | `auto`/`chi2`/`fisher` |
| 请选择率的95%CI估计方法 | `ci_method` | 每组每个格子的率都给 CI（`group_rates` 长表） |
| 事后比较方法 | `posthoc_method` | `holm`（默认）/ `bonferroni` / `fdr_bh` / `none` |
| 请选择小数位数 | `digits` | 0–4 |

输出 `crosstab`、`expected`、`row_percent`、`group_rates`、`result`（χ²、df、P、Cramér's V）、
`std_residual`（看哪个格子贡献最大）、`posthoc`（**所有组对**，不是"每组 vs 其余"；
每对做 2×k 卡方，期望频数<5 且 2×2 时自动改 Fisher，再统一做 P 调整）。

* 整体卡方显著只说明"构成比不全相同"，必须看 `posthoc` 才知道哪两组不同。
* `posthoc` 给 `P值(原始)` 与 `校正P(holm)` 两列，报告时写校正后的。
* 实际是 Fisher（Freeman-Halton）的 R×C 精确检验需专门实现，当前 `analysis="fisher"`
  会给卡方结果并告警，避免悄悄换了方法。

#### 2.20b 线性回归多模型策略 `multi_model_strategy`

界面「线性回归多模型策略」的核心是**一个焦点暴露 + 一串递增校正模型**
（"增加回归模型"= 追加一组协变量）。这是观察性研究回应混杂质疑的标准排版：

| 界面 | 参数 | 说明 |
|------|------|------|
| 请选择连续型因变量 | `y` | 只研究一个结局 |
| 请选择焦点暴露因素 | `exposure` | 主效应只围绕这一个变量 |
| 增加回归模型 / 减少回归模型 | `models=[["年龄","性别"], [...]]` | 每个元素一个模型；函数自动在最前面补**未校正 Model 1** |
| 请指定分类变量 | `categorical` | 强制按分类处理（含暴露本身） |
| 统计数值小数位数 | `digits` | 0–4 |
| 下载统计三线表 | `export` | Excel / Word |

页签产出：`uni_model`（单因素模型）、`final_model`（最后一个多因素模型全系数）、
`models`（单因素 + 多模型并排，含"相对 Model 1 变化%"）、`analysis.R`（R 复现）。

三条硬规矩（都在实现里固定下来）：

1. **所有模型用同一批完整样本**（取所有协变量的并集后 dropna），样本一变，
   效应变化就分不清是校正还是换了人，`model_spec` 的 `n` 列可以直接核对。
2. **报告效应变化幅度**：相对 Model 1 变化 ≥10% 会在结论里点名，
   提示实质混杂（或中介）；变化都很小则写"结论稳健"。
3. **R²/调整 R²/ΔR²/AIC 同表给出**，只在同结局同样本下横向比较才有意义。

`family="logistic"`（OR）与 `"cox"`（HR）同样可用，模型参数表会改用
**伪 R²（McFadden）** 与 Δ伪 R²，不再给线性 R²：

| 模型 | 协变量 | 伪R²(McFadden) | AIC | Δ伪R² |
|---|---|---|---|---|
| Model 1 | 未校正 | 0.012 | 210.3 | — |
| Model 2 | 年龄、性别 | 0.135 | 188.5 | 0.123 |
| Model 3 | 年龄、性别、BMI、CRP | 0.136 | 192.4 | 0.001 |

> 伪 R² 不是"解释了多少变异"，不能与线性回归的 R² 相比；它只用于同结局、同样本下比较模型。

#### 2.20c 回归调整协变量 `adjust_covariates`

界面「Logistic 回归调整协变量」：**已经选定焦点暴露**，协变量按临床先验指定
（不是按 P 值挑的）。与 `uni_multivar` 的分工是"验证式 vs 探索式"。

| 界面 | 参数 |
|------|------|
| 请选择因变量（取值 0/1） | `y` |
| 请选择焦点暴露因素 | `exposure` |
| 请选择需要调整的协变量 | `covariates`（可多选；留空即单因素） |
| 请指定分类变量 | `categorical` |
| 统计数值小数位数 / 下载三线表 | `digits` / `export` |

页签产出：`uni`（单因素）、`multi`（调整后全模型系数）、`uni_multivar`（暴露单因素 vs 多因素并排，
带"变化%"）、`forest_adjust`（未校正 vs 校正森林图）、`analysis.R`。

- 两个模型共用同一完整样本；变化 ≥10% 会明确提示"存在实质混杂（或中介），需在讨论中解释"。
- 支持 `family="linear"`（β）与 `"cox"`（HR）。**Cox 时 `y` 可省**，只用 `time`/`event`，
  与界面「Cox回归调整协变量」（只有生存结局 + 生存时间两个下拉）一致。
- **报告纪律**：调整后的 OR 不能单独报，必须同时给未校正值，否则读者无法判断混杂的方向与强度。

> 只有"未校正 + 一个多因素"两个模型时，函数会提示再加一组递进协变量，
> 否则无法回应"是否漏校正"的质疑。

#### 2.21g 前后差值差异性分析 `prepost_analysis`

界面左侧独立菜单，与 `change_analysis` 的分工：后者是**两组 RCT + ANCOVA**，
本函数支持**多组**（≥3 组可出两两比较），重点是"基线—随访—差值"三列描述与组间比较。

| 界面 | 参数 | 取值 |
|------|------|------|
| 分组变量（可选） | `group` | 不给则只做单组前后配对 |
| 干预前基线值 / 干预后随访值 | `baseline` / `followup` | 列名（可多指标一一配对） |
| 是否正态分布 | `normality` | `auto`（逐组按差值判定）/ `normal` / `skewed` |
| 统计描述结果行列转换 | `transpose` | `row`（指标为行）/ `col`（指标为列） |
| 两两比较方法 | `posthoc` | `tukey`（默认）/ `lsd` / `bonferroni` / `scheffe` / `dunnett` / `dunn` / `wilcoxon` |
| 小数位数 / 下载类型 | `digits` / `export` | 0–4；Excel / Word |

四张表对应界面右侧四个折叠块：`desc`（统计描述：n、基线、随访、差值、组内 P）、
`delta_desc`（差值统计描述 + 95%CI）、`post_treat`（随访值两两比较）、
`post_delta`（差值两两比较，临床上更重要）。

- 差值 = 随访 − 基线；组内按差值正态性自动选配对 t 或 Wilcoxon
- 判为偏态时，参数法（Tukey/LSD 等）自动降级为 Dunn 并告警，不会悄悄用错方法
- Tukey 的 P 与 CI 来自 `scipy.stats.tukey_hsd`（已含多重比较校正）；
  Dunnett 以第一个水平为对照，P 用 Bonferroni 近似并注明与 R `multcomp` 的差异
- LSD 不控制族错误率，3 组以上会明确告警

#### 2.21h 回归森林图 `forest_plot`（对应「线性回归森林图」界面）

| 界面折叠面板 | 参数 |
|--------------|------|
| 在森林图上显示的变量 | 传入的 `rows`（每行 label/est/lo/hi/p） |
| 点估计和置信区间设置 | `marker_size`、`marker`（s/o/D）、`ci_lw`、`ref` |
| 坐标轴和标签设置 | `xlabel`、`title`、`xlim`、`log_scale`、`sort`、`show_values` |
| 其他颜色设置 | `point_color`、`ci_color`、`ref_color`、`sig_color` |
| 曲线下载设置 | `dpi`、`fmt`（png/pdf/svg） |

- 单因素/多因素两版由 `uni_multivar(plot=True)` 自动生成（`forest_uni.png`、`forest_multi.png`）
- 右侧数值列（效应值与 P）默认打开；P<0.05 的点用 `sig_color` 高亮
- `log_scale=True` 用于 OR/HR；参考线默认 logistic/cox 为 1、线性回归为 0
- `forest_from_table` 可把已有中文表（"0.31 (0.12–0.50)" 这种）反解析成数值后重画

#### 2.21i 相关分析散点图 `scatter_correlation`

| 界面 | 参数 | 取值 |
|------|------|------|
| x 轴变量 / Y 轴变量 | `x` / `y` | 列名 |
| 是否需要计算相关系数 | `compute_r` | True/False |
| 相关的方法 | `method` | `pearson` / `spearman` / `kendall` |
| 是否需要拟合趋势线 | `trend` | True/False |
| 点颜色 / 线条颜色 / 置信区间颜色 | `point_color` / `line_color` / `band_color` | 默认 `#F4A460` / `#FF6A6A` / `#FF6A6A` |

- 输出 r（或 Kendall τ）、95%CI、P、n，并写进 `corr_result` 表
- Pearson/Spearman 的 CI 用 Fisher-z；Kendall 不给 CI（无简单变换），表里写 "-"
- 趋势线为最小二乘直线，阴影是**均值 95% 置信带**（不是个体预测带，后者宽得多）
- `compute_r=False` 时只出图，不写相关系数（界面的"No"）
- `corr_matrix(method="kendall")` 同步支持 Kendall 相关矩阵

### 2.22 混合效应模型 `mixed_model`（高级版功能）

界面介绍里的"混合效应模型"已实现，用于纵向重复测量与多中心数据：

- 模型：`y = Xβ + Zb + ε`，随机截距（可选随机斜率）、ML/REML
- 输出：固定效应 β/SE/t/95%CI、方差成分（τ₀²、τ₁²、ρ、σ²）、**ICC**、边际/条件 R²
- 随机效应显著性用 LRT，并说明边界检验需 `P = 0.5×χ²(1)`
- 按组块对角计算 V，几百个中心也能跑；ICC>0.2 会提示"普通回归低估 SE"

---

#### 2.22b 纵向轨迹模型 `trajectory_lcga`

K-means 分轨迹答不上"为什么是 3 组"。本模块实现 **LCGA**（组基轨迹的可估版本），
给三样投稿必需的东西：每组轨迹参数、每个人的后验组概率、组数选择指标。

```bash
python -m kunai_std stats trajectory --data 长表.csv \
  --y 评分 --time 随访月 --subject 患者编号 --k 2,3,4 --degree 1
```

| 输出 | 内容 |
|------|------|
| `bic_table` | 各组数的 BIC/AIC/熵/AvePP/最小组占比 |
| `trajectory_params` | 各组占比、三个时点的预测值、截距与斜率 |
| `class_membership` | 每人所属组 + 最大后验概率 + 各组概率 |
| `trajectory_plot` | 各组的拟合轨迹与观测散点 |

组数不能只看 BIC：样本量大时 BIC 会持续鼓励加组。规则是"在最小组成员占比达标的模型里
取 BIC 最小者；若该模型 AvePP<0.6，退回分组更清晰的那个"，并明确提示。

LCGA 与 GBTM 的区别：LCGA 组内只有残差、没有随机斜率；同一组内个体轨迹差异大时，
应该用 GBTM（R 的 `traj`/`lcmm`）。两者选组数的逻辑与解释方式一致。

#### 2.23 公共数据库 `kunai_std.datasets`

NHANES / CHARLS / GBD 的读取、合并与设计构造。这一层只做脏活，方法学仍走
`stats.survey_*`（加权描述与加权回归）。

```python
import kunai_std as ks

# NHANES：多个 XPT 按 SEQN 合并
demo = ks.datasets.nhanes_merge({"demo": "DEMO_J.xpt", "biopro": "BIOPRO_J.xpt"})
# 多周期合并：权重自动除以周期数
pooled = ks.datasets.nhanes_cycle_weights({"2017-2018": d17, "2019-2020": d19},
                                          weight="WTMEC2YR")
design = ks.datasets.nhanes_design(pooled, weight="WTMEC2YR")
ks.stats.survey_describe(pooled, vars=["RIDAGEYR"], **design)

# CHARLS
d = ks.datasets.charls_read("charls_wave4.dta")
des = ks.datasets.charls_design(d)      # 缺权重列时返回 None，可先做未加权探索

# GBD：列名自动统一，长表转宽表
g = ks.datasets.gbd_read("IHME-GBD.csv")
g = ks.datasets.gbd_filter(g, measure="Deaths", metric="Rate",
                           location="China", year=(1990, 2021))
wide = ks.datasets.gbd_wide(g)
```

三个容易错的地方，模块里都做了拦截：

* 多周期 NHANES 不除权重 → 总权重翻倍，全国估计值虚高；
* 用 `WTMEC2YR` 分析只有问卷变量的人 → 一半样本权重为 0，方向性偏倚；
* GBD 把"数（Number）"当"率（Rate）"比较不同人口规模地区。

## 3. 与 Zstats 的差异（提前告知医生）

| 维度 | Zstats（网页版） | kunai_std |
|------|------------------|-----------|
| 运行方式 | 浏览器上传，云端计算 | 本地命令行/Python，数据不出院 |
| 可复现 | 依赖平台版本 | run_id + 参数 + 种子全落盘 |
| 二次开发 | 不可 | 每个函数可单独调用、可嵌流水线 |
| 三线表/表格导出 | 平台模板，Excel/Word 下载 | 零依赖写出 .docx/.xlsx/.html/.csv，可调字号线宽 |
| 批量差异参数 | 界面勾选 | CLI 同名参数一一对应（见 §2.5） |
| 复杂抽样设计 | 部分支持 | **有**：`survey_describe` / `survey_regression`（Python Taylor 线性化）+ R `survey` 引擎 |
| 多重插补 | 平台内置 | **有**：`impute_mice` / `impute_and_pool`（Python MICE + Rubin），R `mice` 引擎 |
| 竞争风险 | 部分模块 | **有**：CIF + Fine-Gray（Python），R `cmprsk` 引擎 |
| 倾向性评分加权 | 有 | **有**：`causal.iptw`（ATE/ATT、ESS、SMD），R `WeightIt` 引擎 |
| 序数 CFA（WLSMV） | 有 | 有，**需 R lavaan**（多分格相关 + WLSMV） |
| 多组测量等价 | 有 | 有，**需 R lavaan**（形态/弱/强 + ΔCFI） |
| 交叉滞后面板 | 有 | 有，**需 R lavaan**（观测变量 CLPM，FIML） |
| GLMM / KR 自由度 | 有 | 有，**需 R lme4/lmerTest**（泊松/二分类、KR/Satterthwaite） |
| 列线图 | 有 | 有（线性可加 logistic） |
| 混合效应模型 | 高级版有 | 有（随机截距/斜率，ML/REML） |
| 单因素+多因素一键 | 高级版有 | 有（整体 LRT + 同一样本） |

> 结论：**22 项菜单功能全部可用**；少数高级设计（复杂抽样、竞争风险、IPTW）未纳入，
> 需要时应在方案阶段改用 R/Stata 并写明，不要硬套。

---

## 3A. 什么时候交给 R（`kunai_std.rbridge`）

复杂方法在 R 里有二十年验证的实现，自己重写风险大于收益。本库的做法是：
**Python 准备数据 + 生成 R 脚本 + 读回结果**，产物仍是统一的 `Result`，换引擎不改归档流程。

| 方法 | R 包 | 入口 |
|------|------|------|
| 复杂抽样（权重/分层/PSU） | `survey` | `stats survey --engine r` 或 `r_survey_glm` / `r_survey_describe` |
| 多重插补 + Rubin | `mice` | `r_mice_pool` / `stats radv --radv-action mice` |
| Fine-Gray 竞争风险 | `cmprsk` | `r_finegray` |
| IPTW / 标准化加权 | `WeightIt` + `survey` | `r_iptw` |
| 序数 CFA（WLSMV） | `lavaan` | `r_cfa_ordinal` |
| 多组测量等价 | `lavaan` | `r_measurement_invariance` |
| 交叉滞后面板（FIML） | `lavaan` | `r_clpm` |
| GLMM（泊松/二分类） | `lme4` | `r_glmm`（支持多随机斜率） |
| LMM + Kenward-Roger | `lmerTest` | `r_lmm_kr`（支持多随机斜率） |

启用方式：

```bash
# 1) 装 R（https://cran.r-project.org/），把 Rscript 加入 PATH
# 2) 或在环境变量指定路径（Windows 示例）
set KUNAI_RSCRIPT=C://Program Files\R\R-4.4.1\bin\Rscript.exe
# 3) 装包
Rscript -e "install.packages(c('survey','mice','cmprsk','WeightIt','lavaan','lme4','lmerTest'))"
# 4) 自检
kunai-std doctor        # 最后一段显示 R 版本与可用包
```

没有 R 时：

* `survey` 命令默认 `--engine auto`：无 R 自动回退 Python（Taylor 线性化）
* `mice` / `finegray` / `iptw` 的 `--fallback` 可回退 Python 实现
* **序数 CFA、测量等价、交叉滞后、GLMM、KR 没有可靠兜底**，会明确报错并要求装 R

> 本机当前未安装 R（`kunai-std doctor` 显示"未安装"），因此 R 路径的脚本模板按各包标准 API 生成，
> 但未在本机实跑；Python 兜底路径已通过数值测试。部署到有 R 的机器后建议先跑一遍
> `stats radv --radv-action cfa ...` 做冒烟验证。

---

## 4. 数据契约（三条）

1. 一行一个受试者，第一行列名，不要合并单元格。
2. 缺失留空；`NA / - / 无` 会被读表器转成缺失，但不要依赖。
3. 二分类结局用 0/1 或 是/否；支持"阳性/阴性、死亡/存活、event/censored"。

时间列单位（天/月）必须全文统一，并在 Methods 注明；本库不改单位。

---

## 5. 文件地图

```
kunai_std/stats/
├─ common.py        检验选择、描述统计、正态性、RCS 基函数、FDR、效应量
├─ describe.py      (3) 数值变量统计描述（正态性/直方图/箱式图/QQ/分组表）
├─ merge.py         (2) 数据集合并
├─ three_line.py    (4) 三线表导出
├─ _docx_table.py       零依赖 docx 写出器
├─ table1.py            基线表
├─ compare.py       (5) 批量差异 + 定量批量 + 单变量比较
├─ uni.py               单因素+多因素一键回归
├─ mixed.py             线性混合效应模型
├─ survey.py            复杂抽样加权（Taylor 线性化）
├─ r_advanced.py        R 先进方法包装（survey/mice/cmprsk/WeightIt/lavaan/lme4）
└─ ../rbridge/          R 探测、执行、结果读回
├─ hypothesis.py    (6) 基本假设检验（α/单双侧/非劣效/分层/精确/多重比较）
├─ km.py               KM 曲线 + 中位生存时间（5 种 CI 变换）+ 风险表
├─ ph.py               PH 假设检验 + 时依系数/计数过程/分层 Cox
├─ psm_flow.py         PSM 全流程 + 条件 logit + 分层/稳健/脆弱 Cox + 前后 KM
├─ forest.py           回归森林图（单/多因素，样式可调）
├─ multimodel.py       线性回归多模型策略（递增校正 + ΔR² + 变化幅度）
├─ logistic_reg.py     Logistic 回归：二元 / 多分类(RRR) / 有序(比例优势)
├─ adjust.py           混杂校正（三模型）+ 调整协变量（focus exposure）
├─ rates.py            率及可信区间、两率（3 种 RD CI）、多率+事后两两
├─ ranks.py            多样本秩和检验（数据探索 + KW + Dunn/两两 Wilcoxon）
├─ trial.py         (7) 临床试验差值
├─ correlation.py   (8) 相关
├─ linear.py        (8) 线性回归
├─ logistic.py      (10) Logistic
├─ adjust.py        (9/11/13) 三模型混杂控制
├─ survival.py      (12) 生存分析
├─ psm.py           (14) 倾向性评分
├─ prediction.py    (15) 模型评价 + 列线图
├─ subgroup.py      (16) 亚组与森林图
├─ trend.py         (17) 趋势 + RCS
├─ threshold.py     (18) 阈值效应
├─ mediation.py     (19) 中介分析
├─ samplesize.py    (20) 样本量
├─ standardize.py   (21) 率的标准化
├─ scale.py          (1) 量表信效度：反向计分/EFA(平行分析+旋转)/CFA
├─ reliability.py   (1) 信效度入口（量表场景转 scale；评价者场景出 ICC）
└─ meta.py          (22) meta 分析
```

测试：`python -m kunai_std.tests.run_all`（34 项，含"已知真值能否还原"的数值测试）。
演示：`python -m kunai_std.examples.stats22_demo`（25 个入口一次跑完）。
