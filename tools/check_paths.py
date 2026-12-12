"""路径不变量检查器。

ARCHITECTURE.md 不变量①：**路径只从 ``kunai_paths`` 出**，业务代码不写绝对路径。

本脚本扫描代码区里的硬编码盘符路径（``E:/kunai``、``D:\\kunai`` 等），
分两类报告：

- **WARN（已被兼容）**：出现在 ``_KP(...)`` / ``legacy_to_current(...)`` 包裹内，
  运行期会被自动重写到当前仓库根，属架构认可的历史兼容写法。
- **ERROR（真违规）**：裸字面量，直接参与 ``Path()`` / ``open()`` / ``read_csv()``
  等调用。在换盘符、换机器、mac/linux 上必然失效。

退出码：发现 ERROR 时为 1，可接入 CI；只有 WARN 时为 0。

用法::

    python tools/check_paths.py
    python tools/check_paths.py --json      # 机器可读
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCAN = ["webapp/app", "packages", "kunai_std", "licensing", "tools",
        "backend", "frontend", "scripts"]
PRUNE = {"node_modules", ".venv", ".venv_pnp", ".pytest_cache", "__pycache__",
         "dist", "build"}

#: 匹配 E:/kunai、D:\kunai、c:/kunai/... 等
PAN_RE = re.compile(r"""['"]([A-Za-z]:[\\/](?:kunai)[^'"]*)['"]""")

#: 包裹形式：外层函数名，命中即视为"已被兼容"
WRAPPED = re.compile(r"(_KP|legacy_to_current)\s*\(")

#: ARCHITECTURE.md 明确允许写死路径的目录：批处理脚本不是库代码，不进 import 链。
#: 命中这些前缀的不计 ERROR，只报 WARN。
ALLOW_HARDCODE = ("scripts/",)


def iter_py() -> list[Path]:
    out: list[Path] = []
    for base in SCAN:
        b = ROOT / base
        if not b.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(b):
            dirnames[:] = [d for d in dirnames if d not in PRUNE]
            out += [Path(dirpath) / f for f in filenames if f.endswith(".py")]
    return out


def scan() -> tuple[list[dict], list[dict]]:
    errors, warns = [], []
    for py in iter_py():
        try:
            lines = py.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        for i, line in enumerate(lines, 1):
            m = PAN_RE.search(line)
            if not m:
                continue
            rec = {"file": py.relative_to(ROOT).as_posix(),
                   "line": i, "path": m.group(1), "code": line.strip()[:120]}
            if any(rec["file"].startswith(p) for p in ALLOW_HARDCODE):
                warns.append(rec)          # 批处理脚本：允许，仅提示
            elif WRAPPED.search(line):
                warns.append(rec)          # 已被 legacy_to_current 兼容
            else:
                errors.append(rec)         # 库代码裸字面量：真违规
    return errors, warns


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    errors, warns = scan()

    if args.json:
        print(json.dumps({"errors": errors, "warns": warns},
                         ensure_ascii=False, indent=2))
    else:
        print(f"扫描 {len(iter_py())} 个 .py")
        print(f"\nERROR（真违规，换机/换平台必失效）: {len(errors)}")
        for r in errors:
            print(f"  {r['file']}:{r['line']}  {r['path']}")
            print(f"      {r['code']}")
        print(f"\nWARN（已被 _KP/legacy_to_current 兼容）: {len(warns)}")
        for r in warns[:15]:
            print(f"  {r['file']}:{r['line']}  {r['path']}")
        if len(warns) > 15:
            print(f"  …还有 {len(warns) - 15} 条")

    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
