---
name: kunai-tcm-line
description: 中医客观化能力线的选型与避坑：舌象色度与纹理量化、脉波时频域特征、证候加权评分与判定、九种体质转化分、证候层级评测与舌面三路融合。触发词：中医、中医客观化、四诊客观化、舌象、舌色、舌苔、舌图、脉波、脉象、脉图、证候、证候评分、证候判定、体质、九种体质、转化分、平和质、气虚质、阳虚质、中西医结合、中医药、舌面融合、层级一致率。
category: kunai-line
line: tcm
version: 1.0.0
disable-model-invocation: false
---

# kunai-tcm-line — 中医客观化能力线

这条线有 6 个命令：registry 里是 `tongue` `pulse` `syndrome` `constitution` 加上缺口 `g9_syndrome` `g10_tongue`。
完整子命令与参数：`kunai-std tcm --help`；两条缺口走 `kunai-std gap g9` / `kunai-std gap g10`。不要手抄命令清单，registry 是唯一真相。

## 命令怎么敲（registry ≠ CLI）

`registry`（`kunai_std/core/registry.py`）登记的是**能力清单**，是唯一真相；
但 **CLI 只暴露其中一部分子命令**，个别能力的 CLI 名字还与 registry 不同。
照 registry 名直接敲 `kunai-std tcm <名字>` **可能报未知命令**。

正确的做法：

1. **先看 CLI 实际有什么**：`kunai-std tcm --help`（这是命令名的唯一权威）
2. **CLI 里没有的能力走 Python API**：
   ```python
   import kunai_std as ks
   ks.tcm.<函数名>(...)      # 函数名见 registry 的 entry 字段
   ```
3. **不确定就走智能体**：让 `kunai-std agent plan "<你的问题>"` 给出建议工具。

本技能正文里用到的命令名取自 registry，**敲之前先在 `--help` 里确认一次**。

## 先分清"量化"和"判定"

`tongue` / `pulse` 输出的是**可测量的量**（L\*a\*b\*、上升时间、谐波比）；
`syndrome` / `constitution` 才给判定，而判定阈值是经验值。把前者当诊断结论是这条线最常见的错。

## 选型决策树

| 场景 | 命令 | 备注 |
|---|---|---|
| 舌象客观化（Lab / 饱和度 / 纹理熵 / 光泽） | `tongue --image 舌图.png` | 图必须已裁剪到舌体，不做分割 |
| 脉波特征（上升时间 / 谐波比 / 重搏波） | `pulse --wave 波.csv --fs 200` | 至少 2 秒数据，`--fs` 默认 200 |
| 证候加权评分与判定 | `syndrome --data d.csv --items 列1,列2 --cutoff 60` | 默认等权 |
| 九种体质转化分与主体质 | `constitution --data d.csv --map map.json --cutoff 60` | 条目 1–5 分 |
| 证候层级评测（缺口 G9） | `gap g9 --data tcm_sd.csv --epochs 20` | 需 torch |
| 舌面三路融合（缺口 G10） | `gap g10 --data tongue.npz --epochs 50` | 需 torch |

**`tongue` 输出 12 个指标**：`L/a/b` 的均值与标准差、`saturation_mean`、`value_mean`、`texture_entropy`（32 bin 灰度直方图熵）、
`gloss_ratio`（V>0.92 的像素比例，反映舌面津液）、`edge_density`（梯度幅值均值，裂纹/芒刺会抬高）、`hue_mean`。
色度复用光谱线的 `cielab_from_rgb`。

**`pulse` 的量怎么来的**：峰值检测（最小间隔 0.3 s）→ 心率 = 60 / 中位周期；上升时间取谷→峰段的 10%–90%；
h1/h2/h3 用加窗 FFT 在 f0/2f0/3f0 处取幅值；重搏波取主波后的次高峰，检不出时返回 `None`（不是 0）。

**`syndrome` 的得分口径**：条目归一化后加权求和 → 0–100 分，≥`cutoff` 判"成立"。默认等权。
**分母是全表各列的最大值**，所以得分依赖队列构成 —— 换一批样本，同一个患者的分就会变。

**`constitution` 的转化分**：`(原始分 − 条目数) / (条目数 × 4) × 100`，与《中医体质分类与判定》ZYYXH/T157-2009 的官方公式一致；
九种体质名固定（平和/气虚/阳虚/阴虚/痰湿/湿热/血瘀/气郁/特禀），主体质取最高分，"是否偏颇"排除平和质后与 `cutoff` 比较。

## 红线（违反会让结论不可用）

1. **舌象/脉象特征是客观化指标，不是诊断结论。** `tongue_color_class` / `pulse_class` 给的是"倾向提示"，源码自己写明不作诊断；
   不能直接给患者看，也不能写进结论段当诊断。
2. **采集条件不统一就没有可比性。** `tongue` 不做色彩校正，只输出原始色度；必须在固定光源/白平衡下拍摄，并在方法学段写明。
3. **证候权重必须写明出处。** 默认等权；自定义权重要说清来自哪套标准或专家共识。注意 **CLI 不暴露 `weights`**，
   要加权只能在 Python 侧调 `ks.tcm.syndrome_score(..., weights=...)`。
4. **证候绝对分不能跨研究比较**（分母是本队列最大值，见上）。
5. **体质条目列名写错会被静默跳过。** `constitution` 只取 `item_map` 里实际存在于表的列，不报错；
   条目数 k 变小，转化分尺度就变了。跑完先核对九种体质是否都出了 `_得分` 列。
6. **缺口 G9 / G10 是补的缺口复现，不是成熟方法。** 不给 `--data` 时一律跑内置合成数据（`synth.emr_docs` / `synth.tongue_set`），
   `--demo` 的指标不能写进论文。G9 的 `--tree`（`label,parent`）**没有接到命令行**，要层级树得在 Python 侧调 `syndrome_bench(data=..., tree=...)`。
7. **脉波采样率必须真实。** `fs` 填错会让心率、上升时间、谐波比全错，且不会报错。

## 数值验证记录（README §5.8 / `tests/test_lines.py`）

- 1 Hz 脉波 → 心率 60（测试容差 <2），README §5.8 记 h1/h2 = 3.33（真值 1/0.3）；测试里只断言了心率与上升时间 >0。
- 体质满分 100：条目全 5 分 → 转化分 100，全 1 分 → 0。
- 舌图（RGB 0.75/0.35/0.35）→ `a_mean` > 15，`gloss_ratio` 落在 0–1。

## 依赖

| 命令 | 需要 |
|---|---|
| `tongue` | matplotlib（HSV）；读图路径时另需 PIL |
| `pulse` | scipy |
| `syndrome` `constitution` | numpy / pandas |
| `gap g9` `gap g10` | torch |

README §5.8 记：整条线只用 numpy/scipy/matplotlib，零重依赖（不含需要 torch 的两条缺口）。

## 什么时候不该用这条线

- 要舌体分割、面部分割、色彩校正 → 本线不做，`tongue` 直接吃已裁剪图。
- 要中医术语规范化、方剂数据挖掘、关联规则 → 走 `stats`（`cluster` / `correlate`）+ `viz`（`network` / `sankey`），见 `docs/PAPER_TYPES.md`「中医证候/方剂数据挖掘」。
- 要证候的统计推断（OR / CI / P） → 特征出来回 `stats` 线；本线只做量化与判定。
- **血透通路研究**：证候 / 体质 / 舌脉量化可以当三模态里"中医证候"那一路的特征来源（影像组学 + 病理转录组 + 中医证候，
  见 `科研工作台设计方案.md` §3.3）；本线只出特征，通路失功的结局建模回 `stats` / `dynamic` 线，三模态融合走 `ml fusion`。

## 产出

每个命令落 `runs/<run_id>/`：`tables/*.csv`（舌脉特征表、证候得分描述、体质均值与分布）、`figures/*.png`（G9 混淆矩阵、G10 融合权重与区域归因）、
`metrics.json`、`summary.md`。重跑不覆盖旧结果，run_id 带时间戳。
