"""文稿去标识化（PHI 脱敏）。

对文本类文件（.md/.txt/.csv/.json 等）中的常见个人身份信息做掩码处理：
身份证号、手机号、邮箱；姓名需借助词典（--names）替换。

合规与安全设计：
  - 默认 dry-run，仅报告命中数量，不写盘；加 --apply 才写回。
  - 建议用 --out 输出到新文件，避免覆盖原始文稿。
  - 真实患者数据脱敏前仍需完成 IRB 审批与去标识化方案（见平台 README 合规红线）。
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from scripts.lib.io_utils import read_text_robust

_ID_RE = r"(?<!\d)\d{17}[\dXx](?!\d)"
_PHONE_RE = r"(?<!\d)1[3-9]\d{9}(?!\d)"
_EMAIL_RE = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"

_MASK_ID = "【身份证号已脱敏】"
_MASK_PHONE = "【手机号已脱敏】"
_MASK_EMAIL = "【邮箱已脱敏】"
_MASK_NAME = "【姓名已脱敏】"


def mask_text(
    text: str,
    mask_id: bool = True,
    mask_phone: bool = True,
    mask_email: bool = True,
    names: list[str] | None = None,
) -> tuple[str, dict[str, int]]:
    """按规则掩码敏感信息，返回 (新文本, 各类命中计数)。"""
    counts = {"id": 0, "phone": 0, "email": 0, "name": 0}
    if mask_id:
        text, n = re.subn(_ID_RE, _MASK_ID, text)
        counts["id"] = n
    if mask_phone:
        text, n = re.subn(_PHONE_RE, _MASK_PHONE, text)
        counts["phone"] = n
    if mask_email:
        text, n = re.subn(_EMAIL_RE, _MASK_EMAIL, text)
        counts["email"] = n
    if names:
        for name in names:
            if name and name in text:
                text = text.replace(name, _MASK_NAME)
                counts["name"] += 1
    return text, counts


def _load_names(path: str | None) -> list[str]:
    if not path:
        return []
    nf = Path(path)
    if not nf.exists():
        return []
    return [line.strip() for line in nf.read_text(encoding="utf-8").splitlines() if line.strip()]


def run(args: argparse.Namespace, logger) -> int:
    if not args.input:
        logger.error("需提供 input 文件路径")
        return 2
    src = Path(args.input)
    if not src.exists():
        logger.error("文件不存在: %s", src)
        return 2

    text = read_text_robust(src)
    if text is None:
        logger.error("无法读取（编码不支持）: %s", src)
        return 2

    names = _load_names(args.names)
    new_text, counts = mask_text(
        text,
        mask_id=not args.no_id,
        mask_phone=not args.no_phone,
        mask_email=not args.no_email,
        names=names,
    )
    total = sum(counts.values())

    logger.info("📝 脱敏扫描: %s", src)
    logger.info(
        "  身份证 %d · 手机号 %d · 邮箱 %d · 姓名 %d（共 %d 处）",
        counts["id"],
        counts["phone"],
        counts["email"],
        counts["name"],
        total,
    )

    if not args.apply:
        logger.info("[dry-run] 未写盘；加 --apply 并建议指定 --out 以生成脱敏文件")
        return 0

    out = Path(args.out) if args.out else src
    out.write_text(new_text, encoding="utf-8")
    logger.info("已写入: %s", out)
    return 0


def build_parser(subparsers: argparse._SubParsersAction, parents=None) -> argparse.ArgumentParser:
    p = subparsers.add_parser("deid", help="文稿去标识化（身份证/手机号/邮箱脱敏）", parents=parents or [])
    p.add_argument("input", help="待脱敏文本文件")
    p.add_argument("--out", help="输出文件路径（默认覆盖原文件，谨慎）")
    p.add_argument("--names", help="姓名词典文件（每行一个姓名），可选")
    p.add_argument("--no-id", action="store_true", help="不脱敏身份证号")
    p.add_argument("--no-phone", action="store_true", help="不脱敏手机号")
    p.add_argument("--no-email", action="store_true", help="不脱敏邮箱")
    p.add_argument("--apply", action="store_true", help="写回（默认 dry-run）")
    p.set_defaults(func=run)
    return p
