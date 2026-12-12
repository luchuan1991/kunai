# GSVA（基因集变异分析）

入口：`#/tr/tr-gsva`（科研作图 → 转录组分析 → 基因集评分 → GSVA）

表达矩阵 + 两组分组 → 每个样本对每条基因集打分 → 组间 t 检验 → 双色条形图（UP/DOWN）+ 结果表。

---

## 1. 算什么

1. **逐样本评分**：对每个样本，把基因按表达量降序排名，命中基因按名次 α 次幂（默认 0.75）加权，累积成 running sum 后求总和 → 该样本在该基因集的富集分数（ES）。得到「基因集 × 样本」矩阵。
2. **组间比较**：对每条基因集，实验组 vs 对照组做 **Welch t 检验**（不假设方差齐）。
3. **排序取前 N**：按 |t| 降序，默认画 20 条。t > 0 记为 **UP**（实验组更高），t < 0 为 **DOWN**。

条的宽度 = t 值，绝对值越大表示该基因集在两组间差异越明显。

> 与 R 的差别：`limma::gsva` 默认 `method="gsva"`（kernel 密度法），本页用 `method="ssgsea"` 的秩和法。
> 方向与排序高度一致，但数值不能逐位对应。方法段请写「GSVA（ssGSEA 评分法）」，并声明未用默认 kernel 法。

## 2. 输入

| 数据 | 要求 |
|---|---|
| 数据一 | 基因 × 样本矩阵。第一列基因**符号**（大小写不敏感，如 `Itm2a`/`ITM2A` 都能匹配），不能有重复基因；数值可为原始表达量或已取对数（只用到样本内排序，取对数不改变名次） |
| 数据二 | 两列：样本名 + 分组名。**恰好两组**、每组 ≥2 个样本（建议 ≥3）。组别方向按行序：先出现的组是实验组 |

样本名要和矩阵列名一致，不一致的会在提示里列出（不静默丢弃）。

## 3. 基因集库

| 库 | 覆盖 | 条数 |
|---|---|---|
| GO（生物过程） | 人 / 小鼠 / 大鼠 / 果蝇 / 斑马鱼 / 牛 / 犬 / 鸡 | 每物种 300 条（20–300 基因的 BP 术语） |
| KEGG 通路 | 人 / 小鼠 | 306 / 288 条 |
| MSigDB Hallmark | 人 | 50 条 |
| 自定义 gmt | 任意 | 上传即用 |

- 每个物种做成独立小 JSON（`static/tools/gsva/sets_{org}.json`，160–640 KB），前端按需 fetch，不打包成一个大文件。
- 猿猴未提供：GO 官方没有公开 GAF。
- MSigDB 官方需登录下载，这里取的是公开的 hallmark 子集（不是全部 MSigDB 集合）。
- 重建：`python scripts/build_gsva_sets.py`（依赖 `webapp/var/go_gene/` 与 `webapp/var/kegg_gene/`）。

## 4. 参数

| 参数 | 作用 | 建议 |
|---|---|---|
| 数据库 | GO / KEGG / MSigDB / 自定义 | 默认 GO |
| 物种 | 8 个 | 影响取哪份基因集库 |
| 绘图条目数 | 图上画多少条（按 \|t\| 排序） | 20 / 25 / 30 常用 |
| 最小命中基因数 | 基因集至少命中几个输入基因才参与打分 | 默认 2。**只命中 1 个时 ES 就是那一个基因的名次，t 没有意义** |
| 秩权重 α | 0 = 等权（Barbie 原版），0.75 = GSVA 实现 | 默认 0.75 |

## 5. 三个坑

1. **样本少时排序不稳**。n=3 vs 3 时 t 值方差极大，|t| 排前几名的换一批样本常常就换人。t 值不是通路活性绝对值，只是"这两组在这条基因集上的评分差多少"。
2. **基因少时命中太少**。用几十个基因的 panel 跑 GSVA，绝大多数基因集凑不够 2 个命中，剩下的也都由 1–2 个基因驱动，t 值不可信。页面会在状态行直接标「命中基因很少，结果仅供看方向」。全转录组（≥1 万基因）才是它的正常用法。
3. **别把 UP/DOWN 读成"通路开启/关闭"**。t > 0 只表示实验组这批基因的整体排名更靠前；通路是否真的活化要看蛋白/代谢层面的证据。

## 6. 示例数据

| 按钮 | 内容 | 说明 |
|---|---|---|
| 示例数据 | `demo_expr.csv` + `demo_group.csv` | 与你上传的 `GSVA.xlsx` 同源：25 基因 × 6 样本（A1–A3 vs B1–B3）。结果只有十几条、p 都不显著——这是数据规模决定的，不是算错 |
| 模拟全转录组 | `demo_expr_sim.csv` + `demo_group_sim.csv` | 2,670 基因 × 12 样本（Case 6 / Ctrl 6）的**模拟矩阵**：对 8 条 GO 术语人为加了组间效应（4 条上调、4 条下调）。用来演示完整出图效果，**不能当真实结论引用** |

模拟矩阵的生成方式：从 300 条 GO 里挑 8 条互不重叠的术语，其基因在实验组/对照组加 +1.1 的 log 尺度偏移，加正态噪声；跑完这 8 条应当排在最前面（实测：proton transmembrane transport t=25.2、lipid metabolic process t=−23.0 …），可用来验证流程是否正常。

## 7. 引用

- Hänzelmann S, Castelo R, Guinney J. GSVA: gene set variation analysis for microarray and RNA-seq data. *BMC Bioinformatics* 2013, 14: 7.
- Barbie DA, Tamayo P, Boehm JS, et al. Systematic RNA interference reveals a key role for TBK1 in KRAS-driven lung adenocarcinoma. *Nature* 2009, 462: 108–112（ssGSEA 原始方法）。
- 基因集：GO Consortium（*Nucleic Acids Res* 2023, 51: D523）；KEGG（*Nucleic Acids Res* 2023, 51: D587）；MSigDB Hallmark（Liberzon A, et al. *Cell Syst* 2015, 1: 417–425）。
