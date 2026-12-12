# `viz`

出版级图表：补齐"能投出去"的那一半。为什么单独一个模块

- 文件数：3，代码行数约 1044

## 文件与职责

| 文件 | 行数 | 职责 |
|---|---|---|
| `__init__.py` | 105 | 出版级图表：补齐"能投出去"的那一半。为什么单独一个模块 |
| `layout.py` | 149 | 多面板拼图与投稿格式导出。设计取舍（重要） |
| `plots.py` | 790 | 六种"投稿必需但缺"的图。| 函数 | 用途 | 典型场景 ||---|---|---|| :func:`sankey` | 桑基图 | 患者筛选流程、治疗线转换、队列去向 | |

## 主要接口

| 接口 | 类型 | 所在文件 | 用途 |
|---|---|---|---|
| `panel_grid` | 函数 | `layout.py` | 把多个面板拼成一张投稿图（Figure 1A/1B/1C）。 |
| `save` | 函数 | `layout.py` | 按"主路径 + 多格式"保存，返回 ``{格式: 实际路径}``。 |
| `sankey` | 函数 | `plots.py` | 多级桑基图：按有向层级**自动分列**，流宽正比于数值。 |
| `waterfall` | 函数 | `plots.py` | 瀑布图：按数值大小排序的竖条，可选累积曲线。常见用法：突变频率（每根柱=一个基因的突变率）、个体疗效（每根柱=一个患者的 |
| `network` | 函数 | `plots.py` | 网络图（力导向或环形布局），不依赖 networkx。 |
| `clustered_heatmap` | 函数 | `plots.py` | 带行列层次聚类的热图（比 ``corr_heatmap`` 多了树）。 |
| `raincloud` | 函数 | `plots.py` | 雨云图：半边小提琴（分布）+ 箱线（分位）+ 抖动散点（原始数据）。比箱线图多给审稿人两件东西：分布形状与样本量。≥3 组也能用。 |
| `km_with_risk_table` | 函数 | `plots.py` | Kaplan-Meier 曲线 + Number at risk 表（一张图，直接投稿）。 |
| `annotated_heatmap` | 函数 | `plots.py` | 带注释条的热图：行/列各可挂多列注释（分类色块或连续渐变色条）。与 :func:`clustered_heatmap` 的分工：那个只有树，这张图上面和左边有注释轨道—— |

## 依赖

`matplotlib`、`numpy`、`pandas`、`scipy`

## 对外导出（`__init__.__all__`）

`panel_grid`、`save`、`sankey`、`waterfall`、`network`、`clustered_heatmap`、`raincloud`、`km_with_risk_table`、`annotated_heatmap`、`PALETTE`、`OKABE_ITO`

## 使用约定

- 所有分析函数返回统一的 `Result`，产物落在 `<out>/runs/<run_id>/`（tables / figures / summary.md / metrics.json）。
- 统计与机器学习模块默认不引入重依赖；需要 torch / R 的能力会显式提示。
- 图表语言用 `ks.set_language('zh'|'en')` 切换，字体由 `core/fonts.py` 统一。
