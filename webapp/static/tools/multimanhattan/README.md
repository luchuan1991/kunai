# 多轨方形曼哈顿图（`multi_manhattan` / `tool_multimanhattan`）

同一批位点在多个表型（trait）上的 −log10(P) 叠在一张图里，按 trait 分色。

## 与「方形曼哈顿图」的区别

| | 方形曼哈顿图 | 多轨方形曼哈顿图 |
|---|---|---|
| 多列 P 值 | 取均值，合成一组点 | 每列单独画一组点，各一种颜色 |
| 能回答 | 整体关联有多强 | 同一位点在不同表型上是否都强（多效 vs 表型特异） |
| 点数 | 1 × 位点数 | trait 数 × 位点数 |

## 输入格式

```
SNP            Chromosome  Position  trait1     trait2     trait3
ASGA0000005    1           27137     0.825148   0.156958   0.156958
```

- 前三列固定；列名含 `snp` / `chromosome` / `position` 即可识别；
- 其后**每列一个 trait**，最多 8 列，列名直接进图例；
- 可选 −log10 开关（默认为开）。

## P = 0 的处理（重要）

GWAS 软件常把极显著的位点写成 `0`（下溢）。直接 `-log10(0)` 是无穷大，纵轴会被拉到几百上千。

这里的做法：先扫出**每列的最小正 P**，把 0 按 `该列最小正 P / 10` 兜底。这样纵轴只比真实最高点高一点（本例 15 个 0 被兜底，最高 −log10(P) = 7.00），状态栏会报处理了多少个。

## 渲染

| 要素 | 说明 |
|---|---|
| x 轴 | 染色体按各自最大位置拼接，块间 0.35% 缝；X/Y 短染色体按总长 1.5% 画 |
| 点 | 每个 trait 一条 `<path>`（`M x y h0` + round cap），按点数从多到少叠放，稀疏的 trait 在上层 |
| 颜色 | 每个 trait 一种颜色；染色体色带另有一套 8 色循环 |
| 色带 | 绘图区下方一条 9px 高的色带，与染色体严格对齐 |
| 图例 | 右上角，白底圆角框 + 色块 + trait 名 |
| 可选 | 点大小、不透明度、网格、色带、图例、标题、字体字号、画布尺寸 |

## 实测（示例 = 猪基因组 39895 个 SNP × 3 trait）

- 共 119685 个点；解析 54 ms，生成 SVG 98 ms；
- SVG 1.6 MB（3 条 path），导出 PNG 2× 约 1.1 MB，浏览器内 5 秒内完成；
- 最高 −log10(P) = 7.00（DRGA0005166，trait2）；15 个 P=0 按列内最小正 P 的 1/10 兜底；
- **trait2 与 trait3 的 P 值 100% 相同**（39890/39895），图里只看得见后画的那层绿色。状态栏自动提示这一点，否则很容易被误判成"某个 trait 没画出来"。

## 已知限制

1. 横轴是按各染色体最大位置拼接的示意坐标，不是等宽、也不是物理距离；
2. 两个 trait 数值完全相同时会完全重叠，只显示一种颜色（有状态栏提示，但没有做抖动偏移）；
3. 12 万个点必然很密，靠不透明度看密度；想看清单个点请调小点大小或加宽画布；
4. 不做阈值线（原卡片也没有），需要的话用单轨版本；
5. trait 列最多 8 个，再多颜色无法区分。

## 踩过的坑

- **P=0 把纵轴拉到 300**：最初按 1e-300 兜底，纵轴直接 0–300，所有真实点压成一条线。改成「列内最小正 P 的 1/10」后纵轴落在 0–8；
- **12 万点不能用 `<circle>`**：会到 3 MB 以上，改成一 trait 一条 path，降到 1.6 MB；
- **两个 trait 完全重合**：本批数据 trait2 与 trait3 一模一样，图上只剩绿色，看着像少画了一条。加了重合检测并在状态栏点名；
- **稀疏轨迹被淹没**：按点数从多到少绘制，红（trait1）才不会被绿海整片盖住。

## 文件

- `webapp/static/tools/multimanhattan/multimanhattan_core.js` — 列识别 / 逐列 −log10 / P=0 兜底 / 拼接 / 重合检测
- `webapp/static/tools/multimanhattan/multimanhattan_fig.js` — 多轨迹散点 + 色带 + 图例（纯 SVG）
- `webapp/static/tools/multimanhattan/demo_data.json` — 39895 个 SNP × 3 trait（2.1 MB）
- `webapp/static/assets/tool_multimanhattan.js` — 三页签卡片
- 注册：`app/chart_catalog.py` 的 `C("multi_manhattan", ...)`（cat=omics、tool=multimanhattan、thumb=scatter）；`static/index.html` 三行脚本
