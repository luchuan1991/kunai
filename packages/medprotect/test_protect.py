"""medprotect 自测：封存、完整性校验、构建体检。

跑法::

    cd packages && python medprotect/test_protect.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from medprotect import build as mb  # noqa: E402
from medprotect import guard as mg  # noqa: E402
from medprotect import strings as ms  # noqa: E402

PASSED = 0
FAILED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASSED
    if cond:
        PASSED += 1
        print(f"✓ {name}" + (f"（{detail}）" if detail else ""))
    else:
        FAILED.append(name)
        print(f"✗ {name} {detail}")


def test_seal() -> None:
    key = b"k" * 32
    data = {"base_url": "https://api.kunai.med/v1", "threshold": 0.42}
    blob = ms.seal_json(data, key)
    check("封存不含明文", b"kunai.med" not in blob and b"0.42" not in blob,
          f"{len(blob)} bytes")
    check("解封还原", ms.unseal_json(blob, key) == data)
    check("错密钥被拒", _raises(lambda: ms.unseal_json(blob, b"w" * 32)))
    tampered = blob[:-1] + bytes([blob[-1] ^ 0xFF])
    check("篡改被拒", _raises(lambda: ms.unseal_json(tampered, key)))


def test_vault() -> None:
    key = b"v" * 32
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "vault.bin"
        v = ms.Vault(path, key)
        v.put("license_server", "https://lic.kunai.med")
        check("保险箱持久化", ms.Vault(path, key).get("license_server") == "https://lic.kunai.med")
        raw = path.read_bytes()
        check("落盘不含明文", b"lic.kunai.med" not in raw)
        v2 = ms.Vault(path, b"x" * 32)
        check("换密钥读空不崩", v2.get("license_server") is None)


def test_integrity() -> None:
    key = b"i" * 32
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "core.pyd").write_bytes(b"MZ-fake-binary")
        (root / "app.json").write_text("{}", encoding="utf-8")
        mb.write_integrity_manifest(root, key)

        report = mg.IntegrityGuard(root, key).check()
        check("完整性通过", report.ok, report.summary())

        (root / "core.pyd").write_bytes(b"MZ-patched")
        check("篡改被检出", _raises(lambda: mg.IntegrityGuard(root, key).check()))

        # 非严格模式只报告不抛
        loose = mg.IntegrityGuard(root, key, strict=False).check()
        check("非严格模式仅报告", not loose.ok and "core.pyd" in loose.modified,
              loose.summary())

        # 清单本身被改：签名对不上
        sealed = (root / "integrity.json").read_text(encoding="utf-8")
        (root / "integrity.json").write_text(sealed.replace("core.pyd", "cor3.pyd"),
                                             encoding="utf-8")
        check("清单被改被拒", _raises(lambda: mg.IntegrityGuard(root, key).check()))


def test_audit() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "app.py").write_text("print(1)", encoding="utf-8")
        (root / "cfg.json").write_text('{"api_key": "sk-leaked"}', encoding="utf-8")
        report = mb.audit(root)
        check("体检发现残留源码", not report["passed"] and report["py_sources"])
        check("体检发现明文密钥", any("sk-" in s for s in report["secrets"]))  # type: ignore[union-attr]

        clean = Path(td) / "clean"
        clean.mkdir()
        (clean / "core.pyd").write_bytes(b"MZ")
        ok = mb.audit(clean)
        check("干净产物通过", ok["passed"], str(ok["findings"]))

    check("计划可输出", "T3" in mb.plan_text())


def test_guard_env() -> None:
    fp = mg.environment_fingerprint()
    check("环境指纹可采集", "platform" in fp and isinstance(fp["debugger"], bool),
          "debugger=" + str(fp["debugger"]))
    cmd = mb.nuitka_module_cmd("packages/medstat", "build/x")
    check("Nuitka 命令含模块编译与排除项",
          "--module" in cmd and any(a.startswith("--nofollow-import-to=") for a in cmd))
    check("拒绝 onefile", "--onefile" not in " ".join(cmd))


def _raises(fn) -> bool:
    try:
        fn()
    except Exception:  # noqa: BLE001
        return True
    return False


def main() -> int:
    test_seal()
    test_vault()
    test_integrity()
    test_audit()
    test_guard_env()
    print(f"\n{PASSED} 通过，{len(FAILED)} 失败")
    if FAILED:
        print("失败项：" + "、".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
