# kunai 临床 AI 平台基线

`kunai` 是医学 AI 的研究、验证和临床集成控制平面；它不是自动诊断系统，也不替代临床医师判断。当前仓库中的课程、方案和脚本属于研究资产，不能直接作为临床软件发布或用于患者诊疗。

## 已实现的临床安全边界

- 临床 API 位于 `/api/v1/clinical`，默认无密钥不可用；密钥必须通过部署密钥管理设置 `KUNAI_CLINICAL_API_KEY`，禁止提交到仓库。
- 临床任务只接受 `case_` 格式的去标识化令牌与去标识化数据引用；不上传、不持久化原始病历、DICOM、姓名、病案号或自由文本。
- 每个模型必须登记版本、SHA-256 摘要、预期用途、证据引用和生命周期。临床决策支持任务只允许使用 `validated` 模型。
- 临床任务具备受限状态机；临床决策支持结果必须经过 `awaiting_clinician_review` 后，才可标记为完成。
- 模型登记、任务创建、读取和状态变更会写入 SHA-256 链式审计日志，可通过 `/audit/verify` 校验。
- 原有教学脚本执行端点已默认禁用；临床部署必须保持 `execution.allow_script_execution: false`。

## RBAC 分级（已实现，试点）

临床 API 通过 `X-Kunai-Role` 请求头实施三级角色（`require_clinical_access` / `require_role`）：

| 角色 | 权限 |
|------|------|
| `researcher`（研究，默认） | 登记研究模型、创建研究任务、认领任务、读取任务 |
| `clinician`（临床） | researcher 全部权限 + 完成任务（临床决策支持的人工复核落点） |
| `admin`（管理员） | 全部权限 + 列出模型清单、调度任务、校验审计链 |

> 角色头仅为部署引导用试点实现；生产环境仍须替换为医院 SSO（OIDC/SAML）与细粒度 RBAC（见下文「上线前必须完成」）。

## 存储后端（SQLite 默认 / PostgreSQL 可选）

- 默认 SQLite（`KUNAI_CLINICAL_DB_PATH`，自包含、零额外依赖）。
- 设置 `KUNAI_CLINICAL_DB_URL`（如 `postgresql://user:pass@host:5432/db`）后自动切换 PostgreSQL（需安装 `psycopg`），SQL 方言差异已在 `ClinicalStore` 内部抽象（占位符、自增主键、列内省、唯一约束异常）。
- **联调**：`webapp/tests/test_postgres.py` 在设置 `KUNAI_CLINICAL_DB_URL` 后自动运行 PG 闭环测试；本地可用 `docker compose -f webapp/docker-compose.pg.yml up -d` 起 PG 实例。
- 生产环境仍应使用医院托管的高可用数据库并启用加密、备份与灾备（见下文）。

## 参考部署拓扑

```mermaid
flowchart LR
    HIS["HIS / EMR"] --> GW["医院 API 网关\nTLS + SSO + RBAC"]
    PACS["PACS / DICOM"] --> DEID["医院内去标识化服务"]
    DEID --> STORE["受控对象存储"]
    GW --> K["kunai 控制平面\n任务、模型、审计"]
    STORE --> W["隔离推理 Worker\n含 GPU"]
    K --> W
    W --> REVIEW["临床医师复核"]
    REVIEW --> HIS
```

## 上线前必须完成（医院/法务共同确认）

1. 进行适用法规、伦理审批、数据出境与医疗器械软件属性评估；本仓库不提供合规认证。
2. 使用医院 SSO（OIDC/SAML）和细粒度 RBAC 替换当前部署引导用 API key；启用 MFA、会话过期、最小权限和离职回收。
3. 将 SQLite 元数据存储迁移至医院托管的高可用数据库；加密静态数据、备份和传输数据，设定密钥轮换与灾备恢复演练。
4. 对 DICOM、FHIR/HL7 与 EMR 集成使用院内网关；在入库前验证去标识化并隔离原始影像。禁止将含患者信息的文件提交到此仓库或发送到公网模型服务。
5. 为每个临床模型建立锁定版本、数据谱系、外部验证、性能分层、漂移监测、人工复核与不良事件/回滚流程。
6. 让 GPU worker 采用独立服务账户、队列和资源配额；不得通过门户执行任意脚本或共享交互式桌面账号。

## 最小验证流程

在部署环境中安全设置 `KUNAI_CLINICAL_API_KEY` 后：

1. `POST /api/v1/clinical/models` 登记经治理批准的模型。
2. 使用去标识化令牌创建任务；任务不会携带患者原文或文件。
3. 院内 worker 通过 `POST /tasks/claim` 拉取任务，在隔离环境执行推理，并将任务变为 `awaiting_clinician_review`。
4. 有权限的临床人员审核后才将任务标为 `completed`。
5. 定期调用 `GET /api/v1/clinical/audit/verify`，并将审计日志导出至医院 SIEM/WORM 留存系统。

## 计算路由

- `cpu_local`（默认）：受控 worker 在运行 kunai 服务的本机执行。
- `gpu_remote`：仅在任务明确指定时，通过固定的 SSH 配置连接 2 号机执行；密码不写入仓库或配置。
- 模型只能登记 `clinical_workloads.<module>:<function>` 形式的代码入口；任务 API 不接受命令行、脚本路径或 Python 表达式。
- 初次部署需把 `webapp/worker_agent.py` 和 `webapp/clinical_workloads/` 同步至 2 号机配置的 `worker_path` 所在目录。之后再为每个经过审核的模型添加独立入口。
