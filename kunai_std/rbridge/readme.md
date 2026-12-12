# `rbridge`

R 桥接：把 R 是"事实标准"的方法交给 R，Python 只负责备数据与归档结果。

## 为什么需要它

临床统计里有一批方法，Python 侧的近似和文献/审稿人用的 R 口径对不上：
Cox 的 tie 处理、log-rank 的方差、MICE 的抽样、倾向性评分的匹配算法、
meta 的随机效应估计量（REML vs DL）。这些差异都能改结论，与其逐条复刻，不如直接调 R。

## 接口（所有调用方都按这套走）

| 函数 | 作用 |
|---|---|
| `r_status()` | 环境快照：`.available` / `.version` / `.rscript` / `.packages`，带进程内缓存 |
| `st.require(pkgs)` | 确认 R 与所需包都在，缺则抛 `REngineError`（带安装命令）；不在预检表里的包会现场查一次 |
| `write_input(df, wd)` | 写 `input.csv`（UTF-8、**无 BOM**；带 BOM 会让 R 把首列读成 `\ufefftime`） |
| `run_r(code, wd, packages=[...])` | 前置 `library()`、落 `analysis.R`、在 `wd` 下执行（cwd 必须显式传） |
| `read_outputs(wd)` | 收 `out_*.csv` → `{表名: DataFrame}`、图片 → `[路径]` |
| `doctor_report()` | 给 `ks.doctor()` 的体检结果 |

## 没有 R 的机器

导入期不报错，`r_status().available` 为 `False`；
由 `stats.r_backend.resolve_engine("auto", pkgs)` 决定回退 Python 还是抛错。
`engine="r"` 时缺 R/缺包一律抛 `REngineError`，不会静默降级。

## Rscript 路径

按顺序找：`KUNAI_RSCRIPT` 环境变量 → 常见安装目录 → 注册表 `SOFTWARE\R-core\R\*\InstallPath` → `PATH`。
Windows 安装器不写 PATH，注册表这条是兜底主力。

## 本机现状（2026-11-27）

- R 4.6.2 @ `D:/programs/R-4.6.2`
- 已装：jsonlite, survival, survey, mice, cmprsk, lavaan, lme4, glmnet, data.table,
  tableone, metafor, meta, MatchIt, WeightIt, rms（15/15 全绿）
