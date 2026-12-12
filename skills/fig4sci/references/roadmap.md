# 技术路线图（fig4sci.roadmap）

基金申请书（国自然/省自然/重点研发）的「研究方案」页需要一类**非统计图**：
分层泳道 + 圆角方框 + 箭头 + 全中文的流程示意图。它与论文结果图（柱状/生存/热图）目标不同——
要表达「研究内容如何层层推进」，而非数据分布。本文件是用 `fig4sci.roadmap` 画这类图的规范。

## 何时用

- 触发词：技术路线、研究路线、技术路线图、研究方案图、基金标书图、flowchart。
- 与统计图的分工：结果数据 → 用 `make_*` 系列；研究设计/流程 → 用 `Roadmap`。
- 姊妹包 `fig4sci-rmd` 不管这个（R 侧无此需求）。

## 快速上手

```bash
fig4sci roadmap --demo imn                          # 内置复刻，先看效果
fig4sci roadmap --spec my_roadmap.json --out figs/  # 自定义声明式 spec
```

```python
from fig4sci import Roadmap

rm = Roadmap(title="技术路线图", rows=3, cols=4)
rm.add_band(0, 0, "研究内容一")
rm.add_node("q", "数据队列", 0, 0, kind="data")
rm.add_node("m", "方法", 1, 1, kind="process")
rm.add_node("o", "输出", 2, 2, kind="model")
rm.link("q", "m", "输入").link("m", "o")
rm.finalize("figs/roadmap", formats=["png", "pdf"], dpi=600)
```

## 核心概念

### 网格布局（零重叠的关键）

节点位置用 `(row, col, colspan)` 描述，`row` 从上往下 0 开始，`col` 从左往右 0 开始。
引擎**先量文字包围盒再定列宽行高**（不是把画布按 rows×cols 等分），所以框一定装得下字、
同列框左右边界严格共线、同行框等高。**不要手工算坐标**。

- `rows` / `cols`：网格规模，决定画布比例。典型技术路线 8~9 行 × 5~6 列。
- `colspan`：横跨列数，用于宽节点（如"多模态融合"跨越三列）。
- `add_band(row_start, row_end, label)`：把连续若干行圈成泳道，左侧写研究内容标题。

### 节点类型（决定配色语义）

| kind | 含义 | 配色 | 典型内容 |
|------|------|------|----------|
| `data` | 数据/输入 | 浅蓝底深蓝边 | 队列、数据集、临床指标、舌面象 |
| `process` | 处理步骤 | 白底蓝边 | 数据清洗、特征提取、注意力 |
| `model` | 模型/核心方法 | 深蓝底白字 | 融合模型、多任务学习、MIL |
| `output` | 输出/结果 | 浅绿底绿边 | 风险分层、证候分类、自发缓解 |
| `decision` | 判断/分支 | 浅红底红边 | 确诊、干预、是否复发 |
| `note` | 说明 | 灰底灰边 | 注释、样本量说明 |

想覆盖单节点配色：`add_node(..., face="#...", edge="#...", text_color="#...")`。

### 箭头（自动走方框边缘）

`link(source, target, label="", route="auto")`

- 引擎按两框相对位置自动选边，**所有箭头都是横平竖直的折线**（HVH/VHV），水平段落在行间隙、
  垂直段落在目标框的 x 范围内，因此不会斜穿方框。
- `route` 四种取值：
  - `auto`：默认，按相对位置自动选边；
  - `bus`：一对多分叉共用一条水平干线（结局分三种转归用它，别画扇状斜线）；
  - `right`：沿最后一列中线下行，用于跨泳道的长连接（**要求末列在源与目标之间留空**，
    否则会压框）；
  - `vh` / `hv`：强制竖直 / 水平优先。
- `label` 写在箭头中点（带白底防遮挡），用于"病例入组""风险分层"等。
- `rad` 设非零可画弧线，处理回流/反馈箭头。
- 引用未注册节点会在 `draw()` 时抛 `ValueError`（早失败，不出错图）。

### 中文字体（开箱即用）

`Roadmap.__init__` 自动调 `setup_cjk_font()`，按优先级选中第一个已安装字体：
`Microsoft YaHei > SimHei > Noto Sans CJK SC > Source Han Sans SC > PingFang SC > …`。
**不要**在画路线图前调 `apply_publication_style()`（Arial 优先会把中文变方框）。
若无任何中文字体，回退 DejaVu Sans 并缺字——`fig4sci doctor` 的字体行可排查。

### 导出

`finalize(out_path, formats=["png","pdf"], dpi=600)` 复用 `finalize_figure`：
自动建目录、`bbox_inches="tight"` 按内容裁剪、PDF/SVG 文字可编辑、`svg.fonttype=none` / `pdf.fonttype=42`。
技术路线图主要用于插入 Word 申请书，建议 `formats=["png","pdf"]`、dpi 300~600。

## 声明式 spec（可存档、可复现）

整张图可由 JSON spec 描述，便于版本管理与复用：

```python
spec = rm.to_spec()          # dict：title/rows/cols/bands/nodes/edges
Roadmap.from_spec(spec)      # 还原
draw_roadmap("spec.json", "out/fig1")  # 直接从文件出图
```

`fig4sci roadmap --spec spec.json` 走的就是这条路径。评审要复现时只需这份 JSON。

## 内置复刻：IMN 技术路线图

`fig4sci.roadmap.imn_roadmap()` 复刻周武广东省自然科学基金（面上）V5 申请书图1
（项目：基于跨模态深度学习的特发性膜性肾病风险分层与证候分类多任务预测研究）。
结构为「研究队列 → 研究内容1（证候/理化/舌面象关联）→ 研究内容2（病理 MIL）→
研究内容3（多模态融合+多任务）→ 结局分支」，21 节点 / 20 边 / 5 泳道。

用它作模板的方法：`spec = imn_roadmap().to_spec()`，把 `nodes` 里的 `label` 换成你的研究内容，
按需增删 `edges`，再 `draw_roadmap(spec, ...)`。**保留 kind 语义**即可继承配色规范。

> 注：原图为 ima 知识库内嵌图片，无法直接下载；此处依据文档 OCR 还原节点与连线关系，
> 版式为等价重建而非像素级复制。

## 卡片看板版（fig4sci.scheme）

泳道流程图适合讲逻辑，但申请书首页、答辩首屏往往需要另一种：**横幅 + 分区卡片 + 内嵌小图**。
`Scheme` 用自由坐标（pt，原点左上、y 向下，与 PPT 一致）拼图元，不做自动排版。

```bash
fig4sci scheme --demo imn            # 内置 IMN 卡片看板（横幅 + 四张研究内容卡 + 目标卡 + 创新点条）
```

```python
from fig4sci import Scheme
from fig4sci.scheme import BLUE, GREEN, RED, ORANGE, PURPLE, mix

s = Scheme(width=1060, height=660, title="图 1　技术路线图")
s.banner(0, 0, 1060, 46, "课题名称", meta="回顾 500 例 · 前瞻 200 例", fill="#1B3A5C")
s.card(212, 62, 560, 112, title="多模态数据集构建", badge="研究内容 1",
       body="要点一\n要点二", accent=BLUE)
s.spark("km", 568, 77, 190, 82, accent=BLUE)       # 卡内小图
s.legend([("高风险", RED), ("低风险", BLUE)], 924, 160)
s.save("figs/board", formats=["png", "pdf"], dpi=600)
```

### 图元

| 图元 | 用途 | 关键参数 |
|------|------|----------|
| `banner(x,y,w,h,title,meta)` | 顶部深色横幅 | `fill` 主色、`meta` 右侧指标小字 |
| `card(x,y,w,h,title,badge,body,accent)` | 分区卡片（淡底 + 同色细边 + 编号徽章） | `badge` 编号、`fill=WHITE` 变白底 |
| `zone(x,y,w,h,title,fill)` | 大色块分区（申请书图1 那种绿区/黄区） | `title_pos="left/right/center"`、`dashed` |
| `pill(x,y,w,h,text,fill)` | 圆角实心标题条 | 顶部「队列1 / 队列2」 |
| `vbar(x,y,w,h,text)` | 窄竖条 + 竖排文字 | 左侧「临床」「舌面象」 |
| `box(x,y,w,h,text)` | 小方框（流程节点） | `dashed=True` 虚线 |
| `spark(kind,x,y,w,h,accent)` | 卡片内嵌小图 | `area` `sigmoid` `bars` `heat` `blocks` `km` `net` |
| `net(x,y,w,h,layers)` | 神经网络示意（层节点 + 全连接细线） | `layers=(5,7,3)`、`highlight=(0,)` 标红输出 |
| `legend(items,x,y)` | 图例 | `kind="dot/square/ring/line"` |
| `deco(kind,x,y,w,h)` | 示意图占位 | `tongue` 舌象、`slide` 病理切片、`grid` 特征网格、`texture` 组织纹理 |
| `arrow` / `chain` | 直线箭头 / 正交折线箭头 | `dashed=True` 表示推断关系 |
| `dot` / `text` / `vtext` | 分支小圆点 / 文字 / 竖排文字 | `bg=` 给文字加底色盖住连线 |

配色常量：`RED` `RED_L` `GREEN` `GREEN_L` `YELLOW_L` `BLUE` `BLUE_L` `BLUE_M` `PURPLE`
`PURPLE_L` `GRAY` `LINE`；`mix(c1, c2, t)` 生成卡片淡底（`mix(accent, WHITE, 0.92)`）。

### 版式原则（照这个来就不会丑）

1. **一条横幅定调**：深色横幅 + 白字，右侧放队列规模这类硬指标。
2. **左输入、中方法、右产出**：三列宽度 0.16 / 0.54 / 0.24，列间距 16~26 pt，不要贴边。
3. **每个研究内容一张卡，卡里配一个相关小图**（KM 曲线配生存、热图配注意力、bars 配贡献度），
   比纯文字有信息量；小图宽度占卡宽 1/3 即可，别铺满。
4. **主题色只用四个**，一一对应研究内容；卡片底用 `mix(accent, WHITE, 0.92)`，边框 0.60。
5. **底部一条收口**（创新点 / 图例），把上方散落的颜色统一起来。
6. 图题放画布最下方居中，格式「图 1　xxx」（全角空格分隔）。

## 质量检查清单

交付前逐条确认：

1. 中文无方框/乱码（若缺字，检查 `setup_cjk_font()` 返回值）。
2. 节点无重叠（grid 坐标不冲突；`colspan` 不越界）。
3. 箭头两端都连到方框边缘，方向符合研究推进顺序。
4. 泳道标签与研究内容一一对应。
5. `formats` 至少含一个矢量（pdf/svg）或 dpi ≥ 300 的 png。
6. 逻辑顺序：数据 → 方法 → 模型 → 输出，不要出现倒序箭头。
7. 卡片版：卡片之间至少留 12 pt，正文不压内嵌小图，右侧卡片底部不留大片空白。
8. 卡片版：主题色不超过 4 个，同一研究内容在所有版式里用同一个色。
9. 两种版式都别用默认 matplotlib 蓝橙红——那是"没设计"的信号。
