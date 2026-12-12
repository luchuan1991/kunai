# `uncertainty`

不确定性量化：保形预测、温度校准、ECE、选择性预测。临床场景为什么需要

- 文件数：1，代码行数约 199

## 文件与职责

| 文件 | 行数 | 职责 |
|---|---|---|
| `__init__.py` | 199 | 不确定性量化：保形预测、温度校准、ECE、选择性预测。临床场景为什么需要 |

## 使用约定

- 所有分析函数返回统一的 `Result`，产物落在 `<out>/runs/<run_id>/`（tables / figures / summary.md / metrics.json）。
- 统计与机器学习模块默认不引入重依赖；需要 torch / R 的能力会显式提示。
- 图表语言用 `ks.set_language('zh'|'en')` 切换，字体由 `core/fonts.py` 统一。
