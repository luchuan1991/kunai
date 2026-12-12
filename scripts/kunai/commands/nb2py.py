"""Jupyter Notebook -> Python 脚本转换。

提取 code cell 为可执行代码；markdown cell 转为 # 注释；raw cell 忽略。
支持备份原文件、转换后删除原文件、dry-run 预览，默认扫描全仓库（排除归档目录）。
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from scripts.lib.paths import discover_notebooks, resolve_roots


def convert(ipynb: Path, with_outputs: bool = False) -> str:
    """单个 notebook -> .py 文本。code cell 保留，markdown 转注释。"""
    nb = json.loads(Path(ipynb).read_text(encoding="utf-8"))
    lines: list[str] = []
    for cell in nb.get("cells", []):
        src = "".join(cell.get("source", [])).rstrip("\n")
        cell_type = cell.get("cell_type", "code")
        if cell_type == "code":
            if src:
                lines.append(src + "\n")
            if with_outputs and cell.get("outputs"):
                lines.append("# --- cell outputs omitted ---\n")
            lines.append("\n")
        elif cell_type == "markdown":
            for line in src.splitlines():
                lines.append(f"# {line}" if line.strip() else "#")
            lines.append("\n\n")
        # raw cell 忽略
    return "".join(lines)


def _collect(target: str | None, roots: list[Path]) -> list[Path]:
    if not target:
        return discover_notebooks(roots)
    t = Path(target).resolve()
    if t.is_file():
        return [t]
    if t.is_dir():
        return discover_notebooks([t])
    return []


def run(args: argparse.Namespace, logger) -> int:
    targets = _collect(args.target, resolve_roots(args.root))
    if not targets:
        logger.warning("未找到 .ipynb 文件（可用 --root 指定扫描范围）")
        return 0

    ok = skip = 0
    for nb in targets:
        try:
            py_text = convert(nb, with_outputs=args.with_outputs)
        except Exception as exc:  # noqa: BLE001
            logger.error("转换失败 %s: %s", nb, exc)
            skip += 1
            continue

        py_path = nb.with_suffix(".py")
        if args.dry_run:
            logger.info("[dry-run] 将生成: %s", py_path)
        else:
            if args.backup:
                shutil.copy2(nb, nb.with_suffix(".ipynb.bak"))
            py_path.write_text(py_text, encoding="utf-8")
            if args.delete:
                nb.unlink()
                logger.info("已生成 %s，原 notebook 已删除（备份: %s）", py_path, args.backup)
            else:
                logger.info("已生成: %s", py_path)
        ok += 1

    logger.info("完成：转换 %d 个，跳过 %d 个", ok, skip)
    return 0


def build_parser(subparsers: argparse._SubParsersAction, parents=None) -> argparse.ArgumentParser:
    p = subparsers.add_parser("nb2py", help="Jupyter Notebook -> Python 脚本", parents=parents or [])
    p.add_argument("target", nargs="?", help="notebook 文件或目录（默认扫描全仓库）")
    p.add_argument("--with-outputs", action="store_true", help="保留 outputs 占位注释")
    p.add_argument("--backup", action="store_true", help="删除前备份原 .ipynb 为 .bak")
    p.add_argument("--delete", action="store_true", help="转换成功后删除原 .ipynb")
    p.add_argument("--dry-run", action="store_true", help="只报告将生成的文件，不写盘")
    p.set_defaults(func=run)
    return p
