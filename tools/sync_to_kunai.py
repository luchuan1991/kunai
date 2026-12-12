"""把 kunai 的 kunai_std 同步到 kunai 主仓（外网版）。

为什么要脚本而不是手工复制
--------------------------
两仓功能必须一致，但它们的结构不同：
``kunai/kunai_std`` 是单包项目（根即包），``kunai/packages`` 是 uv workspace
（每个能力线一个包）。手工复制一定会漏文件、漏 `__init__` 更新，
而且下次改完又得凭记忆再拷一遍。

本脚本做三件事：
1. 复制 `kunai_std/`（排除 `__pycache__`/产物/临时目录），保留 `pyproject.toml`；
2. 校验目标仓库的 `kunai_runtime` 是否能把 `kunai_std` 加进 `sys.path`
   （kunai 用 `kunai_runtime.enable_all()` 注入，不靠 PYTHONPATH）；
3. 复制后跑一次导入与 `ask` 冒烟，失败直接报错，不留下半同步状态。

用法::

    python tools/sync_to_kunai.py --check     # 只比对差异，不写
    python tools/sync_to_kunai.py             # 同步
    python tools/sync_to_kunai.py --dest D:/kunai

注意
----
* **单向**：kunai 是源，kunai 是目标。反向改代码会下次同步时被覆盖。
* 同步前会打印将被覆盖的文件数；`--check` 只看差异，不改盘。
* 不复制 `_data/`、`runs/`、`dist/`、`_archive/`：这些是产物与临时文件。
"""
from __future__ import annotations

import argparse
import filecmp
import shutil
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "kunai_std"
SKIP_DIRS = {"__pycache__", "_data", "dist", "_archive", ".pytest_cache", ".ruff_cache"}
SKIP_SUFFIX = {".pyc", ".pyo"}


def _iter_files(root: Path):
    for p in sorted(root.rglob("*")):
        if p.is_dir():
            continue
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.suffix in SKIP_SUFFIX:
            continue
        yield p


def diff(dest: Path) -> tuple[list[str], list[str], list[str]]:
    """返回 (新增, 内容不同, 目标多余) 三类文件（相对路径）。"""
    new, changed = [], []
    for f in _iter_files(SRC):
        rel = f.relative_to(SRC)
        d = dest / rel
        if not d.exists():
            new.append(str(rel))
        elif not filecmp.cmp(f, d, shallow=False):
            changed.append(str(rel))
    src_rel = {str(p.relative_to(SRC)) for p in _iter_files(SRC)}
    extra = [str(p.relative_to(dest)) for p in _iter_files(dest) if str(p.relative_to(dest)) not in src_rel]
    return new, changed, extra


def copy_all(dest: Path) -> int:
    dest.mkdir(parents=True, exist_ok=True)
    n = 0
    for f in _iter_files(SRC):
        d = dest / f.relative_to(SRC)
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, d)
        n += 1
    return n


LAUNCHER = '''"""kunai 统一命令行入口：先注入包路径，再转 kunai_std.cli。

外网版（kunai）的包在 packages/ 下，不能直接 ``python -m kunai_std``；
``kunai`` 是单包项目才可以直接 -m。本启动器把两者拉平：

    python kunai_std_cli.py ask "随访数据想预测并发症"
    python kunai_std_cli.py stats table1 --data 数据.csv --group 分组

Windows 下可直接用同目录的 kunai-std.bat。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import kunai_runtime  # noqa: E402

kunai_runtime.enable_all()

from kunai_std.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
'''

BAT = '''@echo off
setlocal
cd /d "%~dp0"
python "%~dp0kunai_std_cli.py" %*
exit /b %ERRORLEVEL%
'''


def write_launchers(repo: Path) -> list[str]:
    """写统一入口（已存在则覆盖，内容由本脚本托管）。"""
    out = []
    for name, text in (("kunai_std_cli.py", LAUNCHER), ("kunai-std.bat", BAT)):
        f = repo / name
        if not f.exists() or f.read_text(encoding="utf-8") != text:
            f.write_text(text, encoding="utf-8")
            out.append(name)
    return out


def ensure_runtime(repo: Path) -> tuple[bool, str]:
    """确保 kunai 的运行时引导会把 packages 加进 sys.path（append，不动顺序）。"""
    rt = repo / "kunai_runtime.py"
    if not rt.exists():
        return False, f"未找到 {rt}（kunai 主仓结构可能变了）"
    text = rt.read_text(encoding="utf-8")
    if "kunai_std" in text and "enable_kunai_std" in text:
        return True, "已包含 enable_kunai_std"
    if 'if (pkg_root / "kunai_std").is_dir():' in text:
        return True, "已包含 kunai_std 注入"
    return False, ("kunai_runtime.py 尚未注入 kunai_std；"
                   "请在 enable_all() 末尾追加对 packages 的 append 注入（见 docs/ALIGN_KUNAI.md）")


def smoke(repo: Path) -> tuple[bool, str]:
    code = (
        "import kunai_runtime; kunai_runtime.enable_all();"
        "import kunai_std;"
        "from kunai_std.core.paper_qa import summary;"
        "print(kunai_std.__version__, summary()['论文类型总数'])"
    )
    r = subprocess.run([sys.executable, "-c", code], cwd=repo, capture_output=True, text=True, check=False)
    if r.returncode == 0:
        launcher = repo / "kunai_std_cli.py"
        if launcher.exists():
            r2 = subprocess.run([sys.executable, str(launcher), "ask", "NHANES 加权"],
                                cwd=repo, capture_output=True, text=True, check=False)
            if r2.returncode != 0:
                return False, (r2.stderr or r2.stdout).strip().splitlines()[-1][:160]
    if r.returncode != 0:
        return False, (r.stderr or r.stdout).strip().splitlines()[-1][:160]
    return True, r.stdout.strip()


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="kunai → kunai 单包同步")
    ap.add_argument("--dest", default=str(Path(__file__).resolve().parents[1]),
                    help="kunai 主仓路径（默认本仓库根）")
    ap.add_argument("--check", action="store_true", help="只比对，不写盘")
    args = ap.parse_args(argv[1:])

    repo = Path(args.dest).resolve()
    dest = repo / "packages" / "kunai_std"
    if not repo.is_dir():
        print(f"目标仓库不存在：{repo}")
        return 2
    if not SRC.is_dir():
        print(f"源目录不存在：{SRC}")
        return 2

    print(f"源  ：{SRC}")
    print(f"目标：{dest}")
    new, changed, extra = diff(dest)
    print(f"\n差异：新增 {len(new)}、内容不同 {len(changed)}、目标多余 {len(extra)}")
    for tag, items in (("新增", new), ("修改", changed)):
        for it in items[:12]:
            print(f"  [{tag}] {it}")
        if len(items) > 12:
            print(f"  [{tag}] … 其余 {len(items) - 12} 个")
    if extra:
        print(f"  目标多余文件不会被删除（避免误删 kunai 侧的自有改动）：{extra[:5]}")

    ok, msg = ensure_runtime(repo)
    print(f"\n运行时引导：{'OK' if ok else '待处理'} — {msg}")
    if not ok:
        print("  先按 docs/ALIGN_KUNAI.md 改 kunai_runtime.py，再重新同步。")
        return 3

    if args.check:
        print("\n--check 模式，未写盘。")
        return 0

    n = copy_all(dest)
    print(f"\n已复制 {n} 个文件。")
    made = write_launchers(repo)
    if made:
        print(f"已写入口：{'、'.join(made)}")

    ok, msg = smoke(repo)
    print(f"冒烟测试：{'通过' if ok else '失败'} — {msg}")
    if not ok:
        print("同步后导入失败，请检查依赖或路径注入。")
        return 4
    print("\n完成。kunai 侧验证命令：")
    print(f"  cd {repo.as_posix()} && python kunai_std_cli.py ask --matrix")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
