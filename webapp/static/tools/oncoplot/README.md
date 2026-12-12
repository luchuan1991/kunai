# 基因突变瀑布图（Oncoplot）· 可编辑出图

MAF 直接出图：顶部 TMB 条、中间「基因 × 样本」突变矩阵、右侧每个基因的突变频率条，
可叠加临床分组注释。导 PNG/PDF/SVG/TIFF，另可导出基因频率表。

## 打开方式

```
http://127.0.0.1:8000/#/tumor/tb-onco
```

入口：「科研作图 → 肿瘤生信 → 基因突变瀑布图」。首次打开自动载入 `demo.maf` + `demo_survival.tsv`
（205 条突变 / 84 个样本 / 20 个基因）。

## 组成

| 文件 | 作用 |
|---|---|
| `webapp/static/assets/tool_oncoplot.js` | 页面：MAF + 生存表录入、参数、样式 |
| `webapp/static/tools/oncoplot/oncoplot_core.js` | MAF 解析 + topN 选基因 + SVG 出图 |
| `webapp/static/tools/oncoplot/demo.maf` | 示例 MAF（Tab 分隔，含样本列） |
| `webapp/static/tools/oncoplot/demo_survival.tsv` | 示例生存表 |

## 输入

**MAF（必需）**，必须有这三列：

| 列 | 作用 |
|---|---|
| `Hugo_Symbol` | 基因名，决定矩阵的行 |
| `Tumor_Sample_Barcode` | 样本名，决定矩阵的列 |
| `Variant_Classification` | 突变类型，决定格子颜色 |

其余列（Chromosome、Start_Position、HGVSp_Short 等）可有可无。
`.maf.gz` 可以直接拖进来（浏览器端解压），也可以先解压。

**生存表（可选）**：样本、组别、生存时间、事件四列。本页只取「组别」画顶部注释条，
生存时间与事件**不做** KM 分析。

```
Sample           Group   OS_Months   Event
TCGA-AB-2945     正常     28.8        0
TCGA-AB-2965     异常     55.7        1
```

## 参数

| 项 | 默认 | 说明 |
|---|---|---|
| 展示基因数 | 10 | 按「突变样本数」取 topN；超过 20 行每行只剩十几像素，颜色分不清 |
| 样本排序 | 按突变数降序 | 另有输入顺序、样本名 |
| 顶部 TMB 条 | 开 | 高度 = 该样本的突变条数 |
| 分组注释条 | 开 | 有生存表时才出现 |
| 右侧百分比 | 开 | 该基因的突变样本数 / 本图样本数 |

## 实测（demo：205 条突变 / 84 个样本）

标题：**Altered in 84 (100.00%) of 84 samples.**（示例 MAF 是从有突变的样本生成的，所以覆盖率 100%；
真实 MAF 通常带未突变样本，这个比例会降到 40–80%，它本身就是一个值得报告的指标。）

| 基因 | 突变样本 | 占比 |
|---|---|---|
| FLT3 | 52 | 62% |
| DNMT3A | 48 | 57% |
| NPM1 | 27 | 32% |
| IDH1 | 13 | 15% |
| TET2 | 8 | 10% |
| NRAS | 7 | 8% |
| IDH2 / SMC3 / WT1 | 6 | 7% |
| CEBPA | 5 | 6% |

## 与「基因突变热图」的分工

| | 瀑布图（本页） | 基因突变热图 |
|---|---|---|
| 输入 | 原始 MAF | 已整理好的矩阵 |
| 行/列 | 自动挑 topN 基因、自动排样本 | 按表里给的顺序 |
| 附带 | TMB 条、右侧频率、分组注释 | 底部多行临床注释 |
| 场景 | 从测序结果起步 | 已有矩阵、要拼临床特征 |

## 已知限制

- **TMB 条不是真正的 muts/Mb**。那需要捕获区间大小（panel 的靶向碱基数），MAF 里没有；
  本页画的是每样本的突变条数。论文里报 TMB 数值请用 panel 区间另行换算。
- **一个样本一个基因有多个突变时**，按类型并排画细条，不取主类型——取主类型会把
  Multi_Hit 的样本误读成单类型。
- 生存表只用来画分组条。要做生存曲线（KM / Cox）请用临床统计模块，本页不做。
- MAF 里没有 `Tumor_Sample_Barcode` 时直接报错——那种文件是把所有样本合并的突变清单，画不出瀑布图。
- 基因数超过 20 行时建议把图高调到 800+，否则格子会被压成一条线。

## 引用

> Mayakonda A, Lin DC, Assenov Y, Plass C, Koeffler HP. Maftools: efficient and comprehensive analysis
> of somatic variants in cancer. *Genome Res* 2018, 28(11): 1747–1756. PMID: 30341162 /
> DOI: 10.1101/gr.239244.118
