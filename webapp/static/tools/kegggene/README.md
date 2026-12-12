# KEGG 通路富集（基因版）

入口：`#/tr/tr-kegg-gene`（科研作图 → 转录组分析 → 富集分析 → KEGG 通路富集）

第一列基因 ID（ENSEMBL 优先，也可 SYMBOL），第二列可放 log2FC；输出柱状图、气泡图、和弦图、圈图 + 结果表。

---

## 1. 统计口径

| 量 | 定义 |
|---|---|
| 背景 N | 所有保留通路基因的并集（人 **8,078**，小鼠 7,456） |
| 通路 M | 该通路包含的基因数 |
| 命中 k | 输入 ∩ 通路 |
| p | 超几何右尾 `P(X ≥ k \| N, M, n)` |
| padj | Benjamini–Hochberg |
| RichFactor | `k / M`（= GeneRatio 分子 ÷ BgRatio 分子） |
| GeneRatio / BgRatio | `k/n`、`M/N` |
| nUp / nDown / meanFC | 仅在打开「包含 log2FC 列」时计算，按符号方向统计 |

背景不含 `map01100/01110/01120` 这三张总览图（Enrichr 的 KEGG 库本身也不含），否则它们会把所有通路的显著性稀释成一样。

## 2. 注释来源（为什么不用 KEGG 官方 REST）

`rest.kegg.jp` 在本机网络下不通（`http` 502、`https` 连接被中断），所以通路-基因关系取自 **Enrichr 维护的 KEGG 快照**：

| 物种 | 库 | 通路数 | 基因数 | 说明 |
|---|---|---|---|---|
| 人 | KEGG_2021_Human | 320 | 8,078 | 支持 ENSEMBL 与 SYMBOL |
| 小鼠 | KEGG_2019_Mouse | 302 | 7,456 | 只有 SYMBOL（无 Ensembl 映射） |

其余 7 个物种（大鼠、果蝇、斑马鱼、牛、猿猴、犬、鸡）**未构建**，下拉里标「未构建」，选中会提示改用 SYMBOL 或人/小鼠。

代价：Enrichr 的 GMT 只有通路名、没有 `hsa04110` 这种编号，所以表格里「通路」列就是通路名，没有独立 ID 列。

符号 ↔ Ensembl 用 HGNC 全表换算（`webapp/var/do/hgnc_complete_set.txt.gz`），覆盖 7,998 对。

重建：

```bash
python scripts/build_kegg_gene_background.py            # 人 + 小鼠
python scripts/build_kegg_gene_background.py --only hsa # 只重建人
```

产物：`webapp/var/kegg_gene/{hsa,mmu}.json`（0.70 / 0.24 MB）。

## 3. 四张图

| 图 | 用法 | 条数 |
|---|---|---|
| 柱状图 | 按 RichFactor 排序；可切换成按平均 log2FC 着色（红=通路整体上调，蓝=下调） | p 值前 `展示条数`（默认 20） |
| 气泡图 | x=RichFactor，气泡=命中数，颜色=显著性（或 log2FC） | 同上 |
| 和弦图 | 只看最显著的几条通路与它们的基因，看哪些基因被多个通路共享 | `和弦图通路数`（默认 5） |
| 圈图 | 扇区宽度 ∝ 命中数，半径 ∝ −log10(padj) | 同上 |

**和弦图读法**：左侧半圆是通路、右侧半圆是基因，细线表示归属。被多色细线连到同一基因的，就是通路间共享的基因（如 ACAA1、ACADM 同时出现在脂肪酸降解、代谢等多条通路），这类基因不能当某条通路的特异标志。

## 4. 参数

| 参数 | 作用 | 建议 |
|---|---|---|
| 包含 log2FC 列 | 关掉则忽略第二列，也不统计上调/下调 | 有差异倍数就打开 |
| 物种 | 人/小鼠可用，其余未构建 | 默认人 |
| ID 类型 | ENSEMBL / SYMBOL | 优先 ENSEMBL（平台建议一致）；小鼠只能 SYMBOL |
| 最小/最大通路大小 | 过滤过小或过大的通路 | 默认 5–1000；想快速看干净结果可设 10–300 |
| 只保留 p 小于 | 结果过滤（1 = 不过滤） | 0.05 只画显著项 |

## 5. 三个坑

1. **ID 类型选错会几乎全灭**。ENSEMBL 填成基因符号（或反之）时，映射数会掉到个位数，页面会提示「N 个 ID 没映射上」。小鼠用 ENSEMBL 会直接报错并提示改 SYMBOL。
2. **通路大小差异极大**。`Pathways in cancer` 531 个基因，命中 30 个也不显著；`Fatty acid degradation` 只有 43 个基因，命中 20 个就 p≈1e-21。报结果时优先挑**小而干净**的通路，或至少把 M 与 RichFactor 一起写。
3. **通路之间基因重叠严重**。显著项常成串出现（Fatty acid degradation / Pyruvate metabolism / Glycolysis 一起显著），这不是三个独立发现，而是一批代谢基因同时落在多条通路上。主线结论要挑代表通路，别把 20 条当 20 个机制。

## 6. 与参考平台图的差异（重要）

参考平台（CNSknowall）「KEGG」页的气泡图能看到 `aldehyde dehydrogenase (NAD+) activity`、`ethanol metabolic process` 这类条目——那是 **GO 术语**，不是 KEGG 通路；它的柱状图里 `Phagosome`、`Lysosome` 才是真 KEGG。也就是说那页的图混用了两套注释。

本页的四张图统一用 KEGG 通路名，不会再混入 GO 术语。

## 7. 引用

- KEGG：Kanehisa M, Furumichi M, Sato Y, Kawashima M, Ishiguro-Watanabe M. KEGG for taxonomy-based analysis of pathways and genomes. *Nucleic Acids Res* 2023, 51(D1): D587–D599.
- 通路-基因快照：Enrichr（Kuleshov MV, et al. *Nucleic Acids Res* 2016, 44(W1): W90–W97），库名 KEGG_2021_Human / KEGG_2019_Mouse。
- ID 换算：HGNC complete set（Seal RL, et al. *Nucleic Acids Res* 2023, 51(D1): D1003–D1010）。
