"""配置加载模块。

从 config.yaml 读取运行配置，并解析平台核心库（packages）的路径，
供脚本执行器把 packages 注入 PYTHONPATH，让教学脚本可以直接
``from medcausal import ...`` 复用平台核心库。
"""

import os as _os
import sys as _sys
from pathlib import Path

import yaml

# webapp 根目录 = app/ 的上一级
BASE_DIR = Path(__file__).resolve().parent.parent


def _load_config() -> dict:
    cfg_path = BASE_DIR / "config.yaml"
    if cfg_path.exists():
        with open(cfg_path, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}


CONFIG = _load_config()

APP_NAME = CONFIG.get("app", {}).get("name", "kunai 临床AI研究平台")
HOST = CONFIG.get("app", {}).get("host", "127.0.0.1")
PORT = int(CONFIG.get("app", {}).get("port", 8000))

# 临床部署默认仅绑定本机。对外暴露前应置于医院反向代理、TLS 与 SSO 之后，
# 并在 config.yaml 中显式指定监听地址。
ALLOWED_ORIGINS = CONFIG.get("security", {}).get("allowed_origins", [])

SCRIPTS_DIR = BASE_DIR / CONFIG.get("paths", {}).get("scripts_dir", "scripts")
STATIC_DIR = BASE_DIR / CONFIG.get("paths", {}).get("static_dir", "static")
PACKAGES_DIR = (BASE_DIR / CONFIG.get("paths", {}).get("packages_dir", "../packages")).resolve()

# 分析工作台运行态目录：上传原始表 + 每次运行独立产物目录（见 docs/analysis-workbench-ARCH.md）。
# 仅存放去标识化分析数据与产物，14 天后惰性清理；生产环境应指向受控持久卷。
# 支持 KUNAI_VAR_DIR 环境变量覆盖（与 KUNAI_CLINICAL_DB_PATH 风格一致）。
VAR_DIR = Path(
    _os.getenv("KUNAI_VAR_DIR", "")
    or (BASE_DIR / CONFIG.get("paths", {}).get("var_dir", "var"))
)
UPLOADS_DIR = VAR_DIR / "uploads"


def _kunai_paths_dir(name: str, fallback: Path) -> Path:
    """影像数据集与预训练权重可能已移出仓库（不进网盘），统一交给 kunai_paths 解析。"""
    try:
        _root = str(BASE_DIR.parent)
        if _root not in _sys.path:
            _sys.path.insert(0, _root)
        import kunai_paths

        return getattr(kunai_paths, name)()
    except Exception:  # noqa: BLE001 —— 找不到路径模块时回退旧约定
        return fallback


#: 影像数据集目录：KUNAI_IMAGING_DIR > <repo>/data/imaging > <repo>/../_local/data/imaging
IMAGING_DIR = _kunai_paths_dir("imaging_dir", BASE_DIR.parent / "data" / "imaging")
#: 预训练权重目录：KUNAI_PRETRAIN_DIR > <repo>/pretrain > <repo>/../_local/pretrain
PRETRAIN_DIR = _kunai_paths_dir("pretrain_dir", BASE_DIR.parent / "pretrain")
ANALYSIS_DIR = VAR_DIR / "analysis"
RETENTION_DAYS = int(_os.getenv("KUNAI_RETENTION_DAYS", "14"))

# ---------------------------------------------------------------------------
# 课题项目管理（P1）：仅存去标识化元数据 + file_id/run_id 引用，不落原始患者数据。
# var/projects/ 不受 14 天惰性清理影响（cleanup_expired 只扫 uploads/analysis）。
# ---------------------------------------------------------------------------
PROJECTS_DIR = VAR_DIR / "projects"

# ---------------------------------------------------------------------------
# 中医医案批量整理（P1）：处理结果另存 var/tcm_cases/（不受 14 天 uploads/analysis
# 惰性清理影响），复用 analysis_artifacts 的 run_id 目录约定（见 docs/tcm-P1-ARCH.md §8.10）。
# ---------------------------------------------------------------------------
TCM_CASES_DIR = VAR_DIR / "tcm_cases"

# 示例清单（12 任务 → 示例文件 + 推荐默认参数 + 教程 id），schema kunai.sample.v1。
SAMPLE_MANIFEST_FILENAME = "manifest.json"

# 教学教程内容资产目录（运行时消费的 md 内容，与 static/ 的纯前端资源分开存放）。
# 2026-11-29 目录规范化：由 webapp/docs/教程/ 迁至 webapp/content/tutorials/。
TUTORIALS_DIR = BASE_DIR / "content" / "tutorials"

# ---------------------------------------------------------------------------
# 可追溯复现（provenance）与报告导出（report）共享常量。
# 与 analysis_artifacts._META_NAMES / medreport 渲染器 / 前端 ECharts 容器一一对应。
# ---------------------------------------------------------------------------
PROVENANCE_FILENAME = "provenance.json"
PROVENANCE_SCHEMA = "kunai.analysis.provenance.v1"

REPORT_HTML_NAME = "report.html"
REPORT_DOCX_NAME = "report.docx"
REPORT_DEFAULT_STYLE = "clinical_report"      # 默认期刊主题：大字清晰
REPORT_DEFAULT_PALETTE = "rpt_word_report"    # 报告蓝金调色板
REPORT_TABLE_MAX_ROWS = 30                    # 报告表格最多渲染行数（防大表撑爆报告）

TIMEOUT = int(CONFIG.get("execution", {}).get("timeout_seconds", 300))
MAX_OUTPUT = int(CONFIG.get("execution", {}).get("max_output_chars", 8000))
# 脚本执行开关：默认读 config.yaml（临床环境必须 false）。
# 本机研究环境可用环境变量 KUNAI_ALLOW_SCRIPT_EXECUTION=1 显式开启，不改动配置默认值。
ALLOW_SCRIPT_EXECUTION = (
    _os.getenv("KUNAI_ALLOW_SCRIPT_EXECUTION", "").strip().lower() in ("1", "true", "yes")
    or bool(CONFIG.get("execution", {}).get("allow_script_execution", False))
)

# 临床任务元数据（不保存原始病例/影像）默认保存在 webapp/var。生产环境应通过
# KUNAI_CLINICAL_DB_PATH 指向受备份、加密并受医院访问控制保护的持久卷。
CLINICAL_DB_PATH = (
    CONFIG.get("clinical", {}).get("state_db_path", "var/kunai-clinical.sqlite3")
)
# GPU 调度配置：敏感字段（host/user/python/worker_path）优先读环境变量，
# config.yaml 只保留 enabled/timeout 等非敏感开关，避免内网地址与账号入库。
_gpu = CONFIG.get("gpu_execution", {})
GPU_EXECUTION = {
    "enabled": bool(_gpu.get("enabled", False)),
    "host": _os.getenv("KUNAI_GPU_HOST", str(_gpu.get("host", ""))).strip(),
    "user": _os.getenv("KUNAI_GPU_USER", str(_gpu.get("user", ""))).strip(),
    "python": _os.getenv("KUNAI_GPU_PYTHON", str(_gpu.get("python", ""))).strip(),
    "worker_path": _os.getenv("KUNAI_GPU_WORKER_PATH", str(_gpu.get("worker_path", ""))).strip(),
    "timeout_seconds": int(_gpu.get("timeout_seconds", 1800)),
    "cpu_timeout_seconds": int(_gpu.get("cpu_timeout_seconds", 1800)),
}

# 脚本执行解释器：后端（fastapi）与教学脚本可分离运行。
# 选择优先级：环境变量 KUNAI_PYTHON_EXECUTABLE > config.yaml python_executable > 当前解释器。
# 环境自包含：默认回退到当前解释器，不硬编码 anaconda 等外部环境路径。
SCRIPT_PYTHON = (
    _os.getenv("KUNAI_PYTHON_EXECUTABLE", "")
    or CONFIG.get("execution", {}).get("python_executable", "")
    or _sys.executable
)

# 8 个可 import 的标准包（嵌套结构 packages/<name>/<name>/，需把 packages/<name> 加入 path）
STANDARD_PACKAGES = [
    "medllm", "medkg", "medbio", "medcausal",
    "meddrug", "medspectra", "meduncertainty", "medtcm",
]

# medstat 单文件模块（目录本身含 .py，如 18/sample_size.py、02/three_line_table.py）
MEDSTAT_LIB_DIRS = ["18_sample_size_calculation", "02_three_line_table"]

# ---------------------------------------------------------------------------
# Skill 执行器：WorkBuddy 本机安装目录与材料上传目录（均支持环境变量覆盖）。
# 安装只操作 ~/.workbuddy/skills/<name>/，绝不读写 skills 根目录的 _archive/、*.json 等元数据；
# 上传文件只写入 kunai_uploads/，不污染 skills 目录。
# ---------------------------------------------------------------------------
WORKBUDDY_SKILLS_DIR = Path(
    _os.getenv("KUNAI_WORKBUDDY_SKILLS_DIR", "") or (Path.home() / ".workbuddy" / "skills")
)
KUNAI_UPLOADS_DIR = Path(
    _os.getenv("KUNAI_UPLOADS_DIR", "") or (Path.home() / ".workbuddy" / "kunai_uploads")
)
MAX_UPLOAD_MB = int(_os.getenv("KUNAI_MAX_UPLOAD_MB", "20"))


def package_paths() -> list[str]:
    """返回需加入 sys.path / PYTHONPATH 的目录列表。

    - 7 个标准包：加 packages/<name>
    - medstat 各模块：动态扫描 ``packages/medstat/*/src/<pkg>/`` 加入 path，
      补齐空模块后无需手动维护列表即可自动 import。
    - medstat 单文件模块：加 packages/medstat/<dir>
    """
    paths: list[str] = []
    for name in STANDARD_PACKAGES:
        p = PACKAGES_DIR / name
        if p.exists():
            paths.append(str(p))

    medstat = PACKAGES_DIR / "medstat"
    if medstat.exists():
        for src_dir in sorted(medstat.glob("*/src")):
            # 加入 <module>/src 目录（使 `from <pkg> import ...` 可用），跳过无代码的空脚手架
            if src_dir.is_dir() and any(src_dir.rglob("*.py")):
                paths.append(str(src_dir))
        for d in MEDSTAT_LIB_DIRS:
            p = medstat / d
            if p.exists():
                paths.append(str(p))

    # medml：仅追加机器学习组件与生存列线图两个入口，避免 models/data 等通用包名
    # 在多个 structured/*/src 之间冲突。
    medml = PACKAGES_DIR / "medml"
    if medml.exists():
        for rel in ("zkey_algo", "structured/multicenter_survival/src"):
            p = medml / rel
            if p.exists():
                paths.append(str(p))

    # medreport：嵌套结构 packages/medreport/medreport/，加 packages/medreport 使
    # ``import medreport`` 可用（报告导出 ReportModel/渲染器，无第三方重依赖）。
    medreport = PACKAGES_DIR / "medreport"
    if medreport.exists():
        paths.append(str(medreport))

    # medtools：扁平结构 packages/medtools/__init__.py + journal_style/，
    # 加 packages/medtools 使 ``from journal_style import ...`` 可用（报告期刊主题）。
    medtools = PACKAGES_DIR / "medtools"
    if medtools.exists():
        paths.append(str(medtools))

    return paths
