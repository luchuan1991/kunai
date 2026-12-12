# E:\kunai 医学AI科研平台 · 上线前全检报告

**日期**：2026-08-17
**场景**：上线前检查（代码审查 + 安全审计 + QA 测试）
**参与成员**：产品官（代码审查）+ 安全官（OWASP+STRIDE）+ 质量门神（QA）

---

## 📌 TL;DR（执行摘要）

- **整体结论**：🔴 **No-Go（有条件）**——修复 6 项高危/阻断项后可放行
- **测试层面**：✅ 157 用例 100% 通过，核心包 15/15 可导入，功能冒烟正常
- **安全层面**：🔴 存在网络可达即任意代码执行（RCE）+ 角色可伪造提权，属硬阻断
- **阻塞项数量**：6 项（🔴）
- **下一步**：按「行动清单」清水印 → 关脚本执行 → 补认证 → 弱密码整改 → 补高危面单测，即可进入有条件放行

---

## 🎯 核心结论卡片

| 项目 | 内容 |
|------|------|
| Go / No-Go | 🔴 No-Go（修复 6 项阻断项后 🟡 条件 Go） |
| 测试通过率 | 100%（157 passed / 5 skipped / 0 failed） |
| 严重度分布 | 🔴 6 / 🟠 8 / 🟡 5 / 🟢 若干 |
| 关键行动项 | 8 条（P0 × 6 + P1 × 2） |
| 建议负责人 | 平台工程负责人 + 安全负责人 |

---

## 1. 各成员核心结论

### 🔍 产品官（代码审查）
- **核心判断**：四层结构（packages 14 包 / solutions / webapp / _archive）方向正确，但新旧代码割裂。新重构层（medtcm/medreport/medradiomics/webapp）已达上线质量，旧层（medstat/medml）仍带 zkey_algo 遗留与硬编码路径。
- **关键发现**：🔴 广告水印残留未清除（正是用户验收项）、🔴 packages 1087 py 几乎零包级测试、🟠 三处重复实现。亮点是 medradiomics 自研科研合规引擎（METRICS/CLEAR/TRIPOD+AI 18 项证据映射 + SHA-256 复核）与 webapp 安全基线扎实。

### 🛡️ 安全官（OWASP+STRIDE 审计）
- **核心判断**：高风险。代码防穿越/白名单意识好，但**身份认证体系缺失且脚本执行默认开启**，构成上线阻断。
- **关键发现**：🔴 脚本执行默认开启 + 端点无认证 = 网络可达即 RCE；🔴 `X-Kunai-Role` 角色可被客户端伪造自封 admin；🔴 postgres 弱默认密码 `kunai/kunai`。`_archive` 27466 文件扫描**未发现真实密钥遗留**（好消息）。

### ✅ 质量门神（QA 测试）
- **核心判断**：Go（条件放行）。157 用例 100% 通过，历史 QA 产物显示 12/12 统计+ML、5/5 TCM、38/38 缺陷回归全 PASS。
- **关键发现**：测试全绿，但环境缺口严重——PG 联调链路（缺 sqlalchemy/click）从未真正跑过；execution.py/runner.py（脚本执行，最危险面）零单测；solutions 39 方案 0 测试；9 个 med 包无包级测试。

---

## 2. 综合审查发现（去重合并，按严重度排序）

| # | 严重度 | 类别 | 位置 | 问题描述 | 建议 | 来源 |
|---|--------|------|------|---------|------|------|
| 1 | 🔴 | 安全 | config.yaml `allow_script_execution:true`、api/scripts.py、radiomics.py、workbench.py | 脚本/影像组学/分析执行**默认开启且无认证**，网络可达即任意代码执行(RCE) | 默认改 false；执行端点置于认证后，研究环境隔离网段显式开启 | 安全官 |
| 2 | 🔴 | 安全 | clinical.py:77-98 | RBAC 角色由请求头 `X-Kunai-Role` 客户端指定，可自封 admin 提权 | 服务端维护密钥→身份→角色映射，禁收客户端角色 | 安全官 |
| 3 | 🔴 | 安全 | docker-compose.pg.yml、.env.example | postgres 弱默认密码 `kunai/kunai` + 明文连接串样例 | 移除弱默认，密码走 KMS/环境变量 | 安全官 |
| 4 | 🔴 | 合规/验收 | medllm/.../disease_case.py、qa.py | 广告水印残留「羊.羊小.棧」「YángYáng小栈原创」——用户明确要求删除 | 全库 grep `羊\|小栈\|原创\|內容保護` 清除 + CI 防回归 | 产品官 |
| 5 | 🔴 | 质量 | packages/（1087 py）、execution.py、runner.py | 核心算法零包级测试；脚本执行链路（最危险面）无单测防线 | 补 medstat/medkg/medtcm pytest + execution/runner 注入/穿越/超时单测 | 产品官+QA |
| 6 | 🔴 | 质量 | QA runbook | managed python 3.13.12 无 pytest/scipy/sklearn，按文档命令跑不了测试 | 统一用 kunai-sol venv，更新 QA 文档 | QA |
| 7 | 🟠 | 架构 | solutions/ vs packages/ vs webapp/scripts/ | 三处重复实现，`utils_legacy.py` 在 ~25 个 sol 目录重复 | 冻结 solutions 为历史目录，能力只进 packages | 产品官 |
| 8 | 🟠 | 安全 | 15 个 API 路由（main.py） | 除临床平面外全部无认证，仅单把共享密钥 | 全 API 加认证中间件，密钥按用户签发 | 安全官 |
| 9 | 🟠 | 配置 | config.yaml、medstat data_loader、webapp/scripts | 硬编码内网 GPU IP `100.77.176.91`、用户 dell、`E:/kunai`、`/zcode` 路径 | 移出仓库，走环境变量/`_paths.py` | 安全官+产品官 |
| 10 | 🟠 | 数据治理 | 平台整体 | 术语标准化(SNOMED CT/LOINC/UMLS)、数据质量五维、分级分类、RBAC/ABAC、审计留痕、FAIR 缺失 | 至少补上传强制脱敏 + 操作审计 + RBAC 权限表 | 产品官 |
| 11 | 🟠 | 质量 | kunai-sol 环境 | 缺 sqlalchemy/click → PG 联调被跳过，真实 PG 链路从未测试 | 补装依赖 + 设 KUNAI_CLINICAL_DB_URL 取消跳过 | QA |
| 12 | 🟠 | 依赖 | matplotlib 3.11.1 vs 锁 3.9.4 | 版本漂移，3.10+ 破坏 seaborn "norm must be bool" | 锁回 3.9.4 或实测兼容性 | QA |
| 13 | 🟠 | 安全 | 上传 api/cases.py、main.py | 上传无大小上限；无 CSP/HSTS/限流 | 加 MAX_UPLOAD_MB + 安全头 + 限流 | 安全官 |
| 14 | 🟡 | 隐私 | medtcm/deidentify.py | 正则脱敏漏无标签姓名、自由文本 PHI，默认保留性别年龄 | NLP+词典增强，补 PHI 漏检测试 | 安全官 |
| 15 | 🟡 | 安全 | medkg/kg_build.py `to_cypher` | Cypher 注入：实体/关系名未转义拼串 | 转义单引号或参数化 | 产品官 |
| 16 | 🟡 | 架构 | medllm/clinical-disease-graphrag-web/ | 内嵌完整 legacy Flask 应用（死代码+水印来源） | 移入 _archive 或删除 | 产品官 |
| 17 | 🟡 | 质量 | solutions/（39 方案 335 py） | 0 个测试，回归风险最高 | 每方案至少 1 条冒烟 | QA |
| 18 | 🟡 | 质量 | medstat/medkg/medml | 新旧风格割裂（旧 typing、可变默认参数、print demo） | 按 medtcm 标准统一 | 产品官 |
| 19 | 🟢 | 安全 | /api/env/check | 裸奔暴露解释器路径/依赖版本 | 加认证或降敏 | 安全官 |

---

## ✅ 阻塞项清单（上线前必清，Go/No-Go 红线）

1. **关脚本执行**：`allow_script_execution` 改 false，删除 .env.example 的 `=1`。
2. **补认证授权**：全 API 加认证中间件，`X-Kunai-Role` 改服务端角色绑定。
3. **清弱密码**：移除 postgres `kunai/kunai` 弱默认。
4. **清水印**：全库清除「羊.羊小.棧」等广告水印，CI 加防回归。
5. **补高危面测试**：execution.py/runner.py 注入/穿越/超时单测 + medstat/medkg/medtcm 核心测试。
6. **修 QA 入口**：统一 kunai-sol venv，更新 runbook。

## 🔁 回滚预案

- **脚本执行项**：`allow_script_execution` 为配置开关，改 false 后若研究环境需执行，按「隔离网段 + 白名单 + 二次确认」显式开启，可即时回滚。
- **认证项**：认证中间件以「旁路模式」灰度上线，先记录后拦截，出现误杀可一键切回旁路。
- **弱密码/水印**：均为确定性整改，git 保留历史，可 diff 回溯。
- **测试项**：纯新增测试，不影响现有 157 全绿基线，回滚即删除新增用例。

---

## ✅ 行动清单（按优先级）

| # | 行动 | 负责方 | 紧急度 | 期望完成 |
|---|------|--------|--------|---------|
| 1 | `allow_script_execution` 改 false + 删 .env 的 `=1` | 安全负责人 | P0 | 当日 |
| 2 | `X-Kunai-Role` 改服务端角色绑定（密钥→身份→角色） | 安全负责人 | P0 | 1-2 天 |
| 3 | 移除 postgres 弱密码，连接串走环境变量 | 安全负责人 | P0 | 当日 |
| 4 | 全库清水印 + CI 防回归检查 | 平台工程 | P0 | 半天 |
| 5 | 为 execution.py/runner.py 补注入/穿越/超时单测 | 平台工程 | P0 | 1 周 |
| 6 | 统一 QA 入口到 kunai-sol venv，更新 runbook | QA | P0 | 当日 |
| 7 | 补 sqlalchemy+click 接入 PG 测试库，跑通 test_postgres | QA | P1 | 1 周 |
| 8 | 补 medstat/medkg/medtcm 核心算法测试 + solutions 冒烟 | 平台工程 | P1 | 1-2 周 |
| 9 | 冻结 solutions 为历史目录，收敛三处重复实现 | 架构负责人 | P1 | 1 周 |
| 10 | 硬编码 IP/路径移入环境变量，去机器依赖 | 平台工程 | P1 | 2-3 天 |

---

## ⚠️ 待完善 / 已知局限

- 本次为**只读审查**，未修改任何源码；修复需另行执行。
- 根目录 pyproject.toml / README.md / requirements 等存在 ACL 读取限制，依赖清单的 CVE 复核建议在 CI 中补 `pip-audit`（当前仅确认依赖已 pin 版本）。
- PG 真实数据库链路因环境缺依赖**从未被端到端验证**，属覆盖盲区，需接入测试库后复测。
- 术语标准化（SNOMED CT/LOINC/UMLS/中医辨证编码）、数据分级分类、FAIR 等**平台级治理能力当前缺失**，建议单列 roadmap，避免「功能覆盖度」假象。

---

## 📚 成员产出索引

- gstack-product-reviewer（产品官）原始产出：代码审查结论（有条件 No-Go，水印/零测试/重复实现/硬编码路径/标准缺失）
- gstack-security-officer（安全官）原始产出：安全审计结论（高风险 No-Go，RCE/角色伪造/弱密码 + STRIDE 建模 + 合规差距）
- gstack-qa-lead（质量门神）原始产出：QA 结论（157 用例 100% 通过，条件 Go，环境缺口 + 覆盖盲区）

---

> 本报告由软件工坊 AI 协作生成，关键决策请由工程负责人复核。
