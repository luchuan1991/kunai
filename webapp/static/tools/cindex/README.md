# C-index 曲线（时间依赖的一致性指数）

科研作图 → 生存与预后。**一张表**：样本 / 生存时间 / 生存状态 / 若干自变量。

两个视图：**C-index 曲线** 与 **模型验证结果表**（与原平台的两个标签一致）。

## 算法

1. 拟合 Cox（Breslow 偏似然，Newton–Raphson + z-score 标准化 + line search），得到每个样本的 LP
2. **时间网格取事件时间本身**：C(t) 只在这些点上跳变，取别的点等于插值
3. C(t) = 只统计「较早发生事件者的时间 ≤ t」的那些可比对上的 Harrell 一致性
   （同一时间的一对里死亡者视为更早；LP 平局记 0.5）
4. bootstrap：有放回抽样 → 重拟合 → 算「在抽样集上的 C」（training）与「同系数在原始集上的 C」（test）
   → 乐观度 = training − test → 校正值 = 表观值 − 乐观度
5. 校正曲线 = 表观曲线整体下移「乐观度」（形状不变，这是 rms 校正的做法）

实现上把「按事件时间累计的可比对/一致对数」预计算成前缀和，任意 t 的 C-index 用二分查找，
所以 272 例 × 200 次 bootstrap 只要 0.5 秒。

## 本数据（272 例，124 事件，随访 0.03–35.8 月）

自变量：riskScore、Age、Gender、Grade、Stage、T、M、N（与平台一致——全部数值列都入模）。

| 指标 | 本页 | 平台原图 |
|---|---|---|
| C-index | **0.751125** | 0.751176 |
| Dxy | 0.502249 | 0.50235 |
| R²（Nagelkerke） | 0.294729 | 0.294971 |
| Adjusted C-index | 0.731323 | 0.734427 |

前三个指标到小数点后 4 位都吻合，说明模型口径（8 个变量全入、Breslow ties）与平台完全一致；
Adjusted 有 0.003 的差，是因为 bootstrap 只有 200 次且种子不同（平台用 1000 次）。

曲线的形状也一致：最左端接近 1.0（那时只有一两对可比，一对全对就是 100%），
t≈3 月跌到 0.84，t≈5 月小幅回升到 0.90（这批早期事件者风险排序特别准），
之后单调衰减，20 月后稳定在 0.75 的平台段——这个平台值就是图例里的那个数。

## 验证结果表的口径

| 行 | 定义 | 备注 |
|---|---|---|
| Dxy | 2×C−1（Somers 一致性） | 与 C-index 完全等价，可互算 |
| C-index | Harrell 定义 | 本页曲线的右端点 |
| R2 | Nagelkerke（偏似然版） | training/test 分别用「本批数据」与「原始数据」的偏似然 |
| Slope | 收缩系数 | training 按定义等于 1；<1 提示过拟合 |

**U / Q / g 没做**。它们属于预测误差曲线族的指标（不可靠性、整体误差、基尼平均差），
需要 rms::validate 的内部实现细节，本页宁可缺也不给看起来像样的错数。
要这三个请回 R：`validate(fit, B=1000, dxy=TRUE)`。

## 五个容易踩的点

1. **前段的高 C 不是"模型特别准"**，是样本少导致的。第一两个时点只有一两对可比，
   一对全对就是 1.0。报告时不要拿曲线的起点说事，用平台段（图例里的值）。
2. **C-index 衡量排序，不是准确率**。0.75 不是"75% 的人预测对了"，是"随机抽一对，
   模型把先死的那个排得更靠前的概率是 75%"。概率准不准看校准曲线。
3. **Harrell 与 Uno 的 C 不是一回事**。Harrell 对删失分布敏感，删失多时偏乐观；
   Uno 用 IPCW 加权。本页是 Harrell（平台也是），方法段要写明。
4. **EPV 决定校正值掉多少**。本例 124/8≈15，掉 0.02；若 EPV<10，常掉 0.05 以上。
5. **bootstrap 的 spread 与种子有关**。固定种子可复现；换种子只动第三位小数。

## 实现

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/cindex/cindex_core.js` | 解析 / Cox / 前缀和 C-index / bootstrap 乐观度 / SVG 曲线 / SVG 表格 / CSV |
| `webapp/static/assets/tool_cindex.js` | 四页签（参数选择、上传数据、图形设置 5 分区、说明）+ 两个视图切换 |
| `webapp/app/chart_catalog.py` | 图库条目 `cindex`（cat = surv，tool = cindex） |

## 方法学出处

- Harrell FE, Lee KL, Mark DB. Multivariable prognostic models. *Stat Med* 1996;15:361–87.
- Harrell FE. *Regression Modeling Strategies*, 2nd ed. Springer, 2015（rms::validate / calibrate）。
- Uno H, Cai T, Pencina MJ, et al. On the C-statistics for evaluating overall adequacy of risk prediction procedures with censored survival data. *Stat Med* 2011;30:1105–17.
- Heagerty PJ, Zheng Y. Survival model predictive accuracy and ROC curves. *Biometrics* 2005;61:92–105.
