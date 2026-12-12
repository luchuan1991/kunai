# 分组误差图（Grouped error bar plot）

科研作图 → 统计与模型。带自定义水平分区的分组误差图，卡片输出可编辑 SVG/PNG/PDF/TIFF。

## 输入

五列，列顺序固定（列名文字不限）：

| 列 | 内容 |
|---|---|
| 1 | 物质 ID |
| 2 | 分组 ID |
| 3 | 效应量（均值、β、RR、OR、HR、WMD 等） |
| 4 | 下限 |
| 5 | 上限 |

平台直接用给定的上下限画误差线，**不重算 CI**。数据按效应量升序排列，
Y 轴数值向下增大，与卡片截图一致。

## 分区（区域设置）

默认三个水平分区：

| 区域 | 范围 | 颜色 | 标签 |
|---|---|---|---|
| 区域1 | 150 ~ 340 | 浅蓝 `#DCE6F1` | 左侧 |
| 区域2 | 115 ~ 150 | 浅黄 `#FFF2CC` | 右侧 |
| 区域3 | 70 ~ 115 | 浅黄 `#FFF2CC` | 右侧 |

边界画灰色虚线。三区的下限、上限、名称、颜色、标签位置都能在
「图形设置 → 区域设置」里改；上下限清空则该区不画。分区只是视觉参考线，不参与统计判定。

## 图形设置

与卡片一致的七区：图表设置 / 区域设置 / 标题设置 / X轴设置 / Y轴设置 / 图例设置 / 图形大小。
可改分组颜色、点大小、误差线粗细与端点、Y 轴上下界与刻度间隔、X 轴标签角度（默认 −90°）、字号、画布尺寸。

## 示例数据

`demo1.csv`：40 条记录，A/B/C 三组，效应量 8.31 ~ 444.75。
A23 最低（8.31）、A13 最高（444.75），多数点落在 100~230 之间；
误差线区间总体 5.11 ~ 496.00。

## 实现

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/grouperr/grouperr_core.js` | 解析、排序、分区、SVG 出图、CSV |
| `webapp/static/assets/tool_grouperr.js` | 三页签界面与七区图形设置 |
| `webapp/static/tools/grouperr/demo1.csv` | 示例数据 |
| `webapp/app/chart_catalog.py` | 图库条目 `group_error`（tool = grouperr） |
| `scripts/plot_grouped_errorbar.py` | 离线四件套（300dpi） |

离线成品：`output/分组误差图/分组误差图.{png,pdf,svg,tif}`。

## 边界与实现坑

- 误差线宽度反映精度，受样本量与模型影响；多物质同时比较要考虑多重比较。
- 不同分组若来自不同调整模型，并列显示不等于组间差异的统计检验。
- matplotlib 给中文区域标签时 Arial 缺字形，需单独指定 `Microsoft YaHei`。
- 区域标签若用 `ax.get_xaxis_transform()`，其 y 也是轴比例（0~1），会把 y=245 抛到画布外；
  要用 `blended_transform_factory(ax.transAxes, ax.transData)`。
- 图例顺序按原表分组出现顺序，不随效应量排序改变。

## 方法学出处

Cochrane Handbook 6.7（forest / error bar plot）；平台卡片版式。
