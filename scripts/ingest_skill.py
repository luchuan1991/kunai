"""从下载夹一键装技能：自动识别 → 打包 → 入库 → 可选清理。

## 你要的用法

    python scripts/ingest_skill.py            # 看一眼下载夹里有什么
    python scripts/ingest_skill.py --all      # 全部装进去
    python scripts/ingest_skill.py --clean    # 装完删掉源文件

## 为什么不能"按文件名猜"

下载夹里的文件是平铺的，而且会混进完全无关的东西：
PDF 论文、exe 安装包、docx、别的技能的同名文件（`LICENSE.txt`、`SKILL.md`、`NOTICE`）。
所以识别必须靠**内容**：

1. **先找 SKILL.md**——一个技能包的定义就是"有一个 SKILL.md"。
   下载夹里可能有多个 SKILL.md（不同技能混在一起），用**修改时间窗口**分组：
   同一批下载的文件时间戳相差通常在几分钟内，而 PDF 和安装包是几天前的。
2. **确定这个 SKILL.md 的成员边界**：
   - 包里引用的文件（`references/x.md`、`assets/x.md`、`scripts/x.py`）→ 按 basename 在下载夹里找
   - 时间窗口内的其他 md/json/py → 视为同批（应对"引用了但没写进 SKILL.md"的附件）
   - `LICENSE.txt` / `NOTICE` → 只有窗口内存在才归入，避免把别的技能的同名文件抢过来
3. **不认识的扩展名一律排除**（.exe/.pdf/.docx/.zip），它们不属于技能内容。

## 为什么需要"确认再装"

自动识别一定会有判断不准的时候（比如两个技能同时下载，时间窗口重叠）。
所以默认是 **dry-run（只报告不动作）**，加 `--all` 才真正入库。
这一步不能省——装错了技能会污染 100 个真实技能的目录。
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "webapp"))

#: 时间窗口：同一批下载的文件，mtime 相差多少秒以内算一批。
#: 600 秒（10 分钟）：够覆盖"一次点开多个文件逐个保存"，又不至于把
#: 半小时后下载的另一个技能并进来。
BATCH_WINDOW = 600

#: 技能包内允许的类型。exe/pdf/docx/zip 一律不进包。
ALLOWED_EXT = {".md", ".txt", ".py", ".js", ".sh", ".json", ".yaml", ".yml",
               ".csv", ".tsv", ".html", ".css", ".svg", ".png", ".jpg",
               ".bib",      # 文献库技能会带测试用 .bib 样本
               ".drawio",   # draw.io 图模板，纯 XML 文本
               ".tex", ".cls", ".sty",   # LaTeX 源文件与样式（论文类技能的测试样本）
               ".mjs"}      # ES module 脚本（Playwright 截图等）

#: 技能包里可能出现的顶层目录。不在这个清单里的前缀一律不当作包内路径——
#: SKILL.md 里的运行命令常带 `~/.clawsgo/skills/<name>/scripts/x.py`，
#: 那是部署位置，不是包结构。
PACKAGE_DIRS = {"references", "assets", "scripts", "examples", "evals",
                "tests", "docs", "templates", "agents", "prompts", "data",
                "drawio", "figures", "images"}

#: 这些文件名太通用，必须靠"是否在同一时间窗口"决定归属，不能只按名字抓。
GENERIC_NAMES = {"LICENSE.txt", "LICENSE", "NOTICE", "openai.yaml", "openai.yml",
                 "README.md", "SKILL.md"}


# ---------------------------------------------------------------------------
# 第一层：找候选批次
# ---------------------------------------------------------------------------
def _dedup_base(name: str) -> str:
    """还原浏览器重名下载的后缀：``SKILL (1).md`` → ``SKILL.md``。

    浏览器在目标文件已存在时会加 `` (1)``、`` (2)``，纯下载行为，与内容无关。
    不还原的后果：用户第二次下载同名文件，工具直接报"没有找到技能包"（实测踩到）。
    """
    stem, dot, ext = name.rpartition(".")
    if not dot:
        return name
    # 只去掉结尾的 " (n)" / "-n" / "_n"，中间的数字不动（如 v2 是版本号）
    base = re.sub(r"[\s_-]*\(?\d+\)?$", "", stem).strip()
    return f"{base}{dot}{ext}" if base else name


def _find_skill_md(folder: Path) -> list[Path]:
    """找 SKILL.md，兼容 SKILL (1).md / SKILL-2.md / SKILL_3.md。"""
    out = []
    for p in folder.iterdir():
        if not p.is_file():
            continue
        if _dedup_base(p.name).lower() == "skill.md":
            out.append(p)
    return out


def find_skill_candidates(folder: Path) -> list[dict]:
    """找出文件夹里所有"像一个技能"的批次。"""
    skills_md = _find_skill_md(folder)
    out = []
    for md in skills_md:
        base_t = md.stat().st_mtime
        fm = _frontmatter(md)
        if not fm.get("name"):
            # 没有 name 的 SKILL.md 可能不是技能入口（比如某个文档就叫这个名字）
            continue
        # 窗口内的文件 = 同批
        batch = []
        for f in folder.iterdir():
            if not f.is_file() or f.name in (".DS_Store", "desktop.ini"):
                continue
            # .crdownload 是下载中断的临时文件，按内容嗅出真实类型才收。
            if f.suffix.lower() == ".crdownload":
                if sniff_crdownload(f):
                    batch.append(f)
                continue
            # NOTICE / LICENSE 没有扩展名，但它们是合规凭据，必须收进来。
            # 只按 ALLOWED_EXT 过滤会把它们全挡掉（实测：5 个 NOTICE 一个都没收）。
            if f.suffix.lower() not in ALLOWED_EXT and not _is_license_like(f.name):
                continue
            if abs(f.stat().st_mtime - base_t) <= BATCH_WINDOW:
                batch.append(f)
        out.append({
            "skill_md": md,
            "name": fm.get("name"),
            "title": fm.get("display_name") or fm.get("name"),
            "files": sorted(batch, key=lambda x: x.name),
            "base_time": base_t,
        })
    return out


#: 版权行正则。真实样本（本机 100+ 技能里统计到的写法）：
#:   Copyright (c) 2025 K-Dense Inc.
#:   Copyright (c) 2026 AlterLab Creative Technologies Laboratory
#:   Copyright (c) 2026 Stanislav Lozinskiy
#:   Copyright (c) 2026 baihe26
#: 也兼容 Copyright © 2024 / Copyright 2024 / (C) 无 year 的写法。
_COPYRIGHT = re.compile(
    r"^\s*copyright\s*(?:\(c\)|©)?\s*"
    r"(?:(\d{4})(?:\s*[-–,]\s*\d{4})*)?\s*"
    r"[:\-–]?\s*(.+?)\s*$", re.I)

#: 非 Copyright 写法的作者行。真实样本：
#:   Author: Nathan Green (GitHub: mrilikecoding).
#:   Author: Jane Doe
#:   By: Some Organization
#: 这种写法出现在"未声明许可"的说明文件里——它往往**只有作者、没有许可**。
_AUTHOR_LINE = re.compile(
    r"^\s*(?:author|created by|written by|maintainer)\s*[:\-]\s*(.+?)\s*$", re.I)

#: 法律模板里的非人名行，必须排除——否则作者会变成 "HOLDERS BE LIABLE FOR ..."
_COPYRIGHT_NOISE = (
    "holders", "notice", "act", "law", "permission", "software", "licen",
    "all rights", "respective", "licensor", "contributor",
)


def parse_copyright(text: str) -> str:
    """从 LICENSE 文本里取版权人。

    为什么值得做：本机装的第三方技能里，作者信息大多只写在 LICENSE.txt，
    SKILL.md 的 frontmatter 没有 author 字段。不自动取，市场里就显示"作者：(空)"。

    **取不到就返回空串，不猜。** 比如 academic-aigc-zh 的 LICENSE 是
    "No license is declared..." 这种说明性文字，没有真正的版权行——
    这时候编一个作者出来比留空更糟。
    """
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or len(line) > 200:
            continue
        m = _COPYRIGHT.match(line)
        if not m:
            continue
        # 只剥末尾的逗号/分号，**不剥句点**——Inc. / Ltd. / Co. 的名字本身带点，
        # 一刀切会变成 "K-Dense Inc"（实测踩到）。
        # 真正的句末点由下面的 "All rights reserved." 规则处理。
        name = (m.group(2) or "").strip().strip(",;:")
        if not name or len(name) < 2:
            continue
        # **先剥 "All rights reserved." 尾缀，再判噪声**。
        # 顺序反了会把合法的 "Foo Bar. All rights reserved." 整条丢掉：
        # 噪声词里有 "all rights"，先判就命中，永远到不了剥尾缀那一步（实测踩到）。
        name = re.sub(r"[\s,;]*all rights reserved\.?$", "", name, flags=re.I).strip()
        if not name or len(name) < 2:
            continue
        low = name.lower()
        if any(bad in low for bad in _COPYRIGHT_NOISE):
            continue
        return name[:80]

    # 第二遍：找 Author: / By: 这类写法。
    # 必须在 Copyright 之后才找——Copyright 行更权威；
    # 而且"未声明许可"的文件里往往只有 Author: 行（实测 argument-audit）。
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or len(line) > 200:
            continue
        m = _AUTHOR_LINE.match(line)
        if not m:
            continue
        name = m.group(1).strip()
        # 去掉 " (GitHub: xxx)" 这类括号注释，只留人名
        name = re.sub(r"\s*\([^)]*\)\s*\.?$", "", name).strip()
        name = name.strip(".,;:")
        if len(name) >= 2 and name.lower() not in ("unknown", "n/a", "anonymous"):
            return name[:80]

    # 第三遍：从仓库 URI 里取 owner。
    # 未声明许可的说明文件常这么写：
    #   "No LICENSE file in the upstream repository (bahayonghang/academic-writing-skills@1689d44)."
    # 这时许可应当留空（不猜），但作者是明确写着的，不该一起丢掉。
    m_repo = re.search(r"\(([A-Za-z0-9][A-Za-z0-9_.\-]*)/[A-Za-z0-9_.\-]+"
                       r"(?:@[0-9a-f]{6,})?\)", text or "")
    if m_repo:
        owner = m_repo.group(1)
        if owner.lower() not in ("github", "gitlab", "http", "https", "www"):
            return owner[:80]
    return ""


def sniff_crdownload(p: Path) -> str | None:
    """识别 ``*.crdownload``（Chrome 未完成下载的临时文件）的真实类型。

    为什么必须处理：下载到 99% 时用户点了取消或网络断掉，文件内容其实**是完整的**，
    但名字还停在 ``未确认 913778.crdownload``。直接忽略会丢掉真正的测试文件
    （实测：bib-search-citation 的 tests/ 就缺这一个）。

    只按内容嗅探，不猜：
      以 #! / import / from / 三引号开头，且能 ast.parse  ->  .py
      以 @ 开头（BibTeX）                                 ->  .bib
      以 { 开头且能 json.loads                            ->  .json
    判不出来返回 None，交由调用方忽略。
    """
    if not p.name.lower().endswith(".crdownload"):
        return None
    try:
        head = p.read_bytes()[:4096]
    except OSError:
        return None
    if not head:
        return None
    text = head.decode("utf-8", "ignore").lstrip("\ufeff \r\n\t")
    if text.startswith(("#!", "import ", "from ", '"""', "\'\'\'", "# -*-")):
        try:
            import ast as _ast

            _ast.parse(p.read_text(encoding="utf-8", errors="ignore"))
            return ".py"
        except SyntaxError:
            return None        # 语法不全 = 真的没下完，不要收
        except OSError:
            return None
    if text.startswith("@"):
        return ".bib"
    if text.startswith("{"):
        try:
            import json as _json

            _json.loads(p.read_text(encoding="utf-8", errors="ignore"))
            return ".json"
        except Exception:      # noqa: BLE001
            return None
    return None


def _is_license_like(name: str) -> bool:
    """无扩展名的合规文件：NOTICE、LICENSE、COPYING 及其 `(1)` 变体。"""
    stem = re.sub(r"\s*\(\d+\)$", "", name).upper()
    return stem in {"NOTICE", "LICENSE", "COPYING", "LICENCE"} or stem.startswith("NOTICE")


def _frontmatter(p: Path) -> dict:
    try:
        text = p.read_text(encoding="utf-8", errors="ignore")[:4000]
    except OSError:
        return {}
    m = re.match(r"^---\s*\n(.*?)\n---", text, re.S)
    if not m:
        return {}
    out = {}
    for line in m.group(1).splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        k, v = k.strip(), v.strip().strip("'\"")
        if k and v:
            out.setdefault(k, v)
    # openai.yaml 里的中文名（同批时补上）
    for cand in (p.parent / "openai.yaml", p.parent / "agents" / "openai.yaml"):
        if cand.exists():
            try:
                for line in cand.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if line.strip().startswith("display_name:"):
                        out["display_name"] = line.split(":", 1)[1].strip().strip("'\"")
            except OSError:
                pass
    return out


# ---------------------------------------------------------------------------
# 第二层：按引用确定包内结构
# ---------------------------------------------------------------------------
def _topic_match(p: Path, cand: dict) -> bool:
    """按主题词判断未引用文件是否属于本技能。

    有些资料通篇不写技能名，只写领域：reference-selection.md 开头是
    "when selecting bibliography entries for a Chinese undergraduate thesis"，
    一个字没提 chinese-thesis-workbench，但显然是它的规则文件。

    做法：取包内其他已归位文件里出现频次高、又不常见的词做"领域指纹"，
    未引用文件命中其中两个以上就认领。阈值定得高，宁可留疑问也不乱抢。
    """
    # 主题词直接来自技能名：chinese-thesis-workbench → {chinese, thesis, workbench}
    # 太泛的词（skill/tool/helper/agent/workbench）不作为判据。
    parts = re.split(r"[-_\s]+", (cand.get("name") or "").lower())
    generic = {"skill", "tool", "helper", "agent", "workbench", "system",
               "kit", "suite", "app", "utils"}
    words = {w for w in parts if len(w) > 4 and w not in generic}
    if len(words) < 2:
        return False
    try:
        body = p.read_text(encoding="utf-8", errors="ignore")[:20000].lower()
    except OSError:
        return False
    # 至少命中两个不同主题词才算——命中一个太容易误判
    return sum(1 for w in words if w in body) >= 2


def _mentions_skill(p: Path, skill_name: str, threshold: int = 2) -> bool:
    """文件内容是否明确提到本技能（用作"未被引用但确属本技能"的判据）。

    只看正文，不看文件名——文件名太容易撞（README、index、notes）。
    要求出现次数达到阈值：提一次可能是巧合，反复提才是真的属于它。
    """
    if not skill_name:
        return False
    try:
        body = p.read_text(encoding="utf-8", errors="ignore")[:20000].lower()
    except OSError:
        return False
    return body.count(skill_name.lower()) >= threshold


def group_listing_map(text: str) -> dict[str, str]:
    """解析 SKILL.md 的"分组清单"，返回 {源文件名: 包内相对路径}。

    认这种结构（Markdown 标题 + 反引号目录 + 项目符号文件名）：

        **Assets** (in `assets/`):
        - `bibtex_template.bib`: Example entries
        - `citation_checklist.md`: QA checklist

    也可能写成 ``### Scripts (in scripts/)`` 或 ``**References**: `references/```，
    标题与列表的缩进不固定，所以按"标题行含反引号目录 → 后续以 - 开头的行"配对。

    为什么需要：这种写法下正文里**不出现** `assets/x.bib` 这个字符串，
    靠抓路径永远抓不到，只能靠这张清单。
    """
    out: dict[str, str] = {}
    cur_dir = ""
    for raw in (text or "").splitlines():
        line = raw.rstrip()
        # 注意：不能先排除 `*` 开头的行——标题常写成 `**Assets** (in ...)`，
        # 它也是星号开头，会被误当成列表项丢掉（实测踩到）。
        # 判据换成"不是以 `- ` / `* ` 加空格开头的无序列表项"。
        is_bullet = bool(re.match(r"^\s*[-*+]\s", line))
        if not is_bullet:
            m_dir = re.search(r"`([A-Za-z0-9_\-]+)/`", line)
            if m_dir and m_dir.group(1).lower() in PACKAGE_DIRS:
                cur_dir = m_dir.group(1).lower()
                continue
            # 标题里没有目录 → 结束当前分组，避免清单串到下一个标题下
            if line.startswith("#") or (line.startswith("**") and line.endswith(":**")):
                cur_dir = ""
            continue
        if not cur_dir:
            continue
        m_file = re.match(r"^\s*[-*]\s+`([A-Za-z0-9_.\-]+\.[A-Za-z0-9]+)`", line)
        if m_file:
            out[m_file.group(1)] = f"{cur_dir}/{m_file.group(1)}"
    return out


def parse_readme_tree(files: list[Path]) -> dict[str, str]:
    """从 README 的目录树里读文件位置，返回 {包内相对路径: 源文件名}。

    为什么要读 README：SKILL.md 只引用"用得到的"文件，模板库、图模板、
    根目录说明文档往往一次都不提。但 README 里常有这样的树：

        thesis-ai-standard/
          README.md
          templates/
            standard-profile.yaml
            ai-review-rubric.json
          drawio/
            system-architecture-template.drawio

    按 2 空格一级的缩进就能还原出 `templates/standard-profile.yaml`。
    这比正则猜路径准得多——依据是作者自己写下的结构。

    只认 ```text / ``` 代码块里的树，且要求块内多数行是"缩进 + 文件名"，
    避免把普通代码块误当目录树。顶层那一行（仓库名）作为根，不计入。
    """
    readme = next((f for f in files if f.name.lower() == "readme.md"), None)
    if readme is None:
        return {}
    try:
        text = readme.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return {}

    blocks = re.findall(r"```(?:text|bash|console)?\n(.*?)```", text, re.S)
    best: dict[str, str] = {}
    all_trees: list[dict[str, str]] = []
    for block in blocks:
        rows = [ln for ln in block.splitlines() if ln.strip()]
        if len(rows) < 3:
            continue
        # 多数行必须是"缩进 + 名字"，否则不是目录树
        treeish = sum(1 for ln in rows if re.match(r"^\s*[^\s].*$", ln))
        if treeish < len(rows) * 0.8:
            continue

        # 缩进宽度 → 层级。用最小非零缩进当作一级，避免 2/4 空格混用出错。
        indents = [len(ln) - len(ln.lstrip()) for ln in rows]
        unit = min([i for i in indents if i > 0], default=2) or 2

        stack: list[tuple[int, str]] = []      # (层级, 目录名)
        out: dict[str, str] = {}
        for ln in rows:
            indent = len(ln) - len(ln.lstrip())
            name = ln.strip().rstrip("/")
            if not name or name.startswith(("|", "─", "├", "└")):
                continue
            level = indent // unit
            # 出栈到当前层级的父目录
            while stack and stack[-1][0] >= level:
                stack.pop()
            full = "/".join([d for _lv, d in stack] + [name])
            is_dir = ln.rstrip().endswith("/")
            if is_dir:
                stack.append((level, name))
            elif "." in name:
                # 顶层裸文件（README.md 在根）也记下来，但由调用方决定要不要用
                out[full] = name
        if len(out) > len(best):
            best = out
        # 但**不能只留最多的那一块**：README 常有多棵树（资源包一棵、运行时
        # 目录一棵）。取"最多"会选错——实测 chinese-thesis-workbench 的第二棵树
        # （paper-context/）项目更多，把真正的资源树整个挤掉了。
        # 所以这里保留每块结果，最后合并。
        all_trees.append(out)

    # 合并所有树：靠后的块不覆盖靠前的（先出现的通常是资源主体）
    merged: dict[str, str] = {}
    for tree in all_trees:
        for k, v in tree.items():
            merged.setdefault(k, v)

    # 去掉最外层目录前缀（树常以仓库名开头），并只保留已知顶层目录
    cleaned: dict[str, str] = {}
    for rel, src in merged.items():
        parts = rel.split("/")
        # 若第一段不是已知目录且层级>1，说明它是仓库根名，剥掉
        if len(parts) > 1 and parts[0].lower() not in PACKAGE_DIRS:
            parts = parts[1:]
        if len(parts) == 1:
            # 根目录文件（README.md、01-xxx.md 这类）：README 树里明确列在根，
            # 就按根放。不处理的话它们会掉进"存疑"，最后被丢掉。
            cleaned[parts[0]] = src
            continue
        if parts[0].lower() not in PACKAGE_DIRS:
            continue
        cleaned["/".join(parts)] = src
    return cleaned


def plan_package(cand: dict, folder: Path,
                 layout_dir: Path | None = None) -> tuple[dict[str, Path], list[Path]]:
    """决定每个文件在包里的位置。

    返回 (确定归位 {包内路径: 源文件}, 存疑文件列表)。

    存疑 = 在同批里但 SKILL.md 没引用。它可能是这个技能的附件，
    也可能是同一时间下载的另一个技能的文件。**不静默归入**——
    装错内容的代价比少装一个附件高得多。
    """
    files = cand["files"]
    # 精确名优先；再补一份归一化名的索引，供 SKILL (1).md 这类重名文件匹配。
    # NOTICE 系列不归一化——一个技能可以有多个 NOTICE（各模块自带），
    # 把它们都折成 NOTICE 会互相覆盖，那是合规信息丢失。
    by_name: dict[str, Path] = {}
    for f in files:
        by_name.setdefault(f.name, f)
    for f in files:
        if not f.name.upper().startswith("NOTICE"):
            by_name.setdefault(_dedup_base(f.name), f)
    text = cand["skill_md"].read_text(encoding="utf-8", errors="ignore")

    mapping: dict[str, Path] = {"SKILL.md": cand["skill_md"]}

    # ① SKILL.md 显式引用的（`references/x.md` / `assets/x.md` / `scripts/x.py`）
    # 引用可能带任意一层目录：references/、assets/、scripts/、examples/、evals/、tests/…
    # 早先写死「references|assets|scripts」三个前缀，"examples/compact-query.md"
    # 这种引用直接匹配不上，被当成"未被引用"丢进存疑（实测踩到 bib-search-citation）。
    # 现在的规则：带扩展名即可，目录可有可无，反引号也可有可无——
    #   `references/x.md`  裸的 helper.py  python3 ~/.clawsgo/.../render.py
    # 都要抓到。**不能要求反引号**：这类路径常直接写在代码块里（实测踩到）。
    refs = set(re.findall(
        r"((?:[A-Za-z0-9_.\-]+/)*[A-Za-z0-9_.\-]+\.(?:md|py|json|ya?ml|bib|sh|js|mjs))",
        text))
    refs |= set(re.findall(r"\]\(([^)\s]+\.(?:md|json|py|yaml|bib|yml))\)", text))
    for r in refs:
        # 部署路径里藏着真实包内路径：`~/.clawsgo/skills/<name>/scripts/workspace/x.py`
        # 后缀 `scripts/workspace/x.py` 才是它在包里的位置。
        # 早先直接整条丢弃，结果是这一个脚本谁都认领不到、最后被漏掉
        # （实测 chinese-thesis-workbench 的 init_thesis_workspace.py）。
        if r.startswith(("~", "/", ".", "\\")) or "/." in r:
            parts = r.lstrip("~./\\").split("/")
            hit = False
            for i, seg in enumerate(parts):
                if seg.lower() in PACKAGE_DIRS:
                    r = "/".join(parts[i:])
                    hit = True
                    break
            if not hit:
                # 还有一种是"技能名后直接跟文件名"，说明它在**包根**：
                #   ~/.clawsgo/skills/clawsgo-figure/render.py
                # 这类脚本不走 scripts/ 子目录（clawsgo-figure 就只有一个根级 render.py）。
                # 早先 else: continue 直接丢掉，导致这个技能只剩 SKILL.md 一个文件。
                # 判据：最后一段是带扩展名的文件名，且前面出现过与技能名相同的段。
                skill_seg = (cand.get("name") or "").lower()
                if (len(parts) >= 2 and "." in parts[-1]
                        and any(p.lower() == skill_seg for p in parts[:-1])):
                    r = parts[-1]
                else:
                    continue
        if r.startswith("http") or ".." in r:
            continue        # 外部链接、父目录引用
        # 只认技能包内可能存在的顶层目录。
        # SKILL.md 里常贴 `python3 ~/.clawsgo/skills/x/scripts/y.py` 这种运行命令，
        # 那是**部署路径**不是包内路径，误认会把文件塞进 .clawsgo/... 下（实测踩到）。
        # 例外：不带任何目录的裸文件名 = 在包根（clawsgo-figure/render.py 就是如此）。
        if "/" in r and r.split("/")[0].lower() not in PACKAGE_DIRS:
            continue
        # **保留目录前缀**：examples/x.md 要落到 examples/x.md，
        # 而不是摊平到 references/x.md（截图里的目录结构就是这么分的）。
        # 先按 basename 在下载夹里找到源文件，再按引用里的路径落位。
        p = by_name.get(Path(r).name)
        if p:
            mapping[r] = p

    # ② 已归位的文件不能再被当作"未引用"
    used = {p.name for p in mapping.values()}

    # ③ openai.yaml / LICENSE / NOTICE：通用名，只有在同批（已在 files 里）才归入
    for name in ("openai.yaml", "openai.yml"):
        if name in by_name and name not in used:
            mapping[name] = by_name[name]
            used.add(name)
    if "LICENSE.txt" in by_name and "LICENSE.txt" not in used:
        mapping["LICENSE.txt"] = by_name["LICENSE.txt"]
        used.add("LICENSE.txt")

    # ④ NOTICE：多个模块各有 NOTICE 时无法自动归属，统一放 references/ 下并改名
    notice_i = 0
    for f in files:
        if f.name.startswith("NOTICE") and f.name not in used:
            notice_i += 1
            mapping[f"references/NOTICE-{notice_i}"] = f
            used.add(f.name)

    # ③.3 上游目录结构（--layout 指定）优先于一切推断。
    # 当 SKILL.md 只引用了少数文件、其余几十个文件毫无路径线索时，
    # 任何启发式都会放错（实测 cover-letter：templates/ 的 10 个期刊模板
    # 全被塞进 references/，examples/ 的 4 个也进了 references/）。
    # 这时唯一可靠的依据是上游仓库自己的目录树。
    layout_map = _load_layout(layout_dir) if layout_dir else {}
    for rel, src_name in layout_map.items():
        f = by_name.get(src_name)
        if f is None:
            continue
        # 布局是权威依据，可以**覆盖**前面靠引用猜出来的位置。
        # 实测 cover-letter：SKILL.md 里 `presubmission_check.py` 是裸文件名，
        # 被"裸名按包根"规则放到了根；上游结构说它在 scripts/。
        # 如果只"rel not in mapping 才加"，两条记录会同时存在，包根会多一个副本。
        mapping.pop(rel, None)
        # 同一源文件此前若被放到别处，也一并撤掉，避免一份文件两处出现
        for k in [k for k, v in mapping.items() if v == f]:
            mapping.pop(k, None)
        mapping[rel] = f
        used.add(f.name)

    # ③.4 SKILL.md 里的"分组清单"归位。
    # 很多技能不写完整路径，而用这种格式声明归属：
    #     **Assets** (in `assets/`):
    #     - `bibtex_template.bib`: Example entries
    #     - `citation_checklist.md`: QA checklist
    # 文件名在列表里、目录在标题括号里。正则抓 `assets/x.bib` 抓不到
    # （正文里压根没有这个字符串），结果 .bib 被当测试样本塞进 tests/、
    # .md 被塞进 references/（实测 citation-management 两个文件都放错了）。
    for src_name, rel in group_listing_map(text).items():
        if src_name in used:
            continue
        f = by_name.get(src_name)
        if f is not None and rel not in mapping:
            mapping[rel] = f
            used.add(f.name)

    # ③.5 用 README 的目录树归位。
    # 这是比"从 SKILL.md 抓引用"更可靠的依据：README 里的 tree 块是作者
    # 亲手写的完整结构，包含 templates/、drawio/ 这些 SKILL.md 从不引用的目录。
    # 实测 chinese-thesis-workbench：15 个文件 SKILL.md 一个都没提，
    # 但 README 的 ```text 目录树里逐个写着，照它放就完全正确。
    tree_map = parse_readme_tree(files)
    for rel, src_name in tree_map.items():
        if src_name in used:
            continue
        f = by_name.get(src_name)
        if f is None:
            # 源文件可能带下载重名后缀，再按归一化名找一次
            f = next((x for x in files if _dedup_base(x.name) == src_name), None)
        if f is not None and rel not in mapping:
            mapping[rel] = f
            used.add(f.name)

    # ④.5 未被引用的 json：按内容认领到 evals/ 或 examples/。
    # 依据是文件自身的结构，不是文件名——命中才动，认不准就留在存疑里：
    #   {"skill_name":..., "evals"|"queries":[...]}  → evals/     （评测集）
    #   {"meta":..., "results":[...]}                → examples/  （样例输入输出）
    # 这类文件在 SKILL.md 里通常完全不提，但少了评测就复现不了作者的自测。
    for f in files:
        if f.name in used or f.suffix.lower() != ".json":
            continue
        try:
            import json as _json

            data = _json.loads(f.read_text(encoding="utf-8", errors="ignore")[:20000])
        except Exception:      # noqa: BLE001
            continue
        if not isinstance(data, dict):
            continue
        if "skill_name" in data and ({"evals", "queries"} & set(data)):
            mapping[f"evals/{f.name}"] = f
            used.add(f.name)
        elif "meta" in data and "results" in data:
            mapping[f"examples/{f.name}"] = f
            used.add(f.name)

    # ④.6 .bib 测试样本 / 含 "Tests for" 的脚本 / 嗅探成功的 crdownload -> tests/
    # 依据是内容而非文件名：.bib 是文献库技能的回归样本，作者不会在 SKILL.md 里逐个列。
    for f in files:
        if f.name in used:
            continue
        suffix = f.suffix.lower()
        if suffix == ".crdownload":
            sniffed = sniff_crdownload(f)
            if not sniffed:
                continue
            # 数字文件名没意义，从内容里找更合适的名字：
            # "Tests for the bib-search-citation helper scripts." → test_bib_search_citation.py
            dest_name = re.sub(r"[^A-Za-z0-9_.\-]", "", f.stem) or "recovered"
            if dest_name.isdigit():
                try:
                    body = f.read_text(encoding="utf-8", errors="ignore")[:1500]
                except OSError:
                    body = ""
                m_mod = re.search(
                    r"Tests? for\s+(?:the\s+|a\s+|an\s+)?([A-Za-z0-9_\- ]+)", body, re.I)
                if m_mod:
                    mod = m_mod.group(1).lower().strip()
                    # 去掉通用后缀，留下主语
                    mod = re.sub(r"\b(helper|helpers|scripts?|modules?|functions?)\b", "", mod)
                    mod = re.sub(r"[^a-z0-9]+", "_", mod).strip("_")
                    if mod:
                        dest_name = f"test_{mod}"
            mapping[f"tests/{dest_name}{sniffed}"] = f
            used.add(f.name)
        elif suffix == ".bib":
            mapping[f"tests/{f.name}"] = f
            used.add(f.name)
        elif suffix == ".py":
            try:
                head = f.read_text(encoding="utf-8", errors="ignore")[:2000]
            except OSError:
                continue
            if re.search(r"^\s*(\"\"\"|#).*\b(tests?|testing)\b", head, re.I | re.M):
                mapping[f"tests/{f.name}"] = f
                used.add(f.name)

    # ⑤ 剩下同批的 md/json：**可能是引用了但没写明路径，也可能是另一个技能的**。
    # 同批下载两个技能时，无法靠 mtime 区分（窗口必然重叠）。
    # 所以这类文件不静默归入，单独标为"存疑"，由调用方决定要不要带进包。
    unsure: list[Path] = []
    for f in files:
        if f.name in used:
            continue
        if f.suffix.lower() in (".md", ".json", ".yaml", ".yml", ".csv"):
            # 单批次里未被引用的 md，如果正文反复提到本技能名，
            # 基本可以确定是本技能的参考资料（作者忘了在 SKILL.md 里列出）。
            # 判定要有实据：出现 ≥2 次技能名才收，避免碰巧提一次就被抢走。
            if cand.get("name") and (_mentions_skill(f, cand["name"])
                                     or _topic_match(f, cand)):
                mapping[f"references/{f.name}"] = f
                used.add(f.name)
                continue
            unsure.append(f)

    return mapping, unsure


# ---------------------------------------------------------------------------
# 第三层：打包 + 入库
# ---------------------------------------------------------------------------
def _load_layout(layout_dir: Path | None) -> dict[str, str]:
    """读一份"权威目录结构"，返回 {包内相对路径: 文件名}。

    来源是上游仓库里这个技能的真实目录。为什么不解析 SKILL.md 的引用：
    一个 49 文件的技能，SKILL.md 往往只提 10 个——templates/、examples/、
    evals/fixtures/ 这些目录它一次都不写。靠猜就会把它们全塞进 references/。

    只取文件、跳过目录；同时容忍多套一层仓库目录（repo-main/xxx）。
    """
    if not layout_dir or not Path(layout_dir).is_dir():
        return {}
    root = Path(layout_dir)
    out: dict[str, str] = {}
    for p in root.rglob("*"):
        if p.is_file():
            rel = str(p.relative_to(root)).replace("\\", "/")
            out[rel] = p.name
    return out


def _same_content(pkg_name: str, lib_name: str, mapping: dict[str, Path]) -> bool:
    """本地要装的这批，与库里已有的同名技能是否内容一致。

    比对方式：逐个文件比 sha256，且文件集合必须相同。
    只要有一个不同就判定为"不同"——同名不同内容必须让用户决定怎么处理，
    不能默认覆盖（可能冲掉他自己的改动），也不能默认跳过（新内容就丢了）。

    库里找不到目录时返回 False：宁可报冲突，也不要静默当作"已装好"。
    """
    # 技能库根目录：优先环境变量（测试与自定义部署都要能改），
    # 否则回落到仓库内的 skills/。写死 __file__ 会让测试环境指错地方。
    root = os.environ.get("KUNAI_SKILLS_DIR")
    base = Path(root) / lib_name if root else \
        Path(__file__).resolve().parent.parent / "skills" / lib_name
    if not base.is_dir():
        return False
    try:
        lib_files = {}
        for p in base.rglob("*"):
            if p.is_file():
                rel = str(p.relative_to(base)).replace("\\", "/")
                lib_files[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
        new_files = {}
        for rel, src in mapping.items():
            new_files[rel.replace("\\", "/")] = hashlib.sha256(src.read_bytes()).hexdigest()
    except OSError:
        return False
    # 平台的 openai.yaml 是入库时补的，库里可能没有，不算差异
    lib_files.pop("openai.yaml", None)
    new_files.pop("openai.yaml", None)
    return lib_files == new_files


def build_zip(name: str, mapping: dict[str, Path], out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for dest, src in mapping.items():
            if not src.exists():
                continue
            z.write(src, f"{name}/{dest}")
    return out


def report(cands: list[dict], folder: Path, layout_dir: Path | None = None) -> None:
    print("=" * 68)
    print(f"  下载夹扫描：{folder}")
    print("=" * 68)
    if not cands:
        print("  没有找到技能包（需要 SKILL.md）。")
        return
    for c in cands:
        mapping, unsure = plan_package(c, folder, layout_dir)
        print(f"\n■ {c['name']}   （{c['title']}）")
        print(f"  同批文件 {len(c['files'])} 个，已归位 {len(mapping)} 个")
        for dest, src in sorted(mapping.items()):
            print(f"    {dest:52s} ← {src.name}")
        if unsure:
            print(f"  ⚠ 存疑 {len(unsure)} 个（未被 SKILL.md 引用，可能属于别的技能）："
                  f"{', '.join(f.name for f in unsure[:6])}"
                  + (" …" if len(unsure) > 6 else ""))


def main() -> int:
    ap = argparse.ArgumentParser(description="从下载夹一键装技能")
    ap.add_argument("--src", default=str(Path.home() / "Downloads"))
    ap.add_argument("--all", action="store_true", help="真正入库（默认只看不动）")
    ap.add_argument("--layout", metavar="DIR",
                    help="用这个目录的树结构决定包内布局（通常是上游仓库里该技能的子目录）。"
                         "当 SKILL.md 只引用了少数文件时，这是唯一可靠的依据")
    ap.add_argument("--only", default="", help="只装名字匹配的技能（逗号分隔）")
    ap.add_argument("--clean", action="store_true",
                    help="入库成功后删除源文件（放到系统回收站，不直接 rm）")
    ap.add_argument("--approve", action="store_true",
                    help="入库后直接审核通过（跳过人工审核）。仅限个人环境使用："
                         "通过后该技能对本机所有账号可见")
    args = ap.parse_args()

    folder = Path(args.src)
    if not folder.is_dir():
        print(f"目录不存在：{folder}", file=sys.stderr)
        return 2

    cands = find_skill_candidates(folder)
    if args.only:
        want = {x.strip().lower() for x in args.only.split(",") if x.strip()}
        cands = [c for c in cands if c["name"].lower() in want]
    layout = Path(args.layout) if args.layout else None
    report(cands, folder, layout)

    if not args.all:
        print("\n" + "-" * 68)
        print("以上只是预览，未做任何改动。确认无误后加 --all 真正入库。")
        return 0

    from app import accounts, skill_market as mk

    # 允许测试指向临时目录（生产时不设这两个变量）
    if os.getenv("KUNAI_SKILLS_DIR"):
        mk.SKILLS_DIR = Path(os.environ["KUNAI_SKILLS_DIR"])
        mk.SKILLS_DIR.mkdir(parents=True, exist_ok=True)

    accounts.init_db()
    mk.init_db()

    # 提交人：取第一个管理员（一般是本地管理员 id=2）。
    # 不写死 1——用户表里 id=1 可能是普通账号，用它会显示成"某用户提交"。
    uid = _admin_uid(accounts)

    # --approve 的护栏：跳过审核意味着"这个技能对本机所有账号可见"，
    # 那是信任决定，不该在"用户明确要求外部审核"的环境里悄悄发生。
    # 设 KUNAI_REQUIRE_REVIEW=1 可强制禁止跳过（云端建议设置）。
    if args.approve and os.getenv("KUNAI_REQUIRE_REVIEW", "").strip() in ("1", "true", "yes"):
        print("拒绝 --approve：当前环境设了 KUNAI_REQUIRE_REVIEW=1，"
              "所有技能必须人工审核。去掉该环境变量或改用不带 --approve 的方式。",
              file=sys.stderr)
        return 2

    ok, fail = [], []
    for c in cands:
        mapping, unsure = plan_package(c, folder, layout)
        if unsure:
            # 只有确认是"单技能批次"才带存疑文件：同批只有一个 SKILL.md 时，
            # 这些多半就是它的附件；同批多个技能时一律不带，避免串内容。
            if len(cands) == 1:
                for f in unsure:
                    mapping[f"references/{f.name}"] = f
                print(f"  · {c['name']}：单技能批次，{len(unsure)} 个存疑文件按附件带入")
            else:
                print(f"  · {c['name']}：多技能批次，跳过 {len(unsure)} 个存疑文件")
        tmp = folder / f".{c['name']}.pack.zip"
        try:
            build_zip(c["name"], mapping, tmp)
            # 已存在且状态正常时视为"已完成"，不当作失败——
            # 否则重跑一次 --clean 就永远清不掉源文件（实测踩到）。
            existing = mk.get(_slug_of(c["name"]))
            if existing and existing["status"] in ("approved", "installed", "uploaded"):
                # 同名不等于同一个技能。上游会改名、会有人做同名分支，
                # 用户也可能从两个平台各下一份。
                # 早先这里无条件"跳过"并打印 ✓ 已通过审核——**那是假成功**：
                # 内容其实完全没入库，源文件还被 --clean 删了。
                # 实测 citation-management：库里那份 34 KB（11/23 装的），
                # 用户新下的这份 15 KB，被静默跳过，界面上却显示装好了。
                same = _same_content(c["name"], existing["name"], mapping)
                if not same:
                    fail.append((c["name"],
                                 "同名技能已存在但内容不同（库里 {} 个文件，本次 {} 个）。"
                                 "请先卸载旧的，或用 --rename 指定新名字"
                                 .format(existing.get("files_count") or 0, len(mapping))))
                    continue
                print(f"  · {c['name']}：已在库中且内容一致（{existing['status']}），跳过")
                ok.append((existing["name"], existing["title"], len(mapping),
                           existing["status"]))
                continue
            rec = mk.ingest_zip(tmp.read_bytes(), tmp.name, submitted_by=uid)
            # 从 LICENSE 补作者与许可：第三方技能的作者大多只写在 LICENSE.txt，
            # frontmatter 里没有 author 字段，不补的话市场显示"作者：(空)"。
            _enrich_from_license(rec["name"], mapping, mk)
            if args.approve:
                # 跳过审核是个**显式的信任决定**，不是默认行为。
                # 三个前提缺一不可：
                #   ① 调用者自己加了 --approve；
                #   ② 已确认过预览（不加 --all 就不会走到这里）；
                #   ③ 来源可追溯——审核备注里写明是脚本自动通过的，
                #      以免以后看到 reviewed_by 却查不到是谁、为什么通过。
                mk.review(rec["name"], "approved", reviewer_id=uid,
                          note=f"由 ingest_skill.py --approve 自动通过（源：{c['skill_md'].parent.name}）")
                _enrich_from_license(rec["name"], mapping, mk)
                rec = mk.get(rec["name"]) or rec
            ok.append((rec["name"], rec["title"], len(mapping), rec.get("status")))
        except Exception as exc:      # noqa: BLE001
            fail.append((c["name"], f"{type(exc).__name__}: {exc}"))
        finally:
            tmp.unlink(missing_ok=True)

    print("\n" + "=" * 68)
    for n, t, k, st in ok:
        extra = "，已通过审核（市场可见）" if st == "approved" else "，待审核"
        print(f"  ✓ {t}（{n}）：{k} 个文件，状态 {st}{extra}")
    for n, e in fail:
        print(f"  ✗ {n}：{e}")

    if args.clean and ok:
        done = {n for n, _t, _k, _s in ok}
        moved = 0
        for c in cands:
            if c["name"] not in done:
                continue
            for f in c["files"]:
                try:
                    _to_trash(f)
                    moved += 1
                except Exception:      # noqa: BLE001
                    pass
        print(f"\n  已把 {moved} 个源文件移到回收站（可还原）。")

    if ok:
        pending = [n for n, _t, _k, st in ok if st != "approved"]
        if pending:
            print("\n  下一步：打开 #/market 审核通过（本次有未通过的技能）。")
        else:
            print("\n  已全部上架，打开 #/market 即可看到。")
    return 0 if not fail else 1


def parse_license_type(text: str) -> str:
    """判许可类型。取不到返回空串，不猜。

    只认能在文本里明确找到的：MIT / Apache-2.0 / CC-BY-NC-SA-4.0 等。
    "No license is declared" 这类说明文字必须返回空，不能当成某个许可。
    """
    t = (text or "").lower()
    if "no license is declared" in t or "no license file" in t:
        return ""
    # Creative Commons 优先判（它的文本里也可能出现 "license"）
    m = re.search(r"creative commons ([a-z\- ]+?) (\d\.\d)", t)
    if m:
        name = m.group(1).strip().upper().replace(" ", "-")
        # 归一化：ATTRIBUTION-NONCOMMERCIAL-SHAREALIKE → CC-BY-NC-SA
        alias = {"ATTRIBUTION": "BY", "NONCOMMERCIAL": "NC", "SHAREALIKE": "SA",
                 "NODERIVATIVES": "ND", "NODERIVS": "ND"}
        parts = [alias.get(p, p) for p in name.split("-") if p]
        return f"CC-{'-'.join(parts)}-{m.group(2)}"
    for key, label in (("mit license", "MIT"), ("apache license", "Apache-2.0"),
                       ("gnu general public license", "GPL"),
                       ("bsd 3-clause", "BSD-3-Clause"), ("bsd 2-clause", "BSD-2-Clause"),
                       ("mozilla public license", "MPL-2.0"),
                       ("unlicense", "Unlicense")):
        if key in t:
            return label
    return ""


def _enrich_from_license(name: str, mapping: dict, mk) -> None:
    """从包里的 LICENSE/NOTICE 补 author 与许可类型。

    只填空字段，不覆盖用户已填的内容——人工填的优先级最高。
    写入走数据库直连而不是再走一次 review，避免把状态改乱。
    """
    try:
        import re as _re

        from app import accounts

        lic = next((p for dest, p in mapping.items()
                    if Path(dest).name.upper().startswith(("LICENSE", "COPYING"))), None)
        if not lic or not lic.exists():
            return
        text = lic.read_text(encoding="utf-8", errors="ignore")
        author = parse_copyright(text)
        lic_type = parse_license_type(text)
        cur = mk.get(name) or {}
        sets, args = [], []
        if author and not (cur.get("author") or "").strip():
            sets.append("author=?")
            args.append(author)
        if lic_type and not (cur.get("license") or "").strip():
            # license 字段不一定存在（旧表），存在才写
            cols = _columns("market_skills")
            if "license" in cols:
                sets.append("license=?")
                args.append(lic_type)
        if not sets:
            return
        args.append(name)
        with accounts._conn() as conn:  # noqa: SLF001
            conn.execute(f"UPDATE market_skills SET {', '.join(sets)} WHERE name=?", tuple(args))
            conn.commit()
    except Exception:      # noqa: BLE001
        pass        # 补元数据失败不能影响入库


def _columns(table: str) -> set[str]:
    try:
        from app import accounts

        with accounts._conn() as conn:  # noqa: SLF001
            rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
        return {r["name"] for r in rows}
    except Exception:      # noqa: BLE001
        return set()


def _slug_of(name: str) -> str:
    """复用市场模块的 slug 规则，保证"判断是否已存在"与实际入库用同一套规则。"""
    try:
        from app.skill_market import _slug

        return _slug(name)
    except Exception:      # noqa: BLE001
        return name


def _admin_uid(accounts) -> int:
    """找一个管理员 id 作为提交人/审核人。找不到就退回 1 并说明。"""
    try:
        with accounts._conn() as conn:  # noqa: SLF001
            row = conn.execute("SELECT id FROM users WHERE role='admin'"
                               " ORDER BY id LIMIT 1").fetchone()
        if row:
            return int(row["id"])
    except Exception:      # noqa: BLE001
        pass
    print("  ! 未找到管理员账号，提交人记为 1", file=sys.stderr)
    return 1


def _to_trash(p: Path) -> None:
    """删文件走系统回收站，不用 rm。

    技能包里有 LICENSE/NOTICE，误删属于"合规凭据丢失"，
    比丢一个普通文件严重。走回收站至少能捞回来。
    """
    if os.name == "nt":
        # PowerShell 的 Recycle Bin API；调用失败再退回 send2trash
        import subprocess

        ps = (
            "Add-Type -AssemblyName Microsoft.VisualBasic;"
            f"[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile('{p}',"
            "'OnlyErrorDialogs','SendToRecycleBin')"
        )
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                           capture_output=True, timeout=30)
        if r.returncode != 0:
            raise OSError(r.stderr.decode("utf-8", "ignore")[:120])
    else:
        import subprocess

        subprocess.run(["gio", "trash", str(p)], check=True, timeout=30)


if __name__ == "__main__":
    raise SystemExit(main())
