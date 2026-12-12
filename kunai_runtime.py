"""kunai 运行时引导：统一处理各包的 sys.path 注入。

17 个核心包的目录结构并不一致，这里按实测结果分三类处理：

1. ``pkg/pkg/`` 布局（medcausal、medkg、medbio 等）：注入 ``packages/<pkg>``
2. 编号子项目集合（medstat）：注入 ``packages/medstat/<NN>_*/src``
3. 混合体（medml）：注入 ``packages/medml``，使 ``medml``、``utils``、
   ``zkey_algo`` 三个顶层模块同时可见

用法：
    import kunai_runtime
    kunai_runtime.enable_all()

本模块不修改任何文件，只调整当前进程的 sys.path，可重复调用。
"""
from __future__ import annotations

import sys
from pathlib import Path

from kunai_paths import repo_root


def _packages_dir() -> Path:
    return repo_root() / "packages"


def _add(path: Path) -> bool:
    """把目录插入 sys.path 首位（若尚未存在）。返回是否新增。"""
    target = str(path)
    if target in sys.path:
        return False
    sys.path.insert(0, target)
    return True


def enable_kunai_std() -> str:
    """把 ``kunai_std``（kunai 同步过来的标准库）加进 sys.path。

    用 **append** 而不是 insert：``packages/`` 下还有 medstat 这类没有
    ``__init__.py`` 的目录，插到前面会以 namespace package 的形式抢先命中，
    把真正的 med* 包挡住。放末尾只解决 ``import kunai_std``，不影响既有解析顺序。
    """
    pkg_root = _packages_dir()
    if not (pkg_root / "kunai_std").is_dir():
        raise FileNotFoundError(
            f"未找到 packages/kunai_std：{pkg_root / 'kunai_std'}\n"
            "从 kunai 同步：python tools/sync_to_kunai.py"
        )
    target = str(pkg_root)
    if target not in sys.path:
        sys.path.append(target)
    return target


def enable_all(include_medstat: bool = True) -> list[str]:
    """注入全部包路径，返回本次新增的目录列表。

    ``include_medstat=False`` 时跳过 medstat 的 18 个子项目，
    适合只需要其他包的轻量场景。
    """
    added: list[str] = []
    pkg_root = _packages_dir()
    if not pkg_root.is_dir():
        raise FileNotFoundError(f"未找到 packages 目录：{pkg_root}")

    for pkg in sorted(pkg_root.glob("med*")):
        if not pkg.is_dir():
            continue
        if pkg.name == "medstat":
            continue
        if _add(pkg):
            added.append(str(pkg))

    if include_medstat:
        medstat = pkg_root / "medstat"
        if medstat.is_dir():
            for src in sorted(medstat.glob("[0-9][0-9]_*/src")):
                if src.is_dir() and _add(src):
                    added.append(str(src))

    # kunai_std 用 append，避免把 packages/ 顶到前面挡住 pkg/pkg 布局的包
    if (pkg_root / "kunai_std").is_dir() and str(pkg_root) not in sys.path:
        sys.path.append(str(pkg_root))
        added.append(str(pkg_root) + "（kunai_std，追加）")
    return added


def enable_medstat(project: str) -> str:
    """按需注入 medstat 的单个子项目。

    参数为子项目目录名，例如 ``10_survival_analysis``。返回注入的 src 路径。
    单项目注入可避免一次引入 18 个同名包造成命名冲突。
    """
    src = _packages_dir() / "medstat" / project / "src"
    if not src.is_dir():
        available = sorted(p.name for p in (_packages_dir() / "medstat").glob("[0-9][0-9]_*"))
        raise FileNotFoundError(
            f"未找到 medstat 子项目：{project}\n可用项目：{', '.join(available[:6])} ..."
        )
    _add(src)
    return str(src)


def enable_medml() -> str:
    """注入 medml 所在目录，使 medml / utils / zkey_algo 同时可用。"""
    target = _packages_dir() / "medml"
    if not target.is_dir():
        raise FileNotFoundError(f"未找到 medml：{target}")
    _add(target)
    return str(target)


def status() -> dict[str, object]:
    """返回当前引导状态，供 doctor 与排障使用。"""
    return {
        "repo_root": str(repo_root()),
        "packages_dir": str(_packages_dir()),
        "packages_exists": _packages_dir().is_dir(),
        "injected": [p for p in sys.path if str(_packages_dir()) in p],
    }


if __name__ == "__main__":
    added = enable_all()
    print(f"已注入 {len(added)} 个路径")
    for p in added:
        print("  ", p)
