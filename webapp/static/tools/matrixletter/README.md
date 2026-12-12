# 矩阵字母标识图（Matrix letter display）

科研作图 → 基础分析。对每个分组内的多个指标做多重比较，用紧凑字母标记显著性，
并以「箱线图 + 柱状图」矩阵展示。

## 输入

首列为分组 ID（物质 ID），首行其余列为指标；同一分组的多行是重复观测。
本例为 4 组（Tg-B1、AMPK+-/Tg-B1、AMPK+/+、AMPK+/-）× 5 指标
（Beclin-1、mTOR、p-mTOR、ULK1、p-ULK1）× 5 重复。
缺失的整行跳过；每组至少要有 2 行有效数据。

## 参数：多重比较算法

| 算法 | 说明 |
|---|---|
| Fishers_LSD（默认） | 合并方差 t 检验，最宽松；方差齐性、残差正态时适用 |
| Tukeys_HSD | 学生化极差，控制整体错误率；等方差、样本量相近时适用 |
| Duncan | 按跨度调整 α 的多重极差检验，较 LSD 保守 |
| scheffe | 基于 F 分布，最保守；任意对比、方差不齐时适用 |
| Games_Howel | Welch 型学生化极差；方差不齐或样本量不等时适用 |

## 字母标记规则

先把「无显著差异」的指标对连成图，用**最大团覆盖**分配字母：
同一最大团内任意两指标无差异，共享一个字母；均值最高的团记 `a`，依次 `b`、`c`。
一个指标可属于多个团，因此会出现 `ab`、`abc`：

- `a` 与 `ab` 共享 `a` → **无显著差异**
- `a` 与 `b` 无共享字母 → **显著差异**

默认 Fishers_LSD 下，Tg-B1 组字母为 `b / b / ab / ab / a`，
其余三组的 5 个指标彼此无显著差异，均为 `a`；与平台卡片截图一致。

## 版式与设置

2×4 小图矩阵：每个分组占一行，左两幅为箱线图、右两幅为柱状图；
每幅小图横轴是该组的 5 个指标，顶部标字母。设置分七区：
图形颜色 / 图表设置 / 字母设置 / 标题设置 / 坐标轴设置 / 图例设置 / 图形大小。
导出 SVG / PNG / PDF / TIFF，另可导出字母标记 CSV。

## 实现说明与边界

- Tukey / Duncan / Games-Howell 用嵌入的学生化极差临界值表（k=2..8，df 插值，α=0.05）；
  Duncan 的 span 调整用正态分位近似，Scheffe 用不完全 beta 二分求 F 临界值。
- 与 R `agricolae::HSD.test` 的精确 p 可能有细小差异，正式报告请用 R 复核。
- 字母只回答「哪几组之间无显著差异」，不给出效应量；样本太小时容易全部标同一个字母。

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/matrixletter/matrixletter_core.js` | 五种多重比较 + 最大团字母 + 2×4 SVG |
| `webapp/static/assets/tool_matrixletter.js` | 四页签界面与七区图形设置 |
| `webapp/static/tools/matrixletter/demo1.csv` | 示例数据 |
| `webapp/app/chart_catalog.py` | 图库条目 `matrix_letter`（tool = matrixletter） |
| `scripts/matrix_letter_plot.py` | 离线四件套 + 字母标记 xlsx/csv |

依赖 `corrheat_core.js` 的 `CH.ibeta`，须先加载。
离线交付：`output/矩阵字母标识图/矩阵字母标识图.{png,pdf,svg,tif}`、
`字母标记结果.{xlsx,csv}`。
