# 方形曼哈顿图（`manhattan_square` / `tool_manhattan`）

前三列 SNP / Chromosome / Position + 若干 P 值列，画全基因组散点。

## 输入格式

```
SNP            Chromosome  Position  trait1     trait2     trait3
ASGA0000005    1           27137     0.825148   0.156958   0.156958
ALGA0000009    1           52297     0.773819   0.511943   0.511943
```

- 前三列固定；列名不必逐字相同，含 `snp` / `chromosome` / `position` 即可识别，识别不到时按第 1/2/3 列取；
- 其后一列或多列 P 值，**多列取均值**再转 -log10；
- P = 0 按 1e-300 处理（否则 -log10 是 Infinity，整张图会被拉爆）；
- 染色体可以是 1–22、X、Y、MT，排序为数字升序 → X → Y → 其他。

## 坐标与配色

| 要素 | 说明 |
|---|---|
| x 轴 | 每条染色体从 0 起、按各自最大位置累加，块间留总长的 0.35% 缝 |
| 最短染色体 | 宽度不足总长 1.5% 的（X、Y 这类）按 1.5% 画，否则标号会叠在一起 |
| 颜色 | 按染色体顺序轮换 6 色（原卡片是 4 色循环） |
| y 轴 | 默认 -log10(P)，1-2-2.5-5 档 nice 刻度，从 0 起 |
| 阈值线 | 默认 5e-8 与 1e-5，**超出纵轴范围时不画**，状态栏说明 |
| 标注 | 可选标注前 N 个位点的 SNP 名（带白色描边） |

## 性能（示例：39895 个位点 / 20 条染色体）

- 解析 + 坐标拼接 41 ms，SVG 生成 69 ms；
- 4 万个点如果每个都写 `<circle>`，SVG 会到 2–3 MB；这里按颜色合并成 6 条 `<path>`，每点一个 `M x y h0` + `stroke-linecap="round"`，整图 548 KB；
- 导出 PNG 2× = 1800×860，501 KB，浏览器内 3 秒内完成。

## 实测数值

- 39895 个位点全部读入，20 条染色体（1–18、X、Y）；
- 最高 -log10(P) = 2.84（ALGA0046387，8 号染色体 3 152 548 bp）；
- 阈值 5e-8（7.30）与 1e-5（5.00）都超出纵轴，未绘制 —— 这批数据没有达到全基因组显著的位点，属于正常结果，不是绘图出错；
- 关掉 -log10 开关后纵轴变 0–1、标题自动改成 `P`，最高 P = 1.00。

## 已知限制

1. 横轴是「各染色体最大位置」拼接的示意坐标，不是等宽、也不是真实物理距离；
2. 多列 P 值只做算术平均，不做 Fisher 合并或 minP；
3. 不做 LD 聚集、不画 lead SNP 的连线，位点标签只按纵坐标取前 N；
4. 阈值线超出纵轴时不画（画了会把整张图压扁），需要看阈值位置请自行调低阈值或注明数据未达显著。

## 踩过的坑

- **示例数据漏了表头**：`demo_data.json` 生成时把表头当数据行跳过了，于是第一行 SNP 被当成列名，P 值列显示成 `0.825148 / 0.156958`，位点数也少 1。生成脚本必须把表头写回第一行；
- **X/Y 染色体只有几像素宽**：按真实长度，X 19 Mb 对总长 2 165 Mb 只有 0.9%，标签全叠在一起。给最短 1.5% 才分得开；
- **`<circle>` 画不动 4 万个点**：改成按颜色合并的 path，体积从 2–3 MB 降到 548 KB。

## 文件

- `webapp/static/tools/manhattan/manhattan_core.js` — 列识别 / P 均值 / 染色体拼接 / 阈值 / top hits
- `webapp/static/tools/manhattan/manhattan_fig.js` — 散点与坐标轴（纯 SVG）
- `webapp/static/tools/manhattan/demo_data.json` — 39895 个位点（2.1 MB）
- `webapp/static/assets/tool_manhattan.js` — 三页签卡片（上传数据 / 图形设置 / 说明）
- 注册：`app/chart_catalog.py` 的 `C("manhattan_square", ...)`（cat=omics、tool=manhattan、thumb=scatter）；`static/index.html` 三行脚本
