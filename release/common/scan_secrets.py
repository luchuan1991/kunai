"""发布包密钥门禁：解开桌面客户端 zip，逐个文件扫描模型 Key 与私钥痕迹。

medprotect audit 只在文本文件里找 api_key；这里把 exe、dll、Mach-O 也按字节扫，
并把 UTF-16LE 字符串（.NET 字面量）还原后再扫。任何命中都让退出码非 0。

用法::

    python release/common/scan_secrets.py release/dist/0.2.0/kunai-0.2.0-win-x64.zip [...]
"""
from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

PATTERNS = {
    "sk- 开头的 Key": re.compile(rb"(?<![A-Za-z0-9_])sk-[A-Za-z0-9_-]{20,}"),
    "api_key 字样": re.compile(rb"api[_-]?key", re.IGNORECASE),
    "KUNAI_LLM_ 变量": re.compile(rb"KUNAI_LLM_[A-Z_]+"),
    "Bearer 令牌": re.compile(rb"Bearer\s+[A-Za-z0-9._-]{20,}"),
    "私钥": re.compile(rb"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----"),
}
BANNED_NAMES = (".env", "llm_settings.json", "credentials.json", "account.db")


def scan_bytes(data: bytes) -> list[str]:
    wide = re.sub(rb"([\x20-\x7e])\x00", rb"\1", data)
    return [label for label, rx in PATTERNS.items() if rx.search(data) or rx.search(wide)]


def scan_zip(path: Path) -> list[str]:
    problems = []
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        # 安装程序 .exe 等非 zip 产物：整文件按字节扫
        return [f"{path.name}：{label}" for label in scan_bytes(path.read_bytes())]
    with archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            name = info.filename.replace("\\", "/")
            base = name.rsplit("/", 1)[-1].casefold()
            if base in BANNED_NAMES or base.startswith(".env.") or base.endswith((".key", ".pem", ".p12", ".pfx")):
                problems.append(f"{name}：不应出现的凭据文件")
            for label in scan_bytes(archive.read(info)):
                problems.append(f"{name}：{label}")
    return problems


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if not argv:
        print("用法：scan_secrets.py <包.zip> [...]", file=sys.stderr)
        return 2
    failed = False
    for arg in argv:
        path = Path(arg)
        problems = scan_zip(path)
        if problems:
            failed = True
            print(f"[拒绝] {path}", file=sys.stderr)
            for item in problems:
                print(f"  - {item}", file=sys.stderr)
        else:
            print(f"[通过] {path}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
