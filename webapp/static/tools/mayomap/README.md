# scMayoMap 自动注释

卡片：单细胞分析 → 进阶 → scMayoMap自动注释（`sc-annotate`）→ `Pages.tool_mayomap`

## 它做什么

给单细胞宽表里的每个亚群贴一个细胞类型标签，并画成平台卡片那种「UMAP 着色 + 右侧图例」。
两个子页签：

- **细胞类型注释图**：UMAP 按注释结果着色，图例带每类细胞数；
- **各簇的细胞类型 score**：簇 × 细胞类型的热图，虚线框 = 该簇的注释结果，右边标出选中的类型。

## 算法

1. **分簇**：用宽表里的亚群列（默认），或按分辨率重新聚类（k-means，k = 2 + 8 × 分辨率，
   特征取方差最大的 200 个基因并逐基因标准化）；
2. **基因打分**：每个基因按簇求平均表达，再跨簇 z 标准化 —— 衡量「这个基因有多专属这一簇」；
3. **类型打分**：某细胞类型的 score = 它所有命中 marker 在该簇的 z 均值；
4. **定标签**：每簇取最高分的类型，同时给出与第二名的差 `margin`（<0.3 说明两类接近，别硬信）；
5. **可复核**：导出表里有 assigned / score / margin / 前 3 个支撑 marker（带 z 值）。

## 与 scMayoMap 原版的差别（方法段要照实写）

1. 内置 marker 只有一套**人工整理的肺组织经典标记**（15 个类型），不是 scMayoMap 的组织特异参考库；
2. 打分是「跨簇 z 均值」，不是它的加权方案；
3. 重新聚类是 k-means，不是 Leiden；
4. 不做 doublet 过滤、不做亚簇细分；
5. 坐标固定用表里的 UMAP1/UMAP2 —— 本页**不做降维**，避免画出一张和 Seurat 里形状不一致的图，
   所以面板里没有 tSNE / PCA 选项。

## 输入

细胞宽表（细胞为行）：必须能认出 `UMAP1/UMAP2`（含 `UMAP_1`、`umap_1`、`TSNE1` 等写法）与
亚群列（`cluster` / `celltype` / `亚群`）；其余「全是数值」的列当作基因。解析直接复用
`SCEngine.parseCells`，与平台其它单细胞卡片同一套规则。

Seurat 里这样导出：

```r
FetchData(obj, vars = c("UMAP_1", "UMAP_2", "seurat_clusters", VariableFeatures(obj)))
```

marker 表两列：`celltype` + `gene`；也接受「一行一个类型、基因用逗号分隔」的宽表。

平台上如果已经在单细胞页载入过数据，本卡自动复用 `SC.model`，不用再传一次。

## 校验

用构造的肺组织数据（8 个类型 × 60–150 个细胞，坐标是高斯团，表达 = 基线 + 自身 marker 抬高 + 噪声）：

| 模式 | 结果 |
|---|---|
| 用表里的亚群 | 8/8 簇注释正确，margin 1.2–2.2 |
| k-means（分辨率 0.8 → k=8） | 8/8 簇按多数票正确（其中一个簇把 Myeloid 拆成两块、另一簇把两种内皮合并） |
| marker 命中 | 72 / 72（内置肺 marker 全部能在示例基因集里找到） |

注意示例数据的标签本来就是按 marker 种出来的，**8/8 只说明链路通，不说明方法准**。

## 文件

- `webapp/static/tools/mayomap/mayomap_core.js` —— marker 解析 / k-means / 打分 / 两张图 / 示例数据 / 内置肺 marker
- `webapp/static/assets/tool_mayomap.js` —— 页面（参数选择 / 上传数据 / 图形设置 / 说明）
- 无后端：计算全在浏览器里
