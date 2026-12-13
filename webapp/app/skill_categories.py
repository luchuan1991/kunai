"""技能分类：把英文 category 归并成中文分类。

为什么要在后端做映射，而不是只改前端显示
--------------------------------------
技能包自带的 ``category`` 是英文（research / writing / literature …），
来源是各技能包里 ``SKILL.md`` 的 frontmatter，改不了也不该改——
那是上游作者的元数据，改了下次拉取又会被覆盖。

前端直接翻译 label 也不够：上游的 9 个分类本身划分就乱。
- ``research`` 24 个里既有「选题构思」也有「统计分析」还有「深度检索」；
- ``通用`` 19 个里塞了分子对接、LaTeX 模板、假设生成、图注风格，互不相干；
- ``research-learning-knowledge`` 只有 1 个（humanizer-paper），是个孤儿分类。

所以这里做**按用途重新归类**，规则落在这一层：
技能名 → 中文分类。查不到时按原 category 兜底映射，最后落到「其他」。

分类设计依据：用户找技能时想的是"我现在要做哪一步"，
不是"这个技能属于哪个学科"。8 类对应科研流程的 8 个动作。
"""

from __future__ import annotations

#: 中文分类的展示顺序。顺序即侧栏顺序，按科研流程排，不按数量排。
ORDER = [
    # —— 科研流程（按做完一步去哪排）——
    "选题与设计",
    "文献与检索",
    "数据处理",
    "统计分析",
    "绘图与展示",
    "论文写作",
    "审稿与核验",
    "临床科研工作台",
    # —— 技术领域（OpenScience 那批是通用工具，不属于论文流程的任何一步）——
    "机器学习",
    "大模型工具",
    "生物与医学",
    "化学与材料",
    "物理与量子",
    "数据库与云",
    "编程与工程",
    "其他",
]

#: 每类一句说明，侧栏 hover 时给出，帮用户判断该点哪个。
DESC = {
    "选题与设计": "提出问题、设计方案、写标书",
    "文献与检索": "查文献、读全文、管引用",
    "数据处理": "解析 PDF/图片、清洗与整理数据",
    "统计分析": "统计方法选择与结果审查",
    "绘图与展示": "科研配图、幻灯片、示意图",
    "论文写作": "起草、润色、改稿与回复审稿",
    "审稿与核验": "文献核验、同行评审、论证审查",
    "临床科研工作台": "按研究阶段筛选选题、检索、方案、实施、分析和写作技能",
    "机器学习": "训练、推理、模型工具",
    "大模型工具": "LLM 调用、提示、Agent",
    "生物与医学": "生命科学、组学、医学数据",
    "化学与材料": "分子、材料、化学信息",
    "物理与量子": "物理仿真、量子计算",
    "数据库与云": "数据库、云计算、数据工程",
    "编程与工程": "代码、调试、工程工具",
    "其他": "尚未归类的技能",
}

# 先保留工作台集合，再按临床研究阶段细分。目录名为稳定标识，展示名可由作者修改。
CLINICAL = {
    "clinical-research-workbench": ("全流程", "临床科研工作台", "任务编排"),
    "clinical-evidence-question-workbench": ("选题", "临床问题提炼", "循证问题"),
    "clinical-research-topic-workbench": ("选题", "临床研究选题", "可行性"),
    "clinical-research-literature-search": ("检索", "临床文献检索", "检索策略"),
    "literature-deep-reading-workbench": ("检索", "文献精读", "证据提取"),
    "clinical-study-design-workbench": ("设计", "临床研究设计", "研究类型"),
    "clinical-study-protocol-workbench": ("设计", "研究方案撰写", "研究方案"),
    "clinical-grant-application-workbench": ("设计", "临床课题申报", "标书"),
    "clinical-research-implementation-workbench": ("实施", "临床研究实施", "质量控制"),
    "clinical-research-stats-workbench": ("分析", "临床统计分析", "统计方法"),
    "clinical-research-manuscript-writing": ("写作", "临床论文写作", "论文初稿"),
    "clinical-research-translation-workbench": ("转化", "临床研究转化", "应用评估"),
}

RULES: list[tuple[tuple[str, ...], str]] = [
    (("chinese-thesis-workbench",), "论文写作"),
    (("paper-to-prototype-loop",), "编程与工程"),
    (("clinical-research", "clinical-study", "clinical-evidence", "clinical-grant",
      "clinical-trial", "literature-deep-reading-workbench"), "临床科研工作台"),

    # —— 精确命中优先：这几条会被后面的宽泛关键词误伤，必须排最前 ——
    # fig4sci 是绘图包，名字里没有 figure/plot 等词，需单独列出
    (("fig4sci", "fig4sci-rmd"), "绘图与展示"),
    # nature-* 系列里润色/改稿/回复审稿归写作；paper-card/paper-to-patent 也属写作产出
    (("nature-polishing", "nature-response", "nature-paper-card",
      "nature-paper-to-patent", "edit-article", "academic-paper-assistant",
      "nature-data", "nature-experiment-log", "nature-shared"), "论文写作"),
    # 认证与资源管理类
    (("iso-13485", "iso-", "certification"), "审稿与核验"),
    (("infographics",), "绘图与展示"),
    # statistics-review 是"统计结果审查"，属于统计；若先走审稿规则里的 "review" 会归错。
    (("statistics-review", "nature-statistics", "stat-"), "统计分析"),
    # literature-review 是写综述，不是审稿
    (("literature-review",), "论文写作"),
    # write-a-skill 是元技能（教模型怎么造技能），不属于任何一个科研环节
    (("write-a-skill", "skill-creator"), "其他"),
    # 分子对接是分析工具，不是"通用杂项"
    (("molecular-docking", "docking", "autodock", "vina"), "统计分析"),

    # —— 审稿与核验 ——
    (("reviewer", "review", "peer-review", "reference-verifier", "ref-verifier",
      "scholar-evaluation", "argument-audit", "argument-analyst", "human-eval",
      "evidence-based-writing-guard", "scientific-critical",
      "critique", "verify-refs"),
     "审稿与核验"),

    # —— 论文写作 ——
    (("writer", "writing", "paper-writer", "paper-polishing", "paper-2-web",
      "nature-writing", "venue-templates", "cover-letter", "academic-aigc",
      "humanizer", "thesis", "latex", "beamer", "manuscript", "ppt-master",
      "pptx-posters", "research-grants", "grant"),
     "论文写作"),

    # —— 绘图与展示 ——
    (("figure", "plot", "seaborn", "plotly", "visualization", "schematic",
      "diagram", "slides", "presentation", "ppt", "protein-diagram", "clawsgo-figure",
      "figure-style"),
     "绘图与展示"),

    # —— 文献与检索 ——
    (("pubmed", "literature", "search", "paper-reading", "reader", "downloader",
      "citation", "bib-", "reference-manager", "arxiv", "scholar", "research-lookup",
      "database-lookup", "deep-research", "perplexity", "liteparse"),
     "文献与检索"),

    # —— 数据处理 ——
    (("pdf-extract", "ocr", "markitdown", "document-parsing", "parse", "extract",
      "data-cleaning", "data-", "clean", "atlas-graph", "dag-development"),
     "数据处理"),

    # —— 统计分析 ——
    (("stat", "statistics", "meta-analysis", "survival", "regression", "bayes",
      "sample-size", "power"),
     "统计分析"),

    # —— 选题与设计 ——
    (("ideation", "brainstorm", "problem-selection", "hypothesis", "experimental-design",
      "study-design", "protocol", "research-core", "autoresearch", "academic-research",
      "conducting-scientific", "research-"),
     "选题与设计"),
]

#: 技术领域关键词：OpenScience 那批通用工具用它们归类。
#: 这些工具不属于论文流程的任何一步（不是"写论文""查文献"），
#: 硬塞进流程分类会把「绘图与展示」灌成几百条，反而失去筛选意义。
TECH_RULES: list[tuple[tuple[str, ...], str]] = [
    (("qiskit", "cirq", "qutip", "pennylane", "quantum", "qubit"), "物理与量子"),
    (("wave", "spectra", "spectral", "optics", "mechanic", "fluid", "cfd",
      "thermo", "physics", "astro"), "物理与量子"),
    (("mol", "rdkit", "smiles", "chem", "reaction", "ligand", "docking",
      "admet", "pubchem", "material", "crystal"), "化学与材料"),
    (("bio", "gene", "genome", "protein", "cell", "seq", "omics", "phenotype",
      "dna", "rna", "blast", "uniprot", "pdb", "ensembl", "clinical", "medical",
      "anatomy", "drug"), "生物与医学"),
    (("sql", "postgres", "mysql", "sqlite", "mongo", "database", "db-",
      "duckdb", "cloud", "aws", "gcs", "s3", "k8s", "docker", "data-engineer"), "数据库与云"),
    (("llm", "gpt", "prompt", "agent", "rag", "embed", "openai", "langchain",
      "llama", "transformer-llm", "chat"), "大模型工具"),
    (("ml-", "sklearn", "xgboost", "lightgbm", "torch", "tensorflow", "keras",
      "train", "model", "hyperparam", "feature", "boosting", "forest", "svm",
      "regression", "cluster", "embedding-model", "hugging"), "机器学习"),
    (("code", "debug", "test", "refactor", "git", "lint", "python", "jupyter",
      "notebook", "repo", "engineer", "api"), "编程与工程"),
]

#: 学科标签（实验室的 category_label）→ 中文分类。关键词没命中时用它。
DISCIPLINE_MAP = {
    "ML 训练": "机器学习", "ML 推理": "机器学习",
    "LLM 工具": "大模型工具",
    "生物学": "生物与医学", "医学": "生物与医学",
    "化学": "化学与材料", "材料": "化学与材料",
    "物理": "物理与量子", "量子": "物理与量子",
    "数据库": "数据库与云", "云计算": "数据库与云", "数据工程": "数据库与云",
    "编码": "编程与工程",
}

#: 上游英文 category 的兜底映射。规则没命中时用它，避免全部掉进「其他」。
FALLBACK = {
    "research": "选题与设计",
    "writing": "论文写作",
    "literature": "文献与检索",
    "figures": "绘图与展示",
    "workbench": "临床科研工作台",
    "evidence": "审稿与核验",
    "parsing": "数据处理",
    "通用": "其他",
    "research-learning-knowledge": "论文写作",   # 唯一一条是 humanizer-paper
}


def classify(name: str, category: str = "", discipline: str = "") -> str:
    """给一个技能定中文分类。

    三级判定，顺序不能反：
      1. 科研流程关键词（RULES）——「写论文」「查文献」这类明确的流程动作优先
      2. 技术领域关键词（TECH_RULES）——通用工具按学科归
      3. 学科标签 / 上游 category 兜底
    先流程后技术，是因为像 ``paper-writing`` 这种名字里也含 "ml"（papermill 之类）
    的偶发误判，流程类更具体、误判代价更小。
    """
    low = (name or "").lower()
    for keys, cn in RULES:
        if any(k in low for k in keys):
            return cn
    for keys, cn in TECH_RULES:
        if any(k in low for k in keys):
            return cn
    d = (discipline or "").strip()
    if d in DISCIPLINE_MAP:
        return DISCIPLINE_MAP[d]
    return FALLBACK.get((category or "").strip(), "其他")


def group(rows: list[dict]) -> list[tuple[str, int]]:
    """把技能列表转成 [(中文分类, 数量)]，按 ORDER 排序，空分类不返回。"""
    from collections import Counter

    c = Counter(classify(r.get("name", ""), r.get("category", "")) for r in rows)
    return [(k, c[k]) for k in ORDER if c.get(k)]


def describe(cn: str) -> str:
    return DESC.get(cn, "")
