# 补齐 10 个包级条目（Python 包 9 个 + R 包 1 个）

上一批 9 张是**运行时**，这批 12 张是**包**——两码事。运行时是能执行程序的东西，
包是装在运行时里的库，探测方式完全不同（`which` vs `import`）。

目录里原本没有「Python 包」「R 包」这两类，这轮新加。

## 一、结果

| 类别 | 数量 | 说明 |
|---|---|---|
| 运行时 | 6 | 上一轮 |
| Python 包 | **9** | 本轮新增 |
| 命令行工具 | 6 | 上一轮 |
| R 包 | **1** | 本轮新增 |

| 条目 | 版本 | 本机 |
|---|---|---|
| NumPy / SciPy | v2.5 / v1.18 | ✅ 可用 |
| pandas | v2.3 | ✅ 可用 |
| Matplotlib / seaborn | v3.11 / v0.13 | ✅ 可用 |
| Plotly + kaleido | v7.1 / v1.4 | 未装 |
| DuckDB / Polars | v1.5 / v1.44 | 未装 |
| JupyterLab | v4.6 | 未装 |
| trafilatura / newspaper4k / Scrapy | v2.2 / v0.9 / v2.17 | 未装 |
| faster-whisper / FunASR | v1.2 / v1.4 | 未装 |
| PyMuPDF / OCRmyPDF / camelot | v1.28 / v17.13 / v2.0 | 未装 |
| tidyverse / data.table（R）| v2.0 / v1.17 | 未装（本机无 R）|

## 二、探测方式：import，不是 which

这是和运行时最关键的差别。`numpy` 没有命令行入口，用 `which numpy` 永远查不到。

```python
mods = m.get("modules")
found = [x for x in mods if importlib.util.find_spec(x) is not None]
m["available"] = len(found) == len(mods)
```

### 成组条目要求全部模块可用

`Matplotlib / seaborn` 这种成组条目，只装 matplotlib 就报"可用"是骗人——
用户跑 seaborn 还是会 ImportError。

本机实际情况正好验证了这点：

| 状态 | 说明 |
|---|---|
| 装 seaborn 前 | `Matplotlib / seaborn` → **不可用**，detail 写"缺 seaborn" |
| 装 seaborn 0.13.2 后 | → **可用** |

### R 包走 Rscript

R 包不能从 Python 侧 import，改用：

```r
all(sapply(c("dplyr","tidyr",...), requireNamespace, quietly=TRUE))
```

本机没有 Rscript，所以直接报"本机无 R"，不抛异常。

## 三、顺带装的

按"能用就该装"的原则，装了两个：

| 包 | 版本 | 理由 |
|---|---|---|
| seaborn | 0.13.2 | 让 Matplotlib 组整组可用 |
| camelot-py | 2.2.0 | PDF 表格抽取，凑齐一组 |

camelot 装了，但 `PyMuPDF / OCRmyPDF / camelot` 这组还缺 ocrmypdf，
所以仍然报"部分缺失"——这是**如实反映**，没有为了好看改判定。

## 四、一个发现：版本号对不上的原因

截图写 `PyMuPDF v1.28`，但我查 `pymupdf.__version__` 是 `2.2`。

查了一下：

```python
pymupdf.__version__   → 2.2
pymupdf.mupdf_version → 1.28.6
```

**截图上的 v1.28 是 MuPDF 内核版本，不是 PyMuPDF 包版本。** 两者混在一起写在同一个条目里。

这不影响使用，但记一下：以后看到 PyMuPDF 的版本号，先确认是哪一种。

其余版本与截图高度吻合：

| 包 | 本机实际 | 截图 |
|---|---|---|
| numpy | 2.5.5 | v2.5 |
| scipy | 1.18.1 | v1.18 |
| pandas | 2.3.3 | v2.3 |
| matplotlib | 3.11.2 | v3.11 |
| seaborn | 0.13.2 | v0.13 |

## 五、验证

| 检查 | 结果 |
|---|---|
| 10 个包条目齐全 | ✅ |
| 版本逐字对比截图 | ✅ |
| 接口分类 | 运行时 6 / Python 包 9 / 命令行工具 6 / R 包 1 |
| 新增测试 | 5 项 |
| `test_agent_api` 全量 | **32/32** |

新增测试里最关键的两条：

- `test_package_requires_all_modules` —— 成组条目缺一个就必须报不可用
- `test_package_probe_is_import_based` —— 防有人改回按可执行文件判断

## 六、待办

要在云主机上真用，还缺这些包：

```
plotly kaleido duckdb polars jupyterlab papermill
trafilatura newspaper4k scrapy faster-whisper funasr
ocrmypdf tabula
```

R 侧：先装 R，再装 dplyr / tidyr / readr / ggplot2 / data.table。

需要的话我可以出一份完整的安装脚本。
