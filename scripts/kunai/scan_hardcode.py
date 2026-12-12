"""精确扫描硬编码 kunai 路径，按「是否已被 get_param 兜住」分级。

分级口径：
  resolved  —— 字面量位于 get_param(...) 调用内，已由 config.py 的路径重写兜住
  compare   —— 出现在 == 比较中，漏改会静默走错分支，属高危
  message   —— print/raise 文案，不影响运行
  docstring —— 三引号内的说明文字
  comment   —— 注释
  assign    —— 独立赋值/传参，需人工处理

用法：python _archive/scan_hardcode_v3.py
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERN = re.compile(r"(E:[\\/]kunai|D:[\\/]kunai|/e/kunai|/d/kunai)")
DIRS = ["packages", "webapp/app", "solutions", "scripts"]
BUCKETS = ["assign", "compare", "message", "docstring", "comment", "resolved"]

buckets = {k: [] for k in BUCKETS}

for d in DIRS:
    for f in (ROOT / d).rglob("*.py"):
        if "__pycache__" in f.parts:
            continue
        try:
            lines = f.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        in_doc = False
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            # 三引号状态切换（含同行开闭的情况按偶数处理）
            n_triple = stripped.count('"""') + stripped.count("'''")
            toggles = n_triple % 2 == 1
            was_in_doc = in_doc
            if toggles:
                in_doc = not in_doc
            if not PATTERN.search(line):
                continue

            rec = (str(f.relative_to(ROOT)), i, stripped[:100])
            if was_in_doc or toggles:
                buckets["docstring"].append(rec)
            elif stripped.startswith("#"):
                buckets["comment"].append(rec)
            elif re.search(r"\b(print|raise|warnings?\.warn)\b", line):
                buckets["message"].append(rec)
            elif re.search(r"[=!]=", line) and "_KP(" not in line:
                buckets["compare"].append(rec)
            elif "get_param(" in line or "_KP(" in line or "_rewrite_legacy_path" in line:
                buckets["resolved"].append(rec)
            else:
                buckets["assign"].append(rec)

LABELS = {
    "assign": "独立赋值/传参（需人工处理）",
    "compare": "路径比较（高危，漏改静默出错）",
    "message": "提示文案（不影响运行）",
    "docstring": "文档串（可留）",
    "comment": "注释（可留）",
    "resolved": "已被 get_param 兜住（无需改）",
}

print("=" * 72)
total = sum(len(v) for v in buckets.values())
print(f"命中总行数 {total}")
for k in BUCKETS:
    files = {p for p, _, _ in buckets[k]}
    print(f"  {LABELS[k]:<28} {len(buckets[k]):>4} 行 / {len(files):>3} 文件")

need = len(buckets["assign"]) + len(buckets["compare"])
print(f"\n仍需人工处理合计: {need} 行")

print("\n=== 高危：路径比较（全部列出）===")
for path, ln, s in buckets["compare"]:
    print(f"{path}:{ln}  {s}")

print("\n=== 独立赋值 Top 25 ===")
for path, ln, s in buckets["assign"][:25]:
    print(f"{path}:{ln}  {s}")
