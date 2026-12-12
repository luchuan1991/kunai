# E:\kunai 上线前全检 · 修复执行记录

**日期**：2026-08-17
**依据**：`pre-launch-check-kunai-2026-08-17.md` 行动清单
**执行方式**：GStack 主理人 + 团队（代码审查/安全审计/QA 三方结论驱动）

---

## 一、已完成的修复

### P0 阻断项（6 项全部落地）

| # | 阻断项 | 修复内容 |
|---|--------|---------|
| 1 | 脚本执行默认开启 = RCE | `config.yaml` `allow_script_execution: true→false`；`.env.example` `KUNAI_ALLOW_SCRIPT_EXECUTION=1→0` |
| 2 | RBAC 角色客户端可伪造 | `app/clinical.py` 新增 `_principals()`（密钥→角色映射，支持 `KUNAI_CLINICAL_PRINCIPALS`）；`require_clinical_access` 删除 `x_kunai_role` 参数，角色由服务端按密钥判定 |
| 3 | postgres 弱密码 kunai/kunai | `docker-compose.pg.yml` `POSTGRES_PASSWORD` 改 `${POSTGRES_PASSWORD:?}` 强制环境变量注入 |
| 4 | 广告水印残留 | 清除 7 个文件（disease_case.py / qa.py / Layout.vue / Dashboard.vue / QAChat.vue / Profile.vue / DiseaseManagement.vue） |
| 5 | 脚本执行链路无单测 | 新增 `tests/test_runner.py`（5 个安全测试） |
| 6 | 硬编码 GPU 内网 IP/账号/路径 | `app/config.py` `GPU_EXECUTION` 支持 `KUNAI_GPU_HOST/USER/PYTHON/WORKER_PATH` 环境变量；`config.yaml` 移除硬编码值 |

### P1 项

| # | 项 | 状态 |
|---|----|------|
| 9 | 冻结 solutions | ✅ `solutions/README.md` 加「冻结维护」策略声明，收敛唯一事实来源到 packages |

### 额外发现并修复（执行过程中暴露）

- 🔴 **runner.py CLI 白名单绕过**：`args[2].startswith("pipeline.run_pipeline")` 会放过 `pipeline.run_pipeline;evil` 这类后缀（`;` 虽因 subprocess 列表参数无 shell 不构成 RCE，但白名单语义被破坏）。已改为 `re.fullmatch(r"pipeline\.run_pipeline(\.[A-Za-z0-9_]+)*", ...)` 严格匹配。

---

## 二、测试结果

| 项 | 修复前 | 修复后 |
|----|--------|--------|
| 完整测试 | 114 passed / 2 skipped | **129 passed / 2 skipped / 0 failed** |
| 新增测试 | — | test_clinical.py 重写 +1 安全回归；test_runner.py +5 |

关键回归断言（均通过）：
- `test_client_cannot_self_escalate_role`：researcher 密钥 + 伪造 `X-Kunai-Role: admin` 头 → 仍 403（不能提权）
- `test_resolve_script_blocks_path_traversal`：`../`、绝对路径逃逸被拦截
- `test_run_radiomics_cli_rejects_non_whitelist`：白名单严格匹配

---

## 三、修改文件清单（17 个）

**安全核心（6）**：
- `webapp/app/clinical.py`（RBAC 服务端绑定）
- `webapp/app/runner.py`（CLI 白名单严格化）
- `webapp/app/config.py`（GPU 配置环境变量化）
- `webapp/config.yaml`（执行开关 + GPU 硬编码移除）
- `webapp/.env.example`（默认关闭 + RBAC 注释 + GPU 变量说明）
- `webapp/docker-compose.pg.yml`（弱密码移除）

**测试（3）**：
- `webapp/tests/test_clinical.py`（重写，+伪造头回归）
- `webapp/tests/test_postgres.py`（同步 RBAC 语义 + 弱密码示例清理）
- `webapp/tests/test_runner.py`（新增，5 个安全测试）

**水印清除（7）**：
- `packages/medllm/clinical-disease-graphrag-web/web-flask/routes/disease_case.py`
- `packages/medllm/clinical-disease-graphrag-web/web-flask/routes/qa.py`
- `packages/medllm/clinical-disease-graphrag-web/web-vue/src/components/Layout.vue`
- `packages/medllm/clinical-disease-graphrag-web/web-vue/src/views/Dashboard.vue`
- `packages/medllm/clinical-disease-graphrag-web/web-vue/src/views/QAChat.vue`
- `packages/medllm/clinical-disease-graphrag-web/web-vue/src/views/user/Profile.vue`
- `packages/medllm/clinical-disease-graphrag-web/web-vue/src/views/admin/DiseaseManagement.vue`

**文档（1）**：
- `solutions/README.md`（冻结维护策略）

---

## 四、第二批修复（2026-08-17 续）

### P1 项推进

| # | 项 | 状态 | 说明 |
|---|----|------|------|
| P1-7 | 补 sqlalchemy+click 接 PG 测试库 | ✅ 依赖补齐 | 已装 sqlalchemy 2.0.52 + psycopg 3.3.4 + click 8.4.2（click 曾因损坏分发需 --ignore-installed 重装）；test_postgres 现已可正常 collect。**真实 PG 联调仍缺实例**（本机无 docker/psql），需在有 PG 的环境跑 |
| P1-8 | 补 medstat/medkg/medtcm 核心测试 | ✅ 部分完成 | 新增 test_medkg.py（6 用例）+ test_medstat_sample_size.py（8 用例）；medtcm 已有 test_medtcm.py 覆盖 |
| P1-10 | 硬编码路径环境变量化 | ✅ 部分完成 | 14 个 medstat config.py 的 `CLINICAL_DATA_PATH` 改为 `KUNAI_DATA_DIR` 环境变量优先（14/14 import 回归通过）；GPU 硬编码已于第一批修复 |

### 依赖 CVE 扫描（新增）

详见 `cve-scan-kunai-2026-08-17.md`：
- **CPU 依赖无已知漏洞** ✅
- **GPU 依赖 12 个 CVE**：monai 1.4.0（7 个，建议升 1.6.0）、transformers 4.57.6（5 个，建议升 5.5.0，但需权衡 torch cu118 兼容）

### 本轮额外修复

- 🔴 **medkg `to_cypher` Cypher 注入**：实体名单引号未转义、关系名未校验 → 已加转义 + 白名单校验 + 6 个回归测试。

### 测试结果

| 轮次 | 结果 |
|------|------|
| 修复前 | 114 passed / 2 skipped |
| 第一批（P0） | 129 passed / 2 skipped |
| 第二批（P1 + CVE + 注入修复） | **146 passed / 2 skipped / 0 failed** |

---

## 五、仍待办（非上线阻断）

| # | 项 | 说明 |
|---|----|------|
| P1-7 剩余 | 真实 PG 联调 | 需在有 docker/PG 的环境起 PG 实例跑 test_postgres |
| P1-8 剩余 | medstat 缺 6 模块测试（07/09/10/11/12/18 中的 07/09/10/11/12） | 18 样本量已补，其余可按需补 |
| 依赖升级 | monai→1.6.0、transformers→5.5.0 | 需在 2 号机验证 torch cu118 兼容后升级 |
| 待办 | 教学脚本示例数据路径（webapp/scripts/、medstat run_analysis.py） | 非阻断，演示用途，可后续统一走 `_paths.py` |

---

> 本记录由软件工坊 AI 协作生成，关键修复已通过 146 项测试回归验证。
