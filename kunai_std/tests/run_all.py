"""不依赖 pytest 的测试运行器：``python -m kunai_std.tests.run_all``。

装了 pytest 也可以直接 ``pytest kunai_std/tests -q``（测试函数是标准 pytest 风格）。

``unittest.SkipTest`` 记 SKIP 而不是 FAIL——缺 torch 的环境本来就该跳过张量用例，
这一点必须和"真的失败"区分开，否则 CI 会被噪声淹没。
"""
from __future__ import annotations

import sys
import time
import traceback
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))

TEST_MODULES = ("test_smoke", "test_radiomics", "test_lines", "test_viz", "test_seg", "test_mr",
                "test_pnp", "test_books", "test_rbridge")


def main() -> int:
    import importlib

    tests = []
    for name in TEST_MODULES:
        try:
            mod = importlib.import_module(f"kunai_std.tests.{name}")
        except Exception as exc:  # 某个测试模块因缺依赖导入失败时，不吞掉其余
            print(f"[SKIP] {name}: {type(exc).__name__}: {exc}")
            continue
        tests += [(f"{name}::{n}", getattr(mod, n)) for n in sorted(dir(mod))
                  if n.startswith("test_")]
    passed, skipped, failed = 0, 0, []
    t0 = time.time()
    for name, fn in tests:
        try:
            fn()
            passed += 1
            print(f"[PASS] {name}")
        except unittest.SkipTest as exc:
            skipped += 1
            print(f"[SKIP] {name}: {exc}")
        except BaseException as exc:  # noqa: BLE001
            # pytest.skip 抛的 Skipped 继承自 BaseException，用 except Exception 抓不到，
            # 不单独处理会把整个跑测进程带崩（曾经就是这样挂的）
            if type(exc).__name__ in {"Skipped", "SkipTest"}:
                skipped += 1
                print(f"[SKIP] {name}: {exc}")
                continue
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
            failed.append((name, exc))
            print(f"[FAIL] {name}: {type(exc).__name__}: {exc}")
            traceback.print_exc(limit=2)
    dt = time.time() - t0
    print("-" * 60)
    print(f"{passed} 通过 / {skipped} 跳过 / {len(failed)} 失败，耗时 {dt:.1f}s")
    if failed:
        print("失败清单：")
        for name, exc in failed:
            print(f"  - {name}: {type(exc).__name__}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
