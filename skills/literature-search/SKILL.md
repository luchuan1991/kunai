---
name: literature-search
description: 文献检索（PubMed 与多源学术检索：检索式/MeSH 构建→纳排筛选→元数据与 PDF 批量获取→BibTeX）。触发词：文献检索、PubMed、MeSH、检索式、系统综述检索、文献下载
agent_created: true
version: 2.0.0
disable-model-invocation: true
category: literature
merged_at: 2026-11-23
merged_from: PubMed, literature-search, pubmed-clinical-search, nature-academic-search, nature-downloader
---
# Literature Search — PubMed 与多源学术文献检索

## 目的

提供从检索策略制定到文献管理的全流程支持，覆盖日常文献调研、系统综述/Meta 分析、论文深度阅读与引用导出。

## 触发场景

- "帮我在 PubMed 搜索关于 XXX 的文献"
- "用 MeSH 术语检索 XXX，过滤近5年RCT"
- "给我下载这篇文章的 PDF"
- "生成 BibTeX 引用"
- "做一个系统综述检索策略"
- "分析这篇文献的 PICO 框架"
- "批量导出文献元数据"

## 核心工具脚本

主脚本：`scripts/pubmed_search.py`

```bash
# 基础搜索（返回前20条）
python scripts/pubmed_search.py search --query "acute myeloid leukemia treatment" --max 20

# MeSH 术语搜索 + 高级过滤
python scripts/pubmed_search.py search \
  --query "Leukemia, Myeloid, Acute[MeSH] AND Antineoplastic Agents[MeSH]" \
  --filter "RCT" --years 5 --lang en --max 50

# 获取单篇文章详细元数据
python scripts/pubmed_search.py fetch --pmid 38901234

# 批量获取元数据（逗号分隔 PMID 列表）
python scripts/pubmed_search.py fetch --pmid 38901234,38765432,38654321

# 下载开放获取 PDF（需 PMID）
python scripts/pubmed_search.py pdf --pmid 38901234 --output ./papers/

# 生成 BibTeX 引用
python scripts/pubmed_search.py bibtex --pmid 38901234,38765432

# 系统综述工作流（生成 PRISMA 检索记录）
python scripts/pubmed_search.py systematic \
  --query "rituximab AND diffuse large B-cell lymphoma" \
  --output ./systematic_review/

# PICO 论文深度分析
python scripts/pubmed_search.py analyze --pmid 38901234
```

## 工作流程

### 场景 A：日常文献检索

1. 读取用户主题，调用 `search` 命令执行检索
2. 展示结果摘要（标题、作者、期刊、年份、PMID、摘要前200字）
3. 询问是否需要：继续过滤 / 导出 BibTeX / 下载 PDF / 深度分析

### 场景 B：系统综述 / Meta 分析检索

1. 与用户确认 PICO 要素（Population / Intervention / Comparison / Outcome）
2. 参考 `references/mesh_clinical_queries.md` 构建结构化检索式
3. 调用 `systematic` 命令执行多策略检索，生成 PRISMA 记录表
4. 输出：`search_results.csv`（全量去重结果）+ `prisma_log.md`（检索流程记录）

### 场景 C：引用管理

1. 接收 PMID 列表（或让用户粘贴文章标题/DOI）
2. 调用 `bibtex` 命令生成标准 BibTeX 条目
3. 输出 `.bib` 文件，可直接导入 Zotero/Mendeley/LaTeX

### 场景 D：论文深度分析

1. 获取文章元数据（摘要、方法、结论）
2. 按 PICO 框架拆解：P（研究人群）、I（干预）、C（对照）、O（结局）
3. 方法学质量评估：随机化/盲法/样本量/随访完整性/统计方法
4. 输出分析报告 Markdown

## 高级过滤参数说明

| 参数 | 可选值 | 示例 |
|------|--------|------|
| `--filter` | RCT / Systematic Review / Meta-Analysis / Case Report / Review / Clinical Trial | `--filter RCT` |
| `--years` | 整数（近N年） | `--years 5` |
| `--lang` | en / zh / fr / de / ja 等 | `--lang en` |
| `--journal` | 期刊全名或 ISSN | `--journal "Blood"` |
| `--age-group` | Child / Adult / Aged / Infant | `--age-group Adult` |

## MeSH 术语快查

参考 `references/mesh_clinical_queries.md` 获取：
- 血液肿瘤常用 MeSH 术语表
- 临床研究类型过滤标签
- Cochrane/PubMed 系统综述高敏感度检索式模板

## 开放获取 PDF 获取策略

脚本按以下顺序尝试获取 PDF：
1. PubMed Central（PMC）免费全文
2. Europe PMC
3. Unpaywall API（开放获取检测）
4. DOI 直链（部分 OA 期刊）

若均不可用，输出文章 DOI 链接并提示用户通过机构访问。**不访问 Sci-Hub 或任何非法渠道。**

## 输出文件说明

| 文件 | 内容 |
|------|------|
| `search_results.csv` | 检索结果（PMID/标题/作者/期刊/年份/DOI/摘要/开放获取状态） |
| `references.bib` | BibTeX 引用文件 |
| `prisma_log.md` | 系统综述 PRISMA 检索流程记录 |
| `analysis_PMID.md` | 单篇论文 PICO 深度分析报告 |
| `papers/*.pdf` | 已下载开放获取 PDF |

## 注意事项

- NCBI Entrez API 每秒请求限制：无 API Key 时 ≤3次/秒，有 Key 时 ≤10次/秒
- 推荐在 `scripts/pubmed_search.py` 顶部填入 `EMAIL` 和可选 `API_KEY`（NCBI 免费申请）
- 批量下载 PDF 时，脚本自动加入延迟，避免触发服务器限速
- 系统综述检索建议同时检索 EMBASE/Cochrane（此脚本仅覆盖 PubMed）

## 依赖
依赖: PubMed / 联网检索 / `kunai_std`（旧版写 medtools，其功能已迁入 `kunai_std.radiomics.datasets` + `radiomics.tools`）

## 输入
输入: 检索关键词 / 研究主题

## 错误处理
错误处理: 检索无结果时扩展同义词与 MeSH 词


## 子能力路由（已合并的同义 skill）

本 skill 由 4 个功能重叠的 skill 合并而成，原文档完整保留在 `references/legacy/`。按下表取用，不要重复创建新的同义 skill。

| 子能力 | 何时用 | 文档 |
|---|---|---|
| `PubMed` | 轻量 PubMed 单条检索与 MeSH 快速查询 | `references/legacy/PubMed/OVERVIEW.md` |
| `literature-search` | 临床文献检索一站式技能，支持 PubMed 关键词搜索、MeSH 术语构建、高级过滤 （时间 | `references/legacy/literature-search/OVERVIEW.md` |
| `nature-academic-search` | 学术检索（Nature 风格，多源文献检索与筛选） | `references/legacy/nature-academic-search/OVERVIEW.md` |
| `nature-downloader` | 文献/资源批量下载（论文与数据下载） | `references/legacy/nature-downloader/OVERVIEW.md` |
