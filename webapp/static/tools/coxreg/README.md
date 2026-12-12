# COX 比例风险回归（Cox proportional hazards）

科研作图 → 统计与模型。**一张表**：生存时间列 + 结局列（0/1）+ 若干因子。

一条链跑完：单因素 → 多因素 → 三线表 + 森林图 → PH 检验 → VIF。

## 统计实现

| 环节 | 做法 |
|---|---|
| 系数 | Cox 偏似然 Newton–Raphson（Breslow ties），变量 z-score 标准化 + line search 步长折半 |
| 方差 | 信息矩阵 (−H) 求逆，再按 sd 缩回原始尺度；S.E = √var |
| 检验 | Z = β/S.E，双尾 p 用正态上尾（|z|>6 走渐近展开，避免浮点吃掉极小 p） |
| HR | exp(β)，95%CI = exp(β ± 1.96·SE) |
| 参照水平 | **数据中首次出现的水平**（与平台一致：FeMale、Grade 的 2、Stage 的 S3） |
| 类型判定 | 字符列 → 分类；数值列唯一值 ≤5 → 分类；否则连续 |
| VIF | 用「其余协变量线性回归」的 R² 近似（连续变量上与 car::vif 一致，哑变量略有出入） |
| PH 检验 | Schoenfeld 残差与事件时间的相关，相关系数做 t 检验（严格做法请用 R `cox.zph()`） |
| 逐步回归 | AIC/BIC 贪心搜索（双向/向前/向后），结果与 R `step()` 基本一致 |

## 五个视图

- **单因素**：每个变量单独建模，右侧森林图
- **多因素**：全部变量同时入模，校正彼此
- **单因素 + 多因素**：两套列并排（列宽自动压到 0.82，避免整表被缩放）
- **PH 检验**：rho / chi / P，p<0.05 提示违反比例风险
- **共线性（VIF）**：VIF>10 严重、5–10 中度、<5 可接受

## 参数

- 生存结局 / 生存时间 / 暴露因素（必选）+ 协变量（多选复选框）
- **连续变量转分类**：`Age:38,50`（自定义切点）、`Weight:median`（中位数）、`Tall:quartile`（四分位）
- **按 P 值筛选**：填 0.05 只保留多因素 P<0.05 的变量
- **逐步回归**：不选 / 双向 / 向前 / 向后，准则 AIC 或 BIC
- 小数位、行高、森林图开关、配色

## 本数据的结果

`demo1.csv`：315 例、133 事件（42.2%），5 个变量 + Weight/Tall。

多因素（5 变量）：Gender Male 0.44（HR 1.55, 1.06–2.28）、smoking yes 0.94（2.55, 1.22–5.33）、
Age 0.03（1.03, 1.01–1.05）、Grade 与 Stage 各水平均不显著。VIF 全部 <1.6，PH 检验里 Gender/Grade 的 p<0.001。

**注意：与平台上那张示例图的数值不同，方向甚至相反**（平台图里 Male 的 HR 是 0.51）。
原因是本数据的 Male 事件率 48% 明显高于 FeMale 32%，所以 Male 的风险比大于 1 才是对的。
不要为了贴合示例图去改符号。

## 边界

- **PH 假设**：本页的检验是近似（残差与时间秩相关），只作初筛；正式报告用 `cox.zph()` 的全局与逐变量检验。
  违反时 HR 只能解释为「随访期内的平均效应」，可考虑时依系数、分层 Cox 或 RMST。
- **EPV**：事件数 / 变量数 ≥ 10。本例 133/7 ≈ 19，够用；再塞变量就会过拟合。
- **参照水平**影响系数方向与解释，方法段必须写。
- 逐步回归会夸大模型的表观性能，筛选后必须重新做内部验证。
- 多重比较：多因素表里 9 个系数都没校正，P 值只作参考。

## 实现

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/coxreg/coxreg_core.js` | 解析 / Cox / 三线表 + 森林图 / VIF / PH / 逐步回归 |
| `webapp/static/assets/tool_coxreg.js` | 五页签 + 五视图切换 |
| `webapp/app/chart_catalog.py` | 图库条目 `cox_reg`（cat = model，tool = coxreg） |

## 方法学出处

- Cox DR. Regression models and life-tables. *J R Stat Soc B* 1972;34:187–220.
- Grambsch PM, Therneau TM. Proportional hazards tests and diagnostics based on weighted residuals. *Biometrika* 1994;81:515–26.
- Breslow NE. Covariance analysis of censored survival data. *Biometrics* 1974;30:89–99.
