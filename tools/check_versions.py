"""版本号一致性：每个包的 pyproject.toml 与包内 __init__.py 的 __version__ 必须相同。

为什么要查
----------
标准化判据第 1 条「单一事实源」：版本号以 pyproject.toml 为准。
包内 ``__version__`` 是第二处写法，两处不一致时，pip 装上的版本和代码自报的版本对不上，
复现和排障都会被误导（例：fig4sci pyproject 1.4.0，__init__ 1.5.0）。

只比对「两处都写了」的包；只写一处、或用 dynamic 版本的不算错。

用法::

    python tools/check_versions.py
"""
from __future__ import annotations

import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION_RE = re.compile(r"""^__version__\s*=\s*["']([^"']+)["']""", re.M)


def tracked_pyprojects() -> list[Path]:
    r = subprocess.run(["git", "ls-files", "-z", "--", "*pyproject.toml"],
                       cwd=ROOT, capture_output=True)
    if r.returncode != 0:
        sys.exit("需要在 git 仓库里运行")
    names = [n for n in r.stdout.decode("utf-8", "replace").split("\0") if n]
    return [ROOT / n for n in names]


def init_version(base: Path, name: str) -> tuple[Path, str] | None:
    """在 pyproject 同级目录里找包的 __init__.py：<pkg>/__init__.py、src/<pkg>/__init__.py、或同目录。"""
    pkg = name.replace("-", "_")
    for cand in (base / pkg / "__init__.py", base / "src" / pkg / "__init__.py", base / "__init__.py"):
        if cand.is_file():
            m = VERSION_RE.search(cand.read_text(encoding="utf-8", errors="ignore"))
            if m:
                return cand, m.group(1)
    return None


def main() -> int:
    checked, bad = 0, []
    for pp in tracked_pyprojects():
        try:
            meta = tomllib.loads(pp.read_text(encoding="utf-8")).get("project") or {}
        except (tomllib.TOMLDecodeError, OSError):
            continue
        name, ver = meta.get("name"), meta.get("version")
        if not name or not ver:
            continue                      # 没有 [project] 或 dynamic 版本
        hit = init_version(pp.parent, name)
        if not hit:
            continue
        checked += 1
        init_path, iv = hit
        if iv != ver:
            bad.append((pp.relative_to(ROOT).as_posix(), ver,
                        init_path.relative_to(ROOT).as_posix(), iv))
    print(f"比对 {checked} 个包；版本不一致 {len(bad)} 个")
    for pp, ver, ip, iv in bad:
        print(f"  MISMATCH {pp} = {ver}  vs  {ip} = {iv}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
