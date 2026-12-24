---
name: kunai-spectra-line
description: 光谱化学计量学能力线的选型与避坑：SG/SNV/MSC/去趋势预处理、PLSR（NIPALS）定量与 VIP 变量筛选、CIELAB 色度与色差。触发词：光谱、近红外、拉曼、红外、预处理、SG 平滑、SNV、MSC、去趋势、基线漂移、PLSR、偏最小二乘、NIPALS、VIP、定量模型、含量预测、掺伪鉴别、色度、CIELAB、Lab、色差、ΔE、饮片颜色。
category: kunai-line
line: spectra
version: 1.0.0
disable-model-invocation: false
---

# kunai-spectra-line — 光谱能力线

这条线只有 3 个命令：`pretreat` `plsr` `color`。完整子命令与参数：`kunai-std spectra --help`，registry 是唯一真相。
定位是"光谱矩阵 + 参考值 → 定量模型"这一条链，以及中药粉末/饮片的颜色质控。

## 命令怎么敲（registry ≠ CLI）

`registry`（`kunai_std/core/registry.py`）登记的是**能力清单**，是唯一真相；
但 **CLI 只暴露其中一部分子命令**，个别能力的 CLI 名字还与 registry 不同。
照 registry 名直接敲 `kunai-std spectra <名字>` **可能报未知命令**。

正确的做法：

1. **先看 CLI 实际有什么**：`kunai-std spectra --help`（这是命令名的唯一权威）
2. **CLI 里没有的能力走 Python API**：
   ```python
   import kunai_std as ks
   ks.spectra.<函数名>(...)      # 函数名见 registry 的 entry 字段
   ```
3. **不确定就走智能体**：让 `kunai-std agent plan "<你的问题>"` 给出建议工具。

本技能正文里用到的命令名取自 registry，**敲之前先在 `--help` 里确认一次**。

## 选型决策树

| 场景 | 命令 | 备注 |
|---|---|---|
| 光谱预处理 | `pretreat --matrix 光谱.csv --steps sg,snv` | `--steps` 默认 `sg,snv`，按给定顺序依次作用 |
| 含量 / 掺伪定量 | `plsr --matrix 光谱.csv --y 参考值.csv --n-comp 5` | 参考值 CSV **取最后一列** |
| 颜色质控 | `color --rgb 255,255,255,0,0,0` | 3 的倍数个数值，可一次传多组 |

## 每条命令实际做了什么

- **预处理**有四个 token：`sg`（Savitzky-Golay，window 默认 11、poly 3、deriv 0；window 为偶数自动 +1，window ≤ poly 直接报错）、
  `snv`（逐条减均值除标准差）、`msc`（对参考光谱做一元回归校正，默认参考是全体均值）、
  `detrend`（线性去趋势，去基线漂移）。`--steps` 里的顺序就是执行顺序。
- **PLSR** 用 NIPALS 迭代，默认 5 个成分，成分数会被截到 `min(n_comp, 变量数, 样本数−1)`；
  返回回归系数、截距、得分、载荷、VIP、R²、RMSE。VIP 筛选默认阈值 1.0，报告只列前 50 个变量。
- **色度**是 sRGB(0–255) → CIELAB（D65），输出每组的 L/a/b 与均值。ΔE 走 CIE76，ΔE<1 肉眼难辨、>5 明显差异 ——
  **命令行 `color` 只出 Lab 表，ΔE 要在 Python 侧自己调 `ks.spectra.delta_e(lab1, lab2)`。**

## 红线（违反会让结果不可复现）

1. **预处理顺序与参数必须写进论文。** 默认是 `sg,snv`；把 snv 放到 sg 前面、或再加一步 `detrend`，得到的不是同一个结果。
   模块文档给的经验顺序是：原始 → SG 平滑/求导 → SNV 或 MSC → 中心化 → PLSR。
2. **`plsr` 报的 R² 是建模集拟合优度，不是外部验证。** 这条线没有内建交叉验证，也没有验证集切分；
   R²>0.99 不等于模型可用。方法学必须写明外部验证集独立采样、不能与建模集同批。
3. **成分数不要硬设。** 样本少或变量少时会被自动截断，实际成分数看 `metrics.json` 的 `n_comp`，不是命令行给的值。
4. **不传波长轴时，VIP 表的"波长"列是变量序号（0,1,2…），不是真实波数。** 报告里要写真实波长，必须在 Python 侧
   用 `vip_select(model, wav=...)` 传入波数轴。
5. **缺 MIR 光谱库与自动寻峰**（`docs/PARITY_KUNAI.md` 明确未迁）。谱峰归属、峰面积积分、谱库检索都要另找工具，
   这条线只做全谱建模。
6. **色度跨设备不可比。** CIELAB 假设标准 sRGB 与 D65；相机、光源不标定就没有可比性。

## 数值验证记录（README §5.8 / `tests/test_lines.py`）

- PLSR：README §5.8 记 R²>0.99；`tests/test_lines.py` 的断言是 R²>0.95（50×120 矩阵、噪声 0.05、4 个成分）。
- 白色 (255,255,255) → L≈100，黑色 (0,0,0) → L≈0。
- SNV 后单条光谱均值 0、标准差 1（`ddof=1`）。
- VIP 向量长度等于变量数。

## 依赖

只用 numpy / scipy（`savgol_filter`、`lstsq`）与 matplotlib 出图，不引入 sklearn / pyopls。
README §5.8 记：整条线零重依赖。

## 什么时候不该用这条线

- 要自动寻峰、谱库检索、MIR 库 → 未迁，走外部工具。
- 要 PLS-DA 判别、模型选择、交叉验证 → 本线只有 PLSR 回归；自己切验证集，或把 VIP 筛出的变量回 `ml` 线做分类。
- 要颜色的**稳定性**评价（重复测量、ICC） → `color` 只给单次测量值，重复性与 ICC 回 `stats` 线。
- **血透通路研究**：这条线与通路影像、临床数据没有直接接口；只有在做中药饮片 / 制剂的质量控制时才相关。

## 产出

每次运行落 `runs/<run_id>/`：`pretreat` 出 `preview` 表（预处理后前 20 个变量）+ `spectra.png`；
`plsr` 出 `vip` 表（前 50）+ `plsr_pred.png`（实测-预测散点）+ `r2` / `rmse` / `n_comp`；
`color` 出 `lab` 表 + `mean_L` / `mean_a` / `mean_b`。另有 `metrics.json` 与 `summary.md`。
