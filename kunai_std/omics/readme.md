# `omics`

组学分析：差异表达、WGCNA 模块、预后签名、免疫浸润打分、ceRNA。输入约定

- 文件数：3，代码行数约 1504

## 文件与职责

| 文件 | 行数 | 职责 |
|---|---|---|
| `__init__.py` | 360 | 组学分析：差异表达、WGCNA 模块、预后签名、免疫浸润打分、ceRNA。输入约定 |
| `enrich.py` | 568 | 富集分析：ORA（超几何）与预排序 GSEA。为什么单独一个模块 |
| `explore.py` | 576 | 表达谱探索分析：七个板块、四段解读、一份可交付报告。为什么单独一层 |

## 主要接口

| 接口 | 类型 | 所在文件 | 用途 |
|---|---|---|---|
| `read_gmt` | 函数 | `enrich.py` | 读 GMT（Tab 分隔：通路名、描述、基因…）。支持 ``.gz``。 |
| `write_gmt` | 函数 | `enrich.py` | 把基因集写成 GMT，便于把自建通路（如"我们中心的标志物组合"）用于批量检验。 |
| `load_gene_sets` | 函数 | `enrich.py` | 按名字或路径加载基因集。 |
| `libraries` | 函数 | `enrich.py` | 列出内置基因集与其通路数（给 `kunai-std enrich libraries` 用）。 |
| `ora` | 函数 | `enrich.py` | 过表征分析（超几何检验 + BH 校正）。 |
| `gsea_preranked` | 函数 | `enrich.py` | 预排序 GSEA（基因集置换）。 |
| `plot_enrich_bar` | 函数 | `enrich.py` | 横向条形图：-log10(校正 p) 长度，颜色标 fold。ORA/GSEA 都能用。 |
| `plot_enrich_dot` | 函数 | `enrich.py` | 气泡图：x=GeneRatio，点大小=命中基因数，颜色=-log10(FDR)。 |
| `gsea_plot` | 函数 | `enrich.py` | 经典 GSEA 曲线：上为运行富集分数，下为命中基因在排序中的位置。 |
| `enrichment` | 函数 | `enrich.py` | 跑富集并产出表格与图。 |
| `logcpm` | 函数 | `explore.py` | counts → log2(CPM + prior)。已是对数尺度时先判断再决定是否跳过。判断依据：全表最大值 < 50 且存在负值或非整数——视为已归一化，原样返回并提示。 |
| `qc_metrics` | 函数 | `explore.py` | 每样本的文库大小、检出基因数、中位表达与离群标记。离群判据：样本间相关矩阵里，某样本与其他样本的平均相关 < 中位数 − 3×MAD。 |
| `sample_correlation` | 函数 | `explore.py` | 样本间相关矩阵（在 logCPM 上算，避免文库大小主导相关）。 |
| `sample_pca` | 函数 | `explore.py` | 样本 PCA：取方差最大的 ``n_top`` 个基因，按样本 z-score 后做 SVD。 |
| `de_adjusted` | 函数 | `explore.py` | 协变量校正的差异表达（逐基因线性模型，向量化求解）。与 :func:`kunai_std.omics.deg` 的差别：``deg`` 是两组检验（不校正协变量）， |
| `pathway_activity` | 函数 | `explore.py` | 通路活性（ssGSEA 简化版）：返回 通路 × 样本 的评分矩阵。 |
| `coexpression` | 函数 | `explore.py` | 共表达模块 + 模块-性状关联（WGCNA 的轻量实现，复用 ``wgcna_lite``）。 |
| `interpretation` | 函数 | `explore.py` | 为一张图/一个板块生成四段解读：怎么读、看到什么、可能意味着什么、不能说明什么。 |
| `explore_report` | 函数 | `explore.py` | 七个板块的表达探索报告（图 + 表 + 四段解读 + HTML）。 |

## 依赖

`matplotlib`、`numpy`、`pandas`、`scipy`

## 使用约定

- 所有分析函数返回统一的 `Result`，产物落在 `<out>/runs/<run_id>/`（tables / figures / summary.md / metrics.json）。
- 统计与机器学习模块默认不引入重依赖；需要 torch / R 的能力会显式提示。
- 图表语言用 `ks.set_language('zh'|'en')` 切换，字体由 `core/fonts.py` 统一。
