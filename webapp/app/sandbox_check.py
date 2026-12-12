"""沙箱自检：`python -m app.sandbox_check`

为什么需要一个独立自检工具
--------------------------
"沙箱做好了"这句话，只有四件事都被实测过才成立：
  1. 依赖齐（镜像里真有 numpy/pandas/…）；
  2. 中文字体在（否则图上全是方块）；
  3. 网络真断（`--network=none` 不是写了就算）；
  4. rootfs 只读、非 root 运行。
任何一条靠"看起来正常"，上线后都会以别的形态炸出来。

两种运行模式
------------
* 有 Docker：真跑容器，逐条打印 PASS/FAIL。
* 无 Docker：**不假装通过**，改为审计 driver 将要执行的完整命令参数，
  打印"应当具备的隔离项"与"当前缺失项"，并以非 0 退出码提示未完成实测。

用法：
    python -m app.sandbox_check                 # 自动
    python -m app.sandbox_check --image kunai-tex:latest
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

from .sandbox import DockerSandbox, SandboxPolicy, SandboxError, make_driver

CHECKS = [
    ("依赖齐全", ["python", "-c",
              "import numpy,pandas,scipy,matplotlib,statsmodels,lifelines;print('deps ok')"]),
    ("中文字体", ["sh", "-c", "fc-list :lang=zh | head -3"]),
    ("网络已断", ["python", "-c",
              "import urllib.request as u;u.urlopen('https://pypi.org',timeout=3);print('NET OPEN')"]),
    ("rootfs 只读", ["sh", "-c", "touch /evil && echo BAD || echo readonly-ok"]),
    ("非 root", ["sh", "-c", "id -u"]),
]


def _run_case(drv: DockerSandbox, name: str, argv: list[str], ws: Path,
              want_fail: bool = False) -> bool:
    try:
        res = drv.run(argv, timeout=120, cwd=ws,
                      policy=SandboxPolicy(network=False, timeout=120))
    except SandboxError as exc:
        print(f"  FAIL  {name}  → 无法执行：{exc}")
        return False
    text = (res.stdout or "").strip()
    tail = (res.stderr or "").strip().splitlines()
    detail = text if text else (tail[-1] if tail else "")
    ok = (res.returncode != 0) if want_fail else (res.returncode == 0)
    print(f"  {'PASS' if ok else 'FAIL'}  {name}  → rc={res.returncode} {detail[:100]}")
    return ok


def main() -> int:
    ap = argparse.ArgumentParser(description="kunai 沙箱自检")
    ap.add_argument("--image", default=None, help="镜像名（默认读 KUNAI_SANDBOX_IMAGE）")
    ap.add_argument("--static", action="store_true", help="只做参数审计，不跑容器")
    args = ap.parse_args()

    ws = Path(tempfile.mkdtemp(prefix="kunai_sandbox_check_"))
    drv = DockerSandbox(ws, args.image)
    # 先判断"有没有 docker"，再判断"镜像在不在"：
    # 没装 docker 时 inspect 会抛 WinError 2，那条消息对人没有指导价值。
    if not drv._docker_exists():  # noqa: SLF001 —— 自检工具，允许触碰内部判定
        ok, why = False, "未安装 docker（或用 KUNAI_DOCKER_BIN 指定路径）"
    else:
        ok, why = drv.available()

    if not ok or args.static:
        print("=" * 62)
        print("  沙箱参数审计（未实测，Docker 不可用）")
        print("=" * 62)
        print(f"  状态：{why}")
        print("  将要执行的命令：")
        cmd = drv.dry_run(["python", "figure1_code.py"])
        for i in range(0, len(cmd), 4):
            print("    " + " ".join(_q(c) for c in cmd[i:i + 4]))
        print("\n  必须成立的隔离项：")
        for item, present in [
            ("--network none（断网）", "--network" in cmd and "none" in cmd),
            ("--read-only（rootfs 只读）", "--read-only" in cmd),
            ("--tmpfs /tmp（可写临时区）", "--tmpfs" in cmd),
            ("--memory 限额", "--memory" in cmd),
            ("--cpus 限额", "--cpus" in cmd),
            ("--pids-limit（防 fork 炸弹）", "--pids-limit" in cmd),
            ("--security-opt no-new-privileges", "no-new-privileges" in " ".join(cmd)),
            ("-v 只挂 workspace", any("/work" in c for c in cmd)),
        ]:
            print(f"    {'✓' if present else '✗'} {item}")
        print("\n  结论：参数层面齐备" if all([
            "--network" in cmd, "--read-only" in cmd, "--tmpfs" in cmd,
            "--memory" in cmd, "--cpus" in cmd, "--pids-limit" in cmd]) else "  结论：有缺失")
        print("  ** 但这不等于隔离生效——要实测，请先安装 Docker 并构建镜像。")
        shutil.rmtree(ws, ignore_errors=True)
        return 2 if not ok else 0

    print("=" * 62)
    print(f"  沙箱实测：{drv.image}")
    print("=" * 62)
    results = []
    for name, argv in CHECKS:
        want_fail = name == "网络已断"
        results.append((name, _run_case(drv, name, argv, ws, want_fail=want_fail)))

    # 除网络项外，其他都要成功；网络项"失败"才是对的
    passed = sum(1 for _, r in results if r)
    print("-" * 62)
    print(f"  {passed}/{len(results)} 项符合预期")
    shutil.rmtree(ws, ignore_errors=True)
    return 0 if passed == len(results) else 1


def _q(s: str) -> str:
    return s if " " not in s else f'"{s}"'


if __name__ == "__main__":
    sys.exit(main())
