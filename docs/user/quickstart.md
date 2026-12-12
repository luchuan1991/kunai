# 快速上手：安装与首次运行

本页带你在 5–10 分钟内装好 kunai 环境，并跑通**第一个核心包**与**第一个论文方案**。

## 1. 环境要求

| 依赖 | 版本建议 | 说明 |
|------|---------|------|
| Python | ≥ 3.10 | 推荐使用 3.11 / 3.12 |
| [uv](https://docs.astral.sh/uv/) | 最新 | 极速包与环境管理（替代 pip / venv） |
| Git | 任意 | 用于拉取仓库 |

!!! tip "没有 uv？"
    一行安装：

    ```bash
    # macOS / Linux
    curl -LsSf https://astral.sh/uv/install.sh | sh

    # Windows (PowerShell)
    powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    ```

## 2. 获取仓库并安装依赖

```bash
git clone <your-repo-url> kunai
cd kunai

# 安装全部依赖（按 pyproject.toml，含开发/文档依赖）
uv sync
```

`uv sync` 会依据根 `pyproject.toml` 创建虚拟环境并安装所有声明依赖。若只想用单个包，可进入对应目录单独安装（见第 4 节）。

## 3. 跑通第一个核心包

核心库已以可编辑方式链接，直接 import 即可：

```python
from medcausal import evalue          # E-value 敏感度分析
from meduncertainty import conformal  # 保形预测
from medkg import graphrag            # 知识图谱多跳推理
```

一个最小可运行示例（临床因果 / 不确定性）：

```python
import numpy as np

# medstat 按模块组织（如 packages/medstat/10_survival_analysis/run_analysis.py），
# 其余包可 import 即用；更多示例见各包 README 与 packages/<pkg>/ 下的 demo。
```

!!! note "包的设计约定"
    每个包遵循统一规范：**独立 `pyproject.toml` + `README.md` + 可运行 `demo`**。
    核心零重依赖（仅 `numpy`），重依赖（`torch` / `sklearn` / `rdkit` 等）做成**可选安装**，按需开启。

## 4. 跑通第一个论文方案

`solutions/` 下每个方案都是自包含项目，统一入口为 `main.py`，支持四种模式：

```bash
cd solutions/sol1.radiomics-single_center-clinical

# 数据准备
python main.py --mode data

# 模型训练
python main.py --mode train

# 效能评估（ROC / 临床 / Nomogram）
python main.py --mode eval

# 推理 / 特征提取 / Grad-CAM 可视化
python main.py --mode infer
```

!!! info "方案命名规范"
    `solN.方向-数据-任务-临床`，例如 `sol16.multiomics-...-pathology_weakly_supervised` 表示多组学 + 病理弱监督方向。完整清单见 [完整方案清单](../methods/solutions.md)。

## 5. 运行测试与代码检查

```bash
# 跨包冒烟测试
uv run pytest

# 代码风格检查
uv run ruff check .
```

提交前请确认 `uv run ruff check . && uv run pytest` 全绿（详见 `CONTRIBUTING.md`）。

## 6. 本地预览文档站

```bash
uv run mkdocs serve
# 浏览器打开 http://127.0.0.1:8000
```

构建静态站点（输出到 `site/`）：

```bash
uv run mkdocs build
```

## 7. 常见问题

??? question "Import 报错 `ModuleNotFoundError: medstat`"
    确认已执行 `uv sync`，且运行命令前缀为 `uv run`（或先 `source .venv/bin/activate`）。核心包以可编辑安装方式链接，未同步环境会导致找不到。

??? question "`uv sync` 很慢 / 网络超时"
    可配置国内镜像：`export UV_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple`，或使用离线缓存。重依赖（torch / rdkit）体积较大，属正常现象。

??? question "方案运行时提示缺数据"
    多数方案内置**伪数据生成**（toy data），`--mode data` 会先生成示例数据，便于无真实数据时也能跑通流程。替换为真实数据时请遵守 [合规红线](../index.md#compliance)。

??? question "想只用某一个包，不想装全部依赖"
    进入对应包目录单独 `uv pip install -e .`（或安装其 `pyproject.toml`）。核心功能仅依赖 `numpy`，重依赖按需选装。

## 下一步

- 了解 [核心模块总览](../arch/modules.md)，找到适合你数据的包。
- 按研究方向检索 [论文方案库](../methods/solutions.md)。
- 想系统学习，查看 [课程体系](courses.md)。
