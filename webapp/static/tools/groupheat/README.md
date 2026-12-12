# 多分组聚类热图（Grouped cluster heatmap）

科研作图 → 关系与矩阵。**两张表**：矩阵（首行样本名、首列物质 ID）+ 分组表（首列样本名，其余列各级分组）。

## 这张图在做什么

格子是「某个物质/基因在某个样本里的 log(FC) 或标准化表达量」，颜色按色标线性映射，0 是白色中点、正红负蓝。
上方两条色条是分组：上排组织（大组）、下排 a/c/v（亚组），同一组织的三列并成一块，可以直接看「哪一组整体偏红」。

**列不聚类**，这是与「聚类热图」最大的区别：列的意义就是按分组摆好，一聚散分组色条就碎成一格一格、
没法合并成标签块。**行聚类**只用于排序，让同起同落的基因挨在一起、色块成片，不作为分型证据。

## 数据

**数据一（矩阵，必填）**

| 位置 | 内容 |
|---|---|
| 首行 | 样本 ID（如 art_brain、cap_brain…） |
| 首列 | 物质 ID（如 Fabp4、Cd36…），不可重复 |
| 中间 | FPKM / 标准化值 / log(FC)，`NA`、空、`-` 一律按 0 |

**数据二（分组表，可选）**

| 列 | 内容 |
|---|---|
| 1 | 样本名（与矩阵列名一字不差） |
| 2..n | 各级分组，一列一级；表中「从上到下」即图上「从上到下」 |

只有一列分组时只画一条色条。没有表头也能读（首行若在矩阵样本名里出现，就当成数据行）。

## 参数

- **是否聚类**：是 → 行按层次聚类重排；否 → 保持矩阵原行序。
- **层次聚类方法**：complete（默认）/ ward.D / ward.D2 / single / average / mcquitty / median / centroid，
  与 R `stats::hclust` 的 Lance–Williams 递推一致；centroid / median / ward.D 可能出现父节点比子节点近，
  本页把高度拉平（与 hclust 的处理相同）。
- **距离计算**：euclidean（默认）/ maximum / canberra / binary / minkowski（p 可调，p=2 即欧氏），
  口径与 R `stats::dist` 一致。
- **色标**：默认取 max|logFC|；若极值超过 90 分位的 1.8 倍，自动按 90 分位截断并在状态栏报「几格超出」，
  否则个别 ±1 的强信号会把色阶拉平、其余格子全部发白。手填上下限即关闭自动。

## 布局

- 叶在右、根在左的横向树（同 `plot(hclust, horiz = TRUE)`），树宽固定 64px，高度按 `h/hmax` 归一化。
- 色条按「连续同值合并成一块」绘制，`Brain` 横跨 3 列只写一次；块太窄时字号自动缩到放得下，最小 5 号。
- 格内数值默认 2 位小数；格子窄时按格宽自动缩字号，深底自动反白。
- 首次出图按绘图区实际宽度定画布（SVG 被等比缩小会把数字压到看不清），之后用户改宽高就不再自动调。

## 边界

- 分组表里没有的样本：色条留空，状态栏报数，不报错。
- 分组表里多出的样本（矩阵中没有）：忽略，状态栏报数。
- 矩阵列顺序与分组表不一致时，以**分组表顺序**为准。
- 这张图不做任何统计检验；组间差异要给 p 值，请用差异分析卡片。样本少（每组 2–3 个）时更要克制。
- NA 按 0 处理后，「未检出」与「无差异」在图上同色。本例 Fabp1 整行 0、Lpl 在脑组织三列 0，
  多半是补 0 的结果，不能读成「完全不表达」，图注必须写明。

## 示例数据

`demo1.csv`：6 物质 × 21 样本（7 组织 × a/c/v 的 log(FC)）。
`demo2.csv`：21 行分组（group1 = a/c/v，group2 = 组织）。
本例 complete + euclidean 的行序：Fabp5 → Fabp4 → Cd36 → Fabp1 → Dbi → Lpl。

## 实现

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/groupheat/groupheat_core.js` | 解析 / 5 种距离 / 8 种连接 / SVG 出图 / 导出整理表 |
| `webapp/static/assets/tool_groupheat.js` | 页面四页签：参数选择、上传数据、图形设置、说明 |
| `webapp/app/chart_catalog.py` | 图库条目 `group_heat`（tool = groupheat） |

## 方法学出处

- Murtagh F, Legendre P. Ward's hierarchical clustering algorithm. *J Classif* 2014;31:274–295.
- R Core Team. `stats::hclust` / `dist`（Lance & Williams 1967 递推公式）。
- 配色沿用 pheatmap 常见的 navy–white–firebrick 发散序列。
