---
name: kunai-longitudinal-line
description: 纵向数据能力线（4 个命令）的选型与避坑：线性混合模型 LMM、聚类稳健 GEE、轨迹亚组 k-means、中断时间序列 ITS。触发词：纵向数据、重复测量、混合模型、LMM、随机截距、随机斜率、GEE、聚类稳健标准误、总体平均、组内相关、ICC、轨迹分析、轨迹亚组、轨迹分组、中断时间序列、ITS、政策干预前后、水平变化、斜率变化、长表、随访多次测量、多中心、中心效应、边际 R2、条件 R2、衰减偏倚。
category: kunai-line
line: longitudinal
version: 1.0.0
disable-model-invocation: false
---

# kunai-longitudinal-line — 纵向数据能力线

完整子命令与参数：`kunai-std longitudinal --help`。不要手抄命令清单，registry 是唯一真相。
registry 登记 4 个能力：`lmm`（线性混合模型，EM，随机截距/斜率）、`gee`（总体平均模型 + 聚类稳健 SE）、
`trajectory`（轨迹亚组，截距+斜率 k-means）、`its`（中断时间序列，水平/斜率变化）。CLI 子命令同名。

## 命令怎么敲（registry ≠ CLI）

`registry`（`kunai_std/core/registry.py`）登记的是**能力清单**，是唯一真相；
但 **CLI 只暴露其中一部分子命令**，个别能力的 CLI 名字还与 registry 不同。
照 registry 名直接敲 `kunai-std longitudinal <名字>` **可能报未知命令**。

正确的做法：

1. **先看 CLI 实际有什么**：`kunai-std longitudinal --help`（这是命令名的唯一权威）
2. **CLI 里没有的能力走 Python API**：
   ```python
   import kunai_std as ks
   ks.longitudinal.<函数名>(...)      # 函数名见 registry 的 entry 字段
   ```
3. **不确定就走智能体**：让 `kunai-std agent plan "<你的问题>"` 给出建议工具。

本技能正文里用到的命令名取自 registry，**敲之前先在 `--help` 里确认一次**。

## 先分清两个 LMM 入口

| 想要什么 | 走哪个 |
|---|---|
| 只要固定效应 β/SE/P + 随机效应方差，零 R 依赖 | 本线 `lmm`（EM，numpy/scipy） |
| 要 ICC、边际 R²、条件 R²、随机效应 LRT、REML、Kenward-Roger 自由度 | `stats mixed`（有 R 时走 lme4/lmerTest） |

本线 `lmm` **不输出 ICC、不输出 R²、不做 LRT、不做 REML**。审稿人问"组内相关多大""模型解释了多少变异"时，
本线答不上来，必须补 `stats mixed`。

## 数据形态：全部要长表

四个命令都吃**长表**（一行一次观测），不是宽表（一行一人多列）。

| 命令 | 必需列 | 备注 |
|---|---|---|
| `lmm` | `--y` `--time` `--subject` | 分类协变量自动哑变量，参考水平取排序首个 |
| `gee` | `--y` `--subject` `--time` | `--time` 被当作协变量放进去，**必须给**，缺了会取列失败 |
| `trajectory` | `--y` `--time` `--subject` | 每人至少 2 次观测，否则该个体被丢弃 |
| `its` | `--y` `--time` `--intervention-time` | 单组时间序列，**不需要 subject** |

`its` 的 `--intervention-time` CLI 默认 0.0，等于把干预点设在最早时刻，**必须显式传**。

## 决策树

| 场景 | 用什么 | 别用 |
|---|---|---|
| 连续结局 + 重复测量，要个体特异的基线/斜率 | `lmm` | 普通 `stats linear`（观察不独立，SE 偏小、P 偏乐观） |
| 只关心总体平均效应，不想指定随机结构 | `gee` | `lmm`（要报个体随机效应时 GEE 给不了） |
| 找 responder / non-responder 亚组 | `trajectory` | 只看基线分组（丢掉轨迹信息） |
| 政策/流程干预前后的单组变化 | `its` | 前后两段各算均数比较（丢掉趋势，水平变化会被趋势污染） |
| 要组数依据（BIC/AvePP/后验概率） | `stats trajectory`（LCGA） | 本线 `trajectory`（k-means 答不出"为什么是 3 组"） |

## 红线（违反会直接导致返修或结论错误）

1. **LMM 与 GEE 按问题选，不按哪个结果好看选。** LMM 回答"个体基线/斜率不同"（个体特异性），
   GEE 回答"总体平均效应是多少"（population-averaged）。同一个 β 两者数值常常不同，
   报告时必须写清用的是哪一种，混着比会被抓。
2. **GEE 只有 working independence。** 点估计与 `statsmodels GEE(cov_struct=Independence())` 相同，
   SE 用夹心估计 + 小样本 G/(G−1) 修正。**没有 exchangeable / AR(1) 相关结构**，
   强时间自相关的数据用它会低估 SE。
3. **ICC 与 R² 别混。** ICC = τ²/(τ²+σ²) 是组内相关；边际 R² 只算固定效应，条件 R² 算固定+随机效应。
   本线 `lmm` 两者都不给，只给随机效应方差矩阵 `G` 与残差方差 `sigma2` —— 要 ICC/R² 走 `stats mixed`。
4. **随机斜率不是默认安全。** `lmm` 默认 `random_slope=True`（CLI 用 `--random-intercept` 关掉）。
   每人只有 2–3 次测量时随机斜率会过度参数化，EM 给出边界解；关掉随机斜率再比一次。
5. **`trajectory` 的 k 是你定的，不是数据定的。** k-means 不给 BIC、不给 AvePP、不给后验分组概率，
   有效个体数 < k 直接报错。分组数必须结合临床可解释性说明，别写"按 BIC 选的"。
6. **`its` 的两个数要一起报。** `level_change`（干预后瞬时水平变化）与 `slope_change`（斜率变化）
   相加才是干预后的总趋势（`post_slope` = 干预前斜率 + 斜率变化）。只报水平变化会漏掉趋势反转。
7. **`its` 是普通 OLS，没有聚类稳健 SE、没有季节项、没有自相关校正。** 多中心、有明显季节波动或
   强自相关的序列用它，区间会偏窄。
8. **不要用这四个命令处理二分类/计数结局的重复测量。** 本线只有高斯线性模型，GLMM 需 R。

## 数值验证（`tests/test_lines.py`，README §5.8）

- LMM / GEE 斜率均还原真值 1.5（150 人 × 5 次观测，容差 0.15）；LMM 正确识别 150 个个体。
- ITS 还原水平变化 5.0（容差 0.8）、斜率变化 0.5（容差 0.15），干预点 150/300。
- `trajectory` 在两组斜率真值 0.5 vs 3.0 的数据上，分组后组间斜率差 > 1.5。

## 依赖

registry 声明：`lmm`/`gee` 需 `scipy`，`trajectory`/`its` 无额外依赖。
**不引入 statsmodels**（本库自实现混合模型与夹心 SE），也不需要 lifelines/sklearn。

## 什么时候不该用这条线

- 非高斯结局的重复测量（GLMM）、Satterthwaite/KR 自由度 → R（`r_advanced` 可调）。
- 带随机斜率的 GBTM（组内还要随机效应）→ R `traj`/`lcmm`；本库给 LCGA（`stats trajectory`）。
- 要 ICC / 边际与条件 R² / 随机效应 LRT → `stats mixed`。
- 时间序列**预测**（ARIMA/Prophet）→ 本库只有 ITS 的因果解释，没有预测模型，用外部工具。
- 只有单时点数据 → 回 `stats` 线。

## 产出

每次运行落 `runs/<run_id>/`：`tables/*.csv`（utf-8-sig）、`figures/*.png`（300 dpi）、
`metrics.json`（含 n、subjects/clusters、随机方差）、`summary.md`。
`lmm` 出 `fixed_effects` 表（β/SE/z/P）；`gee` 出 `coefficients`（β/稳健SE/P）；
`trajectory` 出 `summary` + `assignments`（每人的截距、斜率、分组）；`its` 出四项指标表。
重跑不覆盖旧结果，run_id 带时间戳。
