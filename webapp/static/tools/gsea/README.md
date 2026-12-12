# GSEA（基因集富集分析）

入口：`#/tr/tr-gsea`（科研作图 → 转录组分析 → 基因集评分 → GSEA）

表达矩阵 + 两组 → 全基因组排序 → 基因集 ES/NES → 汇总曲线 + 单集三面板图 + 结果表。

---

## 1. 算什么

1. **排序**：对每个基因算两组差异指标（默认 `sig2noise` =（均值差）/（标准差之和）），按指标降序排成全基因组排序表。
2. **ES**：每个基因集沿排序表走 running sum——命中加分（权重 = |指标|/命中权重和）、未命中减分（1/(n−k)），取最大偏离为 ES。
3. **NES**：用「同规模随机基因集」的经验零分布标准化：`NES = ES / mean(|ES_null|)`。
4. **p**：零分布的正态近似（`1 − Φ((|ES| − mean|ES_null|)/sd_null)`），q 为 BH。
5. **leading edge**：正 ES 取峰值左侧、负 ES 取峰值右侧的命中基因；`tags` = 核心基因/基因集大小，`list` = 核心基因/全基因数，`signal` = 两者合成的富集信号强度。

## 2. 关于 p 值的取舍（重要）

标准 GSEA（GSEA 官方 / fgsea）用**样本标签置换**算 p。本数据 3 vs 3 只有 C(6,3)=20 种排列，远不够，所以改用**基因集置换**（每个规模档 300 次随机集合），再用正态近似给 p。

- 代价：基因集内基因彼此相关时（真实通路都这样），随机集合的零分布偏窄，**p 会偏小**。
- 因此：**结论以 |NES| 和排序位置为主，p 作为参考**；不要拿这里的 p 当 fgsea 的 p 写进文章。
- 想拿精确 p：把排序指标导出（结果表里有 ES/NES，排序表在页面内），用 R 的 `fgsea::fgsea()` 跑。

## 3. 输入

| 数据 | 要求 |
|---|---|
| 数据一 | 基因 × 样本矩阵。第一列**基因 ID**（Ensembl 或符号，要和参数里的「ID 类型」一致），其余列样本 |
| 数据二 | 两列：样本名 + 分组。**恰好两组**、每组 ≥2（建议 ≥3）。先出现的组当实验组 |

- 建议全转录组（≥5,000 基因）。本工具在可排序基因 <50 时直接报错，<500 时结果不可靠。
- Ensembl 输入会先用 HGNC 换成符号（仅人），未映射的基因会在状态栏显示条数。

## 4. 参数

| 参数 | 说明 |
|---|---|
| 数据库 | GO / KEGG / Reactome / DO / MSigDB / 自定义 gmt |
| 物种 | 人 / 小鼠 / 大鼠 / 果蝇 / 斑马鱼 / 牛 / 犬 / 鸡 |
| ID 类型 | ENSEMBL（仅人）/ SYMBOL |
| 基因排序方式 | `sig2noise`（默认）、`t-test`、`fc`、`log2fc`。后两个是比值类：两组均值有负值时自动退化为差值 |
| 基因集范围 | 默认 10–1000，按命中基因数过滤 |
| 输出 ES 图数量 | 默认 20（单集图下拉从这里取） |
| 汇总图画几条曲线 | 默认 8，多了看不清 |

## 5. 基因集库

| 库 | 覆盖 | 条数 |
|---|---|---|
| GO（BP） | 8 个物种 | 每物种约 1,100–2,000 条（10–500 基因） |
| KEGG | 人 / 小鼠 | 312 / 294 |
| Reactome | 人 | 1,451（Enrichr Reactome_2022） |
| DO | 人 | 800（疾病本体，术语名带 DOID） |
| MSigDB Hallmark | 人 | 50 |
| 自定义 gmt | 任意 | 上传即用 |

猿猴未提供：GO 官方没有公开 GAF。重建：`python scripts/build_gsea_sets.py`（产物在 `static/tools/gsea/sets_{org}.json`，人 3 MB、其他 0.3–1.2 MB）。

## 6. 三个坑

1. **小基因集容易"看起来最强"**。几十个基因的集合零分布窄，NES 天然偏大。本页按 p 排序而不是按 |NES| 排，就是为了压住这个偏差；看结果时也要同时看 size。
2. **p 不是 fgsea 的 p**（见上）。同一批数据用 fgsea 可能给出更小的 p，也可能不显著，取决于基因集内的相关性。
3. **排序指标要选对**。`fc`/`log2fc` 在两组均值有负值（例如已取 log 的比值数据）时无法算比值，会自动退化为差值——这时结果和 `sig2noise` 接近，不要以为是 bug。

## 7. 示例数据

`demo_expr.csv`（998 个 Ensembl 基因 × 6 样本，A1–A3 vs B1–B3，取自你上传的 `GSEA.xlsx`）+ `demo_group.csv`。

实测：867 个基因可排序（131 个不在注释里）、173/2000 个基因集参与、按 p 排序 top1 为 `cellular response to tumor necrosis factor`（NES −2.07、p 0.15、q 0.66、size 11）。**这批数据没有任何基因集达到 |NES|>1 且 p<0.05**——998 个基因的子集做 GSEA 本来就证据不足，不是算错。想要有结果请用全转录组（≥1 万基因）。

## 8. 引用

- Subramanian A, Tamayo P, Mootha VK, et al. Gene set enrichment analysis: a knowledge-based approach for interpreting genome-wide expression profiles. *PNAS* 2005, 102(43): 15545–15550.
- Korotkevich G, Sukhov V, Budin N, et al. Fast gene set enrichment analysis. *bioRxiv* 2021（fgsea）.
- 基因集：GO Consortium（*Nucleic Acids Res* 2023, 51: D523）；KEGG（同刊 D587）；Reactome（*Nucleic Acids Res* 2023, 51: D549）；DO（同刊 D1255）；MSigDB Hallmark（Liberzon A, et al. *Cell Syst* 2015, 1: 417）。
