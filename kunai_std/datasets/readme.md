# `datasets`

公共数据库：NHANES / CHARLS / GBD 的读取、合并与设计构造。

- 文件数：2，代码行数约 284

## 文件与职责

| 文件 | 行数 | 职责 |
|---|---|---|
| `__init__.py` | 20 | 公共数据库：NHANES / CHARLS / GBD 的读取、合并与设计构造。 |
| `public.py` | 264 | 公共数据库：NHANES / CHARLS / GBD 的读取、合并与设计构造。为什么单独一层 |

## 主要接口

| 接口 | 类型 | 所在文件 | 用途 |
|---|---|---|---|
| `read_public` | 函数 | `public.py` | 读取公共数据库常见格式：csv / tsv / xlsx / dta / sav / xpt。 |
| `nhanes_merge` | 函数 | `public.py` | 按 SEQN 合并多个 NHANES 文件（人口学、饮食、实验室…）。默认 ``inner``：只保留在所有文件里都出现的人（分析变量齐全），避免"合并后 |
| `nhanes_cycle_weights` | 函数 | `public.py` | 多周期合并：纵向拼接并把权重除以周期数（NHANES 分析指南的标准做法）。 |
| `nhanes_design` | 函数 | `public.py` | 整理 NHANES 的抽样设计参数，直接喂给 ``stats.survey_*``。 |
| `charls_read` | 函数 | `public.py` | 读取 CHARLS 文件并做基础清洗（ID 统一为字符串、去掉全空列）。 |
| `charls_design` | 函数 | `public.py` | CHARLS 设计参数。CHARLS 公开数据里权重列名随版本变化（``INDV_weight_adjusted``、 |
| `gbd_read` | 函数 | `public.py` | 读取 GBD Results Tool 导出的 CSV，并把列名统一成小写标准名。GBD 导出文件列名随年份变化（``location_name`` / ``location``、``val`` /  |
| `gbd_filter` | 函数 | `public.py` | 按 GBD 常用维度筛选（全部为"包含即保留"，不做模糊匹配）。 |
| `gbd_wide` | 函数 | `public.py` | 长表转宽表（默认 行=地区/性别/年龄，列=年份，值=率或数）。 |

## 依赖

`numpy`、`pandas`

## 对外导出（`__init__.__all__`）

`read_public`、`nhanes_merge`、`nhanes_design`、`nhanes_cycle_weights`、`charls_read`、`charls_design`、`gbd_read`、`gbd_filter`、`gbd_wide`

## 使用约定

- 所有分析函数返回统一的 `Result`，产物落在 `<out>/runs/<run_id>/`（tables / figures / summary.md / metrics.json）。
- 统计与机器学习模块默认不引入重依赖；需要 torch / R 的能力会显式提示。
- 图表语言用 `ks.set_language('zh'|'en')` 切换，字体由 `core/fonts.py` 统一。
