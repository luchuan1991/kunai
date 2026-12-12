# 临床病种模板化迁移状态

> D3 子项目：plant-disease GraphRAG → 通用临床病种 GraphRAG 模板 + 膜性肾病（MN）示例。
> 目录已重命名 `plant-disease-graphrag-web` → `clinical-disease-graphrag-web`。

## 已完成 ✅

| 项 | 说明 |
|----|------|
| **KG Schema 泛化** | `algo/knowledge_graph/config.py` + `__init__.py`：节点/关系类型 → 临床通用（Disease/Symptom/Examination/Biomarker/Drug/Treatment/Etiology/Prognosis/Complication/Document + 11 关系） |
| **抽取提示词泛化** | `triplet_extractor.py`：system_prompt 与示例 → 膜性肾病（MN）临床样例 |
| **全局文本替换** | 28 文件：`植物病害→临床病种`、`病害→疾病`、`plant_disease/PlantDisease/plantDisease/plant-disease→disease` |
| **文件重命名** | `plant_disease_service.py→disease_service.py`、`routes/plant_disease.py→disease.py`、`api/plant_disease.ts→disease.ts`、`PlantDiseaseManagement.vue→DiseaseManagement.vue` |
| **DB 表重命名** | `plant_disease` 表 → `disease`（db.py） |
| **种子数据替换** | 20 种植物病害 + 案例 → 膜性肾病 MN（2 病种 + 1 病例，db.py） |
| **注入清理** | `web-vue/.gitattributes` base64「data-blob」异常内容清理 |
| **目录重命名** | `plant-disease-graphrag-web` → `clinical-disease-graphrag-web` |

## 剩余小项（可选）

| 项 | 说明 |
|----|------|
| **字段重命名** | `disease` 表的 `pathogen_type`(病因)、`affected_plants`(人群)、`plant_type`(患者群体)、`prevention_methods`(治疗)、`infection_area`、`economic_loss` 等植物语义字段，现承载临床值（已在 MN 种子数据中按临床语义填入）。如需彻底去植物化，可重命名为临床字段并同步前端表单。 |
| **前端 UI 联调** | 前端已文本替换，但 `dist/` 构建产物与 `web-vue/node_modules` 需 `npm install && npm run build` 重新生成（当前 dist 仍为旧版植物病害构建）。 |
| **LLM 提示词微调** | `algo/llm/text_analysis.py` / `image_understanding.py` 已文本替换，建议按 MN 场景润色图片理解提示词。 |

## 说明

- 本应用为 GraphRAG **参考实现/模板**，非可直接上线的临床系统。
- 通用基础设施（Neo4j 客户端、bge 中文嵌入、文档解析、JWT 认证、图谱可视化）未改动、可直接复用。
- MN 种子数据字段映射：`pathogen_type`=病因、`affected_plants`=受影响人群、`prevention_methods`=治疗方案、`plant_type`=患者群体。
