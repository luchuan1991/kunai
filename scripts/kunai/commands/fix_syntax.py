"""Python 语法错误检测与可配置修复。

两阶段闭环：
  1. 编译检测：对每份 .py 用 compile() 检测语法错误，记录文件名 / 行号 / 偏移 / 消息。
  2. 规则修复（可选）：对报错的代码应用 data/fix_rules.toml 中定义的安全机械替换规则，
     每条规则应用后重新编译验证，确保不会引入新错误。

设计原则：
  - 默认仅报告（dry-run），加 --apply 才写回文件，避免破坏性误操作。
  - 规则数据驱动、可裁剪，且必须经受编译回验，杜绝"越修越错"。
  - 原始脚本中的硬编码替换串已迁移至 data/fix_rules.toml，便于按需增删。
"""
from __future__ import annotations

import argparse
from pathlib import Path

from scripts.lib.io_utils import read_text_robust
from scripts.lib.paths import discover_py_files, resolve_roots

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore

RULES_PATH = Path(__file__).resolve().parent.parent / "data" / "fix_rules.toml"


def _compile_ok(text: str) -> tuple[bool, str]:
    """编译源码，返回 (是否通过, 错误信息)。"""
    try:
        compile(text, "<string>", "exec")
        return True, ""
    except SyntaxError as exc:
        msg = f"line {exc.lineno}, offset {exc.offset}: {exc.msg}"
        if exc.text:
            msg += f" | {exc.text.strip()}"
        return False, msg


def load_rules(path: Path = RULES_PATH) -> list[dict]:
    """加载 data/fix_rules.toml 中的修复规则；文件缺失或无法解析则返回空列表。"""
    if not path.exists() or tomllib is None:
        return []
    try:
        with path.open("rb") as fh:
            data = tomllib.load(fh)
    except Exception:  # noqa: BLE001
        return []
    rules: list[dict] = []
    for rule in data.get("rules", []):
        pattern = rule.get("pattern")
        if not pattern:
            continue
        rules.append(
            {
                "name": rule.get("name", "unnamed"),
                "pattern": pattern,
                "replacement": rule.get("replacement", ""),
                "description": rule.get("description", ""),
            }
        )
    return rules


def apply_rules(text: str, rules: list[dict]) -> tuple[str, list[str]]:
    """按顺序应用字面量替换规则，返回 (新文本, 命中规则名列表)。"""
    applied: list[str] = []
    for rule in rules:
        pattern = rule["pattern"]
        if pattern in text:
            text = text.replace(pattern, rule["replacement"])
            applied.append(rule["name"])
    return text, applied


def run(args: argparse.Namespace, logger) -> int:
    rules_path = Path(args.rules) if args.rules else RULES_PATH
    roots = resolve_roots(args.root)
    files = discover_py_files(roots)

    rules = load_rules(rules_path)
    logger.info("扫描 %d 个 .py 文件（根: %s）", len(files), ", ".join(str(r) for r in roots))
    if rules:
        logger.info("已加载 %d 条修复规则（%s）", len(rules), rules_path)
    else:
        logger.info("未加载修复规则，仅做语法检测报告")

    broken: list[tuple[Path, str]] = []
    fixed: list[tuple[Path, list[str]]] = []
    failed: list[tuple[Path, str]] = []

    for p in files:
        text = read_text_robust(p)
        if text is None:
            logger.warning("跳过（无法读取）: %s", p)
            continue
        ok, err = _compile_ok(text)
        if ok:
            continue
        broken.append((p, err))
        if not rules:
            continue
        new_text, applied = apply_rules(text, rules)
        ok2, err2 = _compile_ok(new_text)
        if ok2:
            fixed.append((p, applied))
            if args.apply:
                Path(p).write_text(new_text, encoding="utf-8")
                logger.info("已修复: %s（规则: %s）", p, ", ".join(applied))
            else:
                logger.info("[dry-run] 可修复: %s（规则: %s）", p, ", ".join(applied))
        else:
            failed.append((p, err2))

    # 汇总报告
    logger.info("─" * 40)
    logger.info("扫描文件: %d", len(files))
    logger.info("存在语法错误: %d", len(broken))
    if rules:
        logger.info("规则修复成功: %d%s", len(fixed), "" if args.apply else "（dry-run，未写盘）")
        logger.info("仍无法修复: %d", len(failed))
    for p, err in broken:
        tag = "已修复" if any(p == fp for fp, _ in fixed) else "未修复"
        logger.warning("  [%s] %s — %s", tag, p, err)
    for p, err in failed:
        logger.error("  [失败] %s — 修复后仍报错: %s", p, err)

    # 退出码：仍有无法修复的文件 -> 1；否则 0（dry-run 仅报告也返回 0）
    return 1 if failed else 0


def build_parser(subparsers: argparse._SubParsersAction, parents=None) -> argparse.ArgumentParser:
    p = subparsers.add_parser("fix-syntax", help="检测并（可选）修复 Python 语法错误", parents=parents or [])
    p.add_argument("--apply", action="store_true", help="写回修复后的文件（默认仅报告 dry-run）")
    p.add_argument("--rules", default=None, help="自定义修复规则 TOML 路径（默认 data/fix_rules.toml）")
    p.set_defaults(func=run)
    return p
