# 时间序列曲线图（time_series_plot）

宽表（时刻 × 样本）+ 分组表（样本 → 组）→ 彩色组均值曲线 + 黑色均值 ± s.e.m 填充带 +
末端时刻两组差异 P 值。

## 数据

- **数据一**：首行样本 ID（`PV_Mouse1`…），首列时刻点（0、0.5、1 … 180），格子为数值。
  时刻可以不等间隔；缺值留空。
- **数据二**：两列，样本名 + 组名。样本名要和宽表首行对得上，只允许两组、每组 ≥ 2 个样本。
  表头行、对不上的行会被自动跳过。

示例数据是 Nature《Periportal macrophages protect against commensal-driven liver
inflammation》Fig 1d 的 Control 组原始数据：14 只 PV + 14 只 CV 小鼠，0–180 min 每 0.5 min
一个时刻，共 361 个时刻点。

## 算法

| 参数 | 行为 |
|---|---|
| `wilcox_test` + 配对 | Wilcoxon 符号秩；无结时用 DP 卷积枚举精确分布（与 R `wilcox.test(exact=TRUE)`、SciPy `method='exact'` 一致），有结时退正态近似（含连续性校正） |
| `wilcox_test` + 独立 | Mann-Whitney U；无结时用子集和 DP 精确分布，有结时退正态近似 |
| `t_test` + 配对 | 配对 t |
| `t_test` + 独立 | Welch t |

误差带默认 `s.e.m. = SD/√n`；P 值只取最后一个时刻，4 位小数显示。

## 示例数据的结果

| 检验（180 min） | P |
|---|---|
| 配对 Wilcoxon 符号秩（精确） | 2.441406e-04 → 显示 **0.0002** |
| 配对 t | 2.188e-05 |
| 独立 Mann-Whitney U（精确） | 1.060e-02 |
| Welch t | 1.481e-02 |

平台卡片默认值是 `wilcox_test` + 配对，得到 0.0002，与原文 Fig 1d 一致。
卡片文案写的是「配对双侧 Mann-Whitney U」——Mann-Whitney U 本身是独立样本检验，
配对以后实际算的是符号秩，这里按平台的下拉默认值实现。

## 版式

- y 轴按数据自动取整：本例数据带 6.91–34.91 → 5–35，主刻度 5。
- x 轴刻度间隔取 1/2/2.5/3/5×10^k 中最接近的整齐值（本例 30）。
- 图例在绘图区右侧外，竖排。
