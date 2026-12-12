# GO 富集（基因版）

入口：`#/tr/tr-go`（科研作图 → 转录组分析 → 富集分析 → GO 富集）

第一列基因 ID（ENSEMBL 优先，也可 SYMBOL），第二列可放 log2FC；输出柱状图、气泡图、圈图、和弦图 + 结果表。

---

## 1. 统计口径

| 量 | 定义 |
|---|---|
| 背景 N | **所测分类**（BP / CC / MF / 全部）内保留术语的基因并集（人 BP 31,521 / CC 32,343 / MF 26,989 / 全部 38,819） |
| 术语 M | 该 GO 术语注释到的基因数 |
| 命中 k | 输入 ∩ 术语 |
| p | 超几何右尾 `P(X ≥ k \| N, M, n)` |
| padj | Benjamini–Hochberg |
| RichFactor | `k / M`（= GeneRatio 分子 ÷ BgRatio 分子） |
| GeneRatio / BgRatio | `k/n`、`M/N` |
| nUp / nDown / meanFC | 仅在「包含 log2FC 列」打开时计算 |

**背景按分类重算**是有意的：只看 BP 时，如果把 MF/CC 独有的基因也算进 N，N 会虚高、p 值偏保守。clusterProfiler 的 `enrichGO(ont="BP")` 也是各自算背景。

## 2. 注释来源与覆盖

| 物种 | 注释文件 | 术语数 | 基因数 | ENSEMBL |
|---|---|---|---|---|
| 人 | goa_human.gaf.gz | 13,313 | 38,819 | ✅ |
| 小鼠 | mgi.gaf.gz | 14,355 | 28,556 | ❌ 仅 SYMBOL |
| 大鼠 | rgd.gaf.gz | 14,191 | 24,492 | ❌ |
| 果蝇 | fb.gaf.gz | 6,244 | 13,860 | ❌ |
| 斑马鱼 | zfin.gaf.gz | 7,513 | 21,698 | ❌ |
| 牛 | goa_cow.gaf.gz | 9,311 | 20,555 | ❌ |
| 犬 | goa_dog.gaf.gz | 8,834 | 19,766 | ❌ |
| 鸡 | goa_chicken.gaf.gz | 9,595 | 16,407 | ❌ |
| 猿猴 | — | — | — | 官方无公开 GAF（`goa_macaque.gaf.gz` 返回 403），**不提供** |

- 来源：`https://current.geneontology.org/annotations/` + `go-basic.obo`（术语名与 namespace）。
- 基因标识取 GAF 第 3 列的 symbol（跨物种通用）；含 `NOT` 限定的注释已剔除。
- 人类附带符号 ↔ Ensembl 映射（HGNC 全表，19,427 对），所以人支持 ENSEMBL 输入。

重建：

```bash
python scripts/build_go_gene_background.py                 # 8 个物种全建
python scripts/build_go_gene_background.py --only hsa,mmu  # 指定物种
```

产物：`webapp/var/go_gene/{hsa,mmu,rno,dme,dre,bta,cfa,gga}.json`（共 22 MB）。

> 注意：GO 的下载站对 Python 默认 user-agent 返回 403，脚本里先用 `curl` 拉取再回落到 urllib；若仍失败，请手动 `curl -L -o webapp/var/go/xxx.gaf.gz https://current.geneontology.org/annotations/xxx.gaf.gz`。

## 3. 四张图

| 图 | 用法 | 条数 |
|---|---|---|
| 柱状图 | 按 RichFactor 排序，默认按 **BP/CC/MF 三色**上色（也可切换成按 padj 或按平均 log2FC） | p 值前 `展示条数`（默认 20） |
| 气泡图 | x=RichFactor，气泡=命中数，颜色=分类/显著性/log2FC | 同上 |
| 圈图 | 扇区宽度 ∝ 命中数，半径 ∝ −log10(padj) | 同上 |
| 和弦图 | 最显著的 5 个术语与它们的基因，看基因被哪些术语共享 | `和弦图术语数`（默认 5） |

**和弦图读法**：左侧是 GO 术语、右侧是基因。一个基因被多条细线连到不同术语，说明它同时参与多个过程（如 ADCY1-9 同时落在 renal water homeostasis、cAMP biosynthetic process、adenylate cyclase-activating GPCR signaling 里）。这类多面手基因不能当某条通路的特异标志。

## 4. 参数

| 参数 | 作用 | 建议 |
|---|---|---|
| 包含 log2FC 列 | 关掉则忽略第二列，不统计上调/下调 | 有差异倍数就打开 |
| 物种 | 8 个已内置，猿猴不提供 | 默认人 |
| ID 类型 | ENSEMBL / SYMBOL | 优先 ENSEMBL（仅人支持），其他物种只能 SYMBOL |
| GO 分类 | 全部 / BP / CC / MF | **建议固定看 BP**，见下 |
| 最小/最大术语大小 | 过滤过小或过大的术语 | 默认 5–500 |
| 只保留 p 小于 | 结果过滤（1 = 不过滤） | 0.05 只画显著项 |

## 5. 三个坑

1. **BP/CC/MF 混着排序会被 CC 的小术语占满**。默认「全部」时，前几条常是 `very-low-density lipoprotein particle`（16 个基因命中 11 个）、`chylomicron`（10 个命中 9 个）——RichFactor 0.7+ 很正常，因为它们本来就小。要讲生物学过程，请把分类切到 **BP**；要画在一张图里就分面，别用同一套阈值硬比。
2. **GO 是 DAG，显著项常成串**。`renal water homeostasis`、`cAMP biosynthetic process`、`adenylate cyclase-activating GPCR signaling` 一起显著，是一批 ADCY 基因同时落在多条相关术语上，不是三个独立发现。挑代表术语讲机制。
3. **ID 类型选错会几乎全灭**。ENSEMBL 填符号（或反之）时映射数掉到个位数；非人物种选 ENSEMBL 会直接报错让你改 SYMBOL。

## 6. 与「蛋白组 → GO 富集」的区别

| | 本页（转录组） | 蛋白组 → GO 富集 |
|---|---|---|
| 输入 | 基因 ID（ENSEMBL/SYMBOL） | 蛋白 ID（UniProt accession） |
| 物种 | 8 个 | 按快照构建 |
| 图形 | 柱/气泡/圈/和弦 | 柱/气泡/网络/圈 |
| 用途 | 差异基因的功能解释 | 差异蛋白的功能解释 |

两者注释独立构建，结果不应混在一张图里比较。

## 7. 引用

- Gene Ontology Consortium. The Gene Ontology knowledgebase in 2023. *Nucleic Acids Res* 2023, 51(D1): D523–D531.
- Ashburner M, Ball CA, Blake JA, et al. Gene Ontology: tool for the unification of biology. *Nat Genet* 2000, 25(1): 25–29.
- ID 换算：HGNC complete set（Seal RL, et al. *Nucleic Acids Res* 2023, 51(D1): D1003–D1010）。
