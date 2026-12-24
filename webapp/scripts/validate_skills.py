#!/usr/bin/env python3
"""技能包校验器（只读，不修改任何文件）。

用法：
    python webapp/scripts/validate_skills.py                      # 校验 skills/ 全量
    python webapp/scripts/validate_skills.py --root /opt/kunai/skills
    python webapp/scripts/validate_skills.py --json report.json --quiet
    python webapp/scripts/validate_skills.py --only pubmed,write-a-skill

判据见 docs/交付/技能规范.md。ERROR 存在时退出码为 1。
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

TEXT_EXT = {
    ".md", ".markdown", ".txt", ".py", ".js", ".mjs", ".ts", ".sh", ".ps1", ".bat",
    ".r", ".jl", ".sql", ".yaml", ".yml", ".json", ".toml", ".ini", ".cfg", ".tex",
    ".bib", ".html", ".css", ".ipynb", ".csv", ".tsv", ".xml", ".drawio", ".svg",
    ".cls", ".sty", ".bst", ".aux", ".j2", ".nbib", ".ris", ".mplstyle", ".example",
}
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_PKG_BYTES = 20 * 1024 * 1024
MAX_FILES = 400
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
SEMVER_RE = re.compile(r"^\d+(\.\d+){0,2}([-+][0-9A-Za-z.\-]+)?$")

SECTIONS = {
    "用途": ("用途", "何时", "适用", "场景", "简介", "overview", "when to use", "what it",
             "purpose", "summary", "description", "about"),
    "输入": ("输入", "input", "数据要求", "前置", "材料", "prerequisite"),
    "步骤": ("步骤", "流程", "用法", "使用", "how", "workflow", "操作", "命令",
             "usage", "instruction", "quick start", "getting started", "guide"),
    "输出": ("输出", "产物", "output", "交付", "结果", "deliverable"),
    "示例": ("示例", "例子", "样例", "example", "sample", "demo"),
    "依赖与限制": ("依赖", "限制", "注意", "前提", "requirement", "limit", "环境", "已知",
                   "dependency", "note", "caveat", "constraint"),
}

#: 构建产物：不该进包，出现即 ERROR（可安全删除）
BUILD_ARTIFACT = {".pyc", ".pyo"}
BUILD_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "node_modules"}
#: 展示素材：允许保留（只读渲染），记 INFO
ASSET_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".pdf", ".ico"}
#: 归档/可执行：不应随技能分发，记 WARN（新上传会被平台整包拒绝）
ARCHIVE_EXT = {".zip", ".tar", ".gz", ".tgz", ".7z", ".rar", ".exe", ".bin", ".dll", ".so",
               ".dylib", ".whl", ".jar"}


def parse_frontmatter(text: str) -> tuple[dict, str, bool]:
    """极简 frontmatter 解析：顶层 key: value，缩进行记为 parent.key。

    支持 YAML 块标量（``description: >-`` / ``|`` 后跟缩进行），否则 fig4sci 这类
    多行描述会被读成 2 个字，误判成「description 过短」。
    """
    if not text.lstrip().startswith("---"):
        return {}, text, False
    lines = text.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.strip() == "---")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        return {}, text, False
    fm: dict[str, str] = {}
    parent = ""
    i = start + 1
    while i < end:
        ln = lines[i]
        i += 1
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        if ln[:1] in (" ", "\t") and parent:
            s = ln.strip()
            if ":" in s:
                k, v = s.split(":", 1)
                fm[f"{parent}.{k.strip()}"] = v.strip().strip("'\"")
            continue
        if ":" not in ln:
            continue
        k, v = ln.split(":", 1)
        key, val = k.strip(), v.strip()
        if val in (">", ">-", ">>", "|", "|-", "|+"):
            block = []
            while i < end and (not lines[i].strip() or lines[i][:1] in (" ", "\t")):
                block.append(lines[i].strip())
                i += 1
            fm[key] = (" " if val.startswith(">") else "\n").join(x for x in block if x)
            parent = ""
        elif val:
            fm[key] = val.strip("'\"")
            parent = ""
        else:
            parent = key
    return fm, "\n".join(lines[end + 1:]), True


def looks_binary(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            return b"\x00" in fh.read(8192)
    except OSError:
        return False


def script_smoke(path: Path) -> str | None:
    """返回错误描述；通过或无法检查时返回 None。"""
    ext = path.suffix.lower()
    try:
        if ext == ".py":
            compile(path.read_text(encoding="utf-8", errors="replace"), str(path), "exec")
        elif ext == ".sh":
            proc = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
            if proc.returncode:
                return f"bash -n: {proc.stderr.strip()[:120]}"
        elif ext == ".r":
            rscript = subprocess.run(["Rscript", "--vanilla", "-e", f'parse("{path.as_posix()}")'],
                                     capture_output=True, text=True)
            if rscript.returncode and "not found" not in rscript.stderr:
                return f"R parse: {rscript.stderr.strip()[:120]}"
    except SyntaxError as exc:
        return f"{ext} 语法错误: {exc.msg} (line {exc.lineno})"
    except FileNotFoundError:
        return None          # 解释器不在本机，跳过
    except OSError as exc:
        return f"读取失败: {exc}"
    return None


def check_skill(root: Path, name: str) -> dict:
    d = root / name
    res = {"name": name, "errors": [], "warns": [], "infos": [], "files": 0, "bytes": 0,
           "fm": {}, "missing_sections": [], "scripts": 0}
    E, W, I = res["errors"], res["warns"], res["infos"]

    if not NAME_RE.match(name):
        E.append(f"目录名不合规范（应小写 kebab-case）：{name}")

    md = d / "SKILL.md"
    if not md.is_file():
        E.append("缺 SKILL.md")
        return res

    text = md.read_text(encoding="utf-8", errors="replace")
    fm, body, ok = parse_frontmatter(text)
    res["fm"] = fm
    desc = (fm.get("description") or "").strip()
    if not ok:
        E.append("frontmatter 缺失或未闭合（必须以 --- 开头并闭合）")
    else:
        if not fm.get("name"):
            E.append("frontmatter 缺 name")
        elif fm["name"] != name:
            E.append(f"frontmatter name={fm['name']} 与目录名 {name} 不一致")
        if not desc:
            E.append("frontmatter 缺 description")
        elif len(re.sub(r"\s", "", desc)) < 20:
            E.append(f"description 过短（{len(desc)} 字，应 ≥ 20）")
        ver = (fm.get("version") or fm.get("metadata.version") or "").strip()
        if not ver:
            W.append("缺 version")
        elif not SEMVER_RE.match(ver):
            W.append(f"version 不是 semver：{ver}")
        if not (fm.get("license") or "").strip():
            I.append("未声明 license（合法状态，前端显示「未声明」；不要替作者编造）")

    body_stripped = body.strip()
    if len(body_stripped) < 300:
        W.append(f"正文过短（{len(body_stripped)} 字）")
    low = body_stripped.lower()
    missing = [k for k, kws in SECTIONS.items()
               if not (k == "用途" and desc) and not any(w in low for w in kws)]
    res["missing_sections"] = missing
    if missing:
        W.append("正文缺章节：" + "、".join(missing))

    total = 0
    for f in sorted(d.rglob("*")):
        if f.is_symlink():
            E.append(f"包内含符号链接：{f.relative_to(d)}")
            continue
        if not f.is_file():
            continue
        rel = f.relative_to(d)
        res["files"] += 1
        size = f.stat().st_size
        total += size
        if ".." in rel.parts:
            E.append(f"路径穿越：{rel}")
        if size > MAX_FILE_BYTES:
            E.append(f"单文件超 20MB：{rel}")
        ext = f.suffix.lower()
        if any(part in BUILD_DIRS for part in rel.parts) or ext in BUILD_ARTIFACT:
            E.append(f"构建产物应删除：{rel}")
        elif ext in ASSET_EXT:
            I.append(f"展示素材（允许）：{rel}")
        elif ext in ARCHIVE_EXT:
            W.append(f"归档/可执行文件不应随包分发（新上传会被整包拒绝）：{rel}")
        elif ext and ext not in TEXT_EXT:
            if looks_binary(f):
                E.append(f"二进制文件（不在白名单）：{rel}")
            else:
                W.append(f"未知扩展名（建议改文本格式或登记白名单）：{rel}")
        elif not ext and looks_binary(f):
            E.append(f"无扩展名二进制：{rel}")
        if ext in (".py", ".sh", ".r"):
            res["scripts"] += 1
            err = script_smoke(f)
            if err:
                E.append(f"{rel}: {err}")
    res["bytes"] = total
    if total > MAX_PKG_BYTES:
        E.append(f"整包超 20MB（{total} 字节）")
    if res["files"] > MAX_FILES:
        E.append(f"文件数超 400（{res['files']}）")
    if res["files"] == 1:
        I.append("只有 SKILL.md（纯提示词技能可接受）")
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[2] / "skills"))
    ap.add_argument("--json", default="")
    ap.add_argument("--only", default="")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    root = Path(args.root)
    if not root.is_dir():
        print(f"找不到技能目录：{root}")
        return 2
    names = sorted(p.name for p in root.iterdir()
                   if p.is_dir() and not p.name.startswith((".", "_")))
    if args.only:
        want = {s.strip() for s in args.only.split(",") if s.strip()}
        names = [n for n in names if n in want]

    results = [check_skill(root, n) for n in names]
    err_skills = [r for r in results if r["errors"]]
    warn_skills = [r for r in results if r["warns"]]
    info_skills = [r for r in results if r["infos"]]

    if not args.quiet:
        for r in results:
            if not r["errors"] and not r["warns"]:
                continue
            print(f"\n[{r['name']}] files={r['files']} scripts={r['scripts']}")
            for e in r["errors"]:
                print(f"  ERROR {e}")
            for w in r["warns"]:
                print(f"  WARN  {w}")
    print(f"\n技能 {len(results)} 个 | ERROR {len(err_skills)} | WARN {len(warn_skills)} | INFO {len(info_skills)}")
    if args.json:
        Path(args.json).write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"报告已写入 {args.json}")
    return 1 if err_skills else 0


if __name__ == "__main__":
    sys.exit(main())
