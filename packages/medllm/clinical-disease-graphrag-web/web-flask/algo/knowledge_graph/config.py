"""
临床病种知识图谱配置（通用模板）

从「植物病害」泛化而来的临床病种 GraphRAG 模板。节点/关系类型设计为病种无关的
通用临床概念，默认以膜性肾病（MN）为示例病种；适配其他病种只需在本文件增改
类型、并替换种子数据与提示词示例。
"""
import os

# Neo4j数据库配置
NEO4J_URI = os.getenv('NEO4J_URI', 'bolt://localhost:7687')
NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = os.getenv('NEO4J_PASSWORD', '')
NEO4J_BROWSER_URL = os.getenv('NEO4J_BROWSER_URL', 'http://localhost:7474/browser/')

# 节点类型定义（通用临床概念，病种无关）
NODE_TYPES = [
    'Disease',         # 疾病（如膜性肾病）
    'Symptom',         # 症状（如蛋白尿、水肿）
    'Examination',     # 检查（如肾活检、尿蛋白定量）
    'Biomarker',       # 生物标志物（如抗 PLA2R 抗体）
    'Drug',            # 药物（如利妥昔单抗）
    'Treatment',       # 治疗方案（如免疫抑制治疗）
    'Etiology',        # 病因（如抗 PLA2R 抗体介导）
    'Prognosis',       # 预后（如自发缓解、肾功能进展）
    'Complication',    # 并发症（如血栓栓塞）
    'Document',        # 文档
]

# 关系类型定义
RELATIONSHIP_TYPES = [
    'SHOWS_SYMPTOM',    # 疾病表现症状
    'CAUSED_BY',        # 疾病由病因引起
    'DIAGNOSED_BY',     # 疾病通过检查诊断
    'TREATED_BY',       # 疾病采用治疗方案
    'USES_DRUG',        # 治疗使用药物
    'HAS_BIOMARKER',    # 疾病具有标志物
    'HAS_PROGNOSIS',    # 疾病预后为
    'HAS_COMPLICATION', # 疾病并发症为
    'INDICATED_BY',     # 由...提示
    'RELATED_TO',       # 通用相关关系
    'DOCUMENTED_IN',    # 实体记录于文档
]

# 关系类型中文名称映射
RELATIONSHIP_NAMES = {
    'SHOWS_SYMPTOM': '表现症状',
    'CAUSED_BY': '由...引起',
    'DIAGNOSED_BY': '通过...诊断',
    'TREATED_BY': '采用...治疗',
    'USES_DRUG': '使用药物',
    'HAS_BIOMARKER': '具有标志物',
    'HAS_PROGNOSIS': '预后为',
    'HAS_COMPLICATION': '并发症为',
    'INDICATED_BY': '由...提示',
    'RELATED_TO': '相关',
    'DOCUMENTED_IN': '记录于',
}

# 节点类型中文名称映射
NODE_NAMES = {
    'Disease': '疾病',
    'Symptom': '症状',
    'Examination': '检查',
    'Biomarker': '生物标志物',
    'Drug': '药物',
    'Treatment': '治疗方案',
    'Etiology': '病因',
    'Prognosis': '预后',
    'Complication': '并发症',
    'Document': '文档',
}

# 节点类型颜色配置（用于图表可视化）
NODE_COLORS = {
    'Disease': '#ee6666',       # 红色 - 疾病
    'Symptom': '#fac858',       # 黄色 - 症状
    'Examination': '#5470c6',   # 蓝色 - 检查
    'Biomarker': '#73c0de',     # 青色 - 生物标志物
    'Drug': '#91cc75',          # 绿色 - 药物
    'Treatment': '#fc8452',     # 橙色 - 治疗方案
    'Etiology': '#ea7ccc',      # 粉色 - 病因
    'Prognosis': '#3ba272',     # 深绿 - 预后
    'Complication': '#9a60b4',  # 紫色 - 并发症
    'Document': '#ca8622',      # 棕色 - 文档
}

# 节点类型属性定义（用于LLM提取指导）
# 所有节点统一使用 name（必须）和 description（可选）两个属性
NODE_PROPERTIES = {
    'Disease': ['name', 'description'],
    'Symptom': ['name', 'description'],
    'Examination': ['name', 'description'],
    'Biomarker': ['name', 'description'],
    'Drug': ['name', 'description'],
    'Treatment': ['name', 'description'],
    'Etiology': ['name', 'description'],
    'Prognosis': ['name', 'description'],
    'Complication': ['name', 'description'],
    'Document': ['name', 'description'],
}
