"""kunai 发布打包器：PyArmor 加密 → 计算哈希 → 生成带签名的 manifest。

用法
----
    # 1) 加密核心算法包（默认只加密 medstat / medml / meddl）
    python pack.py build --version 1.0.0 --packages medstat medml meddl

    # 2) 只重算哈希与签名（改了几行代码又想重发时用）
    python pack.py manifest --dir release/1.0.0 --version 1.0.0

产物
----
    release/<version>/
        obf/                  # 加密后的代码，直接替换进安装包
        manifest.json         # 客户端拉取用，含逐文件 sha256
        manifest.sig          # Ed25519 对 manifest 的签名（独立文件便于校验）

增量更新原理
------------
manifest 里每个文件记录 sha256 与 size，客户端只下载哈希不一致的文件。
对医生机器（网络差、动辄 3GB 安装包）这一点是刚需：核心算法包通常只有
几 MB，全量重下不可接受。
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
PRIV_PATH = BASE / "signing_ed25519.pem"

DEFAULT_PACKAGES = ["medstat", "medml", "meddl"]


def _require_pyarmor() -> str:
    for name in ("pyarmor", "pyarmor.exe"):
        path = shutil.which(name)
        if path:
            return path
    raise SystemExit(
        "未找到 pyarmor。安装：pip install pyarmor\n"
        "注意：绑定机器码与到期限制需要 PyArmor 8 Pro 授权。"
    )


def build(version: str, packages: list[str], out_root: Path) -> Path:
    """调 PyArmor 加密指定包，返回输出目录。"""
    pyarmor = _require_pyarmor()
    out = out_root / version
    obf = out / "obf"
    obf.mkdir(parents=True, exist_ok=True)

    for pkg in packages:
        src = ROOT / "packages" / pkg
        if not src.is_dir():
            raise SystemExit(f"包不存在：{src}")
        print(f"[encrypt] {pkg} ...")
        cmd = [pyarmor, "gen", "-O", str(obf / pkg), "--recursive", str(src)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print(r.stdout)
            print(r.stderr, file=sys.stderr)
            raise SystemExit(f"PyArmor 加密失败：{pkg}")
        print(f"[encrypt] {pkg} 完成 → {obf / pkg}")

    print("\n提示：PyInstaller 打包时须把 obf/ 作为数据目录带入，并保留 "
          "pyarmor_runtime 的 .pyd/.so，否则运行时报 runtime 缺失。")
    return out


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_manifest(root: Path, version: str, min_client: str = "1.0.0") -> dict:
    """扫描目录生成文件清单。跳过 manifest 自身与缓存。"""
    skip = {"manifest.json", "manifest.sig"}
    files: dict[str, dict] = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.name in skip or "__pycache__" in p.parts:
            continue
        files[p.relative_to(root).as_posix()] = {
            "sha256": _sha256(p),
            "size": p.stat().st_size,
        }
    return {
        "version": version,
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "min_client": min_client,
        "file_count": len(files),
        "total_size": sum(v["size"] for v in files.values()),
        "files": files,
    }


def sign_manifest(manifest: dict, out_dir: Path) -> None:
    try:
        from cryptography.hazmat.primitives import serialization
    except ImportError as exc:
        raise SystemExit("需要 cryptography：pip install cryptography") from exc

    if not PRIV_PATH.exists():
        raise SystemExit(f"缺少私钥：{PRIV_PATH}（先在 server.py 里 --genkey）")

    body = json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode()
    sk = serialization.load_pem_private_key(PRIV_PATH.read_bytes(), password=None)
    sig = sk.sign(body)

    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "manifest.sig").write_text(
        base64.urlsafe_b64encode(sig).decode(), encoding="utf-8"
    )
    print(f"manifest 已签名 → {out_dir / 'manifest.json'}")
    print(f"文件数 {manifest['file_count']}，总大小 "
          f"{manifest['total_size'] / 1024 / 1024:.1f} MB")


def diff(old_dir: Path, new_manifest: dict) -> list[str]:
    """列出相对旧版本的变更文件，用于发版前自查。"""
    old_p = old_dir / "manifest.json"
    if not old_p.exists():
        return sorted(new_manifest["files"])
    old = json.loads(old_p.read_text(encoding="utf-8"))["files"]
    changed = [f for f, v in new_manifest["files"].items()
               if old.get(f, {}).get("sha256") != v["sha256"]]
    removed = [f for f in old if f not in new_manifest["files"]]
    print(f"新增/变更 {len(changed)} 个，删除 {len(removed)} 个")
    for f in changed[:10]:
        print(f"  M {f}")
    return changed


def main() -> None:
    ap = argparse.ArgumentParser(description="kunai 发布打包器")
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="PyArmor 加密并生成签名清单")
    b.add_argument("--version", required=True)
    b.add_argument("--packages", nargs="+", default=DEFAULT_PACKAGES)
    b.add_argument("--out", default=str(BASE / "release"))

    m = sub.add_parser("manifest", help="仅重算哈希与签名")
    m.add_argument("--dir", required=True)
    m.add_argument("--version", required=True)
    m.add_argument("--min-client", default="1.0.0")

    args = ap.parse_args()
    if args.cmd == "build":
        out = build(args.version, args.packages, Path(args.out))
        man = build_manifest(out, args.version)
        sign_manifest(man, out)
    else:
        d = Path(args.dir)
        man = build_manifest(d, args.version, args.min_client)
        sign_manifest(man, d)


if __name__ == "__main__":
    main()
