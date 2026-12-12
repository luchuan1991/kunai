# MeSH 术语与临床检索策略参考

## 一、血液肿瘤常用 MeSH 主题词

### 白血病
| 疾病 | MeSH 术语 |
|------|-----------|
| 急性髓系白血病（AML） | Leukemia, Myeloid, Acute[MeSH] |
| 急性淋巴细胞白血病（ALL） | Precursor Cell Lymphoblastic Leukemia-Lymphoma[MeSH] |
| 慢性粒细胞白血病（CML） | Leukemia, Myelogenous, Chronic, BCR-ABL Positive[MeSH] |
| 慢性淋巴细胞白血病（CLL） | Leukemia, Lymphocytic, Chronic, B-Cell[MeSH] |
| 急性早幼粒细胞白血病（APL） | Leukemia, Promyelocytic, Acute[MeSH] |

### 淋巴瘤
| 疾病 | MeSH 术语 |
|------|-----------|
| 弥漫大B细胞淋巴瘤（DLBCL） | Lymphoma, Large B-Cell, Diffuse[MeSH] |
| 霍奇金淋巴瘤 | Hodgkin Disease[MeSH] |
| 滤泡性淋巴瘤 | Lymphoma, Follicular[MeSH] |
| 套细胞淋巴瘤 | Lymphoma, Mantle-Cell[MeSH] |
| NK/T细胞淋巴瘤 | Lymphoma, Extranodal NK-T-Cell[MeSH] |
| 外周T细胞淋巴瘤 | Lymphoma, T-Cell, Peripheral[MeSH] |
| 伯基特淋巴瘤 | Burkitt Lymphoma[MeSH] |

### 浆细胞病
| 疾病 | MeSH 术语 |
|------|-----------|
| 多发性骨髓瘤 | Multiple Myeloma[MeSH] |
| 华氏巨球蛋白血症 | Waldenstrom Macroglobulinemia[MeSH] |
| 原发性淀粉样变 | Amyloidosis[MeSH] |

### 骨髓增生异常综合征（MDS）
| 疾病 | MeSH 术语 |
|------|-----------|
| MDS | Myelodysplastic Syndromes[MeSH] |
| 难治性贫血 | Anemia, Refractory[MeSH] |

### 骨髓增殖性肿瘤（MPN）
| 疾病 | MeSH 术语 |
|------|-----------|
| 真性红细胞增多症 | Polycythemia Vera[MeSH] |
| 原发性血小板增多症 | Thrombocythemia, Essential[MeSH] |
| 原发性骨髓纤维化 | Primary Myelofibrosis[MeSH] |

### 再生障碍性贫血
| 疾病 | MeSH 术语 |
|------|-----------|
| 再障 | Anemia, Aplastic[MeSH] |
| PNH | Hemoglobinuria, Paroxysmal[MeSH] |

---

## 二、治疗相关 MeSH 术语

### 造血干细胞移植
```
Hematopoietic Stem Cell Transplantation[MeSH]
Transplantation, Autologous[MeSH]
Transplantation, Homologous[MeSH]
Graft vs Host Disease[MeSH]
```

### 靶向治疗
```
Antineoplastic Agents[MeSH]
Rituximab[MeSH]
Imatinib Mesylate[MeSH]
Bortezomib[MeSH]
Lenalidomide[MeSH]
Venetoclax[MeSH]
Ibrutinib[MeSH]
```

### CAR-T / 免疫治疗
```
Receptors, Chimeric Antigen[MeSH]
Immunotherapy, Adoptive[MeSH]
Immune Checkpoint Inhibitors[MeSH]
```

---

## 三、临床研究类型 PubMed 过滤器

### 随机对照试验（RCT）
```
randomized controlled trial[pt]
```
或 Cochrane 高灵敏度 RCT 过滤器：
```
(randomized[tiab] OR randomised[tiab] OR placebo[tiab] OR randomly[tiab]
 OR trial[ti] OR groups[tiab])
NOT (animals[mesh] NOT humans[mesh])
```

### 系统综述 / Meta 分析
```
(systematic review[pt] OR meta-analysis[pt])
```
扩展版：
```
(systematic review[ti] OR meta-analysis[ti] OR "systematic literature review"[ti]
 OR "meta analysis"[ti] OR "cochrane"[ti])
```

### 观察性研究
```
(cohort studies[mesh] OR case-control studies[mesh] OR cross-sectional studies[mesh])
```

### 诊断准确性研究
```
(sensitivity and specificity[mesh] OR "diagnostic accuracy"[tiab] OR "area under the curve"[tiab])
```

### 预后研究
```
(prognosis[mesh] OR "survival analysis"[mesh] OR "disease-free survival"[tiab]
 OR "overall survival"[tiab] OR "progression-free survival"[tiab])
```

---

## 四、系统综述高敏感度检索式模板（PICO 框架）

```
# 模板（请替换 POPULATION / INTERVENTION / COMPARISON / OUTCOME）
(
  [POPULATION 相关 MeSH 和自由词]
)
AND
(
  [INTERVENTION 相关 MeSH 和自由词]
)
AND
(
  [COMPARISON 相关 MeSH 和自由词]  # 可选
)
AND
(
  [OUTCOME 相关 MeSH 和自由词]
)
```

### 示例：利妥昔单抗治疗 DLBCL 总生存
```
(Lymphoma, Large B-Cell, Diffuse[MeSH] OR DLBCL[tiab] OR "diffuse large B-cell lymphoma"[tiab])
AND
(Rituximab[MeSH] OR rituximab[tiab] OR "anti-CD20"[tiab])
AND
("overall survival"[tiab] OR "OS"[tiab] OR "mortality"[MeSH] OR survival[MeSH])
```

---

## 五、常用辅助过滤

### 语言
- 英文：`English[lang]`
- 中文：`Chinese[lang]`

### 年龄组
- 成人：`Adult[mesh]`
- 老年：`Aged[mesh]` / `Aged, 80 and over[mesh]`
- 儿童：`Child[mesh]` / `Infant[mesh]`

### 开放获取
- `loattrfree full text[sb]` — 仅显示免费全文

### 发表时间
- 格式：`2020:2025[pdat]`（2020-2025年）
- 近5年：`5[pdat]` 或 `"last 5 years"[dp]`

---

## 六、期刊简称速查（血液领域核心期刊）

| 期刊全名 | JCR 分区 | ISSN |
|---------|---------|------|
| Blood | Q1 | 0006-4971 |
| Journal of Clinical Oncology | Q1 | 0732-183X |
| Leukemia | Q1 | 0887-6924 |
| Haematologica | Q1 | 0390-6078 |
| American Journal of Hematology | Q1 | 0361-8609 |
| British Journal of Haematology | Q1 | 0007-1048 |
| Annals of Hematology | Q2 | 0939-5555 |
| Bone Marrow Transplantation | Q2 | 0268-3369 |
| European Journal of Haematology | Q2 | 0902-4441 |
| The Lancet Haematology | Q1 | 2352-3026 |
| Blood Advances | Q1 | 2473-9529 |
| HemaSphere | Q1 | 2572-9241 |
