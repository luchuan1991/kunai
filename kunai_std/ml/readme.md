# `ml`

机器学习（ml）：从划分、编码、筛选到建模、评价、解释的完整链路。| 需求 | 入口 ||------|------|| 数据划分（随机/按中心/按时间） | :func:`split_cohort` / :func:`cv_folds` |

- 文件数：14，代码行数约 3050

## 文件与职责

| 文件 | 行数 | 职责 |
|---|---|---|
| `__init__.py` | 53 | 机器学习（ml）：从划分、编码、筛选到建模、评价、解释的完整链路。| 需求 | 入口 ||------|------|| 数据划分（随机/按中心/按时间） | :func:`split_cohort` / :func:`cv_folds` | |
| `curves.py` | 211 | 评估曲线：ROC / PR / 学习曲线 / 多模型 ROC 叠加。为什么不用 sklearn 的现成曲线 |
| `evaluate.py` | 218 | 二分类模型评价：指标 + Bootstrap 置信区间。指标选择说明 |
| `explain.py` | 225 | 可解释性：置换重要性 + 线性模型系数 + 单例解释（贡献分解）。为什么用置换重要性而不是 SHAP |
| `features.py` | 176 | 特征工程：编码、缺失值、标准化、筛选。三条纪律 |
| `fusion.py` | 119 | 多视图自适应融合：把 ASFF 的"softmax 可学习权重"搬到表格/多组学上。为什么要这一层 |
| `imbalance.py` | 152 | 类别不平衡：SMOTE 过采样、类别权重、不平衡体检。为什么单独成文件 |
| `models.py` | 165 | 模型库：统一接口 ``fit / predict_proba``，名字即模型。为什么保留一个纯 numpy 的 logistic |
| `queue.py` | 454 | 调参队列：批量提交、暂停、续跑、重试，进程重启不丢进度。为什么需要队列而不是"多调几次 grid_search" |
| `split.py` | 113 | 数据划分：先划分、再预处理，避免信息泄漏。三种划分 |
| `text.py` | 152 | 中文文本特征：分词、TF-IDF、结构化文本指标。为什么不用 jieba |
| `train.py` | 213 | 分类建模主流程：划分 → 编码 → 交叉验证 → 训练 → 测试集评价 → 出表出图。一次调用得到的产物 |
| `tune.py` | 239 | 超参数搜索：网格 / 随机 / 分层交叉验证。为什么需要它 |
| `workflow.py` | 560 | 全流程：三法筛选（LASSO/RF/SVM-RFE）→ 多模型训练 → 进阶分析，出 10 张投稿级图；含 CLI 入口 |

## 主要接口

| 接口 | 类型 | 所在文件 | 用途 |
|---|---|---|---|
| `roc_curve` | 函数 | `curves.py` | ROC 曲线点集与 AUC。 |
| `pr_curve` | 函数 | `curves.py` | PR 曲线与平均精度（AP）。阳性率低时 PR 曲线比 ROC 更能暴露"看起来 AUC 0.85、实际精确率 0.3"的问题。 |
| `learning_curve` | 函数 | `curves.py` | 学习曲线：样本量 vs 训练/验证 AUC。判读方式：验证曲线仍在上升 → 加样本有用；两条线间隙大且验证低 → 过拟合， |
| `cv_roc` | 函数 | `curves.py` | 把多个模型的**折外预测**画在一张 ROC 上（论文 Figure 常用）。 |
| `metrics` | 函数 | `evaluate.py` | 核心指标字典（供训练与评价共用，不落盘）。 |
| `bootstrap_auc` | 函数 | `evaluate.py` | — |
| `evaluate_binary` | 函数 | `evaluate.py` | 评价一组预测概率，返回 Result（含指标表与 ROC 数据）。 |
| `compare_two_models` | 函数 | `evaluate.py` | 两个模型 AUC 的差值与 Bootstrap 95%CI（不依赖 DeLong）。 |
| `metric_summary` | 函数 | `evaluate.py` | 单个模型的全套指标（dict，不落盘）：AUC+CI、敏感度、特异度、PPV/NPV、Brier。与 :func:`evaluate_binary` 的差别只是**返回类型**：这里给字典，方便拼一张 |
| `metrics_table` | 函数 | `evaluate.py` | 多个模型一次评价成表（每行一个模型），供论文 Table 2 直接用。 |
| `threshold_table` | 函数 | `evaluate.py` | 阈值敏感性表：同一模型在不同决策点上的敏感度/特异度/约登指数。临床落地常需要"宁可多收 20% 假阳性也不漏诊"的口径，这张表就是依据； |
| `run_ml_workflow` | 函数 | `workflow.py` | 一次跑完数据准备 → 三法筛选 → 建模 → 进阶分析，产物即论文图组（Venn/热图/ROC/混淆/校准/DCA/对比/单变量/重要性/SHAP）。 |
| `three_way_selection` | 函数 | `workflow.py` | 三法各自排序取前 N，按「≥2 法入选」定共识变量，返回三法排名与票数。 |
| `explain_model` | 函数 | `explain.py` | 训练一个模型并给出可解释性分析（置换重要性 + 系数 + 贡献图）。 |
| `shap_values` | 函数 | `explain.py` | 特征贡献（SHAP 值）：线性模型精确解，其余用蒙特卡洛采样近似。为什么自己实现 |
| `shap_summary` | 函数 | `explain.py` | SHAP 蜂群图 + 平均绝对贡献排序。 |
| `TabularEncoder` | 类 | `features.py` | 表格数据的统一编码器：数值列标准化 + 分类列独热，缺失值按策略处理。 |
| `select_features` | 函数 | `features.py` | 三步特征筛选：单变量 → 相关剪枝 → Lasso。单变量打分：二分类用 AUC（不依赖 sklearn），连续结局用 |Spearman r|。 |
| `fit_view_weights` | 函数 | `fusion.py` | 在参考集上估计各视图权重（softmax of AUC）。Args:y_ref: 二分类标签。scores_ref: 视图名 → 参考集上的预测概率（1D 数组），或 ``n×k`` 矩阵。 |
| `fuse_scores` | 函数 | `fusion.py` | 按权重加权求和（返回融合后的概率向量，未做再校准）。 |
| `fuse_views` | 函数 | `fusion.py` | 一步完成：参考集定权重 → 融合 →（可选）在测试集评价。Returns: |
| `class_weights` | 函数 | `imbalance.py` | 给两类样本算权重：``balanced`` 时少数类权重 = 多数类/少数类。 |
| `balance_report` | 函数 | `imbalance.py` | 类别比例 + 需要多少阳性样本才能让 EPV 达标。EPV<10 时，阳性样本数不足会让 Logistic 系数不稳，这是审稿人常问的点。 |
| `smote` | 函数 | `imbalance.py` | SMOTE 过采样（仅用于训练集）。 |
| `LogisticRegressionNP` | 类 | `models.py` | 纯 numpy logistic 回归（含截距），接口与 sklearn 对齐。 |
| `make_model` | 函数 | `models.py` | 按名字构造模型。``task`` ∈ {binary, multiclass, regression}。 |
| `available_models` | 函数 | `models.py` | 当前环境实际可用的模型名（用于命令行提示）。 |
| `feature_importance` | 函数 | `models.py` | 树模型的 gain/impurity 重要性；线性模型返回系数。 |
| `TuneQueue` | 类 | `queue.py` | 一个目录一个队列；``max_concurrent=1`` 时任务串行（避免 CPU 线程超卖）。 |
| `split_cohort` | 函数 | `split.py` | 返回 ``{"train": df, "val": df|None, "test": df}``。 |
| `cv_folds` | 函数 | `split.py` | 分层 K 折索引（返回 (train_idx, valid_idx) 列表，供交叉验证用）。 |
| `tokenize_zh` | 函数 | `text.py` | 中文按字切 n-gram，英文/数字按词切；返回 token 列表。 |
| `tfidf_features` | 函数 | `text.py` | 一列文本 → TF-IDF 数值矩阵（L2 归一化），返回 (特征表, 词表)。步骤与 sklearn 的 ``TfidfVectorizer`` 一致：TF → 平滑 IDF → L2 行归一化。 |
| `text_stats` | 函数 | `text.py` | 文本列体检：长度分布、重复率、高频词——先看这个再决定要不要上 TF-IDF。 |
| `add_text_features` | 函数 | `text.py` | 把文本列换成"结构指标 + TF-IDF"并回拼到原表，供表格模型直接使用。结构指标（长度/数字个数/是否含否定词）常比 TF-IDF 更有解释力，别只留向量。 |
| `train_classifier` | 函数 | `train.py` | 训练并评价一个二分类模型。 |
| `train_multiple` | 函数 | `train.py` | 一次训练多个模型并汇总比较（论文"算法对比"表）。 |
| `param_grid` | 函数 | `tune.py` | 把 ``a=[1,2], b=['x','y']`` 展开成 4 组参数的列表（笛卡尔积）。保持首次出现的顺序，便于把结果表与论文里的"参数范围"对应。 |
| `grid_search` | 函数 | `tune.py` | 穷举网格搜索：所有组合的 CV 指标全部入表，最优组单独标注。 |
| `random_search` | 函数 | `tune.py` | 随机搜索：网格空间大时（>200 组）比穷举更划算，覆盖度反而更好。 |

## 依赖

`lightgbm`、`numpy`、`pandas`、`scipy`、`sklearn`、`xgboost`

## 对外导出（`__init__.__all__`）

`split_cohort`、`cv_folds`、`TabularEncoder`、`select_features`、`make_model`、`available_models`、`feature_importance`、`train_classifier`、`train_multiple`、`metrics`、`evaluate_binary`、`bootstrap_auc`、`compare_two_models`、`metric_summary`、`metrics_table`、`threshold_table`、`explain_model`、`shap_values`、`shap_summary`、`fit_view_weights`、`fuse_scores`、`fuse_views`、`roc_curve`、`pr_curve`、`learning_curve`、`cv_roc`、`smote`、`class_weights`、`balance_report`、`param_grid`、`grid_search`、`random_search`、`TuneQueue`、`tokenize_zh`、`tfidf_features`、`text_stats`、`add_text_features`

## 使用约定

- 所有分析函数返回统一的 `Result`，产物落在 `<out>/runs/<run_id>/`（tables / figures / summary.md / metrics.json）。
- 统计与机器学习模块默认不引入重依赖；需要 torch / R 的能力会显式提示。
- 图表语言用 `ks.set_language('zh'|'en')` 切换，字体由 `core/fonts.py` 统一。
