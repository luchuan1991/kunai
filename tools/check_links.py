"""文档相对链接检查：扫 Markdown 里的 ``[文字](相对路径)``，目标不存在即报错。

只查**仓库内相对链接**。以下一律跳过：
- 外链（http/https/mailto 等带协议的）与纯锚点 ``#xxx``；
- 绝对盘符路径（那是 check_paths.py 的职责）；
- 代码块（``` 围起来的）与行内代码里的内容。

退出码：有断链为 1，可接入门禁；``--warn-only`` 时恒为 0。

用法::

    python tools/check_links.py                 # 默认扫 docs/ 与根目录 *.md
    python tools/check_links.py docs skills     # 指定目录
    python tools/check_links.py --json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIRS = ["docs"]
PRUNE = {".git", "node_modules", "_archive", ".venv", "__pycache__"}

LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
IMAGE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
INLINE_CODE = re.compile(r"`[^`]*`")


def iter_md(dirs: list[str]) -> list[Path]:
    out: list[Path] = []
    for d in dirs:
        base = ROOT / d
        if base.is_file() and base.suffix == ".md":
            out.append(base)
            continue
        if not base.is_dir():
            continue
        for p in base.rglob("*.md"):
            if not PRUNE & set(p.relative_to(ROOT).parts):
                out.append(p)
    if dirs == DEFAULT_DIRS:
        out += sorted(ROOT.glob("*.md"))
    return out


def targets(text: str):
    in_fence = False
    for no, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        line = INLINE_CODE.sub("", line)
        for pat in (LINK, IMAGE):
            for m in pat.finditer(line):
                yield no, m.group(1)


def check(md: Path) -> list[dict]:
    try:
        text = md.read_text(encoding="utf-8-sig")
    except (UnicodeDecodeError, OSError):
        return []
    bad = []
    for no, raw in targets(text):
        if raw.startswith("#") or SCHEME.match(raw):
            continue                      # 锚点 / 外链 / 盘符（C:）都在这里被跳过
        path = unquote(raw.split("#", 1)[0].split("?", 1)[0])
        if not path:
            continue
        dest = (ROOT / path.lstrip("/")) if path.startswith("/") else (md.parent / path)
        if not dest.exists():
            bad.append({"file": md.relative_to(ROOT).as_posix(), "line": no, "link": raw})
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="*", default=DEFAULT_DIRS)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--warn-only", action="store_true")
    args = ap.parse_args()

    files = iter_md(args.dirs)
    broken = [b for f in files for b in check(f)]

    if args.json:
        print(json.dumps({"files": len(files), "broken": broken}, ensure_ascii=False, indent=2))
    else:
        print(f"扫描 {len(files)} 个 .md，断链 {len(broken)} 处")
        for b in broken[:50]:
            print(f"  {b['file']}:{b['line']}  {b['link']}")
        if len(broken) > 50:
            print(f"  …还有 {len(broken) - 50} 处（--json 看全部）")

    return 0 if (args.warn_only or not broken) else 1


if __name__ == "__main__":
    sys.exit(main())
