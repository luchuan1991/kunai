"""kunai 环境自检。

设计要点：
  1. 结构检查与依赖检查严格分开。包能否被找到用 find_spec（不执行模块代码），
     依赖是否缺失单独查版本，避免把「缺 numpy」误报成「目录结构坏了」。
  2. 只用标准库，不引入新依赖，保证在裸环境里也能跑起来。
  3. 输出纯文本，可直接粘贴给他人求助。

用法：
    python doctor.py
    kunai doctor        （安装为命令后）
退出码：全部通过为 0，存在 FAIL 为 1。
"""
from __future__ import annotations

import importlib
import importlib.util
import platform
import sys
from importlib import metadata

from kunai_paths import data_dir, repo_root

OK, WARN, FAIL = "OK  ", "WARN", "FAIL"

#: 核心依赖及期望版本。GPU 相关（torch）不列入硬性要求。
CORE_DEPS = {
    "numpy": "2.5.2",
    "scipy": "1.18.0",
    "pandas": "2.3.3",
    "sklearn": "1.9.0",
    "lifelines": "0.30.3",
}

#: 用于验证路径注入是否生效的代表性包
PROBE_PACKAGES = ["medcausal", "medml", "medkg", "medbio"]


def _row(status: str, name: str, detail: str = "") -> str:
    return f"[{status}] {name:<26} {detail}"


def check_python() -> tuple[str, str]:
    """3.13 与锁文件一致（OK）；3.11/3.12 能跑但锁文件没验证过（WARN）；其余 FAIL。"""
    v = sys.version_info
    ver = f"{v.major}.{v.minor}.{v.micro}"
    if (v.major, v.minor) == (3, 13):
        return OK, f"{ver}（{sys.executable}）"
    if (3, 11) <= (v.major, v.minor) < (3, 13):
        return WARN, f"{ver} 可用，推荐 3.13（锁文件按 3.13 实测）"
    return FAIL, f"需要 Python 3.11–3.13（推荐 3.13），当前 {ver}"


def check_platform() -> tuple[str, str]:
    if platform.system() != "Windows":
        return WARN, f"{platform.system()} 非当前支持平台，部分脚本依赖 Windows 路径约定"
    return OK, f"{platform.system()} {platform.release()}"


def check_repo() -> tuple[str, str]:
    root = repo_root()
    need = ["packages", "solutions", "skills"]
    missing = [n for n in need if not (root / n).is_dir()]
    if missing:
        return FAIL, f"{root} 缺少目录：{', '.join(missing)}"
    return OK, str(root)


def check_import_path() -> tuple[str, str]:
    """只验证包能否被定位，不执行模块顶层代码。"""
    try:
        import kunai_runtime
        added = kunai_runtime.enable_all(include_medstat=False)
    except Exception as e:
        return FAIL, f"引导失败 {type(e).__name__}: {e}"

    if importlib.util.find_spec("medcausal") is None:
        return FAIL, "注入后仍找不到 medcausal，packages 目录可能不完整"

    found = [m for m in PROBE_PACKAGES if importlib.util.find_spec(m) is not None]
    return OK, f"注入 {len(added)} 条路径，可定位 {len(found)}/{len(PROBE_PACKAGES)} 个代表包"


def check_deps() -> tuple[str, str]:
    missing, mismatched = [], []
    for mod, want in CORE_DEPS.items():
        try:
            got = metadata.version(mod if mod != "sklearn" else "scikit-learn")
        except metadata.PackageNotFoundError:
            missing.append(mod)
            continue
        if got != want:
            mismatched.append(f"{mod} {got}≠{want}")
    if missing:
        return FAIL, f"未安装：{', '.join(missing)}；执行 pip install -r requirements-cpu.txt"
    if mismatched:
        return WARN, "版本与锁定值不符：" + "; ".join(mismatched)
    return OK, "全部匹配 requirements-cpu.txt"


def check_data() -> tuple[str, str]:
    d = data_dir()
    if not d.is_dir():
        return WARN, f"数据目录不存在：{d}（自备数据请放此处，参考 DATA_LAYOUT.md）"
    files = sum(1 for p in d.rglob("*") if p.is_file())
    if files == 0:
        return WARN, f"{d} 为空"
    return OK, f"{d}（{files} 个文件）"


def check_gpu() -> tuple[str, str]:
    if importlib.util.find_spec("torch") is None:
        return WARN, "未安装 torch；深度学习方案不可用，统计/机器学习不受影响"
    try:
        import torch
        if torch.cuda.is_available():
            return OK, f"CUDA 可用，{torch.cuda.get_device_name(0)}"
        return WARN, "torch 已装但 CUDA 不可用，深度学习将走 CPU"
    except Exception as e:
        return WARN, f"torch 导入异常 {type(e).__name__}"


CHECKS = [
    ("Python 版本", check_python),
    ("运行平台", check_platform),
    ("仓库结构", check_repo),
    ("包导入路径", check_import_path),
    ("核心依赖", check_deps),
    ("数据目录", check_data),
    ("GPU 可用性", check_gpu),
]


def main() -> int:
    print("kunai doctor 环境自检")
    print("=" * 72)
    results = []
    for name, fn in CHECKS:
        try:
            status, detail = fn()
        except Exception as e:  # 单项异常不影响其余检查
            status, detail = FAIL, f"检查本身出错 {type(e).__name__}: {e}"
        results.append((name, status))
        print(_row(status, name, detail))

    print("=" * 72)
    fails = sum(1 for _, s in results if s == FAIL)
    warns = sum(1 for _, s in results if s == WARN)
    print(f"结果：{fails} 项失败，{warns} 项警告，{len(results) - fails - warns} 项通过")

    if fails:
        print("\n下一步：先处理 FAIL 项。若为依赖缺失，执行")
        print("  pip install -r requirements-cpu.txt")
    elif warns:
        print("\n可用。WARN 项按需处理，不影响基础功能。")
    else:
        print("\n环境完备。")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
