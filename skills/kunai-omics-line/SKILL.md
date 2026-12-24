---
name: kunai-omics-line
description: 组学能力线（10 个命令）的选型与避坑：差异表达、WGCNA 共表达模块、预后签名、通路打分、ORA 富集、预排序 GSEA、bulk 反卷积。触发词：组学、转录组、表达矩阵、差异表达、差异基因、DEG、火山图、logFC、FDR、BH校正、WGCNA、共表达模块、软阈值、模块特征基因、kME、预后签名、风险评分、C-index、免疫浸润、ssGSEA、通路打分、富集分析、ORA、GO、KEGG、Reactome、Hallmark、GSEA、NES、基因集、背景基因、universe、批次校正、协变量校正、反卷积、细胞比例。
category: kunai-line
line: omics
version: 1.0.0
disable-model-invocation: false
---

# kunai-omics-line — 组学能力线

这条线从表达矩阵走到机制段：差异表达 → 共表达模块 → 签名 → 通路打分 → 富集/GSEA → 细胞比例。
完整子命令与参数：`kunai-std omics --help`。不要手抄命令清单，registry（`kunai_std/core/registry.py`）是唯一真相。

命令行 `omics` 只挂了 `deg` / `wgcna` / `signature` / `enrich` / `gsea` 五个动作；
`deg_report` / `wgcna_report` / `ssgsea` / `enrichment` / `g6_deconv` 是 registry 能力，走 Python API 或图库入口。

## 命令怎么敲（registry ≠ CLI）

`registry`（`kunai_std/core/registry.py`）登记的是**能力清单**，是唯一真相；
但 **CLI 只暴露其中一部分子命令**，个别能力的 CLI 名字还与 registry 不同。
照 registry 名直接敲 `kunai-std omics <名字>` **可能报未知命令**。

正确的做法：

1. **先看 CLI 实际有什么**：`kunai-std omics --help`（这是命令名的唯一权威）
2. **CLI 里没有的能力走 Python API**：
   ```python
   import kunai_std as ks
   ks.omics.<函数名>(...)      # 函数名见 registry 的 entry 字段
   ```
3. **不确定就走智能体**：让 `kunai-std agent plan "<你的问题>"` 给出建议工具。

本技能正文里用到的命令名取自 registry，**敲之前先在 `--help` 里确认一次**。

## 选型决策树

| 目的 / 数据形态 | 用什么 | 备注 |
|---|---|---|
| 两组比较，只回表 | `deg`（`method` t/wilcoxon） | 输入必须已对数化 |
| 两组比较，要火山图 | `deg_report` | = `deg` + `volcano` |
| 要校正批次/年龄/性别 | `ks.omics.de_adjusted` / `ks.omics.explore_report`（Python API，未注册为命令） | logFC 是校正后的 |
| 找共表达模块 | `wgcna`（回 dict）/ `wgcna_report`（模块树 + 概览图） | `power` 默认 6，`min_module` 默认 20 |
| 预后签名 | `signature`（单因素筛 → 多因素 Cox → C-index） | `top_k` 默认 10，`screen_p` 默认 0.05 |
| 通路 / 免疫浸润打分（通路 × 样本矩阵） | `ssgsea` | 简化版秩富集 |
| 差异基因列表 → 通路 | `enrich`（ORA） | 必须传背景基因 |
| 全基因排序 → 通路 | `gsea`（预排序 GSEA） | 至少 100 个排序基因 |
| 要条形/气泡/富集曲线图 | `enrichment`（`method=ora/gsea`） | 一步出表 + 图 |
| bulk 表达 → 细胞比例 | `g6_deconv`（NNLS / 泊松 IRLS / softmax） | 缺口 G6；默认 `demo=True` 跑演示数据，真实运行要给 bulk 与签名矩阵两个 CSV（首列基因名） |

## 红线（违反会直接导致返修或结论错误）

1. **表达矩阵方向是 行=基因、列=样本。** CSV 读进来是 RangeIndex、首列 gene 还是普通列时，`deg`/`wgcna_lite`
   会自动还原（先找 `gene` 列，否则把首个文本列设为索引）—— **但要自己确认还原对了**：
   首列若不是基因名（比如样本 ID），会把样本当基因算。`group` 长度必须等于样本列数，`time`/`event` 同理。
2. **`deg` 吃的是已对数化的表达（log2 CPM/TPM 或芯片归一化值）。** 直接喂原始 counts 会得到几十上百的 logFC ——
   那是"平均 counts 之差"不是倍数，写进论文会被一眼看穿。counts 先走 `ks.omics.logcpm`
   （已是对数尺度时会自动判断并原样返回）。
3. **ORA 必须传 background universe（全部检出基因）。** 不传会退化成通路基因并集、p 偏小，函数会警告。
   CLI 上 `--universe`（CSV/每行一个基因的 txt）或 `--expr`（用表达矩阵的基因名当背景）都能给。
   基因符号须与基因集一致（HGNC symbol），内部统一转大写比对；一个通路都没命中时要先查基因名对不对。
4. **GSEA 至少 100 个排序基因**（少于 100 直接报错），否则置换零分布不稳。`n_perm` 默认 1000，小于 500 会提示 p 值精度有限。
5. **内置基因集库的版本要写进论文**：kegg = KEGG 2021 Human（320 条）、go_bp/go_mf/go_cc = GO 2023（5407/1147/474）、
   reactome = Reactome 2022（1818）、hallmark = MSigDB Hallmark 2020（50）。换 MSigDB 全库给 `.gmt` 路径。
   组合写法 `kegg+go_bp` **同名通路不会去重合并**，合并后要自己看有没有重复 term。
6. **ORA 与 GSEA 的输入完全不同**：ORA 要差异基因列表（`genes`），GSEA 要全基因排序（`ranks`，logFC 即可）。
   `enrichment(method=...)` 只吃对应的那一个参数，给错直接报错。CLI 的 `gsea` 可用 `--deg`（须含 logFC 列）或 `--ranks`（两列 CSV）。
7. **差异表达支持协变量校正（批次/年龄/性别）**：`de_adjusted` 的 logFC 是"校正后组间 log2 差异"，SE 来自同一模型残差方差。
   不校正时与 `deg` 的 t 检验完全一致（实测最大差 1.6e-14）—— 要校正就别用 `deg`。
8. **WGCNA 没有自动选幂**（无 pickSoftThreshold）：`power` 默认 6。幂太小会把不同模块并成一个大模块
   （合成三模块数据实测：`power=2` 只切出 2 个模块，`power≥4` 恢复 3 个）。跑完要看模块数与 kME，方法学段写明用的幂。
9. **`signature` 在同一份数据上筛基因又建模型，C-index 是乐观的**，必须外部验证或用 stats 线的 `internal_val` 做 Bootstrap 校正。
10. **`ssgsea` 是简化实现**（集合内基因秩和 / 集合大小），不是 GSVA 官方口径，跨论文比较要写明。

## 不在本线范围内（替代路径）

- **单细胞**（聚类、轨迹、细胞通讯）：本库没有单细胞线，走 Scanpy / Seurat 外部流程，或聚合成 pseudo-bulk 再回本线。
- **ceRNA 全链**：`ks.omics.cerna()` 只是 lncRNA–miRNA / miRNA–mRNA 的相关方向检验（应为负相关），**未注册为命令**，不建网络；
  网络构建（数据库预测 + 网络图）走外部工具。
- **DESeq2 / edgeR 的负二项模型、limma 经验贝叶斯**：本线 `deg` 只有 t / 秩和 + BH，复杂设计走 R。
- **多组学融合建模** → `ml fusion`；**生存模型完整评价**（时间依赖 AUC、校准、DCA）→ stats 线 `surveval`。

## 数值验证记录（`tests/`）

- 差异基因召回 ≥12/15；签名 C-index > 0.6。
- ORA 用可手算的例子（M=10, K=5, n=4, k=3 → P = 55/210 = 0.261905），实测一致。
- GSEA 把通路搬到排序顶端后 NES=5.12（p<0.002），随机通路 p=0.59。
- `de_adjusted` 不校正协变量时与 `deg` 的 t 检验最大差 1.6e-14。

## 依赖说明

零重依赖：只用 numpy / pandas / scipy / matplotlib，**不依赖 statsmodels / lifelines / sklearn**，
也不依赖 gseapy / fgsea —— 加权 KS + 基因集置换是自己实现的。基因集随包内置（约 1 MB gzip），**离线可用**。

## 产出

每次运行落 `runs/<run_id>/`：`tables/*.csv`（utf-8-sig，Excel 直接开不乱码）、`figures/*.png`（300 dpi）、
`metrics.json`（机读，含 `n_up`/`n_down`/`n_significant`/`top_term` 等）、`summary.md`。
`enrichment` 出富集表 + 条形/气泡/GSEA 曲线图；`explore_report` 出七板块 `report.html`（每张图附四段解读）。
**重跑不覆盖旧结果**，run_id 带时间戳。
