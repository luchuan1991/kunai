# `causal`

因果推断：E-value、工具变量、IPTW、双重差分、中介效应、孟德尔随机化。为什么单独一条线

- 文件数：2，代码行数约 900

## 文件与职责

| 文件 | 行数 | 职责 |
|---|---|---|
| `__init__.py` | 346 | 因果推断：E-value、工具变量、IPTW、双重差分、中介效应、孟德尔随机化。为什么单独一条线 |
| `mr.py` | 554 | 孟德尔随机化（MR）：从 SNP 级汇总统计到 IVW / MR-Egger / 加权中位数 / MVMR。为什么放在 causal 线 |

## 主要接口

| 接口 | 类型 | 所在文件 | 用途 |
|---|---|---|---|
| `harmonize` | 函数 | `mr.py` | 把暴露与结局的 SNP 汇总统计对齐到同一效应等位基因。 |
| `ivw` | 函数 | `mr.py` | 逆方差加权（固定效应或随机效应），附 Cochran's Q 与 I²。 |
| `mr_egger` | 函数 | `mr.py` | MR-Egger：斜率＝偏倚校正效应，截距＝定向多效性检验。 |
| `weighted_median` | 函数 | `mr.py` | 加权中位数（假定至多 50% 的 SNP 无效）。SE 由 bootstrap 给出。 |
| `multivariable_ivw` | 函数 | `mr.py` | 多变量 IVW（MVMR）：多个相关暴露互相校正后的直接效应。 |
| `leave_one_out` | 函数 | `mr.py` | 逐一剔除 SNP 后重估（看结论是否靠单个 SNP 撑着）。 |
| `instrument_strength` | 函数 | `mr.py` | 工具强度：F 统计量（经验法则 F<10 提示弱工具）。 |
| `steiger` | 函数 | `mr.py` | Steiger 方向性检验（近似）：比较暴露与结局被工具解释的方差份额。 |
| `wgs` | 函数 | `mr.py` | 加权遗传评分 ``wGS = Σ β_i × dosage_i``（缺基因型的样本按可用 SNP 计）。 |
| `one_sample_mr` | 函数 | `mr.py` | 个体层面 MR：logistic 回归 ``结局 ~ 标准化 wGS (+协变量)``，给出每 SD 的 OR。 |
| `mr_report` | 函数 | `mr.py` | 一条命令跑完：对齐 → IVW/Egger/加权中位数 → 工具强度 → 留一法 → 出图。 |

## 依赖

`matplotlib`、`numpy`、`pandas`、`scipy`

## 使用约定

- 所有分析函数返回统一的 `Result`，产物落在 `<out>/runs/<run_id>/`（tables / figures / summary.md / metrics.json）。
- 统计与机器学习模块默认不引入重依赖；需要 torch / R 的能力会显式提示。
- 图表语言用 `ks.set_language('zh'|'en')` 切换，字体由 `core/fonts.py` 统一。
