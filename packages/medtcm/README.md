# medtcm — 中医领域包

中药属性库（HERB）、中药统计、关联规则/聚类、思维导图、医案批量整理。
统一从包入口导出，webapp 适配器与 API 一律 `from medtcm import ...`。

## 用法

```python
from medtcm import HerbDatabase, HerbNormalizer, load_herb, query_herb

db = HerbDatabase()
db = load_herb("herbs.csv")              # 导入自己的饮片表
rows = query_herb(db, name="黄芪")        # 按药名查属性
norm = HerbNormalizer().normalize("炙黄芪")  # 别名归一
```

## 能力边界（写论文必须交代）

- 中药属性来自公开药典/教材整理，**剂量与配伍结论必须人工核对**；
- 与证候、疗效相关的推断只作研究线索，不构成用药建议；
- 医案整理产出去标识化文本，原始病历不出院。

## 目录

```
medtcm/
├── data_loader.py      # HERB 数据库读写、查询
├── normalize.py        # 四气五味/归经/别名归一
├── herb_stats.py       # 中药频次统计
├── association.py      # 关联规则（药对）
├── cluster.py          # 聚类（证-药群）
├── syndrome.py / syndrome_rules.py   # 证候判定与规则
├── medical_case.py     # 医案批量整理
├── deidentify.py       # 文本去标识化
├── mindmap.py          # 证-方-药 思维导图
└── knowledge.py / qa.py / custom_lexicon.py   # 知识抽取、问答、自定义词表
```
