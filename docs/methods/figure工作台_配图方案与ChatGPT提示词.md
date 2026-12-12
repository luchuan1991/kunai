# figure 工作台 · 配图方案与 ChatGPT 提示词手册

> 用途：给「figure 工作台」出一套宣发与介绍配图。全程用 ChatGPT 图像生成（GPT-4o / DALL·E 3），按编号逐条发提示词即可。
> 版本：v1 · 2026-11-26 · 共 12 张图，P0 4 张、P1 5 张、P2 3 张。

---

## 0. 这份文档怎么用

三步，别跳：

1. **开新会话**，先把第 1 节的「项目上下文」整段粘贴进去（一次就够，之后同一个会话里一直有效）。
2. 从第 4 节按 **P0 → P1 → P2** 逐条发提示词，**一次只发一张**。合并发会串味。
3. 出图后对着第 6 节「验收清单」打勾，不合格的用第 5 节「改图三句式」返工。

**先明确一件事**：ChatGPT 出的图是**概念插画**，只能用于封面、公众号、海报、产品页。**绝对不能当论文 Figure**，也不能让它画出"像真的一样"的数据图。理由见第 7 节红线。

---

## 1. 项目上下文（复制这段，开新会话先发）

```text
我在做一个叫 figure 工作台的东西，需要一套视觉配图，你负责出图。

它是什么：
科研人员（临床医生、研究生）在各类生物信息云平台上看到一张作图卡片，截图保存后
往往无法用于投稿——分辨率不够、配色不可控、图例被截断、字体是网页字体。
figure 工作台把「Excel 原始数据 + 平台截图」一起丢进去，输出四件套：
PNG（300dpi、RGB、无 alpha）、PDF（字体嵌入）、SVG（文字可编辑）、TIFF（LZW），
外加一份记录数据事实与口径的复现说明。目前已经覆盖 184 类图，
包括箱线图族、网络图族、韦恩图族、热图族、地图族、排序分析与富集分析。

它解决的核心痛点只有一句：
「平台给的图好看但投不了稿，自己画又不会代码。」

视觉上要传达三层意思：
1. 从「乱的、截图的、不能投的」变成「齐的、矢量可编辑的、能直接投稿的」；
2. 干净、克制、接近期刊制图的审美，不要互联网产品的花哨；
3. 可信——这是科研工具，不能做得像营销海报。

美术方向统一用：扁平矢量插画（flat vector illustration）+ 轻微纸感颗粒，
细线条（1.5–2px），大留白，配色克制。不要 3D 卡通、不要渐变光效、
不要赛博霓虹、不要 corporate memphis 那种圆头小人。

所有图都不要出现任何文字、字母、数字、logo、水印——文字我后期自己加。
```

---

## 2. 全局视觉规范

### 2.1 配色（三套，按场景选一套，不要混）

| 名称 | 主色 | 辅色 | 背景 | 用在哪 |
|---|---|---|---|---|
| **A 期刊蓝**（默认） | `#1B2A41` 深海军蓝 | `#C2454D` 砖红 · `#E8DCC8` 沙色 | `#FAF8F4` 米白 | 封面、产品页、海报 |
| **B 冷静灰** | `#2F3438` 石墨 | `#6B98C4` 灰蓝 · `#D6D6D6` 浅灰 | `#FFFFFF` 纯白 | 功能说明图、内文插图 |
| **C 暖夜** | `#0E1626` 夜蓝 | `#E8A34A` 台灯暖光 · `#3B6E7A` 屏幕青光 | `#0E1626` 深底 | 场景情绪图（C 组） |

> 热图/网络图这类图形本身，用期刊常见的红蓝发散色（`#C2454D` ↔ `#3976B0`），
> 不要用彩虹色（jet），那是要被审稿人挑的。

### 2.2 构图规则

- **留白 ≥ 40%**。科研工具图最怕塞满。
- **单一视觉焦点**，不要三角构图堆三个重点。
- 图内元素风格统一：要么全线条，要么全色块，别混。
- 人物一律**不露正脸**（背影、侧后方、或只画手），避免像 stock photo。

### 2.3 尺寸与比例（ChatGPT 只认这三种，写进 prompt）

| 比例 | ChatGPT 出图尺寸 | 用途 |
|---|---|---|
| 16:9 横 | 1792 × 1024 | 封面首图、公众号头图、PPT 首页 |
| 3:4 竖 | 1024 × 1792 | 招生海报、朋友圈、视频号封面 |
| 1:1 方 | 1024 × 1024 | 图标、头像、产品页小卡 |

### 2.4 绝对禁止项（写进每一条 prompt 的结尾）

```text
no text, no letters, no numbers, no words, no logos, no watermarks,
no readable charts with fake data, no 3D cartoon characters,
no neon, no lens flare, no drop shadows, no rounded-corner cards,
no stock-photo people, no AI-generated faces in close-up
```

---

## 3. 图清单总表

叙事线：**痛点 → 能力 → 产出 → 信任**。12 张按这个顺序排，别打乱。

| 编号 | 名称 | 比例 | 优先级 | 用在哪 | 含文字？ |
|---|---|---|---|---|---|
| **A 组｜主视觉** | | | | | |
| A1 | 从乱到齐（主封面） | 16:9 | **P0** | 公众号头图、落地页首屏、PPT 封面 | 否 |
| A2 | 竖版主视觉 | 3:4 | P1 | 招生海报、朋友圈 | 否 |
| A3 | 应用图标 | 1:1 | **P0** | favicon、小程序图标、文档页眉 | 否 |
| **B 组｜能力说明** | | | | | |
| B1 | 输入：表格 + 截图 | 1:1 | P1 | 产品页「第一步」 | 否 |
| B2 | 像素级复现对照 | 16:9 | P1 | 产品页「第二步」、最有说服力的一张 | 否 |
| B3 | 四件套输出 | 16:9 | **P0** | 产品页「第三步」、公众号内文 | 否 |
| B4 | 图库墙（184 类） | 16:9 | **P0** | 展示覆盖面、招生页 | 否 |
| **C 组｜场景情绪** | | | | | |
| C1 | 凌晨两点的改图 | 3:4 | P1 | 痛点共鸣、文章开头 | 否 |
| C2 | 审稿意见：图不合格 | 1:1 | P2 | 痛点二、案例铺垫 | 否 |
| C3 | 课题组共享成果 | 16:9 | P2 | 团队版/机构版售卖页 | 否 |
| **D 组｜装饰** | | | | | |
| D1 | 流程横条 | 16:9（可裁切） | P2 | 公众号文章分隔、PPT 过渡页 | 否 |
| D2 | 空状态占位图 | 1:1 | P2 | Web 应用空列表 | 否 |

**优先级说明**：P0 是"没有它整个宣发就立不住"的四张，先出这四张再去补别的。

---

## 4. 逐图提示词

每条都是**完整可复制**的英文 prompt。中文是给你自己看的说明，不用发。

---

### A1 · 从乱到齐（主封面）｜16:9 ｜P0

**画面**：左边一团皱巴巴、歪斜、颜色发灰的图表（截图感），穿过中间一道光带，右边变成整齐排列、色彩克制、带细边框的"期刊图版"。

```text
Editorial illustration, wide 16:9 composition, flat vector style with subtle paper grain.

LEFT THIRD: a chaotic pile of scientific figures — scatter plots, box plots, a network
diagram, a heatmap grid, a Venn diagram — overlapping at slight angles, slightly
crumpled and faded, rendered in muted grey and dusty teal, as if screenshotted and
low resolution.

CENTER: a narrow vertical band of clean white light passing through the pile, like a
sheet of translucent tracing paper standing upright.

RIGHT TWO THIRDS: the same six figures, now perfectly aligned in a neat 3 by 2 grid,
crisp and flat, each enclosed in a thin hairline frame like a journal plate. Palette
limited to deep navy #1B2A41, brick red #C2454D, warm sand #E8DCC8 and white.

Background: off-white #FAF8F4 with very light paper texture. Strokes 1.5px. No gradients
inside the figures themselves. Soft even studio lighting, no shadow drama.

no text, no letters, no numbers, no words, no logos, no watermarks, no readable charts
with fake data, no 3D cartoon characters, no neon, no lens flare, no drop shadows.
```

**后期**：右侧图版上方加一行小字「从截图到投稿级」，字号 24pt，颜色 `#1B2A41`。

---

### A2 · 竖版主视觉｜3:4 ｜P1

**画面**：同一主题的竖构图——上方是杂乱的截图堆，一路向下"沉"成整齐的图版，底部留大片空白放标题。

```text
Editorial illustration, tall 3:4 portrait composition, flat vector, subtle paper grain.

TOP HALF: a drifting cloud of messy scientific figures — faded, overlapping, slightly
rotated, in muted greys and pale teal — as if floating dust of screenshots.

MIDDLE: they funnel downward through a soft horizontal light band and re-emerge below as
a tidy vertical stack of four framed plates: a box plot, a network node graph, a
triangular heatmap and a world map, all crisp, flat, in deep navy #1B2A41, brick red
#C2454D, warm sand #E8DCC8 on off-white #FAF8F4.

BOTTOM THIRD: intentionally empty off-white space, no elements, reserved for a headline.

Thin 1.5px strokes, generous negative space, no gradients inside the figures.

no text, no letters, no numbers, no words, no logos, no watermarks, no readable charts
with fake data, no 3D characters, no neon, no drop shadows.
```

**后期**：底部空白区放标题「figure 工作台」+ 副标题一行。

---

### A3 · 应用图标｜1:1 ｜P0

**画面**：深色圆角方形底，2×2 四个白色线稿小图版（箱线图、散点、网络点簇、热图矩阵）。小尺寸下要认得出。

```text
Minimal app icon, 1:1 square, rounded-square background in deep navy #1B2A41.

Centred mark: four small chart symbols arranged in a precise 2 by 2 grid with even
spacing — top-left a box plot, top-right a scatter with a fitted line, bottom-left a
cluster of connected network nodes, bottom-right a small square heatmap grid with mixed
filled cells. All drawn as line symbols in pure white #FFFFFF and warm sand #E8DCC8,
2px even strokes, rounded line caps, generous negative space around the 2 by 2 block.

Flat vector, perfectly symmetric, crisp edges, no gradient, no shadow, must stay legible
when scaled down to 32px.

no text, no letters, no numbers, no words, no logos, no watermark, no 3D, no gloss.
```

**后期**：导出 1024 后自己缩 512 / 256 / 64 / 32 四档，检查 32px 是否糊。

---

### B1 · 输入：表格 + 截图｜1:1 ｜P1

**画面**：左上一张方格纸（抽象表格），右上一张"截图"框，两个箭头汇入下方一个简洁的"工作台"平面，平面下方吐出一张干净图版。

```text
Flat vector diagram, 1:1 square, technical and calm, on white #FFFFFF.

TOP LEFT: a sheet of graph paper seen flat, with an abstract table of rows and columns
drawn as thin grid lines, a few cells filled in warm sand #E8DCC8, no content.

TOP RIGHT: a slightly tilted rounded rectangle representing a screenshot, containing an
abstract faded chart shape, edges soft, rendered in pale grey.

Both feed with two thin navy arrows (#1B2A41, 1.5px, small solid arrowheads) into a
horizontal slab in the middle — a simple grey workbench surface drawn in one-point
perspective, with a subtle 2px top edge highlight.

BOTTOM: one clean framed figure emerges downward from the slab: a small box plot plate
in navy and brick red #C2454D, hairline frame.

Lots of white space, no decoration, alignment strict and grid-like.

no text, no letters, no numbers, no words, no logos, no watermark, no readable chart
labels, no 3D characters, no gradients, no shadows.
```

---

### B2 · 像素级复现对照｜16:9 ｜P1（最有说服力的一张）

**画面**：左右两张同一张图的对照——左边模糊偏色、图例被裁，右边清晰、配色统一、图例完整。中间一条竖直虚线分开，右上角一个放大镜圈出边缘细节。

```text
Flat vector comparison illustration, wide 16:9, on off-white #FAF8F4.

SPLIT vertically by a thin dashed line in light grey at the exact centre.

LEFT PANEL: the same chart rendered BADLY — visibly pixelated edges, washed-out
desaturated colours, legend partially cut off at the frame edge, thin grey border
slightly crooked. The chart is a box plot with five groups.

RIGHT PANEL: the identical box plot rendered PERFECTLY — crisp vector edges, controlled
palette of navy #1B2A41 and brick red #C2454D, complete legend, perfectly straight
hairline frame, generous internal padding.

TOP RIGHT: a circular magnifier lens over the right panel's axis corner, showing 3x
enlarged crisp vector strokes compared to a small inset of blurry pixels on the left.

Thin 1px strokes everywhere, flat, no gradients, strict symmetry between panels.

no text, no letters, no numbers, no words, no logos, no watermark, no readable axis
labels, no 3D, no shadows, no glossy effects.
```

**注意**：这张最容易出问题——ChatGPT 常把左右画成两张不同的图。若不一致，用第 5 节的「只改左半」句式返工。

---

### B3 · 四件套输出｜16:9 ｜P0

**画面**：四张一模一样的图版并排，每张下面压着不同的"载体"暗示——位图方块、矢量曲线、印刷纸、胶片。不用写字，靠形态区分。

```text
Flat vector illustration, wide 16:9, on white #FFFFFF, quiet and precise.

Four identical small chart plates (a triangular heatmap) arranged in a single row with
equal spacing, each in a thin hairline frame, palette navy #1B2A41, brick red #C2454D,
warm sand #E8DCC8, pale blue #6B98C4.

Under each plate, a different abstract carrier hint, drawn small and monochrome:
1. a tiny grid of squares (pixel lattice)
2. a smooth continuous curve with anchor points and two bezier handles
3. a sheet of paper with a subtle torn edge
4. a small film strip / layered transparency stack

All carriers in light grey, 1px strokes, sitting like quiet captions beneath each plate.
Strict horizontal alignment, lots of white space above and below.

no text, no letters, no numbers, no words, no file extensions, no logos, no watermark,
no gradients, no shadows, no 3D.
```

**后期**：四张图下面分别加 `PNG 300dpi` `PDF` `SVG` `TIFF`。

---

### B4 · 图库墙（184 类）｜16:9 ｜P0

**画面**：一面由几十张小图版组成的"墙"，疏密有致，暗示覆盖极广；近处几张清晰、远处轻微虚化。

```text
Flat vector illustration, wide 16:9, a gallery wall of scientific figures, on off-white
#FAF8F4.

A 7 by 5 grid of small framed chart plates, tightly but evenly spaced, each containing a
DIFFERENT abstract chart type drawn simply: box plots, scatter with fit line, network
node clusters, circular heatmap, Venn petals, world map with dots, sankey ribbons,
dendrogram, radar, bubble matrix, PCA ellipse, ternary triangle, ridge plot.

All plates use one restrained palette: navy #1B2A41, brick red #C2454D, warm sand
#E8DCC8, pale blue #6B98C4, on white faces with 1px grey frames.

Slight depth cue: the plates in the centre row are fully crisp and slightly larger, the
outer rows fade to 60% opacity and smaller scale, giving a sense of a very large
collection extending beyond the frame.

Strict grid alignment, no rotation, no overlap, no shadows.

no text, no letters, no numbers, no words, no legends, no axis labels, no logos,
no watermark, no gradients, no 3D perspective distortion.
```

---

### C1 · 凌晨两点的改图｜3:4 ｜P1

**画面**：背影视角，医生坐在书桌前，屏幕冷光打在肩上；桌上有凉掉的咖啡、打了批注的打印稿、搭在椅背的听诊器。

```text
Editorial illustration, 3:4 portrait, flat vector with subtle grain, warm-night palette.

A researcher seen from BEHIND at a three-quarter angle, shoulders and back of head only,
no face visible, sitting at a plain wooden desk at night. The only light sources are a
monitor casting cool teal glow (#3B6E7A) on the person's silhouette, and a single warm
desk lamp (#E8A34A) pooling on the desk surface.

On the monitor: an abstract chart shape, no readable content, soft glow.

On the desk: a cold cup of coffee, a printed manuscript with a few hand-drawn marginal
marks, a pencil, and a stethoscope draped over the chair back. Deep navy #0E1626 shadows
dominate; the room beyond the lamp is nearly black.

Composition: the figure occupies the lower left, the screen glow upper right, generous
dark negative space at the top of the frame.

no text, no letters, no numbers, no words, no logos, no readable screen content,
no AI-generated detailed face, no neon, no lens flare, no photorealistic render.
```

**注意**：明确写 "no detailed face"，否则会出一张假人脸的 stock photo。

---

### C2 · 审稿意见：图不合格｜1:1 ｜P2

**画面**：一张打印的稿件，某张图被红笔圈出并打了个叉，旁边一叠便签。只有形状，没有字。

```text
Flat vector illustration, 1:1 square, on white #FFFFFF, restrained and slightly wry.

A printed manuscript page lying at a small angle on a desk, seen from above. One figure
on the page is circled heavily in red (#C2454D) pencil and marked with a large cross.
The rest of the page is abstract grey text lines, unreadable.

Beside the page: a small stack of sticky notes, a red pencil lying diagonally, a corner
of a coffee cup entering the frame from the right edge.

Top-down flat lay, soft natural light from the left, minimal shadows, lots of white space
around the paper.

no text, no letters, no numbers, no words, no readable manuscript content, no logos,
no watermark, no photorealism, no hands.
```

---

### C3 · 课题组共享成果｜16:9 ｜P2

**画面**：俯视会议桌，四个人围坐（只画头顶和肩线），桌面摊着几张图版和一台笔记本，指向同一张图。

```text
Flat vector illustration, wide 16:9, top-down bird's-eye view of a meeting table,
on off-white #FAF8F4.

Four people around a rectangular table, drawn from directly above as simple rounded
shapes for heads and shoulder arcs only — no faces, varied in muted clothing colours
(navy, sand, grey, brick red).

On the table: three printed chart plates, a laptop seen from above showing an abstract
chart, two pencils, a notebook, a glass of water. One person's hand reaches toward one
of the plates, index finger extended.

Strict top-down geometry, flat colour fills, 1.5px outlines, no shadows except a very
soft even ambient darkening at the table edge.

no text, no letters, no numbers, no words, no logos, no watermark, no faces, no
photorealism, no 3D render.
```

---

### D1 · 流程横条｜16:9 ｜P2

**画面**：三到四个极简符号横向排开，用细线连接，适合裁成 1200×200 的横条。

```text
Flat vector horizontal process strip, wide 16:9, on white #FFFFFF, extremely minimal.

A single horizontal line of thin navy #1B2A41 running through the centre, connecting
four small circular nodes spaced evenly.

Each node holds one tiny pictogram in navy line style, 2px strokes:
1. a stack of paper sheets
2. a magnifier over a grid
3. four nested frames
4. a checkmark inside a circle

Node circles are 44px diameter with 1px outline, empty white fill, the connecting line
passes behind them. Nothing else in the frame — pure white above and below, so it can be
cropped to a thin banner.

no text, no letters, no numbers, no words, no logos, no watermark, no gradients,
no shadows, no 3D.
```

---

### D2 · 空状态占位图｜1:1 ｜P2

**画面**：一个空白的图框里长出几根细线，像"还没画完"，用于 Web 端空列表。

```text
Flat vector empty-state illustration, 1:1 square, on white #FFFFFF, quiet and friendly
without being cute.

Centred: an empty rectangular frame with a hairline grey border and two crop marks at
opposite corners, like an empty plate waiting for a figure. Inside the frame, three faint
construction lines and a small crosshair suggest a chart that has not been drawn yet.

Below the frame, a single small pencil drawn in navy #1B2A41 line style, lying at a slight
angle. Everything else is empty white space.

1.5px strokes, no fills except the frame face which is pure white, no shadows.

no text, no letters, no numbers, no words, no logos, no watermark, no gradients,
no 3D, no cute mascot, no facial features.
```

---

## 5. 生成与迭代流程

### 5.1 一次一张，别合并

ChatGPT 一次只能认真处理一张图。把 A1 和 B3 塞进一条消息，出来的必然是折中产物。

### 5.2 改图三句式（比重新描述有效得多）

| 想要的效果 | 就这么说 |
|---|---|
| 构图保留，换风格 | `Keep the exact composition and layout. Re-render it in a flatter, more minimal vector style with fewer details.` |
| 只改一块 | `Change ONLY the right two-thirds. Keep the left side, the light band and the background exactly as they are.` |
| 太满 / 太空 | `Remove about half of the elements and increase the white space. Keep the composition balanced.` |
| 颜色不对 | `Recolour using only these four values: #1B2A41, #C2454D, #E8DCC8, #FAF8F4. Do not introduce any other hue.` |
| 出现文字了 | `Remove all text-like marks completely. Where lettering appeared, leave clean empty space.` |

### 5.3 失败重试策略

- 连续 2 次同一 prompt 都跑偏 → 说明描述里有歧义，**换一个主比喻**重写，别硬改。
- 人物类（C 组）出假人脸 → 在 prompt 开头加 `silhouette only, no facial features`，比在结尾写 no face 更有效。
- 图表类（B 组）出"看着像真数据"的图 → 加 `abstract shapes only, no axis ticks, no numbers`。

### 5.4 出图后的固定动作

1. 下载原图（ChatGPT 给的是 webp/png，右上角下载）。
2. 丢进第 6 节清单逐条打勾。
3. 不合格的用 5.2 的句式返工，**不要**在旧图上让 AI 修（它记不住），而是"保留构图重画"。
4. 通过后按第 8 节命名归档。

---

## 6. 验收清单

每张图出完，对着打勾。**任一条不过就返工**，别将就。

- [ ] **无任何文字**：放大到 200% 扫一遍，没有看似字母的笔画、没有像数字的刻度。
- [ ] **没有假数据**：图上不存在坐标轴刻度、p 值、样本量、百分比这类"看起来是真的"信息。
- [ ] **配色 ≤ 4 色**：主色、辅色、背景、点缀，多一个颜色就偏了。
- [ ] **留白 ≥ 40%**：把图缩小到 30% 看，主体是否还很清晰。
- [ ] **线条粗细一致**：同一张图里所有描边粗细统一，没有忽粗忽细。
- [ ] **缩到 200px 宽仍可辨识**：公众号缩略图、列表页都靠这一条。
- [ ] **无渐变光效、无投影**：一旦有，就不是学术气质了。
- [ ] **人物无正脸**：C 组专属，出现五官立刻重做。

---

## 7. 红线（这几条不能破）

1. **AI 图不能当论文 Figure。** 概念插画和结果图是两回事。投稿用图只能来自 `figures/` 下的真实复现产物。
2. **不能出现"看起来像真的"的统计信息。** 哪怕只是装饰性的 `p < 0.001`，读者会当成结论。
3. **不能伪造期刊标识、影响因子、收录徽章。** 包括模仿 Nature / Lancet 的版式水印。
4. **不能出现真实患者影像、病历、人脸。** C 组一律背影或纯几何。
5. **AI 出图要标注来源。** 正式物料角落加一行小字「插图：AI 生成」，避免版权与诚信争议。

---

## 8. 落地与命名

### 8.1 存放位置

```
D:/kunai/static/brand/
├── 01_主视觉/
│   ├── A1_从乱到齐_16x9.png
│   ├── A1_从乱到齐_16x9@2x.png
│   └── A2_竖版主视觉_3x4.png
├── 02_能力说明/
│   ├── B1_输入_1x1.png
│   ├── B2_像素级复现_16x9.png
│   ├── B3_四件套_16x9.png
│   └── B4_图库墙_16x9.png
├── 03_场景/
│   ├── C1_凌晨两点_3x4.png
│   ├── C2_审稿意见_1x1.png
│   └── C3_课题组_16x9.png
├── 04_装饰/
│   ├── D1_流程条_16x9.png
│   └── D2_空状态_1x1.png
└── 99_原始/
    └── （ChatGPT 下载的原图，不压缩，留档用）
```

命名规则：`编号_中文名_比例.png`。中文名固定，别每次改，否则前端引用会断。

### 8.2 导出规格

| 用途 | 尺寸 | 格式 |
|---|---|---|
| 网页 / 公众号 | 宽 1200 或 1080 | PNG（必要时压到 300KB 内） |
| 印刷 / 海报 | 宽 3000 以上 | PNG 或 PDF |
| 图标 | 1024 / 512 / 256 / 64 / 32 | PNG，透明底另存一份 |

### 8.3 与现有素材的关系

- 这套是**宣发插画**，跟 `figures/*_平台复现/` 里的**结果图**完全分开，不要混放。
- 产品页里若需要"真实效果展示"，直接用复现目录里的 PNG 原图（如 `三角热图_平台复现/三角热图.png`），比 AI 画的更有说服力。
- 两者搭配使用：**AI 图造情绪，真实图造信任**。

---

## 附录 A · 提示词六段式模板（自己扩图时用）

以后要加图，按这六段写，比东一句西一句稳得多：

```text
1. 体裁与比例：Editorial illustration, wide 16:9, flat vector with subtle grain.
2. 主体：<一句话说清画什么，先整体后局部>
3. 构图：<分左中右 / 上中下，讲清每个区域放什么>
4. 色彩：<给 HEX，明确限定几种色>
5. 质感与光线：<线条粗细、有无颗粒、光源方向>
6. 禁止项：no text, no letters, no numbers, no logos, no watermark,
   no gradients, no shadows, no 3D.
```

---

## 附录 B · 常见失败与对症

| 症状 | 原因 | 解法 |
|---|---|---|
| 图上出现乱码文字 | 默认会补"图例说明" | 结尾加 `no text, no letters`，并在画面描述里删掉"label / legend / caption"这类词 |
| 左右两张图不一致 | 一次要求画两遍相同内容 | 改成分两次：先出右半，再用 `mirror this exact plate on the left` |
| 图表长得像真数据 | 提示词里写了 chart 的具体类型 | 加 `abstract shapes only, no axis ticks`，或改成"图版的剪影" |
| 人物出假脸 | 没限制 | 开头写 `silhouette only, seen from behind, no facial features` |
| 颜色太艳 | AI 默认提高饱和 | 追加 `muted, desaturated, low saturation, editorial palette` |
| 有立体投影 | 默认加"质感" | 追加 `absolutely flat, no shadow, no bevel, no depth of field` |
| 画面太满 | 描述里元素太多 | 砍到 3 个元素以内，加 `generous negative space` |

---

*文档结束。先出 P0 四张（A1 / A3 / B3 / B4），这四张立住了，其余都是补强。*
