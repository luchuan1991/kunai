# 治疗泳道图（Swimlane plot）· 可编辑出图

每行一个患者，色块表示一段治疗及其持续时长，条形末端标结局、条内标事件时间点。
三张表可选组合，导出 PNG/PDF/SVG/TIFF，另可导出整理后的长表。

## 打开方式

界面已并入平台页面，入口为「科研作图 → 肿瘤生信 → 治疗泳道图」卡片：

```
http://127.0.0.1:8000/#/tumor/tb-treatment
```

首次打开自动载入 `static/tools/swimlane/demo*.csv`（41 个患者、83 段治疗）并出图。

## 组成

| 文件 | 作用 |
|---|---|
| `webapp/static/assets/tool_swimlane.js` | 页面：三张表录入、参数、样式 |
| `webapp/static/tools/swimlane/swimlane_core.js` | 聚合 + SVG 出图 + 整理表 CSV |
| `webapp/static/tools/swimlane/demo1.csv` | 示例：patient / duration / treatment |
| `webapp/static/tools/swimlane/demo2.csv` | 示例：patient / outcome |
| `webapp/static/tools/swimlane/demo3.csv` | 示例：patient / time / status |

## 输入

**数据一（必需）** 三列：患者标签、时长、治疗/周期名。

```
patient   duration   treatment
pt1       0.4655     TreatmentA
pt1       2.1012     TreatmentB      ← 同一患者可以多行，按行序累加
pt2       0.2018     TreatmentA
```

**数据二（可选）** 两列：患者、结局。一个患者只能出现一次。

```
patient   outcome
pt1       vivant
pt5       died
```

**数据三（可选）** 三列：患者、时间点、状态。同一患者可以多个时间点。

```
patient   time   status
pt1       0.1    Treat
pt10      1.0    unTreat
```

三张表都能直接粘贴从 Excel 复制的多列文本（Tab 分隔），首行是表头会自动跳过；也支持拖入 CSV/XLSX。

## 最容易填错的一列

**第二列必须是「时长」，不是日期。** 若手上是开始/结束日期，先自己相减换算成月或年再填。
填成日期的话，`Number()` 拿到 NaN，那一行会被静默丢掉——表现为"少了几个人"，不会报错。

## 参数与样式

| 项 | 默认 | 说明 |
|---|---|---|
| 患者排序 | 按总时长降序 | 另有输入顺序、按患者名 |
| 条高占比 | 0.68 | 行高的多少用于画条，太小看不出色块、太大贴在一起 |
| 图形大小 | 4.5 | 结局/状态标记的半径 |
| 治疗配色 | 8 色板 | 按出现顺序分配；治疗名**按字母排序**后再配色，避免同一次分析换批次就换色 |
| 结局形状 | 圆 / 方 / 三角 | 与结局顺序对应 |
| 状态形状 | 圆 / 菱 / 叉 | 与状态顺序对应 |

## 实测（demo：41 个患者 / 83 段治疗）

| 指标 | 值 |
|---|---|
| 患者 | 41 |
| 治疗段 | 83（25 个患者有 ≥2 段） |
| 治疗种类 | TreatmentA 32、TreatmentB 17、TreatmentC 34 |
| 随访最长 | 5.61 年（pt17） |
| 结局 | vivant 22、died 9、unknown 10 |
| 事件 | Treat 33、unTreat 8 |

出图与参考截图逐行一致：pt17 最长压在最上、往下按总时长递减，TreatmentA/B/C 依次是浅蓝、深蓝、浅绿，
结局在条末（vivant 黄圆、died 红方、unknown 绿三角），事件点在条内对应时间位置。

## 已知限制

- 第二列是时长不是日期，见上。
- 数据二里患者重复时只取第一次出现的值（不报错），因为"一个患者一个结局"是这张图的前提。
- 数据三的时间点若超出该患者总时长，会被画到条形之外——这是数据错误，不是渲染问题。
- 患者很多（>60）时行高会被压得很小，建议拆图或改导出尺寸（宽高在样式页可调，导出按 2× 栅格）。
- 泳道图只呈现"谁在什么时候接受了什么、结局如何"，**不做生存分析**。要比组间生存差异请走 Kaplan-Meier。

## 引用

泳道图没有专用软件引用要求；发表时在图注写清：队列来源、随访截止日期、治疗分段依据
（用药记录 / 病历回顾）、以及结局定义（如 vivant = 末次随访存活）。
