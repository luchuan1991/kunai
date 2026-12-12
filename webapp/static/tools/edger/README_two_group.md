# 两组 edgeR / DESeq2 差异分析 · 结果表

计数矩阵 + 分组两张表，直接出一张 `log2FC / baseMean / z / P / adj.P / 显著` 的结果表，
可导出 Excel 或 CSV。算法与「edgeR / DESeq2 差异分析」共用同一套实现。

## 打开方式

```
http://127.0.0.1:8000/#/tr/tr-de2
```

入口：「科研作图 → 转录组分析 → 两组 edgeR / DESeq2」。

## 与「edgeR / DESeq2 差异分析」的区别

| | 本工具（两组） | 多比较组那张 |
|---|---|---|
| 输入表 | 2 张（count + 分组） | 3 张（多一张比较组表） |
| 组别方向 | 分组表里**先出现的组 = 实验组** | 比较组表里写死「实验 对照」 |
| 输出 | 一张结果表 | 柱状图 + 多组结果表 |
| 组数 | 恰好 2 组，超过报错 | 任意组、任意两两比较 |

想反过来算（原对照组当实验组），把分组表里两组行的顺序对调即可。

## 输入

**数据一**：基因 × 样本的整数 read count。

```
id       A1     A2     A3     B1     B2     B3
gene1    1884   1766   3219   2635   2314   2263
```

**数据二**：样本 / 分组，每组 ≥ 2，先出现的组为实验组。

```
A1   A
A2   A
A3   A
B1   B
B2   B
B3   B
```

分组表带不带表头都能识别。

## 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| 差异算法 | DESeq2 | DESeq2 用 median-of-ratios 归一化；edgeR 用 upper-quartile |
| 检验值 | Q | Q（BH 校正）或 P（原始 p） |
| 检验阈值 | 0.05 | |
| log2FC 阈值 | 1 | 即倍数 ≥ 2，与检验阈值同时满足才算显著 |
| 配对检验 | 否 | 按分组表顺序配对，对 log 比值做单样本 t |

## 实测（demo：50 基因 × 6 样本，A vs B，3 vs 3）

| 指标 | 值 |
|---|---|
| 方向 | A（实验）vs B（对照），logFC = A − B |
| 算法 / 检验 | DESeq2，Q < 0.05，\|log2FC\| ≥ 1 |
| 显著基因 | 19 个（上调 8、下调 11） |

Top 5（按 P 升序）：

| ID | log2FC | baseMean | P.Value | adj.P.Val |
|---|---|---|---|---|
| gene36 | −5.434 | 592.5 | 9.80e-93 | 4.90e-91 |
| gene47 | −8.377 | 4596.6 | 3.68e-91 | 9.20e-90 |
| gene39 | −6.132 | 116.7 | 1.99e-29 | 3.32e-28 |
| gene48 | −2.372 | 77.6 | 4.76e-28 | 5.96e-27 |
| gene46 | 4.697 | 64.6 | 2.99e-26 | 2.99e-25 |

`baseMean` 是归一化后的平均表达（不是原始 count），用于判断这个基因是否值得关注：
表达量极低的基因即使 logFC 很大也不可靠。

## 与 R 的差异

与「edgeR / DESeq2 差异分析」完全一致，见那份 README 的对照表。要点复述：

- 离散度用「基因级矩估计 + 向全局中位数收缩」近似，未复现 DESeq2 的经验贝叶斯趋势收缩、
  edgeR 的 trended dispersion 与 exactTest；
- **方向与排序可信，p 值不宜直接当 R 的输出引用**。

## 已知限制

- 必须整数 count。RPKM/FPKM/TPM、已 log 的数据会让负二项模型失效。
- 每组 ≥ 2；n = 2 时离散度几乎不可估，建议 ≥ 3。
- 不自动过滤低表达基因，建议先剔除「全样本 count < 5」的基因。
- 恰好两组。三组及以上会报错并提示改用带比较组表的那张。

## 引用

> Love MI, Huber W, Anders S. Moderated estimation of fold change and dispersion for RNA-seq data with
> DESeq2. *Genome Biol* 2014, 15(12): 550. PMID: 25516281

> Robinson MD, McCarthy DJ, Smyth GK. edgeR: a Bioconductor package for differential expression analysis
> of digital gene expression data. *Bioinformatics* 2010, 26(1): 139–140. PMID: 19910308
