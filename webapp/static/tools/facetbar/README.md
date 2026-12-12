# 分组分面条形图（faceted horizontal bar chart）

一张图切成若干并排小面板，每个面板画一个 facet；**行在面板之间对齐**，
x 轴各自缩放、y 轴共用 —— 量级差十倍的指标也能并排放。

## 数据

| 列 | 内容 | 说明 |
| --- | --- | --- |
| A | y 轴坐标 | 一个观测一行，不允许重复 |
| B | 组内分组 | 文字（组名），决定颜色；同一行在所有面板里同色 |
| C 起 | 各 facet 数值 | 每多一列就多一个面板 |

第一行可以是表头（facet 名），自动识别。空格子留空、不报错。

## 版式（对过像素）

截图像素 1:1 建设计稿 1130×400：

- 首个面板左边框 x=30，面板宽 61、间隙 6.714（周期 67.714），原卡 15 个面板
- 标题条高 21.75（灰底 `#cdcdcd` + 1px 深框），绘图区 32–362
- 行距 14.95，条高 11 → 条高比 0.737
- **横网格打在每行中心**（不是行边界），竖网格打在刻度上，色 `#e6eaf3`
- y 轴只在第一个面板左侧标一次，外加 4px 短刻度 `#bfc1c4`
- x 轴每个面板各自一排刻度，标签顺时针 90° 竖排

绘图区混合平均像素差 7.6（文字抗锯齿 + 15 根边框的亚像素差为主）。

## x 轴上限算法

`step = nice(max / 3)`（nice ∈ {1,2,3,5}×10^k 取最近），`vmax = step · ceil(max / step)`。

原卡 15 个面板的 300/200/90/120/200/120/900/200/400/400/150/400/400/300/90 全部命中，
包括「最大才 236、轴却画到 300」这种。

## 组别配色

默认 8 色（原卡实测）：

```
#ff876e  B cell      #63d4a5  CD4+ T cell
#a87cff  CD8+ T cell #ff95de  Treg
#c94c4c  NK cell     #4ed9e0  pDC
#ffdd7d  MigDC       #303030  Multiple
```

图例色块默认叠 0.85 透明 —— 原卡色块确实比柱子浅一档（`#ff876e` 的柱 ↔ `#ff9f8c` 的块）。

## 内核 API

```js
const d = FACETBAR.build(FACETBAR.parseRows(grid), style);
const svg = FACETBAR.render(d, style);
FACETBAR.axisOf(d.panels[0]);      // {min,max,ticks,dec}
FACETBAR.autoMax(236);             // 300
FACETBAR.toCsv(d);
```

纯 SVG，无 canvas / 无 WebGL，导出即矢量。
