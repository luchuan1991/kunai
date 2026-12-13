# 蜂巢小提琴图（beeswarm violin）

卡片：转录组分析 → 差异分析 → 蜂巢小提琴图（`tr-beeswarm`）→ `Pages.tool_beeswarm`

## 它做什么

一行一个分组、一列一个基因，每格里把这一组在这个基因上的**所有观测值**摊开：
横向位置就是数值，重叠的点按「蜂群排布」上下错开，颜色同样按数值上色。
本质是「用小提琴的形状、但用真实点堆出来」——不丢原始数据，也不引入核密度带宽这种参数。

## 输入

| 格式 | 形状 |
|---|---|
| 长数据（默认） | 三列：基因 / 分组 / 数值（列名支持 feature·gene·symbol / ident·group·cluster·celltype / expression·value·expr）；认不出列名时按前三列顺序读，但第一行第三格必须是数字 |
| 宽数据 | 首列分组，其余每列一个基因，一行一个观测 |

允许缺失值（留空跳过）；每组至少 2 个数值才画。`data/charts/box_violin/蜂巢小提琴图.xlsx`（5620 行长表）
压成 `demo_data.json`（27 KB），卡片打开就是这份真实数据。

## 参数

| 面板 | 状态键 | 说明 |
|---|---|---|
| 数据格式 | `params.format` | long / wide |
| 蜂群排布 | `params.layout` | swarm / compactswarm / center / hex / square |
| 散点间距 | `params.gap` | 点间最小间距系数 |
| 数据缩放 | `params.logBase` | 不处理 / log2 / log10 |
| log 预处理 | `params.logOffset` | 取对数前加的数，避免 log(0) |

五种排布只改变点的位置，不改变数值：

- `swarm` 就近找空位、上下交替；
- `compactswarm` 桶更宽（允许轻微重叠），堆得更矮；
- `center` 不排布，全压在中线，只看横向密度；
- `hex` 奇数层整体平移半个点；
- `square` 每个横向桶内从中间往外一列列填。

## 实现要点（踩过的坑）

1. **碰撞判定只能看同一个横向桶**。早先按 ±1 桶查，相邻桶互相把对方挤开，
   尾巴上的点被顶成锯齿，整格看起来像一条斜线。
2. **堆不下时点要跟着缩小**：一格 80 个点、行高只有 90px 时纵向会被压缩，
   点径按压缩比降到 0.9–1.9 之间，否则整列糊成一根实线。
3. **log 必须在画之前失败而不是画之后**：有 0 或负值时直接报错并给出「多少个值加 offset 后 ≤ 0」，
   不安静地画出 log(负数)=NaN 的图。
4. 单格点数默认 80（可在「每格最多点数」里调），超出的按等距抽稀并保留首尾，
   状态栏会说明抽掉了多少——不抽稀的话 500 多个点堆在一格里只会是一坨。

## 校验

- 同一份数据分别走长表 / 宽表解析：基因 5、分组 5、观测 5620、范围 −4.38–7.31，两条路径完全一致；
- 无表头三列（`ACTA2 / A / 1.2`）能按顺序读；
- log2 且 offset=0 时按预期报错（4797 个值取不了对数），offset=4 时仍报错（最小值 −4.38，需要 ≥4.4）；
- 五种排布都能出图，1975 个点、抽稀 3645 个。

## 文件

- `webapp/static/tools/beeswarm/beeswarm_core.js` —— 解析 / log / 五种排布 / 出图 / 统计表
- `webapp/static/tools/beeswarm/demo_data.json` —— 长表压成的示例（27 KB）
- `webapp/static/assets/tool_beeswarm.js` —— 页面（含参数保存到 localStorage）
- `scripts/build_beeswarm_demo.py` —— 从 `data/charts/box_violin/蜂巢小提琴图.xlsx` 生成示例
- 无后端：计算全在浏览器里
