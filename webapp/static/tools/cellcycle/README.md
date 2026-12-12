# 细胞周期分析（Phase on tSNE/UMAP）

卡片：单细胞分析 → 状态 → 细胞周期分析（`sc-cycle`）→ `Pages.tool_cellcycle`

## 它做什么

把每个细胞按细胞周期阶段（G1 / S / G2M）上色，铺在 tSNE / UMAP 上，图例给出三期的占比。
看的是「增殖细胞集中在哪个亚群」。

这张卡原来走的是单细胞工作台的通用渲染（`SCEngine.figCellCycleUmap`），
现在改成独立工具页：多了 rds 入口、降维方法校验、样式控制和导出。

## 输入

细胞宽表（细胞为行）：坐标列（`UMAP_1/UMAP_2` 或 `tSNE_1/tSNE_2`）+ 亚群列 + 基因列；
有 `phase` 列（Seurat `CellCycleScoring` 的结果）就直接用，没有就用 S/G2M 标记基因现算。

rds 走 `/api/rds/read`（`app/rds_io.py`，子进程隔离），Seurat 的 S4 对象读不出来，
页面给导出片段：

```r
library(Seurat)
obj <- readRDS("seurat.rds")
write.csv(FetchData(obj, c("UMAP_1","UMAP_2","Phase")), "cells.csv")
```

## 降维方法校验

`params.dim` 必须和表里实际存在的坐标一致。判定看表头：

- 表头含 `tsne` → 只能选 tSNE；
- 含 `umap` → 只能选 UMAP；
- 表头就是 `x` / `y`（通用别名）→ 两个都放行（没法判断，只能信用户）。

选错直接报错并说明「数据里是 UMAP 坐标，你选的是 tSNE」，不是悄悄画出来。
两套坐标看起来都是一团一团的点，拿错一套没人能看出来，但轴和距离全错——平台文档也是这个口径。

## 周期判定

- 有 `phase` 列：直接用，`G2` / `M` 归到 G2M；
- 没有：`SCEngine.cellCycle()` 打分——标记基因均值 − 该细胞全体基因均值，
  两者都 ≤0 记 G1，否则取较高者（与 Seurat 的规则一致）。

来源写在状态栏里（「表里的 phase 列」或「由 S/G2M 标记基因现算（S 11 个、G2M 10 个）」），
不让读者猜。

## 示例

`SCEngine.demoCells()` 造 1205 个细胞（8 个亚群，UMAP 坐标），其中一个 Prolif 亚群
被刻意种成 S/G2M 高表达。跑出来 G1 88.7% / S 5.4% / G2M 5.9%，
右下角那团 Prolif 明显偏蓝（G2M）与青（S），与构造一致。

## 文件

- `webapp/static/assets/tool_cellcycle.js` —— 页面 + 散点渲染（三页签：上传数据 / 图形设置 / 说明）
- 复用：`static/assets/sc_engine.js` 的 `parseCells` / `cellCycle` / `demoCells`
- 后端：`webapp/app/api/rds.py`（通用 `/api/rds/read`，KEGG 富集与 inferCNV 也在用同一份 `rds_io`）
