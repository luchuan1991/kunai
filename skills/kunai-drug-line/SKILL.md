---
name: kunai-drug-line
description: 药物能力线的选型与避坑：SMILES 子结构哈希指纹与 Tanimoto 相似性、网络药理靶点-疾病超几何富集、十八反十九畏配伍核查、QSAR 建模、分子图冷启动。触发词：药物、药物信息学、SMILES、分子指纹、Tanimoto、相似性、骨架跃迁、QSAR、网络药理、靶点富集、超几何、配伍禁忌、十八反、十九畏、处方审核、中药复方、活性成分、分子图、虚拟筛选、候选排序。
category: kunai-line
line: drug
version: 1.0.0
disable-model-invocation: false
---

# kunai-drug-line — 药物能力线

这条线有 5 个命令：registry 里是 `fingerprint` `network` `compat` `qsar` 加上缺口 `g7_molgraph`。
完整子命令与参数：`kunai-std drug --help`；缺口走 `kunai-std gap g7`。不要手抄命令清单，registry 是唯一真相。

**命令名有两套口径，别敲错**：registry 里指纹那条叫 `fingerprint`（指向 `kunai_std.drug:fingerprint`），
而命令行子命令是 `drug similarity --smiles ...`（走 `drug_report("similarity")`）。按 CLI 的敲。

## 命令怎么敲（registry ≠ CLI）

`registry`（`kunai_std/core/registry.py`）登记的是**能力清单**，是唯一真相；
但 **CLI 只暴露其中一部分子命令**，个别能力的 CLI 名字还与 registry 不同。
照 registry 名直接敲 `kunai-std drug <名字>` **可能报未知命令**。

正确的做法：

1. **先看 CLI 实际有什么**：`kunai-std drug --help`（这是命令名的唯一权威）
2. **CLI 里没有的能力走 Python API**：
   ```python
   import kunai_std as ks
   ks.drug.<函数名>(...)      # 函数名见 registry 的 entry 字段
   ```
3. **不确定就走智能体**：让 `kunai-std agent plan "<你的问题>"` 给出建议工具。

本技能正文里用到的命令名取自 registry，**敲之前先在 `--help` 里确认一次**。

## 选型决策树

| 场景 | 命令 | 备注 |
|---|---|---|
| 多个分子比相似性 | `similarity --smiles "CCO,CC(=O)Oc1ccccc1C(=O)O"` | 出 Tanimoto 矩阵 |
| 靶点-疾病超几何富集 | `network --targets TNF,IL6,AKT1 --genes TNF,IL6,VEGFA,TP53` | 逗号分隔的基因符号 |
| 十八反 / 十九畏配伍核查 | `compat --herbs 甘草,甘遂,人参` | 规则库精确匹配 |
| SMILES + 活性建模 | `qsar --data d.csv --smiles-col smiles --outcome y --model logit_np` | 复用 ml 线 |
| 分子图冷启动（缺口 G7） | `gap g7 --data molecules.csv --epochs 60` | 需 torch |

## 每条命令实际做了什么

- **指纹**（1024 位 0/1）：token = 原子、环闭合数字、键型、14 类子结构正则命中、长度分箱、分支数，
  每个 token 用 md5 前 8 位十六进制模 1024 落位。相同 SMILES 恒得相同向量（可复现）。`n_bits` 默认 1024，CLI 不暴露。
- **相似性**：Tanimoto = Jaccard。报告里的经验线是 ≥0.85 视为同类骨架，可作骨架跃迁候选 —— 这是经验阈值，不是统计学结论。
- **网络药理**：超几何 `sf(k−1, N_universe, M, N)`，输出重叠数、期望重叠、富集倍数、P、Jaccard（共同靶点最多列 50 个）。
  **不给 universe 时 universe = 药物靶点 ∪ 疾病基因**，分母极小，P 值会偏乐观。
- **配伍核查**：十八反 15 对、十九畏 9 对，硬编码在 `kunai_std/drug/__init__.py`，按药名**精确字符串**匹配。
- **QSAR**：指纹 → 特征表 → `ml.train.train_classifier`，默认 `logit_np`（零依赖）；`metrics["note"]` 会标注指纹非 ECFP。
- **G7 分子图**：极简 SMILES 解析（只认 C N O S c n）+ D-MPNN-lite；骨架切分（骨架 = 去重排序的原子字符集合）；
  温度缩放校准；报 AUROC / AUPRC / ECE / Brier 与 Top-50 富集倍数，基线是"原子计数 + 3-gram 哈希 + 逻辑回归"。

## 红线（违反会让结论失效）

1. **指纹是 SMILES 子结构哈希，不是 ECFP4 / MACCS**，也不等价于 RDKit 的 atom-pair。要严格 ECFP4 请另装 rdkit；
   同一篇论文不能混用两种指纹实现，跨研究比较前必须统一。
2. **没有分子生成能力。** 整条线只有"给定 SMILES → 指纹 / 相似性 / 预测"，不产出新分子，也不做分子对接与分子动力学。
3. **配伍核查是规则库匹配，不能替代药师审核。** 不认剂量、炮制、别名（表里是"乌头"，"附子"匹配不上）；
   命中时结果里会 warn"需药师复核并按院内规定处理，不可自动放行"。
4. **网络药理的靶点与疾病基因由你提供，库内不内置 TCMSP 等数据库。** 方法学必须写明来源库、版本与检索日期；
   否则"某中药治某病"的富集无法复现。
5. **与公开平台比对前先统一 universe。** 默认分母是靶点 ∪ 疾病基因，不是全基因组。
6. **`gap g7` 不给 `--data` 就跑合成数据**（活性由"含 n 且环数 ≥2"的规则决定），`--demo` 数字不能写进论文；
   骨架切分不能换成随机切分，否则同骨架泄漏到测试集、AUROC 虚高。

## 数值验证记录（README §5.8 / `tests/test_lines.py`）

- 同一 SMILES 两次指纹逐位相同；自身 Tanimoto = 1；与 `CCO` 的 Tanimoto < 1。
- `["甘草","甘遂","人参"]` 命中十八反（`n_violations ≥ 1`，`safe=False`）；`["当归","黄芪"]` 为 `safe=True`。
- 靶点 TNF/IL6/AKT1/VEGFA 对疾病基因 TNF/IL6/VEGFA/TP53 → 重叠 3 个。

## 依赖

| 命令 | 需要 |
|---|---|
| `similarity` `network` `compat` | numpy / pandas / scipy |
| `qsar` | 默认 `logit_np` 零依赖；换 sklearn 模型按 ml 线装 |
| `gap g7` | torch |

README §5.8 记：整条线只用 numpy/scipy/matplotlib，零重依赖（不含需要 torch 的 G7）。

## 什么时候不该用这条线

- 要分子对接、分子动力学、3D 构象 → 外部软件（AutoDock / Vina / GROMACS），本库未封装。
- 要严格 ECFP4 / MACCS 或 SMARTS 子结构匹配 → 装 rdkit。
- 要药物警戒信号检测（ROR / PRR / BCPNN） → 本库无不成比例分析模块，可用 `stats.rates` 手算。
- **肾内科 / 血透场景**：`compat` 可用于透析患者中药处方的配伍规则初筛（只做规则命中，不做剂量与相互作用判断）；
  `network` 需要你自己准备靶点与疾病基因集，富集结果只是统计关联，不能当疗效证据。

## 产出

每次运行落 `runs/<run_id>/`：`tables/`（Tanimoto 矩阵、富集统计与共同靶点、配伍违规表）、`figures/`（G7 校准曲线与训练损失）、
`metrics.json`（含 `max_similarity`、`fold_enrichment`、`p_hypergeom`、`n_violations`）、`summary.md`。
