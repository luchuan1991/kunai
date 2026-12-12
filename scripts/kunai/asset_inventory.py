#!/usr/bin/env python3
"""kunai 资产清单核对脚本（单一事实来源 / single source of truth）。

统计平台核心资产（包 / 方案 / skill / 文档 / 课程 / 示例）的真实数量，
并可选对比 README 中声明的数字，防止文档与代码漂移。

用法:
    python scripts/asset_inventory.py             # 打印实测资产清单
    python scripts/asset_inventory.py --json      # JSON 输出
    python scripts/asset_inventory.py --check     # 对比声明值，漂移时退出码非 0（供 CI 使用）

设计原则:
    - 零第三方依赖（仅标准库）
    - 只读，不修改任何文件
    - 以「代码 / 资产文件」为唯一事实，README 中声明的数字必须与之保持一致
"""

from __future__ import annotations

import argparse
import json
import os
import sys

# 项目根目录（本脚本位于 <root>/scripts/ 下）
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# README 中声明的数字（须与 README.md 保持一致）。
# 当修改代码导致实测数字变化时，运行 `--check` 会报 DRIFT，此时应同步更新：
#   1. 本 EXPECTED 字典
#   2. README.md 中对应的声明数字
EXPECTED = {
    "packages": 14,            # packages/med* 且含 pyproject.toml 的包数量
    "solutions": 39,           # solutions/sol* 方案目录数
    "skills_platform": 96,     # skills/ 下 SKILL.md 数（kunai 平台自有）
    "skills_opensource": 264,  # packages/medllm/skills/ 下 SKILL.md 数（开源）
}


def count_skill_md(path: str) -> int:
    """统计目录下 SKILL.md 文件数量（一个 SKILL.md = 一个 skill）。"""
    if not os.path.isdir(path):
        return 0
    n = 0
    for _dirpath, _dirnames, files in os.walk(path):
        n += sum(1 for f in files if f == "SKILL.md")
    return n


def count_ext(path: str, ext: str) -> int:
    """统计目录下指定扩展名文件数量。"""
    if not os.path.isdir(path):
        return 0
    n = 0
    for _dirpath, _dirnames, files in os.walk(path):
        n += sum(1 for f in files if f.endswith(ext))
    return n


def measure() -> dict:
    """实测各资产数量。"""
    pkgs_dir = os.path.join(ROOT, "packages")
    packages = [
        d for d in os.listdir(pkgs_dir)
        if d.startswith("med")
        and os.path.isdir(os.path.join(pkgs_dir, d))
        and os.path.exists(os.path.join(pkgs_dir, d, "pyproject.toml"))
    ]
    sols_dir = os.path.join(ROOT, "solutions")
    solutions = [
        d for d in os.listdir(sols_dir)
        if d.startswith("sol") and os.path.isdir(os.path.join(sols_dir, d))
    ]

    skills_platform = count_skill_md(os.path.join(ROOT, "skills"))
    skills_opensource = count_skill_md(os.path.join(ROOT, "packages", "medllm", "skills"))

    result = {
        "packages": len(packages),
        "solutions": len(solutions),
        "skills_platform": skills_platform,
        "skills_opensource": skills_opensource,
        "skills_total": skills_platform + skills_opensource,
        "docs": count_ext(os.path.join(ROOT, "docs"), ".md"),
        "courses": count_ext(os.path.join(ROOT, "courses"), ".md"),
        "examples": count_ext(os.path.join(ROOT, "examples"), ".py"),
    }
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description="kunai 资产清单核对（单一事实来源）")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出")
    ap.add_argument("--check", action="store_true", help="对比 README 声明值，漂移时退出码非 0")
    args = ap.parse_args()

    m = measure()

    if args.json:
        print(json.dumps(m, ensure_ascii=False, indent=2))
        return 0

    print("kunai 资产清单（实测）")
    print("=" * 44)
    rows = [
        ("核心包（packages/med*）", m["packages"], EXPECTED.get("packages")),
        ("端到端方案（solutions/sol*）", m["solutions"], EXPECTED.get("solutions")),
        ("平台 skill（skills/）", m["skills_platform"], EXPECTED.get("skills_platform")),
        ("开源 skill（medllm/skills/）", m["skills_opensource"], EXPECTED.get("skills_opensource")),
        ("skill 合计", m["skills_total"], None),
        ("文档（docs/*.md）", m["docs"], None),
        ("课程（courses/*.md）", m["courses"], None),
        ("示例（examples/*.py）", m["examples"], None),
    ]
    for name, actual, declared in rows:
        if declared is None:
            print(f"  {name:<26} {actual}")
        else:
            flag = "OK" if actual == declared else "DRIFT"
            print(f"  {name:<26} {actual:>4}  (声明 {declared})  [{flag}]")

    if args.check:
        drift = [
            k for k in ("packages", "solutions", "skills_platform", "skills_opensource")
            if m[k] != EXPECTED[k]
        ]
        if drift:
            print(
                f"\n[FAIL] README 声明值与实测漂移: {drift}",
                file=sys.stderr,
            )
            print(
                "       请运行 `python scripts/asset_inventory.py` 查看实测值，"
                "并同步更新 README.md 与本脚本的 EXPECTED。",
                file=sys.stderr,
            )
            return 1
        print("\n[PASS] README 声明值与实测一致。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
