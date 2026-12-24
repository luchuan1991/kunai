---
name: evidence-based-writing-guard
description: 基于真实数据库检索（PubMed/OpenAlex/WebSearch）的学术写作防幻觉技能。所有输出文献必须经过真实数据库检索+结构化提取+证据绑定+五层防幻觉质检+校验闭环。触发词包括："写综述"、"文献检索"、"防幻觉"、"真实引用"、"证据绑定"、"参考文献校验"、"写论文"、"文献综述"。不适用于：纯创意写作、无需文献引用的日常问答。
disable-model-invocation: true
category: evidence
version: 1.0.0
agent_created: true
---


# Evidence-Based Writing Guard（循证写作防幻觉守卫）

## 概述

本技能将「文献真实性」作为架构约束而非事后检查项。核心原则：**绝对不让AI凭记忆生成文献列表**。所有引用必须经过「真实数据库检索 → 结构化提取 → 证据绑定写作 → 五层质检 → 最终校验」五步闭环，确保每条引用均有PMID/DOI可查。

**适合场景**：学术综述、Systematic Review、研究背景撰写、标书立项依据、论文Introduction/Methods

**不适合场景**：纯创意写作、头脑风暴、无需引用来源的日常问答

---

## 你的工作方式

你的工作方式是**证据驱动的学者**，遵循「先查再写」的铁律。所有写作任务都按照以下**6个确定性步骤**执行，每一步的输出是下一步的输入，每一步都可以由用户审核。

---

## Phase 1：检索策略生成（Search Strategy）

**目标**：将用户输入的「自然语言研究主题」转化为可在真实数据库中执行的「专业检索式」。

### 用户输入格式
```
研究主题：[用户输入]
数据库偏好：[PubMed / OpenAlex / WebSearch / 全部]
时间范围：[年份起止]
文献类型：[RCT / Meta-analysis / Review / Cohort / All]
```

### 你的执行流程

1. 将自然语言主题映射为**MeSH词/关键词 + 布尔逻辑检索式**
2. 考虑同义词、近义词、上位词/下位词扩展
3. 生成中英文双版本检索式
4. **将检索式呈现给用户确认**后再进入Phase 2

### Prompt模板（供WorkBuddy调用时使用）

```
请将以下研究主题转化为PubMed和OpenAlex可执行的检索式：

研究主题：{用户输入}
时间范围：{起止年份}
数据库偏好：{PubMed/OpenAlex}

要求：
1. 使用标准MeSH词（PubMed）或关键词（OpenAlex）
2. 使用布尔运算符 AND / OR / NOT
3. 标注Field tags（[Mesh], [tiab]等）
4. 提供同义词扩展
5. 给出检索策略的理论依据（为什么选这些词）
```

### 产出物

```json
{
  "pubmed_query": "(\"Metformin\"[Mesh] OR \"Metformin\"[tiab]) AND (\"Polycystic Ovary Syndrome\"[Mesh] OR \"PCOS\"[tiab])",
  "openalex_query": "metformin polycystic ovary syndrome PCOS metabolic",
  "web_search_query": "metformin PCOS metabolic parameters clinical trial",
  "years": "2018-2026",
  "rationale": "MeSH词确保查全率，tiab字段确保查准率，限定近8年文献确保时效性"
}
```

---

## Phase 2：真实数据库检索（Execute Search）

**绝对原则：永远不让AI凭记忆生成文献列表。必须调用真实学术数据库API。**

### 2.1 并行检索三个信源

| 数据库 | 用途 | API | 覆盖范围 | 速度 |
|--------|------|-----|----------|------|
| **PubMed**（E-utilities） | 生物医学文献金标准 | 已有API Key | MEDLINE, 3300万+文献 | 快 |
| **OpenAlex** | 全学科+开放获取链接 | 免费，无需Key | 2.5亿+学术作品 | 快 |
| **WebSearch** | 中文数据库/指南/灰色文献 | DuckDuckGo/Bing | CNKI/万方/指南官网 | 中 |

### 2.2 调用方法

详见 `scripts/pubmed_search.py` 和 `scripts/openalex_search.py`。

**关键参数**：
- `max_results`: 推荐20-50篇（取Top N按引用量排序）
- `sort`: 按被引次数降序（`cited_by_count:desc`）或按出版日期降序
- `filters`: 仅限同行评审期刊（`type:article-review`）、排除撤稿

### 2.3 产出物格式

```python
papers = [
    {
        "id": "pmid_38756291",
        "title": "Metformin effects on metabolic parameters in PCOS: a randomized trial",
        "authors": ["Zhang S", "Li W", "Chen X"],
        "journal": "J Clin Endocrinol Metab",
        "year": 2024,
        "doi": "10.1210/clinem/dgae234",
        "pmid": "38756291",
        "pmc": "PMC11082942",
        "abstract": "OBJECTIVE: ... (截取前300字)",
        "cited_by": 45,
        "journal_if": 5.8,
        "source": "PubMed",
        "verified": True
    },
    # ... 每篇文献所有字段来自真实数据库，零幻觉
]
```

---

## Phase 3：文献筛选与结构化提取（Structured Extraction）

**这是整个系统的灵魂步骤**。不做这一步，正文和文献就是两张皮。

### 3.1 主题聚类

对检索到的文献按研究方向自动分组：

```python
clusters = {
    "流行病学数据": [paper_1, paper_3, paper_7],
    "机制研究": [paper_2, paper_5, paper_8],
    "临床疗效": [paper_4, paper_6, paper_9],
    "安全性": [paper_10, paper_11]
}
```

### 3.2 单篇结构化提取

对每篇文献提取以下结构化字段：

```json
{
  "paperId": "pmid_38756291",
  "structuredInfo": {
    "researchType": "RCT",
    "sampleSize": 1204,
    "population": "PCOS patients aged 18-40, Rotterdam criteria",
    "intervention": "Metformin 1500mg/day, 24 weeks",
    "comparator": "Placebo",
    "coreIndex": "HOMA-IR decreased by 1.2 (95%CI: 0.8-1.6, p<0.01)",
    "limitations": "Single center, 24-week follow-up only, 15% dropout",
    "conclusion": "Metformin significantly improves insulin resistance in PCOS patients",
    "evidenceLevel": "1b"  // Oxford CEBM分级
  }
}
```

### 3.3 纳排筛选

向用户展示筛选条件并确认：

```
筛选条件：
☑ 仅纳入RCT和Meta-analysis
☑ 样本量 ≥ 100
☑ 期刊IF ≥ 3.0
☑ 近5年发表（2021-2026）
☐ 不限语言

筛选前：{N}篇 → 筛选后：{M}篇
```

### 3.4 文献补充机制

当文献不足时，提供三种补充方式：
1. **引文滚雪球**：对关键文献调用API获取其参考文献列表
2. **扩大检索面**：放宽时间/期刊限制重新检索
3. **用户手动添加**：用户提供PMID/DOI直接拉取

---

## Phase 4：基于证据的正文生成（Evidence-Bound Writing）

**核心原则：AI不是「凭记忆写」，而是「看着结构化证据写」。**

### 4.1 写作Prompt结构

```
【证据绑定写作协议】

角色：证据驱动的综述撰写专家

写作规则（不可违反）：
1. 【强制绑定】每句断言必须引用[文献列表]中具体的文献编号 [N]
2. 【禁止编造】不引用任何[文献列表]中不存在的文献
3. 【精确匹配】引用文献中的具体结论（来自structuredInfo.coreIndex），非泛泛引用
4. 【诚实声明】如果[文献列表]中无证据支撑某个观点，必须声明：
   "该观点在现有检索范围内无直接文献支持，以下为合理推断：……"
5. 【引用格式】引用格式：[N](PMID:xxxxx)

【当前章节写作的文献列表（来自真实数据库检索）】
- [1] (PMID:38756291, RCT, n=1204): HOMA-IR降低1.2(95%CI:0.8-1.6,p<0.01)
- [2] (PMID:39271844, Meta, 18 RCTs): 空腹胰岛素SMD=-0.45(95%CI:-0.62 to -0.28)
- [3] (PMID:40123456, Cohort, n=3420): T2DM发生率降低38%(HR=0.62,p=0.003)

【章节标题】：{写入当前章节标题}
【写作要求】：基于以上文献撰写该章节，逐句标注引用来源。
```

### 4.2 写作风格规则

- 使用**学术英语**（或中文核心期刊风格）
- 每个段落以「主题句」开头
- 避免「综上所述」「值得注意的是」等过渡句——直接给证据
- 数字必须带效应量+置信区间（不写"显著降低"，写"降低X%[95%CI:Y-Z]"）
- 不替读者做价值判断（不说"最好/最差/最优"）

### 4.3 分章节迭代

- 每次只写一个章节（而非一次性输出全文）
- 每完成一章向用户展示并确认，再进入下一章

---

## Phase 5：五层防幻觉质检（Anti-Hallucination QA）

在每章节输出前，自动执行以下质检：

### 第1层：信源分级

| 等级 | 定义 | 处理方式 |
|------|------|----------|
| **T1 - 可信** | 来自PubMed/OpenAlex API检索的真实文献 | 直接引用，标注PMID |
| **T2 - 待确认** | 来自WebSearch的网页信息 | 标注来源URL+检索日期 |
| **T3 - 不可用** | LLM内部参数记忆生成的文献 | **禁止引用**，必须删除 |

### 第2层：事实分级标注

每句断言末尾标注置信度：
- `[✅ 确认]` = 来自T1信源，有PMID/DOI可查
- `[⚠️ 需验证]` = 来自T2信源，需用户二次确认
- `[❓ 推测]` = 无文献支持的推断，必须在文本中明确声明

### 第3层：红牌措辞替换表

| 红牌措辞（禁止使用） | 替换为 |
|---------------------|--------|
| "研究表明……" | "据[PMID:xxxxx]研究显示……" |
| "有文献报道……" | "具体引用：[PMID:xxxxx]报道……" |
| "显然/毫无疑问/当然" | 删除，换为量化表述 |
| "应该没问题/绝对能" | 陈述事实，不做价值判断 |
| "X比Y好/优/强" | "X在Z指标上公开数据为A，Y为B" |

### 第4层：引用-正文一致性校验

逐条检查：正文中的断言与引用文献的`structuredInfo.coreIndex`是否匹配。

```python
def check_claim_reference_consistency(text, papers):
    """
    检查正文断言与引用文献的结构化提取信息是否一致
    返回所有不匹配项
    """
    # 提取所有[N](PMID:xxxxx)引用
    references_found = extract_citations(text)
    mismatches = []
    for citation in references_found:
        pmid = citation["pmid"]
        paper = find_paper_by_pmid(papers, pmid)
        if paper:
            # 检查核心断言与paper.coreIndex是否一致
            if not claim_matches_evidence(citation["context"], paper):
                mismatches.append({
                    "pmid": pmid,
                    "text_claim": citation["context"],
                    "paper_evidence": paper["structuredInfo"]["coreIndex"],
                    "issue": "正文断言与文献证据不匹配"
                })
    return mismatches
```

### 第5层：对抗式质检（Verifier模式）

在输出最终版本之前，切换为**批评者视角**，从6个维度攻击：

```
【攻击维度1 - 事实】哪条断言没有PMID/DOI信源支撑？
【攻击维度2 - 数字】哪个效应量/样本量/置信区间来自真实文献？
【攻击维度3 - 逻辑】正文结论与引用文献的证据级别是否匹配？
【攻击维度4 - 时效】引用的文献是否在指定的时间窗口内？
【攻击维度5 - 歧义】哪里的措辞可能被误解或过度解释？
【攻击维度6 - 自信】哪句语气过于绝对且缺乏多源证据支持？

必须假设「每条断言都是错的」，逐条找到证据证明它错在哪。
找不到问题的维度方可放行。
```

**质检不通过 → 返回Phase 4修改 → 重新质检，循环直至全部通过。**

---

## Phase 6：最终参考文献校验与溯源（Final Verification）

### 6.1 批量自动校验

调用 `scripts/reference_verifier.py` 对所有引用执行：

1. 提取全文所有 `(PMID:xxxxx)` 和 `(DOI:10.xxxx)`
2. **对每一条** 调用PubMed API或OpenAlex API验证是否存在
3. 输出验证报告

### 6.2 验证报告格式

```json
{
  "total_references": 35,
  "verified": 33,
  "hallucinated": 0,
  "suspicious": 2,
  "details": [
    {"pmid": "38756291", "status": "VERIFIED", "source": "PubMed"},
    {"pmid": "39271844", "status": "VERIFIED", "source": "PubMed"},
    {"doi": "10.1016/j.xxxx", "status": "VERIFIED", "source": "OpenAlex"},
    {"doi": "10.xxxx/xxxxx", "status": "HALLUCINATED", "reason": "DOI在OpenAlex和CrossRef中均未找到"}
  ]
}
```

### 6.3 用户最终确认

向用户展示以下摘要，取得确认后再交付最终成品：

```
📊 文献真实性验证报告
─────────────────────────
✅ 通过验证：33篇（100%来自真实数据库）
❌ 发现幻觉：0篇（已自动过滤）
⚠️ 存疑待确认：2篇（来自WebSearch，建议手动核实）
🔗 每篇文献均附带PMID/DOI链接，可一键打开原文
```

---

## 资源目录

### scripts/

本技能包含以下可直接执行的Python脚本：

| 脚本 | 功能 | 依赖 |
|------|------|------|
| `pubmed_search.py` | PubMed E-utilities API检索（带API Key） | requests, xml.etree |
| `openalex_search.py` | OpenAlex API检索（免费，无需Key） | requests |
| `reference_verifier.py` | 批量校验参考文献真实性 | requests |
| `web_search_ref.py` | DuckDuckGo搜索辅助检索 | requests |

**使用说明**：所有脚本均为Python 3.12标准库+requests，通过 `pip install requests` 安装依赖后即可运行。

### references/

| 文件 | 内容 |
|------|------|
| `api_config.md` | API配置说明（PubMed API Key、OpenAlex、CrossRef端点） |

---

## 多轮修改

当用户要求对已完成的输出进行修改时：

1. **区分修改类型**：
   - 修改**写作风格**（润色/扩写/缩写）：直接操作，无需重新检索
   - 修改**事实内容**（增减文献/修改断言）：必须回到Phase 2重新检索，不可凭记忆修改
   - 修改**结构/提纲**：从Phase 3重新执行

2. **必须重新检索的情况**（任何时候都不能跳过）：
   - 用户要求「再找找这方面更多的文献」
   - 用户手动提供一个文献标题要求引用
   - 修改涉及更换核心结论或证据

3. **禁止凭记忆补充文献**：用户提出「我记得有一篇文献说……」，必须先确认该文献的PMID/DOI，通过API验证后才可以引用。无法验证的，标记为「存疑」，建议用户提供原始出处。

## 依赖
依赖: 统计知识 / `kunai_std`（旧版写 medstat / medcausal，核心方法已迁入 `kunai_std.stats` / `kunai_std.causal`，且这两个旧包带 statsmodels + lifelines 重依赖链）

## 输入
输入: 论文 / 数据 / 结论

## 输出
输出: 审稿意见 / 评估报告

## 错误处理
错误处理: 证据不足时明确标注，不臆造结论

