"""
临床病种知识图谱模块

基于 Neo4j 图数据库构建的临床病种领域知识图谱，支撑文档三元组抽取、
图谱构建、检索增强问答（GraphRAG）等能力。

支持的节点类型：
- Disease: 疾病
- Symptom: 症状
- Examination: 检查
- Biomarker: 生物标志物
- Drug: 药物
- Treatment: 治疗方案
- Etiology: 病因
- Prognosis: 预后
- Complication: 并发症
- Document: 文档

支持的关系类型：
- SHOWS_SYMPTOM: 疾病表现症状
- CAUSED_BY: 疾病由病因引起
- DIAGNOSED_BY: 疾病通过检查诊断
- TREATED_BY: 疾病采用治疗方案
- USES_DRUG: 治疗使用药物
- HAS_BIOMARKER: 疾病具有标志物
- HAS_PROGNOSIS: 疾病预后为
- HAS_COMPLICATION: 疾病并发症为
- INDICATED_BY: 由...提示
- RELATED_TO: 通用相关关系
- DOCUMENTED_IN: 实体记录于文档
"""
