# `stats`

临床统计（stats）：对齐 Zstats「风暴统计」22 项功能，全部本地可跑、可复现。功能对照（左侧为网站菜单，右侧为本包入口）

- 文件数：61，代码行数约 23158

## 文件与职责

| 文件 | 行数 | 职责 |
|---|---|---|
| `__init__.py` | 239 | 临床统计（stats）：对齐 Zstats「风暴统计」22 项功能，全部本地可跑、可复现。功能对照（左侧为网站菜单，右侧为本包入口） |
| `_docx_table.py` | 191 | 零依赖 .docx 三线表写出（不装 python-docx，内网也能用）。只实现三线表需要的最小 OOXML 子集 |
| `_xlsx_table.py` | 149 | 零依赖 .xlsx 写出（不装 openpyxl / xlsxwriter，内网也能导出 Excel）。只实现"一张结果表"需要的最小 OOXML 子集 |
| `adjust.py` | 496 | 混杂偏倚控制：粗模型 → 部分校正 → 全校正的三模型递进表（线性 / Logistic / Cox）。为什么必须给三列 |
| `calibration.py` | 261 | 校准度评价：Hosmer-Lemeshow、校准曲线、Brier 评分与生存校准。为什么区分度好不等于模型好 |
| `cluster.py` | 264 | 聚类分析：系统聚类（层次）、K-means、PAM 与轮廓系数。临床场景 |
| `common.py` | 413 | 统计公共件：类型判断、描述统计、效应量、检验选择。把"什么时候用 t 检验、什么时候用秩和"这类判断集中在一处，避免 11 个模块各写一遍导致同一次分析里方法不一致。 |
| `compare.py` | 643 | 组间比较：一次给出"用了什么检验、统计量多少、P 多少"。与 :mod:`kunai_std.stats.table1` 的分工 |
| `competing.py` | 735 | 竞争风险：累积发生率（CIF）、Fine-Gray 回归与竞争风险列线图。为什么不能直接做 1−KM |
| `correlation.py` | 259 | 相关性分析：矩阵、显著性、热图。临床场景里"相关性"几乎总是三件事之一：1. 两个连续变量有没有关系（Pearson/Spearman + r 与 P） |
| `dataops.py` | 218 | 数据框操作：整形、重编码、聚合、频数表与数据概览。对应临床数据清洗的日常动作 |
| `describe.py` | 242 | 数值变量统计描述：对齐 Zstats「数值变量统计描述」的五个页签。页签与实现 |
| `diagnostic.py` | 295 | 诊断试验评价：ROC/AUC（DeLong）、最佳切点、敏感度/特异度与一致性。临床问题 |
| `dimreduce.py` | 221 | 主成分分析（PCA）：降维、方差解释、载荷与得分。和因子分析的分工 |
| `discriminant.py` | 269 | 判别分析：线性判别（LDA）、二次判别（QDA）与高斯朴素贝叶斯。和 Logistic 回归的分工 |
| `explain_model.py` | 190 | 模型解释：Cox / Logistic 的 SHAP 贡献（线性模型精确解）。为什么不用 shap 包 |
| `forest.py` | 244 | 回归森林图（对应 Zstats「线性回归森林图」）。为什么不直接用亚组森林图 |
| `hypothesis.py` | 801 | 基本假设检验：对齐 Zstats「其他统计模块」的单样本/成组/配对 t、秩和、方差分析。界面参数与本模块的对应 |
| `km.py` | 329 | KM 曲线绘制与中位生存时间（对应 Zstats「KM曲线的绘制」）。界面上五个折叠面板，本模块逐一对应 |
| `linear.py` | 156 | 线性回归：系数表（β、95%CI、P、标准化 β、VIF）+ 残差诊断。为什么不用 statsmodels |
| `logistic.py` | 173 | Logistic 回归：OR 与 95%CI，附带区分度（AUC）与拟合优度（Hosmer-Lemeshow）。实现说明 |
| `logistic_reg.py` | 522 | Logistic 回归基本方法：二元 / 多分类 / 有序，三种回归类型共用一套筛选与报告。对应 Zstats「Logistic回归基本方法」界面 |
| `mediation.py` | 257 | 中介分析：暴露 → 中介变量 → 结局，拆解"直接效应"与"间接效应"。要回答的问题 |
| `merge.py` | 171 | 数据集合并：多中心/多批次数据拼表，先对齐再合并，不留"沉默的错行"。临床最常见的三种合并 |
| `meta.py` | 163 | Meta 分析：固定效应与随机效应（DerSimonian-Laird），出森林图。支持两类效应量 |
| `meta_bias.py` | 417 | Meta 分析的小研究偏倚、敏感性分析与亚组（对应界面后六个页签）。成对合并只回答"总体效应是多少"。审稿人接着会问三件事： |
| `missing.py` | 410 | 缺失值与异常值：缺失模式、MICE 多重插补、异常值识别。临床数据的两件脏活 |
| `mixed.py` | 258 | 线性混合效应模型（LMM）：重复测量 / 多中心数据的正确做法。什么时候必须用混合模型 |
| `multimodel.py` | 400 | 线性回归多模型策略：一个焦点暴露，多个递增校正模型。对应 Zstats「线性回归多模型策略」 |
| `multinom.py` | 252 | 多分类 Logistic 回归：K 类结局的 RRR、分类准确率与混淆矩阵。临床场景 |
| `nma.py` | 485 | 网状 Meta 分析（频率学派）：GLS 估计、一致性检验、节点拆分、SUCRA。为什么单独一块 |
| `nomogram_plus.py` | 392 | 增强版列线图：逐水平得分表（nomogramEx）+ 总分→风险公式（nomogramFormula）。普通列线图的痛点 |
| `nri_idi.py` | 353 | 模型比较：净重分类改善指数（NRI）与综合判别改善指数（IDI）。临床问题 |
| `penalized.py` | 375 | 惩罚回归：岭回归、LASSO、弹性网（线性 / Logistic / Cox 三种损失）。为什么需要它 |
| `ph.py` | 601 | Cox 模型的比例风险（PH）假设检验与时依协变量。为什么必须做 PH 检验 |
| `poisson.py` | 257 | Poisson 回归与负二项回归：发生率比（IRR）、过离散与零膨胀检查。什么时候用 |
| `predflow.py` | 1802 | 预测模型全流程：数据集拆分 → 训练/验证可比性 → 训练集建模 → 呈现与验证。对应 Zstats「logistic回归法预测模型」五个页签 |
| `prediction.py` | 351 | 预测模型评价：ROC/AUC、校准、DCA、列线图评分。临床预测模型的三件套（TRIPOD 要求） |
| `psm.py` | 131 | 倾向性评分匹配（PSM）：观察性研究里控制混杂的常规手段。流程与判定标准 |
| `psm_flow.py` | 1082 | PSM 全流程：匹配、均衡性诊断、匹配后回归与生存分析。对应 Zstats 的四个界面 |
| `r_advanced.py` | 506 | R 先进方法：复杂抽样、多重插补、Fine-Gray、IPTW、lavaan、GLMM。这些方法**默认走 R**（用户明确要求"R 更好就用 R"）。Python 端只做三件事： |
| `r_backend.py` | 192 | R 权威实现的薄封装：mice / glmnet / cmprsk（基于 ``kunai_std.rbridge``）。 |
| `ranks.py` | 411 | 多样本秩和检验与多重比较（对应 Zstats「多样本秩和检验与多重比较」）。界面上的三件事，对应到这里的三层 |
| `rates.py` | 621 | 率的估计与比较：率及可信区间、两个率、多个率构成比。对应 Zstats「其他统计模块」里的三个模块 |
| `reliability.py` | 185 | 信效度分析：量表类论文的必经环节（Zstats 有、kunai 原 medstat 缺）。三个指标 |
| `samplesize.py` | 392 | 样本量计算：写标书/伦理申请时最常被追问的一页。覆盖四类最常见的医学研究设计 |
| `scale.py` | 673 | 量表信效度分析：反向计分 + α系数 + 条目分析 + 相关性热图 + EFA + CFA。对齐 Zstats「量表信效度分析」界面 |
| `standardize.py` | 326 | 率的标准化：两组年龄结构不同，粗率没法直接比。核心问题 |
| `subgroup.py` | 309 | 亚组分析与森林图：回答"这个效应在所有人群里都成立吗"。必须给的三样东西 |
| `survey.py` | 329 | 复杂抽样设计（survey 加权）：权重、分层、整群（PSU）。为什么普通回归不能直接用于调查数据 |
| `survival.py` | 440 | 生存分析：KM 曲线 + Log-rank + Cox 回归（HR）。实现说明（为什么要自己写） |
| `survpred.py` | 303 | 生存模型评价：C-index、时间依赖 ROC/AUC 与生存决策曲线（DCA）。三个问题，三种答案 |
| `table1.py` | 157 | 基线表（Table 1）：临床论文的第一张表，也是审稿人最先看的地方。输出规范 |
| `three_line.py` | 137 | 一键生成规范三线表：把 Result 里的任意表直接导成 Word / HTML / CSV。三线表规范（GB/T 与国内期刊通用） |
| `threshold.py` | 338 | 阈值效应分析：暴露超过某个切点后风险才明显变化（分段线性 / 拐点回归）。临床问题长这样 |
| `trajectory.py` | 337 | 纵向轨迹模型：LCGA / 组基轨迹（GBTM 的可估版本）。为什么不用 K-means 分轨迹 |
| `trend.py` | 413 | 线性趋势分析与 RCS 曲线：连续暴露的剂量-反应关系。两块内容 |
| `trial.py` | 628 | 临床试验差值分析：前后对照/两组对照的"变化量"比较，含 ANCOVA 校正基线。为什么不能只比"终点值" |
| `uni.py` | 445 | 单因素 + 多因素一键回归：中文临床论文最常被要求的那张表。为什么单独成模块 |
| `variable_selection.py` | 297 | 临床预测模型的变量筛选：单因素筛查 → 共线性 → 逐步 AIC → LASSO 交叉验证。为什么不能"全扔进多因素" |
| `viz.py` | 252 | 出版级图形：直方图、箱线/小提琴、柱状（均值±SE）、散点+拟合、折线、热图。为什么单独抽一层 |

## 主要接口

| 接口 | 类型 | 所在文件 | 用途 |
|---|---|---|---|
| `write_docx_table` | 函数 | `_docx_table.py` | 把二维文本写成三线表 .docx。 |
| `write_xlsx_table` | 函数 | `_xlsx_table.py` | 把二维表写成单 sheet .xlsx；``rows`` 第一行为表头。 |
| `adjust_models` | 函数 | `adjust.py` | 三模型递进校正（粗模型 / 部分校正 / 全校正）。 |
| `logistic_adjusted` | 函数 | `adjust.py` | 便捷入口：Logistic 三模型（对应 Zstats「logistic 回归控制混杂偏倚」）。 |
| `linear_adjusted` | 函数 | `adjust.py` | 便捷入口：线性回归三模型（对应 Zstats「线性回归控制混杂偏倚」）。 |
| `cox_adjusted` | 函数 | `adjust.py` | 便捷入口：Cox 三模型（对应 Zstats「Cox 回归控制混杂偏倚」）。 |
| `adjust_covariates` | 函数 | `adjust.py` | 焦点暴露 + 指定协变量的单因素/多因素对照（界面「Logistic 回归调整协变量」）。与 :func:`uni_multivar` 的区别 |
| `hosmer_lemeshow` | 函数 | `calibration.py` | Hosmer-Lemeshow 拟合优度检验，返回卡方、P 值与分组明细表。 |
| `calibration_binary` | 函数 | `calibration.py` | 二分类预测概率的校准度评价。 |
| `brier_survival` | 函数 | `calibration.py` | IPW Brier 评分：处理删失的时间相关预测误差。 |
| `calibration_survival` | 函数 | `calibration.py` | 生存模型校准：各时点"预测生存率 vs KM 实际生存率"。 |
| `kmeans` | 函数 | `cluster.py` | K-means（k-means++ 初始化，多次重启取最优）。 |
| `pam` | 函数 | `cluster.py` | PAM（k-medoids）：以真实样本为中心，抗异常值。 |
| `silhouette` | 函数 | `cluster.py` | 轮廓系数 s(i)=(b−a)/max(a,b)，a=同群平均距离，b=最近异群平均距离。 |
| `ari` | 函数 | `cluster.py` | 调整兰德指数（与真实分型比对）。 |
| `cluster_analysis` | 函数 | `cluster.py` | 聚类分析一站式：选群数 → 聚类 → 群特征画像 → 可视化。 |
| `is_continuous` | 函数 | `common.py` | — |
| `split_vars` | 函数 | `common.py` | 按数据类型把变量分成 (连续, 分类)。 |
| `normality` | 函数 | `common.py` | 正态性检验。n<3 直接判为未知；n≤5000 用 Shapiro-Wilk，否则 D'Agostino。 |
| `ks_statistic` | 函数 | `common.py` | 单样本 K-S 距离 D（参数由样本估计）。 |
| `lilliefors_test` | 函数 | `common.py` | Lilliefors 校正的 K-S 正态性检验（参数估计后查表/模拟的 P 值）。普通的 K-S 检验假设均值与标准差已知；实际是用样本估计的，直接套 K-S 会**严重高估 P** |
| `normality_multi` | 函数 | `common.py` | 三套正态性检验并列给出，供"统计描述与正态性检验"模块一次出表。临床数据很少"完全正态"，单看一个 P 值容易误判，故同时报告： |
| `fdr_bh` | 函数 | `common.py` | Benjamini-Hochberg FDR 校正。批量差异分析必须给校正后 P，否则假阳性一堆。 |
| `adjust_pvalues` | 函数 | `common.py` | 多重比较 P 值调整：``none`` / ``bonferroni`` / ``holm`` / ``fdr_bh``。 |
| `cramers_v` | 函数 | `common.py` | 分类变量关联强度（卡方 → Cramér's V），补卡方只给 P 不给效应量的缺陷。 |
| `cohen_d` | 函数 | `common.py` | 两组连续变量的标准化均数差（合并标准差），用于报告效应量。 |
| `desc_continuous` | 函数 | `common.py` | — |
| `fmt_continuous` | 函数 | `common.py` | — |
| `fmt_cat` | 函数 | `common.py` | — |
| `smd_continuous` | 函数 | `common.py` | 标准化均数差（连续变量）。匹配前后均衡性用它，不用 P 值。 |
| `smd_binary` | 函数 | `common.py` | 二分类变量的 SMD。 |
| `choose_test` | 函数 | `common.py` | 两组连续变量的检验选择：先看方差齐性，再决定 t / Welch / Mann-Whitney。 |
| `choose_multi_test` | 函数 | `common.py` | 三组及以上连续变量：ANOVA 或 Kruskal-Wallis。 |
| `choose_cat_test` | 函数 | `common.py` | 分类变量：2×2 且期望频数<5 → Fisher 精确；否则卡方（含连续性校正）。 |
| `rcs_basis` | 函数 | `common.py` | 限制性立方样条基函数（Harrell 形式），用于剂量-反应曲线。只依赖 numpy，避免引入 patsy/statsmodels；返回 n×(k-2) 矩阵。 |
| `weighted_mean_cov` | 函数 | `common.py` | 加权均值与协方差（Cox 的 Newton 步要用）。 |
| `compare_groups` | 函数 | `compare.py` | 按 ``by`` 分组比较各变量。检验选择规则（写进表格的"检验方法"列，可直接抄进 Methods）： |
| `batch_compare` | 函数 | `compare.py` | 分组批量差异性分析（对齐 Zstats「分组批量差异性分析」界面参数）。 |
| `quant_compare` | 函数 | `compare.py` | 定量数据批量差异性分析（对齐 Zstats 独立模块）。与 :func:`batch_compare` 的区别：本模块**只处理定量变量**，并要求先声明 |
| `cif_estimate` | 函数 | `competing.py` | Aalen–Johansen 累积发生率估计（单组）。 |
| `cif_at` | 函数 | `competing.py` | 从 CIF 表取某时点的累积发生率（阶跃，左连续）。 |
| `finegray_fit` | 函数 | `competing.py` | Fine-Gray 亚分布风险回归（加权 Breslow 偏似然，Newton-Raphson）。 |
| `cif_predict` | 函数 | `competing.py` | 由 Fine-Gray 模型预测给定协变量在各时点的 CIF，返回 (n, len(times))。 |
| `competing_risk` | 函数 | `competing.py` | 竞争风险一站式：CIF（分组）+ 组间检验 + Fine-Gray 回归 + 列线图。 |
| `competing_ph` | 函数 | `competing.py` | 竞争风险下两条路线的比例风险检验。为什么不能只用 ``cox.zph`` |
| `corr_matrix` | 函数 | `correlation.py` | 相关矩阵 + P 值矩阵（可选热图）。 |
| `corr_test` | 函数 | `correlation.py` | 单对变量的相关检验，返回 r、95%CI、P、n（写正文时直接用）。 |
| `scatter_correlation` | 函数 | `correlation.py` | 两变量散点图 + 相关系数（对应 Zstats「相关分析」界面）。界面选项与参数一一对应 |
| `reshape_long` | 函数 | `dataops.py` | 宽表转长表（重复测量/多指标）。 |
| `reshape_wide` | 函数 | `dataops.py` | 长表转宽表（每个时点一列）。 |
| `recode_column` | 函数 | `dataops.py` | 按映射重编码（如 1=男,2=女 → 男/女）。未命中保留原值或填 default。 |
| `cut_column` | 函数 | `dataops.py` | 连续变量分箱（默认左闭右开，符合临床"18–44 岁"写法）。 |
| `aggregate_by` | 函数 | `dataops.py` | 分组聚合（均值/标准差/例数），输出长格式，便于做三线表。 |
| `sort_rows` | 函数 | `dataops.py` | — |
| `filter_rows` | 函数 | `dataops.py` | 按 pandas 表达式筛选，如 ``年龄 >= 18 and 性别 == '男'``。 |
| `standardize_columns` | 函数 | `dataops.py` | 标准化：z（均值 0/方差 1）、minmax（0–1）、robust（中位数/IQR）。 |
| `frequency_table` | 函数 | `dataops.py` | 频数表（可分组），给计数、列/行/总百分比。 |
| `crosstab` | 函数 | `dataops.py` | 行列联表 + 构成比。 |
| `duplicates` | 函数 | `dataops.py` | 返回重复行（保留首次出现之外的记录），用于核查重复入组。 |
| `data_profile` | 函数 | `dataops.py` | 变量概览：类型、缺失、唯一值、分布与偏度。 |
| `dataops` | 函数 | `dataops.py` | 数据框操作统一入口（供 CLI / 门户调用），结果写入 run 目录。 |
| `describe_data` | 函数 | `describe.py` | 输出描述表 + 正态性表（+ 分组描述表），并按需求画直方图/箱式图/QQ 图。 |
| `roc_delong` | 函数 | `diagnostic.py` | AUC 与 DeLong 95%CI。 |
| `compare_auc_paired` | 函数 | `diagnostic.py` | 两个指标在同一批样本上的 AUC 差异（配对 DeLong 检验）。 |
| `diagnostic_test` | 函数 | `diagnostic.py` | 诊断试验主入口（连续指标；二分类指标也支持）。 |
| `agreement` | 函数 | `diagnostic.py` | 两种检验方法的一致性：Kappa、PABAK、McNemar 检验。 |
| `auc_compare_table` | 函数 | `diagnostic.py` | 多个模型的 AUC 两两配对 DeLong 检验表（含 BH 校正 q）。三模型两两比较共 3 次检验，不校正时假阳性率约 14%。表里同时给 P 与 q， |
| `kmo_bartlett` | 函数 | `dimreduce.py` | KMO 取样适切性与 Bartlett 球形检验。 |
| `pca_analysis` | 函数 | `dimreduce.py` | 主成分分析：方差解释、载荷、得分与碎石图。 |
| `factor_analysis` | 函数 | `dimreduce.py` | 探索性因子分析入口：委托 :func:`kunai_std.stats.scale.efa`，补 KMO 与得分。与量表模块共用同一实现，避免同一批条目在两处算出不同的载荷。 |
| `lda_fit` | 函数 | `discriminant.py` | 线性判别分析：合并协方差 + 类先验，返回判别方向与预测函数所需参数。 |
| `predict_lda` | 函数 | `discriminant.py` | LDA 后验概率与类别预测。 |
| `qda_fit` | 函数 | `discriminant.py` | 二次判别分析：每类单独协方差。 |
| `predict_qda` | 函数 | `discriminant.py` | — |
| `nb_fit` | 函数 | `discriminant.py` | 高斯朴素贝叶斯（类内对角协方差）。 |
| `predict_nb` | 函数 | `discriminant.py` | — |
| `discriminant_analysis` | 函数 | `discriminant.py` | 判别分析主入口：LDA / QDA / 朴素贝叶斯，含交叉验证与判别图。 |
| `shap_linear` | 函数 | `explain_model.py` | 线性模型的精确 SHAP 值。 |
| `shap_table` | 函数 | `explain_model.py` | 重要性与个体贡献两张表。 |
| `shap_summary` | 函数 | `explain_model.py` | 蜂群图 + 重要性排序（SHAP summary plot）。 |
| `forest_plot` | 函数 | `forest.py` | 画一张回归森林图并（可选）写入 Result。 |
| `forest_from_table` | 函数 | `forest.py` | 把中文结果表（"β(95%CI)" 一列文本）转成 forest_plot 需要的数值行。识别 ``1.23（0.45–2.01）``、``1.23 (0.45-2.01)`` 等写法； |
| `one_sample_t` | 函数 | `hypothesis.py` | 单样本 t 检验（或 Wilcoxon 符号秩）：样本均值是否等于给定值。 |
| `paired_test` | 函数 | `hypothesis.py` | 配对 t / Wilcoxon 符号秩。``method`` ∈ auto / t / wilcoxon。 |
| `independent_test` | 函数 | `hypothesis.py` | 两组独立连续变量比较（t / Welch / Mann-Whitney），支持非劣效与分层。 |
| `chi_square_test` | 函数 | `hypothesis.py` | 分类变量关联：卡方 / 连续校正卡方 / Fisher 精确 + Cramér's V + 标化残差。 |
| `mcnemar_test` | 函数 | `hypothesis.py` | 配对分类资料（同一批人前后两次阳性/阴性）用 McNemar。 |
| `variance_test` | 函数 | `hypothesis.py` | 方差齐性：Levene（稳健，默认）/ Bartlett（正态时更有效）/ Fligner（非参数）。 |
| `anova_test` | 函数 | `hypothesis.py` | 多组连续变量比较：ANOVA（Tukey/LSD）或 Kruskal-Wallis（Dunn），支持 P 调整。 |
| `hypothesis_test` | 函数 | `hypothesis.py` | 统一入口：``kind`` ∈ :data:`KINDS`。 |
| `surv_ci` | 函数 | `km.py` | 按指定尺度变换给出 S(t) 的置信区间。``se`` 是 Greenwood 的 SE(S)。 |
| `curve_with_ci` | 函数 | `km.py` | KM 曲线 + 指定尺度的置信区间。 |
| `median_with_ci` | 函数 | `km.py` | 中位数与它的置信区间：CI 曲线与 0.5 的交点（与 R survfit 一致）。 |
| `km_analysis` | 函数 | `km.py` | KM 曲线 + 中位生存时间表（界面「KM曲线的绘制」）。 |
| `design_matrix` | 函数 | `linear.py` | 构造带截距的设计矩阵，返回 (X, 列名, 参考水平说明)。 |
| `ols` | 函数 | `linear.py` | 普通最小二乘回归。会自动剔除含缺失的行（并报告剔除数量），不做事先插补——插补策略应显式选择。 |
| `logit_fit` | 函数 | `logistic.py` | Newton-Raphson 拟合 logistic 回归。返回参数、SE、协方差、收敛信息。 |
| `predict_proba` | 函数 | `logistic.py` | — |
| `logit` | 函数 | `logistic.py` | Logistic 回归主入口。``y`` 需为二分类（0/1、是/否、阳性/阴性均可）。 |
| `ordinal_fit` | 函数 | `logistic_reg.py` | 比例优势（累积 logit）模型拟合，Newton-Raphson + 步长减半。 |
| `logistic_regression` | 函数 | `logistic_reg.py` | Logistic 回归基本方法（界面「Logistic回归基本方法」）。 |
| `mediation_analysis` | 函数 | `mediation.py` | 中介分析主入口。 |
| `merge_datasets` | 函数 | `merge.py` | 合并多个数据框并报告对齐/匹配/去重结果。 |
| `meta_analysis` | 函数 | `meta.py` | 合并多个研究的效应量。 |
| `meta_bias` | 函数 | `meta_bias.py` | 漏斗图与发表偏倚检验（界面「漏斗图」「小研究偏倚」两个页签）。输出 |
| `meta_sensitivity` | 函数 | `meta_bias.py` | 逐一剔除与亚组分析（界面「敏感性分析」「亚组分析」「研究权重」三个页签）。输出 |
| `missing_summary` | 函数 | `missing.py` | 逐变量缺失汇总。 |
| `missing_patterns` | 函数 | `missing.py` | 缺失模式统计：哪些变量组合同时缺失、各多少例。 |
| `missing_report` | 函数 | `missing.py` | 缺失数据报告：比例、模式、缺失与其它变量的关联（提示是否 MCAR）。 |
| `detect_outliers` | 函数 | `missing.py` | 单变量或多变量异常值识别（不自动删除）。多变量用 ``method="mahalanobis"``：马氏距离超过 χ²(p, 0.975) 视为异常点。 |
| `winsorize` | 函数 | `missing.py` | 缩尾处理：把极端值压到指定分位点（保留样本、限制杠杆）。 |
| `impute_mice` | 函数 | `missing.py` | 链式方程多重插补（MICE）。 |
| `pool_estimates` | 函数 | `missing.py` | 对 m 份插补数据分别建模，按 Rubin 规则合并系数。 |
| `impute_and_pool` | 函数 | `missing.py` | 一步完成 MICE + 建模 + Rubin 合并（论文可直接引用的表）。 |
| `mixed_model` | 函数 | `mixed.py` | 线性混合效应模型（随机截距，可选随机斜率）。 |
| `multi_model_strategy` | 函数 | `multimodel.py` | 线性回归多模型策略（界面「线性回归多模型策略」）。 |
| `multinom_fit` | 函数 | `multinom.py` | 多项 Logistic 的 Newton-Raphson 拟合。 |
| `predict_multinom` | 函数 | `multinom.py` | 给定设计矩阵与系数矩阵，返回 (n, K) 类别概率。 |
| `multinom` | 函数 | `multinom.py` | 多项 Logistic 回归主入口。 |
| `nma_from_arms` | 函数 | `nma.py` | 把"每行一个臂"的二分类数据转成对比格式（logOR/logRR + SE）。零事件臂按 ``cc`` 做连续性校正（默认 0.5），这是 RevMan 的老做法； |
| `network_meta` | 函数 | `nma.py` | 网状 Meta 分析（频率学派 GLS）。 |
| `NomogramModel` | 类 | `nomogram_plus.py` | 可计算的风险评分卡（列线图的程序化版本）。 |
| `nomogram_ex` | 函数 | `nomogram_plus.py` | 增强版列线图：逐水平得分表 + 总分风险映射 + 可复现公式。 |
| `nomogram_cox` | 函数 | `nomogram_plus.py` | Cox 列线图：把 HR 换算成得分，总分读 3 个时点的预测生存率。与 Logistic 列线图的差别仅在最后一步：``S(t|总分)=exp(−H₀(t)·exp(lp))``， |
| `ks_cindex` | 函数 | `nomogram_plus.py` | 内部用的 Harrell C-index（避免循环导入）。 |
| `nri_binary` | 函数 | `nri_idi.py` | 二分类结局的 NRI（分类 + 连续）与 IDI，Bootstrap 置信区间。 |
| `nri_survival` | 函数 | `nri_idi.py` | 生存结局在 ``t0`` 时刻的 NRI/IDI（IPW 处理删失）。 |
| `nri_idi` | 函数 | `nri_idi.py` | 比较两个模型的增量价值（NRI + IDI），一次给齐表、图、结论。二分类：直接传 ``y``（0/1）与两个模型的预测概率。 |
| `penalized_regression` | 函数 | `penalized.py` | 惩罚回归（岭 / LASSO / 弹性网）一站式。 |
| `schoenfeld_residuals` | 函数 | `ph.py` | Schoenfeld 残差：每个事件时刻返回一行 (x_i − 风险集加权均值)。 |
| `cox_zph` | 函数 | `ph.py` | 比例风险假设检验（等价 R ``cox.zph``）。 |
| `cox_timevarying` | 函数 | `ph.py` | 时依系数 Cox：``η(t)=βx+γ·x·g(t)``，用来看 HR 随时间怎么变。 |
| `cox_counting` | 函数 | `ph.py` | 计数过程（start, stop] 的 Cox：协变量随时间变化时用这个。典型场景：同一患者多段随访、每次随访用药剂量不同、住院期间是否发生并发症。 |
| `cox_stratified` | 函数 | `ph.py` | 分层 Cox：``h(t|x)=h₀ₖ(t)exp(βx)``，各层基线风险独立（对应 R ``strata()``）。 |
| `poisson_fit` | 函数 | `poisson.py` | Poisson 回归 IRLS 拟合（log 链接）。 |
| `nb_fit` | 函数 | `poisson.py` | 负二项（NB2）回归：θ 由剖面似然估计。 |
| `poisson_regression` | 函数 | `poisson.py` | Poisson / 负二项回归主入口。 |
| `check_auc_order` | 函数 | `predflow.py` | 检查三段性能的顺序是否合理，返回诊断结论。规矩：**测试集不能好于训练集**。训练集是模型"看过"的数据，表观性能本应最高； |
| `split_dataset` | 函数 | `predflow.py` | 把数据拆成训练集（/测试集/）验证集（界面「数据集拆分」）。 |
| `compare_sets` | 函数 | `predflow.py` | 比较训练集与验证集的基线（界面「训练集和验证集的比较」）。输出每个变量的两集描述、**SMD** 与 P 值。判断可比性看 SMD（<0.1 视为均衡）， |
| `train_screen` | 函数 | `predflow.py` | 只在训练集里做「单因素筛选 → 多因素 logistic」（界面「训练集统计分析」）。 |
| `fit_logistic_prediction` | 函数 | `predflow.py` | 在训练集上拟合 logistic 预测模型，给出系数、拟合优度、公式与森林图。输出 |
| `validate_prediction` | 函数 | `predflow.py` | 用训练集拟合的模型评价训练/测试/验证三集（界面「模型呈现、评价与验证」）。三集的角色不同，报告口径也不同： |
| `prediction_flow` | 函数 | `predflow.py` | 把五个页签一次跑完：拆分 → 比较 → 筛选 → 建模 → 验证。变量筛选在训练集完成，最终模型只使用筛选后入选的变量；若一个都没入选 |
| `fit_cox_prediction` | 函数 | `predflow.py` | 在训练集上拟合 Cox 预测模型（界面「Cox回归预测模型」）。输出 |
| `validate_cox_prediction` | 函数 | `predflow.py` | Cox 模型的呈现、评价与验证（界面「模型呈现、评价与验证」）。支持训练/测试/验证三集。三集分工与 logistic 版一致：训练集拟合，测试集调参， |
| `cox_prediction_flow` | 函数 | `predflow.py` | Cox 预测模型五步一次跑完（对应「Cox回归法预测模型」五个页签）。与 logistic 版的差别：结局是 (time, event)，核心指标换成 C-index 与时间依赖 AUC， |
| `prediction_model` | 函数 | `prediction.py` | 评价一个已训练模型的预测概率。 |
| `nomogram` | 函数 | `prediction.py` | Logistic 列线图（nomogram）：把回归系数换算成"打分卡"，床旁可手算。做法（与 rms::nomogram 同思路） |
| `psm` | 函数 | `psm.py` | 执行 PSM 并输出均衡性诊断。 |
| `caliper_text` | 函数 | `psm.py` | — |
| `match_ps` | 函数 | `psm_flow.py` | 估计 PS 并做卡钳最近邻匹配。返回数据、配对、PS 与卡钳。 |
| `psm_analysis` | 函数 | `psm_flow.py` | PSM 匹配 + 匹配前后诊断（界面「PSM匹配」）。六个页签与本函数的产出 |
| `cond_logit_fit` | 函数 | `psm_flow.py` | 条件 logistic 回归（每层 1 例病例 + ≥1 对照）。对数似然 ``Σ_k [βx_case − log Σ_{j∈k} e^{βx_j}]``，层内协变量自动条件掉。 |
| `cox_cluster_robust` | 函数 | `psm_flow.py` | Cox + 按簇（配对 ID）聚类稳健方差（三明治）。普通 Cox 假设个体独立；匹配后同一个人与配对对照不独立，SE 会被低估。 |
| `logit_cluster_robust` | 函数 | `psm_flow.py` | 常规 logistic + 按簇聚类稳健方差（三明治）。条件 logistic 只利用「层内结局不一致」的对。结局罕见时（如 ICU 死亡、 |
| `cox_frailty_fit` | 函数 | `psm_flow.py` | Gamma 脆弱模型（Klein 1992 EM）。第 k 个簇的脆弱项 z_k ~ Gamma(1/θ, θ)（均值 1、方差 θ）。 |
| `psm_regression` | 函数 | `psm_flow.py` | PSM 后回归分析（界面「PSM后回归分析」）。 |
| `psm_survival` | 函数 | `psm_flow.py` | PSM 后生存分析（界面「PSM后生存分析」）。 |
| `psm_km` | 函数 | `psm_flow.py` | PSM 前后生存曲线（界面「PSM后生存曲线」，数据集选 PSM前 / PSM后）。 |
| `r_survey_describe` | 函数 | `r_advanced.py` | 加权描述（R ``survey::svymean``）。 |
| `r_survey_glm` | 函数 | `r_advanced.py` | 加权回归（R ``survey::svyglm``）。``family`` linear/logistic。 |
| `r_mice_pool` | 函数 | `r_advanced.py` | 多重插补 + Rubin 合并（R ``mice`` + ``pool``）。 |
| `r_finegray` | 函数 | `r_advanced.py` | 竞争风险 Fine-Gray 子分布风险模型（R ``cmprsk::crr``）。 |
| `r_iptw` | 函数 | `r_advanced.py` | 倾向评分加权（R ``WeightIt`` + ``survey``），输出加权效应与平衡诊断。 |
| `r_cfa_ordinal` | 函数 | `r_advanced.py` | 验证性因子分析（R ``lavaan``）：序数条目用 WLSMV + 多分格相关。 |
| `r_measurement_invariance` | 函数 | `r_advanced.py` | 多组测量等价性：形态 → 弱（载荷相等）→ 强（截距相等），ΔCFI/ΔRMSEA 判定。 |
| `r_clpm` | 函数 | `r_advanced.py` | 交叉滞后面板模型（观测变量版 CLPM），FIML 处理缺失。模型：``X2 ~ a*X1 + b*Y1``、``Y2 ~ c*Y1 + d*X1``，并估计同期相关与自回归。 |
| `r_glmm` | 函数 | `r_advanced.py` | 广义线性混合模型（R ``lme4::glmer``）：随机截距，可加多个随机斜率。 |
| `r_lmm_kr` | 函数 | `r_advanced.py` | 线性混合模型 + Kenward-Roger 自由度（R ``lmerTest``），支持多随机斜率。 |
| `has_r_package` | 函数 | `r_backend.py` | 检测单个 R 包（``r_status`` 只预检常用包，glmnet 等需单独查）。 |
| `resolve_engine` | 函数 | `r_backend.py` | 决定实际引擎，返回 (``"r"``/``"python"``, 说明)。 |
| `r_mice` | 函数 | `r_backend.py` | 调用 ``mice::mice`` 做多重插补，返回与 Python 版同构的字典。 |
| `r_glmnet` | 函数 | `r_backend.py` | 调用 ``glmnet::cv.glmnet``（书中口径），返回系数、λ 与 CV 曲线。 |
| `r_crr` | 函数 | `r_backend.py` | 调用 ``cmprsk::crr`` 拟合 Fine-Gray 亚分布风险模型。 |
| `r_doctor` | 函数 | `r_backend.py` | R 状态摘要（供文档与排查用）。 |
| `dunn_test` | 函数 | `ranks.py` | Dunn 事后两两比较（基于全体秩，含并列校正）。 |
| `wilcoxon_pairs` | 函数 | `ranks.py` | 两两 Mann-Whitney U（界面「多重比较方法 = wilcoxon 秩和检验」）。与 Dunn 的区别：每对只用这两组的数据重排秩，不借用其他组的信息，所以更保守。 |
| `multi_rank_test` | 函数 | `ranks.py` | 多样本秩和检验（Kruskal-Wallis）+ 数据探索 + 多重比较。 |
| `multi_rank_overview` | 函数 | `ranks.py` | 只做数据探索（不检验）：给"该不该用秩和检验"提供依据。界面左侧是检验入口，右侧第一个页签就是这组表；单独拆出来是为了在 |
| `rate_ci` | 函数 | `rates.py` | 单个率的置信区间（供其他模块复用的公共入口）。 |
| `one_proportion_ci` | 函数 | `rates.py` | 率及其置信区间（界面「率以及可信区间的计算」）。三种输入 |
| `two_proportion_test` | 函数 | `rates.py` | 两个率的比较（界面「两个率的卡方检验」）。 |
| `multi_proportion_test` | 函数 | `rates.py` | 多个率/构成比的 R×C 卡方 + 事后两两比较（界面「多个率的卡方检验」）。 |
| `cronbach_alpha` | 函数 | `reliability.py` | Cronbach's α 与逐条目诊断。``items`` 每列一个条目、每行一个受试者。 |
| `icc21` | 函数 | `reliability.py` | ICC(2,1)：双向随机效应、单个评价者、绝对一致性。 |
| `kmo_bartlett` | 函数 | `reliability.py` | KMO 抽样充分性 + Bartlett 球形检验。 |
| `reliability` | 函数 | `reliability.py` | 信效度分析（量表场景直达 :func:`kunai_std.stats.scale.scale_analysis`）。 |
| `two_proportions` | 函数 | `samplesize.py` | 两组率比较（卡方/正态近似）。返回每组所需样本量与合计。 |
| `two_means` | 函数 | `samplesize.py` | 两组均数比较。``delta`` 为预期差值（绝对值），``sd`` 为共同标准差。 |
| `cox_events` | 函数 | `samplesize.py` | Cox 回归所需**事件数**（Schoenfeld），并给出等分配的样本量下限。 |
| `diagnostic_accuracy` | 函数 | `samplesize.py` | 诊断试验：估计灵敏度/特异度到指定精度（±precision）所需样本量。 |
| `one_proportion` | 函数 | `samplesize.py` | 单组率估计（横断面调查）：把率估计到 ±precision 所需样本量。 |
| `one_mean` | 函数 | `samplesize.py` | 单组均数估计：把均值估计到 ±precision 所需样本量。 |
| `correlation` | 函数 | `samplesize.py` | 相关分析：检出相关系数 r 所需样本量（Fisher z 变换）。 |
| `case_control` | 函数 | `samplesize.py` | 病例对照：已知对照暴露率 p0 与预期 OR，估计病例与对照各需多少。 |
| `noninferiority` | 函数 | `samplesize.py` | 非劣效试验（率的单侧检验）：试验组不差于对照组超过 margin。 |
| `one_proportion_test` | 函数 | `samplesize.py` | 单组率检验（``H0: p=p0`` vs ``H1: p=p1``），界面「单样本率估计」。与 :func:`one_proportion`（精度法）不同：这里给的是**检验效能**口径， |
| `one_mean_test` | 函数 | `samplesize.py` | 单组均数检验（``H0: μ=μ0`` vs ``H1: μ=μ1``），界面「单样本均数」。n = (z_{1−α/2} + z_{1−β})² σ² / (μ1−μ0)² |
| `cox_sample_size` | 函数 | `samplesize.py` | Cox 生存分析：先算所需事件数，再按事件率换算总人数（界面「Cox回归样本量」）。 |
| `prediction_model_riley` | 函数 | `samplesize.py` | 预测模型开发所需样本量（Riley 2020），界面「预测模型样本量」。 |
| `epv_rule` | 函数 | `samplesize.py` | 按 EPV（每个变量的事件数）反推样本量，界面「EPV 样本量」。 |
| `sample_size` | 函数 | `samplesize.py` | 统一入口：``kind`` ∈ {proportions, means, one_proportion, one_mean, |
| `reverse_score` | 函数 | `scale.py` | 把反向条目转成正向：``x' = min + max − x``。Likert 5 点（1–5）与 4 点（0–3）都能处理：给了 ``scale_min/max`` 就用给定范围， |
| `parallel_analysis` | 函数 | `scale.py` | Horn 平行分析：保留"实际特征值 > 随机数据同阶特征值 95 分位"的因子。比 Kaiser 准则（特征值>1）稳得多——后者在条目多时严重高估因子数。 |
| `rotate_loadings` | 函数 | `scale.py` | 统一旋转入口：``oblimin``（quartimin）或 ``varimax``。 |
| `efa` | 函数 | `scale.py` | 主轴因子法 EFA + 旋转。``n_factors=None`` 时用平行分析自动推荐。 |
| `cfa` | 函数 | `scale.py` | 单层验证性因子分析（ML）。 |
| `scale_analysis` | 函数 | `scale.py` | 量表信效度一站式：反向计分 → α/条目分析 → 相关热图 → EFA → CFA。 |
| `rate_standardization` | 函数 | `standardize.py` | 粗率、直接标化率、间接标化率（SMR）一次算齐。 |
| `subgroup_analysis` | 函数 | `subgroup.py` | 按多个亚组变量分层，输出效应值、交互 P 与森林图（界面「亚组分析及森林图」）。 |
| `survey_describe` | 函数 | `survey.py` | 加权描述：连续变量给加权均值，分类变量给加权率（含设计校正 CI）。 |
| `survey_regression` | 函数 | `survey.py` | 加权回归（线性 / Logistic），三明治方差按 PSU 线性化。 |
| `km_curve` | 函数 | `survival.py` | 单组 KM 曲线：返回 time / n_risk / n_event / surv / ci_low / ci_high。 |
| `median_survival` | 函数 | `survival.py` | — |
| `logrank` | 函数 | `survival.py` | k 组 Log-rank 检验，返回 (chi2, p, df)。 |
| `cox_fit` | 函数 | `survival.py` | Cox 比例风险模型（Breslow ties）。返回 beta / se / loglik / 迭代信息。 |
| `survival_analysis` | 函数 | `survival.py` | 生存分析一站式：KM（可分组）+ Log-rank + Cox（可选多因素）。 |
| `nelson_aalen` | 函数 | `survival.py` | Nelson-Aalen 累积风险估计（与 KM 互补：看累积事件强度而非生存概率）。临床用途：KM 在事件稀疏的早/晚期会呈阶梯状平台，累积风险曲线能更直观地看 |
| `life_table` | 函数 | `survival.py` | 寿命表：按等距时间区间汇总期初人数、事件、删失与区间生存率。 |
| `dummy_encode` | 函数 | `survival.py` | 把分类变量转哑变量（drop_first），返回 (新数据, 新增的哑变量列名)。 |
| `cox_regression` | 函数 | `survival.py` | Cox 比例风险模型基本方法（界面「cox比例风险模型基本方法」）。与 :func:`survival_analysis` 的分工 |
| `cox_strata_fit` | 函数 | `survival.py` | 分层 Cox（Breslow）：各层有自己的基线风险，β 全层共享。 |
| `c_index` | 函数 | `survpred.py` | Harrell 一致性指数及其 Bootstrap 置信区间。 |
| `risk_to_prob` | 函数 | `survpred.py` | 把风险评分转成各时点的事件概率 (n, len(times))，供校准与 DCA 使用。用 Breslow 基线：``S_i(t)=exp(−H₀(t)·exp(lp_i−mean(lp)))``。 |
| `time_auc` | 函数 | `survpred.py` | 时间依赖 AUC（cumulative/dynamic，IPW）。 |
| `time_roc` | 函数 | `survpred.py` | t0 时刻的 ROC 曲线点（IPW 加权 TPR/FPR）。 |
| `survival_dca` | 函数 | `survpred.py` | 时间依赖决策曲线净获益。 |
| `survival_prediction` | 函数 | `survpred.py` | 生存模型评价一站式：C-index + 时间 AUC + 校准 + DCA。 |
| `table1` | 函数 | `table1.py` | 生成基线表。 |
| `three_line_table` | 函数 | `three_line.py` | 把一张表导出为三线表文件（默认 .docx + .html + .csv 三份）。 |
| `threshold_analysis` | 函数 | `threshold.py` | 分段线性（阈值效应）分析。 |
| `trajectory_lcga` | 函数 | `trajectory.py` | 组基轨迹（LCGA）：自动选组数，输出轨迹参数、分组与轨迹图。 |
| `linear_trend` | 函数 | `trend.py` | 等级/连续暴露的线性趋势检验（P for trend）。 |
| `rcs_analysis` | 函数 | `trend.py` | 限制性立方样条：总体关联 P、非线性 P、曲线与 95%CI。 |
| `change_analysis` | 函数 | `trial.py` | 临床试验差值分析。 |
| `prepost_analysis` | 函数 | `trial.py` | 前后差值差异性分析（对应 Zstats 同名模块）。与 :func:`change_analysis` 的分工 |
| `uni_multivar` | 函数 | `uni.py` | 一键完成"单因素筛选 + 多因素校正"。 |
| `univariate_screen` | 函数 | `variable_selection.py` | 逐变量单因素分析（Logistic=OR / 线性=β / Cox=HR）。 |
| `stepwise` | 函数 | `variable_selection.py` | 基于 AIC 的逐步回归，返回 (最终变量, 过程表)。 |
| `variable_selection` | 函数 | `variable_selection.py` | 变量筛选四步法一站式（Ch2 的完整流程）。 |
| `histogram` | 函数 | `viz.py` | 直方图（可分组叠加密度曲线）。 |
| `boxplot` | 函数 | `viz.py` | 箱线图（或小提琴图），可分组。 |
| `barplot` | 函数 | `viz.py` | 柱状图 + 误差棒（均值±SE 或 ±SD）。 |
| `scatter` | 函数 | `viz.py` | 散点图 + 线性拟合与 95% 置信带。 |
| `lineplot` | 函数 | `viz.py` | 折线图：每个 x 水平给均值±SE（重复测量/剂量趋势）。 |
| `corr_heatmap` | 函数 | `viz.py` | 相关矩阵热图（下三角+数值）。 |
| `qqplot` | 函数 | `viz.py` | 正态 Q-Q 图。 |
| `ecdf` | 函数 | `viz.py` | 经验累积分布曲线。 |
| `paired_plot` | 函数 | `viz.py` | 配对前后连线图（每个病例一条线），看个体变化方向。 |
| `viz` | 函数 | `viz.py` | 图形统一入口：给定数据与图形类型，返回带图的 Result。 |

## 依赖

`matplotlib`、`numpy`、`pandas`、`scipy`

## 对外导出（`__init__.__all__`）

`merge_datasets`、`describe_data`、`three_line_table`、`table1`、`compare_groups`、`batch_compare`、`quant_compare`、`uni_multivar`、`mixed_model`、`forest_plot`、`forest_from_table`、`prepost_analysis`、`scatter_correlation`、`km_analysis`、`cox_regression`、`surv_ci`、`curve_with_ci`、`median_with_ci`、`cox_zph`、`cox_timevarying`、`cox_counting`、`cox_stratified`、`schoenfeld_residuals`、`multi_model_strategy`、`logistic_regression`、`ordinal_fit`、`adjust_covariates`、`competing_ph`、`psm_analysis`、`psm_regression`、`psm_survival`、`psm_km`、`match_ps`、`cond_logit_fit`、`cox_cluster_robust`、`cox_frailty_fit`、`hypothesis_test`、`one_sample_t`、`paired_test`、`independent_test`、`chi_square_test`、`mcnemar_test`、`variance_test`、`anova_test`、`change_analysis`、`corr_matrix`、`corr_test`、`ols`、`logit`、`logit_fit`、`predict_proba`、`adjust_models`、`linear_adjusted`、`logistic_adjusted`、`cox_adjusted`、`survival_analysis`、`km_curve`、`logrank`、`median_survival`、`cox_fit`…

## 使用约定

- 所有分析函数返回统一的 `Result`，产物落在 `<out>/runs/<run_id>/`（tables / figures / summary.md / metrics.json）。
- 统计与机器学习模块默认不引入重依赖；需要 torch / R 的能力会显式提示。
- 图表语言用 `ks.set_language('zh'|'en')` 切换，字体由 `core/fonts.py` 统一。
