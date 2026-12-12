# 基因关联分析 Q-Q 图（`gwas_qq` / `tool_qqplot`）

SNP / Chromosome / Position + 若干列 P 值 → 图一叠加所有 trait，图二分面。

## 计算

| 量 | 公式 |
|---|---|
| 理论分位数（横轴） | −log10((i − 0.5) / n)，i 为升序排名 |
| 观测值（纵轴） | −log10(P) |
| 参考线 | y = x，灰色虚线 |
| 置信带 | 对数尺度 delta 法：Var(log pᵢ) ≈ ψ′(i) − ψ′(n+1)，ψ′ 为 trigamma，取 ±1.96·SE |
| λGC | median(χ²) / 0.4549，χ² = (Φ⁻¹(1−p/2))² |

P = 0（下溢）按该列最小正 P 的 1/10 兜底。

## 实测（示例 = 51 个 SNP × 3 trait）

| trait | n | λGC | 最大 −log10(P) |
|---|---|---|---|
| trait1 | 51 | 0.32 | 1.63 |
| trait2 | 51 | 1.59 | 1.68 |
| trait3 | 51 | 1.59 | 1.68 |

- 理论分位数上限 2.01（= −log10(0.5/51)），布局按 0–2.5 出刻度；
- trait2 与 trait3 的 P 值完全相同，图一里两组点重合；
- 计算 3 ms，SVG 6 条 path + 4 个置信带多边形。

**λGC 在小样本下不可靠**：51 个 SNP 时 0.32 / 1.59 这种跳变是抽样波动，不要当成"膨胀"结论。样本上到几千再看 λ 才有意义。

## 置信带为什么看起来很大

n=51 时，第 1 个次序统计量的 95% 区间本来就覆盖 p ∈ [0.0005, 0.12]，换成 −log10 就是 0.9–3.3。带子张开是对的，不是画错。

画图时坐标上限**只看数据**（`max(maxEx, maxOb) × 1.12`），带子超出图框的部分直接 clamp 截断——否则 51 个点会被压到左下角，什么都看不见。

## 已知限制

1. λGC 只用中位数，不区分分位数区段；小样本不可靠；
2. 置信带是渐近近似（trigamma），n < 30 时偏窄/偏宽都可能；
3. 不做 genomic control 校正、不做 λ 的分层（按 MAF/染色体）；
4. 多 trait 叠加时颜色会遮挡，两个 trait P 值完全相同时只看得见后画的那组；
5. Q-Q 图只反映整体分布，定位具体位点还得看曼哈顿图。

## 踩过的坑

- **置信带把整张图淹了**：第一版直接用带子的上界定坐标范围，n=51 时上界到 3.3，结果 51 个点挤在左下角一条缝里。改成坐标只看数据、带子 clamp；
- **点太小**：默认 1.6px 是为几万个点准备的，51 个点根本看不见。改成按样本量自适应（< 200 用 3.2、< 2000 用 2.2）；
- **色槽和带/背景挤在一起**：三列色槽放在 2 列 grid 里，最后一行空半格，紧接着的"置信带颜色"看起来像同一组，中间加了小标题才分开。

## 文件

- `webapp/static/tools/qqplot/qqplot_core.js` — 解析 / 分位数 / trigamma 置信带 / λGC
- `webapp/static/tools/qqplot/qqplot_fig.js` — 图一叠加 + 图二分面（纯 SVG）
- `webapp/static/tools/qqplot/demo_data.json` — 51 个 SNP × 3 trait
- `webapp/static/assets/tool_qqplot.js` — 三页签卡片
- 注册：`app/chart_catalog.py` 的 `C("gwas_qq", ...)`（cat=omics、tool=qqplot、thumb=scatter）；`static/index.html` 三行脚本
