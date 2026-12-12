# 分组森林图（Grouped forest plot）

科研作图 → 统计与模型。森林图把效应量与 95%CI 画在一起；分组森林图进一步把同一物质在多个分组下的估计放在同一行比较。

## 输入

六列，列顺序固定（列名文字不限）：

| 列 | 内容 |
|---|---|
| 1 | 分组 ID（如 A / B / C） |
| 2 | 物质 ID（如 gene1） |
| 3 | 效应量 β（或 RR / OR / HR / WMD） |
| 4 | 下限 |
| 5 | 上限 |
| 6 | P 值或 Q 值 |

平台**不重算置信区间**，直接用输入的上下限作图。星号规则：
p<0.001 → `***`、p<0.01 → `**`、p<0.05 → `*`，否则不标。

## 版式

- 同一物质占一行，背景斑马纹交替；
- 同一行内各分组上下错位叠加：A 深灰在最上、B 深红居中、C 橙色在下；
- x=0 竖向虚线为无效线（HR/OR/RR 时应按 1 理解，可自行改 X 轴范围）；
- 右侧按分组给颜色图例；悬停圆点可看 β、CI 与 p。

图形设置分七区，与卡片一致：图表设置（分组颜色、点大小、线宽、端点、错位、星号、斑马纹）、
标题设置、X 轴设置（标题、上下界、刻度字号、无效线）、Y 轴设置、标签设置、图例设置、图形大小。
导出 SVG / PNG / PDF / TIFF，另可导出六列数据表 CSV。

## 示例数据

`demo1.csv`：A/B/C 三组 × gene1–gene10，共 30 条记录，24 条 p<0.05。
gene1 三组 β 都在 −0.6 附近且区间不跨 0；gene4 三组均为正。

## 实现

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/groupforest/groupforest_core.js` | 解析 + 纯 SVG 森林图 + CSV |
| `webapp/static/assets/tool_groupforest.js` | 三页签界面与七区图形设置 |
| `webapp/static/tools/groupforest/demo1.csv` | 示例数据 |
| `webapp/app/chart_catalog.py` | 图库条目 `group_forest`（tool = groupforest） |
| `scripts/plot_grouped_forest.py` | 离线 1×N 森林图四件套（300dpi） |

离线成品：`output/分组森林图/分组森林图.{png,pdf,svg,tif}`。

## 边界

- 区间宽度反映精度，也受样本量与模型调整影响，不能只看点估计。
- 多指标同时检验要考虑多重比较；用 Q 值时建议在说明中注明校正方法。
- 不同分组若来自不同数据集或不同调整模型，效应量并列不等于组间差异的统计检验。
- 无效线位置取决于效应量类型：β/WMD 用 0，RR/OR/HR 用 1；本工具默认画 x=0，可在「X轴设置」调整范围或关闭无效线。

## 方法学出处

Cochrane Handbook 6.7（forest plot）；Lewis & Clarke 2001；平台卡片版式。
