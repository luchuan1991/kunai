# -*- coding: utf-8 -*-
"""docs 六类归档迁移 + 全量链接重算。

设计要点
--------
1. 先建 MAP（旧相对路径 -> 新相对路径，均相对仓库根、posix 风格）
2. 再执行物理移动
3. 最后对受影响的 md 重算**所有**本地链接：把链接相对"旧 md 所在目录"解析成
   仓库内绝对目标，经 MAP 映射成新目标，再相对"新 md 所在目录"重算相对路径。
   这样"文档移动"与"目标移动"两种情况一次覆盖。

使用
----
    python tools/migrate_docs.py --dry     # 只看计划，不动文件
    python tools/migrate_docs.py           # 实际执行
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------------------
# 迁移映射：docs 根文件 -> 六类子目录
# ---------------------------------------------------------------------------
DOCS_TO_CATEGORY: dict[str, str] = {
    # arch/ 架构与重构
    "CLINICAL_PLATFORM.md": "arch",
    "MIGRATION_FROM_KUNAI.md": "arch",
    "modules.md": "arch",
    "skills.md": "arch",
    "前后端分离与代码保护方案.md": "arch",
    "影像组学平台组件与方案安排.md": "arch",
    "数据接入与模块衔接规范.md": "arch",
    "重构说明.md": "arch",
    # methods/ 方法学
    "figure工作台_配图方案与ChatGPT提示词.md": "methods",
    "paper_kunai_tool_framework.md": "methods",
    "solutions.md": "methods",
    "临床研究全流程工作台.md": "methods",
    "医学AI通用技术资产库.md": "methods",
    "图标库_Codex生成规范.md": "methods",
    "循证写作防幻觉技术指南.md": "methods",
    "期刊可视化与结果图规范.md": "methods",
    "论文类型与功能清单.md": "methods",
    # acceptance/ 验收
    "R引擎启用验收_20261127.md": "acceptance",
    "科研工具全量验收_20261127.md": "acceptance",
    "科研工具真实数据复核_20261127.md": "acceptance",
    "科研平台验收总览_20261127.md": "acceptance",
    # ops/ 部署运维
    "NPU_Linux复现手册.md": "ops",
    "deploy_remote_gpu.md": "ops",
    "算力转售与云端代理规划.md": "ops",
    "维护说明.md": "ops",
    # user/ 上手
    "courses.md": "user",
    "quickstart.md": "user",
}

#: 整目录迁移
DOCS_DIR_MAP: dict[str, str] = {
    "docs/deliverables": "docs/delivery/deliverables",
    "docs/papers": "docs/delivery/papers",
    "docs/methodology": "docs/methods/methodology",
    "docs/refactor": "docs/arch/refactor",
    "webapp/docs/教程": "webapp/content/tutorials",
}

#: webapp/docs 下其余 md（设计文档）→ docs/arch/modules/
WEBAPP_DOCS_TO = "docs/arch/modules"

#: 链接重算的扫描范围（避免波及 skills/ 等自包含内容）
SCAN_ROOTS = ["docs", "webapp", "backend", "frontend"]
SCAN_ROOT_FILES = ["README.md", "ARCHITECTURE.md", "CONTRIBUTING.md"]
PRUNE = {"node_modules", ".venv", ".venv_pnp", ".pytest_cache", "__pycache__",
         "var", "_archive", "_data", "data", "solutions", "pretrain", "figures"}

LINK_RE = re.compile(r"(!?\[[^\]]*\]\()([^)\s]+)(\))")
REF_RE = re.compile(r"^(\s*\[[^\]]+\]:\s*)(\S+)", re.MULTILINE)


def rel(p: Path) -> str:
    return p.relative_to(ROOT).as_posix()


def build_map() -> dict[str, str]:
    """构造 旧相对路径 -> 新相对路径。"""
    m: dict[str, str] = {}
    # 1) docs 根文件按类目归位
    for name, cat in DOCS_TO_CATEGORY.items():
        old = f"docs/{name}"
        if (ROOT / old).is_file():
            m[old] = f"docs/{cat}/{name}"
    # 2) 整目录迁移（含目录下全部文件）
    for old_dir, new_dir in DOCS_DIR_MAP.items():
        od = ROOT / old_dir
        if od.is_dir():
            for f in od.rglob("*.md"):
                m[rel(f)] = new_dir + "/" + f.relative_to(od).as_posix()
            # 目录本身（供链接指向目录时使用）
            m[old_dir] = new_dir
    # 3) webapp/docs 剩余 md -> docs/arch/modules/
    wd = ROOT / "webapp" / "docs"
    if wd.is_dir():
        for f in wd.glob("*.md"):
            m[rel(f)] = f"{WEBAPP_DOCS_TO}/{f.name}"
    return m


def move_all(mapping: dict[str, str], dry: bool) -> list[tuple[str, str]]:
    """按映射移动文件/目录。返回实际 (old,new) 列表。"""
    done: list[tuple[str, str]] = []
    # 先移目录（整目录 rename 更快），再移单文件
    dirs = [(o, n) for o, n in mapping.items() if (ROOT / o).is_dir()]
    files = [(o, n) for o, n in mapping.items() if (ROOT / o).is_file()]
    for old, new in sorted(dirs) + sorted(files):
        src, dst = ROOT / old, ROOT / new
        if not src.exists():
            continue
        if dst.exists() and src.is_file():
            continue
        if not dry:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
        done.append((old, new))
    return done


def is_skippable(link: str) -> bool:
    low = link.lower()
    return (
        not link
        or low.startswith(("http://", "https://", "mailto:", "tel:", "ftp:"))
        or link.startswith(("#", "/", "{{", "<"))
        or link.startswith("data:")
    )


def rewrite_links(mapping: dict[str, str], touched: set[str], dry: bool) -> list[tuple[str, int]]:
    """对受影响 md 重算本地链接。返回 [(文件, 改动条数)]。"""
    report: list[tuple[str, int]] = []

    targets: list[Path] = []
    for base in SCAN_ROOTS:
        b = ROOT / base
        if not b.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(b):
            dirnames[:] = [d for d in dirnames if d not in PRUNE]
            for f in filenames:
                if f.endswith(".md"):
                    targets.append(Path(dirpath) / f)
    for f in SCAN_ROOT_FILES:
        if (ROOT / f).is_file():
            targets.append(ROOT / f)

    for md in targets:
        new_md_rel = rel(md)
        # 该 md 的旧位置（若被移动过）
        old_md_rel = next((o for o, n in mapping.items() if n == new_md_rel), new_md_rel)
        if old_md_rel == new_md_rel and new_md_rel not in touched:
            # md 未动，但仍可能有指向被移动目标的链接 —— 需要处理
            pass
        old_dir = PurePosixPath(old_md_rel).parent
        new_dir = PurePosixPath(new_md_rel).parent

        text = md.read_text(encoding="utf-8")
        count = 0

        def fix(link: str) -> str:
            nonlocal count
            if is_skippable(link):
                return link
            path_part, _, anchor = link.partition("#")
            if not path_part:
                return link
            # 相对旧目录解析
            try:
                old_target = (old_dir / path_part).as_posix()
            except Exception:
                return link
            old_target = str(PurePosixPath(os.path.normpath(old_target))).replace("\\", "/")
            if old_target.startswith("../"):
                # 越出仓库根，跳过
                return link
            # 映射到新目标
            new_target = mapping.get(old_target)
            if new_target is None:
                if not (ROOT / old_target).exists():
                    return link           # 目标本就不存在，保持原样
                new_target = old_target
            # 相对新目录重算
            try:
                new_link = os.path.relpath(ROOT / new_target, ROOT / new_dir.as_posix())
            except ValueError:
                return link
            new_link = new_link.replace("\\", "/")
            if anchor:
                new_link = f"{new_link}#{anchor}"
            if new_link != link:
                count += 1
            return new_link

        new_text = LINK_RE.sub(lambda m: m.group(1) + fix(m.group(2)) + m.group(3), text)
        new_text = REF_RE.sub(lambda m: m.group(1) + fix(m.group(2)), new_text)

        if count and not dry:
            md.write_text(new_text, encoding="utf-8")
        if count:
            report.append((new_md_rel, count))
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true", help="只打印计划")
    args = ap.parse_args()

    mapping = build_map()
    touched = {o for o in mapping}

    if not args.dry:
        # 落盘映射表，供回滚（本仓库无 git，迁移必须可逆）
        import json
        rb = ROOT / "_archive" / "docs_migration_20261129"
        rb.mkdir(parents=True, exist_ok=True)
        (rb / "map.json").write_text(
            json.dumps(mapping, ensure_ascii=False, indent=2), encoding="utf-8")
        (rb / "ROLLBACK.md").write_text(
            "# docs 六类归档回滚表 · 2026-11-29\n\n"
            "`map.json` 记录了本次全部 `旧路径 -> 新路径`。回滚方式：\n\n"
            "```bash\n"
            "python tools/rollback_docs.py\n"
            "```\n\n"
            "脚本按 map.json 的反向顺序把文件移回原位，并同步还原链接与两处代码常量。\n",
            encoding="utf-8")

    moves = move_all(mapping, args.dry)
    print(f"[moves] {len(moves)} 项")
    for o, n in moves:
        print(f"  {o}  ->  {n}")

    rewrites = rewrite_links(mapping, touched, args.dry)
    total = sum(c for _, c in rewrites)
    print(f"\n[links] {len(rewrites)} 个文件、{total} 条链接{'（dry）' if args.dry else '已重写'}")
    for f, c in sorted(rewrites, key=lambda x: -x[1]):
        print(f"  {c:>3}  {f}")


if __name__ == "__main__":
    main()
