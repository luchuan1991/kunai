---
name: fig4sci
description: >-
  SCI 级出版配图（matplotlib）。五类任务：① 用 fig4sci 包/CLI 直接出图、复现 30 个示例；
  ② 新写论文/幻灯片/报告图（分组柱状、趋势线、热图、森林图、雷达、多面板、立体球）；
  ③ 基金申请书技术路线图（两种版式：泳道流程图 `roadmap`、彩色分区/卡片看板 `scheme`）；
  ④ 导出可投稿文件（PDF/SVG/EPS/600 dpi PNG，文字在 AI/Illustrator 中可编辑）；
  ⑤ 投稿前自检（源码预检 fig4sci check、PDF 字号审计 fig4sci audit-pdf）。
  触发词：科研绘图、论文配图、期刊图、SCI 图、fig4sci、figure、Nature 级配图、多面板、柱状图、热图、
  森林图、forest plot、雷达图、投稿图片、图注规范、图片自检、技术路线图、研究路线图、基金标书图、
  示意图、卡片式路线图、彩色分区图。
  不适用：Plotly/Altair/Bokeh 交互图、无发表目标的纯 EDA 探索图、GIS 或三维场景渲染、
  Illustrator/Figma 主导的信息图排版、AI 生图（图形摘要/示意图）。R/ggplot2 出图见姊妹包 fig4sci-rmd（命令 fig4sci-rmd）。
disable-model-invocation: false
category: figures
version: 3.3.0
license: CC-BY-NC-4.0
agent_created: true
---

# fig4sci —— SCI 级出版配图

kunai 里**唯一**的出版配图入口（Python 侧）；R 侧由姊妹包 `fig4sci-rmd` 承接，两者共用同一套版式契约。原先并行的 `nature-figure` skill 已收敛进来：它的配色板、
面板标号、森林图、源码预检、PDF 字号审计、数值安全助手、图注与投稿规范，全部并入本 skill 与
`packages/fig4sci` 包；R 部分拆到 `packages/fig4sci-rmd`。**原 `nature-figure` 目录已删除**
（归档于 `_archive/skills/nature-figure-20261118/`），`skills/` 与 `webapp/` 中指向它的引用统一改为 `fig4sci`。

上游来源：figures4papers（Chen Liu, Yale）的 `scientific-figure-making` skill——上游只给约定文档，
没有共享模块，本项目的包才是**可执行的实现**。

先看「怎么跑」，再按需打开 `references/`，**不要预加载全部参考文件**。

## 怎么跑（五条路径）

### 1. 复现/看图 → CLI

```bash
fig4sci doctor                 # 依赖/字体/示例/输出目录自检
fig4sci list                   # 9 个示例 / 29 个脚本
fig4sci run VIGIL              # 跑整个示例（可省略 figure_ 前缀）
fig4sci template volcano --input deg.csv --output figs/fig1   # 五类成品模板
fig4sci path                   # 打印包目录 / 示例目录 / 输出根
```

成图默认落 `<kunai根>/data/_outputs/fig4sci/<示例名>/`，可用 `FIG4SCI_OUT_DIR` 覆盖。
脚本**零改动**：先把示例复制到临时工作区、以脚本目录为 cwd 运行、收图、清理；
本机无 LaTeX 时自动把 `text.usetex` 降级为 mathtext（`--strict-tex` 可关闭）。

### 2. 自己写图 → Python API

```python
import matplotlib
matplotlib.use("Agg")            # 无显示环境先设后端

from fig4sci import (
    PALETTE, DEFAULT_COLORS, DEFAULT_COLORS_NMI_PASTEL,
    apply_publication_style, create_subplots, finalize_figure,
    add_panel_label, make_grouped_bar, make_trend, make_forest_plot,
    make_heatmap, make_scatter, make_sphere_illustration, annotate_bars,
)

apply_publication_style("bars")                     # default / bars / compact / paper
fig, axes = create_subplots(1, 2, figsize=(12, 4))
make_grouped_bar(axes[0], ["A", "B"], [[.92, .88], [.85, .82]],
                 ["Ours", "Baseline"], ylabel="AUROC", annotate=True)
make_forest_plot(axes[1], ["Age>=65", "Male"], [1.82, 1.15],
                 [1.21, 0.86], [2.74, 1.54], ref=1.0, log_scale=True,
                 xlabel="HR (95% CI)")
add_panel_label(axes[0], "a")
finalize_figure(fig, "figures/fig2", formats=["png", "pdf", "svg"], dpi=600)
```

### 2b. 架构图 / 概念图 → 纸感卡片层（`paper` 预设）

统计图走 `PALETTE`（高饱和、对比靠色相）；**框架图/示意图走 `PASTEL_SEMANTIC`**
（低饱和粉彩铺底 + 单点暖色强调）。两套板不要混用。

```python
from fig4sci import (
    PASTEL_SEMANTIC as C, apply_publication_style, mm_figsize,
    panel_card, panel_label,
)

apply_publication_style("paper")            # 7 pt 基准 / 0.7 pt 细轴 / #262626 墨色 / 公式斜体
fig = plt.figure(figsize=mm_figsize(183, 120))     # 双栏 183 mm，按物理尺寸建图

ax = fig.add_axes([0.03, 0.43, 0.94, 0.55]); ax.set_axis_off()
ax.set_xlim(0, 100); ax.set_ylim(0, 50)
panel_card(ax, 2, 10, 30, 30, C["data"], title="Imaging input")      # 实线=主流程
panel_card(ax, 40, 10, 30, 30, C["encoder"], title="Detail", style="dashed")  # 虚线=放大/补充
panel_label(ax, "a")                        # 同图锚点锁定，自动避开 left 对齐的标题
tensor_block(ax, 5, 15, 7, 10, dims="H × W × C")          # 叠片张量块
stage_ruler(ax, [(2, 40, "Pre"), (40, 98, "Model")], y=3) # 底部分段标尺
bus_arrow(ax, (40, 45), (70, 45), label="shared")          # 跨卡片母线
symbol_table(ax_key, [(r"$\oplus$", "add")], cols=3)      # 图内符号表
pill_badge(ax, 82, 13, "AUROC 0.93", tone="ours")          # 胶囊结论标签
ink_annotation(ax_c, (1.6, 2), "n.s.", kind="fail")        # 红色不成立标注
```

完整可跑样例两个（骨架不同，按需取）：

- `figures/plot_paper_card.py`：横向流水线 + 分段标尺 + 符号表 + 三个统计面板
- `figures/plot_paper_zoom.py`：竖向流水线 + **跨画布缩放框** + 风险—覆盖率曲线 + 失败条形

两张实测：饱和度中位 0.12–0.14、色族 2–3、填充 3 色、PDF 最小字号 5–5.2 pt。

### 3. 改上游示例 → 复制脚本再改数据

保留开头 `apply_publication_style(...)` 与结尾 `finalize_figure(...)` 的骨架，只替换数据段和标签，风格自动一致。

### 4. 投稿前自检 → 三个命令（源码层 + 成图层 + 字号层）

```bash
fig4sci check plot_myfig.py --strict    # 源码预检：字号/字体/DPI/矢量导出/尺寸/可编辑文字
fig4sci audit-pdf figure.pdf --min-pt 5 # PDF 实测字号（抓 mathtext 上下标过小）
fig4sci audit-figure fig.png --pdf figure.pdf --width-mm 183   # 成图像素验收 V-01–V-10
```

`check` 过源码正则/AST，`audit-figure` 过像素：饱和度中位 ≤0.35、色族 ≤6、填充色 ≤6、
纯白 25–90%（框架图中位 42.5%、统计图中位 71.8%，上限只做"画布几乎全空"的兜底）、
四边白边 ≥2 mm、纯黑 ≤2%、最暗 1% ≤0.20。V-11（缩写覆盖率）与 V-12（标号唯一性）
输出 MANUAL，必须人工核。

### 5. 基金技术路线图 → roadmap / scheme（两种版式，先选版式再动手）

技术路线图有两种交付形态，**先问清楚要哪种**，不要默认用其中一种：

| 版式 | API | 特征 | 适用 |
|------|-----|------|------|
| **泳道流程图** | `fig4sci roadmap` / `Roadmap` | 网格对齐、正交箭头、黑白也能读 | 评审要看清「谁在谁之后」的逻辑链；打印稿 |
| **卡片看板** | `fig4sci scheme` / `Scheme` | 横幅 + 分区卡片 + 内嵌小图 + 图例 | 申请书首页、答辩首屏、要「好看」的场合 |

```bash
fig4sci roadmap --demo imn                        # 泳道版（IMN，周武省自然 V5 图1 复刻）
fig4sci roadmap --spec my_roadmap.json --out figs/   # 声明式 spec
fig4sci scheme  --demo imn                        # 卡片看板版（横幅 + 四卡 + 内嵌小图）
```

**泳道版**：节点用 grid 坐标 `(row, col, colspan)` 声明，`kind` 决定配色，
`add_band()` 加泳道，`link()` 自动正交走线并避让方框；跨泳道长连接用 `route="right"`，
一对多分叉用 `route="bus"`。

```python
from fig4sci import Roadmap
rm = Roadmap(title="技术路线", rows=3, cols=4)
rm.add_band(0, 0, "研究内容一")
rm.add_node("a", "数据队列", 0, 0, kind="data")
rm.add_node("b", "特征提取", 1, 1, kind="process")
rm.add_node("c", "预测模型", 2, 2, kind="model")
rm.link("a", "b").link("b", "c")
rm.finalize("figs/roadmap", formats=["png", "pdf"], dpi=600)
```

**卡片看板版**：自由坐标（pt，原点左上，与 PPT 一致），图元 `banner` / `card` / `spark` /
`legend` / `net` / `zone` / `pill` / `vbar` / `arrow` / `chain` / `deco`。

```python
from fig4sci import Scheme, imn_board
from fig4sci.scheme import BLUE, GREEN

s = Scheme(width=1060, height=660, title="图 1　技术路线图")
s.banner(0, 0, 1060, 46, "课题名称", meta="队列规模 · 随访")
s.card(212, 62, 560, 112, title="多模态数据集构建", badge="研究内容 1",
       body="要点一\n要点二", accent=BLUE)
s.spark("km", 568, 77, 190, 82, accent=GREEN)      # 内嵌小图：area/sigmoid/bars/heat/blocks/km/net
s.save("figs/board", formats=["png", "pdf"], dpi=600)

imn_board().save("figs/imn_board")                 # 或直接用内置整图
```

**中文自动选 Microsoft YaHei/SimHei**，无需手动设字体。完整规范见 `references/roadmap.md`。

## 代码与产物位置

| 内容 | 路径 |
|------|------|
| 包源码 | `kunai/packages/fig4sci/fig4sci/`（`style` `layout` `plots` `roadmap` `scheme` `safety` `paths` `cli` `validate` `pdf_audit`） |
| 示例脚本 | `kunai/packages/fig4sci/fig4sci/demos/figure_*/`（与上游逐字一致；含 `figure_TechRoadmap`） |
| 成图 | `<kunai根>/data/_outputs/fig4sci/<示例名>/` |
| 安装（已装好） | `pip install -e kunai/packages/fig4sci` |

## API 速查

| 函数 / 常量 | 作用 | 关键参数 |
|------|------|----------|
| `apply_publication_style(style, **ov)` | 写 rcParams：去上/右框线、无框图例、Arial、墨色、`svg.fonttype=none`、`pdf.fonttype=42` | `"bars"` / `"compact"` / `"paper"` / `font_size=24` |
| `PASTEL_SEMANTIC` / `PASTEL_FILLS` | **纸感双层板**：fill 铺底 / edge 描边 / accent 只给两处 | 键名按语义：`data` `encoder` `fuse` `ours` `base` `warn` `ok` `ink` |
| `panel_card(ax, x, y, w, h, fill, title)` | 圆角卡片容器 + 顶部加粗小标题 | `style="solid"/"dashed"`、`rounding=`、`title_pad_frac=` |
| `panel_label(ax, "a", anchor=)` | 面板标号；同图锚点锁定并避开标题 | `anchor="left-top"/"bottom-center"/"custom"` |
| `tensor_block(ax, x, y, w, h, n=3)` | 叠片张量块（特征图/权重的标准形状） | `dims="H × W × C"`、`depth_x/depth_y` |
| `stage_ruler(ax, [(x0,x1,name)])` | 底部分段标尺，把模块名搬出卡片 | `y=`、`tick=`、`label_size=` |
| `bus_arrow(ax, start, end)` | 跨卡片母线（1.5 pt 强调色） | `rad=-0.22`、`label=` |
| `legend_box` / `symbol_table` | 图内图例盒/符号表，尺寸按点值换算不跟 xlim 变形 | `cols=`、`loc=`、`title=` |
| `pill_badge(ax, x, y, text)` | 胶囊结论标签，按文字 bbox 自动包边 | `tone="ours"/"warn"/"ok"/"neutral"` |
| `ink_annotation(ax, xy, text)` | 红=失败 / 绿=成立的语义注释，叉/勾用 Path 画不依赖字形 | `kind="fail"/"ok"`、`arrow_from=` |
| `zoom_callout(ax, src, dst)` | 虚线缩放框 + 自动选最近边的连接线；跨画布传 `transform=fig.transFigure` | `frames=True/"src"/"dst"`、`expand=` |
| `mm_figsize(183, 120)` | 按期刊栏宽建图（单栏 89 / 双栏 183） | 返回英寸 tuple |
| `type_size("panel_title", "paper")` | 按 1.07 / 1.00 / 0.75 比例取字号 | `panel_title` / `label` / `footnote` |
| `create_subplots(nrows, ncols, figsize)` | 面板网格，`axes` 压平成一维 | `figsize=(14, 6)` 双栏 |
| `finalize_figure(fig, out, formats, dpi, pad, bbox_inches)` | 建目录 + tight_layout + 多格式导出 | `formats=["png","pdf"]`、`dpi=600` |
| `make_grouped_bar(ax, cats, series, labels, ...)` | 分组柱状（返回 list[BarContainer]） | `series_spread=`、`annotate=` |
| `annotate_bars(ax, bars, fmt)` | 柱顶数值（接受单个或列表） | `fmt="{:.2f}"` |
| `make_trend(ax, x, y_series, labels, ...)` | 折线；(R,N) 重复运行或 (N,2) 均值/标准差自动加带 | `show_shadow=True` |
| `make_forest_plot(ax, labels, est, lo, hi, ...)` | **森林图**（HR/OR/β + CI） | `ref=1.0`、`log_scale=True` |
| `make_heatmap(ax, matrix, ...)` | 热图 + 色条；标注按底色亮度自动黑白 | `cmap="magma"`、`fmt=` |
| `make_scatter` / `make_sphere_illustration` | 散点 / 概念球 | `resolution=280` |
| `add_panel_label(ax, "a")` / `style_dark_image_ax(ax)` | a/b/c 标号（`panel_label` 薄封装）/ 显微图版 | 深色版 `x=0.01, y=0.98, color="white"` |
| `is_dark(hex)` | 判断底色深浅，决定文字黑白 | BT.601 亮度 |
| `interp_monotone` / `label_y_above` | 单调插值防方向错 / 标注避让 | 见 safety 模块 |
| `PALETTE` / `DEFAULT_COLORS_NMI_PASTEL` / `PALETTE_NATURE_*` | 主色板 / 同族柔和板 / 影像·材料·临床·基因组板 | 蓝=主方法，红=基线 |
| `Roadmap` / `draw_roadmap` / `imn_roadmap` | 泳道式技术路线图（网格 + 正交箭头） | `add_node(id,label,row,col,colspan,kind)`、`link(a,b,route=)`、`add_band()`、`finalize()` |
| `Scheme` / `imn_board` / `mix` | 卡片看板式路线图（自由坐标 pt + 图元组合） | `card(title,badge,body,accent)`、`spark(kind)`、`banner()`、`legend()`、`net()`、`save()` |
| `setup_cjk_font` | 自动探测并启用中文字体（YaHei/SimHei…） | 返回选中的字体名 |
| `audit_figure(img, width_mm=, pdf=, min_pt=)` | **成图像素验收**：饱和度/色族/填充色/留白/白边/字号，返回 `AuditReport` | `report.counts`、`report.ready(strict=)` |
| `validate_source` / `audit_pdf` | 预检与 PDF 审计的 Python 入口 | 见 `check` / `audit-pdf` |

数据校验是硬性的：长度不一致、含 NaN/inf、CI 上下界传反、对数轴上非正值，一律抛 `ValueError`，不静默出错图。

## 风格要点（细节见 design-theory.md）

- 蓝 `#0F4D92` 表主方法，绿表改进，红 `#B64342` 表基线，灰作背景；同图不超过 5 色。
- 只留左/下轴线；图例不描框；字号按图的物理尺寸定（大柱状 24，紧凑面板 15~16），**不要靠缩放凑**。
- 导出：线图/示意图优先 SVG 或 PDF（矢量、文字可编辑），显微/热图用 600 dpi PNG/TIFF。
- 多面板「行对齐、列共享 x」；图例独占一个面板比塞进数据面板更干净。
- 图注（legend/caption）与正文分开写：图注自洽可读，不靠正文解释缩写——规范见 `references/figure-legend-conventions.md`。

### 纸感卡片图（架构图/概念图）六条硬约束

数值来自 91 张顶刊/顶会配图的实测分布，不是主观偏好：

1. **饱和度**：彩色像素饱和度中位 ≤ 0.35（语料 0.16），P90 ≤ 0.55；饱和色只留给"本方法"一处。
2. **色数**：填充色 ≤ 6 个；主要色族 ≤ 6（实测中位 6）——**真正的约束是低饱和 + 单一强调色**，
   色族数只是提醒项，靠 `audit-figure` 的 V-04 报 WARN。
3. **纸底不纯白**：容器底用 `#FBF8F2`，正文墨色 `#262626`；纯黑像素占比 ≤ 2%。
4. **字号**：比例 1.07 / 1.00 / 0.75（标题/正文/脚注）；含上下标的公式基准 ≥ 7.2 pt
   （mathtext 的 script 按 0.7 缩放，5 pt 下限反推）。
5. **线型即层级**：实线主流程、虚线放大/补充；同一张图的面板标号只用一种锚点。
6. **图自洽**：图内的算符/状态/缩写必须在符号表里定义，脱离正文可读。

## 常见坑

1. **matplotlib 版本**：kunai 锁 3.9.x（3.10+ 重构 colorizer/norm，与 seaborn 0.13 冲突）。
2. **字体**：本机无 Helvetica 会回退；投稿要求 Arial/Times 时先看 `fig4sci doctor` 的字体行。
3. **usetex**：7 个示例脚本默认开 LaTeX；无 LaTeX 时按 `fig4sci run` 的降级跑，或把 `\texttt{}` 改 `\mathtt{}`。
4. **相对路径**：示例脚本用 `./figures/` 输出，直接 `python plot_xxx.py` 前先 `cd` 到脚本目录。
5. **中文标签**：默认字体缺中文字形，需先设 `font.sans-serif=["Microsoft YaHei","SimHei"]` 再 `apply_publication_style`。
6. **`audit-figure` 只评导出件**：V-07（白边 ≥2 mm）与 V-09（纯黑 ≤2%）对交付用的 PNG/PDF 有效；
   拿别人的论文截图、网页图去跑会大面积误报（截图带页面边框、正文黑字），不要据此改图。
7. **`check` 的 FAIL 不是建议**：`EDITABLE-TEXT`、`EXPORT-VECTOR`、`RASTER-DPI` 这些 FAIL 必须修完再交付。
8. **R 脚本别只查入口文件**：字体与导出设备通常写在 `scaffold.R` 里，`fig4sci-rmd check` 会自动合并再判；
   手工用 `fig4sci check xxx.R` 会误报 FAIL。
9. **面板标号会被裁**：满宽 `add_axes([0, x, 1, w])` 的顶带，`panel_label` 的 -0.06 偏移会推出画布；
   具名锚点已自动夹回白边内，`anchor="custom"` 不做夹取（深色图版要精确落位时用它）。
10. **mathtext 一律用 `r"..."`**：`"$g<\tau$"` 里的 `\t` 会先被 Python 吃掉，
    渲染成 `g < au`——看着像希腊字母，错得不出声。`fig4sci check` 的 `MATHTEXT-ESCAPE` 会报 WARN。
11. **`\mathbb{R}` 与 Arial 不同族**：公式里的双线体在无衬线正文旁边会显得突兀；
   维度标注建议写成「`$x$` + 纯文本 `H × W × C`」，与语料一致。
12. **技术路线图别手设 Arial**：`Roadmap` 内部已调 `setup_cjk_font()` 自动选中文字体；
   若在外面先调 `apply_publication_style()`（Arial 优先）会把中文变方框——路线图走独立 API，不要混用。

## Related files

| File | Open when |
|------|-----------|
| [references/figure-contract.md](references/figure-contract.md) | **动笔前**：图要服务哪个科学结论、面板怎么拆 |
| [references/api.md](references/api.md) | 函数签名、色板、校验规则、自检命令 |
| [references/tutorials.md](references/tutorials.md) | 四个端到端流程（分组柱、消融柱、多面板趋势、双色图热图） |
| [references/chart-types.md](references/chart-types.md) | 图型库：雷达、3D 球、森林图、split-axis、双栏多面板 |
| [references/common-patterns.md](references/common-patterns.md) | 版式图案、图例列、印刷安全柱状 |
| [references/design-theory.md](references/design-theory.md) | 字体与导出策略、配色理由、顶刊版式逻辑 |
| [references/figure-legend-conventions.md](references/figure-legend-conventions.md) | 写/审图注与表注 |
| [references/nature-article-requirements.md](references/nature-article-requirements.md) | 投 Nature 系列的尺寸/字体/文件规范 |
| [references/nature-2026-observations.md](references/nature-2026-observations.md) | 顶刊 2026 图版原型观察（示意主导、深色图版等） |
| [references/qa-contract.md](references/qa-contract.md) | 投稿前 QA 清单与 FAIL/WARN 处置口径 |
| [references/asset-adaptation.md](references/asset-adaptation.md) | 复用他人图/脚本/预览图时的改造边界 |
| [references/template-catalog.md](references/template-catalog.md) | 五类已验证模板的列约定与改造要点；对应命令 `fig4sci template` |
| [references/roadmap.md](references/roadmap.md) | **画基金技术路线图时必读**：节点类型/grid 布局/箭头/中文字体/IMN 复刻 spec |
| [references/demos.md](references/demos.md) | 30 个内置示例的图型索引与移植注意 |
| [references/r-workflow.md](references/r-workflow.md) | **走 R 时**：Rscript 契约、theme/save 函数、patchwork 版式、ComplexHeatmap 导出 |
| [references/backend-selection.md](references/backend-selection.md) | 选 Python 还是 R、后端互斥规则 |
| [references/r-template-index.md](references/r-template-index.md) | 从私有 R 模板库改造时的图族检索与隐私边界 |

## R 后端：走 `fig4sci-rmd`（同仓独立包）

R / ggplot2 不在本包里实现，由 `packages/fig4sci-rmd`（命令 `fig4sci-rmd`）承接，两边共用一套版式契约与后端偏好：

```bash
fig4sci-rmd doctor              # Rscript / ggplot2 / patchwork / 模板语法自检
fig4sci-rmd new forest --out .  # 落地模板（scaffold.R + forest.R）
fig4sci-rmd run forest.R        # Rscript --vanilla 执行，收集 PDF/SVG/PNG
fig4sci-rmd check forest.R      # R 源码预检（自动并入 scaffold.R 再跑 20 项规则）
fig4sci-rmd backend r           # 记住「这个项目用 R 出图」
```

**R-only 执行规则**：一旦选定 R，绘图、预览、导出、视觉核查全部在 R 内完成；R 缺失就停下报依赖，
**不许用 matplotlib 重画一个"差不多"的版本**。R 侧规范见 `references/r-workflow.md`。

## 边界（已归档，不在两个包的范围）

- **AI 图形摘要与 OpenRouter 生图**（`ai-graphical-abstract-workflow.md`、`openrouter-image-generation.md`、
  `generate_openrouter_schematic.py`）：涉及外部图像 API 与政策审查，不属出图库职责。
- **声明式路由清单**（`manifest.yaml`、`agents/`、`evals/`、`static/`）：原 skill 的多后端路由机制，
  现由「fig4sci（Python）+ fig4sci-rmd（R）」两个明确入口取代。

以上文件都保留在 `_archive/skills/nature-figure-20261118/`，需要时直接取用。

## 许可

CC BY-NC 4.0（署名-非商业性使用）。论文、教学、内部科研可自由使用；**对外商业售卖或收费服务前须确认授权**。
