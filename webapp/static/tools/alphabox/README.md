# α 多样性展示图

卡片：微生物生信 → 多样性分析 → α 多样性展示图（`mb-alpha-box`）→ `Pages.tool_alphabox`

## 它做什么

横轴 8 个指标，每个指标一个面板；面板内按分组画箱线 + 散点，面板底部是这一指标的
组间总体检验 p，面板上方是校正后仍显著的两两比较（括号 + 星号），红色斜线是跨组线性趋势。

指标顺序照平台原图：`Sobs / Shannon / Simpson / ACE / Chao / Coverage / Heip / Pielou_e`。

## 输入

首列分组，其余列指标。认得的列名（大小写、点、下划线都归一化）：

| 面板 | 认得的列名 |
|---|---|
| Sobs | `S.obs` / `sobs` / `observed` / `observed_species` |
| Shannon | `Shannon` |
| Simpson | `Simpson` / `Gini-Simpson` |
| ACE | `S.ACE` / `ace` |
| Chao | `S.chao1` / `chao1` / `chao` |
| Coverage | `goods_coverage` / `coverage` / `goods` |
| Heip | `Heip` / `Help`（缺了就用 `(e^H − 1)/(S − 1)` 从 Shannon 与 Sobs 现算） |
| Pielou_e | `Pielou` / `Pielou_e` / `evenness` |

`se.chao1` / `se.ACE` 这类标准误列会被识别为「未用作指标列」，不进图。

要求：至少 2 个分组，每组每个指标至少 2 个数值；空单元格跳过，不补 0。

示例数据是 `data/microbiome/α多样性展示图.xlsx` 压成的（56 行 / A–D 各 14 / 7 列指标），
由 `scripts/build_alphabox_demo.py` 生成。

## 统计口径

1. **z-score**：每个指标跨全部样本标准化（`sd` 用 n−1，即 `scale()` 的口径）。
   线性变换，**不改变任何 p 值**，只让 8 个量纲不同的指标共用一条 y 轴。
2. **箱线**：四分位用 `quantile type 7`（R 默认）；须线到 1.5 IQR 内的极值，超出照画点、不拉长须线。
3. **组间检验**两族（对应面板上的「统计检验算法」）：
   - `Student t检验 + 方差分析`：两组 → Welch t；多组 → 单因素 ANOVA
   - `Wilcox检验 + KS检验`：两组 → Wilcoxon 秩和（正态近似 + 并列校正 + 连续性校正，与 R 的
     `wilcox.test` 在有并列时的行为一致）；多组 → **k 组 KS（2000 次置换）**
4. **两两比较**：同一指标内所有组对都算，BH 校正；图上只画 `p.adj<0.05` 里最显著的若干对
   （默认 2 对，可调 0–6）。
5. **趋势线**：`y = a + bx` 最小二乘，`x` = 组序号 1..k，p 检验斜率是否为 0。

## 为什么多组 KS 用置换

R 的 `ks.test` 只支持两组；k 组 KS 没有闭式零分布。这里把组标签随机重排 2000 次，
取 `max` 两两 `D` 作为统计量，`p = (超过观测值的次数 + 1)/(B + 1)`。
所以每次重跑 p 会有 ±0.01 量级的抖动，这是置换检验的本性，不是 bug。

## 三个刻意的取舍

- **两两括号只画最显著的 N 对**。4 组有 6 对、8 个指标共 48 次比较，全画会糊成一片。
  「只画 2 对」不等于「只做了 2 次比较」，状态栏与说明页都写明了，方法段要照实写。
- **图例放在面板右侧预留带**，不浮在面板上。平台原图把图例压在右上角空白处，
  那是因为它的 y 轴上限留得高；本卡 y 轴贴着数据，浮上去会遮住箱体。
- **y 轴标题默认 `Z-score`**，不是平台原图的 `Relative protein density`——后者对 16S 数据也不成立，
  是平台遗留标签。可在「坐标轴设置」里改。

## 两个坑

1. **蜂群排布写成死循环**：早先 `while` 里计数 `k2` 但判定条件不看 `k2`，
   两个点靠得太近就永远出不来，浏览器渲染器直接被干掉（页面白屏、Edge 报
   `Abnormal renderer termination`）。现在改成「逐个往两侧找空位、最多 60 次」。
2. **Wilcoxon 的连续性校正作用在 U 上**，不是把 z 减 0.5。写成 `(|z|−0.5)/|z|·z`
   等于多减了 0.5 个标准差，A–B 的 p 会从 0.0083 抬到 0.0307（差一个量级）。

## 数据里发现的问题

用户这份表里 **A 与 C、B 与 D 的 14 个样本在全部指标上逐值完全相同**，
所以 A–C、B–D 的检验 p 恰好等于 1，箱体也完全同形。芯片上会标「重复分组 2 对」，
状态栏点名。不替用户删——删不删会改变所有检验结果。

## 文件

- `webapp/static/tools/alphabox/alphabox_core.js` —— 解析 / 统计 / 出图 / 导出表
- `webapp/static/tools/alphabox/demo_data.json` —— 真实数据压成的示例（4 KB）
- `webapp/static/assets/tool_alphabox.js` —— 四页签页面
- `scripts/build_alphabox_demo.py`
- 无后端
