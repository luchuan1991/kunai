# requirements.md · kunai 环境契约

> 这份文件回答一句话：**「在一台新机器上，要把 kunai 跑到什么程度，需要装什么、配什么、怎么证明装对了。」**
>
> 它**不替代** `pyproject.toml` 与 `requirements-*.txt`，三者的分工是：

| 文件 | 是什么 | 谁读 | 能不能手改 |
|---|---|---|---|
| `pyproject.toml` | 依赖的**约束**（范围、可选组） | pip / 构建 | ✅ 改约束改这里 |
| `requirements-cpu.txt` `requirements-gpu.txt` `requirements-npu.txt` | 依赖的**锁**（精确版本，可复现） | pip / CI | ❌ 只由 pyproject 生成 |
| **本文件** | 环境的**契约**（要装什么、配什么、怎么验收） | 人 / 运维 | ✅ 改流程改这里 |

改任何一条依赖，三处必须同批改：`pyproject.toml` → 重新生成 `requirements-*.txt` → 更新本文件的对应表格。**只改一处视为未完成。**

---

## 一、支持矩阵

| 维度 | 支持 | 说明 |
|---|---|---|
| 操作系统 | Windows 10/11 x64 · Ubuntu 22.04/24.04 · macOS 13+ | Windows 走 `.bat`，Linux 走 `deploy/install.sh`，mac 走桌面端 |
| Python | **3.11 / 3.12 / 3.13**（推荐 3.13） | `pyproject` 写的 `>=3.10`，但 3.10 已停止安全更新，**新部署不要再用 3.10** |
| 解释器来源 | 系统 Python / 独立发行版 / 便携版均可 | **不允许**把解释器路径写进代码，见第四节 |
| 加速器 | CPU（默认） · NVIDIA GPU（可选） · 昇腾 NPU（可选，仅 Linux） | GPU/NPU 不是必需，缺了只影响深度学习与影像推理 |
| 数据库 | SQLite（默认，自包含） · PostgreSQL（多用户生产） | 用 `KUNAI_CLINICAL_DB_URL` 切换 |
| 外部服务 | OpenAI 兼容大模型端点 · AutoDL（GPU 租用） · Ollama（可选，本地模型） | 三者都**可以没有**，缺了大模型则框架生成退回规则骨架 |

---

## 二、依赖分层（装哪一层取决于你要干什么）

### 2.1 Python 包

| 组 | 装什么 | 什么时候必须装 | 大致体积 | 验收 |
|---|---|---|---|---|
| **core**（默认） | fastapi · uvicorn · pyyaml · python-multipart · pandas · numpy · openpyxl · XlsxWriter · python-docx | **任何部署** | ~120 MB | `python -c "import fastapi, pandas, openpyxl"` |
| `stat` | scipy · statsmodels · lifelines · matplotlib · seaborn | 临床统计、生存分析、出图 | ~250 MB | `python -c "import statsmodels, lifelines"` |
| `ml` | scikit-learn · xgboost · lightgbm | 机器学习建模 | ~300 MB | `python -c "import sklearn, xgboost, lightgbm"` |
| `imaging` | SimpleITK · pydicom · opencv-python-headless · scikit-image · Pillow · dcmrtstruct2nii · svglib · reportlab · resvg-py | 影像组学、DICOM、SVG 转投稿图 | ~400 MB | `python -c "import SimpleITK, pydicom, cv2"` |
| `dl` | torch · torchvision（**CPU 版**） | 深度学习推理、跑论文代码 | ~2 GB（CUDA 版另算） | `python -c "import torch; print(torch.__version__)"` |
| `llm` | transformers | 本地大模型 / 本地权重 | ~1 GB + 权重 | `python -c "import transformers"` |
| `chemistry` | rdkit · meeko · gemmi | 分子对接、ADMET | ~200 MB | `python -c "import rdkit"` |

安装命令（本地 CPU）：

```powershell
cd D:\kunai\BaiduSyncdisk\webapp
python -m venv .venv
.venv\Scripts\python.exe -m pip install -U pip
.venv\Scripts\python.exe -m pip install -e ".[stat,ml,imaging]"
```

> 服务器上**不要**直接装 `dl`：默认会拉 CUDA 版 torch，白白多占 2 GB 显存依赖。需要时显式装 CPU 版：
> `pip install torch --index-url https://download.pytorch.org/whl/cpu`

### 2.2 算法包（17 个，可选）

`packages/med*` 是 8.3 万个独立可安装的算法包，平台本体**不依赖**它们，但测试与高级分析要用：

```powershell
pip install hatchling
Get-ChildItem packages -Directory | ForEach-Object {
  if (Test-Path "$($_.FullName)\pyproject.toml") { pip install -e $_.FullName }
}
```

### 2.3 系统级依赖（按功能启用，非必需）

| 能力 | 依赖 | 缺了会怎样 | 检测方式 |
|---|---|---|---|
| 投稿级 PDF 排版 | TeX Live（`xelatex` + `latexmk` + `biber`） | 「编译 PDF」步骤失败，`.tex` 仍可下载 | `xelatex --version` |
| R 统计路径 | R 4.x + `pwr` `meta` `rms` `survival` 等 | R 模板不可用，Python 路径不受影响 | `Rscript --version` |
| 文档互转 | Pandoc | Word/LaTeX/HTML 互转不可用 | `pandoc --version` |
| 沙箱执行 | Docker | 只能走白名单 shell 执行器（功能受限，安全） | `docker --version` |
| 浏览器自动化 | Playwright + Chrome | PubMed/Crossref 抓取退回 HTTP 直连 | `python -c "import playwright"` |
| 标注与影像工具 | FreeSurfer/FSL 等 | 仅对应页面不可用 | 见 `agent_catalog.PROBE_COMMANDS` |

**口径**：系统级依赖一律**按需装**，装不上不影响平台启动。启动自检只报「未安装」，不阻断。

---

## 三、配置项（环境变量是唯一事实源）

优先级：**环境变量 > `webapp/config.yaml` > 代码默认值**。生产环境只改环境变量，不改镜像里的配置文件。

### 3.1 必填（按部署形态）

| 变量 | 本地单机 | 阿里云 | 作用 |
|---|---|---|---|
| `KUNAI_HOME` | 可省 | **必填** `/opt/kunai` | 仓库根；省了走「脚本所在目录」 |
| `KUNAI_VAR_DIR` | 可省 | **必填** `/data/kunai/var` | 上传区、产物、任务、课题。**不设 = 重装即丢** |
| `KUNAI_SECURITY` | 可省（normal） | **必填** `strict` | strict 下除白名单外全部 `/api/*` 要求登录 |
| `KUNAI_REQUIRE_LOGIN` | 默认 1 | **1** | 未登录访问根路径的处置 |
| `KUNAI_ADMIN_ONLY_SIGNUP` | 默认 1 | **1** | 关闭自助注册，账号由管理员建 |
| `KUNAI_LLM_BASE_URL` / `KUNAI_LLM_API_KEY` / `KUNAI_LLM_MODEL` | 可省 | **建议填** | 不填则智能体退化为规则骨架 |
| `KUNAI_CLINICAL_API_KEY` | 可省 | **必填**（`openssl rand -hex 32`） | 临床接口认证；未配置时临床接口返回 503 |

### 3.2 按需

| 分组 | 变量 | 说明 |
|---|---|---|
| 路径 | `KUNAI_DATA_DIR` · `KUNAI_EXTERNAL_DATA` · `KUNAI_SKILLS_DIR` | 数据根 / 只读原始数据 / 技能目录 |
| 执行 | `KUNAI_ALLOW_SCRIPT_EXECUTION` | 默认 `false`。**临床环境必须保持 false**；云端给用户跑分析才设 true |
| 大模型 | `KUNAI_LLM_*` | OpenAI 兼容端点（DeepSeek / 通义 / 自建） |
| 算力 | `KUNAI_AUTODL_TOKEN` · `KUNAI_MAX_GPU_HOURS` · `KUNAI_CREDIT_PER_YUAN` | GPU 租用与成本红线，按秒计费 |
| 智能体 | `KUNAI_AGENT_COLLAB` · `KUNAI_AGENT_INTERACTIVE` · `KUNAI_AGENT_MEMORY` · `KUNAI_AGENT_MEMORY_TOPK` · `KUNAI_AGENT_MEMORY_MIN_SCORE` · `KUNAI_AGENT_MAX_REPAIRS` | 多角色协作 / 人在回路 / 经验记忆 |
| 运维 | `KUNAI_RETENTION_DAYS` · `KUNAI_AGENT_MAX_MINUTES` · `KUNAI_SANDBOX` · `TZ` | 产物留存 · 单任务上限 · 沙箱驱动 · 时区 |

完整清单与注释见 `.env.example`（开发）与 `deploy/.env.prod.template`（生产）。

**密钥铁律**：`.env` / `.env.prod` 永不进版本库，永不进日志、截图、报错信息。

---

## 四、路径不变量（违反必出「换机即坏」）

`kunai_paths.py` 是**唯一**允许解析路径的地方。其余任何模块都不许出现绝对路径。

| 变量 | 含义 | 默认 |
|---|---|---|
| `KUNAI_HOME` | 仓库根 | `kunai_paths.py` 所在目录 |
| `KUNAI_VAR_DIR` | 运行态产物 | `webapp/var/` |
| `KUNAI_DATA_DIR` | 数据根 | 桌面端按 OS 落用户目录；服务器**必须显式设** |
| `KUNAI_EXTERNAL_DATA` | 只读原始数据 | 仓库 `data/`（存在才启用） |

历史遗留的 `E:/kunai/...` 字面量由 `legacy_to_current()` 自动重写到当前仓库根 —— 这是搬迁补丁，**不是**允许写绝对路径的理由。

---

## 五、端口

| 端口 | 服务 | 暴露范围 |
|---|---|---|
| 8000 | kunai（uvicorn） | 本地 `127.0.0.1:8000`；云端只经 Nginx 反代，**不直接对公网** |
| 5432 | PostgreSQL（可选） | 仅容器网络 / 内网 |
| 11434 | Ollama（可选） | 仅本机 |

---

## 六、验收（装完必须跑，全绿才算装完）

| # | 检查 | 命令 | 通过标准 |
|---|---|---|---|
| 1 | 依赖完整性 | `python doctor.py` | 无 `FAIL`；`WARN` 需逐条确认是「按需未装」 |
| 2 | 服务自检 | `python run.py --port 8000` | 横幅打印 `[自检] 已就绪` |
| 3 | 健康接口 | `curl http://127.0.0.1:8000/api/health` | `{"status":"ok", ...}` 且含 `scripts_dir` |
| 4 | 智能体环境 | `curl http://127.0.0.1:8000/api/agent/env` | `ok:true`，`llm.ready` 与 `sandbox` 状态符合预期 |
| 5 | GPU（可选） | `python verify_gpu.py` | 全过；无 GPU 时明确输出「未检测到」而非报错 |
| 6 | NPU（可选） | `python verify_npu.py` | 同上 |

**验收记录**：把第 1、3、4 项的输出贴进部署记录，和版本号一起存档。没有记录的部署不算完成。

---

## 七、本地与云端的最小差异

| 项 | 本地单机 | 阿里云 ECS |
|---|---|---|
| 监听 | `127.0.0.1:8000` | `127.0.0.1:8000` + Nginx 反代 |
| 安全档位 | `normal` | `strict` |
| 存储 | `webapp/var/` | `/data/kunai/var`（挂数据盘） |
| 进程 | 前台窗口 | systemd（`deploy/kunai.service`，4 worker） |
| 模型 | 可 Ollama 本地 | 必须外部 OpenAI 兼容端点 |
| 多用户 | 单租户 | 套餐 + 算力扣点 + 审计 |

**同一条铁律**：两个环境的**代码完全相同**，差异只由环境变量与 `deploy/` 表达。任何 `if 环境 == 生产` 的分支都是错误设计。

---

## 八、已知冲突与取舍

| 冲突 | 现状 | 取舍 |
|---|---|---|
| torch CPU vs CUDA | `pyproject` 的 `dl` 组装的是默认源 | 服务器显式用 CPU 源；GPU 训练走 AutoDL，不在 ECS 上跑 |
| Pillow 版本 | 与 `pdfplumber` 存在版本冲突 | 优先保 Streamlit/图表链路，`pdfplumber` 功能降级 |
| R 与 Python 双路径 | 同一统计能力有两套实现 | 以 Python 为主路径，R 为补充；**同一篇分析只用一条**，避免结果不一致 |
| 3.10 下限 | `pyproject` 写 `>=3.10` | 新部署用 3.13；3.10 仅保留兼容，不再测试 |

---

## 九、变更规则

1. 加依赖 → 改 `pyproject.toml` → 重新生成三份锁文件 → 更新本文第二节表格 → 跑第六节验收。
2. 加环境变量 → 同时改 `.env.example`、`deploy/.env.prod.template`、本文第三节。
3. 加系统级依赖 → 本文第二节表格 + `agent_catalog.PROBE_COMMANDS`（让前端能显示「已装/未装」）。
4. 任何一项没做全，PR 视为未完成。
