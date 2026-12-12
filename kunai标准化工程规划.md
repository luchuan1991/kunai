# kunai 标准化工程规划

> 目标：把「一台机器上能跑起来的项目」变成「任何人、任何机器、任何时候都能装出同一个环境、跑出同一份结果、发布同一个版本」的工程。
>
> 2026-12-12 ｜ 基于本机实测（Windows 10 / `D:\kunai\BaiduSyncdisk`）

---

## 一、结论先说

kunai 的**功能密度**已经很高（106 种统计方法、217 张图、17 个算法包、383 张实验室卡片、三模式科研智能体），问题不在能力，在**可复现性**：

> 同一份代码，换一台机器装不起来；装起来了，也没人能说清"装对了"。

三处硬伤，按修复顺序：

1. **解释器不可复现** —— 两个 venv 都指向已不存在的用户目录，`python` 不在 PATH。
2. **依赖三处声明、互不校验** —— `pyproject` 可选组 / `requirements-*.txt` / README 表格。
3. **契约不在代码里** —— 智能体的角色与阶段硬编码，`requirements.md`、`agent.md` 这类文件没人读。

标准化不是重写，是**给已有能力加可验证的边界**。五周内可完成，不打断现有开发。

---

## 二、现状诊断（只列有证据的）

| # | 现象 | 证据 | 后果 |
|---|---|---|---|
| 1 | 虚拟环境不可用 | `webapp/.venv/pyvenv.cfg`：`home=C:\Users\rd14-stu122\...`，`command=... -m venv D:\kunai_npu\webapp\.venv` | 换用户名/换盘符即失效；仓库搬过一次，venv 没跟着搬 |
| 2 | 两个 venv 并存 | `webapp/.venv` 与 根 `.venv_pnp`，均指向同一失效路径 | 无从判断该用哪个 |
| 3 | 无系统 Python | `python` 解析到 `WindowsApps` 商店占位符；`py` 启动器不存在 | 新机器第一步就卡住 |
| 4 | 无 git 工具链 | `git` 不在 PATH；但仓库里存在 `.git` | 版本基线无法验证、无法回滚 |
| 5 | 依赖三处声明 | `webapp/pyproject.toml`（6 个可选组）+ `requirements-cpu/gpu/npu/ci.txt` + README 第四节 | 三份会漂移；CI 装的和人装的可能不是一套 |
| 6 | 仓库在同步盘里 | `D:\kunai\BaiduSyncdisk` 下有 `.git` 与 `node_modules` | 同步盘会并发改写 `.git` 对象与 `*.lock`，是仓库损坏的常见原因 |
| 7 | 运行产物混进仓库 | `var/` `output/` `outputs/` `tmp_edge_profile2/` `tmp_fig/` `tmp_hz/` `_data/` `_backup/` | 无法区分「源码」与「跑出来的东西」 |
| 8 | 根目录散落临时脚本 | `dbg_ticks_tmp.js` `tmp_manifest.json` `gap_console.py` `worker_agent.py` | 不知道哪个还在用 |
| 9 | 文档规模失控 | 6000+ 个 `.md`；`docs/DOC_MAP.md` 是唯一入口 | 索引维护成本 > 收益，新文档容易进错类目 |
| 10 | 智能体契约硬编码 | `webapp/app/agent_collab.py` 的 `ROLES` 是三段字面量 | 改角色要改代码、发版；无法按部署覆盖 |
| 11 | 路径搬迁补丁常驻 | `legacy_to_current()` 重写 `E:/kunai/...` | 已迁两次（E: → D:\kunai_npu → D:\kunai\BaiduSyncdisk），补丁会越积越多 |
| 12 | 质量门禁不统一 | 测试分散在 `webapp/tests`、`kunai_std/tests`、各包 `tests`；跑 pytest 需先装 17 个包 | 没人能一条命令回答"现在是不是好的" |

> 待核实（不在本轮结论里）：`release/` 四端构建是否可重复。
>
> 已核实：`.github/workflows/` 只有 `release.yml`（tag 触发的四端构建），**没有**跑单测与静态检查的 CI。

### 2.1 第二轮实测补充（2026-12-12 晚）

| # | 现象 | 证据 | 对规划的影响 |
|---|---|---|---|
| 13 | 两个坏 venv 已不在 | `webapp\.venv`、`.venv_pnp`、`.venv` 均不存在 | P0-2 只剩「重建一个」 |
| 14 | 本机可用解释器只有 WorkBuddy 自带的 3.13 | `~\.workbuddy\binaries\python\versions\3.13.12\python.exe`，venv + ensurepip 可用 | W1 用它建 venv；新机器仍要装官方 Python |
| 15 | 引导脚本已存在 | `env/setup_env.ps1`（找解释器 → 建 venv → 装依赖 → 自检 → 写 `webapp/var/env_ready.json`） | **不新写** `bootstrap.ps1`，改造现有脚本 |
| 16 | 清华镜像超时，官方源可达 | `pypi.tuna.tsinghua.edu.cn` 10 秒超时；`pypi.org` 200 | 镜像必须可配置，且先探测再用，不能每步都等超时 |
| 17 | venv 默认建在同步盘里 | `setup_env.ps1` 写死 `webapp\.venv` | 约 1 GB、数万个文件会被百度同步；venv 要能放到 `D:\kunai\_nosync` |
| 18 | 大文件已开始移出同步盘 | `_nosync\move_log.tsv` 140 条、`_local\move_log.tsv` 2 条（`data\imaging`、`pretrain`） | P1-1 部分完成；`.pytest_cache` 移动失败（拒绝访问） |
| 19 | `kunai doctor` 在新机器上必失败 | `kunai.bat` 调 PATH 上的 `python`，这里是 WindowsApps 占位符 | doctor 要用 venv 解释器 |
| 20 | doctor 与 pyproject 对 Python 版本说法不一 | `doctor.py` 要求恰好 3.13；`pyproject` 写 `>=3.10`；本规划写 `>=3.11` | 统一为：3.13 推荐（OK），3.11/3.12 可用（WARN），<3.11 FAIL |
| 21 | 启动器探活用的不是健康检查 | `update_and_launch.ps1` 探 `/api/caps/env`；`/api/health` 才在 `security.PUBLIC` 白名单里 | strict 档位下启动器会误判「没起来」 |
| 22 | `scripts/check.sh` 已被占用 | 它是 NPU 医生体检，不是质量门禁 | 门禁脚本改名 `scripts/gate.ps1`，避免同名异义 |
| 23 | 路径检查已覆盖三处 | `tools/check_paths.py` 的 `SCAN` 已含 `webapp/app`、`packages`、`kunai_std` | W2 该项改为「跑通并清零」 |
| 24 | `requirements-cpu.txt` 不含 web 依赖 | 无 fastapi/uvicorn；doctor 的 `CORE_DEPS` 按它精确比对 | 锁文件与 webapp 依赖是两套，P0-3 要合成一套 |
| 25 | 官方 PyPI 实际下载只有约 40 kB/s | 装 `stat,ml,imaging` 时 rapidfuzz 1.7 MB 用了 45 秒 | 大包（xgboost、SimpleITK、opencv）要装数小时 |
| 26 | 国内镜像实测速度 | 腾讯 34 MB/s、华为 28 MB/s；阿里云、中科大 403；清华超时 | 默认源改为腾讯，探测不通再回退官方源 |
| 27 | 解释器扫描漏掉 WorkBuddy 的 3.13 | `versions\3.13.12` 是联接点，PowerShell 5.1 的 `-Recurse` 不进入联接点 | `setup_env.ps1` 改为直接检查每个子目录下的 `python.exe` |

---

## 三、什么叫「标准化」（七条判据，每条都有验收命令）

| # | 判据 | 验收（能跑通才算达标） |
|---|---|---|
| 1 | **单一事实源** | 版本号只在 `pyproject.toml` 出现一次；`requirements.md`/README 里出现的版本由脚本校验一致 |
| 2 | **环境可复现** | 空机器上 `env\setup_env.ps1`（或 `deploy/install.sh`）一条命令装完；`kunai doctor`（走 venv 解释器）0 FAIL |
| 3 | **依赖方向可检查** | `python tools/check_paths.py` 报 0 违规；`packages/` 不反向依赖 `webapp/` |
| 4 | **变更受门禁** | `scripts\gate.ps1` 一条命令跑完 lint + type + test + 文档链接 + 路径检查，全绿才允许合并 |
| 5 | **文档即契约** | `requirements.md`、`agents/*/agent.md` 被代码**读取**（不只是被人读） |
| 6 | **可发布可回滚** | 版本号 → 构建产物（含 SHA256）→ 部署 → 回滚，四步都有脚本且演练过 |
| 7 | **可观测** | `/api/health` + 结构化日志 + 审计流水 + 算力成本口径，四项都能查到 |

**判定标准**：七条全部可执行地验证 = 标准化完成。任何一条只能靠"我知道它是这样"= 未完成。

---

## 四、差距清单与优先级

### P0（不做则上云必出事）

| 项 | 现状 | 目标 | 验收 |
|---|---|---|---|
| P0-1 解释器基线 | 无 | 推荐 3.13（下限 3.11），`env/setup_env.ps1` / `deploy/install.sh` 双端一键 | 空机器装完能起服务 |
| P0-2 venv 治理 | 坏 venv 已删，现无可用 venv | 只保留一个 venv（位置可配，默认 `webapp/.venv`），`.gitignore` 覆盖 | 只有一个 venv，就绪标记指向它 |
| P0-3 依赖收敛 | 三处声明 | `pyproject` 为约束源，`requirements-*.txt` 由它生成，`requirements.md` 为契约 | `pip-compile` 重跑无 diff |
| P0-4 配置基线 | `.env.example` 与 `deploy/.env.prod.template` 两套 | 两套保留（场景不同），但键清单由 `requirements.md` 第三节统一列出并校验 | 缺键启动时报错并指名 |
| P0-5 同步盘 | 仓库在 Baidu 同步目录 | 仓库移出同步盘；或用 `git clone` 到工作盘，同步盘只放归档 | `git fsck` 无错 |
| P0-6 密钥 | 模板里明文占位 | `.env*` 全部进 `.gitignore`；启动时检查弱密钥并拒绝 | `grep` 不到任何真实 key |

### P1（决定长期维护成本）

| 项 | 目标 |
|---|---|
| P1-1 仓库卫生 | `var/ output/ outputs/ tmp_*/ node_modules/ _data/ _backup/` 移出或用 `.gitignore` + 明确说明；临时脚本进 `tools/` 或删 |
| P1-2 质量门禁 | `scripts/gate.ps1` 一条命令：ruff + mypy(可选) + pytest + 链接检查 + 路径检查 |
| P1-3 测试分层 | 单测（无外部依赖）/ 集成（需装包）/ 端到端（起服务）三层，各自可单独跑 |
| P1-4 文档治理 | `docs/DOC_MAP.md` 加**数量上限**与**新增规则**；超过 500 篇即触发归档 |
| P1-5 版本与变更日志 | CHANGELOG 按 Conventional Commits 生成，不再手写 114 KB |
| P1-6 结构化日志 | JSON 行 + request_id + task_id，日志可与审计流水对齐 |

### P2（规模化才需要）

| 项 | 目标 |
|---|---|
| P2-1 容器化 | `Dockerfile` + `compose.yaml`（app + postgres + nginx），一条命令起全套 |
| P2-2 CI/CD | push 触发 check → 构建 → 镜像 → 部署到预发；tag 触发发布 |
| P2-3 可观测 | Prometheus 指标（请求、任务、算力）+ 告警 |
| P2-4 多租户隔离 | 资源配额、算力扣点、审计导出 |

---

## 五、五阶段路线

> 单人估算；并行可压缩到 3 周。每阶段结束都必须**能跑验收命令**，不接受"基本完成"。

### W1 · 环境与版本基线（3–4 人日）

- 锁定 Python 3.13；`pyproject` 的 `requires-python` 改 `>=3.11`
- **改造现有** `env/setup_env.ps1`（不另写 `bootstrap.ps1`）：
  - 镜像可配置（`-IndexUrl` / `KUNAI_PIP_INDEX`），先 5 秒探测，不通直接用官方源
  - venv 位置可配置（`-VenvDir` / `KUNAI_VENV_DIR`），默认仍是 `webapp\.venv`；同步盘内运行时建议放 `D:\kunai\_nosync\venv`
  - 解释器候选加 `-Python` 参数与 WorkBuddy 安装位置
  - 就绪标记 `webapp/var/env_ready.json` 记下 venv 解释器，启动器与 `kunai.bat` 都读它
- `doctor.py` 版本判定放宽为「3.13 OK / 3.11–3.12 WARN / 其余 FAIL」
- `kunai.bat` 与 `update_and_launch.ps1` 从就绪标记找解释器；探活改用 `/api/health`
- `requirements-cpu/gpu/npu.txt` 由 `pyproject` 重新生成（pip-compile / uv pip compile）——**本轮不做**，需先装 uv 或 pip-tools
- **产出**：改造后的引导脚本 + 一个能用的 venv + doctor 结果 + `/api/health` 200
- **验收**：`kunai doctor` 无 FAIL；`Invoke-WebRequest http://127.0.0.1:8000/api/health` 返回 200

### W2 · 仓库卫生与分层（4–6 人日）

- 仓库移出同步盘（或明确"同步盘只做备份，工作副本在本地盘"）
- 运行产物目录移出源码树或明确忽略；`_data/` `_backup/` 归档
- 根目录临时脚本：能删的删，要留的进 `tools/` 并在 README 说明用途
- `tools/check_paths.py` 已覆盖 `webapp/app`、`packages`、`kunai_std`：跑通并把 ERROR 清零
- **产出**：目录树前后对比图 + 路径检查 0 违规

### W3 · 质量门禁（5–8 人日）

- `scripts/gate.ps1`（`check.sh` 已是 NPU 体检，不复用这个名字）：ruff（已有 `.ruff_cache`，说明用过）→ pytest 分层 → 链接检查 → 路径检查
- 新增 `.github/workflows/check.yml`，push / PR 时跑同一套门禁（现有 CI 只有 `release.yml`）
- 测试分三层，各自有 marker；`pytest -m unit` 不依赖 17 个包
- 文档链接检查脚本：扫 `docs/` 相对链接，断链即失败
- **产出**：一条命令 + CI 里同一个命令

### W4 · 智能体契约落地（5–8 人日）

对应 `agents/research/agent.md` 第十一节的五步：

| 步 | 改哪 | 验收 |
|---|---|---|
| 1 | 新增 `webapp/app/agent_spec.py`，解析 `agents/*/agent.md` | `load("research")` 返回 roles/tools/stages |
| 2 | `agent_collab.ROLES` 改为「文件优先，缺失回退」 | 删文件后行为不变 |
| 3 | `agent_runner.build_plan` 用阶段表驱动 | 步骤带 `stage` 与 `exit_criteria` |
| 4 | `GET /api/agent/spec` | 前端能拿到阶段机 |
| 5 | 工作台画阶段进度 + 卡点确认框 | 卡点① 能停能继续 |

- **产出**：`agent.md` 从文档变成运行时配置；改角色不再需要发版

### W5 · 上云与发布（3–5 人日）

- 按 `科研工作台/kunai上云-阿里云ECS购买与部署手册.md` 执行，补齐 `requirements.md` 的云端 profile
- `deploy/` 四件套（`install.sh`、`kunai.service`、`nginx-kunai.conf`、`.env.prod.template`）已具备，重点是**演练回滚**
- 备份脚本 + 恢复演练（备份不复核 = 没备份）
- **产出**：一次完整的上线—回滚演练记录

---

## 六、阿里云落地（标准化的第一次真实检验）

### 6.1 拓扑

```
用户 ── HTTPS ──▶ Nginx（备案后开 80/443）
                    │  反代 127.0.0.1:8000
                    ▼
              uvicorn × 4（systemd: kunai.service）
                    │
        ┌───────────┼────────────┐
        ▼           ▼            ▼
   /data/kunai    PostgreSQL   AutoDL（GPU，按秒计费）
   var/db/backup   （多用户）    单任务上限 6 小时
```

### 6.2 与 `requirements.md` 的对应

| 要求 | 云端取值 | 落在哪 |
|---|---|---|
| 安全档位 | `KUNAI_SECURITY=strict` | `.env.prod` 第一节 |
| 路径 | `KUNAI_HOME=/opt/kunai`、`KUNAI_VAR_DIR=/data/kunai/var` | `.env.prod` 第二节 |
| 执行开关 | `KUNAI_ALLOW_SCRIPT_EXECUTION=true` + 沙箱 | `.env.prod` 第三节 |
| 模型 | 外部 OpenAI 兼容端点（服务器无 Ollama） | `.env.prod` 第五节 |
| 算力 | AutoDL token + `KUNAI_MAX_GPU_HOURS=6` | `.env.prod` 第四节 |
| 智能体 | `KUNAI_AGENT_COLLAB=true` | `.env.prod` 第六节 |

### 6.3 顺序不能反

1. **本机先跑通**（W1 的验收）——本机跑不通就上云，等于把问题搬到收费的地方
2. 买机 → 初始化（非 root 用户、只开 SSH）
3. 上传（排除 `.venv` `node_modules` `var` 与测试数据）
4. 装依赖（按 `requirements.md` 第二节，只装实际用到的组）
5. 手工跑一遍 → systemd → Nginx → 备案后开 443
6. 备份 + **恢复演练** → 才允许对外
7. 成本红线：GPU 忘关是最贵的错误，`KUNAI_MAX_GPU_HOURS` 必须设

### 6.4 配置选型（按用户数）

| 用户数 | ECS | 数据盘 | PostgreSQL | 说明 |
|---|---|---|---|---|
| ≤5（课题组） | 4C8G | 100 GB ESSD | 可不装，SQLite 够 | 一人一任务，并发低 |
| 5–30（科室） | 8C16G | 200 GB ESSD | 建议装 | 4 worker + 独立库 |
| 30+ | 8C32G / 多台 | 500 GB+ | 必须 | 需前置负载均衡 |

> 具体规格与价格以手册第三节为准；这里的档位用于规划，不是报价。

---

## 七、风险与回滚

| 风险 | 触发条件 | 预案 |
|---|---|---|
| 搬仓库再次打断 venv | 换盘/换用户名 | 引导脚本重建，venv 永不进版本库 |
| 同步盘损坏 `.git` | 两端同时写 | 工作副本移出同步盘；`git fsck` 纳入周检 |
| 依赖升级炸环境 | 装 `dl` 拉到 CUDA 版 torch | 服务器固定 CPU 源；锁文件保证可回退 |
| 智能体契约改动影响存量任务 | 加载器上线 | 阶段 2 做「文件缺失回退」，旧任务行为不变 |
| 上云后匿名可读 | 忘设 `KUNAI_SECURITY` | 启动时检测：生产域名 + normal 档位直接拒绝启动 |
| 备份不可用 | 只备不恢复 | 上线前必须完成一次恢复演练 |

**回滚原则**：每个阶段结束打一个 tag；出问题回到上一个 tag + 上一份锁文件，**不做热修**。

---

## 八、本轮已完成 / 待放行

### 已完成

- [x] 功能与架构梳理（README / ARCHITECTURE / 设计方案 / 智能体 API / 实验室目录）
- [x] [`requirements.md`](requirements.md)：环境契约（三份依赖文件的分工、装什么、配什么、怎么验收）
- [x] [`agents/research/agent.md`](agents/research/agent.md)：科研智能体契约（九阶段机 + 三角色 + 证据规则 + 与 ScientistTwo 的对应）
- [x] 本规划

### W1 本轮改动（2026-12-12）

- [x] `env/setup_env.ps1`：新增 `-Python` / `-VenvDir` / `-IndexUrl`（及 `KUNAI_PYTHON` / `KUNAI_VENV_DIR` / `KUNAI_PIP_INDEX`）；镜像先 5 秒探测，不通整轮改用官方源；下限统一 3.11，非 3.13 给 WARN；就绪标记多记 `venv_dir`、`base_python`、`index_url`
- [x] `doctor.py`：版本判定改为「3.13 OK / 3.11–3.12 WARN / 其余 FAIL」
- [x] `env/update_and_launch.ps1`：解释器先读就绪标记再回退 `webapp\.venv`；探活改为 `/api/health`
- [x] `kunai.bat`：解释器按「就绪标记 > `webapp\.venv` > PATH」查找，`doctor` 与 `compute` 都用它
- [x] 两个 `pyproject.toml` 的 `requires-python` 改为 `>=3.11`
- [x] 仓库复制到 `D:\kunai\kunai`（89,865 个文件，6.6 GB；11 个拒绝访问的目录均为 pytest 临时目录）
- [x] `setup_env.ps1`：默认源改为腾讯镜像；解释器扫描支持联接点
- [x] venv 建在 `D:\kunai\_nosync\venv`，从新仓库经腾讯镜像装 `stat,ml,imaging,chemistry`
- [x] `chemistry`（rdkit）改为默认安装组：`webapp/app/api/tools.py` 在导入期就 `import rdkit`，缺它后端起不来
- [x] `agent_catalog._probe_manifest`：`find_spec("google.genai")` 在父包缺失时抛异常，曾让整个 `seed()` 失败；已兜住
- [x] 装 pip-tools，由 `webapp/pyproject.toml` 生成 `requirements-cpu.txt`（89 个锁定版本，含 fastapi/uvicorn）；二次编译无 diff，`pip check` 无冲突
- [x] 验收：`kunai doctor` 0 FAIL / 1 WARN（未装 torch）；`/api/health` 返回 200
- [x] 装 MinGit 2.56.1（npmmirror 镜像，SHA256 与 GitHub 发布一致），装在用户目录并加入用户 PATH
- [x] `.gitignore` 排除模型权重（`*.pth` 等）与 `tools/` 下的二进制，首次提交从 2.7 GB 降到约 720 MB
- [x] 首次提交 `bf65656a`（16,325 个文件，pack 161 MiB）；`54b5a101` 把 `docs/delivery/papers/TCM-ES_iMeta2026_source` 登记为子模块；`git fsck` 无错

### 仓库迁出同步盘（2026-12-12，已决定）

- [x] 用 robocopy 复制到 `D:\kunai\kunai`：89,865 个文件、6.6 GB；排除 `.venv*`、`node_modules`、`__pycache__`、`.pytest_cache`、`desktop.ini`，不跟随 junction
- [x] 抽查 5 个关键文件哈希一致；`.git` 的 18 个文件完整复制
- [x] 复制失败的 33 个目录全是「拒绝访问」的 pytest 临时目录（`_archive\cleanup_20261129\_pytest_tmp\*`、`var\_pt_old_*`），不是源码，不补
- [x] 旧副本 `D:\kunai\BaiduSyncdisk` 已移入回收站（百度网盘先断开同步，云端保留）；删前核对：多出的只有一份日志和账号库的 WAL/SHM，32 张表行数一致
- [x] venv 的 editable 安装已指向 `D:\kunai\kunai\webapp`
- [x] 残留的 `BaiduSyncdisk` 字面量已在 W2 清理（见下）

**新发现**：`.git` 里没有任何对象（`objects/` 为空，无 `index`），即仓库**从未提交过**。第七节「每阶段打 tag、回滚到上一个 tag」目前无从做起；`git fsck` 验收也无意义。W1 需要补：装 git → 首次提交作为基线。

### W2 本轮改动（2026-12-12）

- [x] `tools/check_paths.py`：ERROR 从 8 条清零（WARN 288 条为 `_KP` 兼容写法与 `scripts/` 批处理，按设计保留）
  - `packages/kunairuntime`：两处文档示例改为不含盘符的写法
  - `packages/medstat` 下 6 个文件：`E:/kunai/...` 字面量改为向上查找 `kunai_paths.py` 再取 `data_dir()`（尊重 `KUNAI_DATA_DIR`）；冒烟测试 `load_data` 读到 `data/clinical/clinical.csv` 237 行
- [x] 旧根 `D:/kunai/BaiduSyncdisk` 字面量：`skills/latex-defense-zh/scripts/` 6 个脚本的用法注释改为仓库相对路径；43 个受跟踪的 `.md` 共 84 处改为 `D:/kunai/kunai`；`kunai_paths.py` 注释与 `scripts/deploy/auto-push.sh` 同步更新
  - 不改：`_data/_outputs/runs/*/summary.md`（运行产物、被忽略）；`webapp/app/ticket_files.py`、`webapp/static/assets/pages_work.js` 里的注释是在描述当年踩过的坑，保留原样
- [x] 临时散件移到 `D:\kunai\_nosync\stray\`（未删除）：`webapp/dbg_ticks_tmp.js`、`webapp/tmp_manifest.json`、`webapp/tmp_manifest_final.json`、根目录 `-w`（内容是一条 404 响应）
- [x] 保留 `webapp/gap_console.py`、`webapp/worker_agent.py`、`compute.py`：都有代码或测试在引用
- [x] 运行产物目录（`var`、`output`、`outputs`、`_data`、`_backup`、`_archive`、`figures`、`data`、`webapp/var`）均已被 `.gitignore` 覆盖，受跟踪文件数为 0；`tmp_edge_profile2` `tmp_fig` `tmp_hz` 已不存在

### W3 本轮改动（2026-12-12）

**验收**：`scripts\gate.ps1` 完整模式五道检查全部通过。webapp 测试 1502 通过 / 46 跳过 / 0 失败（起点 1315 通过、81 失败、84 错误）；kunai_std 427 通过 / 27 跳过。提交 `17b559bf`、`0544d7a0`、`f4ef198e`、`9f88acef`。

- [x] 门禁：`scripts\gate.ps1`（ruff 正确性 py311 / 路径不变量 / 文档链接 / kunai_std 单测 / webapp 测试；`-Quick` 跳过 webapp，约 2.5 分钟）；新增 `tools/check_links.py`，修 9 处断链
- [x] 运行时真 bug
  - 6 个路由用了未声明的 `user`（`api/advisor.py`、`api/syndrome.py`、`api/workbench.py`），请求即 NameError
  - 2 处 f-string 在 3.11 上是语法错误（`agent_runner.py`、`kunai_std/stats/trajectory.py`）
  - `kunai_std/stats/r_backend.py` 的 R 包检测把包名当变量求值，所有包都判为缺失，`engine="auto"` 一律悄悄回退 Python
  - 混合模型 Kenward-Roger 分支的检测漏了 `pbkrtest`，缺它时 R 脚本运行期才报错
  - `agent_catalog._probe_manifest` 对 `google.genai` 这类子模块抛异常，导致整个 `seed()` 失败
- [x] 测试夹具
  - `webapp/tests/conftest.py`：只在测试进程放开自助注册与同 IP 频次（线上默认值不变）
  - 新增按模块声明安全档位 `KUNAI_TEST_SECURITY`，按用例 monkeypatch、用完还原；14 个业务逻辑模块声明 `off`，鉴权中间件由 `test_security.py` 覆盖
  - 12 处子进程调用补 `encoding="utf-8"`（Windows 默认 GBK 解码失败）；依赖 bash 的 3 个用例在无 bash 时跳过
  - 删除 `test_wx_login.py`（被测模块已按 `docs/交付/删除微信登录.md` 下线）；`/apply` 已下线，测试改为断言 410
- [x] 数据与清单：`solutions/_mapping.json` 补回 41/42 改名记录；重跑 `scripts/setup_env/build_manifest.py`；webapp 依赖补 `requests`，锁文件重新生成
- [x] `.gitignore` 的 `_*.json` 误伤两个运行时源码文件（`solutions/_mapping.json`、`kunai_std/dl/pnp/zoo/_manifest.json`），加例外后入库
- [x] 后台启动：`webapp/start_server.bat`、`stop_server.bat`、`launch_server.py` 按「就绪标记 > `webapp\.venv` > PATH」找解释器
- [ ] 风格类规则（约 700 条存量）未进门禁，按目录逐步清
- [ ] 工作区里有 3 处非本轮改动（`webapp/app/gap_service.py`、`webapp/static/portal.html`、`.claude/launch.json`），按用户要求保持不动、不提交

### 待放行

- [x] git 提交身份已改为 `2403036333@qq.com`（此前 4 个提交仍是占位邮箱，未改写历史）
- [ ] 第二个嵌套仓库 `_data/_orig_src/.git`：`_data/` 已被忽略，未进提交；是否保留待定
- [ ] R 包 `pbkrtest`、`meta`、`metafor`、`rms` 等本机未装；装上后对应统计走 R 分支

### 下一步（顺序固定）

1. ~~本地跑通~~、~~W1 环境基线~~、~~W2 仓库卫生~~、~~W3 质量门禁~~
2. data 标准化：清单（用途 / 来源 / SHA256 / 引用脚本）→ 按领域分目录并配数据说明 → 去重；脚本改为经清单取文件
3. 引用标准化：统一 `references.bib` + 稳定 citekey + 校验脚本进门禁
4. W4 智能体契约 → W5 上云
