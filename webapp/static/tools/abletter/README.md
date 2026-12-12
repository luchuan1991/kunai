# abcd 字母标识差异箱线图（Boxplot with compact letters）

科研作图 → 基础分析。宽表多组比较 + 紧凑字母箱线图，示例来自 Nature Genetics 玉米木质部菌群数据。

## 输入

首行是分组名（BS、RS、RE、VE、SE、LE、P），其后每行是一个物质在各组的观测值。
第二行不能为空；至少 3 组，每组至少 2 个非空值。缺失留空即可，不参与该组统计。

## 参数

**算法（6 种组合）**

| 组合 | 说明 |
|---|---|
| ANOVA+Fishers LSD | 默认，最宽松；方差齐性、残差正态 |
| ANOVA+Tukeys HSD | 控制整体错误率，等方差 |
| ANOVA+Duncan | 按跨度调整 α 的多重极差 |
| ANOVA+scheffe | 最保守，任意对比 |
| Welch's ANOVA+Games Howell | 方差不齐或样本量不等 |
| Kruskal-Wallis+Dunn | 非参数，非正态 / 有序数据 |

**P 值校正（6 种）**：holm / bonferroni / hochberg / BH / BY / none（默认）。
组数多时建议至少用 BH，避免多重检验假阳性累积。

## 字母规则

含相同字母的组无显著差异；完全不同才显著。`a` 与 `ab` 共享 `a`，不显著；`a` 与 `bc` 无共享字母，显著。
字母由「无显著差异图」的最大团覆盖生成，`a` 给均值最高的组。

示例（ANOVA+Fishers LSD，无校正）：BS=d、RS=c、RE=b、VE=a、SE=d、LE=f、P=e，
总体 F=216.215，p=1.391e−173；与卡片截图一致。

## 图形设置

七区：图形颜色 / 图表设置 / 标题设置 / 坐标轴设置 / 标签设置 / 图例设置 / 图形大小。
箱线图叠加抖动散点，可改箱体宽度、散点大小与抖动量。导出 SVG / PNG / PDF / TIFF，
另可导出字母与两两比较 CSV。

## 实现与边界

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/abletter/abletter_core.js` | 6 种组合、6 种校正、最大团字母、SVG 箱线图 |
| `webapp/static/assets/tool_abletter.js` | 四页签界面与七区图形设置 |
| `webapp/static/tools/abletter/demo1.csv` | 示例宽表 |
| `webapp/app/chart_catalog.py` | 图库条目 `abcd_box`（tool = abletter） |
| `scripts/abcd_boxplot.py` | 离线四件套 + 多重比较表 |

依赖 `corrheat_core.js` 的 `CH.ibeta` / `CH.normSF`。
离线交付：`output/abcd字母标识差异箱线图/abcd字母标识差异箱线图.{png,pdf,svg,tif}`、
`多重比较结果.{xlsx,csv}`。

- Tukey / Duncan / Games-Howell 用嵌入的学生化极差临界值表按自由度插值；Duncan 的 span 调整作正态近似。
- Dunn 用 Mann-Whitney 正态近似（ties 校正）。与 R `agricolae` 的精确 p 可能有细小差异，正式报告请用 R 复核。
- 字母只说明显著性分组，不给出效应量；样本太少时检验效能低，容易全部标同一个字母。
