# ssGSEA 单样本基因集富集 · 结果表 + 热图

把每个样本的表达谱换算成「通路活性」分数：输出基因集 × 样本的矩阵，可切热图、导 CSV。

## 打开方式

```
http://127.0.0.1:8000/#/tr/tr-ssgsea
```

入口：「科研作图 → 转录组分析 → ssGSEA」。首次打开自动载入 `demo_expr.csv`（25 基因 × 6 样本）。

## 组成

| 文件 | 作用 |
|---|---|
| `webapp/static/assets/tool_ssgsea.js` | 页面：矩阵录入、库选择、gmt 上传、结果表/热图 |
| `webapp/static/tools/ssgsea/ssgsea_core.js` | 计算：逐样本排序 → running sum → 富集分数 |
| `webapp/static/tools/ssgsea/genesets_go.json` | 内置 GO BP 基因集（250 集，平均 143 个基因，384 KB） |
| `webapp/static/tools/ssgsea/demo_expr.csv` | 示例表达矩阵 |

## 基因集从哪来

| 选项 | 状态 | 说明 |
|---|---|---|
| GO（生物过程） | **已内置** | 由 `goa_human.gaf.gz` + `go-basic.obo` 现场构建：取 BP 本体、基因数 15–500 的 term，按基因数降序取前 250 个 |
| 自定义 gmt | 支持上传 | 每行 `名称<TAB>描述<TAB>基因1<TAB>基因2…` |
| KEGG / MSigDB | **未内置** | KEGG 数据授权限制 + REST 不稳定；MSigDB 需 Broad 账号下载。两者都可在官网导出 gmt 后走「自定义」上传 |

内置库是**人源**注释。小鼠/大鼠等物种直接用人的 symbol 匹配会大面积失配，必须换对应物种的 gmt。

## 算法

```
对每个样本：
  基因按表达量降序排（名次 r = 1..N）
  对基因集 S（命中 k 个基因）：
    P_hit(r) = r^α / Σ_{r'∈S} r'^α        （α = 0.75 为 GSVA 口径；α = 0 退化为等权，即 Barbie 原版）
    P_miss   = 1/(N − k)
    running sum: 命中 +P_hit，未命中 −P_miss
    ES = Σ_r running_sum(r)              ← 求总和，不是取最大偏离
```

**与 GSEA 的 ES 不同**：GSEA 取 running sum 的最大偏离（并做置换检验给 p 值），ssGSEA 取总和，
所以它是一个「活性强度」而非「富集显著性」。本页不给 p 值。

**与 GSVA 的差异**：GSVA 默认 `ssgsea.norm=TRUE` 会按基因集分布再做一次标准化，本页输出原始累积和。

## 实测（demo：25 基因 × 6 样本）

| 指标 | 值 |
|---|---|
| 基因 / 样本 | 25 / 6 |
| 内置基因集 | 250 |
| 命中 ≥ 3 个基因的基因集 | **2 个**（response to xenobiotic stimulus、xenobiotic metabolic process） |
| 其余 | 248 个因命中不足未计算 |

| 基因集 | 命中 | A1 | A2 | A3 | B1 | B2 | B3 |
|---|---|---|---|---|---|---|---|
| response to xenobiotic stimulus | 6 | 1.13 | −2.83 | −3.10 | −4.59 | −3.57 | −3.90 |
| xenobiotic metabolic process | 3 | 0.24 | 0.82 | −0.09 | −0.51 | −0.77 | −1.96 |

**25 个基因跑 ssGSEA 只能得到 2 个基因集**，这是数据规模的硬限制，不是算法问题。
ssGSEA 的设计前提是「全转录组几千个基因」，用差异基因子集或几十个基因的 panel 跑，
绝大多数基因集命中不足 3 个，结果没有解释力。页面会明确提示这一点。

## 已知限制

- **分数只能在同一基因集内跨样本比较**。原始累积和没有跨集标准化，不同基因集之间比大小是错的；
  要横向比，先按行 z-score（热图视图已自动按行标准化）。
- 基因少（< 200）时基本跑不出东西，见上。
- 内置库只覆盖人源 GO BP，不含 CC / MF，也不含 KEGG / MSigDB / Reactome。
- 不给 p 值、不做组间检验。要判断"某通路在两组间是否显著"，请把分数矩阵导出后做 t 检验或
  limma（可直接用本平台的「limma 差异分析」）。
- 重复基因名只保留第一次出现；平台也要求上传前先去重。

## 引用

> Barbie DA, Tamayo P, Boehm JS, et al. Systematic RNA interference reveals that oncogenic
> KRAS-driven cancers require TBK1. *Nature* 2009, 462(7269): 108–112. PMID: 19847166

> Hänzelmann S, Castelo R, Guinney J. GSVA: gene set variation analysis for microarray and RNA-seq
> data. *BMC Bioinformatics* 2013, 14: 7. PMID: 23323831 / DOI: 10.1186/1471-2105-14-7
