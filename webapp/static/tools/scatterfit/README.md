# 多组散点拟合曲线（scatter_multi_fit / tool_scatterfit）

入口：`#/figure/scatter_multi_fit`（科研作图 → 关系与矩阵 → 多组散点拟合曲线）
注册：`app/chart_catalog.py` 的 `C("scatter_multi_fit", ..., "relation", ...)`，tool = `scatterfit`

## 1. 输入

长表三列：`组别 / X / Y`，每行一个样本，组别相同的行属同一组。

- 只有两列数值时按「单组」处理；
- 缺值行（空、`NA`、`-`）剔除并在提示里计数；
- 组名可以是数字（4/5/6/7/8）——判据是「取值种类少 + 每个取值重复多次」，不是「首列是不是文字」。

## 2. 计算口径

| 项目 | 做法 |
|---|---|
| Pearson | 线性相关，p 用 t 双尾、df = n−2 |
| Spearman | 平均秩（处理 ties）后做 Pearson，p 同上 |
| Kendall | tau-b（处理 ties），p 用正态近似 |
| 拟合 | 1..N 次多项式逐个试，按 **BIC = n·ln(RSS/n) + k·ln(n)** 取最小者 |
| 曲线 | 每组在自己的 x 范围上取 101 个点，不外推 |

拟合前把 x 标准化再解正规方程：x 量级跨几个数量级时，直接对原始 x 求 5 次幂会让范德蒙矩阵条件数爆掉。

## 3. 输出

- 每组的点（半透明圆）、拟合曲线（粗线）、右侧「线 + 点」图例；
- 左上角标注框：表头 `Pearson's correlation`（随方法变），下面每行 `R=0.89, p=1.3e-14`，颜色跟组走；
- 导出 SVG / PNG / PDF / TIFF；
- 「导出 r / p / 阶数」CSV：group, n, method, r, p, poly_degree, fit_r2, x_min, x_max。

## 4. 实测

用户数据（`data/regression/多组散点拟合曲线.xlsx`，Condition1/2/3，210 样本）：

| 组 | n | Pearson r | p | Spearman ρ | Kendall τ | BIC 选阶 | R² |
|---|---|---|---|---|---|---|---|
| Condition1 | 75 | 0.1235 | 0.291 | 0.1406 | 0.0955 | 1 | 0.015 |
| Condition2 | 69 | −0.0113 | 0.927 | −0.0016 | −0.0026 | 1 | 0.000 |
| Condition3 | 66 | 0.0390 | 0.756 | 0.0121 | 0.0201 | 1 | 0.002 |

三组都没有可检出的相关（p 全大于 0.29），图上三条线几乎水平——是数据本身的样子。
r / p 与 `scipy.stats.pearsonr / spearmanr / kendalltau` 逐位一致。

参考示例（`demo_ref.json`，5 组 200 点，按截图的量级造）：r 0.77–0.89，p 1e-8 – 1e-14，
BIC 对第 8 组选出 2 次、其余 1 次，用来验证「强相关时标注与线型是否正确」。

## 5. 已知近似

- Kendall 的 p 用正态近似；R 在 n<50 且无 ties 时用精确分布，强相关时本页 p 会偏小；
- 拟合曲线没有置信带，也不能外推；它只是把点云趋势描出来，不是预测模型；
- 多组即多次检验，未做多重比较校正。
