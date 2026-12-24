"""构建期的代码保护工具链：分层策略、打包命令生成、产物体检。

先看这张表，它决定了「哪些东西根本不需要加密」
--------------------------------------------------
===================================  =====  ==========================================
内容                                  等级   手段
===================================  =====  ==========================================
前端资源（HTML/JS/CSS）               T0     压缩混淆；**不含任何密钥与算法**
API 契约、数据校验、绘图                T1     Nuitka 编译成 .pyd
算法核心（特征、模型结构、评分函数）    T2     Nuitka + 符号剥离；关键函数下沉 Cython
护城河（权重、方法参数空间、决策阈值）  T3     **不落地**，只留服务端
===================================  =====  ==========================================

T3 这一层是最容易做错的。很多人把模型权重打进安装包，再花大力气加密——
权重只要在本地，就一定能被 dump。正确做法是本地只跑推理壳，权重留在服务端，
每次调用带令牌。这既是代码保护，也是授权控制。

两条路线，不要叠加
------------------
**路线 A（推荐）：Nuitka 直接编译。** 源码 → C → 机器码，产物里没有 ``.pyc``，
``pyinstxtractor`` 这类工具直接失效。适合算法层随安装包发布的场景。

**路线 B：PyArmor 加密后保留 .py。** 文件仍是脚本，靠 runtime 解密执行；
体积小、能热更新，适合走 manifest 增量通道的算法包。

两者叠加（先 PyArmor 再 Nuitka）在官方文档里没有可靠路径，收益也远小于
把 T3 搬上云。**别在这上面耗时间。**
"""
from __future__ import annotations

import argparse
import re
import json
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Tier:
    name: str
    paths: tuple[str, ...]
    method: str
    note: str


TIERS: tuple[Tier, ...] = (
    Tier("T0 前端", ("frontend/desktop",), "minify",
         "只放界面与调用逻辑，密钥一律不出后端"),
    Tier("T1 通用", ("packages/medtools", "packages/medreport", "packages/medstat"), "nuitka", ""),
    Tier("T2 核心", ("packages/medml", "packages/meddl", "packages/medradiomics"), "nuitka+strip",
         "符号剥离，避免函数名泄露方法体系"),
    Tier("T3 护城河", ("models/", "weights/"), "server-only",
         "权重与阈值不上本地，走云端令牌调用"),
)

#: 不该被打进客户端的模块（会拖大体积，也没有保护价值）
EXCLUDE_MODULES = (
    "tkinter", "unittest", "pydoc", "doctest", "test", "distutils",
    "setuptools", "pip", "wheel", "email", "http.server",
)


# ---------------------------------------------------------------------------
# 命令生成
# ---------------------------------------------------------------------------
def nuitka_module_cmd(entry: str, outdir: str = "build/protected",
                      extra: tuple[str, ...] = ()) -> list[str]:
    """把模块编译成 ``.pyd``（Windows）/ ``.so``（Linux）。

    ``--module`` 产出可 import 的扩展模块，是算法层最合适的形态：能被
    ``sys.path`` 找到，但反编译难度与 C 扩展相同。
    """
    cmd = [
        sys.executable, "-m", "nuitka",
        "--module", entry,
        "--output-dir=" + outdir,
        "--nofollow-import-to=" + ",".join(EXCLUDE_MODULES),
        "--remove-output",
        "--assume-yes-for-downloads",
        "--quiet",
    ]
    cmd += list(extra)
    return cmd


def nuitka_standalone_cmd(entry: str, outdir: str = "build/app",
                          icon: str = "", extra: tuple[str, ...] = ()) -> list[str]:
    """打独立目录版。

    **不用 ``--onefile``**：onefile 启动时把全部内容解压到 ``%TEMP%``，等于把
    明文摊在磁盘上，前面的加密全白做，而且每次启动都慢几秒。
    """
    cmd = [
        sys.executable, "-m", "nuitka",
        "--standalone",
        "--enable-plugin=pyside6",
        "--windows-console-mode=disable",
        "--output-dir=" + outdir,
        "--nofollow-import-to=" + ",".join(EXCLUDE_MODULES),
        "--assume-yes-for-downloads",
        "--quiet",
    ]
    if icon:
        cmd.append(f"--windows-icon-from-ico={icon}")
    cmd.append(entry)
    cmd += list(extra)
    return cmd


def pyarmor_cmd(src: str, outdir: str = "build/obf", bcc: bool = True) -> list[str]:
    """PyArmor 8 加密。``--enable-bcc`` 把核心转成 C，需 Pro/企业版。"""
    cmd = [sys.executable, "-m", "pyarmor.cli", "gen"]
    if bcc:
        cmd.append("--enable-bcc")
    cmd += ["-O", outdir, src]
    return cmd


def frontend_minify_cmd(src: str = "frontend/desktop", outdir: str = "build/web") -> list[str]:
    """前端压缩。用 esbuild：单文件、无 node_modules 树、跨平台二进制。"""
    return ["npx", "--yes", "esbuild", f"{src}/app.js",
            "--minify", "--bundle", f"--outfile={outdir}/app.min.js"]


# ---------------------------------------------------------------------------
# 产物体检
# ---------------------------------------------------------------------------
def _credential_artifact(path: Path) -> bool:
    name = path.name.casefold()
    if (name in {"llm_settings.json", "compute.json", "account.db", "auth.json",
                 ".env", "credentials.json"} or name.startswith((".env.", "account.db-", ".kunai-private-"))
            or name.endswith((".key", ".pem", ".pfx", ".p12"))):
        return True
    # Native .NET string literals are typically UTF-16LE. Never report matched bytes.
    patterns = (rb"(?<![a-zA-Z0-9_])sk-[a-zA-Z0-9_-]{20,}", rb"(?:dpapi1|aes1):[a-zA-Z0-9/+]{32,}",
                rb"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----")
    with path.open("rb") as stream:
        overlap = b""
        while chunk := stream.read(1024 * 1024):
            buf = overlap + chunk
            wide = re.sub(rb"([\x20-\x7e])\x00", rb"\1", buf)
            if any(re.search(p, buf) or re.search(p, wide) for p in patterns):
                return True
            overlap = buf[-256:]
    return False


def audit(build_dir: Path) -> dict[str, object]:
    """检查产物里有没有低级泄露：残留源码、调试符号、明文密钥。"""
    findings: list[str] = []
    py_files: list[str] = []
    pyc_files: list[str] = []
    big_files: list[dict[str, object]] = []

    text_hits = []
    for path in build_dir.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(build_dir).as_posix()
        if _credential_artifact(path):
            text_hits.append(f"{rel} ← 凭据文件或密钥特征")
        if path.suffix == ".py":
            py_files.append(rel)
        elif path.suffix in (".pyc", ".pyo"):
            pyc_files.append(rel)
        size_mb = path.stat().st_size / 1e6
        if size_mb > 50:
            big_files.append({"file": rel, "mb": round(size_mb, 1)})

    if py_files:
        findings.append(f"残留 {len(py_files)} 个 .py 源码文件，未编译即发布等于公开代码")
    if pyc_files:
        findings.append(f"残留 {len(pyc_files)} 个 .pyc，可被 pyinstxtractor 反编译")
    if any(".dist" in f or "dist/" in f for f in py_files):
        findings.append("发现 dist 目录：确认没有把 --onefile 的中间产物一起打包")

    for pattern in ("api_key", "secret_key", "sk-", "BEGIN PRIVATE KEY"):
        for path in build_dir.rglob("*"):
            if path.is_file() and path.suffix in (".json", ".txt", ".js", ".ini", ".yaml"):
                try:
                    if pattern in path.read_text(encoding="utf-8", errors="ignore"):
                        text_hits.append(f"{path.relative_to(build_dir)} ← {pattern}")
                except OSError:
                    continue

    return {
        "dir": str(build_dir),
        "passed": not (py_files or pyc_files or text_hits),
        "py_sources": py_files[:20],
        "pyc": pyc_files[:20],
        "secrets": sorted(set(text_hits))[:20],
        "large": sorted(big_files, key=lambda d: -float(d["mb"]))[:10],
        "findings": findings,
    }


def plan_text() -> str:
    lines = ["kunai 代码保护分层计划", "=" * 60]
    for tier in TIERS:
        lines.append(f"\n[{tier.name}] 手段：{tier.method}")
        lines.append("  路径：" + "、".join(tier.paths))
        if tier.note:
            lines.append("  说明：" + tier.note)
    lines.append("\n构建顺序：T0 压缩 → T1/T2 编译 → T3 确认未打包 → 体检 → 签名")
    return "\n".join(lines)


def write_integrity_manifest(root: Path, key: bytes) -> Path:
    """生成 ``integrity.json``，供 :class:`medprotect.guard.IntegrityGuard` 校验。"""
    from .guard import build_manifest, seal_manifest

    manifest = build_manifest(root, patterns=("*.pyd", "*.so", "*.pyc", "*.json", "*.dll"))
    target = root / "integrity.json"
    target.write_text(seal_manifest(manifest, key), encoding="utf-8")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="medprotect.build", description="kunai 构建期保护工具")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("plan", help="打印分层保护计划")

    p_nk = sub.add_parser("nuitka", help="生成 Nuitka 命令")
    p_nk.add_argument("entry")
    p_nk.add_argument("--module", action="store_true", help="编译为 .pyd 而非 exe")
    p_nk.add_argument("--out", default="build/protected")
    p_nk.add_argument("--run", action="store_true", help="直接执行（需已装 nuitka）")

    p_pa = sub.add_parser("pyarmor", help="生成 PyArmor 命令")
    p_pa.add_argument("src")
    p_pa.add_argument("--out", default="build/obf")
    p_pa.add_argument("--no-bcc", action="store_true")

    p_audit = sub.add_parser("audit", help="体检产物目录")
    p_audit.add_argument("dir", nargs="?", default="build")
    p_audit.add_argument("--json", action="store_true")

    p_int = sub.add_parser("integrity", help="生成完整性清单")
    p_int.add_argument("dir")
    p_int.add_argument("--key", default="", help="HMAC 密钥；留空则从环境变量读取")

    args = parser.parse_args(argv)

    if args.cmd == "plan":
        print(plan_text())
        return 0

    if args.cmd == "nuitka":
        cmd = (nuitka_module_cmd(args.entry, args.out) if args.module
               else nuitka_standalone_cmd(args.entry, args.out))
        print(" ".join(cmd))
        if args.run:
            if not shutil.which(sys.executable):
                print("未找到 Python 解释器", file=sys.stderr)
                return 1
            return subprocess.call(cmd)
        return 0

    if args.cmd == "pyarmor":
        print(" ".join(pyarmor_cmd(args.src, args.out, bcc=not args.no_bcc)))
        return 0

    if args.cmd == "audit":
        report = audit(Path(args.dir))
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print(f"目录：{report['dir']}")
            print("结论：" + ("通过" if report["passed"] else "发现问题"))
            for item in report["findings"]:  # type: ignore[union-attr]
                print("  - " + item)
            for item in report["secrets"]:  # type: ignore[union-attr]
                print("  ! 疑似密钥：" + item)
            for item in report["large"]:  # type: ignore[union-attr]
                print(f"  · 大文件 {item['file']} {item['mb']} MB")
        return 0 if report["passed"] else 1

    if args.cmd == "integrity":
        raw = args.key or ""
        if not raw:
            print("缺少 --key（或设置 KUNAI_INTEGRITY_KEY）", file=sys.stderr)
            return 2
        target = write_integrity_manifest(Path(args.dir), raw.encode())
        print(f"已写入 {target}")
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
