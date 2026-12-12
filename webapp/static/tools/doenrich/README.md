# DO 富集（Disease Ontology enrichment）

入口：`#/tr/tr-do`（科研作图 → 转录组分析 → 进阶分析 → DO 富集）

输入一列 **Ensembl gene ID**（`ENSG00000121410`，带版本号 `.12` 也认），输出五个图 + 一张结果表。

---

## 1. 统计口径

| 量 | 定义 |
|---|---|
| 背景 N | 至少被一个 DO 术语注释到的基因数（人 = **8,229**） |
| 术语 M | 该 DO 术语直接注释到的基因数 |
| 命中 k | 输入 ∩ 术语基因 |
| p | 超几何右尾 `P(X ≥ k \| N, M, n)`，与 `clusterProfiler::enrichDO` 同一套 |
| padj | Benjamini–Hochberg |
| RichFactor | `k / M`，即 GeneRatio 的分子 ÷ BgRatio 的分子 |
| GeneRatio / BgRatio | `k/n` 与 `M/N`，结果表里按 clusterProfiler 写法列出 |

**不做 is_a 向上传播。** DO 是 DAG，理论上子类基因应继承给父术语；但 `disease`、`cancer` 这类顶层术语一旦传播就会吞掉所有子类基因，p 值必然极小、图上全是"cancer"。所以只统计**直接注释**。这一点与 DOSE 的 DO2ALLEG 口径一致，写方法学时要写明"直接注释、未做祖先传播"。

## 2. 注释来源与重建

```
webapp/var/do/HDO.sqlite              Bioconductor HDO.db 1.0.0 里的 sqlite（8.2 MB）
        ├─ do_term     11,598 个术语（HumanDO.obo 2024-07-23）
        └─ do_gene     77,019 条 术语–Entrez 关联
webapp/var/do/hgnc_complete_set.txt.gz  HGNC 全表（17 MB → 压缩 4 MB），做 Entrez → Ensembl
webapp/var/do/hsa.json                 构建产物（1.2 MB，含术语、基因、符号映射）
```

重建：

```bash
# 1) 取 HDO.db 包（Bioconductor 主站有时很慢，可用 Dortmund 镜像）
#    https://bioconductor.statistik.tu-dortmund.de/packages/release/data/annotation/src/contrib/HDO.db_1.0.0.tar.gz
# 2) 解包，把 inst/extdata/HDO.sqlite 拷到 webapp/var/do/
# 3) HGNC：https://storage.googleapis.com/public-download-files/hgnc/tsv/tsv/hgnc_complete_set.txt
python scripts/build_do_background.py            # 默认 5–500 基因
```

构建产物：1,425 个术语（基因数 5–500），背景 8,229 个基因，未映射 Entrez 551 条（多数是已撤并的基因）。

## 3. 五个图各自看什么

| 图 | 用法 | 条数 |
|---|---|---|
| 柱状图 | 按 RichFactor 排序，看哪些疾病注释到的基因占比最高 | p 值前 `展示条数`（默认 12） |
| 气泡图 | x=RichFactor，气泡大小=命中数，颜色=−log10(padj) | 同上 |
| 和弦图 | 只看最显著的几个术语与它们的基因，看哪几个基因同时撑起多个病 | 术语数 `网络图术语数`（默认 5），基因数 `和弦图基因数`（默认 26） |
| 网络图 | 术语—基因二部图，叶子节点标基因符号 | 默认 5 个术语 |
| 圈图 | 扇区宽度 ∝ 命中数，半径 ∝ −log10(padj)，看条数×显著性 | 同上 |

**和弦图的读法**：左侧半圆是疾病（扇面宽度 ∝ 命中数），右侧半圆是基因（宽度 ∝ 关联的术语数），细线表示"这个基因在这个病的注释里"。线越密说明该基因被多个病共享，这类基因通常是泛病种通路基因（如 ACTA1/ACTB 出现在多个肌病里），不能当某病的特异标志物。

## 4. 参数

| 参数 | 作用 | 建议 |
|---|---|---|
| 最小术语大小 | 低于该基因数的术语不参与检验 | 默认 5。**调到 10–20 能压掉大量小术语伪显著** |
| 最大术语大小 | 上限，防止 `cancer` 这类超大类 | 默认 500 |
| 只保留 p 小于 | 结果过滤（1 = 不过滤） | 0.05 只画显著项 |
| 展示条数 / 网络图术语数 / 和弦图基因数 | 各图容量 | 按图调整 |

## 5. 必须知道的三个坑

1. **必须 Ensembl ID**。基因符号（TP53）和 UniProt（P04637）都映射不上，页面会显示"未映射"条数。本批 200 个 ID 里有 61 个不在 DO 注释里（多为 lncRNA、新命名基因、lncRNA-蛋白编码重命名），属正常。
2. **DO 术语粒度极细**。`focal segmental glomerulosclerosis 1` 背景只有 5 个基因，命中 4 个就得到 p≈4e-7、RichFactor 0.8。这类结果不能单独当结论，**看结果时把 size 一起读**，或把最小术语大小提到 10–20。
3. **小术语多 = 多重检验负担重**。506 个命中术语做 BH 后仍有 52 个 padj<0.05，但其中相当一部分是"小集合效应"，写文章时优先报 size>30 且 RichFactor 高的。

## 6. 与参考平台图的差异（重要）

参考平台（CNSknowall）的「DO 富集」截图里，柱状图显示的是 **Phagosome / Ribosome / Lysosome / Tuberculosis / Viral myocarditis**，气泡图显示的是 **fatty acid beta-oxidation / regulation of actin receptor signaling pathway**——前者是 KEGG 通路名，后者是 GO 术语名，**都不是 DO 的疾病术语**。也就是说那几张图是拿 KEGG/GO 的结果顶替的。

本页输出的是真正的 DO 术语（ischemia、atherosclerosis、end stage renal disease…）。如果要求与平台图"像素级一致"，只能改用 KEGG/GO 富集重画——但那已经不是 DO 分析了，不建议。

## 7. 引用

- 疾病本体：Schriml LM, Munro JB, Schor M, et al. The Human Disease Ontology 2022 update. *Nucleic Acids Res* 2022, 50(D1): D1255–D1261.
- 统计口径（enrichDO）：Yu G, Wang LG, Yan GR, He QY. DOSE: an R/Bioconductor package for disease ontology semantic and enrichment analysis. *Bioinformatics* 2015, 31(4): 608–609.
- 注释包：Bioconductor `HDO.db` 1.0.0；基因 ID 换算：HGNC complete set。
