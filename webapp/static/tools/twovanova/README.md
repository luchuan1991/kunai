# 双因素方差分析（Two-way ANOVA）

科研作图 → 统计与模型。这张卡输出**表格**而不是图形。

## 输入

| 位置 | 内容 |
|---|---|
| 首行 | 列名：因子1、因子2、因变量 |
| 第一列 | 分组自变量 A（如 Group：A / B） |
| 第二列 | 分组自变量 B（如 Time：1–11） |
| 第三列 | 数值因变量 |
| 缺失 | 整行跳过，状态栏报告行号 |

支持**不平衡设计**（各组合重复数不同）。三行以上即可提交，但每个因子至少要 2 个水平。

## 参数

「是否进行交互检验」：默认是。

- **是**：拟合 A + B + A:B，同时检验主效应与交互效应，残差自由度 n − rank(X)。
- **否**：只拟合 A + B，残差自由度更大；适用于交互项明显不显著、或每格重复数很少的情形。

## 统计口径

固定效应 OLS + **Type II 平方和**，与 `statsmodels.anova_lm(typ=2)` 一致；
平衡设计下与 R `aov()` 的 Type I / III 结果相同。

```
SS_A  = SSE(B)     − SSE(A+B)
SS_B  = SSE(A)     − SSE(A+B)
SS_AB = SSE(A+B)   − SSE(A+B+A:B)
MS    = SS / df
F     = MS_effect / MS_residual
p     = P(F_df1,df2 > F) = I_{df2/(df2+df1·F)}(df2/2, df1/2)
η²    = SS_effect / SS_total
```

显著性标记：`p<0.001 ****`、`<0.01 **`、`<0.05 *`，否则 `ns`。

## 输出

| 列 | 含义 |
|---|---|
| 变异来源 | 因子 A、因子 B、交互项、残差 |
| df | 自由度 |
| SS 平方和 | Type II 平方和 |
| MS 均方 | SS / df |
| F | 效应均方 / 残差均方 |
| P 值 | 右尾 F 分布概率 |
| 显著性 | 星号档位 |
| η² | 该效应解释的变异占比 |

页面提供「导出表格」(CSV) 与「复制表格」(TSV，可直接粘到 Excel/Word)。
页头的 SVG/PNG/PDF/TIFF 按钮对本卡隐藏，因为输出不是图形。

## 示例数据

`demo1.csv`：Group（A/B）× Time（1–11）× 5 重复 = 110 行，因变量 Value。

| 模型 | R² | 结果 |
|---|---|---|
| 含交互 | 0.8871 | Group p=0.7366 ns；Time p=3.26e−37 ****；交互 p=0.9309 ns |
| 无交互 | 0.8816 | Group p=0.7287 ns；Time p=6.98e−41 **** |

结论：不同时间点的测量值差异极显著；两组之间、以及组别随时间的变化趋势均无显著差异。

## 实现

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/twovanova/twovanova_core.js` | 解析、设计矩阵、OLS、Type II SS、F 检验、CSV |
| `webapp/static/assets/tool_twovanova.js` | 三页签界面与表格渲染 |
| `webapp/static/tools/twovanova/demo1.csv` | 示例数据 |
| `webapp/app/chart_catalog.py` | 图库条目 `two_way_anova`（tool = twovanova） |
| `scripts/two_way_anova.py` | 离线出表：xlsx（3 工作表）+ 两张 CSV |

依赖：`corrheat_core.js` 的 `CH.ibeta`（不完全 beta 函数算 F 分布尾概率），须先加载。

## 前提与边界

- 各单元近似正态、方差齐性、观测独立。
- **重复测量设计不适用**普通双因素 ANOVA；同一个体在多个时间点的数据应使用重复测量 ANOVA 或混合效应模型。
- 空单元格（某组合无重复）时交互列共线，核心用 Gram-Schmidt 自动剔除，此时交互项 df 会小于 (a−1)(b−1)。
- p 大不等于没有作用，只说明当前样本证据不足；报告时同时给 η² 与均值±SD 更稳妥。

## 方法学出处

Fisher RA《The Design of Experiments》(1935)；statsmodels `anova_lm(typ=2)`；
R `stats::aov`。Type II 平方和定义见 Venables & Ripley《Modern Applied Statistics with S》。
