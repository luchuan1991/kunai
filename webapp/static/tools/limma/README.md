# limma 差异分析 · 导出 Excel

芯片/转录组两组比较：线性模型 + 经验贝叶斯方差收缩（eBayes），输出 `logFC / AveExpr / t / P.Value / adj.P.Val`，
可导出 Excel（.xls）或 CSV，另附火山图。

## 打开方式

```
http://127.0.0.1:8000/#/tr/tr-limma
```

入口：「科研作图 → 转录组分析 → limma 差异分析」。首次打开自动载入 `demo_expr.csv`（787 探针 × 14 样本）+
`demo_group.csv`（A 组 7 / B 组 7）。

## 组成

| 文件 | 作用 |
|---|---|
| `webapp/static/assets/tool_limma.js` | 页面：两表录入、参数、结果表/火山图、导出 |
| `webapp/static/tools/limma/limma_core.js` | 计算：线性模型 → eBayes → moderated t → BH |
| `webapp/static/tools/limma/demo_expr.csv` / `demo_group.csv` | 示例数据 |

## 输入

**数据一**：探针（或基因）× 样本表达矩阵，首行样本名、首列探针名。

```
ID           S1      S2      S3 ...
probe_0001   6.61    6.73    6.06
```

**数据二**：样本 / 分组。**第一组是实验组、第二组是对照组**，`logFC = 实验 − 对照`。

```
Sample   Group
S1       Diabetic
S2       Diabetic
S3       Control
```

- 每组至少 2 个样本，否则方差估不出来，直接报错。
- 分组表的样本名必须与矩阵列名逐字一致。

## 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| 对数转换 log2 | 否 | 芯片原始荧光值（几万量级）必须开；已取过对数的矩阵再取一次会把差异压平 |
| 强制归一化 | 否 | 分位数归一化，把各样本分布拉到均值分布；跨批次数据建议开 |
| limma 权重标准化 | 否 | 按样本残差方差给权重（arrayWeights 的迭代近似），样本质量参差时更稳 |

## 算法

```
设计矩阵 X = [1,0]（对照）/ [1,1]（实验）；logFC = β1
每基因：s² = Σres²/df，df = n − 2
eBayes：s² ~ s0²·χ²(d0)/d0，d0 与 s0² 用矩估计（fitFDist）
s̃² = (d0·s0² + df·s²)/(d0+df)
moderated t = β1 / sqrt(s̃²·c)，c = 1/n_case + 1/n_ctrl，df_t = d0 + df
p = 2·P(T > |t|)，FDR = BH
```

**为什么要收缩**：小样本下单个基因的 s² 噪声极大，直接 t 检验会漏掉真实差异（方差偶然偏大）。eBayes 借全体基因的方差分布把极端值拉回来——这正是 limma 比 Welch t 更适合芯片数据的原因。

`fitFDist` 前对 log s² 做了 ±3 MAD 截断，否则少数极端基因会把 d0 估偏。

## 与 R limma 的差异

| | R limma | 本页 |
|---|---|---|
| 设计矩阵 | 任意 design（多组、协变量、交互） | 只支持两组件 |
| arrayWeights | REML 估计 | 样本残差方差倒数的迭代近似 |
| voom | 有（RNA-seq count） | 无，count 请先自行 TMM/CPM + log |
| topTable 的 adjust | BH / BY / none | 仅 BH |

两组件、无权重时，logFC、s²、d0、moderated t 与 R 的计算路径完全一致，数值应在小数点后 3–4 位吻合。
开了权重就只能算"近似等价"，方法段写清"arrayWeights 使用简化实现"。

## 实测（demo：787 探针 × 14 样本，A vs B，7 vs 7）

| 指标 | 值 |
|---|---|
| 先验自由度 d0 | 6.55（有限，收缩生效） |
| 先验方差 s0² | 0.865 |
| 残差自由度 df | 12 |
| adj.P < 0.05 | 上调 0、下调 34 |

Top 5：

| 探针 | logFC | P.Value | adj.P.Val |
|---|---|---|---|
| probe_0583 | −6.558 | 1.06e-09 | 8.31e-07 |
| probe_0330 | −4.023 | 4.47e-07 | 1.76e-04 |
| probe_0184 | −3.839 | 8.34e-07 | 2.19e-04 |
| probe_0749 | −3.094 | 1.12e-06 | 2.19e-04 |
| probe_0355 | −4.202 | 1.77e-06 | 2.79e-04 |

**上调 0 是数据本身的特点**，不是算错：这批数据里 B 组在一整块基因上系统性地高表达（同一批数据在 WGCNA 里表现为某个模块与分组相关 0.91），所以 A − B 全为负。

## 导出

- **导出 Excel**：生成 `limma_YYYYMMDD.xls`（HTML 表格格式，Excel 双击正常打开，含全部基因）。
- **导出 CSV**：UTF-8 BOM，Excel 也能直接打开。

## 已知限制

- 只做两组件比较。多组、配对、协变量校正请用 R 的 limma（`model.matrix` 自由构造）。
- **不是 voom**。RNA-seq 原始 count 直接扔进来会得到不可信的 p 值——先 TMM/CPM 归一化再 log2。
- 预先过滤低表达基因（如全样本 count < 1 的探针）能显著改善 d0 估计，本页不做自动过滤，请在上传前处理。
- 权重开关会改变 p 值（本 demo 上调数从 0 变 4、下调从 34 变 71），是否启用要在方法段写明，且不能按"哪个结果好看"来选。

## 引用

> Ritchie ME, Phipson B, Wu D, Hu Y, Law CW, Shi W, Smyth GK. limma powers differential expression
> analyses for RNA-sequencing and microarray studies. *Nucleic Acids Res* 2015, 43(7): e47.
> PMID: 25605792 / DOI: 10.1093/nar/gkv007

> Smyth GK. Linear models and empirical Bayes methods for assessing differential expression in
> microarray experiments. *Stat Appl Genet Mol Biol* 2004, 3: Article3. PMID: 16646809
