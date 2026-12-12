# kunai_std · 医学 AI 标准代码库

> 十五条能力线，一套接口，一个产物目录。目标：**临床医生不必写代码，方法学同事不必重写管线。**
>
> 版本 0.1.0 · 适配 CPU / NVIDIA CUDA / 华为昇腾 NPU · 纯 Python，核心只依赖 numpy/pandas/scipy

---

## 1. 它解决什么问题

医学 AI 的代码通常散在三类地方：统计用 SPSS/R，机器学习用一堆 notebook，深度学习用另一个仓库。
结果是**同一次研究里三套口径**：基线表用 mean±SD、模型论文里写 median(IQR)；训练集做了标准化、
验证集忘了；AUC 有三个人算出三个值。

本库的做法是把十五条线收进一个包，并强制统一四件事：

| 统一项 | 具体约定 |
|--------|---------|
| **接口** | 每个能力都是 `func(...) -> Result`，参数用列名，不用 numpy 数组 |
| **产物** | 每次运行落到 `<out>/runs/<run_id>/`：`tables/` `figures/` `metrics.json` `summary.md` |
| **口径** | 检验选择、缺失处理、阈值、置信区间方法都在一处定义，不在各模块各写一套 |
| **设备** | NPU/CUDA/CPU 只在 `core/device.py` 判断一次，业务代码不出现 `cuda` 字样 |

---

## 2. 安装

```bash
# 最小安装（统计 + 机器学习基线 + 知识图谱 + 大模型客户端 + 智能体）
pip install -e .

# 加传统机器学习模型库（RF/XGB/LGBM/SVM）
pip install -e ".[ml]"

# 深度学习（NPU 环境请勿用这条装 torch，先按 ../README.md §4.3 装 torch + torch_npu）
pip install -e ".[dl]"
```

自检：

```bash
kunai-std doctor          # 依赖 + 设备 + 六线就绪度
kunai-std list            # 能力清单（✓ 就绪 / · 缺依赖）
```

> `kunai-std` 是安装后的命令；没装也能用 `python -m kunai_std <...>`。

---

## 3. 十五条线：30 秒速查

```bash
# 1 临床统计
kunai-std stats table1   --data 数据.csv --by 分组
kunai-std stats survival --data 数据.csv --time 随访月 --event 结局 --group 分组
kunai-std stats logit    --data 数据.csv --y 结局 --xs 年龄,CRP,分组 --categorical 分组

# 2 机器学习
kunai-std ml train   --data 数据.csv --outcome 结局 --features 年龄,性别,CRP,评分
kunai-std ml compare --data 数据.csv --outcome 结局 --features 年龄,CRP --models logit_np,rf
kunai-std ml explain --data 数据.csv --outcome 结局 --features 年龄,CRP

# 3 深度学习（目录 → 类别子文件夹）
kunai-std dl train    --data-dir data/train --val-dir data/val --epochs 20 --in-channels 1
kunai-std dl features --data-dir data/test --backbone resnet18   # 出 CSV 供融合建模
kunai-std dl gradcam  --ckpt <run>/best.pth --image data/test/a/001.png

# 4 大模型（内网 OpenAI 兼容端点）
kunai-std llm health
kunai-std llm ask "把这段随访记录整理成结构化摘要：……"
kunai-std llm rag --docs ./指南 ./病历摘要 "该患者符合哪条诊断标准？"
kunai-std llm guard --text "患者张三 13812345678"     # 出网/PHI 检查

# 5 知识图谱
kunai-std kg build  --csv triples.csv
kunai-std kg query  --graph <run>/graph.jsonl --entity 四君子汤 --hops 2
kunai-std kg answer "四君子汤为什么能治脾胃气虚" --graph <run>/graph.jsonl

# 6 智能体
kunai-std agent run  "比较两组术后并发症发生率并给出统计方法"
kunai-std agent plan "两组术后并发症有差异吗"           # 离线：建议用哪些工具
kunai-std agent skills --keyword 统计                   # 列 kunai 平台技能

# 7 影像组学（HuangSir 迁移）
kunai-std radiomics run     --root data/lung --clinical data/clinical.csv --outcome label
kunai-std radiomics extract --image a.nii.gz --mask a_mask.nii.gz
kunai-std radiomics roi     --image a.nii.gz --mask a_mask.nii.gz --rings 3,5 --habitat 3
kunai-std radiomics texture --image a.nii.gz --mask a_mask.nii.gz --kind entropy
kunai-std radiomics parity                       # 212 条 HuangSir 功能对照

# 8 因果推断（含孟德尔随机化）
kunai-std causal evalue --estimate 2.1 --ci-low 1.3 --ci-high 3.4 --measure HR
kunai-std causal iptw   --data 数据.csv --treat 处理 --outcome 结局 --covariates 年龄,性别,BMI
kunai-std causal mr     --exposure 暴露GWAS.csv --outcome 结局GWAS.csv --name-x HDL-C --name-y 乳腺癌

# 9 不确定性
kunai-std uncertainty report --data 预测.csv --y 结局 --prob 预测概率

# 10 纵向数据
kunai-std longitudinal lmm --data 长表.csv --y 评分 --time 月 --id 患者 --x 分组

# 11 组学（含富集）
kunai-std omics deg    --expr 表达.csv --group 分组.csv
kunai-std omics enrich --deg 差异基因.csv --library kegg --expr 表达.csv
kunai-std omics gsea   --deg 差异基因.csv --library hallmark      # 用 logFC 排序

# 12 光谱 / 13 药物 / 14 中医客观化
kunai-std spectra pretreat --matrix 光谱.csv --steps sg,snv
kunai-std drug    compat   --herbs 甘草,甘遂,当归
kunai-std tcm     tongue   --image 舌象.jpg

# 15 出版图表
kunai-std viz demo                                        # 六张示例图 + 一张拼图
kunai-std viz km --data 随访.csv --time 月 --event 结局 --group 分组

# 16 方案编排（一条论文流水线：模板 → 执行 → 续跑 → 凭证）
kunai-std solutions list                                  # 5 个可执行模板
kunai-std solutions build --template tabular_binary --data 数据.csv \
    --outcome 结局 --features 年龄,CRP --out 方案.json
kunai-std solutions run --plan 方案.json --workdir 结果     # --resume 断点续跑

# 17 本地服务（方案管理 + 运行记录，默认只听本机）
kunai-std serve --port 8848 --data server_data
```

> 影像组学之前如果还没有掩膜，先跑 `dl seg-prepare` 体检、`dl seg-train` 训练自动勾画
> （见 §5.10）；有 torch 的机器才能训练，体检不需要。

---

## 4. 统一产物：Result 与 run 目录

```python
import kunai_std as ks
r = ks.stats.table1(df, by="分组")
print(r)                    # 一行摘要
print(r.metrics)            # 关键指标 dict
r.tables["table1"]          # DataFrame
r.figures                   # [Path(...)]
r.run.dir                   # runs/20261122-193208-基线表-Table-1-e0cd/
```

```
runs/<timestamp>-<name>-<hash>/
├─ metrics.json      # 机读：指标 + 表结构 + 警告 + meta（含 seed）
├─ summary.md        # 人读：结论 + 表 + 图清单 + 提示
├─ tables/*.csv      # 每张表一个文件（utf-8-sig，Excel 直接打开不乱码）
└─ figures/*.png     # 300 dpi、无上右边框
```

**为什么要 run_id**：论文方法学可以直接写"分析由 kunai_std 0.1.0 完成，运行编号 `20261122-193208-…`"，
审稿人问"参数改过没有"时，`metrics.json` 里有完整参数与随机种子。重跑不覆盖旧结果。

---

## 5. 各条线的方法与边界

### 5.1 临床统计（50+ 项：Zstats 22 + 两本方法学专著迁移）

| 函数 | 对应菜单 | 方法学要点 |
|------|---------|-----------|
| `table1` | 基线表 | 先做正态性检验再决定 mean±SD / median(IQR)；2×2 期望<5 自动 Fisher |
| `batch_compare` | 分组批量差异性分析 | 正态/偏态/分类显式指定、百分比类型、缺失处理、简单版/完整版、FDR q；可导出 .xlsx/.docx |
| `quant_compare` | 定量数据批量差异 | 只做定量指标，正态/偏态/软件检验三选一；分析结果/统计分析方法/结果描述（简单版·完整版）/英文描述示例四页签 |
| `uni_multivar` | 单因素+多因素一键回归 | 不限制/0.2/0.1/0.05 进入标准、逐步回归（双向/向前/向后/按P）、同一样本、整体 LRT、EPV、R 复现代码、单/多因素森林图 |
| `logistic_regression` | Logistic 回归基本方法 | 二元（OR）/ 多分类（RRR）/ 有序（比例优势 OR）；逐步、森林图、R 复现 |
| `adjust_covariates` | 回归调整协变量 | 焦点暴露 + 指定协变量：单因素/多因素/变化% + 森林图 + R 复现 |
| `multi_model_strategy` | 多模型策略（线性/Logistic/Cox） | 焦点暴露 + 递增校正模型，同一完整样本、ΔR²、效应变化%、R 复现代码 |
| `prepost_analysis` | 前后差值差异性分析 | 多组基线/随访/差值三列描述 + 两两比较（Tukey/LSD/Bonferroni/Scheffé/Dunnett/Dunn）、行列转换 |
| `forest_plot` | 回归森林图 | 点/线/轴/颜色/格式可调，右侧数值列，P<0.05 高亮 |
| `scatter_correlation` | 相关分析散点图 | Pearson/Spearman/Kendall + 趋势线 + 均值 95% 置信带，颜色可配 |
| `mixed_model` | 混合效应模型 | 随机截距/斜率、ML/REML、ICC、边际/条件 R² |
| `survey_describe` / `survey_regression` | 复杂抽样加权 | 权重/分层/PSU、Taylor SE、设计效应；R `survey` 优先 |
| `r_*`（`r_advanced.py`） | R 先进方法 | mice、Fine-Gray、IPTW、lavaan（WLSMV/等价/CLPM）、lme4 GLMM/KR |
| `describe_data` | 数值变量统计描述 | Shapiro + **Lilliefors** + D'Agostino + AD；直方图/箱式图/QQ 三类图；分组描述表 |
| `three_line_table` | 一键生成规范三线表 | 自带 OOXML 写出器，出 .docx/.html/.csv，顶线 1.5pt、表头线 0.75pt、无竖线 |
| `merge_datasets` | 数据集合并 | 纵向追加/按键连接，强制报告列对齐、匹配率、丢行数、重复 ID |
| `hypothesis_test` | 基本假设检验 | t/配对/秩和/卡方/Fisher/McNemar/ANOVA；α、单双侧、非劣效、分层、精确法、Tukey/LSD + P 调整 |
| `multi_rank_test` | 多样本秩和检验 | 数据探索（Shapiro/Lilliefors/Levene/直方图）+ Kruskal-Wallis + Dunn 或两两 Wilcoxon，Holm/Bonferroni/FDR 调整 |
| `one_proportion_ci` / `two_proportion_test` / `multi_proportion_test` | 率及可信区间 | 单率 5 种 CI；两率 RD（Newcombe/Agresti-Caffo/Wald）+RR/OR/NNT+期望频数；多率 R×C + 事后两两 + 每组率 CI |
| `change_analysis` | 临床试验差值分析 | 组内配对 + 组间 Δ + **ANCOVA 校正基线** + 反应率 |
| `corr_matrix` | 相关与线性回归 | Pearson/Spearman + P 矩阵 + 下三角热图 |
| `ols` | 相关与线性回归 | 自算最小二乘，β/95%CI/标准化 β/VIF；分类变量自动哑变量 |
| `linear_adjusted` | 线性回归控制混杂 | 粗/部分/全校正三模型，同一完整样本 + P trend |
| `logit` | logistic 回归分析 | Newton-Raphson + 步长减半；OR/CI/AUC/Hosmer-Lemeshow |
| `logistic_adjusted` | logistic 控制混杂 | 三模型 OR 表，效应变化 >20% 自动提示混杂影响 |
| `survival_analysis` | 生存分析 | KM + Greenwood CI、k 组 Log-rank、Cox（Breslow ties） |
| `km_analysis` | KM 曲线 | CI 带/删失标记/Log-rank P/风险表 + 中位生存时间（log、log-log、plain、logit、arcsin 五种 CI） |
| `cox_regression` | Cox 基本方法 | 批量单因素 + 多因素 + 逐步 + 森林图 + R 复现 |
| `cox_zph` | PH 假设检验 | Schoenfeld 残差 + 时依系数 LRT（逐变量/全局）+ 残差图 |
| `cox_timevarying` / `cox_stratified` / `cox_counting` | 时依与分层 Cox | HR(t) 曲线、strata、start-stop 计数过程 |
| `cox_adjusted` | Cox 控制混杂 | 三模型 HR 表 + 事件数核查 |
| `psm` | 倾向性得分匹配 | logit(PS) 最近邻 + 卡钳 0.2×SD；均衡性用 **SMD<0.1** |
| `psm_analysis` | PSM 全流程 | 匹配前后基线、SMD 合并表、PS 密度图、Love 图、匹配后数据导出 |
| `psm_regression` | PSM 后回归 | 线性 / 常规 logistic / **条件 logistic**（配对） |
| `psm_survival` | PSM 后生存 | 常规 / **分层** / **稳健（聚类）** / **Gamma 脆弱** Cox |
| `psm_km` | PSM 前后 KM | `dataset=before/after/both` + 中位生存时间 |
| `prediction_model` | 临床预测模型 | ROC/AUC（Bootstrap CI）、校准斜率/截距、DCA、约登阈值 |
| `subgroup_analysis` | 亚组分析与森林图 | 各亚组效应 + **交互作用 LRT** + 森林图 |
| `linear_trend` / `rcs_analysis` | 线性趋势与 RCS | 等级得分 trend 检验；3–5 节点 RCS，总体 P + 非线性 P |
| `threshold_analysis` | 阈值效应分析 | 分段线性 + 网格搜索切点 + Bootstrap CI + LRT |
| `mediation_analysis` | 中介分析 | a/b/c/c′ 四路径 + Sobel + Bootstrap 百分位 CI |
| `sample_size` | 在线样本量计算 | 9 类设计：两率/两均数/单组率/单组均数/相关/病例对照/非劣效/生存/诊断 |
| `rate_standardization` | 率的标准化 | 直接标化 + 间接标化 SMR（Poisson 精确 CI） |
| `meta_analysis` | meta 分析 | 固定/随机（DL）、I²/Q/τ²、森林图；比值型走 log 尺度 |
| `reliability` / `scale_analysis` | 量表信效度分析 | α+条目分析、相关热图、EFA（平行分析+oblimin/varimax）、CFA（CFI/RMSEA/CR/AVE）、反向计分 |

> **缺失值约定（2026-11 修）**：二分类结局统一走 `coerce_binary`，列里有缺失时返回可空
> `Int64` 而不是 `astype(int)` —— 后者会抛 pandas 内部的 `IntCastingNaNError`
> （"Cannot convert non-finite values (NA or inf) to integer"），医生在界面上完全看不出
> 是自己那列有空值。需要 numpy 整型的场合（AUC、McNemar、配对检验）改用
> `binary_array()`，缺失时直接报「XX 列含 N 个缺失值，请先剔除这些样本」。
> PSM 也改成同时剔除处理组与协变量的缺失，否则倾向评分模型会报
> `SVD did not converge`（同样是缺失值，只是换了条报错路径）。

> **为什么不用 statsmodels / lifelines**：内网装机常被依赖链卡住。这些算法都是确定公式，
> 本库自实现并在测试里用"已知真值的模拟数据"验证（见 `tests/test_smoke.py`：
> Logistic β 还原误差 <0.15、Cox HR 还原 2.0–3.8 对应真值 e¹≈2.72）。

#### 5.1.1 两本方法学专著新增（按主题并入，不另立复现包）

| 函数 / CLI | 方法学要点 | 来源 |
|-----------|-----------|------|
| `variable_selection` / `vselect` | 单因素 P<0.1 → VIF → 逐步 AIC → LASSO 交叉核对，四套结果并列 | 预测模型 Ch2 |
| `penalized_regression` / `penalized` | 岭/LASSO/弹性网，线性+Logistic+Cox 共用近端梯度；`lambda.min`/`1se` | Ch16 |
| `multinom` | 多项 Logistic（Newton + 分块 Hessian），RRR + 混淆矩阵 + one-vs-rest AUC | Ch17 |
| `nri_binary` / `nri_survival` / `nri` | 分类/连续 NRI、IDI；生存版用删失 KM 做 IPW；重分类表 | Ch7–8 |
| `calibration_binary` / `calibration` | HL 检验、校准斜率/截距、Brier、ECE、lowess 曲线 | Ch11 |
| `calibration_survival` / `brier_survival` | 分组的预测 vs KM、IPW Brier、IPA | Ch12 |
| `cif_estimate` / `finegray_fit` / `competing` | Aalen–Johansen CIF；Fine–Gray 加权偏似然（竞争事件不删失）；sHR + CIF 列线图 | Ch13–14 |
| `survival_prediction` / `surveval` | Harrell C-index、IPW 时间依赖 AUC、生存校准、生存 DCA | Ch6/10 |
| `nomogram_ex` / `nomogram_cox` | 逐水平得分表 + 总分→风险公式；Cox 版总分→多时点生存率 | Ch18/Ch4 |
| `poisson_regression` / `poisson` | Poisson/负二项、offset、IRR、过离散（Pearson/CT）、零膨胀提示 | R 书 Ch8 |
| `cluster_analysis` / `cluster` | Ward 层次、K-means++、PAM；轮廓系数选群 + 群画像热图 | R 书 Ch10 |
| `discriminant_analysis` / `discriminant` | LDA（Sw⁻¹Sb 判别方向）、QDA、高斯朴素贝叶斯 + CV 准确率 | R 书 Ch11 |
| `pca_analysis` / `pca` | 方差解释/载荷/得分/碎石图；KMO+Bartlett 前置检查 | R 书 Ch12 |
| `diagnostic_test` / `diagnostic` | **DeLong** AUC CI、约登/最近左上角切点、LR±、Wilson CI | R 书 Ch13 |
| `agreement` | Kappa、PABAK、McNemar（配对不一致检验） | R 书 Ch13 |
| `missing_report` / `impute_mice` / `missing` | 缺失模式（VIM 思路）、MICE（PMM/正态+后验抽样）、Rubin 合并、FMI | 预测模型 Ch15 |
| `detect_outliers` / `outlier` | 箱线 1.5IQR、|z|>3、MAD、马氏距离；只识别不删 | Ch15 |
| `dataops` | 宽长转换、分箱、重编码、聚合、频次/列联表、查重、标准化 | R 书 Ch1–3 |
| `viz` | 直方/箱线/小提琴/柱状±SE/散点拟合带/折线/热图/QQ/ECDF/配对 | R 书 Ch4 |
| `nelson_aalen` / `life_table` / `lifetable` | 累积风险与寿命表（KM 的补充视角） | R 书 Ch9 |

> 逐章对照、与 R 包的口径差异、投稿自检清单见
> [`docs/BOOK_MIGRATION.md`](docs/BOOK_MIGRATION.md)；验真测试见
> [`tests/test_books.py`](tests/test_books.py)（19 项，含 CIF 解析真值、聚类 ARI、MICE 系数恢复）。

### 5.2 机器学习（5 项 + 多视图融合）

* 入口：`split_cohort` → `TabularEncoder` → `select_features` → `train_classifier` → `evaluate_binary` / `explain_model`
* **默认模型 `logit_np` 零依赖**（复用统计线的 Newton 解）；装了 sklearn 后有 `logistic/svm/rf/et/knn/mlp/gbdt`，另装 xgb/lgbm
* 编码器只在训练集 `fit`，验证集只 `transform`——这是防泄漏的关键
* `train_classifier` 自动报告 **EPV**（每变量事件数），<10 会警告（临床预测模型的常见硬伤）
* **多视图融合** `fuse_views`：影像组学 / 转录组 / 临床各训一模型后按 AUC-softmax 加权，
  权重只在参考折上估（防泄漏），是 ASFF "自适应权重"思想在表格数据上的对应物

### 5.3 深度学习（4 项 + 13 个即插即用模块）

* 目录约定：`data/train/classA/*.png`；支持 `in_channels=1`（CT/MRI 灰度）
* 设备自适应：`npu:0` → `cuda:0` → `cpu`；**显式指定 NPU 但不可用时直接报错**，不静默降级
* 昇腾细节：bf16 混合精度、`pin_memory=False`、每轮 `npu.synchronize()`
* 三个高频用途：训练分类、抽深度特征（供组学融合）、Grad-CAM

**即插即用模块（`ks.dl.pnp`，13 个）**：GAM / STN / SE / ODConv / FAN / CA / ASFF /
CEDNet / SimAM / Triplet / SQR / MedAugment / SAN-SAW。全部按 arXiv 原文核对过，
其中**两处二手清单的错误已更正**（arXiv:2302.06052 是 CEDNet 而非 CFNet；
arXiv:2204.12451 是 FANs 的鲁棒性研究），详见 [`docs/PNP_MODULES.md`](docs/PNP_MODULES.md)。

```python
import kunai_std as ks
ks.dl.pnp.table()                                   # 13 行清单（论文/装配/开销/适配度）
ks.dl.pnp.get("ca", channels=256)(x)                # 单模块：形状不变的注意力
ks.dl.pnp.enhance(backbone, attn="ca", stn=True)    # 整网装配：注意力 + 前置 STN
ks.dl.TrainConfig(attn="se", augment="medaugment")  # 训练时一步开
```

| 装配开关 | 取值 | 说明 |
|----------|------|------|
| `attn` | se/gam/ca/simam/triplet/fan | 挂卷积后，形状不变 |
| `conv` | odconv | 替换卷积（参数 ×kernel_num，慎用） |
| `stn` | True/False | 前置空间变换（恒等初始化） |
| `augment` | medaugment | 张量级医学增强（禁竖直翻转） |

**先看结论再用**：小样本（<200 例）优先 `simam`（零参数）或 `se`；多中心分割才上 `sansaw`；
ODConv 在 200 例分类任务上大概率过拟合。一次只加一种，配 5 折 × 3 种子的配对 Bootstrap 再下结论。

**上游全集（`ks.dl.pnp.zoo`，82 个）**：把 External-Attention-pytorch（MIT）整库原样迁入——
注意力 38、骨干 29、卷积 6、MLP 6、重参数 3。与上面 13 项的分工是"备选库 vs 生产件"：
zoo 只保证能跑（逐模块实测），不提供 `inject` 装配；13 项有测试 + 一键装配。

```python
ks.dl.pnp.zoo.summary()          # {'attention': 38, 'backbone': 29, ...}
ks.dl.pnp.zoo.table("conv")      # 卷积 6 项（Involution/CondConv/DynamicConv/MBConv/DwSep/HorNet）
ks.dl.pnp.zoo.get("ECAAttention")
ks.dl.pnp.catalog()              # 合并清单 95 行（自实现 13 + 上游 82）
```

依赖分级（实测）：**61 个只需 torch**（`zoo/_compat.py` 垫平了 timm 的工具函数）、9 个需 `einops`、
13 个需 `timm`（且分旧/新两派 API，同环境无法同时满足）。迁移时修掉 4 处上游缺陷
（PSA 反传 inplace、MobileViT 下采样失效 + 池化硬编码、VOLO 的 `np.int`），细节见
[`docs/PNP_MODULES.md`](docs/PNP_MODULES.md) §8 与 `dl/pnp/zoo/NOTICE.md`。

### 5.3.1 调参队列（`ml.queue`，可停可续）

网格搜索是同步的：跑 60 组 × 5 折，中途想停只能 Ctrl+C，之前算完的作废。队列把每个参数
组合的状态落盘，支持批量提交、组合间暂停、续跑、失败项重试，进程被杀也能续：

```bash
kunai-std tune submit --data d.csv --outcome y --features age,crp \
    --grid 'max_iter=20,40,80;tol=1e-4,1e-3' --cv 5 --start --wait
kunai-std tune status --job <id>      # 进度 + 最优（差距<0.01 会提示属噪声）
kunai-std tune pause  --job <id>      # 当前组合算完后生效，不打断正在跑的折
kunai-std tune resume --job <id>      # 跳过已完成，从剩余继续
kunai-std tune retry  --job <id>      # 只重跑失败组合
```

```python
from kunai_std.ml import TuneQueue
q = TuneQueue("tune_queue")
job = q.submit("d.csv", "y", ["age", "crp"], grid={"max_iter": [20, 40]}, cv=5)
q.start(job["id"]); print(q.best(job["id"]))
```

状态口径：**有成功有失败记 `partial`，不报 success**。60 组里 5 组参数非法时，
最优参数来自那 55 组是可信的，但方法学段必须写明失败的组数，否则等于隐藏搜索空间里的失败。

### 5.4 大模型（3 项）

* 只依赖标准库（urllib），对接任何 OpenAI 兼容端点（vLLM-Ascend / Ollama 均可）
* `RagPipeline` 双后端：有 embedding 走向量，没有就走**字符二元组 TF-IDF**（中文免分词、完全离线）
* `guard` 是**出网与 PHI 双闸**：默认只允许内网端点；身份证/手机号/住院号/姓名标注会被拦下并要求脱敏

### 5.5 知识图谱（3 项）

* 纯 dict 图，零依赖；落盘 jsonl，需要图数据库时 `to_cypher()` 导出 Neo4j 脚本
* 查询：邻居 / k 跳 / 两实体路径 / 实体画像
* `graph_answer` = 问句实体匹配 → 子图 → 三元组文本化 → 模板约束作答（每条都要求标注引用行）

### 5.6 智能体（2 项）

* 内置 8 个工具（统计 4、ML 1、KG 1、LLM 1、数据探查 1），只调白名单函数
* JSON 协议（`{"action":...}` / `{"final":...}`）：内网 7B–14B 模型不支持 tool calling 也能跑
* 护栏：步数上限、问题先过 PHI 检查、每次工具调用进 `trace` 表
* `dry_run=True` 离线只列工具与建议，便于演示与排障

### 5.7 影像组学（10 项，迁自 HuangSir）

| 函数 | 对应 HuangSir | 说明 |
|------|--------------|------|
| `read_nifti` / `write_nifti` / `load_any` | 图像转换 | NIfTI 读写自实现（无需 nibabel/SimpleITK）；DICOM 需 pydicom |
| `preprocess_case` | step0 | 裁剪→重采样→归一化→去噪，顺序与 HuangSir 一致 |
| `multi_region` / `ring_mask` / `habitat_partition` | ROI 工具 + 生境 | 按**毫米**定义瘤内/瘤周环（距离变换），生境用 ROI 内 k-means |
| `extract_case` | step1 | 内置 firstorder/shape/glcm（PyRadiomics 命名）；装 pyradiomics 自动切换全量 |
| `build_feature_table` | step2 | 多通道汇总 + 临床合并（ID 对齐审计，报警未匹配） |
| `select_features` | step3 | ICC→方差→相关→单变量→Lasso，每步记录删了谁 |
| `train_classification` / `train_survival` / `train_multiclass` | step4 | 分类走 ml；生存走 Cox + Harrell C-index + 中位分层 KM |
| `radiomics_report` | step6 | MD/HTML/Word + 自动方法学段 |
| `run_pipeline` | step0–6 | 一条命令跑完，产物落 `step0_*`…`step6_*` + `manifest.json` |
| `parity` | — | 212 条功能账本逐项处置（已迁移/等价替代/部分迁移/不迁移） |

**能力边界（必须知道）**：内置引擎只覆盖 firstorder/shape/glcm 共 59 维，
**没有** GLRLM/GLSZM/GLDM/NGTDM 与 LoG/Wavelet；论文级全量特征请装
`pyradiomics==3.1.0 + SimpleITK`（`--engine pyradiomics` 会自动切换）。
形状特征是体素近似（体积偏差 <6%、球形度偏低），与 pyradiomics 的网格实现不等价。

### 5.8 因果/不确定性/纵向/组学/光谱/药物/中医（7 条新线）

| 线 | 关键函数 | 数值验证（`tests/`） |
|----|---------|---------------------|
| 因果 `causal` | `e_value` `iv_2sls` `iptw` `did` `mediation` `mr` | IPTW 把 4.74 的偏倚估计拉回 1.88（真值 2.0）；IV 估出 1.50（真值 1.5，F>1000）；MR 的 IVW 还原 β=0.11、加权中位数在 40% 无效工具下优于 IVW |
| 不确定性 `uncertainty` | `ece` `temperature_scale` `split_conformal` `risk_coverage` | 保形覆盖 0.90±0.03；温度缩放估出 T≈2 |
| 纵向 `longitudinal` | `lmm` `gee_robust` `trajectory_kmeans` `its` | LMM/GEE 斜率均还原 1.5；ITS 水平变化 5.0、斜率 0.5 |
| 组学 `omics` | `deg` `wgcna_lite` `signature_cox` `ssgsea_lite` | 差异基因召回 ≥12/15；签名 C-index>0.6 |
| 光谱 `spectra` | `savgol` `snv` `msc` `plsr` `cielab_from_rgb` | PLSR R²>0.99；白色 L=100、黑色 L=0 |
| 药物 `drug` | `fingerprint` `network_pharmacology` `check_compatibility` `qsar` | 指纹可复现、自身 Tanimoto=1；甘草+甘遂命中十八反 |
| 中医 `tcm` | `tongue_features` `pulse_features` `syndrome_score` `constitution` | 1 Hz 脉波心率 60、h1/h2=3.33（真值 1/0.3）；体质满分 100 |

**依赖零重**：全部只用 numpy/scipy/matplotlib，不依赖 statsmodels/lifelines/sklearn。

### 5.8.1 表达谱探索报告（4 项，机制段的前置）

原始 counts 进来，一次拿到七板块：分析设计 / 质量控制 / 归一化与结构 / 差异表达 /
稳健性 / 功能集合 / 共表达。差异表达支持**协变量校正**（批次、年龄、性别），`logFC`
是校正后的 log2 差异；不校正时与 `deg` 的 t 检验完全一致（实测最大差 1.6e-14）。

```python
res = ks.omics.explore_report(
    expr, meta["label"], covariates=meta[["batch", "age", "sex"]],
    gene_sets="KEGG", traits=meta[["label", "age"]],
)
print(res.metrics["n_significant"], res.run.dir / "report.html")
```

每张图附四段：**怎么读 / 看到什么 / 可能的含义 / 不能说明什么**。生物学段只给方向性
提示并标注"需验证"，不编造机制结论。配套 `ks.viz.annotated_heatmap()` 画带分组与
连续变量注释条的基因热图。

### 5.9 富集分析（2 项，组学论文的必需步骤）

差异表达只回答"哪些基因变了"，机制段要靠富集。**基因集随包内置（1 MB gzip），离线可用**：

| 内置库 | 通路数 | 说明 |
|---|---:|---|
| `kegg` | 320 | KEGG 2021 Human |
| `go_bp` / `go_mf` / `go_cc` | 5407 / 1147 / 474 | GO 2023 三支 |
| `reactome` | 1818 | Reactome 2022 |
| `hallmark` | 50 | MSigDB Hallmark 2020（最常用于肿瘤） |

两种方法都给：

- **ORA**（`omics.ora`）：超几何检验 `P = hypergeom.sf(k-1, M, K, n)` + BH 校正。
  输入是差异基因列表。**背景基因（universe）要传全部检出基因**，不传会退化为通路并集、p 偏小（函数会警告）。
- **GSEA**（`omics.gsea_preranked`）：加权 KS 富集分数 + 基因集置换 1000 次算零分布，
  `NES = ES / 同号零分布均值`，FDR 用 BH 校正名义 p。输入是全基因排序（logFC 即可）。

数值校验：ORA 用可手算的例子（M=10,K=5,n=4,k=3 → P=55/210=0.261905，实测一致）；
GSEA 把通路搬到排序顶端后 NES=5.12（p<0.002），随机通路 p=0.59。

> 换 MSigDB 全库：`--library /data/msigdb/c2.all.v2023.gmt`，GMT 格式通用。

### 5.10 分割流水线（4 项，自动勾画）

没有掩膜就没有影像组学，这一步是前置。实现是 **2D U-Net**（自己写，不用 monai），
只喂含病灶的层、逐层预测再拼回 3D：

| 阶段 | 入口 | 需要 torch |
|---|---|---|
| 数据体检（配对/空标/尺寸） | `dl.prepare_cases` / `dl seg-prepare` | 否 |
| 训练 | `dl.train_segmenter`（Dice+BCE、bf16、早停） | 是 |
| 批量勾画 → NIfTI | `dl.segment_folder` / `dl seg-predict` | 是 |
| 评价（Dice/IoU/HD95） | `dl.case_metrics` | 否 |

坐标约定容易踩：`Volume.data` 是 `(x, y, z)`，**层在最后一维**，切片是 `data[:, :, k]`。

HD95 口径：两 mask 各取表面体素，互算欧氏距离（按 spacing 采样），取两方向 95 分位的**较大值**（保守）。
测试里用"球体平移 2 体素 → HD95 必须等于 2 mm"校验。

> 边界：不做 nnU-Net 的自动配置。要 SOTA 精度请用 nnU-Net；本模块目标是"能在医院服务器跑、结果可复现"。

### 5.11 出版图表（8 项）

**配色分三层**，改哪层看需求：

| 层级 | 位置 | 范围 | 怎么改 |
|---|---|---|---|
| 方案级 | `solutions/<方案>/config.yaml` 的 `display.colors` | 该方案出的图 | 写 `Set1` / `gist_yarg` / hex 列表；`library.build` 读进 `meta.palette`，`SolutionRunner` 启动时自动应用 |
| 全局 | `kunai_std/core/theme.py` 的 `PALETTES` | 整个进程 | `theme.use("nature")` 或环境变量 `KUNAI_PALETTE=nature` |
| 单图 | 各绘图函数的 `color` / `colors` 参数 | 一张图 | 直接传色值 |

内置 7 套：`default` / `okabe-ito`（色盲友好）/ `nature` / `lancet` / `jama` / `nejm` / `grayscale`（黑白打印）。

```python
from kunai_std.core import theme

theme.use("nature")                       # 全局换
theme.use(["#123456", "#654321"])         # 自定义
theme.from_config("方案目录/config.yaml")   # 跟随方案配置（读 display.colors）
theme.semantic("up")                      # 上调红、下调蓝——语义色不随主题变
```

命令行挑配色：`kunai-std theme list`、`kunai-std theme preview --out 色板.png`、
`kunai-std theme from-config --path 方案/config.yaml`。

**语义色为什么单独一套**：火山图上调红、下调蓝、参考线灰是在表达含义，跟着主题变成绿色
就会读错。主题只换"第 1、2、3…个分组"的颜色，语义色要改用 `theme.use(semantic={...})`。


`core.io.style()` 只管字体字号，`stats.viz` 有箱线/散点/相关热图。缺的是投稿真正卡住的那部分：

| 函数 | 场景 | 为什么需要 |
|---|---|---|
| `panel_grid` | Figure 1A/1B/1C | 期刊要求一张图内分格标字母 |
| `save` | PNG/PDF/600dpi TIFF | 多数投稿系统不收 PNG |
| `sankey` | 患者筛选流程 | 审稿人很认这张图 |
| `waterfall` | 突变频率/个体疗效 | 肿瘤与药物方向常用 |
| `network` | 靶点-通路/共表达 | 自实现力导向，不依赖 networkx |
| `clustered_heatmap` | 表达谱/标志物矩阵 | 行列层次聚类 + 树 |
| `annotated_heatmap` | 基因表达 × 临床特征 | 行列注释轨道（分类色块/连续色条），机制图常用 |
| `raincloud` | 两组分布对比 | 比箱线图多给分布形状与样本量 |
| `km_with_risk_table` | 生存分析 | 缺 Number at risk 会被要求返修 |

两个工程细节：
1. **拼图优先传绘图函数**（`lambda ax: waterfall(v, ax=ax)`）→ 纯矢量；
   传已有 Figure 会按 600dpi 渲染成位图嵌入（任何图都能拼，PDF 里该面板是位图）。
   之所以不做 Axes 跨图迁移：`transData` 会在首绘时被重新自动缩放，图直接被拉飞出画布。
2. 配色统一 Okabe-Ito 色盲友好色板，**不用红/绿表示升降**（红绿对比在色盲审稿人眼里会消失）。

---

### 5.12 孟德尔随机化（7 项）

MR 是把遗传变异当工具变量的因果推断，近三年在临床科室爆发式增长。它和普通 IV
是同一套假设，但**数据形态完全不同**：输入是每个 SNP 的暴露/结局效应与标准误。

| 函数 | 作用 | 关键点 |
|---|---|---|
| `harmonize` | 把两个 GWAS 对齐到同一效应等位基因 | 链翻转、等位基因互换、回文 SNP 定相；**对不上就丢，绝不静默错向** |
| `ivw` | 逆方差加权（固定/随机） | 附 Cochran's Q 与 I²；Q 显著时自动用随机效应 |
| `mr_egger` | 斜率＝偏倚校正效应，截距＝定向多效性 | `orient=True` 与 TwoSampleMR 一致，但会抵消恒定多效性，建议两种取向都报 |
| `weighted_median` | 容忍至多 50% 无效工具 | SE 用 bootstrap |
| `multivariable_ivw` | MVMR：多个相关暴露互相校正 | 四个血脂指标互相调整时用 |
| `leave_one_out` / `instrument_strength` | 稳定性与弱工具检查 | F<10 报警 |
| `wgs` / `one_sample_mr` | 个体层面：加权遗传评分 + logistic | 有个体基因型时的主分析写法 |

```bash
kunai-std causal mr --exposure hdl_gwas.csv --outcome bcac_gwas.csv \
    --name-x "HDL-C" --name-y "乳腺癌"
```

产物：`tables/methods.csv`（三法对照）、`per_snp.csv`、`leave_one_out.csv`，
`figures/{scatter,forest,funnel}.png`，以及含 F/Q/I²/Egger 截距的 `metrics.json`。

**已按原文复现过一篇**：Beeghly-Fadiel 等（*Int J Epidemiol* 2020;49:1117–1131，
HDL-C 与乳腺癌）。两样本 IVW 的 OR 与 CI 均与原文自洽（1.128 vs 1.12）；
个体层面 wGS 的点估计可还原，但**原文 CI 宽 3.8 倍**，相当于 1.2 万人的信息量而非 18 万，
这一条作为"待核实口径"记在
[`docs/MR_REPRODUCTION_IJE2020.md`](docs/MR_REPRODUCTION_IJE2020.md)。

> 数值校验（`tests/test_mr.py`，11 项）：等位基因对齐用"半数 SNP 故意互换 +
> 回文 SNP"的无噪声数据必须精确还原；IVW 还原已知 β；Egger 截距在多效性下显著、
> 无多效性时不显著；加权中位数在 40% 无效工具下确实优于 IVW。

### 5.13 如何引用（论文里怎么写）

```bash
kunai-std cite                    # 中英文方法学句 + BibTeX
kunai-std cite --style short      # 一句话版本
kunai-std cite --format bibtex
```

每次分析的 `runs/<run_id>/` 下会自动生成 `citation.md`（已填好本次 run_id）。

英文 Methods 示例：

> Data processing and statistical analyses were performed using Python 3.13 along with
> kunai_std v0.1.0 (kunai medical AI standard library). All analysis parameters and random
> seeds were archived with the results (run ID ×××) to ensure reproducibility.

完整版（含中文写法、BibTeX、四条提醒）见 [`docs/CITATION.md`](docs/CITATION.md)。

### 5.14 论文类型问答与复现清单（`ask`）

「这个库能写哪类论文」不该靠人反复解释。`core/paper_qa.py` 把知识库
（ima 临床科研，10470 条）里出现的研究类型逐类对照到真实入口：

```bash
python -m kunai_std ask "随访数据想预测通路失功"   # 一句问话 → 该走哪条链
python -m kunai_std ask --matrix                   # 47 类论文总表（含复现路径）
python -m kunai_std ask --doc                      # 重新生成 docs/PAPER_TYPES.md
```

三档口径：**可做 27 类**（数据进、表图出）、**部分可做 4 类**（某一步需 R 复核）、
**暂不可做 16 类**（质性研究、卫生经济学、GBD 进阶、分子对接、生信上游等，附替代路径）。
每类都给「复现路径」——从数据到表图的实际步骤链，方便拿到一篇论文对着走。

- 类型矩阵：[`docs/PAPER_TYPES.md`](docs/PAPER_TYPES.md)（由代码生成，不手改）
- 知识库论文逐类复现说明：[`docs/REPRODUCE_KB.md`](docs/REPRODUCE_KB.md)

### 5.15 方案编排（`solutions`，2 项）

论文流程不该散在 notebook 里：跑到第 4 步报错时，前 3 步的产物与参数往往已经说不清。
方案层把它写成 JSON 规格，逐步执行、断点续跑、每步留痕。

```python
from kunai_std.solutions import SolutionRunner, SolutionSpec, catalog

spec = catalog.build("tabular_binary", data="数据.csv",
                     outcome="结局", features=["年龄", "CRP"])
SolutionRunner(spec, workdir="结果").run_all()
```

| 模板 | 覆盖场景 | 步骤 |
|---|---|---|
| `tabular_binary` | 临床预测模型（二分类） | 基线表 → 单/多因素 → 建模 → 可解释性 |
| `tabular_survival` | 生存分析 | 基线表 → KM+Cox → PH 假设 |
| `radiomics_binary` | 影像组学二分类 | 端到端流水线（step0–6） |
| `radiomics_survival` | 组学 + 生存 | 组学 + Cox + C-index |
| `tune_binary` | 调参与模型比较 | 网格搜索 → 最优参数重训 |

除通用模板，还内置**方案库**：42 条原始方案（sol1–42，来自两处方案目录）按研究设计去重为
**19 条**，英文命名、Zkey 系列。单/多中心不是两条方案，而是同一条的 `centers` 参数：

```bash
kunai-std solutions library                       # 19 条（含 merged_from 与覆盖度）
kunai-std solutions library --task survival       # 按任务过滤
kunai-std solutions recipe --solution sol14       # 用原编号反查执行路径
kunai-std solutions code  --solution rad_survival # 生成可复制代码
kunai-std solutions run   --solution rad_survival --data d.csv --center-col center
```

```python
from kunai_std.solutions import library
library.build("rad_clinical_binary", data="d.csv", outcome="y", features=[...])          # 单中心
library.build("rad_clinical_binary", data="d.csv", outcome="y", features=[...],
              center_col="center")                                                       # 多中心
```

覆盖度 **full 10 / partial 6 / blocked 3**；`build()` 只收能跑的步骤，需要 torch / WSI /
商业权重的步骤进 `meta.skipped` 并逐条写明原因。逐条对照见
[`docs/MIGRATION.md`](docs/MIGRATION.md) §3。

磁盘上的方案源码同样合并过：`solutions/` 由原 40 条目录合并为 **18 条**（`sol1`–`sol18`，
只留多中心版本，单中心用 `center_col` 留空实现），合并规则与被移走目录见
`solutions/README.md` 与 `solutions/_mapping.json`。`library.get("sol9")` 按**新目录编号**解析。

19 条设计已落成独立文件：`kunai_std/solutions/plans/<id>.plan.json`，索引在
[`solutions/plans/README.md`](solutions/plans/README.md)（重新生成：
`kunai-std solutions export`）。

三条硬规则：**一步一状态**（`state.json` 记 pending/running/success/failed）、
**续跑不重算**（`--resume` 跳过已成功步）、**失败有上下文**（traceback 进 `logs/<step>.log`）。
步骤只声明调哪个函数、传什么参数，算法仍在各能力线里，方案层不会长成第二套实现。

### 5.16 本地服务（`serving`，1 项）

把方案编排暴露成 17 条 REST 接口，`http.server` 实现，零框架依赖。

```bash
kunai-std serve --port 8848 --data server_data
curl http://127.0.0.1:8848/api/health
curl http://127.0.0.1:8848/api/capabilities     # 当前环境能跑哪些能力
```

执行走后台线程，接口立即返回 `run_id`，前端轮询 `/api/runs/{run_id}` 看进度
（同步等待会让长任务把浏览器拖到超时）。

**安全默认值**：只听 `127.0.0.1`、不做鉴权、读产物限制在本次运行目录内（拒绝 `..` 穿越）。
涉及患者数据时不要直接开 `0.0.0.0`，需要多人用时在前面加反向代理并做认证。

---

## 6. 数据契约（医生只需记住三条）

1. **一行一个受试者**，第一行是列名，不要合并单元格。
2. **缺失留空**，不要写 `NA`/`-`/`无`（读表时会被转成缺失，但别指望所有列都这样）。
3. **结局列用 0/1 或 是/否**，二分类支持"阳性/阴性、死亡/存活、event/censored"等同义写法。

示例数据（无真实患者信息，可安全分发）：

```bash
python -m kunai_std.examples.make_demo_data --out kunai_std/examples
python -m kunai_std.examples.quickstart            # 一条命令跑完六线
```

---

## 7. 扩展：加一个方法 / 加一个工具

```python
# 1) 加统计方法：新建 kunai_std/stats/my_method.py
from ..core.result import Result

def my_method(df, run=None):
    res = Result.create("我的方法", run)
    res.add_table("result", ...)
    res.add_metric("key", value)
    res.save()
    return res

# 2) 注册到能力表（core/registry.py），命令行与智能体自动可见
Capability("stats", "mymethod", "kunai_std.stats.my_method:my_method", "一句话说明")

# 3) 包装成智能体工具（agent/tools.py 的 builtin_registry 里）
@reg.register("stats_mymethod", "说明", {"data": {"type": "string", "required": True}})
def _my(data): ...
```

**硬性要求**：新方法必须返回 `Result`；必须能在测试里用模拟数据验证方向正确（不必验证精度到小数点）。

---

## 8. 目录结构

```
kunai_std/
├─ core/        config（配置与 run）· result（统一产物）· io（读写与期刊图）
│               device（NPU/CUDA/CPU）· validate（列校验/PHI 扫描）· registry（能力表）
├─ stats/       common + 22 个方法模块（含 _docx_table 零依赖三线表写出器）
├─ ml/          split · features · models · train · evaluate · explain · fusion（多视图融合）
├─ dl/          data · models · train · predict(+features) · gradcam
│   └─ pnp/     attention · conv · fusion · spatial · augment · query · inject（13 个即插即用模块）
│       └─ zoo/ 上游整库迁入 82 个（attention 38 / backbone 29 / conv 6 / mlp 6 / rep 3）
├─ llm/         client · rag · guard · prompts
├─ kg/          store · build · query · graphrag
├─ agent/       tools · loop · skills
├─ radiomics/   datasets · preprocess · roi · features · table · selection · model
│               report · tools · pipeline · parity（HuangSir 迁移）
├─ solutions/   spec（声明式方案）· runner（执行/续跑/留痕）· catalog（5 个模板）
├─ serving/     store（JSON 持久化）· api（17 条接口）· server（stdlib HTTP）
├─ tools/       feature_scan.py（原平台功能盘点 → docs/feature_inventory.json）
├─ examples/    演示数据生成 + 六线 quickstart
├─ tests/       test_smoke / test_radiomics / test_lines / test_viz / test_seg
│               test_pnp / test_books / test_rbridge / test_solutions / test_serving
│               test_ml_extra + run_all.py
└─ cli.py       命令行入口
```

---

## 9. 测试

```bash
python -m kunai_std.tests.run_all        # 140+ 通过 / 18 跳过（无 torch 时自动跳过张量用例），约 1.2 分钟
# 或
pytest kunai_std/tests -q
```

数值测试是重点：它验证"算法实现没写错"，而不只是"代码没报错"。

---

## 10. 与 kunai 主仓、OnekeyPlatform 的关系

| | 本库 `kunai_std` | kunai 主仓 `packages/` | OnekeyPlatform |
|---|---|---|---|
| 定位 | **统一入口 + 统一口径**的薄层 | 17 个独立包（深度能力） | 商业平台（notebook 编排） |
| 依赖 | 核心 4 个包，零重依赖 | 各包独立，meddl/medllm 重 | 闭源 `onekey_algo` + 43 个 exe |
| 适合 | 医生自助、快速出表、教学 | 论文级深度定制 | 现成方案但不可改 |
| 关系 | 能在本库解决的先用本库；需要复杂模型/多模态融合时调主仓 | — | **功能已并入本库**：组件 108 个符号、方案编排、Web 接口全部落地，逐条对照见 [`docs/MIGRATION.md`](docs/MIGRATION.md) |

**不要重复实现**：本库只覆盖"高频、标准化、必须口径一致"的部分；影像组学特征提取、
多模态融合、病理弱监督这类重活交给主仓的 `medradiomics` / `meddl`，用本库的 `Result` 串起来。

原平台的 98 个后端 `.py` 被 Pyarmor 加密，接口是按前端 bundle 的真实契约重建的（29 条 → 17 条 REST）；
41 个方案（421 个 Step）抽成 5 个可执行模板，其余按 `catalog.py` 的格式自行拼装。
**明确未迁**的 12 项（MIET 预训练分割器、OnekeyNet 专有结构、目标检测流水线、
调参队列等）在 MIGRATION.md §1.8 与 §2 逐条写了原因。

---

## 11. FAQ

**Q：没有 sklearn 也能做机器学习吗？**
能跑 `logit_np`（逻辑回归）与全部评价/解释功能，这是临床预测模型最常见的基线。要 RF/XGB 就装 `.[ml]`。

**Q：为什么 AUC 和 R 算出来的差一点点？**
AUC 用 Mann-Whitney 秩和法，与 R `pROC` 在无并列时一致；有并列时采用平均秩，差异通常 <0.001。

**Q：Cox 的 HR 和别人算的不一样？**
本库用 Breslow 处理结点（与 R `coxph(ties="breslow")` 一致）。结点很多时（按天记录的住院日）
Efron 法会略有差异，论文里注明所用方法即可。

**Q：NPU 上跑得很慢？**
先 `kunai-std doctor` 看 `device` 是否为 `npu:0`；再看 `npu-smi info` 是否有进程占用。
若 `device` 是 `cpu`，说明 torch_npu 没生效（见 `../README.md` §4.3）。

**Q：能不能直接给患者看？**
不能。所有输出是**研究分析结果**，不是诊断结论；Grad-CAM 是模型注意力而非病灶标注。
临床使用必须经主治医师确认，且遵守医院数据与伦理规定。
