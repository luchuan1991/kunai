"""data/ 清单：登记每个数据文件的大小、SHA256、领域、被谁引用、与谁内容重复。

为什么先做清单而不是直接整理目录
------------------------------
data/ 根目录堆了约 800 个文件，其中近一半被脚本、前端示例按**字面文件名**读取。
直接搬目录或改名，会让这些引用悄悄失效（多数调用方读不到文件只会给空图，不报错）。
所以第一步是把现状变成可核对的事实：哪些文件有人用、谁在用、哪些是重复副本。
之后每一次搬动都能用 ``--check`` 证明没有弄断引用。

清单写到 ``data/MANIFEST.csv``（受 git 跟踪；数据文件本身不进 git）。

用法::

    python tools/data_manifest.py            # 重新生成清单
    python tools/data_manifest.py --check    # 门禁：被引用的文件必须存在
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MANIFEST = DATA / "MANIFEST.csv"

#: 运行产物，不是数据源，不登记
SKIP_TOP = {"_derived", "_outputs", "processed"}
#: 在这些后缀的受跟踪文件里查找引用
CODE_EXT = {".py", ".js", ".mjs", ".html", ".json", ".yaml", ".yml", ".toml", ".R", ".r", ".ps1", ".sh"}
FIELDS = ["path", "domain", "bytes", "sha256", "ref_count", "referenced_by", "dup_of"]


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _data_files() -> list[Path]:
    out = []
    for p in sorted(DATA.rglob("*")):
        if not p.is_file() or p == MANIFEST or p.name == "README.md":
            continue
        rel = p.relative_to(DATA)
        if rel.parts[0] in SKIP_TOP:
            continue
        out.append(p)
    return out


def _tracked_code() -> list[Path]:
    r = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True)
    if r.returncode != 0:
        sys.exit("需要在 git 仓库里运行（用 git ls-files 列出受跟踪的代码）")
    names = [n for n in r.stdout.decode("utf-8", "replace").split("\0") if n]
    return [ROOT / n for n in names if Path(n).suffix in CODE_EXT and not n.startswith("data/")]


def _references(files: list[Path]) -> dict[str, list[str]]:
    """按文件名（含扩展名）在受跟踪代码里查找。同名不同目录的文件共享引用，这是有意的保守口径。"""
    wanted = {p.name for p in files}
    hits: dict[str, set[str]] = defaultdict(set)
    for code in _tracked_code():
        try:
            text = code.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        rel = code.relative_to(ROOT).as_posix()
        for name in wanted:
            if name in text:
                hits[name].add(rel)
    return {k: sorted(v) for k, v in hits.items()}


def build() -> int:
    files = _data_files()
    refs = _references(files)
    rows, first_by_sha = [], {}
    for p in files:
        rel = p.relative_to(DATA).as_posix()
        sha = _sha256(p)
        by = refs.get(p.name, [])
        first = first_by_sha.get(sha)
        if first is None:
            first_by_sha[sha] = rel
        rows.append({
            "path": rel,
            "domain": rel.split("/")[0] if "/" in rel else "(root)",
            "bytes": p.stat().st_size,
            "sha256": sha,
            "ref_count": len(by),
            "referenced_by": ";".join(by),
            "dup_of": first or "",
        })
    with MANIFEST.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    used = sum(1 for r in rows if r["ref_count"])
    dups = sum(1 for r in rows if r["dup_of"])
    print(f"已写 {MANIFEST.relative_to(ROOT)}：{len(rows)} 个文件，被引用 {used}，内容重复副本 {dups}")
    return 0


def check() -> int:
    if not MANIFEST.is_file():
        print("缺 data/MANIFEST.csv：先运行 python tools/data_manifest.py")
        return 1
    rows = list(csv.DictReader(MANIFEST.open(encoding="utf-8-sig")))
    known = {r["path"] for r in rows}
    missing = [r for r in rows if int(r["ref_count"] or 0) and not (DATA / r["path"]).is_file()]
    unlisted = [p.relative_to(DATA).as_posix() for p in _data_files()
                if p.relative_to(DATA).as_posix() not in known]
    print(f"清单 {len(rows)} 项；被引用但缺失 {len(missing)}；未登记的新文件 {len(unlisted)}")
    for r in missing[:20]:
        print(f"  MISSING {r['path']}  <- {r['referenced_by'].split(';')[0]}")
    for p in unlisted[:10]:
        print(f"  UNLISTED {p}（重新生成清单即可登记）")
    # 只有「代码在用的文件不见了」才算失败；新文件未登记只提示
    return 1 if missing else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if not DATA.is_dir():
        print(f"没有 {DATA}，跳过")
        return 0
    return check() if args.check else build()


if __name__ == "__main__":
    raise SystemExit(main())
