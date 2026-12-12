# 临床病种知识图谱 RAG 问答系统（通用模板）

> 由「植物病害知识图谱 RAG」泛化而来的**临床病种 GraphRAG 模板**：基于知识图谱 + 大语言模型
> 的病种智能问答与知识管理系统。从上传的临床文献/指南中抽取三元组构建 Neo4j 知识图谱，
> 结合大语言模型实现检索增强问答（GraphRAG），并提供病种信息、病例、文档与知识图谱的可视化管理后台。
>
> **默认示例病种：膜性肾病（MN）** —— 适配其他病种只需改配置与种子数据（见下文「适配新病种」）。

## 功能特性

- **智能问答（GraphRAG）**：结合 Neo4j 知识图谱检索与 LLM 生成
- **知识图谱构建**：从文档自动抽取（疾病、症状、检查、标志物、药物、治疗、病因、预后等）实体与关系
- **图谱可视化**：Web 端交互式展示实体与关系网络
- **文档管理**：支持 PDF / Word / TXT 上传、解析与建图
- **病种信息库**：内置示例病种（膜性肾病）的图文信息
- **病例库**：内置示例病例数据
- **用户与权限**：JWT 认证，普通用户 / 管理员分级

## 技术架构

| 层次 | 技术选型 |
|------|---------|
| 前端 | Vue 3 + TypeScript + Vite + Element Plus + Pinia + ECharts |
| 后端 | Python + Flask + Flask-CORS |
| 数据存储 | SQLite（业务数据）+ Neo4j（知识图谱） |
| 大模型 | 阿里云 DashScope（qwen-turbo / qwen-vl-plus，OpenAI 兼容） |
| 嵌入模型 | BAAI bge-small-zh-v1.5（中文语义嵌入，本地 `weights/`） |
| 文档解析 | pdfplumber + python-docx |

## 知识图谱 Schema（临床通用）

| 节点类型 | 说明 | 节点类型 | 说明 |
|---------|------|---------|------|
| `Disease` | 疾病 | `Etiology` | 病因 |
| `Symptom` | 症状 | `Prognosis` | 预后 |
| `Examination` | 检查 | `Complication` | 并发症 |
| `Biomarker` | 生物标志物 | `Document` | 文档 |
| `Drug` | 药物 | `Treatment` | 治疗方案 |

关系类型：`SHOWS_SYMPTOM` / `CAUSED_BY` / `DIAGNOSED_BY` / `TREATED_BY` / `USES_DRUG` /
`HAS_BIOMARKER` / `HAS_PROGNOSIS` / `HAS_COMPLICATION` / `INDICATED_BY` / `RELATED_TO` / `DOCUMENTED_IN`。

Schema 定义见 `web-flask/algo/knowledge_graph/config.py`。

## 适配新病种（三步）

1. **增改 Schema**：在 `algo/knowledge_graph/config.py` 增改 `NODE_TYPES` / `RELATIONSHIP_TYPES`（如需病种特有类型，如 `Pathology` 病理类型）。
2. **替换提示词示例**：在 `algo/knowledge_graph/triplet_extractor.py` 把示例换成本病种的实体关系样例。
3. **替换种子数据**：在 `services/plant_disease_service.py`（待重命名 `disease_service.py`）把内置病种换成目标病种，并同步前端 `views/admin/PlantDiseaseManagement.vue`（待重命名）。

> 迁移状态与剩余待办见 `MIGRATION_STATUS.md`。

## 环境要求

- Python 3.9+ / Node.js 18+（建议 20+）/ Neo4j 5.x / 阿里云 DashScope API Key

## 快速开始

```bash
# 后端
cd web-flask
pip install -r requirements.txt
cp .env.example .env   # 填入 LLM_API_KEY / NEO4J_PASSWORD / JWT_SECRET
python app.py          # http://localhost:5010

# 前端
cd web-vue
npm install && npm run dev   # http://localhost:3000
```

## 安全说明

- 所有密钥经 `.env` 注入，`*.env` 已 git-ignore，勿提交真实密钥。
- 生产部署前务必：修改默认管理员密码、将 `JWT_SECRET` 替换为随机串、关闭调试输出。
