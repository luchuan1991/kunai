# LASSO 回归（lasso）

卡片：科研作图 → 统计与模型 → LASSO 回归（`lasso`）→ `Pages.tool_lasso`

## 它做什么

λ 从大到小扫一遍，看哪些指标能挤进模型、挤进来时系数多大。三个视图共用一次拟合：

| 视图 | 回答什么 |
|---|---|
| 图1 系数路径 | 每个指标在哪个 λ 第一次离开 0；顶部数字是该 λ 下的非零个数（df） |
| 图2 交叉验证 | K 折平均 binomial deviance 随 log(λ) 的变化，误差线 ±1 SE，两条虚线是 λ.min / λ.1se |
| 图3 系数表 | 两个 λ 下的截距与系数（原始尺度），正红负蓝、0 灰 |

## 算法口径（与 glmnet 对齐）

- X 先标准化（`standardize=TRUE`），系数最后换算回原始单位；
- logistic 损失用 IRLS 的二阶近似做坐标下降，软阈值 `S(r, λn)` 收缩，warm start 沿路径传；
- λ 序列：`λ_max = max_j |x_j'(y−ȳ)|/n`，对数等距取 100 个；
- CV 误差 = 各折 binomial deviance 的均值，`se = sd/√K`；
- `λ.1se`：`cvm ≤ cvm[min] + se[min]` 范围内最大的 λ（模型最简单的一端）。

**与 glmnet 的三处差异**（写在说明页里，避免被当成 bug）：

1. 没有实现强规则（strong rule）加速，样本上万时会慢；
2. 交叉验证按结局分层分折（glmnet 默认随机分折），小样本下分层更稳；
3. λ_min 比例：`n > 2p` 取 `1e-3·λ_max`，否则 `1e-2`（glmnet 是 `1e-4 / 1e-2`）；
   路径在 df 达到 p 之后再截 10 个点位——再往小 λ 走只是把所有系数一起放大，
   横轴会被拉长一倍、左半边全是平线。

## 输入

一张表：首列样本 ID（只作展示）、第二列二分类结局（两个水平，取第二个为正类）、
其余列必须是数值指标。缺测值用该列中位数填补（填了几列会写在状态栏）。
字母型指标会直接报错并提示先转哑变量——LASSO 不认字符串。

## 性能

107 例 × 11 指标：路径 40 ms + 10 折 CV 40 ms，总共约 0.1 s。

## 已知限制

1. 高度相关的指标里 LASSO 只会随机留一个，另一个被判 0 不代表无关；
2. 系数为 0 = 「在这个 λ 下没进模型」，不等于与结局无关；
3. 结局不平衡时（本例 84:23）deviance 整体偏高，选 λ 要看曲线形状而不是绝对值；
4. 系数是偏效应，不能直接读成"升高 1 个单位，风险增加多少"——需要换算 OR 或做边际效应。

## 出处

- Tibshirani R. Regression shrinkage and selection via the lasso. *JRSS-B* 1996, 58(1):267–288.
- Friedman J, Hastie T, Tibshirani R. Regularization paths for generalized linear models via
  coordinate descent. *J Stat Softw* 2010, 33(1):1–22. PMID:20808728

## 验证

`node tools/_lasso_selftest.mjs`（示例 107×11，10 折，seed=20261124）：

- λ_max 处 df = 0（全部系数被压成 0），路径末端 df = 11；
- CV 曲线呈 U 形：左端 1.01、最低 0.978、右端 1.09；
- λ.min = 0.034（df=5，deviance 0.978）、λ.1se = 0.090（df=2，deviance 1.022），
  与"1se 更简单"的定义一致；
- 保留的指标 F / C 为正、G / K 为负，B 接近 0（0.016），符合 L1 逐条收缩的预期。

## 与旧版的关系

这个卡片原来走后端命令 `kunai_std.stats.penalized:penalized_regression`，只能出两张图、
没有 λ.min/1se 的系数表。现在改为前端工具页（`tool="lasso"`），入口位置不变，
后端命令仍保留在能力目录里，别处引用不受影响。
