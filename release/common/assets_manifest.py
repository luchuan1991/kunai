"""四端分发资源清单的**可执行**校验。

为什么要有这个文件：``assets_manifest.json`` 的注释写着「维护此文件是 release 构建的
前置校验依据」，但此前没有任何构建脚本读它——只有人看。清单一旦没人执行，就会退化成
一份过时的文档：新加的目录忘了 include，或含患者数据的目录忘了 exclude，都无人报警。

现在三个桌面端与 web 端的构建脚本第 1 步都调它，``tests/test_release_layout.py``
也用同一个 ``check()``，两边口径不会分叉。

用法::

    python release/common/assets_manifest.py        # 仓库根执行，退出码非 0 即有阻塞项
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "release" / "common" / "assets_manifest.json"
PYPROJECT = ROOT / "webapp" / "pyproject.toml"

#: 一旦入包就是事故的目录。清单里少了任何一条，校验直接失败。
RED_LINES = ("data", "_data", "var", "webapp/var", "pretrain", "_archive")


def load() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def pyproject_version() -> str:
    m = re.search(r'^\s*version\s*=\s*"([^"]+)"', PYPROJECT.read_text(encoding="utf-8"),
                  re.MULTILINE)
    if not m:
        raise RuntimeError("webapp/pyproject.toml 里找不到 project.version")
    return m.group(1)


def check(root: Path | None = None) -> list[str]:
    """返回阻塞项列表；空列表表示可以出包。"""
    root = root or ROOT
    problems: list[str] = []
    try:
        m = load()
    except (OSError, ValueError) as exc:
        return [f"清单读不出来：{exc}"]

    include = m.get("include") or {}
    exclude = m.get("exclude") or []
    if not isinstance(include, dict) or not include:
        problems.append("include 为空或格式不对（应为 路径→说明 的字典）")

    missing = [p for p in include if not (root / p).exists()]
    if missing:
        problems.append(f"要分发但磁盘上没有：{', '.join(missing)}")

    both = sorted(set(include) & set(exclude))
    if both:
        problems.append(f"同一路径既要求分发又要求排除：{', '.join(both)}")

    lack = [p for p in RED_LINES if p not in exclude]
    if lack:
        problems.append(f"exclude 缺红线目录：{', '.join(lack)}")

    leaked = [p for p in include if p == "var" or p.startswith("var/") or p.endswith("/var")]
    if leaked:
        problems.append(f"运行产物不该随包分发：{', '.join(leaked)}")

    try:
        want = pyproject_version()
        got = str(m.get("version") or "")
        if got != want:
            problems.append(f"清单版本 {got} 与 pyproject {want} 不一致（改版本时只改 pyproject）")
    except Exception as exc:  # noqa: BLE001
        problems.append(f"版本号读不出来：{exc}")

    return problems


def main() -> int:
    problems = check()
    if not problems:
        print("assets_manifest OK")
        return 0
    print("assets_manifest 校验失败：", file=sys.stderr)
    for p in problems:
        print(f"  - {p}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
