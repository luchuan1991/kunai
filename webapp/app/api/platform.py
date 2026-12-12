"""平台资产动态扫描 API。

实时反映 E:\\kunai 平台的真实研究方案、核心库、课程、数据集与工具，
让 webapp 门户展示的内容与仓库文件结构始终保持一致，避免写死假数据。

- GET /api/overview        : 平台关键指标汇总（包数 / 方案数 / backbone / 统计模块 / 课程 / 数据文件）
- GET /api/packages        : 扫描 packages/ 各核心库的真实构成（名称 / 分类 / 描述 / 模块数）
- GET /api/solutions       : 扫描 solutions/ 全部方案（编号 / 分类 / 标题 / 标准结构 / 文件数）
- GET /api/solution/{id}   : 返回 sol{id} 方案目录的 README 与标准项目结构
- GET /api/courses         : 扫描 courses/ 各课程模块（名称 / 讲文件数 / 简介）
- GET /api/datasets        : 扫描 data/ 各模态目录的真实文件构成
- GET /api/tools           : 扫描 packages/medtools 各子模块的真实脚本
"""
from collections import Counter
from pathlib import Path
import re

from fastapi import APIRouter, HTTPException

from .. import knowledge
from ..config import BASE_DIR

router = APIRouter(prefix="/api", tags=["platform"])

REPO_ROOT = BASE_DIR.parent  # E:/kunai
PACKAGES_DIR = REPO_ROOT / "packages"
SOLUTIONS_DIR = REPO_ROOT / "solutions"
DATA_DIR = REPO_ROOT / "data"
COURSES_DIR = REPO_ROOT / "courses"
MEDTOOLS_DIR = PACKAGES_DIR / "medtools"
MEDDL_DIR = PACKAGES_DIR / "meddl"
MEDSTAT_DIR = PACKAGES_DIR / "medstat"


def _data_modalities() -> list[Path]:
    """data/ 下的各模态目录；影像数据集移出仓库（不进网盘）后从实际位置补回。"""
    from ..config import IMAGING_DIR

    dirs = sorted(d for d in DATA_DIR.iterdir() if d.is_dir()) if DATA_DIR.exists() else []
    if IMAGING_DIR.is_dir() and not any(d.name == "imaging" for d in dirs):
        dirs.append(IMAGING_DIR)
    return dirs


MODALITY_CN = {
    "imaging": "影像数据集",
    "clinical": "临床数据",
    "structured": "结构化数据",
}

READ_LIMIT = 4000

# ---------------------------------------------------------------------------
# 方案分类（solutions/ 仅保留 sol1–sol39 临床 AI 方案；sol40–sol88 教学版已归档）
# ---------------------------------------------------------------------------
SOLUTION_CATEGORIES = [
    ("paper", "临床 AI 方案", (1, 39)),
]
SOLUTION_CATEGORY_ORDER = ["paper"]

# 核心库：包名 → (分类, 描述补充, import 示例, 图标)
PACKAGE_META = {
    "medstat": ("临床统计", "18 个纯统计模块，覆盖描述性统计到高级生存分析的科研全流程。", "from medstat import sample_size", "📊"),
    "medml": ("机器学习 / 影像组学", "传统机器学习与影像组学流水线，特征工程 → 建模 → SHAP 可解释。", "from medml import radiomics", "🤖"),
    "meddl": ("深度学习", "含 234 个网络定义的 backbones 库，分类 / 分割 / 检测 / 迁移 / 可视化。", "from meddl import backbones", "🖼️"),
    "medllm": ("大语言模型", "RAG 检索增强、Agent 工作流、SKILL 加载、语义熵不确定性。", "from medllm import rag", "📝"),
    "medkg": ("知识图谱", "中医 / 医学本体、NER、关系抽取、GraphRAG 多跳推理。", "from medkg import graphrag", "🕸️"),
    "medcausal": ("因果推断", "PSM、因果中介、E-value、孟德尔随机化、交错双重差分 DiD。", "from medcausal import evalue", "🎯"),
    "meduncertainty": ("不确定性量化", "证据深度学习 EDL、保形预测、温度校准，回应可信度质疑。", "from meduncertainty import conformal", "🧪"),
    "medbio": ("组学生物信息", "差异表达、ceRNA 网络、WGCNA、LASSO-Cox 预后签名。", "from medbio import lasso_cox", "🧬"),
    "meddrug": ("药物 AI", "分子指纹、QSAR、网络药理学、中药配伍（十八反十九畏）。", "from meddrug import network_pharm", "💊"),
    "medspectra": ("光谱化学计量学", "SNV / MSC 预处理、CARS 变量选择、PLSR 建模、CIELab 色度。", "from medspectra import plsr", "🌈"),
    "medtools": ("工具集", "DICOM / NIfTI 读写、标注、可视化、去标识化辅助。", "from medtools import dicom", "⚙️"),
    "medradiomics": ("影像组学全流程", "PyRadiomics 特征提取、生境/病理/报告/数字孪生、建模验证、期刊风格可视化。", "from medradiomics import pipeline", "🧬"),
    "medlongitudinal": ("纵向时序分析", "delta 组学、轨迹特征、混合效应/GEE、时变生存、联合模型。", "import medlongitudinal", "📈"),
    "medreport": ("报告导出", "一套 ReportModel 同时渲染 HTML 与期刊风格 Word。", "from medreport import render_html", "📄"),
    "medtcm": ("中医领域", "HERB 属性库、中药频次与关联规则、共现网络、证候与医案脱敏。", "from medtcm import HerbDatabase", "🌿"),
    # dist 名带连字符，import 名是下划线：不要回退到默认的 `import fig4sci-rmd`
    "fig4sci": ("出版配图（Python）", "分组柱/趋势/热图/森林图/多面板 + 源码预检与 PDF 字号审计，29 个可跑示例。", "from fig4sci import make_forest_plot", "🎨"),
    "fig4sci-rmd": ("出版配图（R 后端）", "Rscript 探测、ggplot2/patchwork 五模板、R 源码预检与产物收集。", "fig4sci-rmd doctor", "🅁"),
}

# 课程：目录名 → (中文标题, 简介, 图标)
COURSE_META = {
    "00-overview": ("平台总览", "平台定位、资产结构、科研闭环与快速上手。", "🧭"),
    "01-clinical-statistics": ("临床统计", "三线表、假设检验、回归、生存分析全流程。", "📊"),
    "02-machine-learning": ("机器学习", "影像组学特征工程与可解释建模。", "🤖"),
    "03-deep-learning": ("深度学习", "backbone 库、分割检测、多模态融合。", "🖼️"),
    "04-multimodal-llm": ("多模态与大模型", "中医 NLP、RAG、智能体与多模态。", "🔀"),
    "商业运营与变现": ("商业运营与变现", "课程售卖、产品化与运营方法论。", "💡"),
}


def _read_text(path: Path, limit: int = READ_LIMIT) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")[:limit]
    except Exception:
        return ""


def _count_py(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(1 for f in path.rglob("*.py") if "__pycache__" not in f.parts)


def _find_solution_dir(sol_id: int) -> Path | None:
    """按编号定位 sol{id} 方案目录，重复编号时优先含 main.py/README 且文件最多的。"""
    matches = [p for p in SOLUTIONS_DIR.glob(f"sol{sol_id}.*") if p.is_dir()]
    plain = SOLUTIONS_DIR / f"sol{sol_id}"
    if plain.is_dir():
        matches.append(plain)
    if not matches:
        return None
    matches.sort(
        key=lambda p: (
            p.joinpath("main.py").exists() or p.joinpath("README.md").exists(),
            sum(1 for _ in p.rglob("*") if _.is_file()),
        ),
        reverse=True,
    )
    return matches[0]


def _solution_category(sol_id: int) -> str:
    for key, _label, (lo, hi) in SOLUTION_CATEGORIES:
        if lo <= sol_id <= hi:
            return key
    return "other"


def _humanize(name: str) -> str:
    """把目录风格的英文名（underscore/dash）转成可读英文标题（标题式大小写）。"""
    name = name.replace("-", " ").replace("_", " ").replace(".", " ")
    small = {"a", "an", "the", "and", "or", "of", "with", "for", "vs", "on", "in", "to", "at"}
    parts = name.split()
    out = []
    for i, w in enumerate(parts):
        if w.isupper():            # 已是全大写缩写（如 MRI / CT / AI），保留
            out.append(w)
        elif w.lower() in small and i > 0:
            out.append(w.lower())
        else:
            out.append(w[:1].upper() + w[1:].lower())
    return " ".join(out)[:80]


def _solution_title(readme: str, fallback: str) -> str:
    """从 README 首行标题提取标题，兼容 ``# sol1. 中文名`` / ``# Sol10: English`` 等写法。

    若标题仍为纯英文目录名，则回退到人性化处理后的目录名。
    """
    for line in readme.splitlines():
        line = line.strip()
        if line.startswith("#"):
            line = re.sub(r"^#+\s*", "", line)
            line = re.sub(r"^sol\s*\d+\s*[\s.·\-—:：]+\s*", "", line, flags=re.IGNORECASE).strip()
            if line:
                # 若标题为纯英文目录名（无 CJK），做人性化处理；中文标题原样保留
                if not re.search(r"[\u4e00-\u9fff]", line):
                    return _humanize(line)
                return line[:80]
        if line and not line.startswith((">", "!", "[")):
            break
    return _humanize(fallback)


# ---------------------------------------------------------------------------
# 概览
# ---------------------------------------------------------------------------
@router.get("/overview")
async def api_overview():
    packages = [p for p in sorted(PACKAGES_DIR.iterdir())
                if p.is_dir() and not p.name.startswith((".", "__"))]

    solutions = [s for s in SOLUTIONS_DIR.glob("sol*.*") if s.is_dir()]
    sol_ids = sorted({int(re.match(r"sol(\d+)\.", s.name).group(1))
                      for s in solutions if re.match(r"sol(\d+)\.", s.name)})

    data_files = 0
    modalities = []
    for d in _data_modalities():
        modalities.append(d.name)
        data_files += sum(1 for f in d.rglob("*") if f.is_file())

    medstat_modules = len([p for p in MEDSTAT_DIR.iterdir()
                           if p.is_dir() and re.match(r"^\d{2}_", p.name)]) if MEDSTAT_DIR.exists() else 0

    kb = knowledge.parse_all()

    return {
        "packages": len(packages),
        "solutions": len(sol_ids),
        "solution_dirs": len(solutions),
        "backbones": _count_backbones(),
        "stat_modules": medstat_modules,
        "courses": len([c for c in COURSES_DIR.iterdir() if c.is_dir()]) if COURSES_DIR.exists() else 0,
        "knowledge_chapters": kb["total"],
        "knowledge_categories": len(kb["categories"]),
        "modalities": modalities,
        "data_files": data_files,
    }


def _count_backbones() -> int:
    """meddl/backbones 模型库的 .py 文件总数（与平台 README 的「234 个网络定义」口径一致）。"""
    bdir = MEDDL_DIR / "backbones"
    if not bdir.exists():
        return 0
    return sum(1 for f in bdir.rglob("*.py") if "__pycache__" not in f.parts)


# ---------------------------------------------------------------------------
# 核心库
# ---------------------------------------------------------------------------
@router.get("/packages")
async def api_packages():
    out = []
    for p in sorted(PACKAGES_DIR.iterdir()):
        if not p.is_dir() or p.name.startswith((".", "__")):
            continue
        name = p.name
        category, desc, imp, icon = PACKAGE_META.get(
            name, (_title_from_readme(p / "README.md"), "", f"import {name}", "📦"))

        extra = {}
        if name == "medstat":
            extra["modules"] = len([d for d in p.iterdir()
                                    if d.is_dir() and re.match(r"^\d{2}_", d.name)])
        if name == "meddl":
            extra["backbones"] = _count_backbones()

        out.append({
            "name": name,
            "category": category,
            "desc": desc,
            "import": imp,
            "icon": icon,
            "py_count": _count_py(p),
            "has_readme": (p / "README.md").exists(),
            "has_pyproject": (p / "pyproject.toml").exists(),
            **extra,
        })
    out.sort(key=lambda x: x["name"])
    return {"packages": out, "total": len(out)}


def _title_from_readme(readme: Path) -> str:
    txt = _read_text(readme, 2000)
    for line in txt.splitlines():
        line = line.strip()
        if line.startswith("#"):
            line = re.sub(r"^#+\s*", "", line)
            line = re.sub(r"^[a-zA-Z][\w]+\s*[—·\-:：]\s*", "", line).strip()
            return line or "核心库"
    return "核心库"


# ---------------------------------------------------------------------------
# 完整方案
# ---------------------------------------------------------------------------
@router.get("/solutions")
async def api_solutions():
    items = []
    seen = set()
    for d in sorted(SOLUTIONS_DIR.iterdir()):
        if not d.is_dir():
            continue
        m = re.match(r"sol(\d+)\.", d.name)
        if not m:
            continue
        sol_id = int(m.group(1))
        # 同编号重复目录（sol57–71 曾存在并行冲突）去重
        if sol_id in seen:
            continue
        seen.add(sol_id)

        readme = _read_text(d / "README.md")
        cat = _solution_category(sol_id)
        items.append({
            "id": sol_id,
            "dir": d.name,
            "title": _solution_title(readme, d.name),
            "category": cat,
            "has_main": (d / "main.py").exists(),
            "has_readme": (d / "README.md").exists(),
            "file_count": sum(1 for f in d.rglob("*") if f.is_file()),
        })

    items.sort(key=lambda x: x["id"])
    categories = {key: 0 for key in SOLUTION_CATEGORY_ORDER}
    for it in items:
        categories[it["category"]] = categories.get(it["category"], 0) + 1

    return {
        "solutions": items,
        "categories": [
            {"key": key, "label": label, "count": categories.get(key, 0)}
            for key, label, _ in SOLUTION_CATEGORIES
            if categories.get(key, 0) > 0
        ],
        "total": len(items),
    }


@router.get("/solution/{sol_id}")
async def api_solution(sol_id: int):
    d = _find_solution_dir(sol_id)
    if not d:
        raise HTTPException(status_code=404, detail=f"未找到 sol{sol_id} 方案目录")
    files = [
        {"name": f.name, "size": f.stat().st_size, "ext": f.suffix.lower() or "(无)"}
        for f in sorted(d.iterdir())
        if f.is_file()
    ]
    return {
        "id": sol_id,
        "dir": d.name,
        "exists": True,
        "has_main": d.joinpath("main.py").exists(),
        "has_readme": d.joinpath("README.md").exists(),
        "files": files,
        "readme": _read_text(d / "README.md"),
        "file_count": len(files),
    }


# ---------------------------------------------------------------------------
# 课程
# ---------------------------------------------------------------------------
@router.get("/courses")
async def api_courses():
    out = []
    if COURSES_DIR.exists():
        for c in sorted(COURSES_DIR.iterdir()):
            if not c.is_dir():
                continue
            title, desc, icon = COURSE_META.get(
                c.name, (c.name, "", "📚"))
            lectures = [f.stem for f in sorted(c.rglob("讲义_*.md"))]
            out.append({
                "name": c.name,
                "title": title,
                "desc": desc,
                "icon": icon,
                "lecture_count": len(lectures),
                "lectures": lectures[:6],
                "has_slides": (c / "slides").exists(),
                "has_exercises": (c / "exercises").exists(),
            })
    return {"courses": out, "total": len(out)}


# ---------------------------------------------------------------------------
# 数据集
# ---------------------------------------------------------------------------
@router.get("/datasets")
async def api_datasets():
    out = []
    total = 0
    for d in _data_modalities():
        all_files = list(d.rglob("*"))
        fcount = sum(1 for f in all_files if f.is_file())
        total += fcount
        exts = Counter(f.suffix.lower() or "(无扩展名)" for f in all_files if f.is_file())
        subs = [c.name for c in d.iterdir() if c.is_dir()]
        out.append(
            {
                "modality": d.name,
                "modality_cn": MODALITY_CN.get(d.name, d.name),
                "file_count": fcount,
                "types": [{"ext": e, "count": c} for e, c in exts.most_common(8)],
                "datasets": subs[:12],
            }
        )
    return {"modalities": out, "total_files": total}


# ---------------------------------------------------------------------------
# 工具箱
# ---------------------------------------------------------------------------
@router.get("/tools")
async def api_tools():
    out = []
    if MEDTOOLS_DIR.exists():
        for d in sorted(MEDTOOLS_DIR.iterdir()):
            if not d.is_dir() or d.name.startswith("__"):
                continue
            py_files = [f for f in d.iterdir() if f.is_file() and f.suffix == ".py"]
            readme = d / "README.md"
            desc = ""
            if readme.exists():
                lines = [ln.strip() for ln in _read_text(readme).splitlines() if ln.strip()]
                desc = lines[0] if lines else ""
            out.append(
                {
                    "name": d.name,
                    "file_count": len(py_files),
                    "desc": desc,
                    "modules": [f.stem for f in py_files][:10],
                }
            )
    return {"tools": out}
