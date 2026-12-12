"""Pyarmor 8.5.8 加密构建（默认关闭，只在发版前按需启用）。

设计原则
--------
1. **当前保持明码**：配置里 ``enabled=false``，脚本默认 dry-run，什么都不做。
2. **目录白名单**：只有 ``targets`` 里列出的目录会被加密，其余照常明文；
   这样入口脚本、路径推导、R 桥接脚本仍可读可调。
3. **设备绑定**：可用 Pyarmor 的 ``--bind-device``（或 outer key）把产物限制在
   指定机器上；机器码在目标设备上取，不写死在本仓。
4. **版本锁死 8.5.8**：不同大版本的加密产物互不兼容，脚本先校验版本再执行。

用法
----
    python tools/protect.py --check          # 检查 pyarmor 版本与配置
    python tools/protect.py --plan           # 打印将要执行的命令（默认）
    python tools/protect.py --build          # 真正加密（需 enabled=true）
    python tools/protect.py --device         # 打印取设备码的命令
    python tools/protect.py --targets kunai_std/stats,kunai_std/ml --build

注意
----
* 加密后 traceback 行号与变量名会变，**排障要在明文环境复现**；
* 被加密的模块不能再用 ``inspect.getsource``（文档生成、自检脚本会失效）；
* R 桥接会写临时 R 脚本并调用 Rscript，那段脚本无法加密，不要放敏感逻辑；
* 发布前先在目标设备跑一遍 ``pytest`` 与 ``kunai-std doctor``。
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CFG_PATH = ROOT / "tools" / "protect.json"


def load_cfg() -> dict:
    if not CFG_PATH.exists():
        raise SystemExit(f"找不到配置：{CFG_PATH}")
    return json.loads(CFG_PATH.read_text(encoding="utf-8"))


def pyarmor_cmd() -> str | None:
    exe = shutil.which("pyarmor")
    if exe:
        return exe
    try:
        import pyarmor  # noqa: F401

        return f"{sys.executable} -m pyarmor"
    except Exception:
        return None


def check(cfg: dict) -> tuple[bool, str]:
    cmd = pyarmor_cmd()
    if not cmd:
        return False, ("未安装 Pyarmor。安装指定版本：\n"
                       "    pip install pyarmor==8.5.8")
    try:
        out = subprocess.run(f"{cmd} --version", shell=True, capture_output=True,
                             text=True, timeout=60).stdout.strip()
    except Exception as exc:
        return False, f"调用 pyarmor 失败：{type(exc).__name__}"
    want = str(cfg.get("pyarmor_version", "8.5.8"))
    if want not in out:
        return False, (f"版本不符：当前 {out or '未知'}，要求 {want}。"
                       "不同大版本的加密产物不兼容，请统一版本")
    return True, f"Pyarmor {out} 就绪"


def targets(cfg: dict) -> list[str]:
    ts = [t for t in (cfg.get("targets") or []) if (ROOT / t).exists()]
    missing = [t for t in (cfg.get("targets") or []) if not (ROOT / t).exists()]
    for m in missing:
        print(f"  ! 配置里的 {m} 不存在，已跳过")
    return ts


def build_cmd(t: str, cfg: dict) -> str:
    out = Path(cfg.get("output_dir", "dist/protected")) / Path(t).name
    parts = [
        "pyarmor gen",
        "--recursive",
        f'--output "{out.as_posix()}"',
        "--platform auto" if cfg.get("platform", "auto") == "auto"
        else f'--platform {cfg["platform"]}',
    ]
    dev = cfg.get("bind_device")
    if dev:
        parts.append(f"--bind-device {dev}")
    parts.append(f'"{t}"')
    return " ".join(parts)


def main(argv: list[str]) -> int:
    cfg = load_cfg()
    args = argv[1:]

    if "--device" in args:
        print("在**目标设备**上执行，取得硬件指纹（机器码）：\n")
        print("    pyarmor-8.5.8 hdinfo          # Windows / Linux")
        print("    pyarmor-8.5.8-<platform> hdinfo\n")
        print("把输出整段贴进 tools/protect.json 的 bind_device 字段，或在命令行用 --device-code 覆盖。")
        print("注意：机器码属于设备凭证，不要写进代码仓库的公共位置。")
        return 0

    ok, msg = check(cfg)
    print(("[OK] " if ok else "[--] ") + msg)

    ts = targets(cfg)
    if "--targets" in args:
        i = args.index("--targets")
        ts = [x.strip() for x in args[i + 1].split(",") if x.strip()]

    if not ts:
        print("\n当前 targets 为空：不加密任何目录（源码全部明码）。")
        print("上线前在 tools/protect.json 的 targets 里填入目录，例如：")
        print('    "targets": ["kunai_std/stats", "kunai_std/ml", "kunai_std/llm"]')
        print("规则：只加密核心算法目录；入口、CLI、配置、R 桥接脚本保持明文，否则无法启动与排障。")
        return 0

    if "--check" in args and not cfg.get("enabled"):
        print("配置 enabled=false：即使有 targets 也不会加密。")
        return 0

    print(f"\n待加密目录（{len(ts)} 个）：")
    for t in ts:
        print(f"  - {t}")
    print("\n将执行：")
    for t in ts:
        print("  " + build_cmd(t, cfg))

    if "--build" not in args:
        if not cfg.get("enabled"):
            print("\nenabled=false，仅打印计划，未执行。改配置为 true 后再 --build。")
        else:
            print("\n这是计划模式；加 --build 才会真正执行。")
        return 0

    if not cfg.get("enabled"):
        print("\n拒绝执行：配置 enabled=false。请确认要加密后再改。")
        return 2
    if not ok:
        print("\n拒绝执行：Pyarmor 版本不满足要求。")
        return 2

    print("\n开始加密……")
    for t in ts:
        cmd = build_cmd(t, cfg).replace("pyarmor gen", pyarmor_cmd() and "pyarmor gen", 1)
        print(f"$ {cmd}")
        rc = subprocess.run(cmd, shell=True, cwd=ROOT).returncode
        if rc != 0:
            print(f"失败：{t}（退出码 {rc}）")
            return rc
    print(f"\n完成，产物在 {cfg.get('output_dir')}/。")
    print("发布前请在目标设备跑 pytest 与 `kunai-std doctor`，并确认授权设备能正常导入。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
