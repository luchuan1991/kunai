# 环形曼哈顿图（`circular_manhattan` / `tool_circularmanhattan`）

把全基因组坐标绕成环：外环是染色体，内圈由内向外依次是各 trait 的散点带。

## 输入格式

与「多轨方形曼哈顿图」一致：

```
SNP            Chromosome  Position  trait1     trait2     trait3
ASGA0000005    1           27137     0.825148   0.156958   0.156958
```

- 前三列 SNP / Chromosome / Position（列名含 `snp` / `chromosome` / `position` 即可）；
- 其后**每列一个 trait**，最多 8 列，列名即圈名；
- 解析复用多轨版内核：P=0 按「该列最小正 P 的 1/10」兜底，并检测两列几乎完全重合的情况。

## 几何

| 要素 | 说明 |
|---|---|
| 角度 | 360° 减去段间留白后，按各染色体最大位置的比例分配；从 12 点方向顺时针 |
| 每一圈 | 从中心洞向外排列：第一列 trait 在最内圈，第 N 列在最外圈 |
| 径向 | 圈内缘 = 0，外缘 = 该 trait 的最大 −log10(P)（或全局最大值，见下） |
| 外环 | 半径 R−bandW/2 的圆弧，按染色体分段，段间留白 1.6° |
| 标号 | 环外 R+12，沿切向旋转；左半圈自动翻转 180° 避免倒字 |
| 颜色 | 点按染色体着色（8 色循环），同一染色体在三个圈里同色 |

## 纵轴口径（重要）

- **默认**：每个 trait 各用自己的最大值，圈内更饱满，适合看形状；
- **各圈共用纵轴**：三圈都按全局最大 −log10(P) 缩放，高度可直接比较，但信号弱的圈会显得很扁。

写图注时要说清用的是哪种，否则"三圈高度差异"会被误读。

## 实测（示例 = 39895 个 SNP × 3 trait，20 条染色体）

- 119685 个点，44 条 path（20 段外环 + 24 条散点路径），SVG 1.65 MB；
- 画布 520×520（容器里被 `width:100%` 拉到 767px，字号相应放大 1.47 倍，反而更清晰）；
- 导出 PNG 2× = 1044×1044，310 KB；
- 最高 −log10(P) = 7.00（DRGA0005166，trait2）；15 个 P=0 已兜底；
- trait2 与 trait3 的 P 值 100% 相同，两圈的点完全重合，状态栏自动提示。

## 已知限制

1. 角度按各染色体最大位置的比例分配，X、Y 这类短染色体扇区很窄，标签会挤在一起；
2. 各圈默认独立纵轴，圈与圈之间高度不可直接比较；
3. 环上没有画径向刻度（原卡片也没有），需要具体数值请看「导出点位」；
4. 12 万个点必然很密，靠不透明度看密度，再密也只能看轮廓；
5. 外环颜色、粗细可调，但不支持自定义每条染色体单独配色。

## 踩过的坑

- **圈序做反了**：第一版按"从外到内"排，第一列 trait 落在最外圈，与卡片说明（由内到外一环套一环）正好相反。改成 `r0 = hole + i*(h+gap)` 后对齐；
- **图被拉伸后高度失控**：`#tk-plot svg{width:100%}` 把 520 拉成 767，若按方形图的思路给 700 宽就会超出卡片被裁；这里正方形画布反而安全（宽度=高度=767 < 可用高度 836）；
- **外环参考圆的位置**：圈序反转后，原来写死的 `R-bandW-8` 不再是最外圈边界，改用 `rings[last].r1 + 1`。

## 文件

- `webapp/static/tools/circularmanhattan/circularmanhattan_core.js` — 角度分配与圈半径（解析复用 `MMANH.parse`）
- `webapp/static/tools/circularmanhattan/circularmanhattan_fig.js` — 环形散点 + 外环 + 标号（纯 SVG）
- `webapp/static/tools/circularmanhattan/demo_data.json` — 39895 个 SNP × 3 trait（2.1 MB）
- `webapp/static/assets/tool_circularmanhattan.js` — 三页签卡片
- 注册：`app/chart_catalog.py` 的 `C("circular_manhattan", ...)`（cat=omics、tool=circularmanhattan、thumb=donut）；`static/index.html` 三行脚本（必须排在 `multimanhattan_core.js` 之后）
