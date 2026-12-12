# 从 kunai 主仓迁入 kunai（迁移账本）

> 源：`D:/kunai/{solutions,packages,scripts,skills,webapp,courses,docs}` + `D:/OnekeyPlatform/onekey_comp`
> 目标：`D:/kunai`
> 工具：`python tools/migrate_from_kunai.py`（规则见脚本内 `RULES`，可复跑）
> 逐目录清单：`_migration/manifests/<目录>.json`

## 0. 结论先说

| 项 | 数值 |
|---|---:|
| 源目录总体积 | 约 **2.4 GB** / 3.0 万文件 |
| 实际迁入 | **约 74 MB** / **4.7 千文件**（占 3%） |
| 加密件迁入 | **0**（98 个 OneKey 加密 py 全部未迁） |
| 排除的数据与权重 | 约 2.3 GB（明细见 §3） |

**为什么只迁 3%**：源目录里 97% 是特征表、图片、模型权重、node_modules、运行时数据。
把这些搬进发行目录，等于把可移植版本变成无法 git 管理的产物堆；下次同步时也无法判断
哪些是代码改动。所以规则是"**只迁源码与配置，产物按需重跑**"。

## 1. 逐目录结果

| 源目录 | 源体积 | 迁入 | 文件数 | 目标位置 | 说明 |
|---|---:|---:|---:|---|---|
| `docs` | 328 K | 273 K | 24 | `docs/` | 平台文档、方法目录、规范 |
| `courses` | 388 K | 224 K | 60 | `courses/` | 课程（统计/ML/DL/多模态/运营） |
| `scripts` | 255 K | 116 K | 28 | `scripts/kunai/` | 维护脚本；与 NPU 脚本分开放，不重名 |
| `skills` | 9.5 M | 7.3 M | 992 | `skills/` | 24 个技能包（原 89，2026-11-23 合并并裁剪） |
| `webapp` | 77 M | 1.0 M | 194 | `webapp/` | **只迁 kunai 自研明文层**（见 §2） |
| `packages` | 595 M | 49.1 M | 2742 | `packages/` | 17 个能力包源码（32 个 pyproject） |
| `solutions` | 1.7 G | 5.6 M | 701 | `solutions/` | 40 条方案源码与配置 |
| `onekey_comp` | 11 M | **0** | 0 | — | 不迁：GPL-2.0 + 功能已由 `kunai_std` 实现 |

## 1.1 solutions 目录合并：40 条 → 18 条（多中心）

迁进来的 40 条方案目录按研究设计合并，规则三条：

1. **功能去重**：同一设计的多份目录只留一份（分组沿用 `kunai_std/solutions/data/solutions.json` 的 `merged_from`）
2. **只留多中心**：组内优先 `multi_center` / `single_multi_center` / `multi_single_center`；同组多个候选取文件最多（功能最全）
3. **多中心兼容单中心**：单中心只是 `center_col` 留空，不需要单独的目录

结果：`solutions/` 下 18 个目录 `sol1`–`sol18`，全部有 `config.yaml`；22 个同类目录移到
`_archive/solutions_superseded/`（未删除）。映射表 `solutions/_mapping.json` 记录
新编号 ↔ 设计 id ↔ 原目录 ↔ 被移走的目录。

| 新编号 | 目录 | 原方案 | 中心数 |
|---|---|---|---|
| sol1 | radiomics-clinical-binary | sol2 | 多中心 |
| sol2 | radiomics-intratumor-peritumor | sol18 | 多中心 |
| sol3 | radiomics-multimodal-fusion | sol10 | 多中心 |
| sol4 | deep2d-binary | sol5 | 多中心 |
| sol5 | pathology-weakly-supervised | sol16 | 多中心 |
| sol6 | deep-radiomics-fusion | sol37 | 多中心 |
| sol7 | habitat-analysis | sol17 | 多中心 |
| sol8 | radiomics-delta | sol13 | 多中心 |
| sol9 | radiomics-survival | sol14 | 多中心 |
| sol10 | pathology-supervised-multiclass | sol19 | 多中心 |
| sol11 | radiomics-multiclass | sol20 | 多中心 |
| sol12 | auto-segmentation | sol22 | 不涉及 |
| sol13 | environmental-exposure-trajectory | sol24 | 不涉及 |
| sol14 | deep-radiomics-survival | sol39 | 多中心 |
| sol15 | zkeynet | sol34 | 多中心（专有） |
| sol16 | tabular-clinical | sol32（+sol40） | 多中心 |
| sol17 | text-clinical | sol33 | 多中心 |
| sol18 | deep-radiomics-multiclass | sol35 | 多中心 |

**两套编号如何共存**：磁盘目录是 `sol1`–`sol18`（新编号），代码里的设计 id 仍是
`rad_survival` 这类英文名。`library.get("solN")` **新编号优先**，`merged_from` 保留原编号可回查；
CLI 解析时会打印"按此编号 = 哪个设计"，避免把新 sol9 与原 sol9（已并入 habitat）搞混。

顺带修正一处历史归组偏差：`sol40`（结构化数据 + 生存/二分类）原先被并进 `zkeynet`，
功能上属于结构化数据线，已移入 `tabular_clinical`。

## 2. 加密件处置：98 个 → 功能替代

`D:/kunai/webapp` 里 199 个 `.py` 中 **98 个是 Pyarmor 8.5.8 加密件**
（文件头 `from pyarmor_runtime_004572 import __pyarmor__`），`static/index.html` 的
`<title>` 是 `OneKey`。这批东西不是 kunai 自研，全部不迁，功能按下表用本库重写：

| 加密件 | 原功能 | kunai 替代实现 |
|---|---|---|
| `app.py` / `run.py`（入口） | 启动 Web 服务、注册路由 | `kunai_std/serving/server.py`（标准库 HTTP，零框架依赖） |
| `SolutionsController.py` | 方案列表/保存/删除 | `serving/api.py` → `GET/POST /api/solutions*` |
| `StepsController.py` | 步骤清单、单步执行、状态、日志 | `/api/solutions/{id}/steps`、`/api/runs/{id}`、`/api/runs/{id}/logs` |
| `SolutionToolController.py` | 方案内工具调用 | `/api/capabilities`（由能力注册表自动生成） |
| `ToolController.py` | 工具列表与运行日志 | 同上 + `/api/runs/{id}/files`、`/content` |
| `ConfigController.py` | 配置读写 | `GET/POST /api/config` → `serving/store.py` |
| `TuneController.py`（11 个端点） | 调参队列：生成/启停/暂停/续跑/记录/重试 | `ml/queue.py` 的 `TuneQueue` + `/api/tune/*`（**已补齐队列**） |
| `web/dao/*.py` | 方案与运行记录持久化 | `serving/store.py`（JSON + 原子写 + 线程锁） |
| `web/service/*.py` | 业务编排 | `solutions/runner.py`（步骤状态机、断点续跑） |
| `pyarmor_runtime_004572/` | 解密运行时 | 不需要 |
| `static/index.html` + `assets/` | OneKey 前端壳（Vite 构建产物） | **未迁**；接口已就绪，前端待写 |

**调参队列已补齐**（`kunai_std/ml/queue.py`）：批量提交、组合间暂停、续跑跳过已完成、
失败项重试、进程重启后 `recover` 续跑、逐组合结果落盘 CSV。原平台 11 个端点对应本库
12 条 `/api/tune/*` 接口与 `kunai-std tune` 命令组。差异只剩一条：原平台支持多任务
并行与优先级，本库 `max_concurrent=1` 串行（避免 OMP 线程超卖）。

## 3. 被排除的内容（约 2.3 GB）

| 目录 | 排除对象 | 体积 | 为什么 |
|---|---|---:|---|
| `solutions` | `img/`、`features/`、`results/`、`split_info/` | 1.4 G | 图 2343 个 svg、特征表 1784 csv、权重 13 个 pth（单个最大 325 M） |
| `solutions` | `*.pkl`(467)、`*.gz`(417)、`*.png`(312) | 250 M | 模型缓存与影像；源码重跑即可再生 |
| `packages` | `node_modules`、`.npm-cache`、`dist`、`build`、`outputs` | 460 M | 依赖与构建产物 |
| `packages` | `*.bin`、`*.safetensors`、`*.pth`、`*.nii.gz`、`*.dcm` | 49 M | 预训练权重与示例影像（bge-small-zh 各 91 M） |
| `webapp` | `var/`（运行时数据）、`static/`（OneKey 前端）、`pyarmor_runtime_*`、QA 临时件 | 71 M | 运行时/加密件/一次性 QA 脚本 |

需要这些数据时：方案产物用 `kunai-std solutions run` 重跑；权重按 `packages/*/README.md`
里的下载或训练步骤获取。

## 4. 迁移后的目录

```
D:/kunai/
├─ kunai_std/        统一入口薄层（15 条能力线 + solutions/serving，含测试与文档）
├─ packages/         17 个深度能力包源码（不含权重）
├─ solutions/        40 条方案源码 + config.yaml（不含产物）
├─ webapp/           kunai 自研明文后端（app/api 16 个路由模块、tests、docs）
├─ skills/           24 个技能包（原 89，合并并裁剪）
├─ courses/          课程材料
├─ docs/             平台文档与方法目录
├─ scripts/          NPU 脚本（check/run/web/sync）+ kunai/ 维护脚本
├─ tools/            migrate_from_kunai.py（迁移）、build_registry.py 等
├─ _migration/       迁移 manifest（每个目录一份 JSON）
└─ (NPU 适配：install_npu.sh / npu_compat.py / verify_npu.py / requirements-npu.txt)
```

## 5. 怎么刷新或续迁

```bash
python tools/migrate_from_kunai.py --list                  # 只统计，看会迁多少
python tools/migrate_from_kunai.py --only docs,courses     # 指定目录
python tools/migrate_from_kunai.py --only packages --dry-run
python tools/migrate_from_kunai.py                         # 全部（按规则）
```

规则改动都在 `tools/migrate_from_kunai.py` 的 `RULES` 里；每条都带 `note` 说明取舍原因。

## 6. 迁移后的验证

| 项 | 方法 | 结果 |
|---|---|---|
| 加密件清零 | `grep -rl "__pyarmor__" --include=*.py .` | 仅 1 处，是迁移/扫描工具的**识别规则**，非加密件 |
| 无解密运行时 | `find . -type d -name "pyarmor_runtime*"` | 0 |
| OneKey 前端未进 | `webapp/static/index.html` 是否存在 | 不存在 |
| packages 完整 | `find packages -name pyproject.toml \| wc -l` | 32 |
| solutions 完整 | `ls -d solutions/sol*/ \| wc -l` | 40（39 个有 config.yaml、36 个有 eval.py） |
| webapp 明文层 | `find webapp -name "*.py" \| wc -l` | 89，全部明文 |
| kunai_std 回归 | `pytest kunai_std/tests -q` | 186 通过 / 21 跳过 |

## 7. 已知边界（不是遗漏）

1. **webapp 前端缺失**：原前端是 OneKey 构建产物且被改名，不可复用。后端接口（17 条 REST）
   已就绪，前端需重写；在此之前用 CLI 与 Python API。
2. **调参队列**：已实现（`ml/queue.py`），串行执行、无优先级抢占，见 §2。
3. **权重与影像未迁**：`mietb` 预训练分割器、`medllm` 的 bge 权重、各方案 `best_model.pth`
   都不在版本库里，按各包 README 获取。
4. **`packages` 未装进环境**：本机未 `pip install -e packages/*`，`kunai_std` 仍可独立运行；
   需要深度能力时再装对应包。
