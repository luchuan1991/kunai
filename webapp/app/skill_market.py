"""技能市场：入库、索引、安装状态。

## 与 `skill_executor` 的分工

`skill_executor` 管"把一个已存在的技能装到目标目录"（本地 skills/ → 运行时目录）。
本模块管"一个技能从哪来、能不能装、装了没有"——即市场侧。

三条引入路径最终都落到同一处：**先入库到 `skills/<name>/`，再走 install**。
这样"从 GitHub 拉的"与"上传 zip 的"在之后的处理上完全一致，
不会出现两套安装逻辑各自有 bug。

## 状态机

```
uploaded ──审──> approved ──装──> installed ──卸──> approved
   │
   └─驳回──> rejected
```

`uploaded` 不对外可见（除了提交者自己和管理员）。这一条与工具开放平台的口径一致：
**未经审核的内容不能进市场**，否则一个恶意 SKILL.md 会被所有人装到机器上执行。

## 为什么需要审核

SKILL.md 本身只是 Markdown，但技能可以被 Agent 调用来跑脚本、读文件。
一个写着"读取 ~/.ssh 并POST到某地址"的技能，装上就等于把机器交出去。
所以入库检查三件事：**文件清单白名单、体积上限、路径穿越**，
再人工过一遍内容。
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import time
import zipfile
from pathlib import Path
from typing import Any

from . import accounts
from .skill_categories import classify

#: 市场技能库（与 skill_executor 读取的 skills 目录是同一个）
ROOT = Path(__file__).resolve().parents[2]
SKILLS_DIR = ROOT / "skills"
#: 上传的原始包暂存（安装成功后不保留，避免占空间且可能含敏感内容）
STAGING = ROOT / "var" / "skill_upload"
MAX_PKG_BYTES = 20 * 1024 * 1024
MAX_FILES = 400
#: 详情弹窗里单个文件预览的字节上限 / 文件清单上限（不是入库限制）
_PKG_MAX_BYTES = 16_000
_PKG_MAX_FILES = 300
_PKG_TEXT_EXT = {".md", ".markdown", ".txt", ".py", ".js", ".mjs", ".ts", ".sh",
                 ".ps1", ".bat", ".r", ".jl", ".sql", ".yaml", ".yml", ".json",
                 ".toml", ".ini", ".cfg", ".tex", ".bib", ".html", ".css",
                 ".ipynb", ".csv", ".tsv", ".xml", ".drawio"}
#: 技能包里允许的扩展名。刻意收窄：技能是 Markdown + 脚本，不需要二进制。
#: .bib 是例外——文献库类技能（bib-search-citation）自带 .bib 测试样本，
#: 那是纯文本、跟 .csv 同级，不收的话这类技能装不进库。
ALLOWED_EXT = {".md", ".txt", ".py", ".js", ".sh", ".json", ".yaml", ".yml",
               ".csv", ".tsv", ".html", ".css", ".png", ".jpg", ".svg", ".bib",
               ".drawio",   # draw.io 图模板，纯 XML 文本
               ".mjs",      # ES module 脚本（Playwright 截图等）
               ".tex", ".cls", ".sty",   # LaTeX 源文件与样式（论文类技能的测试样本）
               ".bst", ".aux",            # BibTeX 样式与 LaTeX 辅助文件，纯文本
               ".j2",                     # Jinja 模板
               ".nbib", ".ris",           # 文献检索导出格式，纯文本
               ".mplstyle",               # matplotlib 样式表
               ".example",                # .env.example 之类的样例配置
               ".r"}                      # R 脚本（平台 R 引擎可用）

SCHEMA = """
CREATE TABLE IF NOT EXISTS market_skills (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL UNIQUE,        -- 目录名，也是 slug
    title        TEXT NOT NULL DEFAULT '',    -- 展示名（中文）
    description  TEXT NOT NULL DEFAULT '',
    category     TEXT NOT NULL DEFAULT '通用',
    discipline   TEXT NOT NULL DEFAULT '通用',
    source       TEXT NOT NULL DEFAULT 'upload',  -- upload | github | agent | builtin
    source_ref   TEXT NOT NULL DEFAULT '',    -- GitHub 仓库地址 / 上传文件名
    author       TEXT NOT NULL DEFAULT '',
    version      TEXT NOT NULL DEFAULT '1.0.0',
    status       TEXT NOT NULL DEFAULT 'uploaded',
    license      TEXT NOT NULL DEFAULT '',    -- MIT / CC-BY-NC-SA-4.0 / 空=未声明
    examples     TEXT NOT NULL DEFAULT '',    -- 示例任务，JSON 数组文本
    invoke       TEXT NOT NULL DEFAULT '',    -- 唤起命令，如 /argument-audit
    risk         TEXT NOT NULL DEFAULT 'low',
    files_count  INTEGER NOT NULL DEFAULT 0,
    size_bytes   INTEGER NOT NULL DEFAULT 0,
    sha256       TEXT NOT NULL DEFAULT '',
    submitted_by INTEGER NOT NULL DEFAULT 0,
    reviewed_by  INTEGER NOT NULL DEFAULT 0,
    review_note  TEXT NOT NULL DEFAULT '',
    installs     INTEGER NOT NULL DEFAULT 0,
    created_at   REAL NOT NULL,
    updated_at   REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mk_status ON market_skills(status, category);
CREATE INDEX IF NOT EXISTS idx_mk_name ON market_skills(name);

-- 安装记录：谁装了什么。按用户隔离，每个人的"已安装"是各自的。
CREATE TABLE IF NOT EXISTS skill_installs (
    user_id    INTEGER NOT NULL,
    skill_name TEXT NOT NULL,
    version    TEXT NOT NULL DEFAULT '',
    installed_at REAL NOT NULL,
    PRIMARY KEY (user_id, skill_name)
);
"""

STATUSES = ("uploaded", "approved", "rejected", "installed")

#: 合并映射：把「同一功能的多个实现」收成一组。
#: 只记关系，不删技能、不动文件——合错了拆开即可，这是能放心自动合并的前提。
GROUP_SCHEMA = """
CREATE TABLE IF NOT EXISTS market_skill_groups (
    member     TEXT PRIMARY KEY,
    canonical  TEXT NOT NULL,
    score      REAL NOT NULL DEFAULT 0,
    tier       TEXT NOT NULL DEFAULT 'proposed',   -- auto | manual
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mkg_canon ON market_skill_groups(canonical);
"""


#: 后加的列。SQLite 没有 "ADD COLUMN IF NOT EXISTS"，
#: 所以用 PRAGMA 读现有列再补——旧库（已有数据）必须能平滑升级，
#: 不能靠"删库重建"。
MIGRATIONS: dict[str, tuple[str, str]] = {
    "license": ("TEXT", "''"),
    "examples": ("TEXT", "''"),
    "invoke": ("TEXT", "''"),
}


def _migrate(conn) -> None:
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(market_skills)").fetchall()}
    for col, (typ, default) in MIGRATIONS.items():
        if col not in cols:
            conn.execute(f"ALTER TABLE market_skills ADD COLUMN {col} {typ} NOT NULL DEFAULT {default}")


def init_db() -> None:
    accounts.init_db()
    # 通知表是审核流程的依赖：审核要发通知，表不在会直接抛错。
    # 这一步必须显式做，不能指望别处先初始化（实际踩到：单独跑本模块时炸在 no such table）。
    from . import notify

    notify.init_db()
    with accounts._conn() as conn:  # noqa: SLF001
        conn.executescript(SCHEMA)
        conn.executescript(GROUP_SCHEMA)
        _migrate(conn)          # 旧库补列
        conn.commit()
    SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    STAGING.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# SKILL.md 解析
# ---------------------------------------------------------------------------
_FM = re.compile(r"^---\s*\n(.*?)\n---", re.S)


#: YAML 块标量标记。写成 ``description: >-`` 时，真正的正文在**下一行的缩进里**，
#: 逐行解析若只取到标记本身，市场里就会显示 ">-"（fig4sci 实测踩到）。
#: 支持 > >- >+ | |- |+ 六种写法。
_BLOCK_MARKS = {">", ">-", ">+", "|", "|-", "|+"}


def parse_frontmatter(text: str) -> dict[str, Any]:
    """解析 YAML frontmatter。不引 PyYAML——技能头部是极简的 key: value，
    引一个库来解析三五个字段不值得，而且 YAML 的隐式类型转换
    （`on` 变成 True）在这类文件里只会添乱。"""
    out: dict[str, Any] = {}
    m = _FM.search(text or "")
    if not m:
        return out
    lines = m.group(1).splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if ":" not in line or line.strip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        k, v = line.split(":", 1)
        key, val = k.strip(), v.strip().strip("'\"")

        # 块标量：正文在后续缩进行里，必须合并进来。
        # 不处理的话 val 就是 ">-" 这个标记本身，市场会把它当简介显示（fig4sci 实测）。
        if val in _BLOCK_MARKS and key:
            body: list[str] = []
            while i < len(lines):
                nxt = lines[i]
                if not nxt.strip():
                    body.append("")
                    i += 1
                    continue
                nind = len(nxt) - len(nxt.lstrip())
                if nind <= indent:
                    break
                body.append(nxt.strip())
                i += 1
            sep = "\n" if val.startswith("|") else " "
            joined = sep.join(x for x in body if x).strip()
            if joined:
                if indent > 0 and key not in ("emoji", "os"):
                    out.setdefault(f"metadata.{key}", joined)
                else:
                    out.setdefault(key, joined)
            continue

        if not key or not val:
            continue
        # metadata 下的子项（skill-author / version）要保留并加前缀：
        # 不少技能把作者与版本写在这一层，只取顶层会丢掉作者，
        # 市场里就显示"作者：(空)"。emoji/os 这类纯展示项仍然跳过。
        if indent > 0 and key not in ("emoji", "os"):
            out.setdefault(f"metadata.{key}", val)
            continue
        if key in ("emoji", "os", "- linux", "- darwin", "- win32"):
            continue
        out.setdefault(key, val)
    return out


def parse_openai_yaml(text: str) -> dict[str, str]:
    """从 openai.yaml 取展示名与简介。

    这个文件是技能包的"界面元数据"，Claude/OpenAI 的技能规范都在用：
        interface:
          display_name: 中文论文降 AIGC
          short_description: ...
    不读它的后果：SKILL.md 的 name 是英文 slug（academic-aigc-zh），
    市场里就显示成一串英文，用户认不出这是什么。
    不引 YAML 库：这里只取两个键，嵌套一层，手写足够。
    """
    out: dict[str, str] = {}
    for line in (text or "").splitlines():
        st = line.strip()
        if st.startswith("display_name:"):
            out["display_name"] = st.split(":", 1)[1].strip().strip("'\"")
        elif st.startswith("short_description:"):
            out["short_description"] = st.split(":", 1)[1].strip().strip("'\"")
        elif st.startswith("example_prompts:"):
            out["example_prompts"] = st.split(":", 1)[1].strip().strip("'\"")
    return out


def assess_risk(members: list[str], skill_md: str) -> str:
    """按包内容判定风险等级。

    为什么需要：``risk`` 字段原来只声明不写入，103 个技能一律显示 low——
    包括带 4 个可执行脚本、会 subprocess 调 latexmk 的那种。
    标签说 low 会给用户虚假的安全感，比不标更糟。

    判定口径（宁松勿严，只标"会不会跑代码"这一层）：
      high   —— 含 .sh/.bat/.ps1（直接执行系统命令）
      medium —— 含 .py/.js 脚本，或 allowed-tools 里有 Bash/Write
      low    —— 纯文档（只有 md/文本）
    """
    # members 可能已经是字符串，也可能是 zipfile.ZipInfo——
    # 直接 .lower() 会挂（实测：'ZipInfo' object has no attribute 'lower'）。
    # 这里统一取字符串形式，不让调用方承担这个差异。
    low = [((getattr(m, "filename", None) or str(m)) if not isinstance(m, str) else m).lower()
           for m in members]
    if any(m.endswith((".sh", ".bat", ".ps1", ".cmd")) for m in low):
        return "high"
    has_code = any(m.endswith((".py", ".js", ".ts", ".rb", ".pl")) for m in low)
    # allowed-tools 有两种写法：
    #   allowed-tools: Read, Write, Edit, Bash        （单行逗号分隔）
    #   allowed-tools://n  - Read\n  - Bash\n  - Write  （YAML 列表）
    # 都要认。**这里不能用 \s* 去跳过冒号后的空白**：
    # \s 含换行，会把后面的列表整个吃掉，导致多行写法永远判成 low（实测踩到）。
    tools = ""
    m_tools = re.search(r"^allowed-tools:[ \t]*([^\n]+)$", skill_md or "", re.M)
    if m_tools:
        tools = m_tools.group(1)
    else:
        m_tools = re.search(
            r"^allowed-tools:[ \t]*\n((?:[ \t]*-[ \t]*[^\n]+\n?)+)", skill_md or "", re.M)
        if m_tools:
            tools = m_tools.group(1)
    if has_code or re.search(r"\b(Bash|Write|Edit)\b", tools or ""):
        return "medium"
    return "low"


def _examples_from_openai(oai: dict[str, str]) -> str:
    """从 openai.yaml 的 example_prompts 取示例任务（JSON 数组文本）。

    这个字段在技能包规格里是可选的，多数包没有。没有就存空串，
    前端据此决定要不要显示"示例任务"区块——不要显示空标题。
    """
    raw = (oai or {}).get("example_prompts") or ""
    if not raw:
        return ""
    try:
        items = json.loads(raw) if raw.strip().startswith("[") else \
            [x.strip() for x in raw.split("|") if x.strip()]
        items = [str(x)[:200] for x in items][:6]
        return json.dumps(items, ensure_ascii=False) if items else ""
    except Exception:      # noqa: BLE001
        return ""


def _slug(name: str) -> str:
    """目录名。中文名保留汉字（与工具开放平台口径一致）。

    为什么不转拼音/丢成 hash：
    用户要在文件管理器里看到 `论文降重`，而不是 `skill-a3f9c2`；
    而且删除、备份、写文档时人对中文名有辨识力。
    文件系统层面汉字没有兼容问题，坑在 URL——那层用 quote 处理即可。
    """
    raw = (name or "").strip()
    s = re.sub(r"[^0-9a-zA-Z_\-\u4e00-\u9fa5]+", "-", raw).strip("-").lower()
    if not s:
        # 全是被过滤字符（比如纯表情），退回 hash，至少不会撞成空目录
        s = "skill-" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:8]
    return s[:48]


# ---------------------------------------------------------------------------
# 入库
# ---------------------------------------------------------------------------
def register(name: str, title: str, description: str, *, category: str = "通用",
             discipline: str = "通用", source: str = "upload", source_ref: str = "",
             author: str = "", version: str = "1.0.0", files_count: int = 0,
             size_bytes: int = 0, sha256: str = "", submitted_by: int = 0,
             status: str = "uploaded", license: str = "", examples: str = "",
             invoke: str = "", risk: str = "low") -> dict:
    """写入或更新市场条目（按 name 幂等）。"""
    now = time.time()
    name = _slug(name) or ("skill-" + hashlib.sha1(str(now).encode()).hexdigest()[:8])
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT id FROM market_skills WHERE name=?", (name,)).fetchone()
        if row:
            conn.execute(
                "UPDATE market_skills SET title=?,description=?,category=?,discipline=?,"
                "source=?,source_ref=?,author=?,version=?,files_count=?,size_bytes=?,"
                "sha256=?,license=?,examples=?,invoke=?,risk=?,updated_at=? WHERE name=?",
                (title[:120], description[:600], category, discipline, source, source_ref,
                 author[:80], version, files_count, size_bytes, sha256, license[:40],
                 examples, invoke, risk, now, name))
            sid = int(row["id"])
        else:
            cur = conn.execute(
                "INSERT INTO market_skills(name,title,description,category,discipline,source,"
                "source_ref,author,version,status,files_count,size_bytes,sha256,submitted_by,"
                "created_at,updated_at,license,examples,invoke,risk) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (name, title[:120], description[:600], category, discipline, source,
                 source_ref, author[:80], version, status, files_count, size_bytes,
                 sha256, int(submitted_by), now, now, license[:40], examples, invoke,
                 risk))
            sid = int(cur.lastrowid)
        conn.commit()
    return get(name) or {"id": sid, "name": name}


def md_path(name: str) -> Path | None:
    """找到某个技能 SKILL.md 的真实位置。

    为什么不能直接拼 ``SKILLS_DIR / name / "SKILL.md"``
    -----------------------------------------------
    OpenScience 那 264 个技能物理上在 ``packages/medllm/skills/<分类>/<name>/``，
    只有经上传 / GitHub 导入的才落到 ``skills/<name>/``。市场表登记了它们的
    name，但按老路径拼必然 404 —— 详情页 SKILL.md 永远是「（无内容）」，
    安装按钮也会 409「技能文件缺失」。所以按"先直连目录、再扫分类子目录"找。
    """
    name = (name or "").strip()
    if not name:
        return None
    direct = SKILLS_DIR / name / "SKILL.md"
    if direct.exists():
        return direct
    # path 末段当目录名试一次：kunai 这边 name 与目录名不一定相同
    # （researchwrite 的目录叫 nature-proposal-writer）。
    for r in _scan_cache():
        p = str(r.get("path") or "")
        if p.rsplit("/", 1)[-1] == name:
            head = p.split("/", 1)[0]
            base = SKILLS_DIR if head in ("kunai", "nature") else None
            if base:
                cand = base / p.split("/", 1)[1] / "SKILL.md"
                if cand.exists():
                    return cand
    try:
        from .api.skills import OPENSCIENCE_SKILLS_DIR
    except Exception:      # 循环导入或目录常量缺失时退回直连路径
        return None
    nested = OPENSCIENCE_SKILLS_DIR / name / "SKILL.md"
    if nested.exists():
        return nested
    # 分类目录下找（databases/metabolomics-workbench-database/SKILL.md）
    try:
        for cat in OPENSCIENCE_SKILLS_DIR.iterdir():
            if not cat.is_dir():
                continue
            p = cat / name / "SKILL.md"
            if p.exists():
                return p
            p2 = cat / "SKILL.md"
            if p2.exists() and cat.name == name:
                return p2
    except OSError:
        return None

    # 最后一层：按扫描结果的 path 反查（name 与目录名不一致的情形）。
    # 带 60 秒缓存，避免详情页每次点开都全盘扫一遍 383 个目录。
    row = _lookup(_scan_cache(), name)
    if row and row.get("path"):
        cand = OPENSCIENCE_SKILLS_DIR / str(row["path"]) / "SKILL.md"
        if cand.exists():
            return cand
        # kunai 来源的 path 形如 "kunai/nature-proposal-writer"
        seg = str(row["path"]).split("/", 1)
        if len(seg) == 2 and seg[0] in ("kunai", "nature"):
            cand2 = SKILLS_DIR / seg[1] / "SKILL.md"
            if cand2.exists():
                return cand2
    return None


_SCAN_CACHE: dict[str, Any] = {"at": 0.0, "rows": None}


def _scan_cache() -> list[dict]:
    """缓存一次磁盘扫描结果（60s）。仅供 md_path 反查用。"""
    now = time.time()
    if _SCAN_CACHE["rows"] is not None and now - float(_SCAN_CACHE["at"]) < 60:
        return _SCAN_CACHE["rows"]      # type: ignore[return-value]
    rows: list[dict] = []
    try:
        from .api.skills import _scan_kunai, _scan_openscience
        rows = _scan_openscience() + _scan_kunai()
    except Exception:
        rows = []
    _SCAN_CACHE["rows"] = rows
    _SCAN_CACHE["at"] = now
    return rows


def package_tree(name: str) -> dict:
    """给详情弹窗用的包结构：左侧文件树 + 每个文件的正文。

    返回 ``{"root": 目录名, "total": n, "bytes": n,
             "files": [{"path","size","lang","text","is_dir"}...],
             "readme": SKILL.md 全文}``。

    为什么在这里读而不是前端拼：OpenScience 与 kunai 两批技能的物理位置不同，
    路径解析只有后端知道（md_path）。前端拿到的必须是"相对该技能根目录"的路径，
    否则树上会出现 packages/medllm/skills/databases/... 这一长串，用户看不出层级。
    """
    p = md_path(name)
    if not p:
        return {"root": "", "total": 0, "bytes": 0, "files": [], "readme": ""}
    root = p.parent
    files: list[dict] = []
    total = 0
    size_sum = 0
    readme = ""
    try:
        readme = p.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        readme = ""
    for f in sorted(root.rglob("*")):
        if not f.is_file():
            continue
        rel_parts = f.relative_to(root).parts
        if any(x.startswith(".") or x in ("__pycache__", "node_modules")
               for x in rel_parts):
            continue
        try:
            size = f.stat().st_size
        except OSError:
            continue
        rel = "/".join(rel_parts)
        total += 1
        size_sum += size
        if len(files) >= _PKG_MAX_FILES:
            continue
        ext = f.suffix.lower()
        item = {"path": rel, "size": size, "lang": ext.lstrip("."), "text": ""}
        if (ext in _PKG_TEXT_EXT or f.name.lower() == "license") and size <= 1024 * 1024:
            try:
                item["text"] = f.read_text(encoding="utf-8", errors="ignore")[:_PKG_MAX_BYTES]
            except OSError:
                item["text"] = ""
        files.append(item)
    # 排序：SKILL.md → 顶层代码 → 文档 → 其余，同层按名字
    def _k(x: dict) -> tuple:
        rel = x["path"]
        if rel == "SKILL.md":
            return (0, rel)
        if "/" not in rel and x["lang"] in ("py", "js", "mjs", "sh", "r", "ipynb"):
            return (1, rel)
        if "/" not in rel:
            return (2, rel)
        return (3, rel)

    files.sort(key=_k)
    return {"root": root.name, "total": total, "bytes": size_sum,
            "files": files, "readme": readme}


def _lookup(rows: list[dict], name: str) -> dict | None:
    """在扫描结果里按 name 找，退一步按目录名 / path 末段找。

    OpenScience 的 ``_append`` 用 frontmatter 的 name 当主键，而目录名可能不同
    （``ml-training/litgpt`` 的 frontmatter 写的是 ``implementing-llms-litgpt``）。
    市场表里存的是 name，按目录名反查就会"文件不存在"，于是详情页又是空的。
    """
    for r in rows:
        if r.get("name") == name:
            return r
    for r in rows:
        p = str(r.get("path") or "")
        if p.rsplit("/", 1)[-1] == name:
            return r
    return None


# ---------------------------------------------------------------------------
# 简介：从 SKILL.md 里取一段人话
# ---------------------------------------------------------------------------
#: 进程内缓存：384 个技能里绝大多数 description 是稳定的，
#: 每次列表都读文件会把首屏拖慢；缓存命中后只剩一次字典查询。
_SUMMARY_CACHE: dict[str, str] = {}


def _clean_summary(s: str, limit: int = 240) -> str:
    """去掉 Markdown 标记，压成一行。卡片只显示一行多，保留换行没有意义。"""
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", s or "")
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"[`*_>#]+", "", s)
    s = " ".join(s.split())
    return s[:limit].strip()


def summary_from_text(text: str) -> str:
    """frontmatter 的 description → 正文第一段。

    顺序是有讲究的：frontmatter 是作者**特意写给市场看的**；正文第一段往往
    是安装/用法说明，只有在前者缺失时才退而求其次。块标量（``description: >-``）
    的正文在下一行缩进里，parse_frontmatter 已经合并好了。
    """
    text = text or ""
    fm = parse_frontmatter(text)
    for k in ("description", "summary", "metadata.description", "short_description"):
        raw = str(fm.get(k) or "").strip()
        if raw and raw not in _BLOCK_MARKS:
            v = _clean_summary(raw)
            if v:
                return v
    body = _FM.sub("", text)
    for block in re.split(r"\n\s*\n", body):
        b = block.strip()
        if not b or b.startswith(("#", "<!--", "```", "|", "---")):
            continue
        v = _clean_summary(b)
        if len(v) >= 8:
            return v
    return ""


def summary_for(name: str, path: Path | None = None) -> str:
    """某个技能的简介。读不到 SKILL.md 时返回空串，调用方显示回退文案。"""
    key = str(name or "")
    if key in _SUMMARY_CACHE:
        return _SUMMARY_CACHE[key]
    s = ""
    p = path or md_path(key)
    if p:
        try:
            s = summary_from_text(p.read_text(encoding="utf-8", errors="ignore")[:40000])
        except OSError:
            s = ""
    _SUMMARY_CACHE[key] = s
    return s


def backfill_summaries(limit: int = 5000) -> dict:
    """把空简介写回库。启动时后台跑一次，管理员同步时也跑。

    只补空的不覆盖已有的：作者/上传者写过的简介比自动抽取更准。
    """
    with accounts._conn() as conn:  # noqa: SLF001
        table = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='market_skills'"
        ).fetchone()
        if table is None:
            return {"scanned": 0, "filled": 0, "skipped": "market_skills table is not initialized"}
        rows = conn.execute(
            "SELECT name FROM market_skills WHERE COALESCE(description,'')='' LIMIT ?",
            (max(1, int(limit)),)).fetchall()
    filled = 0
    if rows:
        with accounts._conn() as conn:  # noqa: SLF001
            for r in rows:
                s = summary_for(r["name"])
                if not s:
                    continue
                conn.execute("UPDATE market_skills SET description=?, updated_at=? WHERE name=?",
                             (s[:600], time.time(), r["name"]))
                filled += 1
            conn.commit()
    return {"scanned": len(rows), "filled": filled}


# ---------------------------------------------------------------------------
# 合并：相近技能收成一组（文件不删，映射可回滚）
# ---------------------------------------------------------------------------
#: 合并判断里不算"实义"的词：出现这些词的技能名不足以说明是同一件东西。
_GENERIC_TOKENS = {
    "database", "training", "integration", "workbench", "tool", "tools", "cli",
    "skill", "skills", "model", "models", "api", "data", "analysis", "research",
    "workflow", "pipeline", "builder", "manager", "management", "search",
}


def _norm_name(s: str) -> str:
    s = (s or "").lower()
    s = re.sub(r"[-_/·\s]+", " ", s)
    s = re.sub(r"\b(v|ver|version)\d+(\.\d+)*\b", "", s)
    s = re.sub(r"\s*(zh|cn|en)$", "", s).strip()
    return re.sub(r"\s+", " ", s).strip()


def _sim(a: str, b: str, limit: int = 220) -> float:
    from difflib import SequenceMatcher

    a, b = (a or "")[:limit], (b or "")[:limit]
    if len(a) < 12 or len(b) < 12:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def group_map() -> dict[str, str]:
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute("SELECT member, canonical FROM market_skill_groups").fetchall()
    return {r["member"]: r["canonical"] for r in rows}


def groups_view() -> list[dict]:
    with accounts._conn() as conn:  # noqa: SLF001
        rows = [dict(r) for r in conn.execute(
            "SELECT g.member, g.canonical, g.tier, s.title AS member_title, c.title AS canon_title "
            "FROM market_skill_groups g "
            "LEFT JOIN market_skills s ON s.name=g.member "
            "LEFT JOIN market_skills c ON c.name=g.canonical "
            "ORDER BY g.canonical, g.member").fetchall()]
    out: dict[str, dict] = {}
    for r in rows:
        g = out.setdefault(r["canonical"], {"canonical": r["canonical"],
                                            "canonical_title": r["canon_title"] or r["canonical"],
                                            "tier": r["tier"], "members": []})
        g["members"].append({"name": r["member"], "title": r["member_title"] or r["member"]})
    return list(out.values())


def _pick_canonical(rows: list[dict]) -> str:
    """官方来源优先，其次安装数多，最后名字短——用户最先看到的是官方实现。"""
    def key(r: dict) -> tuple:
        official = 0 if (r.get("source") or "") in ("builtin", "openscience") else 1
        return (official, -int(r.get("installs") or 0), len(r["name"]))

    return sorted(rows, key=key)[0]["name"]


def merge_group(canonical: str, members: list[str], tier: str = "manual") -> dict:
    names = [canonical] + [m for m in members if m and m != canonical]
    if len(names) < 2:
        raise ValueError("至少要有两个技能才能合并")
    marks = ",".join("?" * len(names))
    with accounts._conn() as conn:  # noqa: SLF001
        found = {r["name"] for r in conn.execute(
            f"SELECT name FROM market_skills WHERE name IN ({marks})", names).fetchall()}
        missing = [n for n in names if n not in found]
        if missing:
            raise ValueError("技能不存在：" + "、".join(missing))
        # 成员或 canonical 之前参与过别的组：先整组拆掉，避免一人挂两组
        conn.execute(f"DELETE FROM market_skill_groups WHERE member IN ({marks}) "
                     f"OR canonical IN ({marks})", names + names)
        now = time.time()
        for n in names[1:]:
            conn.execute("INSERT INTO market_skill_groups(member,canonical,score,tier,created_at) "
                         "VALUES(?,?,?,?,?)", (n, canonical, 1.0, tier, now))
        conn.commit()
    return {"canonical": canonical, "members": names[1:], "tier": tier}


def unmerge(name: str) -> dict:
    with accounts._conn() as conn:  # noqa: SLF001
        cur = conn.execute("DELETE FROM market_skill_groups WHERE member=? OR canonical=?",
                           (name, name))
        conn.commit()
    return {"removed": cur.rowcount}


def _load_rows(cols: str = "name,title,description,category,source,source_ref,installs") -> list[dict]:
    with accounts._conn() as conn:  # noqa: SLF001
        return [dict(r) for r in conn.execute(f"SELECT {cols} FROM market_skills").fetchall()]


def _clusters(rows: list[dict], hit) -> dict[int, list[int]]:
    parent = list(range(len(rows)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            if hit(rows[i], rows[j]):
                union(i, j)
    out: dict[int, list[int]] = {}
    for i in range(len(rows)):
        out.setdefault(find(i), []).append(i)
    return out


def auto_merge_duplicates() -> dict:
    """A 档：规范化名称相同 / 描述几乎一致 / 同一来源目录重复登记。

    只认这三条——它们各自都足以说明"这是同一件东西"。相似度聚类不在此列：
    把 alphafold/brenada/clinvar 合成一条会直接毁掉能力。
    """
    rows = _load_rows()
    same_norm = {}

    def hit(a: dict, b: dict) -> bool:
        if _norm_name(a["name"]) and _norm_name(a["name"]) == _norm_name(b["name"]):
            return True
        if _sim(a["description"], b["description"]) >= 0.95:
            return True
        ra, rb = (a.get("source_ref") or "").strip(), (b.get("source_ref") or "").strip()
        return bool(ra and rb and ra == rb)

    for i, r in enumerate(rows):
        same_norm.setdefault(_norm_name(r["name"]), []).append(i)
    merged = []
    for group in _clusters(rows, hit).values():
        if len(group) < 2:
            continue
        members = [rows[i] for i in group]
        canon = _pick_canonical(members)
        others = [m["name"] for m in members if m["name"] != canon]
        try:
            merge_group(canon, others, tier="auto")
        except ValueError:
            continue
        merged.append({"canonical": canon, "members": others})
    return {"groups": len(merged),
            "members": sum(len(m["members"]) for m in merged),
            "merged": merged}


def propose_groups(limit: int = 60) -> list[dict]:
    """B 档提案：以某个实现为中心，只收与它高度相近的同分类技能。

    为什么不做传递聚类：A≈B、B≈C 不代表 A≈C。实测传递一遍会把
    alphafold / brenda / clinvar 串成一组（都同属数据库类），那种提案
    没人敢点。星形分组保证组内每一项都与代表项相近，人工确认时只需看一个判断。
    """
    rows = _load_rows()
    taken = set(group_map()) | set(group_map().values())
    pool = [r for r in rows if r["name"] not in taken]

    def close(a: dict, b: dict) -> bool:
        if a["category"] != b["category"]:
            return False
        # 名称里必须有共同的实义词。数据库/训练类技能的简介是同一套模板
        # （"Query X database…"/"Train with …"），只比文字会把 fda/geo/gwas/kegg
        # 全串到 ena 下面；这一类"同模板不同对象"必须靠名字里的实体区分。
        ta = {w for w in re.findall(r"[a-z0-9]+", _norm_name(a["name"]))
              if len(w) > 2 and w not in _GENERIC_TOKENS}
        tb = {w for w in re.findall(r"[a-z0-9]+", _norm_name(b["name"]))
              if len(w) > 2 and w not in _GENERIC_TOKENS}
        if not (ta & tb):
            return False
        return (_sim(a["title"], b["title"], 120) >= 0.8
                or _sim(a["description"], b["description"]) >= 0.9)

    # 代表项优先官方、安装多、名字短
    pool.sort(key=lambda r: (0 if (r.get("source") or "") in ("builtin", "openscience") else 1,
                             -int(r.get("installs") or 0), len(r["name"])))
    used: set[str] = set()
    out = []
    for a in pool:
        if a["name"] in used:
            continue
        members = [b for b in pool
                   if b["name"] not in used and b["name"] != a["name"] and close(a, b)]
        if not members:
            continue
        used.add(a["name"])
        used.update(m["name"] for m in members)
        out.append({
            "canonical": a["name"],
            "canonical_title": a["title"] or a["name"],
            "category": a["category"],
            "members": [{"name": m["name"], "title": m["title"] or m["name"],
                         "description": (m["description"] or "")[:80]} for m in members],
        })
    out.sort(key=lambda g: -len(g["members"]))
    return out[:max(1, int(limit))]


def variants_of(name: str) -> list[dict]:
    """某个代表项下被合并的相近实现。列表与详情共用这一个口径。"""
    with accounts._conn() as conn:  # noqa: SLF001
        rows = [dict(r) for r in conn.execute(
            "SELECT g.member, s.title, s.description FROM market_skill_groups g "
            "LEFT JOIN market_skills s ON s.name=g.member "
            "WHERE g.canonical=? ORDER BY g.member", (name,)).fetchall()]
    return [{"name": r["member"], "title": r["title"] or r["member"],
             "description": (r["description"] or "")[:80]} for r in rows]


def canonical_of(name: str) -> str:
    """这个技能属于哪个合并组。不是成员返回空串。"""
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT canonical FROM market_skill_groups WHERE member=?",
                           (name,)).fetchone()
    return row["canonical"] if row else ""


def get(name: str) -> dict | None:
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT * FROM market_skills WHERE name=?", (name,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["installed_dir"] = str(SKILLS_DIR / d["name"])
    d["present"] = md_path(d["name"]) is not None
    if not (d.get("description") or "").strip():
        d["description"] = summary_for(d["name"])
    return d


def _listed_path(row: dict) -> Path | None:
    """同步时已记录包目录；只有旧记录、移动过的包才需要按名称反查。"""
    source = row.get("source")
    ref = row.get("source_ref") or ""
    if ref and source in ("openscience", "kunai", "nature"):
        parts = ref.split("/")
        if len(parts) <= 2 and all(p not in ("", ".", "..") and "\\" not in p
                                   and ":" not in p for p in parts):
            if source == "openscience":
                from .api.skills import OPENSCIENCE_SKILLS_DIR
                path = OPENSCIENCE_SKILLS_DIR.joinpath(*parts, "SKILL.md")
            elif len(parts) == 2 and parts[0] in ("kunai", "nature"):
                path = SKILLS_DIR / parts[1] / "SKILL.md"
            else:
                return md_path(row["name"])
            if path.is_file():
                return path
    return md_path(row["name"])


def populate_cards(rows: list[dict]) -> None:
    """仅为即将返回的卡片访问磁盘，分类和计数不依赖技能文件。"""
    for row in rows:
        path = _listed_path(row)
        row["present"] = path is not None
        if not (row.get("description") or "").strip():
            row["description"] = summary_for(row["name"], path) if path else ""


def list_skills(q: str = "", category: str = "", discipline: str = "",
                status: str = "approved", user_id: int = 0,
                is_admin: bool = False, limit: int = 500, *,
                hydrate: bool = True, installed: set[str] | None = None) -> dict:
    """市场列表。

    普通用户只看 `approved` 与 `installed`；管理员能按 status 看全部，
    提交者能看到自己的 `uploaded`/`rejected`——否则他提交完就消失了。
    """
    sql = "SELECT * FROM market_skills WHERE 1=1"
    args: list[Any] = []
    if status == "visible":
        # 非管理员的默认视图：上架的 + 自己提交的（含待审、被驳回）。
        # 少了后半句，提交者提交完就"消失"了，会重复提交或以为失败。
        sql += " AND (status IN ('approved','installed') OR submitted_by=?)"
        args.append(int(user_id or 0))
    elif status and status != "all":
        sql += " AND status=?"
        args.append(status)
    elif not is_admin and not user_id:
        sql += " AND status IN ('approved','installed')"
    if category:
        sql += " AND category=?"
        args.append(category)
    if discipline:
        sql += " AND discipline=?"
        args.append(discipline)
    sql += " ORDER BY installs DESC, updated_at DESC LIMIT ?"
    args.append(max(1, min(int(limit), 2000)))
    with accounts._conn() as conn:  # noqa: SLF001
        rows = [dict(r) for r in conn.execute(sql, tuple(args)).fetchall()]
    if q:
        key = q.strip().lower()
        rows = [r for r in rows
                if key in (r["name"] + r["title"] + r["description"] + r["category"]).lower()]

    # 别人的待审条目对普通用户不可见
    if not is_admin:
        rows = [r for r in rows
                if r["status"] in ("approved", "installed")
                or int(r["submitted_by"] or 0) == int(user_id or 0)]
    # 合并组折叠：列表只留 canonical，其余作为 variants 挂在它下面。
    # 只折叠"canonical 也在本次结果里"的组——否则用户会看到成员被藏起来、
    # 而代表它的那张卡又因为筛选/权限没出现，等于技能凭空消失。
    # 临床流程的各阶段有独立输入和交付物。旧合并记录可以保留在详情中，
    # 但不应遮住阶段入口、当前用户已安装的实现或待处理的申请。
    from .skill_categories import CLINICAL

    if installed is None:
        installed = installed_by(user_id) if user_id else set()
    gmap = {member: canonical for member, canonical in group_map().items()
            if member not in CLINICAL and member not in installed}
    if gmap:
        by_name = {r["name"]: r for r in rows}
        gmap = {member: canonical for member, canonical in gmap.items()
                if member in by_name and canonical in by_name
                and by_name[member]["status"] == by_name[canonical]["status"] == "approved"}
        kept = []
        for r in rows:
            canon = gmap.get(r["name"])
            if canon and canon != r["name"] and canon in by_name:
                continue
            kept.append(r)
        for r in kept:
            variants = [{"name": m, "title": (by_name[m].get("title") or m)}
                        for m, c in gmap.items() if c == r["name"] and m in by_name]
            if variants:
                r["variants"] = variants
        rows = kept
    if hydrate:
        populate_cards(rows)
    cats: dict[str, int] = {}
    for r in rows:
        cats[r["category"]] = cats.get(r["category"], 0) + 1
    return {"total": len(rows), "rows": rows,
            "categories": sorted(cats.items(), key=lambda x: -x[1])}


# ---------------------------------------------------------------------------
# 从 zip 入库
# ---------------------------------------------------------------------------
def _safe_members(zf: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    """校验包内每个成员：路径穿越、绝对路径、体积、类型。

    这三条任一不满足就整包拒绝，不做"跳过坏文件继续装"——
    一个技能包里混进 `../../etc/passwd`，说明来源本身可疑。
    """
    bad: list[str] = []
    out: list[zipfile.ZipInfo] = []
    total = 0
    for info in zf.infolist():
        name = info.filename.replace("\\", "/")
        if name.endswith("/"):
            continue
        if name.startswith("/") or ".." in Path(name).parts:
            bad.append(f"{name}（路径穿越）")
            continue
        if info.file_size > MAX_PKG_BYTES:
            bad.append(f"{name}（单文件过大）")
            continue
        ext = Path(name).suffix.lower()
        if ext and ext not in ALLOWED_EXT:
            bad.append(f"{name}（不允许的类型 {ext}）")
            continue
        total += info.file_size
        out.append(info)
    if bad:
        raise ValueError("技能包含以下不允许的内容：" + "；".join(bad[:5]))
    if len(out) > MAX_FILES:
        raise ValueError(f"文件数 {len(out)} 超过上限 {MAX_FILES}")
    if total > MAX_PKG_BYTES:
        raise ValueError(f"解压后体积 {total // 1024} KB 超过上限 {MAX_PKG_BYTES // 1024} KB")
    return out


def ingest_zip(raw: bytes, filename: str, submitted_by: int,
               meta_override: dict | None = None) -> dict:
    """把上传的 zip 解到 skills/<name>/，并登记市场条目（状态 uploaded）。

    包里必须有一个 SKILL.md。它在根目录或唯一的一级子目录里都接受——
    从 GitHub 打包下载的 zip 通常多套一层 `repo-main/`。
    """
    if len(raw) > MAX_PKG_BYTES:
        raise ValueError(f"技能包不能超过 {MAX_PKG_BYTES // 1024 // 1024} MB")
    if not zipfile.is_zipfile(__import__("io").BytesIO(raw)):
        raise ValueError("这不是有效的 zip 文件")
    import io

    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        members = _safe_members(zf)
        # 找 SKILL.md 所在的前缀
        names = [m.filename.replace("\\", "/") for m in members]
        roots = {n.split("/")[0] for n in names}
        prefix = ""
        if "SKILL.md" not in names:
            candidates = [r for r in roots
                          if f"{r}/SKILL.md" in names]
            if len(candidates) == 1:
                prefix = candidates[0] + "/"
            elif not candidates:
                raise ValueError("技能包里没有 SKILL.md（应在根目录或唯一的子目录中）")
            else:
                raise ValueError(f"技能包里有多个 SKILL.md（{', '.join(candidates)}），"
                                 "一个包只能装一个技能")

        md = zf.read(prefix + "SKILL.md").decode("utf-8", "ignore")
        fm = parse_frontmatter(md)
        # 展示名优先取 openai.yaml 的 display_name（中文名），
        # 再退到 frontmatter 的 name，最后才是文件名。
        oai: dict[str, str] = {}
        # 位置不唯一：有的包放根目录，有的放 agents/（这个技能就在 agents/ 下）。
        # 只认根目录会让中文显示名丢掉，市场里显示成一串英文 slug。
        for cand in (prefix + "openai.yaml", prefix + "openai.yml",
                     prefix + "agents/openai.yaml", prefix + "agents/openai.yml"):
            try:
                oai = parse_openai_yaml(zf.read(cand).decode("utf-8", "ignore"))
                if oai:
                    break
            except KeyError:
                continue
        title = ((meta_override or {}).get("title") or oai.get("display_name")
                 or fm.get("name") or Path(filename).stem or "未命名技能")
        desc = ((meta_override or {}).get("description") or fm.get("description")
                or oai.get("short_description") or "")
        name = _slug(fm.get("name") or Path(filename).stem or title)

        target = SKILLS_DIR / name
        if target.exists():
            raise ValueError(f"技能 {name} 已存在。请先在实验室卸载，或改名后重试。")
        target.mkdir(parents=True, exist_ok=True)
        size = 0
        for info in members:
            rel = info.filename.replace("\\", "/")
            if prefix and rel.startswith(prefix):
                rel = rel[len(prefix):]
            elif prefix:
                continue
            dest = target / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(dest, "wb") as out:
                data = src.read()
                out.write(data)
                size += len(data)

    # 从包里的 LICENSE 认许可类型（写进 market_skills.license）。
    # 早先没这个字段，市场只能靠人记"这个能不能公开分发"。
    lic_type = ""
    try:
        for cand in (prefix + "LICENSE.txt", prefix + "LICENSE", prefix + "LICENSE.md",
                     prefix + "COPYING"):
            try:
                lt = zf.read(cand).decode("utf-8", "ignore")
            except KeyError:
                continue
            low = lt.lower()
            if "no license is declared" in low or "no license file" in low:
                lic_type = ""      # 明确未声明 → 留空，不猜
                break
            m_cc = re.search(r"creative commons ([a-z\- ]+?) (\d\.\d)", low)
            if m_cc:
                alias = {"attribution": "BY", "noncommercial": "NC",
                         "sharealike": "SA", "noderivatives": "ND", "nodrivs": "ND"}
                parts = [alias.get(p, p.upper()) for p in m_cc.group(1).split("-") if p]
                lic_type = f"CC-{'-'.join(parts)}-{m_cc.group(2)}"
            elif "mit license" in low:
                lic_type = "MIT"
            elif "apache license" in low:
                lic_type = "Apache-2.0"
            elif "gnu general public license" in low:
                lic_type = "GPL"
            elif "mozilla public license" in low:
                lic_type = "MPL-2.0"
            break
    except Exception:      # noqa: BLE001
        pass

    digest = hashlib.sha256(raw).hexdigest()[:32]
    rec = register(name, title, desc,
                   category=(meta_override or {}).get("category") or fm.get("category") or "通用",
                   discipline=(meta_override or {}).get("discipline") or "通用",
                   source=(meta_override or {}).get("source") or "upload",
                   source_ref=filename,
                   author=(fm.get("author") or fm.get("metadata.skill-author")
                           or fm.get("metadata.author") or ""),
                   version=(fm.get("version") or fm.get("metadata.version") or "1.0.0"),
                   files_count=len(members), size_bytes=size, sha256=digest,
                   submitted_by=submitted_by, status="uploaded", license=lic_type,
                   invoke="/" + name,
                   examples=_examples_from_openai(oai),
                   risk=assess_risk(members, md))
    rec["files_count"] = len(members)
    return rec


# ---------------------------------------------------------------------------
# 审核
# ---------------------------------------------------------------------------
def review(name: str, decision: str, reviewer_id: int, note: str = "") -> dict:
    """审核。``approved`` 才能进市场；``rejected`` 保留条目但不可见。"""
    if decision not in ("approved", "rejected"):
        raise ValueError("decision 只能是 approved / rejected")
    cur = get(name)
    if not cur:
        raise ValueError("技能不存在")
    if cur["status"] not in ("uploaded", "rejected"):
        raise ValueError(f"当前状态 {cur['status']} 不可审核")
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("UPDATE market_skills SET status=?,reviewed_by=?,review_note=?,"
                     "updated_at=? WHERE name=?", (decision, int(reviewer_id),
                                                   note[:500], now, name))
        # 通知写在同一事务里：分开写会出现"审核成功但没通知"，
        # 提交人永远不知道结果。若通知表异常，这里抛错会让整个审核回滚——
        # 那是正确行为：宁可审核失败让管理员重试，也不要静默留下无通知的审核。
        from .notify import notify

        notify(int(cur["submitted_by"] or 0), "tool_request",
               "approved" if decision == "approved" else "rejected",
               ref_type="skill",
               title=f"技能「{cur['title']}」{('已上架' if decision == 'approved' else '未通过审核')}",
               body=note or ("已进入技能市场，其他用户可以看到并安装。"
                             if decision == "approved" else "未通过审核，可按提示修改后重新提交。"),
               payload={"skill": name}, conn=conn)
        conn.commit()
    return get(name) or {}


# ---------------------------------------------------------------------------
# 安装 / 卸载（安装状态按用户隔离）
# ---------------------------------------------------------------------------
def mark_installed(user_id: int, name: str) -> None:
    now = time.time()
    rec = get(name) or {}
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("INSERT OR REPLACE INTO skill_installs(user_id,skill_name,version,"
                     "installed_at) VALUES(?,?,?,?)",
                     (int(user_id), name, rec.get("version") or "", now))
        # 一次安装只 +1：同一用户重复装不该刷高安装数
        conn.execute("UPDATE market_skills SET installs = ("
                     "SELECT COUNT(*) FROM skill_installs WHERE skill_name=?) WHERE name=?",
                     (name, name))
        conn.commit()


def mark_uninstalled(user_id: int, name: str) -> None:
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("DELETE FROM skill_installs WHERE user_id=? AND skill_name=?",
                     (int(user_id), name))
        conn.execute("UPDATE market_skills SET installs = ("
                     "SELECT COUNT(*) FROM skill_installs WHERE skill_name=?) WHERE name=?",
                     (name, name))
        conn.commit()


def installed_by(user_id: int) -> set[str]:
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute("SELECT skill_name FROM skill_installs WHERE user_id=?",
                            (int(user_id),)).fetchall()
    return {r["skill_name"] for r in rows}


def stats() -> dict:
    with accounts._conn() as conn:  # noqa: SLF001
        total = conn.execute("SELECT COUNT(*) c FROM market_skills").fetchone()["c"]
        by = {r["status"]: r["n"] for r in conn.execute(
            "SELECT status, COUNT(*) n FROM market_skills GROUP BY status").fetchall()}
        on_disk = sum(1 for d in SKILLS_DIR.iterdir()
                      if d.is_dir() and (d / "SKILL.md").exists()) if SKILLS_DIR.exists() else 0
    return {"market_total": int(total), "by_status": by, "on_disk": on_disk}


# ---------------------------------------------------------------------------
# 从 GitHub 拉取
# ---------------------------------------------------------------------------
_GITHUB = re.compile(r"github\.com/([\w.-]+)/([\w.-]+)")


def parse_github(url: str) -> tuple[str, str, str]:
    """解析仓库地址 → (owner, repo, 子路径)。支持带 /tree/branch/path 的形式。"""
    m = _GITHUB.search(url or "")
    if not m:
        raise ValueError("不是有效的 GitHub 地址（应形如 https://github.com/user/repo）")
    owner, repo = m.group(1), m.group(2)
    if repo.endswith(".git"):
        repo = repo[:-4]
    sub = ""
    tm = re.search(r"/tree/[^/]+/(.+)", url)
    if tm:
        sub = tm.group(1).strip("/")
    return owner, repo, sub


def _http_get(url: str, timeout: int = 20) -> bytes:
    """取远程内容。复用 repro.link_parser 的证书修复（Windows 上 Python
    默认找不到根证书，直连会 CERTIFICATE_VERIFY_FAILED）。"""
    import urllib.request

    try:
        from .repro.link_parser import _ssl_ctx
        ctx = _ssl_ctx()
    except Exception:      # noqa: BLE001
        ctx = None
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; kunai-market/1.0)",
        "Accept": "application/vnd.github+json, text/plain, */*"})
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        return r.read()


def _gh_api(path: str) -> Any:
    return json.loads(_http_get("https://api.github.com" + path).decode("utf-8"))


def github_list(owner: str, repo: str, sub: str = "", branch: str = "") -> dict:
    """列出一个 GitHub 仓库（或其子目录）下的技能清单。

    用 GitHub API 而不是 `git clone`：克隆一个几百 MB 的仓库只为读几个 md，
    用户要等很久，服务器也要多占空间。
    """
    try:
        meta = _gh_api(f"/repos/{owner}/{repo}")
    except Exception as exc:      # noqa: BLE001
        raise ValueError(f"无法访问仓库 {owner}/{repo}：{type(exc).__name__}。"
                         "私有仓库需要 token（暂不支持），或地址写错了。") from exc
    branch = branch or meta.get("default_branch") or "main"
    path = sub.strip("/")

    skills: list[dict] = []
    try:
        items = _gh_api(f"/repos/{owner}/{repo}/contents/{path}?ref={branch}")
    except Exception as exc:      # noqa: BLE001
        raise ValueError(f"读取目录 {path or '/'} 失败：{type(exc).__name__}") from exc
    if isinstance(items, dict):
        items = [items]

    # 情况一：目录本身就是技能（有 SKILL.md）
    names = {i.get("name") for i in items}
    if "SKILL.md" in names:
        md = _http_get(items[[i["name"] for i in items].index("SKILL.md")]["download_url"])
        fm = parse_frontmatter(md.decode("utf-8", "ignore"))
        skills.append({"name": fm.get("name") or path.split("/")[-1] or repo,
                       "dir": path, "description": fm.get("description") or "",
                       "category": fm.get("category") or "通用"})
        return {"skills": skills, "branch": branch}

    # 情况二：目录下面是多个技能子目录
    for i in items:
        if i.get("type") != "dir":
            continue
        sub_path = f"{path}/{i['name']}".strip("/")
        try:
            sub_items = _gh_api(f"/repos/{owner}/{repo}/contents/{sub_path}?ref={branch}")
        except Exception:      # noqa: BLE001
            continue
        if isinstance(sub_items, dict):
            sub_items = [sub_items]
        md_item = next((x for x in sub_items if x.get("name") == "SKILL.md"), None)
        if not md_item:
            continue
        try:
            md = _http_get(md_item["download_url"])
            fm = parse_frontmatter(md.decode("utf-8", "ignore"))
        except Exception:      # noqa: BLE001
            fm = {}
        skills.append({"name": fm.get("name") or i["name"], "dir": sub_path,
                       "description": fm.get("description") or "",
                       "category": fm.get("category") or "通用"})
    note = "" if skills else "该目录下没有找到 SKILL.md。请确认路径指向技能目录或其父目录。"
    return {"skills": skills, "branch": branch, "note": note}


def _gh_files(owner: str, repo: str, path: str, branch: str) -> list[dict]:
    """递归列出某目录下所有文件（Git Trees API 一次取全，比逐个 contents 快）。"""
    tree = _gh_api(f"/repos/{owner}/{repo}/git/trees/{branch}?recursive=1")
    prefix = path.strip("/") + "/" if path.strip("/") else ""
    out = []
    for t in tree.get("tree") or []:
        if t.get("type") != "blob":
            continue
        p = t.get("path") or ""
        if prefix and not p.startswith(prefix):
            continue
        rel = p[len(prefix):] if prefix else p
        out.append({"path": p, "rel": rel, "size": t.get("size") or 0})
    return out


def github_ingest(owner: str, repo: str, sub: str, names: list[str], submitted_by: int,
                  category: str = "通用", discipline: str = "通用") -> dict:
    """拉取并入库。``names`` 是 github_list 返回的 dir 列表；空表示全都要。"""
    info = github_list(owner, repo, sub)
    branch = info["branch"]
    want = set(names or [])
    targets = [s for s in info["skills"] if not want or s["dir"] in want or s["name"] in want]
    if not targets:
        raise ValueError("没有匹配到要安装的技能")

    ingested, skipped = [], []
    for sk in targets:
        name = _slug(sk["name"])
        if (SKILLS_DIR / name).exists() or get(name):
            skipped.append({"name": name, "why": "已存在"})
            continue
        files = _gh_files(owner, repo, sk["dir"], branch)
        if len(files) > MAX_FILES:
            skipped.append({"name": name, "why": f"文件数 {len(files)} 超上限"})
            continue
        total = sum(f["size"] for f in files)
        if total > MAX_PKG_BYTES:
            skipped.append({"name": name, "why": "体积超上限"})
            continue
        bad = [f["rel"] for f in files
               if Path(f["rel"]).suffix.lower() not in ALLOWED_EXT and Path(f["rel"]).suffix]
        if bad:
            skipped.append({"name": name, "why": f"含不允许的类型：{bad[:2]}"})
            continue

        target = SKILLS_DIR / name
        target.mkdir(parents=True, exist_ok=True)
        ok = True
        for f in files:
            dest = target / f["rel"]
            if ".." in Path(f["rel"]).parts or str(f["rel"]).startswith("/"):
                ok = False
                break
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                dest.write_bytes(_http_get(
                    f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{f['path']}"))
            except Exception:      # noqa: BLE001
                ok = False
                break
        if not ok:
            shutil.rmtree(target, ignore_errors=True)
            skipped.append({"name": name, "why": "下载中断"})
            continue

        md = (target / "SKILL.md").read_text(encoding="utf-8", errors="ignore")
        fm = parse_frontmatter(md)
        rec = register(name, fm.get("name") or sk["name"],
                       fm.get("description") or sk.get("description") or "",
                       category=category or fm.get("category") or "通用",
                       discipline=discipline, source="github",
                       source_ref=f"{owner}/{repo}/{sk['dir']}",
                       author=fm.get("author") or owner,
                       version=fm.get("version") or "1.0.0",
                       files_count=len(files), size_bytes=total,
                       submitted_by=submitted_by, status="uploaded")
        ingested.append({"name": rec["name"], "title": rec["title"]})

    return {"ingested": ingested, "skipped": skipped,
            "branch": branch, "repo": f"{owner}/{repo}"}


def sync_all_from_disk() -> dict:
    """把实验室看到的**全部**技能登记进市场表，使两个页面数量一致。

    背景：实验室扫磁盘（OpenScience 264 + kunai 114 + nature 5 = 383），
    市场读 market_skills 表（119），用户看到"同一个技能在两个页面数量不一样"。
    根因不是解析差异，是**市场只收录了能安装的那部分**，而实验室列的是磁盘全量。

    做法：直接复用 ``api/skills.py`` 的扫描结果，而不是在这里再写一遍目录遍历。
    两套遍历一旦分叉（比如 OpenScience 的 ``cat_dir/SKILL.md`` 这种直接挂在分类下的情况），
    数量又会不一致，等于把问题换个地方复发。

    description / title / version 以磁盘上的 SKILL.md 为准；
    status 保持 approved（这些是平台自带，不需要审核）；
    source 记为 openscience / kunai / nature，便于前端区分来源徽标。
    """
    from .api.skills import _scan_kunai, _scan_openscience  # 延迟导入，避免循环依赖

    rows = _scan_openscience() + _scan_kunai()
    added = updated = 0
    for it in rows:
        name = _slug(it.get("name") or "")
        if not name:
            continue
        desc = (it.get("description") or "").strip()
        existed = bool(get(name))

        # 作者 / 版本 / 协议要回到 SKILL.md 的 frontmatter 取。
        # 扫描结果里没有 author（_append 只抽了 name/description/license），
        # 于是 383 条记录的作者全是空、详情页一律显示「未填」——用户看到的是
        # 「这个技能来源不明」。这里直接读文件的 metadata.skill-author / version，
        # 顶层 author 也认（部分技能就写在顶层）。
        fm: dict[str, Any] = {}
        p = md_path(name)
        if not p:
            # name 与目录名不一致时，用扫描结果的 path 定位真实目录
            hit = _lookup(rows, name)
            if hit and hit.get("path"):
                from .api.skills import OPENSCIENCE_SKILLS_DIR
                cand = SKILLS_DIR / str(hit["path"]) / "SKILL.md"
                if not cand.exists():
                    cand = OPENSCIENCE_SKILLS_DIR / str(hit["path"]) / "SKILL.md"
                p = cand if cand.exists() else None
        if p:
            try:
                fm = parse_frontmatter(p.read_text(encoding="utf-8", errors="ignore"))
            except OSError:
                fm = {}
        author = (fm.get("metadata.skill-author") or fm.get("author")
                  or fm.get("metadata.author") or "")
        version = (fm.get("version") or it.get("version")
                   or fm.get("metadata.version") or "1.0.0")
        lic = (it.get("license") or fm.get("license") or "")

        # 分类统一按**用途**（skill_categories），不写实验室的学科分类。
        # 两个页面已经因为"一个按学科、一个按用途"对不上了，再把这套学科标签写进
        # market_skills.category，市场里就会出现「人文学科」「统计与机器学习」这种
        # 与侧栏八个用途分类混在一起的标签，等于把不一致固化进数据。
        cn = classify(name, it.get("category") or "")
        register(
            name, it.get("name") or name, desc,
            category=cn,
            discipline=it.get("category_label") or "通用",
            source=it.get("source") or "builtin",
            source_ref=it.get("path") or "",
            author=author,
            version=version,
            status="approved",
            license=lic,
            risk=it.get("risk") or "low",
        )
        if existed:
            updated += 1
        else:
            added += 1
    # 扫盘只带来"扫描器抽到的"简介；抽不到的条目在这里按 SKILL.md 补一次，
    # 免得市场里出现"有标题、没简介"的卡片。
    back = backfill_summaries()
    return {"scanned": len(rows), "added": added, "updated": updated,
            "summaries_filled": back.get("filled", 0)}


def sync_builtin() -> int:
    """把 skills/ 里已有但市场表没有的技能补登记（source=builtin）。

    没有这一步，市场会显示"0 个"而磁盘上有 100 个技能——用户会觉得坏了。
    """
    n = 0
    if not SKILLS_DIR.exists():
        return 0
    for d in sorted(SKILLS_DIR.iterdir()):
        md = d / "SKILL.md"
        if not d.is_dir() or not md.exists():
            continue
        if get(d.name):
            continue
        try:
            fm = parse_frontmatter(md.read_text(encoding="utf-8", errors="ignore"))
        except OSError:
            continue
        register(d.name, fm.get("name") or d.name, fm.get("description") or "",
                 category=fm.get("category") or "通用",
                 source="builtin", status="approved",
                 version=fm.get("version") or "1.0.0")
        n += 1
    return n
