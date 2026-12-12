# 复现知识库论文：逐类对照

> 口径先说清楚：下面的判定依据是**论文标题与摘要所示的研究范式**，不是逐篇读过原文 Methods。
> 用途是让人拿到一篇同类论文时，知道"这套分析在本库怎么走、会卡在哪一步"，
> 具体参数仍要按原文的变量定义、随访窗口、纳排标准重设。

知识库是 ima「临床科研」（10470 条）。按其中反复出现的论文范式归成三档：

| 档位 | 含义 | 本库状态 |
|---|---|---|
| A 直接复现 | 数据进来，表和图能出到可投稿的程度 | 27 类，见 `docs/PAPER_TYPES.md` |
| B 需补一步 | 主体能跑，某一步要 R 复核、换数据源或人工补 | 4 类 |
| C 复现不了 | 缺方法或缺数据，做了也是假复现 | 16 类，见文末 |

---

## 一、A 档：能直接复现的论文范式

### 1. 病例对照 / 危险因素筛选

**样本**：《基于病例对照研究的代谢综合征危险因素筛选和风险评估》（重庆医科大学，2018）

| 步 | 做什么 | 命令/入口 |
|---|---|---|
| 1 | 结局转 0/1，检查事件数与 EPV | `stats uni --family logistic` |
| 2 | 单因素 OR | 同上（输出单因素表） |
| 3 | 多因素校正（三模型递进） | `stats logistic_adjust` |
| 4 | 1:1 配对则条件 logistic | `stats psmreg --kind clogit` |
| 5 | 样本量回算 | `stats samplesize --kind case_control` |

**卡点**：无。配对层里结局完全一致的比例高时，条件 logistic 会自动改给"常规 logistic + 按对聚类"，并提示原因。

### 2. 队列 / 生存分析

**样本**：《微调3号方对肺脾气虚型晚期非小细胞肺癌患者生存结局的影响：一项回顾性队列研究》（无锡，2025）

| 步 | 做什么 | 命令/入口 |
|---|---|---|
| 1 | KM 分层曲线 + log-rank | `stats km` |
| 2 | 单因素 Cox → 多因素 Cox | `stats cox` / `stats cox_adjust` |
| 3 | PH 检验（`.zph`），不成立改时依或分层 | `stats zph` / `stats cox_tv` / `stats strata` |
| 4 | 混杂控制：PSM 或 IPTW | `stats psmflow` / `causal iptw` |
| 5 | 竞争事件（死因竞争）另算 CIF + Fine-Gray | `stats competing` |

**卡点**：无。回顾性队列常见的"用药组病情更重"用 PSM 处理，SMD 与 Love 图都会出。

### 3. 前瞻队列 / 发病风险预测

**样本**：《新疆维吾尔族代谢综合征相关因子对心血管疾病发病风险预测的队列研究》（2022）

| 步 | 做什么 | 命令/入口 |
|---|---|---|
| 1 | 6:2:2 分层拆分（按事件分层） | `stats splitdata --test-ratio 0.2` |
| 2 | 两集基线 + SMD | `stats setscmp` |
| 3 | 训练集筛变量（EPV 提示） | `stats screen` |
| 4 | Cox 建模 + 多时点列线图 | `stats coxfit` |
| 5 | 三集 C-index / 时间 AUC / 校准 / DCA | `stats coxval` |
| 6 | 一键五步 | `stats coxflow` |

**卡点**：无。三集 C-index 顺序由系统硬校验，测试集高于训练集会直接判"本次结果不作最终性能"。

### 4. 横断面 + 聚类 + 证候分型

**样本**：《基于聚类分析及贝叶斯网络的…郁发作中医证候的横断面研究》

| 步 | 做什么 | 命令/入口 |
|---|---|---|
| 1 | 症状频次与描述 | `stats describe` / `stats table1` |
| 2 | 聚类分群（层次/K-means/PAM + 轮廓系数） | `stats cluster` |
| 3 | 群间特征画像与证候命名 | 聚类输出 + `stats batch` |
| 4 | 关联/共现网络 | `ks.viz.network()`（库函数，CLI 未暴露） |

**卡点**：**贝叶斯网络结构学习未实现**（`stats` 无 BN）。这一篇若核心图是"证候-症状有向图"，需用 R `bnlearn` 补，本库只能给聚类与共现。

### 5. 中医体质/舌象图像分类

**样本**：《基于舌图像深度特征融合的中医体质分类方法研究》（北京生物医学工程，2020）、《Vision Transformer 模型在中医舌诊图像分类中的应用研究》（2025）

| 步 | 做什么 | 命令/入口 |
|---|---|---|
| 1 | 舌图特征量化（Lab/纹理熵/光泽） | `tcm tongue --image` |
| 2 | 深度学习分类（ResNet 迁移） | `dl train` |
| 3 | 可解释性（Grad-CAM） | `dl gradcam` |
| 4 | 独立集 AUC/敏感度/特异度 | `ml compare` |

**卡点**：ViT 原文那种"改架构做对比"属 B 档——本库能跑迁移学习与即插即用模块，但不提供新架构实现与消融实验框架。

### 6. 公共数据库二次分析（NHANES/CHARLS）

**样本**：《NHANES+CHARLS 双国队列：胰岛素抵抗与死亡》《NHANES+机器学习+LightGBM 和 SHAP 做共病预测》

| 步 | 做什么 | 命令/入口 |
|---|---|---|
| 1 | XPT/CSV 读取与按 SEQN 合并 | `datasets.nhanes_merge` |
| 2 | 多周期权重（自动除周期数） | `datasets.nhanes_cycle_weights` |
| 3 | 设计变量校验（权重 vs strata/PSU） | `datasets.nhanes_design` |
| 4 | 加权描述 / 加权 logistic 或 Cox | `stats survey --weight --strata --psu` |
| 5 | 机器学习 + SHAP | `ml train` / `stats predval`（SHAP） |

**卡点**：按 NHANES 官方权重的多阶段方差估计已做 Taylor 线性化；但**子群分析时单 PSU 层**的处理需人工检查（本库会告警，不替你做合并）。

### 7. SEER 生存分析

**样本**：《还不知道怎么利用 SEER 数据库做预后分析？万能模板教你拿下 SCI》

| 步 | 做什么 | 命令/入口 |
|---|---|---|
| 1 | 纳入排除 + 缺失处理 | `stats missing` / `stats dataops` |
| 2 | 基线表 | `stats table1` |
| 3 | KM + log-rank（按分期/治疗） | `stats km` |
| 4 | 单/多因素 Cox | `stats cox_adjust` |
| 5 | 列线图 + C-index + 校准 | `stats nomogram` / `stats surveval` |
| 6 | 竞争风险（其他死因） | `stats competing` |

**卡点**：SEER*Stat 导出与变量重编码属数据准备，本库不代做；分析部分全通。

### 8. 诊断准确性

**样本**：《无金标准下两种诊断方法准确度的贝叶斯估计》

| 步 | 做什么 | 命令/入口 |
|---|---|---|
| 1 | 金标准明确时：ROC + DeLong | `stats diagnostic --gold --test` |
| 2 | 切点（约登）与四格表 | 同上（`stats diagnostic` 一次给全） |
| 3 | 两指标 AUC 差异 | `stats predval` 的 AUC 对比 |

**卡点**：**无金标准（潜类别模型）做不了**，这一篇属 C 档；有金标准的部分可直接复现。

### 9. 量表编制与信效度

**样本**：《中医病例报告质量评价量表研制》（湖南中医药大学硕士论文）

| 步 | 做什么 | 命令/入口 |
|---|---|---|
| 1 | 条目分析、α、条目-总分相关 | `stats reliability --items` |
| 2 | EFA（平行分析定因子数 + 旋转） | `stats reliability`（EFA） |
| 3 | CFA（拟合指标、CR、AVE、Fornell-Larcker） | `stats reliability --cfa` |
| 4 | 计分与分级 | `tcm syndrome` / 自写加权 |

**卡点**：序数条目（4–5 级）的 WLSMV 估计与多组测量等价需 R `lavaan`，属 B 档；ML 估计可直接跑。

### 10. 网络药理学 + 机器学习（不含对接）

**样本**：《网络药理+孟德尔随机化+机器学习，破解枇杷叶抗哮喘"多靶点"密码》

| 步 | 做什么 | 命令/入口 |
|---|---|---|
| 1 | 靶点-疾病超几何富集 | `drug network` |
| 2 | 化合物相似性/指纹 | `drug similarity` |
| 3 | 孟德尔随机化（因果佐证） | `causal mr` |
| 4 | 机器学习筛选核心靶点 | `ml train` |

**卡点**：**分子对接与动力学做不了**（C 档），TCMSP 全靶点库也未内置；这三步需外部软件。

### 11. 真实世界研究 / PSM

**样本**：《倾向性评分法在中医复杂干预非随机化数据疗效评价中的应用》

| 步 | 做什么 | 命令/入口 |
|---|---|---|
| 1 | PS 建模 + 卡钳最近邻匹配 | `stats psmflow` |
| 2 | 匹配前后 SMD、Love 图、PS 密度 | 同上 |
| 3 | 匹配后线性/logistic/条件 logistic | `stats psmreg` |
| 4 | 匹配后 Cox（常规/分层/稳健/脆弱） | `stats psmsurv` |
| 5 | 匹配前后 KM | `stats psmkm` |
| 6 | 敏感性：IPTW / E-value | `causal iptw` / `causal evalue` |

**卡点**：无。目标试验模拟（clone-censor-weight）与 TMLE 未实现，属 C 档。

### 12. 纵向轨迹（GBTM 类）

**样本**：《TyG 动态轨迹与危重房颤患者全因死亡风险预测评价（GBTM+MIMIC，IF=15.6）》

| 步 | 做什么 | 命令/入口 |
|---|---|---|
| 1 | MIMIC 导出为长表（外部完成） | — |
| 2 | 轨迹拟合 k=2..5，BIC/AvePP 定组数 | `stats trajectory --k 2,3,4,5` |
| 3 | 各组轨迹图与占比 | 同上 |
| 4 | 轨迹组 + Cox 预测死亡 | `stats cox_adjust`（组别作暴露） |

**卡点**：原文若用带随机斜率的 GBTM，本库给的是 LCGA（组内无随机效应），属 B 档；会自动写 R `traj/lcmm` 复核脚本。

### 13. Meta 分析（含网状）

**样本**：《大语言模型简化放射学报告：系统综述与荟萃分析》（Lancet 子刊）

| 步 | 做什么 | 命令/入口 |
|---|---|---|
| 1 | 效应量 + SE 整理 | 手工/`stats dataops` |
| 2 | 异质性与合并（随机效应） | `stats meta --model random` |
| 3 | 森林图 | 同上 |
| 4 | 发表偏倚（漏斗图/Egger/Begg/剪补） | `stats metabias` |
| 5 | 敏感性（逐一剔除/亚组/权重） | `stats metasens` |
| 6 | 三种以上干预的间接比较 | `stats nma` |

**卡点**：**文献检索、去重、PRISMA 流程图、RoB 风险偏倚评估做不了**——这一步占系统综述一半工作量，必须人工 + 文献管理工具。

### 14. 孟德尔随机化

**样本**：《孟德尔随机化与 GBD 为基础，贯通 WGCNA、单细胞测序至分子对接的全链条靶点发现》

| 步 | 做什么 | 命令/入口 |
|---|---|---|
| 1 | 等位基因对齐（链翻转/回文） | `ks.causal.mr_harmonize()` |
| 2 | IVW（含 Q/I²） | `ks.causal.mr_methods()`；或 `causal mr` 一条跑完 |
| 3 | MR-Egger（截距=多效性） | `ks.causal.mr_egger()` |
| 4 | 加权中位数 | `ks.causal.mr_wm()` |
| 5 | 多变量 MR / 单样本 MR | `ks.causal.mr_mvmr()` / `ks.causal.mr_onesample()` |

**卡点**：GWAS 数据获取与 LD clumping 需外部工具；**单细胞与分子对接**属 C 档。这条链能复现 MR 段，复现不了两端。

---

## 二、B 档：主体能跑，但有一到两处要补

| 论文范式 | 能跑到哪一步 | 差在哪 | 补法 |
|---|---|---|---|
| 深度学习新架构（ViT 改进、注意力模块对比） | 迁移学习、Grad-CAM、独立集评价 | 没有新架构实现与消融框架 | 本库 `dl/pnp` 提供 95 个即插即用模块（自实现 13 + 上游 82），改模型需自己写 PyTorch |
| GBTM 带随机斜率 | LCGA 拟合、组数选择、轨迹图 | 组内无随机效应 | `stats trajectory` 自动写 R `traj`/`lcmm` 脚本 |
| 序数 CFA / 测量等价 / CLPM | ML 估计的 CFA、CR/AVE | 需 WLSMV 与多组约束 | `stats radv` → R `lavaan` |
| 联合模型（纵向+生存） | 两步法（个体均值+斜率 → Cox） | 不处理纵向与生存的相互依赖 | `dynamic joint` 自动写 R `JM` 脚本复核 |
| RCT 的整群/交叉设计 | 两组比较、ANCOVA、非劣效 CI | 无设计效应与 cluster 专用模型 | 样本量手乘设计效应，分析用 GEE 近似 |

---

## 三、C 档：复现不了（16 类）

| 类型 | 为什么不行 | 替代 |
|---|---|---|
| 质性研究（访谈/扎根理论） | 需人工编码与反身性分析 | `llm.ask` 辅助整理，结论人工 |
| 卫生经济学（成本-效果/Markov） | 无 Markov 队列与 ICER | TreeAge / R |
| GBD 进阶（Joinpoint/APC/BAPC/分解） | 只做读取与标化率 | NCI Joinpoint；R `apc` |
| 药物警戒（PSSA/ROR/PRR/BCPNN） | 无不成比例分析 | `stats prop` 手算 ROR |
| 目标试验模拟 / TMLE | 无 clone-censor-weight 与 TMLE | R `tmle`/`tmle3` |
| 多状态模型 / RMST | 未实现 | R `mstate`；RMST 可用 KM 积分 |
| 生信上游（FASTQ/BAM/单细胞/甲基化） | 无比对、定量、细胞注释 | FastQC/BWA/CellRanger/Seurat |
| 分子对接与动力学 | 未封装 AutoDock/GROMACS | 外部软件 |
| 原创深度学习架构 / 自监督 / LLM 微调 | 只提供训练与迁移，不提供新架构与 LoRA | PyTorch 自研 |
| 整群随机 / 交叉设计 | 无设计效应与专用模型 | GEE 近似 + 手算样本量 |
| 无金标准诊断（潜类别） | 未实现贝叶斯 LCA | R `randomLCA` |
| 进阶 Meta（剂量-反应/HSROC/单臂率） | 只做二分类/连续效应量 | R `dosresmeta`/`mada` |
| 时间序列预测（ARIMA/Prophet） | 只有 ITS 因果解释 | statsmodels/Prophet |
| 动物实验（析因/PK 参数） | 无析因表与非房室参数 | WinNonlin / R |
| 空间流行病学 / GIS | 无空间自相关与空间回归 | GeoDa / R `sf` |
| 报告规范核查（TRIPOD/STROBE/PRISMA） | 无清单核对 | 人工逐条核对 |

---

## 四、怎么用这份清单

```bash
# 1) 问一句话，看该走哪条链
python -m kunai_std ask "随访数据想预测通路失功"

# 2) 看全部论文类型与复现路径
python -m kunai_std ask --matrix

# 3) 重新生成本文档配套的 PAPER_TYPES.md
python -m kunai_std ask --doc
```

拿到一篇论文后的固定动作：

1. 先判**范式**（横断面/病例对照/队列/预测模型/…），在 `PAPER_TYPES.md` 找对应行；
2. 对着"复现路径"逐步跑，每步都有表和图落盘；
3. 遇到"缺口"列写的东西，先确认原文是否真的用了那个方法——**很多论文的方法段写得比实际做的多**；
4. 数据前提不满足（例如只有 200 例却要放 20 个变量）时，先做样本量核算，别硬跑。

> 维护方式：新增能力后改 `kunai_std/core/paper_qa.py` 的 `PAPER_TYPES`，
> 再 `python -m kunai_std ask --doc` 重新生成，文档不会与代码脱节。
