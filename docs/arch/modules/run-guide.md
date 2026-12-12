# 如何把 webapp 的核心库真正「跑起来」

> 生成时间：2026-08-16 ｜ 面向「不想只看门户、想让核心库真出结果」的场景。

## 一、先分清三层（避免误会）

| 层 | 是什么 | 「跑起来」的含义 |
|----|--------|----------------|
| 门户（`static/index.html` + `app/`） | FastAPI 后端实时扫描 `packages/`、`solutions/` 等目录，前端只渲染 | 打开 `http://localhost:8000` 看数字 —— 这就是「看一看」 |
| 教学脚本（`scripts/` 33 个 `.py`） | 复用核心库的**可运行 demo**，读真实数据出真实结果 | `python scripts/.../xx.py` —— 这是「真跑」 |
| 核心库（`packages/` 17 个包） | 可直接 `import` 的算法实现 | `from medcausal import ...` 自己写分析 —— 这是「真用」 |

**结论**：门户只是「陈列柜」，真正能出科研结果的是后两层。核心库要跑起来，就是**直接执行教学脚本**或**直接 import 包写自己的代码**。

---

## 二、三种「跑起来」的方式（均已实测）

### 方式 1：命令行直接跑教学脚本（最快，无需门户）

```bash
cd E:/kunai/webapp
PY="C:/Users/24030/.workbuddy/binaries/python/envs/meddl-cpu/Scripts/python.exe"
MPLBACKEND=Agg "$PY" scripts/1_clinical_statistics/04_logistic_regression.py
```

输出真实结果（237 例 clinical.csv）：

```
【单因素 Logistic 回归（粗 OR）】
    age 0.987 ... p=0.0942
    BMI 0.872 ... p=0.0134  *
...
```

### 方式 2：在门户里「点按钮真跑」（需开启执行开关）

脚本执行默认**关闭**（`config.yaml` → `execution.allow_script_execution: false`，临床安全）。本机研究环境要开启：

```bash
cd E:/kunai/webapp
export KUNAI_ALLOW_SCRIPT_EXECUTION=1
export KUNAI_PYTHON_EXECUTABLE="C:/Users/24030/.workbuddy/binaries/python/envs/meddl-cpu/Scripts/python.exe"
python run.py   # 或 start.bat → 选 [1]
```

重启后，前端脚本卡片右上角「运行」按钮会把 stdout/stderr 实时回显。

### 方式 3：直接 import 核心库，写自己的分析

```python
import sys
sys.path.insert(0, "E:/kunai/packages/medcausal")
from medcausal import propensity_score, smd, mediation_analysis, ipw_estimate
```

7 个「标准包」可直接 import：`medcausal` / `medbio` / `medllm` / `medkg` / `meddrug` / `medspectra` / `meduncertainty`。
另外 4 个是脚本式 / 半成品，不能直接 import：`medstat`（18 模块脚本式，部分可 import）、`meddl`（argparse 训练流水线）、`medml`（空壳）、`medtools`（依赖 zkey_algo）。

---

## 三、33 个教学脚本实测运行矩阵

用 `meddl-cpu` 环境实测（2026-08-16）：

| 主线 | 通过 | 需 GPU（2 号机） | 备注 |
|------|------|------------------|------|
| 1_clinical_statistics（11） | ✅ 全部 11 | — | — |
| 2_machine_learning（4） | ✅ 全部 4（02 已改读真实 rad_features.csv） | — | — |
| 3_deep_learning（7） | — | 全部 7（torch+GPU） | — |
| 4_llm（5） | ✅ 全部 5（02 已接本地 BERT） | — | 04/05 为模板桩 |
| 5_knowledge_graph（1） | ✅ 01 | — | WSTMD 弱监督头需 torch（meddl-cpu 已有） |
| 6_solutions（5） | ✅ 全部 5 | — | — |

**本机（CPU）立即可跑：26 / 26（除 3_deep_learning 外全部）**。剩 7 个 DL 脚本走 2 号机 GPU（本机不跑 GPU）。

---

## 四、本次已修复的问题

1. **3 个 LLM 脚本缺 transformers**：`pip install transformers safetensors` 到 `meddl-cpu`；`02_text_feature_extraction.py` 改为加载本机离线模型 `pretrain/nlp/bert-base-chinese`（避免 HuggingFace 下载）。现在 02 真出 768 维特征、04/05 模板桩可正常 import 运行。
2. **`02_feature_selection.py` 用随机数**：改为读真实 `rad_features.csv`（237×108）+ `label.csv`（237 二分类），LASSO 前加 `StandardScaler` 标准化（否则组学特征量纲差异大 → LassoCV 选出 0 特征），并加 0 特征兜底。现在正常输出 92→13 特征 + Top10 XGBoost 重要性。
3. **`sol14_传统组学-生存分析.py`**：`lasso_cox(..., n_iter=200)` → `max_iter`（`n_iter` 属 `lasso_cox_ista`），现在正常输出 LASSO-Cox 选 5 基因。
4. **`medkg` 缺 `networkx`**：已装进 `kunai-sol` 与 `meddl-cpu`，`01_wstmd.py` 完整跑通。

---

## 五、环境说明（重要）

- **统一脚本解释器用 `meddl-cpu`**（`C:/Users/24030/.workbuddy/binaries/python/envs/meddl-cpu`）：含 numpy/scipy/sklearn/statsmodels/lifelines + xgboost/lightgbm + **torch2.13+cpu + transformers**，是全部 CPU 脚本（统计/ML/LLM/KG/方案）的超集。
- 后端 FastAPI 进程本身用 `kunai-sol`（含 fastapi/uvicorn）；脚本执行由 `KUNAI_PYTHON_EXECUTABLE` 指向 `meddl-cpu`。
- 真正要 GPU 的 DL 脚本**只在 2 号机**跑（`ssh 2haoji`，`C:/ProgramData/Anaconda3/envs/kunai`），本机不跑 GPU。
- 教学脚本读的真实数据在 `E:/kunai/data/`（`clinical/clinical.csv`、`survival_data.csv`、`Quantitative_data.csv`、`imaging/CT/rad_features.csv` 等）。
- 本机离线 BERT 模型在 `E:/kunai/pretrain/nlp/`（bert-base-chinese / tcm-bert / ZY-BERT）。
