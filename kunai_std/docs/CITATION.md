# 论文写作：如何介绍本统计软件

> 对应 Zstats「论文写作如何介绍本统计软件」页面。本页给**可直接粘贴**的中英文写法；
> 版本号、依赖版本与运行编号请用 `kunai-std cite` 实时生成，不要手抄。

---

## 一、本软件介绍（中文，可直接用于 Methods 或附录）

本研究的数据处理与统计分析使用 **kunai_std v0.1.0**（kunai 医学 AI 标准代码库）完成。
该软件基于 Python 研制，涵盖临床统计、机器学习、深度学习、大语言模型、知识图谱与影像组学六条能力线，
本研究所用模块见下。软件对核心算法附有数值测试（如 Logistic 系数还原、Cox 风险比还原、
阈值切点还原），但**统计结果的解释与最终结论由研究者负责**。
每次分析都会生成唯一运行编号（run_id）与参数、随机种子记录，可复现。

与 Zstats 的差别：本软件是**命令行/Python 库**，不是网页平台；数据不出院，结果可审计，
需要时可直接嵌入研究流水线。

---

## 二、中文写法（方法学部分）

**完整版**

> 本研究的数据处理与统计分析使用 kunai_std v0.1.0（kunai 医学 AI 标准代码库）完成，
> 运行环境为 Python 3.13.14（NumPy、pandas、SciPy）。本研究使用该软件的临床统计与影像组学模块；
> 分析参数与随机种子随结果一并归档（运行编号 ×××），以保证结果可复现。软件核心算法附有数值测试，
> 但统计结果的解释与最终结论仍由研究者负责。

**简短版（篇幅受限）**

> 数据处理与统计分析使用 kunai_std v0.1.0（kunai 医学 AI 标准代码库，Python 3.13）完成。

---

## 三、英文写法（Methods）

**完整版**

> Data processing and statistical analyses were performed using Python 3.13.14 together with
> NumPy 2.5.5, pandas 3.1.1, and SciPy 1.18.1, along with kunai_std v0.1.0 (kunai medical AI
> standard library). The clinical statistics and radiomics modules of the library were used.
> All analysis parameters and random seeds were archived with the results (run ID ×××) to ensure
> reproducibility. Core algorithms are covered by numerical tests; interpretation and final
> conclusions remain the responsibility of the investigators.

**简短版（类似 “using R along with Zstats v1.0”）**

> Data processing and statistical analyses were performed using Python 3.13.14 along with
> kunai_std v0.1.0.

---

## 四、BibTeX

```bibtex
@software{kunai_std,
  title        = {kunai_std: kunai 医学 AI 标准代码库},
  author       = {{kunai 团队}},
  year         = {2026},
  version      = {0.1.0},
  url          = {<填写软件主页/仓库地址>},
  note         = {Medical AI standard library: clinical statistics, machine learning,
                  deep learning, LLM, knowledge graph, radiomics}
}
```

根目录另有 `CITATION.cff`（GitHub/Zotero 可自动识别）。投稿前把 `url` 填成实际可访问地址；
也可设环境变量后自动生成：

```bash
set KUNAI_CITE_URL=https://your-institution.example/kunai_std
set KUNAI_CITE_AUTHOR=your team
kunai-std cite --format bibtex
```

---

## 五、自动生成（推荐）

```bash
kunai-std cite                    # 中英文完整版
kunai-std cite --style short      # 简短版
kunai-std cite --format bibtex    # BibTeX
kunai-std cite --format md --run-id 20261122-201921-基线表-Table-1-0d27
```

每次分析目录 `<out>/runs/<run_id>/` 下也会自动写一份 `citation.md`，
其中已填好本次运行的 run_id，可直接粘进补充材料。

---

## 六、四条提醒

1. **软件不能列为作者**。作者必须能对研究负责（ICMJE）；软件写在 Methods、
   Acknowledgements 或 Code availability。
2. **版本号必写**。不同版本的默认参数可能不同；本软件每次运行生成 run_id 与 `metrics.json`
   （含参数与随机种子），建议在补充材料给出 run_id。
3. **不要写“软件保证结果正确”**。本软件保证的是算法实现与参数留痕，不保证研究设计合理；
   统计结论由研究者负责。
4. **同时写清底层语言与关键包**（Python + NumPy/pandas/SciPy），
   便于审稿人判断方法是否可复现；用了 R 桥接的方法（survey/mice/cmprsk/lavaan/lme4）
   还要写对应 R 包及版本，例如 `survey 4.4-2`。

---

## 七、示例：一句话版本（投稿信/摘要）

> Statistical analyses were performed with kunai_std v0.1.0 (Python 3.13).
