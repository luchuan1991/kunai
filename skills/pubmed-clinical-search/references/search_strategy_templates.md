# 系统综述检索策略模板库

## 使用说明

以下模板可直接粘贴到 PubMed 高级检索或作为 `--query` 参数（需简化为单行）。
建议同时检索 EMBASE、Cochrane Library 以保证系统综述的检索完整性。

---

## 模板 1：靶向药物疗效（血液肿瘤）

```
(
  [疾病名称 MeSH] OR "[疾病英文名]"[tiab]
)
AND
(
  [药物名称 MeSH] OR "[商品名]"[tiab] OR "[通用名]"[tiab]
)
AND
(
  "overall survival"[tiab] OR "progression-free survival"[tiab]
  OR "response rate"[tiab] OR "complete response"[tiab]
  OR "remission"[MeSH]
)
AND
(
  randomized controlled trial[pt] OR clinical trial[pt]
  OR "phase II"[tiab] OR "phase III"[tiab]
)
```

---

## 模板 2：诊断标志物

```
(
  [疾病名称 MeSH] OR "[疾病英文名]"[tiab]
)
AND
(
  "[标志物名称]"[tiab] OR "[标志物缩写]"[tiab]
)
AND
(
  "sensitivity"[tiab] AND "specificity"[tiab]
  OR "diagnostic accuracy"[tiab]
  OR "area under"[tiab]
  OR "ROC"[tiab]
  OR sensitivity and specificity[MeSH]
)
```

---

## 模板 3：预后因素研究

```
(
  [疾病名称 MeSH] OR "[疾病英文名]"[tiab]
)
AND
(
  "[预后因素]"[tiab] OR "[相关基因/蛋白]"[tiab]
)
AND
(
  "prognosis"[MeSH] OR "survival analysis"[MeSH]
  OR "overall survival"[tiab] OR "hazard ratio"[tiab]
  OR "Kaplan-Meier"[tiab] OR "Cox"[tiab]
)
```

---

## 模板 4：造血干细胞移植

```
(
  Hematopoietic Stem Cell Transplantation[MeSH]
  OR "stem cell transplant"[tiab] OR "bone marrow transplant"[tiab]
  OR "HSCT"[tiab] OR "allo-SCT"[tiab] OR "auto-SCT"[tiab]
)
AND
(
  [疾病名称 MeSH] OR "[疾病英文名]"[tiab]
)
AND
(
  "graft-versus-host"[tiab] OR "relapse"[tiab]
  OR "non-relapse mortality"[tiab] OR "engraftment"[tiab]
  OR Graft vs Host Disease[MeSH]
)
```

---

## 模板 5：CAR-T 细胞治疗

```
(
  "chimeric antigen receptor"[tiab] OR "CAR-T"[tiab]
  OR "CAR T-cell"[tiab] OR Receptors, Chimeric Antigen[MeSH]
)
AND
(
  [疾病名称 MeSH] OR "[疾病英文名]"[tiab]
)
AND
(
  "complete response"[tiab] OR "cytokine release syndrome"[tiab]
  OR "neurotoxicity"[tiab] OR "overall response rate"[tiab]
)
```

---

## 模板 6：姑息治疗 / 生活质量

```
(
  [疾病名称 MeSH] OR "[疾病英文名]"[tiab]
)
AND
(
  "quality of life"[MeSH] OR "quality of life"[tiab] OR "QoL"[tiab]
  OR "palliative"[tiab] OR "supportive care"[tiab]
  OR "patient-reported outcome"[tiab] OR "PRO"[tiab]
)
```

---

## 常用快速过滤（可追加到任意检索式末尾）

```bash
# 近5年英文RCT
AND 2020:2025[pdat] AND English[lang] AND randomized controlled trial[pt]

# 免费全文
AND loattrfree full text[sb]

# 成人研究
AND Adult[mesh] NOT (Child[mesh] OR Infant[mesh])

# 排除动物实验
NOT (animals[mesh] NOT humans[mesh])
```

---

## PROSPERO 注册建议

在开始系统综述前，建议在 PROSPERO 注册检索方案：
- 注册地址：https://www.crd.york.ac.uk/prospero/
- 注册内容：研究问题、PICO、纳入/排除标准、检索数据库、提取方法
