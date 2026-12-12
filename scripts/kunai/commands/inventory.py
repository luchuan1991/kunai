"""仓库文件清单生成。

统计文件数量与体积（按扩展名归类），可选输出 Top N 大文件与 JSON 清单，
用于盘点资产、定位冗余大文件。默认扫描范围与排除策略复用 lib/paths.py。
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from scripts.lib.paths import discover_files, resolve_roots


def _human(size: float) -> str:
    """字节数 -> 人类可读字符串。"""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} PB"


def _norm_exts(raw: list[str] | None) -> list[str] | None:
    if not raw:
        return None
    return [e if e.startswith(".") else f".{e}" for e in raw]


def run(args: argparse.Namespace, logger) -> int:
    roots = resolve_roots(args.root)
    exts = _norm_exts(args.ext)
    files = discover_files(roots, exts)

    if not files:
        logger.warning("未找到文件（根: %s）", ", ".join(str(r) for r in roots))
        return 0

    total_bytes = 0
    counter: Counter = Counter()
    size_by_ext: Counter = Counter()
    records = []
    for p in files:
        try:
            sz = p.stat().st_size
        except OSError:
            sz = 0
        total_bytes += sz
        ext = p.suffix.lower() or "<无扩展名>"
        counter[ext] += 1
        size_by_ext[ext] += sz
        records.append({"path": str(p), "size": sz, "ext": ext})

    if args.format == "json":
        summary = {
            "total": len(files),
            "total_bytes": total_bytes,
            "by_ext": dict(counter),
            "size_by_ext": {k: v for k, v in size_by_ext.items()},
        }
        print(json.dumps({"summary": summary, "files": records}, ensure_ascii=False, indent=2))
        return 0

    logger.info("📦 仓库文件清单")
    logger.info("根: %s", ", ".join(str(r) for r in roots))
    logger.info("总计 %d 个文件，%s", len(files), _human(total_bytes))
    logger.info("─" * 32)
    logger.info("按扩展名:")
    for ext, n in counter.most_common():
        logger.info("  %-12s %6d  %s", ext, n, _human(size_by_ext[ext]))

    if args.top:
        logger.info("─" * 32)
        logger.info("Top %d 大文件:", args.top)
        biggest = sorted(files, key=lambda p: p.stat().st_size, reverse=True)[: args.top]
        for p in biggest:
            logger.info("  %s  %s", _human(p.stat().st_size), p)
    return 0


def build_parser(subparsers: argparse._SubParsersAction, parents=None) -> argparse.ArgumentParser:
    p = subparsers.add_parser("inventory", help="生成仓库文件清单", parents=parents or [])
    p.add_argument("--ext", action="append", help="限定扩展名（可多次，如 md py）；默认全部")
    p.add_argument("--top", type=int, default=0, help="额外列出最大的 N 个文件（0 不列）")
    p.add_argument("--format", choices=["text", "json"], default="text", help="输出格式")
    p.set_defaults(func=run)
    return p
