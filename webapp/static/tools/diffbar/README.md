# 差异柱状图（Bar plot with significance）

科研作图 → 基础分析。带误差棒的分组柱图，柱顶括号标注组间差异检验结果。

## 输入

首行是指标名（ Beclin-1、mTOR、p-mTOR、ULK1、p-ULK1 ），首列是分组名
（Tg-B1、AMPK+-/Tg-B1、AMPK+/+、AMPK+/-），同一分组的多行视为重复观测。
缺失值留空即可，该指标该组只用非空值计算。

## 参数

| 参数 | 选项 | 默认 |
|---|---|---|
| 差异检测 | t_test / wilcox_test | t_test |
| 误差统计计算 | 标准差 / 标准误差 | 标准差 |

- t_test：合并方差双样本 t 检验，要求近似正态、方差齐性。
- wilcox_test：Mann-Whitney U 秩和检验，非参数；p 用正态近似（ties + 连续性校正），
  与 R 在小样本下的精确 p 会有差异。
- 误差棒：SD 描述离散程度；SEM = SD/√n 描述均值估计精度。

显著性：`p<0.001 ***`、`<0.01 **`、`<0.05 *`，否则 `ns`。
默认只比较**第一组与其余各组**（本例 3×5=15 次检验），未做多重比较校正。

## 图形设置

七区：图形颜色 / 图表设置 / 差异值设置 / 标题设置 / 坐标轴设置 / 图例设置 / 图形大小。
可改分组颜色、柱宽、误差线、括号间距、标题、轴标题、字号与画布尺寸。
导出 SVG / PNG / PDF / TIFF，另可导出差异检验 CSV。

## 示例结果（t-test + SD）

| 指标 | Tg-B1 vs AMPK+/+ | Tg-B1 vs AMPK+/- |
|---|---|---|
| Beclin-1 | p=0.01597 `*` | p=0.1300 `ns` |
| mTOR | p=0.003566 `**` | p=0.04751 `*` |
| p-mTOR | p=0.002505 `**` | p=0.01854 `*` |
| ULK1 | p=0.0005657 `***` | p=0.003153 `**` |
| p-ULK1 | p=0.0001608 `***` | p=0.0006188 `***` |

与 `scipy.stats.ttest_ind` 逐位一致。

## 实现

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/diffbar/diffbar_core.js` | 解析、均值/SD/SEM、t/Wilcoxon、SVG 柱图与括号、CSV |
| `webapp/static/assets/tool_diffbar.js` | 四页签界面与七区图形设置 |
| `webapp/static/tools/diffbar/demo1.csv` | 示例数据 |
| `webapp/app/chart_catalog.py` | 图库条目 `diff_bar`（tool = diffbar） |
| `scripts/plot_diff_bar.py` | 离线四件套 + 差异检验 xlsx/csv |

依赖 `corrheat_core.js` 的 `CH.ibeta` / `CH.normSF`，须先加载。

## 边界

- 15 次检验未做多重比较校正；k 大时请用 Bonferroni 或 BH-FDR。
- 柱图会掩盖个体分布，样本少时建议叠加散点或改画箱线图。
- SD 与 SEM 含义不同，图注中必须写明使用的是哪一种。
- 默认只与第一组比较，如需全部两两比较请自行改参数或在平台用其它多组比较工具。
