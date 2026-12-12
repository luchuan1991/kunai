# edgeR / DESeq2 差异分析 · 柱状图 + 结果表

对 read count 做负二项模型检验，逐比较组统计上调/下调基因数，出柱状图与明细表，可导出 CSV。

## 打开方式

```
http://127.0.0.1:8000/#/tr/tr-edger
```

入口：「科研作图 → 转录组分析 → edgeR / DESeq2 差异分析」。
首次打开自动载入 `demo_count.csv`（50 基因 × 9 样本）、`demo_group.csv`、`demo_compare.csv`（3 个比较组）。

## 输入

**数据一**：基因 × 样本的**整数 read count**。不是 RPKM/FPKM，不是已标准化矩阵，不是 log 值。

```
id       A1     A2     A3     B1 ...
gene1    1884   1766   3219   2635
```

**数据二**：样本 / 分组，每组至少 2 个。

```
A1   A
A2   A
B1   B
```

**数据三**：比较组，每行「实验组 对照组」，`logFC = 实验 / 对照`。

```
B    A
C    A
C    B
```

数据二、三带不带表头都能识别（首行是 `Sample`/`Group`/`Case` 就跳过）。

## 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| 差异算法 | DESeq2 | DESeq2 用 median-of-ratios 归一化；edgeR 用 upper-quartile |
| 检验值 | P | P（原始 p）或 Q（BH 校正后） |
| 检验阈值 | 0.05 | 常用 0.05 / 0.01 / 0.001 |
| log2FC 阈值 | 1 | 即倍数 ≥ 2；与检验阈值**同时**满足才算差异基因 |
| 配对检验 | 否 | 开启后按组内顺序配对，对 log 比值做单样本 t |

## 算法

```
归一化  DESeq2：sf_j = median_i( count_ij / geoMean_i )，再归一到几何均值 1
        edgeR：sf_j = Q75_j / geoMean(Q75)
离散度  α_g = max(0, (s²_pooled − μ̄) / μ̄²)    （NB 的矩估计）
        α̂_g = 0.7·α_g + 0.3·α_global         （向全局中位数收缩）
方差    var(logFC) = (α̂ + 1/μ_case)/n_case + (α̂ + 1/μ_ctrl)/n_ctrl
检验    z = log2FC / SE，p = 2Φ(−|z|)，Q = BH(p)
```

## 实测（demo：50 基因 × 9 样本，A/B/C 各 3）

| 比较组 | DESeq2（UP / DOWN） | edgeR（UP / DOWN） |
|---|---|---|
| B-vs-A | 12 / 9 | 7 / 12 |
| C-vs-A | 1 / 1 | 1 / 4 |
| C-vs-B | 8 / 13 | 10 / 11 |

同一批数据在参考实现（DESeq2 + P<0.05 + |log2FC|≥1）下的结果是 11/10、1/3、8/14，与本地 DESeq2 的差在 1–3 个基因，
方向完全一致。差异来自离散度估计方式不同（见下）。C-vs-A 只有 1–4 个显著基因，说明 A 与 C 差异很小，属数据本身特点。

## 与 R 的差异（重要）

| | R edgeR / DESeq2 | 本页 |
|---|---|---|
| 离散度 | DESeq2 经验贝叶斯收缩到趋势；edgeR trended/QL dispersion | 基因级矩估计 + 向全局中位数收缩 |
| 检验 | DESeq2 Wald（t 分布）；edgeR exactTest（精确）或 QL F | 统一 Wald 正态近似 + 有限样本方差修正 |
| 归一化 | MOR（DESeq2）/ TMM（edgeR 默认） | MOR / upper-quartile |
| 低表达过滤 | 内部有独立过滤 | 不做，请在输入前自行过滤 |

**结论**：显著基因的**方向和数量级可信**，但**具体 p 值不能当作 R 的输出引用**。写方法学时如实说明"离散度采用简化收缩"。

## 已知限制

- **必须整数 count**。RPKM/FPKM、TPM、已 log 的数据会让负二项模型失效，p 值没有意义。
- 每组至少 2 个样本；n=2 时离散度几乎不可估，结论极不稳定，建议 ≥3。
- 配对检验按分组表里的顺序配对（第 1 个实验 vs 第 1 个对照，依此类推）。顺序不一致会张冠李戴，
  配对前请把两组样本按配对关系排好。
- 不自动过滤低表达基因。建议先剔除「所有样本 count < 5」的基因，否则离散度被拉高、显著基因变少。
- 一次可跑多个比较组，但每组独立做 BH 校正（不跨组），这与分别跑多次等价。

## 引用

> Love MI, Huber W, Anders S. Moderated estimation of fold change and dispersion for RNA-seq data with
> DESeq2. *Genome Biol* 2014, 15(12): 550. PMID: 25516281 / DOI: 10.1186/s13059-014-0550-8

> Robinson MD, McCarthy DJ, Smyth GK. edgeR: a Bioconductor package for differential expression analysis
> of digital gene expression data. *Bioinformatics* 2010, 26(1): 139–140. PMID: 19910308 /
> DOI: 10.1093/bioinformatics/btp616
