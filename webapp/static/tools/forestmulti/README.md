# 多列森林图（`forest_multi` / `tool_forestmulti`）

一张宽表，出「一套亚组结构 × 若干分组」的并排森林图。

## 输入格式

```
Variables | Estimate | Lower | Upper | Adjusted Odds Ratio(95%CI) | ColumnForGraph | Estimate | ...
```

- 首列亚组名；
- 每个分组以 **Estimate / Lower / Upper** 连续三列开头（列名必须完全一致、顺序不能错）；
- 三列之后放一列名为 **ColumnForGraph** 的空列，指定森林图在这一组里的位置（描述列前后都行，但不能插进三列之间、也不能在三列之前）；
- 三列与 ColumnForGraph 之间最多一列描述文本（如「1.264 (0.374, 1.694)」），会原样印在图上。

解析规则：无数据（Estimate 为空）且**上一行有数据**的行 → 亚组标题（灰底加粗）；
像「60-70」「Fully Independent」这种没有数据的参照组，因为上一行也是空行，会按普通行显示。

## 渲染

| 要素 | 说明 |
|---|---|
| 表头 | 两行：分组名（下压一条同色横线）+ 描述列标题 |
| 行 | 标题行灰底加粗占满整行；数据行白 / 浅灰交替（交替只看数据行，标题行不打断条纹） |
| 森林 | 点 = 效应值，横线 = 95%CI，两端小竖线；颜色按分组 |
| 无效线 | x = 1 的竖向虚线，贯穿该组所有行 |
| 底部 | **每个分组各自一条 log 轴**，刻度按 1-2-5 档取，标签太密时自动跳一个 |
| overall | 参数选「是」时，表格第二行抽出来画在最后，用菱形表示 |

各分组独立刻度是刻意的：本例第一组 0.02–4.3、第二组 0.01–21，共用一个轴会把点挤在两端。
代价是**不能横向比较位置**，只能比数值和是否跨过 1——这一点写在图注与说明页里。

## 实测（demo = 4 个分组 × 28 个数据行）

- 画布 1213 × 1016，解析 + 绘制 < 5 ms；
- 识别 4 组、48 行（28 数据行、10 个亚组标题、10 个空参照行）；
- 各组 log 轴：0.02–4.3 / 0.01–21.0 / 0.05–7.2 / 0.02–14.4；
- **顺带查出 7 处「置信区间下限 > 上限」**（如 0.663 (0.441, 0.3796)），状态栏会提示核对是否录入时写反。

自测 `tools/_fm_selftest.mjs`：分组定位、标题识别（含「60-70」不被误判）、
范围包含 1、log 刻度档位、overall 抽取与重判标题、三类表头错误提示、CSV 列数，全部通过。

## 已知限制

1. 一行最多 6 个分组，再多画布会过宽；
2. 置信区间超出坐标范围时按边界截断（不做箭头），极端值需要手动调 `plotW`；
3. 分组名默认 Group1..N，可在「位置自定义」里改；
4. 与图库里的「森林图」「亚组森林图」不同：那两张是后端命令算 meta 分析的合并效应，这张只画已有数值。

## 文件

- `webapp/static/tools/forestmulti/forestmulti_core.js` — 解析 / 分组定位 / 标题判定 / log 刻度 / CSV
- `webapp/static/tools/forestmulti/forestmulti_fig.js` — 全部绘制
- `webapp/static/tools/forestmulti/demo_data.json` — 4 组示例
- `webapp/static/assets/tool_forestmulti.js` — 四页签
- 注册：`app/chart_catalog.py` 的 `C("forest_multi", ...)`（cat=model、tool=forestmulti、thumb=forest）；`index.html` 三行脚本
