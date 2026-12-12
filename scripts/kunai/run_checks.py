#!/usr/bin/env python3
"""kunai 本地一键 CI 检查（本地等价于 .github/workflows/ci.yml）。

在未关联 GitHub 远端时，可用本脚本在本地跑与 CI 一致的检查：
    1. 资产清单核对（单一事实来源，README 声明值 vs 实测）
    2. 跨包冒烟测试（tests/）
    3. webapp 测试（webapp/tests/）
    4. ruff lint（若已安装）

用法:
    python scripts/run_checks.py            # 全部检查
    python scripts/run_checks.py --skip-lint # 跳过 ruff

退出码: 任一检查失败返回非 0，全部通过返回 0。
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 测试所需 PYTHONPATH（webapp 测试需 import packages 与 webapp）
_ENV = dict(os.environ)
_sep = os.pathsep
_paths = [os.path.join(ROOT, "packages"), os.path.join(ROOT, "webapp")]
_ENV["PYTHONPATH"] = _sep.join(_paths + [_ENV.get("PYTHONPATH", "")])

# 聚合模式屏蔽 matplotlib 图形后端
_ENV["MPLBACKEND"] = "Agg"

# pytest 临时目录放到项目根目录（避开系统 Temp 的批量删除拦截；勿放 _archive/ 下，
# 否则 discover_files 的 _archive 排除规则会把 tmp_path 整体排除导致测试失败）
_PYTEST_TMP = os.path.join(ROOT, ".pytest_tmp")
os.makedirs(_PYTEST_TMP, exist_ok=True)


def _run(cmd: list[str], cwd: str = ROOT, name: str = "") -> int:
    print(f"\n=== [{name or ' '.join(cmd)}] ===", flush=True)
    return subprocess.call(cmd, cwd=cwd, env=_ENV)


def main() -> int:
    ap = argparse.ArgumentParser(description="kunai 本地一键 CI 检查")
    ap.add_argument("--skip-lint", action="store_true", help="跳过 ruff")
    args = ap.parse_args()

    py = sys.executable
    results: list[tuple[str, int]] = []

    # 1. 资产清单核对
    results.append(
        ("asset_inventory", _run([py, "scripts/asset_inventory.py", "--check"]))
    )

    # 2. 跨包冒烟测试
    results.append(
        ("pytest tests/", _run([py, "-m", "pytest", "tests/", "-q", "--basetemp", _PYTEST_TMP]))
    )

    # 3. webapp 测试
    results.append(
        ("pytest webapp/tests/", _run([py, "-m", "pytest", "tests/", "-q", "--basetemp", _PYTEST_TMP], cwd=os.path.join(ROOT, "webapp")))
    )

    # 4. ruff（可选）
    if not args.skip_lint:
        try:
            subprocess.check_call([py, "-m", "ruff", "--version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            print("\n[skip] ruff 未安装，跳过 lint（可 pip install ruff 后重试）", flush=True)
        else:
            results.append(
                ("ruff", _run([py, "-m", "ruff", "check", "packages", "scripts", "tests", "webapp/app",
                               "--exclude", "packages/medllm/skills", "--exclude", "packages/meddl/backbones"]))
            )

    # 汇总
    print("\n" + "=" * 44)
    failed = 0
    for name, code in results:
        status = "PASS" if code == 0 else "FAIL"
        print(f"  {name:<24} {status}")
        if code != 0:
            failed += 1
    print("=" * 44)
    if failed:
        print(f"[FAIL] {failed} 项检查未通过", file=sys.stderr)
        return 1
    print("[PASS] 全部检查通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
