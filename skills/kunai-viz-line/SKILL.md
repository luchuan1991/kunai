---
name: kunai-viz-line
description: 出版图表能力线（33 个命令）的选型与避坑：多面板拼图、投稿格式导出、桑基图、瀑布图、网络图、聚类热图、雨云图、KM 风险表、柱状/饼图/面积/雷达/树图等基础与高阶图库。触发词：绘图、出图、Figure 1、拼图、多面板、投稿图、期刊图、导出 PDF、TIFF、dpi、桑基图、流程图、瀑布图、网络图、热图、聚类热图、雨云图、箱线图、KM 曲线、风险表、柱状图、饼图、雷达图、树图、气泡图、密度图、配色、色板、色盲友好。
category: kunai-line
line: viz
version: 1.0.0
disable-model-invocation: false
---

# kunai-viz-line — 出版图表能力线

完整子命令与参数：`kunai-std viz --help`。registry 是唯一真相，不要手抄命令清单。

## 命令怎么敲（registry ≠ CLI）

`registry`（`kunai_std/core/registry.py`）登记的是**能力清单**，是唯一真相；
但 **CLI 只暴露其中一部分子命令**，个别能力的 CLI 名字还与 registry 不同。
照 registry 名直接敲 `kunai-std viz <名字>` **可能报未知命令**。

正确的做法：

1. **先看 CLI 实际有什么**：`kunai-std viz --help`（这是命令名的唯一权威）
2. **CLI 里没有的能力走 Python API**：
   ```python
   import kunai_std as ks
   ks.viz.<函数名>(...)      # 函数名见 registry 的 entry 字段
   ```
3. **不确定就走智能体**：让 `kunai-std agent plan "<你的问题>"` 给出建议工具。

本技能正文里用到的命令名取自 registry，**敲之前先在 `--help` 里确认一次**。

## 投稿真正卡住的是这几件

内置 7 套配色：`default` / `okabe-ito`（色盲友好）/ `nature` / `lancet` / `jama` / `nejm` / `grayscale`（黑白打印）。
命令行挑：`kunai-std theme list`、`theme preview --out 色板.png`。

## 决策树

### 拼图与导出（投稿必用）

| 场景 | 入口 |
|---|---|
| Figure 1A/1B/1C 分格标字母 | `panel`（`panel_grid`） |
| 投稿格式（PNG/PDF/600dpi TIFF） | `export` |

**拼图优先传绘图函数**（`lambda ax: waterfall(v, ax=ax)`）→ 纯矢量。
传已有 Figure 会按 600dpi 渲染成位图嵌入（任何图都能拼，但 PDF 里该面板是位图）。
不做 Axes 跨图迁移的原因：`transData` 会在首绘时被重新自动缩放，图直接被拉飞出画布。

**多数投稿系统不收 PNG**，`export` 按目标 dpi 折算物理宽度（不增像素）。

### 论文高频专用图

| 场景 | 入口 | 为什么需要 |
|---|---|---|
| 患者筛选流程 | `sankey` | 审稿人很认这张图 |
| 突变频率/个体疗效 | `waterfall` | 肿瘤与药物方向常用 |
| 靶点-通路/共表达 | `network` | 自实现力导向，不依赖 networkx |
| 表达谱/标志物矩阵 | `heatmap` | 行列层次聚类 + 树 |
| 两组分布对比 | `raincloud` | 比箱线图多给分布形状与样本量 |
| 生存分析 | `km_risk` | 缺 Number at risk 会被要求返修 |

### 柱状图家族（按数据形态挑）

`bar`（均值/中位 + SE/SD/95%CI 误差线）、`barh`（长标签排序，**通路/基因名首选**）、
`bar_grouped`、`bar_stacked`、`bar_pct`（每组归一化 100%）、`bar_pct_cut`（大占比内部截断，
小占比才看得见）、`bar_count_stack`（绝对计数 + 柱顶合计）、`bar_stack_break`（剪掉空区间）、
`matrix_stack`、`bar_3d_group_stack`、`facet_stack_line`、`river_origini`。

### 构成与趋势

`pie`（>8 类自动合并其他）、`pie_collection`（一个类别一个饼，横排比构成）、
`bar_pie`（分组柱看数量 + 逐类饼看构成）、`area`（多指标累积趋势）、`line_multi`（**宽表直接画，免 reshape**）。

### 多维与分布

`bubble`（x/y + 大小 + 颜色四维）、`radar`（多指标画像，min-max 归一化）、
`treemap`（面积 ∝ 数值）、`lollipop`（排名类，比条形更轻）、`density`（组间分布叠加）。

### 图库（兜底）

`gallery`（旭日/玫瑰/极坐标/漏斗/河流/哑铃/蜂群）、`advanced`（韦恩/聚类/RCS/多模型 ROC/PCA/t-SNE/富集气泡）、
`extra`（词云/中国地图/世界地图/弦图/三元图/GIF 条形竞赛）。

## 红线

1. **配色分三层，改哪层看需求**：
   方案级（`solutions/<方案>/config.yaml` 的 `display.colors`）→ 全局（`core/theme.py` 的 `PALETTES`，
   `theme.use("nature")` 或环境变量 `KUNAI_PALETTE=nature`）→ 单图（各函数的 `color`/`colors` 参数）。
2. **语义色不随主题变**：火山图上调红、下调蓝、参考线灰是在表达含义，跟着主题变绿会读错。
   改语义色用 `theme.use(semantic={...})`，不是换主题。
3. **默认 Okabe-Ito 色盲友好色板，不用红/绿表示升降** —— 红绿对比在色盲审稿人眼里会消失。
4. **缺 Number at risk 的 KM 图会被要求返修**，用 `km_risk` 而不是自己画 KM。
5. **PNG 提交前先确认期刊要求**，多数要 PDF 或 600dpi TIFF。
6. **不要为了好看改数据**：截断柱状图（`bar_stack_break`/`bar_pct_cut`）必须在图注写明截断区间。

## 依赖

只用 numpy/scipy/matplotlib。**不依赖 networkx**（力导向自实现）、不依赖 squarify（树图自实现）。
中文字体走 `core/fonts.py`，服务器无中文字体时会出现缺字警告 —— 提交前看图确认。

## 产出

`figures/*.png`（300 dpi、无上右边框），经 `export` 后落 `export/` 目录（不覆盖原始产物）。
