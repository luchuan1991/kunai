# 配对连线散点图（Paired connection scatter plot）

科研作图 → 统计与模型。同一受试者在多个时间/处理下的测量用灰线连起来，
每个分组一个分面，自动做两两配对检验并在顶部标显著性括号。

## 输入

| 位置 | 内容 |
|---|---|
| 首列 | 分组 ID（如 A / B） |
| 其后每列 | 一次测量（ACSF / Puerarin / Wash 等），列名作 X 轴标签 |
| 同一行 | 各列互为配对（同一个受试者） |
| 缺失 | 某对里任一列 NA 则该个体不参与该对检验；整行无有效值会跳过并报告 |

## 参数：差异算法

| 方法 | 说明 |
|---|---|
| 配对 T 检验（默认） | 对差值 d 做单样本 t 检验：t = mean(d)/(sd(d)/√n)，df=n−1，双尾 p 用不完全 beta 函数，与 `scipy.stats.ttest_rel` 一致 |
| Wilcoxon 符号秩检验 | 对 \|d\| 排平均秩，正差秩和 W+ 做正态近似（ties 校正 + 连续性校正）。**p 为近似值**；R 在小样本默认精确分布，极小 p 会有差异 |

星号：`p<0.001 ***`、`<0.01 **`、`<0.05 *`，否则 `NS`。
三列测量产生 3 次检验（两分组共 6 次），k 大时请做多重比较校正。

## 版式

- 每组一个分面，Y 轴按该组数据范围独立缩放；
- X 轴按列顺序，第一列绿色圆点、第二列品红方点、第三列灰色方点，更多列依次取调色板；
- 同一行各测量用浅灰细线连接，横向加入微小抖动避免点完全重叠；
- 顶部按 pair 叠放显著性括号与星号/NS；
- 悬停圆点可看分组、测量列名、行号与取值。

图形设置四区：图表设置 / 标题设置 / 坐标轴设置 / 标签设置 / 图形大小（按卡片分区）。

## 示例数据

`demo1.csv`：A/B 两组各 22 个配对样本，测量为 ACSF / Puerarin / Wash，无缺失。

默认配对 T 检验：

| 分组 | ACSF–Puerarin | ACSF–Wash | Puerarin–Wash |
|---|---|---|---|
| A | p=0.000367 `***` | p=0.0171 `*` | p=0.00359 `**` |
| B | p=0.0101 `*` | p=0.9697 `NS` | p=0.00853 `**` |

与 `scipy.stats.ttest_rel` 逐位一致。

## 实现

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/pairedscatter/pairedscatter_core.js` | 配对 T / Wilcoxon、分面 SVG、显著性括号、CSV |
| `webapp/static/assets/tool_pairedscatter.js` | 四页签界面与图形设置 |
| `webapp/static/tools/pairedscatter/demo1.csv` | 示例数据 |
| `webapp/app/chart_catalog.py` | 图库条目 `paired_scatter`（tool = pairedscatter） |
| `scripts/plot_paired_scatter.py` | 离线联图四件套 + 配对检验结果表 |

依赖：`corrheat_core.js` 的 `CH.ibeta`（t 分布 p）与 `CH.normSF`（Wilcoxon 正态近似）。

离线交付：
- `output/配对连线散点图/配对连线散点图.{png,pdf,svg,tif}`
- `output/配对连线散点图/配对检验结果.{xlsx,csv}`

## 边界

- 配对设计才适用；独立两组请用 t 检验 / Mann-Whitney。
- 配对 T 要求差值近似正态，离群值影响大；不满足时可切 Wilcoxon。
- 多次检验未做校正，报告「显著」前请按研究设计决定是否需要 BH-FDR。
- 连线只表示个体内变化方向，不代表因果或时间顺序。

## 方法学出处

Student 1908（t 检验）；Wilcoxon F. 1945（符号秩检验）；
R `stats::t.test(paired=TRUE)` / `stats::wilcox.test(paired=TRUE)`。
