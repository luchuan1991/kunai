# 列线图（Nomogram）

科研作图 → 统计与模型。**一张表**：time（年）/ status（1 死亡、0 存活）/ 若干预测因子。

前端真拟合 Cox 或 Logistic，把每个因子换算成 0–100 分，输出「得分轴 + 总分轴 + 生存概率轴」。

## 统计实现

| 环节 | 做法 |
|---|---|
| Cox 系数 | Newton–Raphson 最大化 Breslow 偏似然；变量先 z-score 标准化（否则 Hessian 条件数上千、第一步就溢出），步子用 line search 折半保对数似然单调上升；最后 β 除回标准差 |
| 基线风险 | Breslow 估计 H0(t)，S(t\|x) = exp(−H0(t)·exp(LP)) |
| Logistic | IRLS（标准化后拟合，截距按原始尺度还原） |
| 缺失 | 含缺失的行整行剔除（不做填补） |
| 时间单位 | 年 / 月（÷12）/ 天（÷365.25），统一换算成年 |

ties 用 Breslow（这份数据 time 基本唯一，与 Efron 差在小数点后第三位）。

## 得分换算（rms::nomogram 口径）

1. 变量 j 的效应范围 Δ_j = |β_j| × (样本内极差)
2. 最大 Δ 定为 100 分，其余按比例缩放 → **轴长 ∝ 该变量的重要性**
3. 总分与线性预测值：LP = LP_min + T/100 × Δ_max
4. 概率轴：把 P 反解成 LP 再换算到总分位置

β 为负的变量，刻度方向自动翻转（低风险取值在左、得分低），这是刻意的。

**概率轴上的数字是生存概率 S，不是死亡概率**：S=0.9 落在低分端、0.01 落在高分端（分数越高预后越差）。

## 参数

- **回归模型**：cox（要 time+status）/ logist（只要 status）
- **时间单位**：年/月/天，Cox 必填
- **预测变量名**：logist 自定义；cox 自动生成「1-year survival」
- **概率刻度**：默认 0.9,0.8,0.7,0.5,0.3,0.1,0.01，逗号分隔；删几个档位可避免右端拥挤
- **生存时间点**：默认 1,3,5（年），写一个就只出一条轴
- 图形：行距、标签/刻度字号、轴色线宽、宽高（高=0 按内容自适应）

## 边界（写进方法段）

- **EPV**：变量数 × 10 应 ≤ 事件数。本例 8 个因子 / 133 事件，EPV ≈ 16，勉强够；再塞变量就会过拟合。
- **分类变量按数值编码当连续项**（Grade 1–3、Stage 1–4）。若等级不等距，应先做哑变量再拟合，然后每个哑变量各占一条轴。
- **列线图只是模型的可视化**，可信度取决于模型：必须报 C-index 与校准曲线，理想做法是 bootstrap 内部验证后再画。
- 贡献极小的因子轴会很短、刻度挤在一起——本页对重叠刻度保留首尾、跳过中间，不放大轴长（否则「轴长 ∝ 重要性」就不成立）。

## 示例数据

`demo1.csv`：315 例 × 8 因子（riskScore / Age / Gender / Grade / Stage / T / M / N），133 事件。

本例 Cox 结果（Breslow）：riskScore β=0.233、Age 0.033、Gender −0.472、Grade 0.190、Stage 0.214、
T 0.177、M 0.447、N 0.144；总分上限 **176**；1 年生存率 0.9 对应 36 分、0.01 对应 98 分。
换 Logistic 后 riskScore β=0.415、总分上限 151，Risk 轴 0.1 在 19 分、0.9 在 59 分。

## 实现

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/nomogram/nomogram_core.js` | 解析 / Cox / Logistic / 列线图换算 / SVG |
| `webapp/static/assets/tool_nomogram.js` | 四页签：参数选择、上传数据、刻度设置、说明 |
| `webapp/app/chart_catalog.py` | 图库条目 `nomogram`（cat = model，tool = nomogram） |

## 方法学出处

- Iasonos A, Schrag D, Raj GV, Panageas KS. How to build and interpret a nomogram for cancer prognosis. *J Clin Oncol* 2008;26:1364–70.
- Harrell FE. *Regression Modeling Strategies*（rms::nomogram 的得分口径）。
- Breslow NE. Covariance analysis of censored survival data. *Biometrics* 1974;30:89–99.
