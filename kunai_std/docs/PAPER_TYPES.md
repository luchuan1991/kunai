# 论文类型对照：哪些能做、哪些做不了

> 本文件由 `kunai_std/core/paper_qa.py` 生成，勿手改。
> 重新生成：`python -m kunai_std ask --doc`

知识库（ima「临床科研」，10470 条）里出现的研究类型，逐类对照本库真实入口，共 47 类：**可做 27 类、部分可做 4 类、暂不可做 16 类**，覆盖 124 条常见问法。

判断口径：可做 = 数据进、表图出，能直接写进论文；部分可做 = 主体可做但有一到两处需 R 复核或人工补；暂不可做 = 做不了，写清替代路径。

> 命令前缀：本文件在 python -m kunai_std 环境下生成。外网主仓（kunai）用 `python kunai_std_cli.py` 替代 `python -m kunai_std`。

## 一、能做的论文类型

| 论文类型 | 复现路径 | 本库入口 | 注意 |
|---|---|---|---|
| 描述性研究 / 基线特征论文 | ① 读入宽表 → ② 正态性四法并列 → ③ 分组描述（均数±SD / 中位数(IQR)）→ ④ 三线表导出 | stats.describe、stats.table1、stats.three_line | 正态/偏态/软件检验三选一，输出规范三线表（Word/HTML/CSV） |
| 横断面关联研究 | ① 相关矩阵 → ② 单因素回归 → ③ 三模型递进校正 → ④ RCS 看形状 → ⑤ E-value 敏感性 | stats.correlate、stats.linear、stats.logistic、stats.trend | 校正混杂用三模型递进；连续暴露可加 RCS 看形状 |
| 病例对照研究（含巢式病例对照） | ① 结局转 0/1 → ② 单因素 OR → ③ 多因素校正 → ④ 配对改条件 logistic → ⑤ 样本量回算 | stats.logistic、stats.psm、stats.uni_multivar、stats.samplesize | 配对数据用条件 logistic；病例对照样本量用 case_control 公式 |
| 队列研究（回顾性/前瞻性） | ① KM 分层曲线 + log-rank → ② 单因素 Cox → ③ 多因素 Cox → ④ PH 检验 → ⑤ 不成立改时依/分层 Cox | stats.survival、stats.cox_reg、stats.km、stats.cox_adjust | HR 报告前先做 PH 检验（stats.zph）；竞争事件用 competing |
| 诊断准确性研究 | ① 金标准对齐 → ② ROC + DeLong AUC → ③ 约登切点 → ④ 敏感度/特异度/似然比 → ⑤ 两指标 AUC 差异检验 | stats.diagnostic、stats.agreement、stats.roc（pred_val） | 无金标准场景（潜类别模型）未实现 |
| 临床预测模型（开发+验证） | ① 6:2:2 分层拆分 → ② 两集基线 SMD → ③ 训练集单因素→多因素（EPV）→ ④ 建模+列线图 → ⑤ 三集 AUC/校准/DCA/NRI + AUC 顺序校验 | stats.pred_flow、stats.pred_val、stats.nri、stats.nomogram_ex | TRIPOD+AI 清单核查未自动化；外部验证需自备另一中心数据 |
| 预后模型 / 风险评分（生存结局） | ① 定事件与时点 → ② Cox 建模 → ③ C-index + 时间 AUC → ④ 生存校准 + DCA → ⑤ 风险分层 KM + 多时点列线图 | stats.cox_pred_flow、stats.surveval、stats.nomogram_cox | C-index、时间依赖 AUC、生存校准、生存 DCA、风险分层 KM 一次给全 |
| 亚组分析与交互作用 | ① 定亚组 → ② 各层效应 → ③ 交互 LRT → ④ 森林图（未校正+校正两套） | stats.subgroup | 给协变量时同时出未校正与校正两套结果 + 两张森林图 |
| 剂量-反应关系（RCS / 阈值效应） | ① 节点按 AIC/BIC 自动选 → ② RCS 拟合 → ③ 总体/非线性 LRT → ④ 参考值处效应曲线 → ⑤ 阈值分段补切点 CI | stats.trend（RCS）、stats.threshold | 节点数可按 AIC/BIC 自动选；阈值另给 Bootstrap 切点 CI 与 LOESS 平滑 |
| 中介效应分析 | ① 三条路径回归 → ② Bootstrap 间接效应 → ③ 中介比例 → ④ E-value 敏感性 | stats.mediation | 生存结局的中介（logHR 不可加）未实现，需 AFT 或反事实框架 |
| Meta 分析（成对合并） | ① 效应量+SE 整理 → ② 异质性 I² → ③ 合并森林图 → ④ 漏斗图/Egger/Begg → ⑤ 逐一剔除 + 亚组 | stats.meta、stats.meta_bias、stats.meta_sens | 文献检索、去重、PRISMA 流程、RoB 风险偏倚评估需人工/其他工具 |
| 网状 Meta 分析 | ① 对比格式整理 → ② 网络图 → ③ GLS 联赛表 → ④ 设计分解一致性 → ⑤ 节点拆分 + SUCRA | stats.nma | 贝叶斯 MCMC 实现（需 R gemtc/JAGS）未内置，频率学派结果为主 |
| 孟德尔随机化 | ① 等位基因对齐 → ② IVW（含 Q/I²）→ ③ Egger 截距 → ④ 加权中位数 → ⑤ 留一法 / 多变量 MR | causal.mr、causal.mr_methods、causal.mr_egger、causal.mr_mvmr | GWAS 数据获取、LD clumping、Steiger 方向性检验需外部工具 |
| 公共数据库二次分析（NHANES/CHARLS/GBD） | ① XPT/CSV 读取合并 → ② 多周期权重 → ③ 设计变量 strata/PSU → ④ 加权描述与回归 → ⑤ GBD 长转宽 + 标化率 | datasets（读取/合并/权重）、stats.survey、stats.cox_adjust | GBD 的 Joinpoint/APC/BAPC/分解分析未实现；仅做读取、筛选、长转宽与描述 |
| 纵向轨迹分析（GBTM/LCGA） | ① 长表转宽 → ② k=2..5 拟合 → ③ BIC/AvePP/最小组占比定 k → ④ 组参数与轨迹图 → ⑤ 后验分组概率导出 | stats.trajectory、longitudinal.trajectory | 带随机斜率的 GBTM 需 R traj/lcmm，本库给 LCGA 与 R 复核脚本 |
| 动态预测（患者—次/landmark） | ① 患者—次面板（窗口 shift）→ ② 时间切分 → ③ 固定 vs 滚动重训 → ④ 动态 AUC 漂移 → ⑤ 多定义稳健性 | dynamic.build_patient_visit、dynamic.dynamic_eval、dynamic.multi_definition | 经典 landmark 法的多时点联合建模未封装为单独函数；联合模型仅两步法 + R JM 脚本 |
| 影像组学研究 | ① 预处理 + ROI → ② 特征提取 → ③ ICC/方差/相关/Lasso → ④ 建模 → ⑤ 报告（含方法学段） | radiomics.pipeline、radiomics.select、radiomics.model、radiomics.report | 特征提取以自实现 firstorder/shape/glcm 为主，完整 IBSI 特征集需 pyradiomics |
| 中医四诊客观化（舌/脉/面） | ① 采集标定 → ② 特征量化 → ③ 分组比较/分类 → ④ 与证候关联 → ⑤ 可解释性 | tcm.tongue、tcm.pulse、tcm.syndrome、tcm.constitution | 原始采集设备标定（光源、白平衡）需人工控制，算法不能替代 |
| 量表编制与信效度 | ① 条目清洗/反向计分 → ② α 与条目分析 → ③ EFA（平行分析）→ ④ CFA（拟合/CR/AVE）→ ⑤ 计分与常模 | stats.scale、stats.reliability | 序数 CFA（WLSMV）、多组测量等价、CLPM 需 R lavaan（r_advanced 可调） |
| 中医证候/方剂数据挖掘 | ① 术语规范化 → ② 频次 → ③ 聚类分群 → ④ 关联/共现 → ⑤ 网络图 + 桑基图 | stats.cluster、stats.correlate、viz.network、viz.sankey | 专业中医术语规范化、同义词合并需人工或词典；关联规则无专用 Apriori（可用共现+支持度替代） |
| 光谱分析 / 药物信息学 | ① 预处理（SG/SNV/MSC）→ ② PLSR + VIP → ③ 交叉验证 → ④ QSAR/相似性 → ⑤ 靶点富集 | spectra.plsr、spectra.pretreat、drug.qsar、drug.network | 分子对接、分子动力学、TCMSP 全靶点库未内置 |
| 机器学习建模与可解释性 | ① 分层划分 → ② 基线模型 vs 树模型 → ③ 交叉验证调参 → ④ AUC/校准 → ⑤ SHAP/置换重要性 | ml.train、ml.evaluate、ml.explain、stats.pred_val（SHAP） | 图神经网络、Transformer 医学建模未封装；超参搜索规模有限 |
| 真实世界研究（PSM/IPTW/DID/ITS） | ① 处理组定义 → ② PS 建模+匹配（SMD）→ ③ 匹配后回归/生存 → ④ IPTW/DID 敏感性 → ⑤ E-value | stats.psm_flow、stats.psm_reg、stats.psm_surv、causal.iptw、causal.did、longitudinal.its | 目标试验模拟（clone-censor-weight）、TMLE/LTMLE、阴性对照未实现 |
| 复杂抽样加权分析 | ① 权重/strata/PSU → ② 加权描述 → ③ 加权回归 → ④ 设计效应对比 → ⑤ 子群敏感性 | stats.survey、datasets.nhanes_design | 多阶段抽样方差估计的极小子群处理需人工检查 |
| 缺失数据与多重插补 | ① 缺失模式 → ② MICE 插补 m 份 → ③ Rubin 合并 → ④ 与完整病例比较 | stats.missing | 纵向数据的插补未利用时间相关结构（按行独立）；需把相邻次值作为辅助变量 |
| 生存分析进阶（竞争风险/时依/分层） | ① 事件编码 0/1/2 → ② CIF → ③ cause-specific + Fine-Gray → ④ PH/亚分布 PH 检验 → ⑤ 分层/时依/计数过程 | stats.competing、stats.zph、stats.cox_tv、stats.cox_strata、stats.cgph | 多状态模型（Markov 多状态）与 RMST 未实现 |
| 纵向/重复测量建模（LMM/GEE/GLMM） | ① 长表整理 → ② LMM（随机截距/斜率）→ ③ ICC → ④ GEE 稳健对比 → ⑤ 敏感性 | longitudinal.lmm、longitudinal.gee、stats.mixed | GLMM（非高斯）与 Satterthwaite/KR 自由度需 R（r_advanced 可调） |

## 二、部分可做（主体能跑，缺口已标注）

| 论文类型 | 复现路径 | 本库入口 | 缺口 |
|---|---|---|---|
| 随机对照试验（含非劣效） | ① 基线表 + SMD → ② 组内前后差值 → ③ 组间 ANCOVA → ④ 反应率/非劣效 CI | stats.samplesize、stats.test、stats.change、stats.prepost | 整群随机与交叉设计的专门分析、期中分析与适应性设计未实现 |
| 深度学习影像研究（分类/分割/迁移） | ① 图像按类分目录 → ② 迁移学习训练 → ③ Grad-CAM → ④ 独立集评价 → ⑤ 分割另算 Dice/HD95 | dl.train、dl.features、dl.gradcam、dl.seg_train | 需 torch/GPU；原创网络架构、自监督预训练、3D 大模型训练未封装 |
| 组学下游分析（转录组/预后签名） | ① 表达矩阵标准化 → ② DEG → ③ WGCNA/富集 → ④ LASSO-Cox 签名 → ⑤ C-index/校准 | omics.deg、omics.wgcna、omics.enrich、omics.gsea、omics.signature | 上游（FASTQ/BAM/单细胞 h5ad/甲基化 IDAT/CNV）未实现；免疫浸润仅 ssGSEA 打分 |
| 病例报告 / 医案总结 | ① 数据整理 → ② 描述统计 + 随访曲线 → ③ 图表 → ④ CARE 条目人工核对 | stats.describe、stats.three_line、viz | 病例报告的叙事结构、知情同意与 CARE 条目核查未自动化 |

## 三、暂不可做

| 类型 | 原因 | 替代路径 |
|---|---|---|
| 质性研究（访谈/扎根理论/主题分析） | 需要人工编码与反身性分析，本库无定性编码模块 | llm.ask 可辅助转录整理与初筛编码，结论必须人工复核 |
| 卫生经济学评价（成本-效果/Markov/TreeAge） | 未实现 Markov 队列模拟、贴现与 ICER 计算 | 可先用 stats 算效果量，成本模型需 TreeAge/R 或 Excel 自建 |
| GBD 进阶分析（Joinpoint/APC/BAPC/分解） | 只做读取、筛选、长转宽与标化率，未实现趋势分解模型 | Joinpoint 用 NCI 官方软件；APC 用 R apc 包 |
| 药物警戒信号检测（PSSA/ROR/PRR/BCPNN） | 无不成比例分析（disproportionality）与处方序列分析模块 | 可用 stats.rates 手算 ROR 与 CI，序列对称分析需自写 |
| 目标试验模拟 / TMLE / 双稳健估计 | 未实现 clone-censor-weight 与 TMLE/LTMLE | PSM/IPTW/DID 可作近似；TMLE 用 R tmle/tmle3 |
| 多状态模型与 RMST | 未实现多状态 Markov 与限制平均生存时间 | 竞争风险用 competing；RMST 可由 KM 曲线积分近似，尚未封装 |
| 生信上游（FASTQ/BAM/单细胞/甲基化原始数据） | 只做下游统计，无比对、定量、细胞注释流程 | 上游用 FastQC/BWA/CellRanger/Seurat，下游接 omics |
| 分子对接与分子动力学 | 未封装 AutoDock/Vina/GROMACS | drug.network 做靶点富集，对接需外部软件 |
| 原创深度学习架构 / 自监督预训练 / LLM 微调 | 提供训练与迁移学习，不提供新架构实现与 LoRA 微调 | dl 做迁移与即插即用模块；新架构用 PyTorch 自研 |
| 整群随机 / 交叉设计试验 | 样本量未含设计效应（ICC），分析未做 cluster RCT 专用模型 | 样本量手算乘设计效应；分析用 GEE 近似 |
| 无金标准诊断（潜类别模型） | 未实现贝叶斯潜类别与无金标准 ROC | 有金标准走 diagnostic；无金标准用 R randomLCA |
| 进阶 Meta（剂量-反应/诊断准确性 HSROC/单臂率） | 只实现二分类/连续效应量的成对与网状合并 | 剂量-反应用 R dosresmeta；HSROC 用 R mada |
| 时间序列预测（ARIMA/Prophet） | 只有中断时间序列（ITS）的因果解释，无预测模型 | 短期预测用 statsmodels/Prophet |
| 动物实验统计（析因设计/PK 参数） | 未实现析因 ANOVA 专用表与非房室药代参数 | 两组比较用 stats.test；PK 用 WinNonlin/R |
| 空间流行病学与地图 | 无 GIS、空间自相关与空间回归；地图输出受合规约束 | 用 GeoDa/R sf；本库只做非地图统计 |
| 报告规范自动核查（TRIPOD/STROBE/PRISMA） | 未内置清单核对表 | 结果表已按规范字段输出，清单需人工逐条核对 |

## 四、常见问法 → 该用哪个入口

### 描述性研究 / 基线特征论文

- 状态：可做
- 数据前提：一张宽表：分组列 + 若干定量/分类变量
- 复现路径：① 读入宽表 → ② 正态性四法并列 → ③ 分组描述（均数±SD / 中位数(IQR)）→ ④ 三线表导出
- 命令：`python -m kunai_std stats table1 --data 数据.csv --group 分组 --export word`

  - 「我有一批病人的一般资料，想做基线特征表，怎么一键出三线表？」
  - 「怎么判断连续变量用均数±标准差还是中位数和四分位数？」
  - 「基线表要报 P 值还是 SMD？审稿人问起来怎么解释？」
  - 「三线表能直接导出成 Word 吗？」

### 横断面关联研究

- 状态：可做
- 数据前提：单时点测量的暴露与结局，含协变量
- 复现路径：① 相关矩阵 → ② 单因素回归 → ③ 三模型递进校正 → ④ RCS 看形状 → ⑤ E-value 敏感性
- 命令：`python -m kunai_std stats logistic_adjust --data 数据.csv --y 结局 --x 暴露 --adjust 年龄,性别`

  - 「横断面数据想找某个指标和疾病的相关性，该用相关还是回归？」
  - 「横断面研究能说因果吗？审稿人会不会卡这条？」
  - 「连续型暴露和结局的关系可能是 U 型，怎么检验？」
  - 「多个指标一起分析，P 值要做多重比较校正吗？」

### 病例对照研究（含巢式病例对照）

- 状态：可做
- 数据前提：结局 0/1 + 暴露 + 协变量；配对设计另给配对 ID
- 复现路径：① 结局转 0/1 → ② 单因素 OR → ③ 多因素校正 → ④ 配对改条件 logistic → ⑤ 样本量回算
- 命令：`python -m kunai_std stats uni_multivar --data 数据.csv --y 结局 --x 暴露,协变量 --family logistic`

  - 「病例对照研究算 OR，需要报哪些校正后的模型？」
  - 「1:1 配对的病例对照数据，能用普通 logistic 吗？」
  - 「巢式病例对照和普通病例对照在统计上差在哪？」
  - 「病例对照研究怎么估算需要多少样本？」

### 队列研究（回顾性/前瞻性）

- 状态：可做
- 数据前提：随访时间 + 事件指示（0/1）+ 暴露与协变量
- 复现路径：① KM 分层曲线 + log-rank → ② 单因素 Cox → ③ 多因素 Cox → ④ PH 检验 → ⑤ 不成立改时依/分层 Cox
- 命令：`python -m kunai_std stats cox_adjust --data 数据.csv --time 随访月 --event 结局 --x 暴露 --adjust 年龄,性别`

  - 「随访数据想算某因素的 HR，Cox 怎么跑？」
  - 「KM 曲线和 Cox 回归分别该放正文还是附图？」
  - 「比例风险假设不成立怎么办？」
  - 「随访有失访，能做到什么程度？」

### 随机对照试验（含非劣效）

- 状态：部分可做
- 数据前提：分组 + 基线值 + 随访值（或仅随访值）
- 复现路径：① 基线表 + SMD → ② 组内前后差值 → ③ 组间 ANCOVA → ④ 反应率/非劣效 CI
- 命令：`python -m kunai_std stats change --data 数据.csv --group 分组 --baseline 基线 --followup 随访`

  - 「两组干预前后都有数据，该用差值 t 检验还是 ANCOVA？」
  - 「非劣效试验的样本量和边界怎么定？」
  - 「随机对照试验的基线表要不要做统计学检验？」
  - 「临床试验的 CONSORT 流程图平台能画吗？」
- 缺口：整群随机与交叉设计的专门分析、期中分析与适应性设计未实现

### 诊断准确性研究

- 状态：可做
- 数据前提：金标准 0/1 + 待评价指标（连续或分类）
- 复现路径：① 金标准对齐 → ② ROC + DeLong AUC → ③ 约登切点 → ④ 敏感度/特异度/似然比 → ⑤ 两指标 AUC 差异检验
- 命令：`python -m kunai_std stats diagnostic --data 数据.csv --gold 金标准 --test 待评价指标`

  - 「新指标和金标准比，AUC、敏感度、特异度怎么一起算？」
  - 「两个指标的 AUC 有没有差异，怎么检验？」
  - 「诊断切点用约登指数还是固定临床阈值？」
  - 「两种检查方法的一致性怎么报？」
- 缺口：无金标准场景（潜类别模型）未实现

### 临床预测模型（开发+验证）

- 状态：可做
- 数据前提：结局 0/1 + 候选预测变量（建议 ≥10 事件/变量）
- 复现路径：① 6:2:2 分层拆分 → ② 两集基线 SMD → ③ 训练集单因素→多因素（EPV）→ ④ 建模+列线图 → ⑤ 三集 AUC/校准/DCA/NRI + AUC 顺序校验
- 命令：`python -m kunai_std stats predflow --data 数据.csv --y 结局 --xs 年龄,性别,BMI --ratio 0.6 --test-ratio 0.2`

  - 「想做一个术后并发症的预测模型，从拆分数据到列线图怎么走？」
  - 「训练集、测试集、验证集到底怎么分？比例多少合理？」
  - 「测试集 AUC 比训练集还高，是不是哪里错了？」
  - 「校准曲线和决策曲线分别说明什么？」
  - 「预测模型要发 SCI，需要报哪些指标才够？」
- 缺口：TRIPOD+AI 清单核查未自动化；外部验证需自备另一中心数据

### 预后模型 / 风险评分（生存结局）

- 状态：可做
- 数据前提：随访时间 + 事件 + 候选变量
- 复现路径：① 定事件与时点 → ② Cox 建模 → ③ C-index + 时间 AUC → ④ 生存校准 + DCA → ⑤ 风险分层 KM + 多时点列线图
- 命令：`python -m kunai_std stats coxflow --data 数据.csv --time 随访月 --event 结局 --xs 年龄,分期`

  - 「想预测患者 1/3/5 年生存率并做列线图，怎么实现？」
  - 「C-index 和 AUC 有什么区别，该报哪个？」
  - 「预后模型的外部验证只有一家医院的数据够吗？」
  - 「怎么把患者分成高低危两组画 KM？」

### 亚组分析与交互作用

- 状态：可做
- 数据前提：暴露 + 结局 + 若干分类亚组变量
- 复现路径：① 定亚组 → ② 各层效应 → ③ 交互 LRT → ④ 森林图（未校正+校正两套）
- 命令：`python -m kunai_std stats subgroup --data 数据.csv --y 结局 --x 暴露 --subgroups 性别,分期`

  - 「亚组分析要报交互 P 还是各亚组内的 P？」
  - 「森林图能不能同时给未校正和校正后的两套？」
  - 「亚组里某一层样本很少，还能估吗？」
  - 「亚组分析算不算多重比较，需要校正吗？」

### 剂量-反应关系（RCS / 阈值效应）

- 状态：可做
- 数据前提：连续暴露 + 结局（线性/logistic/cox 皆可）
- 复现路径：① 节点按 AIC/BIC 自动选 → ② RCS 拟合 → ③ 总体/非线性 LRT → ④ 参考值处效应曲线 → ⑤ 阈值分段补切点 CI
- 命令：`python -m kunai_std stats trend --data 数据.csv --y 结局 --x 指标 --knots auto`

  - 「连续指标和死亡风险可能是非线性，RCS 怎么设节点？」
  - 「RCS 的非线性 P 值是怎么算出来的？」
  - 「拐点在哪、置信区间怎么给？」
  - 「RCS 和分段回归该选哪个？」

### 中介效应分析

- 状态：可做
- 数据前提：暴露 + 中介 + 结局（+ 协变量）
- 复现路径：① 三条路径回归 → ② Bootstrap 间接效应 → ③ 中介比例 → ④ E-value 敏感性
- 命令：`python -m kunai_std stats mediation --data 数据.csv --y 结局 --x 暴露 --m 中介`

  - 「想证明某指标是通过炎症因子影响预后的，中介分析怎么做？」
  - 「中介比例 30% 怎么解释？能说「30% 由它介导」吗？」
  - 「二分类结局能做中介分析吗？」
  - 「Bootstrap 要抽多少次？结果怎么报？」
- 缺口：生存结局的中介（logHR 不可加）未实现，需 AFT 或反事实框架

### Meta 分析（成对合并）

- 状态：可做
- 数据前提：每行一个研究的效应值与标准误（或 2×2 表）
- 复现路径：① 效应量+SE 整理 → ② 异质性 I² → ③ 合并森林图 → ④ 漏斗图/Egger/Begg → ⑤ 逐一剔除 + 亚组
- 命令：`python -m kunai_std stats meta --data 研究.csv --effect effect --se se`

  - 「合并多个研究的 OR，随机效应还是固定效应？」
  - 「I² 80% 怎么办？亚组和敏感性分析怎么写？」
  - 「漏斗图不对称就是发表偏倚吗？」
  - 「研究只有 6 篇，Egger 检验还有意义吗？」
- 缺口：文献检索、去重、PRISMA 流程、RoB 风险偏倚评估需人工/其他工具

### 网状 Meta 分析

- 状态：可做
- 数据前提：study, treat1, treat2, effect, se（一行一个对比）
- 复现路径：① 对比格式整理 → ② 网络图 → ③ GLS 联赛表 → ④ 设计分解一致性 → ⑤ 节点拆分 + SUCRA
- 命令：`python -m kunai_std stats nma --data 对比数据.csv --measure OR`

  - 「三种术式两两比较的研究都有，能做网状 Meta 吗？」
  - 「SUCRA 排序第一就能说这个方案最好吗？」
  - 「网状 Meta 的一致性怎么检验？」
  - 「有的研究是三臂的，协方差怎么处理？」
- 缺口：贝叶斯 MCMC 实现（需 R gemtc/JAGS）未内置，频率学派结果为主

### 孟德尔随机化

- 状态：可做
- 数据前提：暴露与结局的 GWAS 汇总统计（SNP、beta、se、等位基因）
- 复现路径：① 等位基因对齐 → ② IVW（含 Q/I²）→ ③ Egger 截距 → ④ 加权中位数 → ⑤ 留一法 / 多变量 MR
- 命令：`python -m kunai_std causal mr --exposure 暴露GWAS.csv --outcome 结局GWAS.csv`

  - 「两样本孟德尔随机化，IVW 和 MR-Egger 结果不一致怎么解释？」
  - 「等位基因方向对不上，会不会算反？」
  - 「多效性怎么检验？Egger 截距有意义吗？」
  - 「能不能做多变量 MR 校正另一个性状？」
- 缺口：GWAS 数据获取、LD clumping、Steiger 方向性检验需外部工具

### 公共数据库二次分析（NHANES/CHARLS/GBD）

- 状态：可做
- 数据前提：官方 XPT/CSV/DTA 文件 + 权重、分层、PSU 变量
- 复现路径：① XPT/CSV 读取合并 → ② 多周期权重 → ③ 设计变量 strata/PSU → ④ 加权描述与回归 → ⑤ GBD 长转宽 + 标化率
- 命令：`python -m kunai_std stats survey --data nhanes.csv --vars RIDAGEYR --weight WTMEC2YR --strata SDMVSTRA --psu SDMVPSU`

  - 「NHANES 多个周期合并，权重怎么处理？」
  - 「用 NHANES 做队列研究，有什么坑？」
  - 「GBD 数据想算年龄标化率和趋势，平台能做吗？」
  - 「复杂抽样数据不做加权会怎样？」
- 缺口：GBD 的 Joinpoint/APC/BAPC/分解分析未实现；仅做读取、筛选、长转宽与描述

### 纵向轨迹分析（GBTM/LCGA）

- 状态：可做
- 数据前提：长表：个体 ID + 时间 + 重复测量值
- 复现路径：① 长表转宽 → ② k=2..5 拟合 → ③ BIC/AvePP/最小组占比定 k → ④ 组参数与轨迹图 → ⑤ 后验分组概率导出
- 命令：`python -m kunai_std stats trajectory --data 长表.csv --y 评分 --time 随访月 --subject 患者编号 --k 2,3,4`

  - 「患者评分随访四次，想分几种变化轨迹，怎么定组数？」
  - 「轨迹分析一定要用 GBTM 吗？LCGA 差在哪？」
  - 「每组至少要有多少人？只有 60 人的小组能留吗？」
  - 「轨迹分组后想比较组间生存，可以吗？」
- 缺口：带随机斜率的 GBTM 需 R traj/lcmm，本库给 LCGA 与 R 复核脚本

### 动态预测（患者—次/landmark）

- 状态：可做
- 数据前提：长表：患者 ID + 次序/时间 + 每次测量值 + 当次结局
- 复现路径：① 患者—次面板（窗口 shift）→ ② 时间切分 → ③ 固定 vs 滚动重训 → ④ 动态 AUC 漂移 → ⑤ 多定义稳健性
- 命令：`python -m kunai_std dynamic panel --data 长表.csv --id 患者 --time 次序 --features sbp,ufr --outcome IDH`

  - 「每次透析都要预测会不会低血压，样本单位怎么定？」
  - 「用当次血压预测当次低血压，AUC 0.95 正常吗？」
  - 「模型上线半年后还准不准，怎么验证？」
  - 「同一个结局有几种定义，结论不一致怎么办？」
- 缺口：经典 landmark 法的多时点联合建模未封装为单独函数；联合模型仅两步法 + R JM 脚本

### 影像组学研究

- 状态：可做
- 数据前提：影像（NIfTI/DICOM）+ ROI 掩膜 + 临床标签
- 复现路径：① 预处理 + ROI → ② 特征提取 → ③ ICC/方差/相关/Lasso → ④ 建模 → ⑤ 报告（含方法学段）
- 命令：`python -m kunai_std radiomics run --root 数据根目录 --out 产物目录`

  - 「CT 影像想做影像组学预测疗效，流程是什么样的？」
  - 「一千多个特征怎么降到十几个？」
  - 「瘤内和瘤周都要，怎么定义环状区域？」
  - 「多中心数据扫描参数不同，需要先做什么？」
- 缺口：特征提取以自实现 firstorder/shape/glcm 为主，完整 IBSI 特征集需 pyradiomics

### 深度学习影像研究（分类/分割/迁移）

- 状态：部分可做
- 数据前提：按类别分目录的图像；分割需影像+掩膜配对
- 复现路径：① 图像按类分目录 → ② 迁移学习训练 → ③ Grad-CAM → ④ 独立集评价 → ⑤ 分割另算 Dice/HD95
- 命令：`python -m kunai_std dl train --data 图像目录 --epochs 30`

  - 「几百张 CT 切片能训练 CNN 吗？会不会过拟合？」
  - 「迁移学习和从头训练差多少？」
  - 「模型说是看着病灶判断的，怎么可视化证据？」
  - 「分割的 Dice 和 HD95 怎么算？」
- 缺口：需 torch/GPU；原创网络架构、自监督预训练、3D 大模型训练未封装

### 中医四诊客观化（舌/脉/面）

- 状态：可做
- 数据前提：舌/面图像、脉波信号、证候评分表
- 复现路径：① 采集标定 → ② 特征量化 → ③ 分组比较/分类 → ④ 与证候关联 → ⑤ 可解释性
- 命令：`python -m kunai_std tcm tongue --image 舌图.png`

  - 「舌图能自动算出苔色苔质的量化指标吗？」
  - 「脉波信号怎么提取有生理意义的特征？」
  - 「中医体质问卷的转化分怎么算？」
  - 「舌象分类论文，样本量至少要多少张？」
- 缺口：原始采集设备标定（光源、白平衡）需人工控制，算法不能替代

### 组学下游分析（转录组/预后签名）

- 状态：部分可做
- 数据前提：已标准化的表达矩阵 + 分组/生存信息
- 复现路径：① 表达矩阵标准化 → ② DEG → ③ WGCNA/富集 → ④ LASSO-Cox 签名 → ⑤ C-index/校准
- 命令：`python -m kunai_std omics deg --expr 表达矩阵.csv --group 分组.csv`

  - 「GEO 下载的表达矩阵，差异分析和富集怎么跑？」
  - 「WGCNA 找关键模块，和临床性状怎么关联？」
  - 「LASSO 建预后签名，C-index 0.68 算好吗？」
  - 「单细胞数据平台能处理吗？」
- 缺口：上游（FASTQ/BAM/单细胞 h5ad/甲基化 IDAT/CNV）未实现；免疫浸润仅 ssGSEA 打分

### 量表编制与信效度

- 状态：可做
- 数据前提：条目级数据（每行一人，每列一个条目）
- 复现路径：① 条目清洗/反向计分 → ② α 与条目分析 → ③ EFA（平行分析）→ ④ CFA（拟合/CR/AVE）→ ⑤ 计分与常模
- 命令：`python -m kunai_std stats reliability --data 量表.csv --items Q1-Q20`

  - 「自编量表 20 个条目，先做 EFA 还是 CFA？」
  - 「Cronbach α 0.65 能发吗？怎么提高？」
  - 「CFA 拟合指标看哪几个，标准是什么？」
  - 「量表要做跨性别测量等价，平台支持吗？」
- 缺口：序数 CFA（WLSMV）、多组测量等价、CLPM 需 R lavaan（r_advanced 可调）

### 中医证候/方剂数据挖掘

- 状态：可做
- 数据前提：处方/症状矩阵（0-1 或频次）
- 复现路径：① 术语规范化 → ② 频次 → ③ 聚类分群 → ④ 关联/共现 → ⑤ 网络图 + 桑基图
- 命令：`python -m kunai_std stats cluster --data 处方.csv --vars 药1,药2,药3`

  - 「300 首处方想找用药规律，频次、聚类、关联怎么排？」
  - 「证候四分类做出来，怎么解释各类的临床意义？」
  - 「药对关联用什么指标，支持度还是 lift？」
  - 「名医医案的数据挖掘论文，统计部分怎么写？」
- 缺口：专业中医术语规范化、同义词合并需人工或词典；关联规则无专用 Apriori（可用共现+支持度替代）

### 光谱分析 / 药物信息学

- 状态：可做
- 数据前提：光谱矩阵 + 参考值；或 SMILES + 活性
- 复现路径：① 预处理（SG/SNV/MSC）→ ② PLSR + VIP → ③ 交叉验证 → ④ QSAR/相似性 → ⑤ 靶点富集
- 命令：`python -m kunai_std spectra plsr --matrix 光谱.csv --y 含量.csv`

  - 「近红外光谱想建含量预测模型，预处理怎么选？」
  - 「PLSR 的 VIP 大于 1 是什么意思？」
  - 「网络药理学靶点富集平台能做吗？」
  - 「化合物相似性怎么算的？」
- 缺口：分子对接、分子动力学、TCMSP 全靶点库未内置

### 机器学习建模与可解释性

- 状态：可做
- 数据前提：特征矩阵 + 标签；多中心需中心列
- 复现路径：① 分层划分 → ② 基线模型 vs 树模型 → ③ 交叉验证调参 → ④ AUC/校准 → ⑤ SHAP/置换重要性
- 命令：`python -m kunai_std ml train --data 数据.csv --outcome 标签 --features 特征1,特征2`

  - 「XGBoost 和 logistic 哪个更好，怎么比才公平？」
  - 「SHAP 图怎么看？能说明因果吗？」
  - 「多中心数据想留一个中心做外部验证，怎么切？」
  - 「样本只有 300 例，能做机器学习吗？」
- 缺口：图神经网络、Transformer 医学建模未封装；超参搜索规模有限

### 真实世界研究（PSM/IPTW/DID/ITS）

- 状态：可做
- 数据前提：处理/对照标识 + 协变量 + 结局（+ 时间）
- 复现路径：① 处理组定义 → ② PS 建模+匹配（SMD）→ ③ 匹配后回归/生存 → ④ IPTW/DID 敏感性 → ⑤ E-value
- 命令：`python -m kunai_std stats psmflow --data 数据.csv --treat 干预 --covariates 年龄,性别`

  - 「回顾性数据比较两种治疗方案，PSM 怎么做才规范？」
  - 「匹配后样本少了很多，还能说明问题吗？」
  - 「PSM 和 IPTW 该用哪个？」
  - 「政策或流程改变前后的数据，怎么分析？」
- 缺口：目标试验模拟（clone-censor-weight）、TMLE/LTMLE、阴性对照未实现

### 复杂抽样加权分析

- 状态：可做
- 数据前提：权重 + 分层 + PSU 变量
- 复现路径：① 权重/strata/PSU → ② 加权描述 → ③ 加权回归 → ④ 设计效应对比 → ⑤ 子群敏感性
- 命令：`python -m kunai_std stats survey --data 数据.csv --vars 指标 --weight 权重 --strata 分层 --psu PSU`

  - 「复杂抽样数据的标准误为什么比普通算法大？」
  - 「权重变量选错会有什么后果？」
  - 「只有一个 PSU 的分层怎么处理？」
  - 「加权后还能做 logistic 回归吗？」
- 缺口：多阶段抽样方差估计的极小子群处理需人工检查

### 缺失数据与多重插补

- 状态：可做
- 数据前提：含缺失的数据框
- 复现路径：① 缺失模式 → ② MICE 插补 m 份 → ③ Rubin 合并 → ④ 与完整病例比较
- 命令：`python -m kunai_std stats missing --data 数据.csv --m 20`

  - 「数据有 20% 缺失，直接删还是插补？」
  - 「多重插补要插几次？结果怎么合并？」
  - 「缺失不是随机的（MNAR）怎么办？」
  - 「插补后做回归，标准误要怎么处理？」
- 缺口：纵向数据的插补未利用时间相关结构（按行独立）；需把相邻次值作为辅助变量

### 生存分析进阶（竞争风险/时依/分层）

- 状态：可做
- 数据前提：时间 + 多状态事件编码（0 删失/1 目标/2 竞争）
- 复现路径：① 事件编码 0/1/2 → ② CIF → ③ cause-specific + Fine-Gray → ④ PH/亚分布 PH 检验 → ⑤ 分层/时依/计数过程
- 命令：`python -m kunai_std stats competing --data 数据.csv --time 时间 --status 状态`

  - 「有竞争事件（如死于其他原因）时，普通 Cox 会偏吗？」
  - 「Fine-Gray 的 sHR 和 cause-specific HR 有什么区别？」
  - 「随访中某个指标反复测量，能做时依 Cox 吗？」
  - 「比例风险检验不通过，除了分时段还有什么办法？」
- 缺口：多状态模型（Markov 多状态）与 RMST 未实现

### 纵向/重复测量建模（LMM/GEE/GLMM）

- 状态：可做
- 数据前提：长表：ID + 时间 + 结局 + 协变量
- 复现路径：① 长表整理 → ② LMM（随机截距/斜率）→ ③ ICC → ④ GEE 稳健对比 → ⑤ 敏感性
- 命令：`python -m kunai_std stats mixed --data 长表.csv --y 指标 --time 时间 --subject ID`

  - 「同一病人多次测量，能用普通线性回归吗？」
  - 「混合模型和 GEE 结果不一样，该报哪个？」
  - 「随机截距和随机斜率怎么选？」
  - 「结局是二分类的重复测量，平台能做吗？」
- 缺口：GLMM（非高斯）与 Satterthwaite/KR 自由度需 R（r_advanced 可调）

### 病例报告 / 医案总结

- 状态：部分可做
- 数据前提：病例级数据或文字病历
- 复现路径：① 数据整理 → ② 描述统计 + 随访曲线 → ③ 图表 → ④ CARE 条目人工核对
- 命令：`python -m kunai_std stats describe --data 病例.csv`

  - 「单病例报告需要做统计吗？」
  - 「一系列医案想总结疗效，能做什么分析？」
  - 「病例报告的 CARE 清单平台能核查吗？」
- 缺口：病例报告的叙事结构、知情同意与 CARE 条目核查未自动化
