# 标准三线表（Standard three-line table）

科研作图 → 统计与模型。两张表（主表 + 副表）生成论文可直接用的描述统计三线表。

## 主表

| 列 | 内容 |
|---|---|
| 第 1 列 | 固定列名 `header`，填分组标签数字（0 / 1 / 2 ...） |
| 其余列 | 变量：分类变量用标签数字编码，连续变量直接填数值 |
| 缺失 | 留空 / NA；按各组分别统计 Missing 行 |

## 副表

首行固定为 `label / unit / 0 / 1 / 2 ...`，最后一列由主表标签数字最大值决定。

| 行 | 填法 |
|---|---|
| `header`（必填） | 标签数字列填组名，如 0→Non-melanoma death、1→Melanoma death、2→Alive |
| 分类变量行 | label 填主表列名；unit 可空；标签数字列填类别名，如 sex 0→Female、1→Male |
| 连续变量行 | label 填主表列名；unit 填单位（如 years）；标签数字列全部留空 |
| 其它 | 副表没列出的主表变量不输出；行序按副表 label 顺序 |

## 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| 表题 | 空 | 显示在表格上方 |
| 表注 | 空 | 显示在表格下方 |
| 不计算缺失值 | FALSE | TRUE 时不显示 Missing 行 |
| 是否计算总值 | FALSE | TRUE 时增加 Total (N=总行数) 列 |

## 统计与排版口径

- 分类变量：每组输出 `n (百分比%)`，分母为该组 N。
- 连续变量：每组输出 `Mean (SD)` 与 `Median [Min, Max]`，SD 用样本标准差（n−1）。
- 数值按 **3 位有效数字**排版并四舍五入：1.355→1.36、0.16→0.160、4→4.00、65.3→65.3。
- 三线：顶线/底线粗、栏目线细，无竖线；可选表题与表注。
- 图形设置：背景色、表头色、文字/线条色、字号、行高、表头高度、图宽、字体。
- 导出 SVG / PNG / PDF / TIFF，另可导出表格 CSV。

## 示例数据

主表 `main.csv`：205 例黑色素瘤随访数据，header 三组 N=14 / 57 / 134，
变量 sex、ulcer（分类），age、thickness（连续）。

副表 `map.csv`：label/unit/0/1/2，给出 header、sex、ulcer 的标签与两个连续变量的单位。

输出行序按副表：**sex → ulcer → age (years) → thickness (mm)**。
其中 thickness 在 Alive 组的 Median [Min, Max] 为 `1.36 [0.100, 12.9]`。

## 实现

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/threeline/threeline_core.js` | 双表解析、统计、3 位有效数字、三线表 SVG、CSV |
| `webapp/static/assets/tool_threeline.js` | 四页签界面，主表/副表分别上传 |
| `webapp/static/tools/threeline/main.csv` / `map.csv` | 示例主表与副表 |
| `webapp/app/chart_catalog.py` | 图库条目 `three_line_table`（tool = threeline） |
| `scripts/standard_three_line_table.py` | 离线四件套 + xlsx/csv |

离线交付：`output/标准三线表/标准三线表.{png,pdf,svg,tif,xlsx,csv}`。

## 边界

- 百分比以各组 N 为分母；整行缺失不参与均值计算，但计入 Missing 行。
- 这只是描述统计，组间差异请另做检验，并在表注中说明检验方法与显著性标记。
- 标签数字只代表类别，不参与大小比较；连续列的标签数字列必须留空，否则会被当成分类变量。
- 与已有 `table1`（基线表，后端命令）不同：本卡由用户显式提供副表映射，列名、单位与顺序完全可控。
