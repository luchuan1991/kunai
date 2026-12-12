"""科研 Skill API 路由。

扫描两处科研 skill 资产，供 webapp「科研 Skill」导航页浏览与查看详情：

1. openscience 内置的 295 个开源 skill（`openscience/.../backend/cli/skills/`），17 类；
2. kunai 自有科研 skill（`E:/kunai/skills/`，2026-11-23 已把 89 个同义 skill 合并为 33 个、再按「SCI 写作 + 课题申报」裁到 24 个），7 类。

- GET /api/skills                  : 全部 skill 元数据（来源 + 分类 + name/description/tags/依赖）
- GET /api/skill/{skill_path}      : 单个 SKILL.md 详情（frontmatter 元数据 + 正文）
"""
from __future__ import annotations

import re
from pathlib import Path

from fastapi import APIRouter, HTTPException

from ..config import BASE_DIR

router = APIRouter(prefix="/api", tags=["skills"])

REPO_ROOT = BASE_DIR.parent  # E:/kunai
# 开源科研 skill 库（264 个，17 类中保留 12 类专业领域）
OPENSCIENCE_SKILLS_DIR = REPO_ROOT / "packages" / "medllm" / "skills"
KUNAI_SKILLS_DIR = REPO_ROOT / "skills"

# ---------------------------------------------------------------------------
# openscience 分类：目录名 → (中文名, 图标)
# ---------------------------------------------------------------------------
OPENSCIENCE_CATEGORY_META = {
    "ml-training": ("ML 训练", "🤖"),
    "biology": ("生物学", "🧬"),
    "databases": ("数据库", "🗄️"),
    "llm-tools": ("LLM 工具", "📝"),
    "chemistry": ("化学", "⚗️"),
    "physics": ("物理", "🔭"),
    "coding": ("编码", "💻"),
    "research": ("研究", "🔬"),
    "cloud-compute": ("云计算", "☁️"),
    "data-engineering": ("数据工程", "🛠️"),
    "writing": ("写作", "✍️"),
    "ml-inference": ("ML 推理", "⚡"),
    "visualization": ("可视化", "📊"),
    "other": ("其他", "📦"),
    "quantum": ("量子", "⚛️"),
    "document-parsing": ("文档解析", "📄"),
    "scholar-evaluation": ("学术评估", "🎓"),
}
OPENSCIENCE_CATEGORY_ORDER = [
    "ml-training", "biology", "databases", "llm-tools", "chemistry",
    "physics", "coding", "research", "cloud-compute", "data-engineering",
    "writing", "ml-inference", "visualization", "other", "quantum",
    "document-parsing", "scholar-evaluation",
]

# ---------------------------------------------------------------------------
# kunai 自有 skill：目录名 → 分类 key
# ---------------------------------------------------------------------------
KUNAI_SKILL_META: dict[str, str] = {
    "deep-research": "research",
    "research-ideation": "research",
    "research-grants": "research",
    "statistics-review": "research",
    "research-core": "research",
    "literature-search": "literature",
    "web-search": "literature",
    "citation-management": "literature",
    "paper-reading": "literature",
    "literature-review": "writing",
    "scientific-writing": "writing",
    "paper-polishing": "writing",
    "humanizer": "writing",
    "reviewer-response": "writing",
    "venue-templates": "writing",
    "evidence-based-writing-guard": "evidence",
    "paper-reviewer": "evidence",
    "reference-verifier": "evidence",
    "fig4sci": "figures",
    "scientific-plotting": "figures",
    "scientific-schematics": "figures",
    "scientific-slides": "figures",
    "document-parsing": "parsing",
    "clinical-research-workbench": "workbench",
}

KUNAI_CATEGORY_META = {
    "research": ("深度研究", "🔎"),
    "writing": ("论文写作", "✍️"),
    "literature": ("文献检索", "📚"),
    "evidence": ("循证审稿", "🛡️"),
    "figures": ("科研图表", "📊"),
    "parsing": ("文献解析", "📄"),
    "workbench": ("临床研究工作台", "🏥"),
}
KUNAI_CATEGORY_ORDER = ["research", "writing", "literature", "evidence", "figures", "parsing", "workbench"]

# 第三方吸收的科研 skill：nature-skills 19 个中 12 个已并入 kunai 自有同义 skill，
# 仅余 7 个纯上游内容保留 "nature" 来源标签（区别于 kunai 自有）。
NATURE_SKILLS = {
    "paper-polishing",
    "reference-verifier",
    "reviewer-response",
    "statistics-review",
    "research-core",
}

# ---------------------------------------------------------------------------
# skill 分类 → kunai 包 / 方案 关联映射（分类级）
# key = "source:category"，value = {"packages": [(包名, 描述)], "solutions": [(sol_id, 标题)], "note": 说明}
# ---------------------------------------------------------------------------
SKILL_LINKS: dict[str, dict] = {
    # ---- openscience 17 类 ----
    # 注：sol40~sol88「教学版模板方案」已归档，solutions 引用仅保留 sol1~sol39 内的有效方案。
    "openscience:ml-training": {
        "packages": [("meddl", "深度学习训练/迁移")],
        "solutions": [(5, "深度学习-迁移学习"), (12, "3D 深度组学融合")],
        "note": "训练 / 推理建议走 2 号机 GPU",
    },
    "openscience:biology": {
        "packages": [("medbio", "组学生物信息")],
        "solutions": [],
    },
    "openscience:databases": {
        "packages": [("medkg", "知识图谱")],
        "solutions": [],
    },
    "openscience:llm-tools": {
        "packages": [("medllm", "大语言模型")],
        "solutions": [],
    },
    "openscience:chemistry": {
        "packages": [("meddrug", "药物 AI")],
        "solutions": [],
    },
    "openscience:physics": {
        "packages": [],
        "solutions": [],
    },
    "openscience:coding": {
        "packages": [("medstat", "临床统计"), ("medml", "机器学习/影像组学")],
        "solutions": [(1, "传统组学-单中心-临床")],
    },
    "openscience:research": {
        "packages": [],
        "solutions": [],
    },
    "openscience:cloud-compute": {
        "packages": [],
        "solutions": [],
        "note": "对应 kunai 双计算路由：CPU 本机 / GPU 2 号机（见 deploy_remote_gpu）",
    },
    "openscience:data-engineering": {
        "packages": [("medtools", "工具集")],
        "solutions": [],
    },
    "openscience:writing": {
        "packages": [],
        "solutions": [],
    },
    "openscience:ml-inference": {
        "packages": [("meddl", "深度学习推理")],
        "solutions": [(5, "深度学习-迁移学习")],
        "note": "推理建议走 2 号机 GPU",
    },
    "openscience:visualization": {
        "packages": [("medtools", "可视化")],
        "solutions": [],
    },
    "openscience:other": {
        "packages": [],
        "solutions": [],
    },
    "openscience:quantum": {"packages": [], "solutions": []},
    "openscience:document-parsing": {
        "packages": [("medtools", "文档解析")],
        "solutions": [],
    },
    "openscience:scholar-evaluation": {
        "packages": [],
        "solutions": [],
    },
    # ---- kunai 自有 6 类 ----
    "kunai:research": {
        "packages": [("medllm", "大语言模型"), ("medkg", "知识图谱"), ("medcausal", "因果推断")],
        "solutions": [(16, "病理弱监督"), (23, "无监督聚类")],
    },
    "kunai:writing": {
        "packages": [("medllm", "大语言模型")],
        "solutions": [],
        "note": "写作方法论由 methodology 模板 + 资产库承接",
    },
    "kunai:literature": {
        "packages": [("medtools", "文档解析"), ("medkg", "知识图谱")],
        "solutions": [(33, "文本-临床")],
    },
    "kunai:evidence": {
        "packages": [("medstat", "临床统计"), ("medcausal", "因果推断")],
        "solutions": [],
        "note": "循证评估由 methodology 模板 + 资产库承接",
    },
    "kunai:figures": {
        "packages": [("medtools", "可视化"), ("medradiomics", "期刊风格")],
        "solutions": [],
        "note": "期刊级图表见 medradiomics 期刊风格选择器",
    },
    "kunai:parsing": {
        "packages": [("medtools", "文档解析"), ("medllm", "大语言模型")],
        "solutions": [(33, "文本-临床")],
    },
    "kunai:workbench": {
        "packages": [("medstat", "临床统计"), ("medml", "机器学习/影像组学")],
        "solutions": [(1, "传统组学-单中心"), (2, "多中心验证"), (3, "瘤内瘤周")],
        "note": "13 阶段精确关联见 SKILL.md 正文与「临床研究全流程」页",
    },
}

_DESC_LIMIT = 300  # 列表项描述截断长度


def _parse_frontmatter(text: str) -> dict:
    """解析 SKILL.md 的 YAML frontmatter，返回元数据字典（失败则回退正则，再失败返回空）。"""
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        end = text.find("---", 3)
    if end == -1:
        return {}
    front = text[3:end].strip()
    try:
        import yaml

        data = yaml.safe_load(front)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    out: dict = {}
    m = re.search(r"^name:\s*(.+)$", front, re.M)
    if m:
        out["name"] = m.group(1).strip().strip("\"'")
    m = re.search(r"^description:\s*(.+)$", front, re.M)
    if m:
        out["description"] = m.group(1).strip()
    return out


def _body(text: str) -> str:
    """去掉 frontmatter，返回正文。"""
    if not text.startswith("---"):
        return text.strip()
    end = text.find("\n---", 3)
    if end == -1:
        return text.strip()
    return text[end + 4:].strip()


def _as_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v) for v in value]
    if isinstance(value, str):
        return [value]
    return [str(value)]


def _clean_desc(desc: str) -> str:
    """把多行描述压成单行（保留可读空格），避免列表项换行错乱。"""
    return re.sub(r"\s+", " ", str(desc or "")).strip()


def _links_for(source: str, category: str) -> dict:
    """返回某 skill 分类对应的 kunai 包 / 方案关联。

    nature 来源的 skill 归入 kunai 7 类，关联回退到 kunai 同分类。
    """
    link = SKILL_LINKS.get(f"{source}:{category}")
    if link is None and source == "nature":
        link = SKILL_LINKS.get(f"kunai:{category}", {"packages": [], "solutions": []})
    link = link or {"packages": [], "solutions": []}
    return {
        "packages": [{"name": n, "label": l} for n, l in link.get("packages", [])],
        "solutions": [{"id": i, "label": l} for i, l in link.get("solutions", [])],
        "note": link.get("note", ""),
    }


# ---------------------------------------------------------------------------
# 扫描：openscience
# ---------------------------------------------------------------------------
def _scan_openscience() -> list[dict]:
    items: list[dict] = []
    if not OPENSCIENCE_SKILLS_DIR.exists():
        return items
    for cat_dir in sorted(OPENSCIENCE_SKILLS_DIR.iterdir()):
        if not cat_dir.is_dir() or cat_dir.name.startswith((".", "__")):
            continue
        category = cat_dir.name
        for skill_dir in sorted(cat_dir.iterdir()):
            if not skill_dir.is_dir():
                continue
            skill_md = skill_dir / "SKILL.md"
            if not skill_md.exists():
                continue
            _append(items, "openscience", category, skill_md, skill_dir.name)
        direct_md = cat_dir / "SKILL.md"
        if direct_md.exists():
            _append(items, "openscience", category, direct_md, None)
    return items


# ---------------------------------------------------------------------------
# 扫描：kunai 自有
# ---------------------------------------------------------------------------
def _scan_kunai() -> list[dict]:
    items: list[dict] = []
    if not KUNAI_SKILLS_DIR.exists():
        return items
    for skill_dir in sorted(KUNAI_SKILLS_DIR.iterdir()):
        if not skill_dir.is_dir() or skill_dir.name.startswith((".", "__")):
            continue
        skill_md = skill_dir / "SKILL.md"
        if not skill_md.exists():
            continue
        cat_key = KUNAI_SKILL_META.get(skill_dir.name)
        if cat_key is None:
            cat_key = "other"
        source = "nature" if skill_dir.name in NATURE_SKILLS else "kunai"
        _append(items, source, cat_key, skill_md, skill_dir.name)
    return items


def _append(items: list[dict], source: str, category: str, skill_md: Path, dir_name: str | None) -> None:
    try:
        text = skill_md.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return
    meta = _parse_frontmatter(text)
    name = meta.get("name") or dir_name or category
    desc = _clean_desc(meta.get("description"))
    path = f"{category}/{dir_name}" if dir_name else category
    if source == "openscience":
        label, icon = OPENSCIENCE_CATEGORY_META.get(category, (category, "📦"))
    else:
        label, icon = KUNAI_CATEGORY_META.get(category, (category, "📦"))
    items.append({
        "name": name,
        "source": source,
        "category": category,
        "category_label": label,
        "icon": icon,
        "path": path if source == "openscience" else f"kunai/{dir_name or category}",
        "description": desc,
        "desc_short": desc[:_DESC_LIMIT],
        "tags": _as_list(meta.get("tags"))[:8],
        "dependencies": _as_list(meta.get("dependencies"))[:6],
        "dep_count": len(_as_list(meta.get("dependencies"))),
        "license": str(meta.get("license") or ""),
        "version": str(meta.get("version") or ""),
        "links": _links_for(source, category),
    })


@router.get("/skills")
async def api_skills():
    os_skills = _scan_openscience()
    _kunai_all = _scan_kunai()
    kunai_skills = [s for s in _kunai_all if s["source"] == "kunai"]
    nature_skills = [s for s in _kunai_all if s["source"] == "nature"]

    # openscience 分类
    os_counts: dict[str, int] = {}
    for s in os_skills:
        os_counts[s["category"]] = os_counts.get(s["category"], 0) + 1
    os_categories = []
    for key in OPENSCIENCE_CATEGORY_ORDER:
        if key in os_counts:
            label, icon = OPENSCIENCE_CATEGORY_META.get(key, (key, "📦"))
            os_categories.append({"key": key, "label": label, "icon": icon, "count": os_counts[key], "source": "openscience"})

    # kunai + nature 分类（都归 kunai 7 类）
    ku_counts: dict[str, int] = {}
    for s in _kunai_all:
        ku_counts[s["category"]] = ku_counts.get(s["category"], 0) + 1
    ku_categories = []
    for key in KUNAI_CATEGORY_ORDER:
        if key in ku_counts:
            label, icon = KUNAI_CATEGORY_META.get(key, (key, "📦"))
            ku_categories.append({"key": key, "label": label, "icon": icon, "count": ku_counts[key], "source": "kunai"})

    skills = os_skills + _kunai_all
    # 排序：先按来源（openscience → kunai → nature），再按分类、名称
    _src_order = {"openscience": 0, "kunai": 1, "nature": 2}
    def _sort_key(s):
        if s["source"] == "openscience":
            cat_idx = OPENSCIENCE_CATEGORY_ORDER.index(s["category"]) if s["category"] in OPENSCIENCE_CATEGORY_ORDER else 99
            return (_src_order.get(s["source"], 9), cat_idx, s["name"].lower())
        cat_idx = KUNAI_CATEGORY_ORDER.index(s["category"]) if s["category"] in KUNAI_CATEGORY_ORDER else 99
        return (_src_order.get(s["source"], 9), cat_idx, s["name"].lower())
    skills.sort(key=_sort_key)

    return {
        "skills": skills,
        "categories": os_categories + ku_categories,
        "sources": [
            {"key": "openscience", "label": "OpenScience", "count": len(os_skills)},
            {"key": "kunai", "label": "kunai 自有", "count": len(kunai_skills)},
            {"key": "nature", "label": "nature 第三方", "count": len(nature_skills)},
        ],
        "total": len(skills),
    }


@router.get("/skill/{skill_path:path}")
async def api_skill(skill_path: str):
    # kunai 来源：path 形如 "kunai/<skill-name>"
    if skill_path.startswith("kunai/"):
        name = skill_path[len("kunai/"):]
        return _kunai_skill_detail(name)
    # openscience 来源：path 形如 "category/name" 或 "category"
    parts = [p for p in skill_path.split("/") if p]
    if len(parts) == 2:
        category, name = parts
        skill_md = OPENSCIENCE_SKILLS_DIR / category / name / "SKILL.md"
    elif len(parts) == 1:
        category = name = parts[0]
        skill_md = OPENSCIENCE_SKILLS_DIR / category / "SKILL.md"
    else:
        raise HTTPException(status_code=400, detail="非法 skill 路径")
    if not re.fullmatch(r"[A-Za-z0-9._-]+", category) or not re.fullmatch(r"[A-Za-z0-9._-]+", name):
        raise HTTPException(status_code=400, detail="非法 skill 路径")
    if not skill_md.exists():
        raise HTTPException(status_code=404, detail=f"未找到 skill: {skill_path}")
    try:
        text = skill_md.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        raise HTTPException(status_code=404, detail="skill 读取失败")
    meta = _parse_frontmatter(text)
    label, icon = OPENSCIENCE_CATEGORY_META.get(category, (category, "📦"))
    return {
        "name": meta.get("name") or name,
        "source": "openscience",
        "category": category,
        "category_label": label,
        "icon": icon,
        "description": _clean_desc(meta.get("description")),
        "tags": _as_list(meta.get("tags")),
        "dependencies": _as_list(meta.get("dependencies")),
        "license": str(meta.get("license") or ""),
        "version": str(meta.get("version") or ""),
        "author": str(meta.get("author") or ""),
        "path": f"{category}/{name}" if name != category else category,
        "links": _links_for("openscience", category),
        "body": _body(text),
    }


def _kunai_skill_detail(name: str) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
        raise HTTPException(status_code=400, detail="非法 skill 路径")
    skill_md = KUNAI_SKILLS_DIR / name / "SKILL.md"
    if not skill_md.exists():
        raise HTTPException(status_code=404, detail=f"未找到 kunai skill: {name}")
    try:
        text = skill_md.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        raise HTTPException(status_code=404, detail="skill 读取失败")
    meta = _parse_frontmatter(text)
    cat_key = KUNAI_SKILL_META.get(name, "other")
    label, icon = KUNAI_CATEGORY_META.get(cat_key, (cat_key, "📦"))
    return {
        "name": meta.get("name") or name,
        "source": "kunai",
        "category": cat_key,
        "category_label": label,
        "icon": icon,
        "description": _clean_desc(meta.get("description")),
        "tags": _as_list(meta.get("tags")),
        "dependencies": _as_list(meta.get("dependencies")),
        "license": str(meta.get("license") or ""),
        "version": str(meta.get("version") or ""),
        "author": str(meta.get("author") or ""),
        "homepage": str(meta.get("homepage") or ""),
        "path": f"kunai/{name}",
        "links": _links_for("kunai", cat_key),
        "body": _body(text),
    }
