# kunai 可复现分发实施方案 v1

> 目标：让其他研究生在自己的电脑上、用自己的数据、用自己的算力，通过 WorkBuddy 复现 kunai 的能力。
> 适用对象：方案实施者（你本人）。阅读者不需要预先了解仓库全貌。
> 编制日期：2026-11-14　基准仓库：`D:/kunai`

---

## 0. 整体实施概览

### 0.1 一句话路线

先让代码在别人的机器上跑起来（S0–S3），再让 skill 真正能调到算力（S4），最后才谈分发与引导（S5–S6）。

顺序不能颠倒。当前 skill 层与算力层零连接，若先做分发，用户装完只能对话、跑不出图。

### 0.2 阶段总览

| 阶段 | 目标 | 主要产出 | 验证方式 | 工期 |
|---|---|---|---|---|
| S0 | 冻结基线，建立可复现基准 | 资产清单、依赖快照、基线测试报告 | 现有测试全绿 | 0.5 天 |
| S1 | 消除路径硬编码 | 52 处 `get_param` 归一化、`kunai_paths` 模块 | 换盘符/换用户名后仍可运行 | 2 天 |
| S2 | 统一入口与自检 | `import kunai` 门面、`kunai doctor` | doctor 输出全绿 | 2 天 |
| S3 | 干净机验证 | 从零安装记录、问题清单 | 陌生环境 30 分钟装通 | 1 天 |
| S4 | MCP 本地服务 | 6~8 个任务级工具的本地 server | skill 调用后产出真实图表 | 5 天 |
| S5 | Skill 治理、分包与同步通道 | 去重 skill 集、分发包、`kunai update` | 分发包不含数据、坏包能回滚 | 3.5 天 |
| S6 | Buddy 引导 | `kunai-init` 引导会话 | 新用户按引导完成 S2–S3 | 1 天 |

合计约 14.5 人日。关键路径为 S0→S1→S2→S3，约 5.5 天；S4 可与 S3 并行。工期前提：单人实施、熟悉本仓库、不含意外排障。

### 0.3 关键路径图

```mermaid
flowchart LR
    S0["S0 基线冻结<br/>0.5d"] --> S1["S1 路径可移植<br/>2d"]
    S1 --> S2["S2 入口与 doctor<br/>2d"]
    S2 --> S3["S3 干净机验证<br/>1d"]
    S3 --> S5["S5 治理与同步<br/>3.5d"]
    S0 --> S4["S4 MCP 本地服务<br/>5d"]
    S4 --> S5
    S5 --> S6["S6 Buddy 引导<br/>1d"]
```

S4 依赖 S0 即可开工，不必等 S3；但 S5 必须等 S3 与 S4 都完成。

---

## 1. 目标与范围

### 1.1 目标

交付一套可分发的仓库副本，接收方在**自己的 Windows 电脑**上、用**自己的 Python 环境**、把**自己的数据**放进约定目录后，能够复现 kunai 的统计、机器学习、深度学习、大模型与知识图谱能力，并产出可进论文的图表。

### 1.2 验收标准

四项全部满足才算达成，缺一不可：

1. 在一台从未安装过 kunai 的 Windows 电脑上，按随附文档在 30 分钟内完成安装，`kunai doctor` 全部检查项通过。
2. 仓库可从 `D:/kunai` 移动到 `E:/tools/kunai` 或任意路径，无需修改任何代码即可运行。
3. 使用仓库自带的公开示例数据，跑通至少 1 个统计方案与 1 个机器学习方案，产出图与结果表。
4. 接收方在不询问你的前提下，能通过 `kunai doctor` 的提示自行定位并修复至少 3 类常见错误（解释器缺失、依赖版本不符、数据目录为空）。

### 1.3 范围内

- 路径去硬编码、统一导入入口、环境自检工具。
- 本地 stdio MCP 服务，暴露任务级工具。
- skill 命名治理与调用落地。
- 分发包构建（不含数据与权重）。
- 安装文档与引导会话。

### 1.4 明确不做

| 不做 | 原因 |
|---|---|
| 多租户 SaaS、账号体系、计费 | 数据在用户本机，无此需求 |
| GPU 云池、算力售卖 | 算力由用户自备 |
| 重构 15 个包的目录结构 | 成本极高、收益为零，用门面层绕过 |
| 重构 medstat 的 18 个子项目 | 同上，用按需 sys.path 注入解决 |
| 重写 90 个 skill | 只做去重与补调用，不重写内容 |
| 改造 webapp 前端 | 门户非复现必需，列为可选 |
| 等保、器械资质相关建设 | 不涉及对外经营与诊疗行为 |

---

## 2. 前置条件与依赖

### 2.1 软件依赖

| 项 | 要求 | 说明 |
|---|---|---|
| 操作系统 | Windows 10/11 x64 | 当前代码含 Windows 专有假设（`.bat`、`X-Kunai-Role` 头），macOS/Linux 不在本期范围 |
| Python | **3.13** | `requirements-cpu.txt` 头部声明 3.13，但 `pyproject.toml` 写 `>=3.10`。两者不一致，本期以 3.13 为准并在 S1 顺手修正 `pyproject.toml` |
| Git | 任意近期版本 | 用于分发与版本标记 |
| uv | 可选 | `uv sync` 更快，非必需 |
| 浏览器 | 任意 | 仅 webapp 门户需要 |

### 2.2 硬件

分发方与接收方均只需 CPU 即可完成 S0–S3、S5。GPU 仅在接收方需要深度学习训练时自备，`gpu_execution` 默认关闭，不影响复现流程。

### 2.3 仓库现状基线（实测，实施前请复核）

以下数字是方案设计依据，S0 阶段需重新核对一次，数字变了要同步调整工作量。

| 指标 | 实测值 | 来源 |
|---|---|---|
| 核心包 | 15 个（README 写 14，含 `medlongitudinal`） | `ls packages/` |
| 端到端方案 | 39 个（sol1~sol39，sol24 空） | `ls solutions/` |
| 平台自有 skill | 90 个，全部 `agent_created: true` | `grep -l "agent_created: true" skills/*/SKILL.md \| wc -l` |
| 开源 skill | 16 个类目目录 | `ls packages/medllm/skills/` |
| 含 kunai 硬编码路径的 .py | 181 个文件 / 390 行 | `_archive/scan_hardcode.py` |
| ├ 已有环境变量兜底 | 14 行 | 同上 |
| ├ 文档串/注释 | 50 行 | 同上 |
| └ 纯硬编码赋值 | 336 行 | 同上 |
| `get_param` 定义处 | 36 个 `solutions/*/config.py`，其中 35 个实现完全一致（sol24 无此函数，自带 paths.py） | `ls solutions/*/config.py \| wc -l` |
| 包根有 `__init__.py` | 2 / 15（`medradiomics`、`medtools`） | `ls packages/*/__init__.py` |
| `medstat` 结构 | 18 个编号子项目，15 个带 `pyproject.toml` | `ls packages/medstat/` |
| 其余包结构 | `pkg/pkg/` 布局，可正常 import | 如 `packages/medcausal/medcausal/` |
| MCP 服务器 | 0 | 全仓库检索 |
| 现有测试 | 3 个（`test_pretrain_hub` / `test_scripts` / `test_structure`） | `ls tests/` |

### 2.4 已具备的良好基础

这些不必重做，直接复用：

- `webapp/app/config.py` 使用 `BASE_DIR = Path(__file__).resolve().parent.parent` 相对定位。
- 解释器选择已有三级回退：`KUNAI_PYTHON_EXECUTABLE` > `config.yaml` > 当前解释器。
- GPU 主机与账号已通过 `KUNAI_GPU_HOST` / `KUNAI_GPU_USER` / `KUNAI_GPU_PYTHON` / `KUNAI_GPU_WORKER_PATH` 注入，不落仓库。
- `KUNAI_DATA_DIR` / `KUNAI_VAR_DIR` 环境变量机制已存在，可直接作为路径模块的范式。
- `requirements-cpu.txt` 已锁死版本号（`numpy==2.5.2`、`scipy==1.18.0`、`scikit-learn==1.9.0` 等）。

### 2.5 开工前必须先定的三件事

| 决策 | 选项 | 建议 |
|---|---|---|
| Python 版本口径 | 统一 3.13 / 放宽到 3.10 | 统一 3.13。3.10 会踩到你本机没踩过的坑，排障成本高于收益 |
| 是否分发 `pretrain/` | 分发 / 不分发 | 不分发。29 个 `.pth` 体积大且涉第三方许可，改为首次使用时按需下载 |
| 分发许可声明 | 沿用 Proprietary / 新写一份使用者协议 | 新写一份。Proprietary 意味着接收方处于「未授权使用」状态，需要明确授予复现权 |

---

## 3. 分阶段实施流程

每个阶段按「操作 → 预期结果 → 验证 → 回滚」组织。命令默认为 Git Bash（你的默认 shell），必要时标注 PowerShell 等价写法。

### S0　基线冻结（0.5 天）

**目的**：在改动任何代码前，先证明"当前状态下什么能跑、什么不能跑"，作为后续所有改动的对照。

**操作**

1. 确认工作区干净，避免把未提交改动混进基线。

```bash
cd /d/kunai
git status --short
git rev-parse --short HEAD
```

2. 记录 Python 与关键依赖版本，写入基线文件。

```bash
python -V
python -c "import numpy,scipy,pandas,sklearn;print(numpy.__version__,scipy.__version__,pandas.__version__,sklearn.__version__)"
```

3. 重新核对 2.3 节的实测数字，生成资产清单。

```bash
cd /d/kunai
ls packages/ | grep -c '^med'
ls -d solutions/sol* | wc -l
grep -l "agent_created: true" skills/*/SKILL.md | wc -l
python _archive/scan_hardcode.py | head -8
```

4. 跑一遍现有测试，记录结果。

```bash
cd /d/kunai
python -m pytest tests/ -q 2>&1 | tail -15
```

5. 挑一个最简方案做冒烟，确认当前能否跑通。

```bash
cd /d/kunai/solutions/sol14.radiomics-single_multi_center-survival_analysis-clinical
python main.py --mode data 2>&1 | tail -20
```

6. 把上述输出汇总为 `deliverables/baseline-v1.md`，作为后续对照。

**预期结果**

- 得到一份含提交号、Python 版本、依赖版本、资产计数、测试结果、冒烟结果的基线文档。
- 冒烟步骤**很可能失败**（因为数据目录 `E:/kunai/data` 在本机可能不存在，或路径为 `D:/kunai`）。失败是预期的，把完整报错原文记进基线文档，这就是 S1 要解决的第一批问题。

**验证**

基线文档中的资产计数与 2.3 节不一致时，以实测为准并回头修正 2.3 节，不要两处都留着不同数字。

**回滚**

本阶段只读不写代码，无需回滚。若误改文件，`git checkout -- <file>`。

---

### S1　路径可移植化（2 天）

**目的**：消除 336 行硬编码路径。核心策略是**改定义、不改调用点**，把工作量从 336 行压到 52 处。

**原理**

`solutions/*/config.py` 里 52 个 `get_param` 实现完全相同：

```python
def get_param(key, default=None):
    """Return value for key from config.yaml, falling back to default."""
    return _CFG.get(key, default)
```

所有 `get_param('radio_dir', 'E:/kunai/data/imaging/CT')` 都从这里取值。只要在这个函数出口加一层路径归一化，全部调用点自动生效，`train.py` / `eval.py` / `dataset.py` 一行都不用动。

**操作**

#### S1-1　新增路径模块（约 1 小时）

在仓库根新建 `kunai_paths.py`。这是全局唯一的路径事实源，后续所有模块都从这里取路径。

```python
"""kunai 路径事实源。仓库内所有路径解析都必须经过本模块。

优先级：显式环境变量 > 仓库根反推。
仓库根反推方式：本文件所在目录即仓库根，移动整个目录后自动生效。
"""
from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent


def repo_root() -> Path:
    """仓库根目录。支持 KUNAI_HOME 覆盖，默认取本文件所在目录。"""
    env = os.getenv("KUNAI_HOME", "").strip()
    return Path(env).resolve() if env else REPO_ROOT


def data_dir() -> Path:
    """数据根目录。支持 KUNAI_DATA_DIR 覆盖，默认 <root>/data。"""
    env = os.getenv("KUNAI_DATA_DIR", "").strip()
    return Path(env).resolve() if env else repo_root() / "data"


def legacy_to_current(value):
    """把历史硬编码的 kunai 绝对路径重写到当前仓库根。

    用于兼容 solutions 中 get_param 的默认值写法，
    以及 packages 内遗留的 E:/kunai/... 字面量。
    非字符串或非 kunai 路径原样返回。
    """
    if not isinstance(value, str):
        return value
    lowered = value.replace("\\", "/").lower()
    for marker in ("e:/kunai", "d:/kunai", "c:/kunai"):
        idx = lowered.find(marker)
        if idx >= 0:
            tail = value.replace("\\", "/")[idx + len(marker):].lstrip("/")
            return str(repo_root() / tail) if tail else str(repo_root())
    return value
```

**预期结果**：仓库根出现 `kunai_paths.py`，可被任意位置的脚本导入（前提是把仓库根加入 `sys.path`，S2 会统一处理）。

**验证**

```bash
cd /d/kunai
python -c "import kunai_paths as k; print(k.repo_root()); print(k.data_dir()); print(k.legacy_to_current('E:/kunai/data/clinical/clinical.csv'))"
```

期望输出第一行为 `D:\kunai`，第三行为 `D:\kunai\data\clinical\clinical.csv`。

#### S1-2　批量改造 35 处 `get_param`（约 1 小时）

写一个一次性脚本，对 `solutions/*/config.py` 中完全一致的那 3 行做替换。不要手工改，容易漏。

先做预演，确认命中数再写入。脚本实现见 `scripts/patch_get_param.py`（已随仓库提供，含标准英文 docstring 与中文 docstring 两个变体模板，并保留原文件行尾）：

```bash
cd /d/kunai
python scripts/patch_get_param.py            # 预演
python scripts/patch_get_param.py --apply    # 写入
```

替换后的 `get_param` 会在返回前做路径重写。注意根目录定位**必须向上查找 `kunai_paths.py`**，不能用固定的 `parents[n]`：`config.py` 位于 `solutions/solX/`，`parents[1]` 指向 `solutions/` 而非仓库根，写死层数会在不同嵌套深度下失效。

**预期结果**：输出 `匹配到统一模板: 35`，仅 `sol24` 未匹配（它没有 `get_param`，属正常）。

**验证**

```bash
cd /d/kunai
ls solutions/*/config.py | wc -l                                # 36
grep -rln "_rewrite_legacy_path" solutions/*/config.py | wc -l   # 35
```

cd /d/kunai/solutions/sol14.radiomics-single_multi_center-survival_analysis-clinical
python -c "from config import get_param; print(get_param('radio_dir', 'E:/kunai/data/imaging/CT'))"
```

期望输出指向 `D:\kunai\data\imaging\CT` 而不是 `E:\kunai\...`。

#### S1-3　处理非 `get_param` 的硬编码（约 3 小时）

剩余硬编码分三类，按类处理，不要逐个改。

| 类型 | 示例 | 处理方式 | 数量级 |
|---|---|---|---|
| 赋值语句 | `data_dir = Path("E:/kunai/data/structured")` | 改为 `Path(legacy_to_current("E:/kunai/data/structured"))` 或直接 `data_dir()` | 约 30 处 |
| `print` 提示 | `print("  - E:/kunai/data/clinical/clinical.csv")` | 改为 f-string 拼接 `str(data_dir())`，或直接删掉该行 | 约 30 处 |
| 路径比较 | `if mydir == 'E:/kunai/data/imaging/CT':` | 删除该判断或改为 `Path` 比较。**这是漏改后最容易静默出错的一类**，务必单独 grep 核对 | 约 10 处 |

定位路径比较类：

```bash
cd /d/kunai
grep -rn "== *['\"]E:/kunai" solutions/ packages/ --include=*.py
```

**预期结果**：三类均处理完毕。文档串与注释可保留原文，不阻塞运行，留到 S5 打包前统一清理。

**验证**

```bash
cd /d/kunai
python _archive/scan_hardcode.py 2>&1 | head -6
```

期望「纯硬编码赋值」从 336 行降到 100 行以下。剩余部分应主要是注释与文档串。

#### S1-4　修正 `config.yaml` 的解释器硬编码（约 10 分钟）

`webapp/config.yaml` 当前写着 `C:/Users/24030/.../kunai-sol/Scripts/python.exe`，这是另一台机器的路径，新机器必然不存在。

由于 `webapp/app/config.py` 已有三级回退（环境变量 > yaml > 当前解释器），只需把该字段置空：

```yaml
execution:
  # 留空则回退当前解释器（环境自包含，推荐）。如需指定，用环境变量
  # KUNAI_PYTHON_EXECUTABLE 覆盖，不要在此写死绝对路径。
  python_executable: ""
```

**预期结果**：门户在任意机器上启动时使用当前解释器。

**验证**

```bash
cd /d/kunai
grep -n "python_executable" webapp/config.yaml
grep -rn "C:/Users/24030" --include=*.py --include=*.yaml --include=*.md . | grep -v _archive
```

第二条命令应无输出。若有输出，逐条确认是否为可忽略的文档示例。

#### S1-5　修正 Python 版本口径（约 10 分钟）

```toml
# pyproject.toml
requires-python = ">=3.13"
```

同时把 `requirements-cpu.txt` 头部的 "Python 3.13" 说明与 `pyproject.toml` 对齐，避免接收方按 3.10 安装。

**阶段回滚**：S1 全部改动集中在 `kunai_paths.py`、`solutions/*/config.py`、`webapp/config.yaml`、`pyproject.toml` 四类文件，`git checkout -- solutions/ webapp/config.yaml pyproject.toml` 并删除 `kunai_paths.py` 即可回到 S0 状态。

---

### S2　统一入口与自检工具（2 天）

**目的**：解决"包怎么被 import"与"出错怎么自查"两个问题。这是接收方体验的决定环节。

**背景**：15 个包中只有 2 个在根有 `__init__.py`；`medstat` 是 18 个编号子项目，`from medstat import ...` 在当前结构下不成立。因此需要一个门面层，而不是去重构 15 个包的目录。

**操作**

#### S2-1　建立包级导入门面（约 4 小时）

在仓库根新建 `kunai_runtime.py`，负责把各包目录按需注入 `sys.path`。不做 pip 安装，避免动 15 个 `pyproject.toml`。

```python
"""kunai 运行时引导。统一处理各包的 sys.path 注入。

不同包的结构并不一致，这里按实测结果分三类处理：
  1. pkg/pkg/ 布局（medcausal、medkg 等）：注入 packages/<pkg>
  2. 编号子项目（medstat）：注入 packages/medstat/<NN>/src
  3. 混合体（medml）：注入 packages/medml，并保证 zkey_algo 可见
"""
from __future__ import annotations

import sys
from pathlib import Path

from kunai_paths import repo_root

_PACKAGES = repo_root() / "packages"


def enable_all() -> list[str]:
    """注入全部常规包路径，返回已注入目录列表。可重复调用。"""
    added = []
    for pkg in sorted(_PACKAGES.glob("med*")):
        if not pkg.is_dir():
            continue
        target = pkg
        # medstat 是编号子项目集合，注入其 src 而非根
        if pkg.name == "medstat":
            for sub in sorted(pkg.glob("[0-9][0-9]_*/src")):
                if str(sub) not in sys.path:
                    sys.path.insert(0, str(sub))
                    added.append(str(sub))
            continue
        if str(target) not in sys.path:
            sys.path.insert(0, str(target))
            added.append(str(target))
    return added


def enable_medstat(project: str) -> str:
    """按需注入 medstat 的单个子项目，如 enable_medstat('10_survival_analysis')。"""
    src = _PACKAGES / "medstat" / project / "src"
    if not src.is_dir():
        raise FileNotFoundError(f"未找到子项目: {project}")
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))
    return str(src)
```

**预期结果**：可通过一行 `kunai_runtime.enable_all()` 让 `from medcausal import ...` 之类导入成功。

**验证**

```bash
cd /d/kunai
python -c "
import kunai_runtime as R
print(len(R.enable_all()), 'paths added')
from medcausal import evalue
print('medcausal ok')
"
```

逐包验证，把结果记入 `deliverables/package-import-matrix.md`：

```bash
cd /d/kunai
python - <<'PY'
import kunai_runtime as R
R.enable_all()
mods = ["medcausal","medkg","medbio","meddrug","meduncertainty","medspectra","medtcm","medreport","medml","meddl","medradiomics","medtools","medllm","medlongitudinal","medstat"]
for m in mods:
    try:
        __import__(m); print("OK  ", m)
    except Exception as e:
        print("FAIL", m, type(e).__name__, str(e)[:70])
PY
```

**预期结果**：多数 OK。`medstat` 预期 FAIL（它是子项目集合，没有顶层模块），这属正常，用 `enable_medstat()` 单独处理。`meddl` 可能因缺 torch 而 FAIL，也属正常，记为"依赖未装"而非"结构错误"。

**区分两类失败，这是排障的关键**：若报 `ModuleNotFoundError: scipy` 之类，说明结构没问题、只是依赖没装，跑 `pip install -r requirements-cpu.txt` 即可；若报 `ModuleNotFoundError` 且模块名就是 `medcausal`，才是路径注入有问题。用 `find_spec` 单独确认，不会触发模块执行：

```bash
cd /d/kunai
python -c "
import importlib.util, kunai_runtime as R
R.enable_all()
print('found:', importlib.util.find_spec('medcausal') is not None)
"
```

这张矩阵是 S3、S5 的关键依据，必须留档。

#### S2-2　实现 `kunai doctor`（约 6 小时）

新建 `doctor.py`，用纯标准库实现，不引入新依赖。检查项要能覆盖接收方 90% 的失败场景。

```python
"""kunai 环境自检。输出可直接粘贴给他人求助的纯文本报告。"""
from __future__ import annotations

import importlib
import platform
import sys
from pathlib import Path

from kunai_paths import data_dir, repo_root

OK, WARN, FAIL = "OK  ", "WARN", "FAIL"


def _line(status: str, name: str, detail: str = "") -> str:
    return f"[{status}] {name:<34} {detail}"


def check_python() -> tuple[str, str]:
    v = sys.version_info
    if (v.major, v.minor) != (3, 13):
        return FAIL, f"需要 3.13，当前 {v.major}.{v.minor}.{v.micro}"
    return OK, f"{v.major}.{v.minor}.{v.micro}"


def check_repo() -> tuple[str, str]:
    root = repo_root()
    need = ["packages", "solutions", "skills"]
    missing = [n for n in need if not (root / n).is_dir()]
    if missing:
        return FAIL, f"仓库根 {root} 缺少目录: {', '.join(missing)}"
    return OK, str(root)


def check_packages() -> tuple[str, str]:
    """只验证包能否被找到，不真正 import。

    这里必须用 find_spec 而不是 import_module：真 import 会执行模块顶层代码，
    缺 scipy 之类的依赖时同样抛 ModuleNotFoundError，会被误报成「结构坏了」，
    让使用者去查目录，查半天也查不出来。依赖缺失交给 check_deps 报。
    """
    try:
        import kunai_runtime
        added = kunai_runtime.enable_all()
    except Exception as e:
        return FAIL, f"引导失败 {type(e).__name__}: {e}"
    if importlib.util.find_spec("medcausal") is None:
        return FAIL, "注入路径后仍找不到 medcausal，检查 packages 目录是否完整"
    return OK, f"已注入 {len(added)} 个路径"


def check_deps() -> tuple[str, str]:
    need = {
        "numpy": "2.5.2", "scipy": "1.18.0", "pandas": "2.3.3",
        "sklearn": "1.9.0", "lifelines": "0.30.3",
    }
    bad = []
    for mod, want in need.items():
        try:
            m = importlib.import_module(mod)
        except Exception:
            bad.append(f"{mod} 未安装")
            continue
        got = getattr(m, "__version__", "?")
        if got != want:
            bad.append(f"{mod} {got}≠{want}")
    return (FAIL, "; ".join(bad)) if bad else (OK, "版本全部匹配")


def check_data() -> tuple[str, str]:
    d = data_dir()
    if not d.is_dir():
        return WARN, f"数据目录不存在: {d}（首次使用需自建并放入自己的数据）"
    n = sum(1 for _ in d.rglob("*") if _.is_file())
    return (WARN, f"{d} 为空") if n == 0 else (OK, f"{d}（{n} 个文件）")


def check_gpu() -> tuple[str, str]:
    try:
        import torch
        if torch.cuda.is_available():
            return OK, f"CUDA 可用，{torch.cuda.get_device_name(0)}"
        return WARN, "torch 已装但 CUDA 不可用，深度学习任务将走 CPU"
    except Exception:
        return WARN, "未安装 torch，深度学习相关方案不可用（其他功能不受影响）"


def main() -> int:
    rows = [
        ("Python 版本", check_python()),
        ("仓库结构", check_repo()),
        ("包导入", check_packages()),
        ("核心依赖", check_deps()),
        ("数据目录", check_data()),
        ("GPU 可用性", check_gpu()),
    ]
    print("kunai doctor 环境自检")
    print("=" * 68)
    print(_line("", "平台", f"{platform.system()} {platform.release()}"))
    for name, (status, detail) in rows:
        print(_line(status, name, detail))
    print("=" * 68)
    fails = sum(1 for _, (s, _) in rows if s == FAIL)
    warns = sum(1 for _, (s, _) in rows if s == WARN)
    print(f"结果：{fails} 项失败，{warns} 项警告")
    if fails:
        print("请先处理 FAIL 项，WARN 项可按需处理。")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
```

**预期结果**：`python doctor.py` 输出六行状态与汇总。

**验证**

```bash
cd /d/kunai
python doctor.py; echo "exit=$?"
```

期望在你这台已配置好的机器上 0 失败。刻意制造一次失败验证检测能力：

```bash
cd /d/kunai
KUNAI_DATA_DIR=/d/kunai/not_exist python doctor.py | grep 数据目录
```

期望该行显示 WARN 并给出路径。

#### S2-3　补 `kunai` 命令入口（约 1 小时）

在 `pyproject.toml` 增加脚本入口，让接收方用 `kunai doctor` 而不是 `python doctor.py`：

```toml
[project.scripts]
kunai = "doctor:main"
```

安装方式二选一，写进文档：

```bash
# 方式一（推荐，不污染环境）：
cd /d/kunai && python -m pip install -e . --no-deps

# 方式二（最小侵入）：在仓库根执行
export PYTHONPATH="/d/kunai:$PYTHONPATH"
python doctor.py
```

**预期结果**：`kunai doctor` 可直接调用。

**验证**

```bash
cd /d/kunai && kunai doctor | tail -3
```

**阶段回滚**：删除 `kunai_runtime.py`、`doctor.py`，撤销 `pyproject.toml` 的 `[project.scripts]` 段。

---

### S3　干净机验证（1 天）

**目的**：在不是你日常环境的机器上从零走一遍，把"只有你能跑通"变成"别人也能跑通"。

**这是整个方案唯一无法跳过、也无法用推理代替的环节。**

**操作**

1. 选一台干净环境。优先级从高到低：另一台从未装过 Python 的 Windows 电脑 > 同一台机器新建 Windows 本地用户 > 虚拟机 > 全新 conda 环境（最弱，只能验证依赖不能验证路径）。

2. 把仓库复制为压缩包（**排除数据与权重**），放到一个和 `D:/kunai` 完全不同的路径，例如 `C:/Users/test/Downloads/kunai-test`。

```bash
cd /d
tar --exclude=data --exclude=pretrain --exclude=_archive \
    --exclude='__pycache__' --exclude='.git' --exclude='*.pkl' \
    -czf /c/Users/test/Downloads/kunai-test.tar.gz kunai
```

3. 按你准备随包发布的安装文档，逐字照做，**不许凭记忆跳步**。每遇到一处卡住，立刻记录：卡在哪一步、原始报错、你怎么解决的。

4. 装完后依次验证四项：

```bash
cd /c/Users/test/Downloads/kunai-test
python doctor.py                      # 期望 0 失败
python -c "import kunai_paths as k; print(k.repo_root())"
cd solutions/sol14.*/ && python main.py --mode data
```

5. 把记录整理成 `deliverables/clean-install-log.md`，并据此修订安装文档。**修订后的文档才是交付物**，你的记忆不是。

**预期结果**

- 至少暴露 3 处只在你机器上成立的假设。常见的有：`E:/kunai` 某处未替换干净、`zkey_algo` 未随包、`medstat` 子项目路径拼接错误、`.env` 缺失。
- 30 分钟内装完。若超过，说明文档或脚本还缺自动化，回到 S2 补。

**验证**

换路径验证（不必换机器也可做，成本低但价值高）：

```bash
cd /c/Users/test/Downloads/kunai-test
python -c "
import kunai_paths as k
print('root =', k.repo_root())
print('data =', k.data_dir())
assert str(k.repo_root()).startswith('C:'), '路径未跟随仓库移动'
print('路径跟随正常')
"
```

**回滚**：本阶段不修改基准仓库，只产出记录。修订文档时改的是 `deliverables/` 下的文件。

---

### S4　MCP 本地服务（5 天）

**目的**：让 skill 从"讲方法"变成"能执行"。当前 90 个 skill 没有一个调用 `med*` 包，这是复现失败的根本原因。

**形态决策**

必须做成**本地 stdio 服务**，由 WorkBuddy 在用户本机拉起。理由有三：数据在用户硬盘上，进程内可直接读写；无需服务器与网络；不涉数据传输合规问题。不要做 HTTP 远程服务。

**操作**

#### S4-1　确定工具清单（0.5 天）

不要尝试把包里的函数逐个暴露（`medstat` 单个子项目就有数十个函数，全量暴露会让模型无法选择）。只做任务级工具，第一版 6 个：

| 工具名 | 能力 | 底层调用 | 输入 | 输出 |
|---|---|---|---|---|
| `kunai_describe` | 描述性统计 + 正态性检验 | `medstat/01_descriptive_normality` | CSV 路径、列名列表 | 结果表 + 图 |
| `kunai_survival` | KM 曲线 + Cox 回归 | `medstat/10_survival_analysis` | CSV、时间列、事件列、协变量 | 图 + HR 表 |
| `kunai_radiomics_model` | 影像组学特征建模与验证 | `medml` + `medradiomics` | 特征 CSV、标签列、划分方式 | AUC/C-index + 图 |
| `kunai_diff_expression` | 差异表达分析 | `medbio` | 表达矩阵、分组列 | 差异表 + 火山图 |
| `kunai_plot_journal` | 期刊风格图表 | `medtools` | 数据、图型、输出路径 | PNG/SVG |
| `kunai_literature` | 文献检索与去重 | `medllm` + 检索 | 检索式、年限 | 文献表 |

**预期结果**：一份工具清单，每项都能对应到仓库里真实存在的模块路径。清单里任何一项找不到实现，就删掉，不要留着当占位。

#### S4-2　实现服务骨架（2 天）

新建 `mcp_server/` 目录，用官方 Python SDK：

```bash
cd /d/kunai
python -m pip install "mcp[cli]"
```

骨架要求四条，缺一不可：

1. **单入口**：`mcp_server/server.py` 启动时调用 `kunai_runtime.enable_all()`，复用 S2 的路径逻辑，不要另写一套。
2. **输入校验**：每个工具入口先用 `pydantic` 或手写校验，确认路径存在、列名存在、输出目录可写。校验失败返回结构化错误，不抛裸异常。
3. **异步长任务**：深度学习训练可能数小时，禁止在工具调用内同步阻塞。实现 `submit` 返回 `job_id`，`status` 查询进度，`result` 取产物，作业状态落 SQLite（可复用 `webapp/var/` 下的库文件）。
4. **产物目录契约**：所有输出写入 `data/_outputs/<job_id>/`，返回该目录下的文件列表。不要写到 `solutions/` 里，避免污染源码。

**预期结果**：服务可被 WorkBuddy 拉起，工具列表可见。

**验证**

```bash
cd /d/kunai
python -m mcp_server.server --list-tools
```

再用 WorkBuddy 的 MCP 配置接入本机服务，手动调用一次 `kunai_describe`，确认返回结果表而非报错。

#### S4-3　逐个工具落地并验证（2.5 天）

每做完一个工具就验证一次，不要攒到最后一起测。验证标准是"输入一个真实 CSV，产出一张能看懂的图"，不是"函数没报错"。

**阶段回滚**：`mcp_server/` 独立目录，删除即回滚，不影响主仓库。

---

### S5　Skill 治理与分发包（3 天）

**目的**：让 skill 与 S4 的工具对接，并把仓库整理成可分发的形态。

**操作**

#### S5-1　合并近义 skill（1 天）

实测存在明显重复，对外分发前必须合并，否则接收方无法判断用哪个：

| 重复组 | 成员 | 处理建议 |
|---|---|---|
| 引用管理 | `citation-management`、`citation-manager` | 合并为一个 |
| 深度研究 | `deep-research`、`deep-research-pro`、`academic-deep-research` | 保留 `deep-research-pro`，其余合并 |
| 文献检索 | `literature-search`、`literature-review`、`literature-deep-reading-workbench`、`clinical-research-literature-search` | 按"检索/综述/精读"三职能各留一个 |
| 学术写作 | `academic-writer`、`academic-paper-assistant`、`academic-research` | 合并为一个并明确边界 |

**预期结果**：skill 从 90 个降到 40~50 个，每个都有不可替代的定位。

**验证**

```bash
cd /d/kunai
ls -d skills/*/ | wc -l
grep -h "^name:" skills/*/SKILL.md | sort | uniq -d   # 应为空
```

#### S5-2　让 skill 真正调用工具（1.5 天）

这是把"复现说明书"变成"复现能力"的关键一步。挑 10 个高频 skill，在 `SKILL.md` 里加一节明确的工具调用说明：

```markdown
## 可用工具

本 skill 依赖以下 MCP 工具，调用前确认 kunai doctor 全部通过：

- `kunai_describe`：数据概览与正态性检验。输入 CSV 绝对路径与关注列名。
- `kunai_survival`：生存分析。输出 KM 图与 HR 表至 `data/_outputs/<job_id>/`。

若工具不可用，退化为给出统计方案与代码片段，并明确告知用户未执行计算。
```

**预期结果**：至少 10 个 skill 与工具形成闭环，且都写明降级行为。

**验证**：在 WorkBuddy 里用其中一个 skill 走完整流程，确认调用到工具并产出文件。

#### S5-3　构建分发包（0.5 天）

**分发包绝不能包含数据与权重。** 仓库现有 `data/` 约 8,995 个文件、`pretrain/` 有 29 个 `.pth`，一旦打包外发会同时带来合规与体积问题。

```bash
cd /d
tar --exclude=data --exclude=pretrain --exclude=_archive \
    --exclude='__pycache__' --exclude='.git' --exclude='*.pkl' \
    --exclude='results' --exclude='*.sqlite3' \
    -czf kunai-dist-v1.tar.gz kunai
```

同时补三份文件：

1. `INSTALL.md`：按 S3 修订后的实际步骤写，含每步预期输出。
2. `DATA_LAYOUT.md`：明确 `data/` 下需要什么目录结构（如 `data/clinical/clinical.csv`、`data/imaging/CT/`），接收方自备数据时照此放置。
3. `USER_AGREEMENT.md`：授予复现权，写明不含商用再分发、不含原始临床数据、方法论结论需自行核验。

**验证**

```bash
tar -tzf kunai-dist-v1.tar.gz | grep -cE "^kunai/(data|pretrain)/"   # 必须为 0
tar -tzf kunai-dist-v1.tar.gz | wc -l
du -h kunai-dist-v1.tar.gz
```

**阶段回滚**：删除 `kunai-dist-v1.tar.gz` 与三份新增文档即可。

#### S5-4　建立增量同步通道（0.5 天）

**目的**：解决"你出了新算法，接收方怎么拿到"的问题。没有这条通道，每更新一次就要让所有人重装一遍，做不到"同步用上"。

**三条设计原则**

1. **算法与数据分离**。新算法只应落在 `packages/`、`skills/`、`solutions/`；接收方的 `data/`、`data/_outputs/` 不被触碰，因此覆盖式更新是安全的。
2. **单向且可回溯**。接收方只拉取、不回写。每次更新带版本号，出问题能退回上一版。
3. **更新后强制自检**。拉取完成立刻跑 `kunai doctor` 与一次冒烟，失败自动回滚，不允许"更新成功但跑不了"的状态存在。

**三级方案，第一期只做第二级**

| 级别 | 方式 | 适用 | 是否第一期 |
|---|---|---|---|
| 一级 | 接收方自己 `git pull` | 对方有 Git 基础且能访问私有仓库 | 否，作为备选写进文档 |
| 二级 | 增量包 + `kunai update` | 大多数研究生，不会用 Git | **是** |
| 三级 | 远程托管自动拉取 | 用户规模上量后 | 否，需托管与鉴权，暂不引入 |

**二级方案实现要点**

`kunai update` 只做四件事，不做更多：

1. **白名单覆盖**：仅允许写入 `packages/`、`skills/`、`solutions/`、以及仓库根的白名单文件（`kunai_paths.py`、`kunai_runtime.py`、`doctor.py`、`kunai_version.py`）。
2. **黑名单保护**：`data/`、`pretrain/`、`_archive/`、`.env`、`webapp/var/`、任何 `results/` 一律拒绝写入，命中即中止并报错。
3. **先备份再覆盖**：解压前把将被覆盖的目录打包到 `.kunai_backup/<版本号>-<时间戳>/`。
4. **自检失败自动还原**：覆盖后执行 `python doctor.py`，退出码非 0 则从备份还原并提示原因。

版本号集中放在仓库根 `kunai_version.py`，单一事实源：

```python
__version__ = "1.0.0"
__released__ = "2026-11-14"
```

`doctor.py` 的输出里也带上这一行，便于远程排障时确认对方版本。

**预期结果**：你改完算法，打一个增量包，接收方执行一条命令即可同步，且同步失败不会把他们的环境弄坏。

**验证**（用假包测，不要拿真改动试）

```bash
# 1. 正常升级：改版本号后打包，确认备份生成、doctor 通过
cd /d/kunai && python -c "print(open('kunai_version.py').read())"
# 造包 → 执行 kunai update → 检查 .kunai_backup/ 下出现新目录

# 2. 坏包回滚：故意放一个语法错误的 .py 进去
# 执行 update 后应自动还原，且 doctor 仍通过、原有功能不受影响

# 3. 越权保护：包里塞一个 data/xxx.csv
# 执行 update 应立即中止并报「命中黑名单」
```

三项全过才算这条通道可用。

**风险提示**

接收方若自行修改过 `packages/` 内文件，覆盖会丢失其改动。缓解办法有两条，都要写进文档：一是 `INSTALL.md` 明确"不要直接改 `packages/`，扩展请放 `solutions/` 或自己的目录"；二是备份目录保留最近 5 份，供人工取回。

**阶段回滚**：删除 `kunai_version.py` 与 `kunai update` 子命令实现即可，不影响已有的分发包。

---

### S6　Buddy 引导（1 天）

**目的**：把 S2 与 S5 的产物包装成接收方的第一次对话体验。它不承载功能，只负责让人少走弯路。

**操作**

写一个 `skills/kunai-init/SKILL.md`，工作流固定为五步：

1. 询问安装路径与是否有 GPU，不假设。
2. 调用 `kunai doctor`，把 FAIL 项按"原因 / 修复命令 / 修好后怎么确认"三段解释。
3. 引导建立 `data/` 目录结构，给一个最小示例 CSV 让用户先跑通，再换自己的数据。
4. 跑一个最小方案（如 `kunai_describe`），确认产出文件。
5. 输出一份"你的环境档案"，含路径、Python 版本、可用工具、不可用能力清单。

**预期结果**：新用户在一次对话内完成从安装到跑出第一张图。

**验证**：找一个没接触过 kunai 的人按引导走一遍，记录卡点。这一步的反馈比自测有效得多。

---

## 4. 关键注意事项

### 4.1 顺序与依赖

1. **S3 不可跳过、不可用推理代替**。你自己机器上跑通不代表别人能跑通，`C:/Users/24030/...` 那个解释器路径就是证据。
2. **S4 不要早于 S1 完成**。MCP 工具内部同样要解析路径，路径仍是硬编码时做工具只会把问题埋得更深。
3. **S5 不要早于 S3**。没验证过分发包能装通，整理得再干净也可能打个坏包。

### 4.2 改造策略

4. **改定义，不改调用点**。52 处 `get_param` 优于 336 处字面量，这个杠杆要用足。
5. **不要重构 15 个包的目录**。它们结构不一致是历史事实，用 `kunai_runtime` 门面绕过，成本相差一个数量级。
6. **`medstat` 单独对待**。它是 18 个编号子项目的集合，没有顶层模块，`from medstat import ...` 不成立，文档里不要写这种示例。
7. **路径比较是隐形杀手**。`if mydir == 'E:/kunai/...'` 这类判断改漏了不会报错，只会静默走错分支。改完必须单独 grep 核对。

### 4.3 内容与合规

8. **skill 全部为 AI 生成，无一经过人工验证**。90/90 均为 `agent_created: true`。对外分发时必须在使用者协议里写明"方法论参考，结论需自行核验"，否则出错成本由你的信誉承担。
9. **数据与权重不进分发包**。这是硬规则，不是优化项。
10. **第三方许可需清点**。`packages/medllm/skills/` 的 16 类开源 skill 各有许可，`courses/` 与文档中若含期刊插图需单独确认。根 `LICENSE` 为 Proprietary，意味着接收方在无附加协议时处于未授权状态。
11. **不要承诺论文产出**。定位为方法与工具，不承诺录用结果。

### 4.4 平台限制

12. **Windows 专有假设仍在**。`.bat` 脚本、`X-Kunai-Role` 请求头、`ssh` 调用都绑定 Windows。若接收方用 macOS 或 Linux，`kunai doctor` 应明确报"不支持"而不是跑到一半失败。至少要在 `doctor.py` 里加平台判断。
13. **GPU 由用户自备**。`gpu_execution` 默认 `false`，深度学习方案在无 GPU 时应给出明确提示并降级到 CPU，不要静默报错。

### 4.5 文档纪律

14. **任何数字都以脚本核对**。README 写 14 个包实际 15 个，这类漂移在对外交付时会被逐字质疑。S0 与 S5 各核对一次。
15. **安装文档以 S3 的实际记录为准**，不要凭记忆写。

---

## 5. 阶段验证汇总

| 阶段 | 必须通过的验证命令 | 通过标准 |
|---|---|---|
| S0 | `python -m pytest tests/ -q` | 记录基线，允许有失败但需留档 |
| S1 | `python _archive/scan_hardcode.py` | 纯硬编码赋值 < 100 行 |
| S1 | `python -c "import kunai_paths as k;print(k.repo_root())"` | 输出当前实际仓库根 |
| S1 | `grep -rn "C:/Users/24030" . --include=*.yaml` | 无输出 |
| S2 | `python doctor.py; echo $?` | 退出码 0，0 项失败 |
| S2 | `python -c "import kunai_runtime as R;R.enable_all();import medcausal"` | 无异常 |
| S3 | 干净机上 `kunai doctor` | 30 分钟内 0 失败 |
| S3 | 仓库整体换路径后再跑 doctor | 仍 0 失败 |
| S4 | `python -m mcp_server.server --list-tools` | 列出 ≥6 个工具 |
| S4 | 调用 `kunai_describe` 传真实 CSV | 产出结果表与图文件 |
| S5 | `grep -h "^name:" skills/*/SKILL.md \| sort \| uniq -d` | 无输出（无重名） |
| S5 | `tar -tzf kunai-dist-v1.tar.gz \| grep -cE "^kunai/(data\|pretrain)/"` | 输出 0 |
| S6 | 陌生人按引导走一遍 | 一次对话内跑出第一张图 |

---

## 6. 附录

### 6.1 新增文件清单

| 文件 | 阶段 | 作用 |
|---|---|---|
| `kunai_paths.py` | S1 | 路径唯一事实源 |
| `_archive/patch_get_param.py` | S1 | 一次性批量改造脚本，用完可删 |
| `_archive/scan_hardcode.py` | S0 | 硬编码扫描，长期保留作回归检查 |
| `kunai_runtime.py` | S2 | 各包 sys.path 注入门面 |
| `doctor.py` | S2 | 环境自检 |
| `mcp_server/` | S4 | MCP 本地服务 |
| `skills/kunai-init/SKILL.md` | S6 | 引导会话 |
| `INSTALL.md` / `DATA_LAYOUT.md` / `USER_AGREEMENT.md` | S5 | 分发文档 |

### 6.2 环境变量约定

| 变量 | 默认 | 用途 |
|---|---|---|
| `KUNAI_HOME` | 仓库根（自动反推） | 覆盖仓库根路径 |
| `KUNAI_DATA_DIR` | `<root>/data` | 覆盖数据目录，接收方数据可放在任意位置 |
| `KUNAI_VAR_DIR` | `<root>/webapp/var` | 运行态目录（已有） |
| `KUNAI_PYTHON_EXECUTABLE` | 当前解释器 | 门户执行脚本用的解释器（已有） |
| `KUNAI_GPU_HOST` / `KUNAI_GPU_USER` / `KUNAI_GPU_PYTHON` / `KUNAI_GPU_WORKER_PATH` | 空 | GPU 远程调度（已有） |

### 6.3 常见故障对照

| 现象 | 大概率原因 | 处理 |
|---|---|---|
| `ModuleNotFoundError: medcausal` | 未调用 `enable_all()` | 先 `import kunai_runtime; kunai_runtime.enable_all()` |
| `ModuleNotFoundError: scipy` / `numpy` 等 | 依赖未装，**不是**结构问题 | `pip install -r requirements-cpu.txt` |
| `ModuleNotFoundError: zkey_algo` | `packages/medml` 未在 sys.path | 确认 `enable_all()` 已注入 `packages/medml` |
| `FileNotFoundError: E:/kunai/data/...` | 路径归一化未覆盖 | 查 `_archive/scan_hardcode.py` 的剩余逻辑行 |
| `config.yaml` 解释器不存在 | 仍为他人绝对路径 | 置空，走三级回退 |
| `from medstat import xxx` 失败 | 结构如此，不是 bug | 用 `kunai_runtime.enable_medstat('10_survival_analysis')` |
| skill 说"已分析"但无产物 | skill 未接工具 | 按 S5-2 补工具调用说明 |

### 6.4 最小可行里程碑

若时间有限，只做 S0–S3（约 5.5 天），即可实现"别人能在自己电脑上装通并跑通示例"。S4 之后再补，能力才完整。**不要跳过 S3 直接做 S4**，那会得到一个装不上但功能很全的包。
