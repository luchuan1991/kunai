"""示例脚本运行器。

上游示例脚本隐含了两个「上游仓库里成立、装到别处不成立」的前提，这里统一补齐，
脚本本身一行不改：

1. **``figures/`` 目录已存在**：部分脚本直接 ``plt.savefig('figures/xxx.png')`` 而不建目录。
2. **本机装有 LaTeX**：7 个脚本把 ``text.usetex`` 设为 True，Windows/kunai 环境通常没有 LaTeX。

当检测不到 LaTeX 时，把 ``text.usetex`` 静默降级为 matplotlib 自带 mathtext 渲染
（图形结构与配色不变，仅数学标签的字形略有差异）；需要严格还原时设
``FIG4SCI_STRICT_TEX=1`` 或命令行加 ``--strict-tex``。
"""

from __future__ import annotations

import os
import runpy
import shutil
import sys
from pathlib import Path

_TEX_FLAGS = ("FIG4SCI_STRICT_TEX",)


def latex_available() -> bool:
    """检测本机是否有可用的 latex 可执行文件。"""
    return any(shutil.which(exe) for exe in ("latex", "latex.exe"))


def patch_usetex() -> None:
    """mathtext 降级补丁：关闭 usetex，并把 mathtext 不认的宏换成等价写法。

    - ``text.usetex=True`` 的写入统一改成 False（matplotlib 全局生效）；
    - ``\\texttt{...}`` → ``\\mathtt{...}``：mathtext 无 ``\\texttt``，但有 ``\\mathtt``，
      字形同为等宽，视觉差异极小。
    """
    import matplotlib  # noqa: PLC0415 —— 延迟到确定要打补丁时再导入
    from matplotlib.text import Text  # noqa: PLC0415

    original_setitem = matplotlib.RcParams.__setitem__

    def patched(self, key, value):  # type: ignore[no-untyped-def]
        if key == "text.usetex" and value:
            value = False
        return original_setitem(self, key, value)

    matplotlib.RcParams.__setitem__ = patched  # type: ignore[method-assign]

    original_set_text = Text.set_text

    def set_text(self, s):  # type: ignore[no-untyped-def]
        if isinstance(s, str) and "\\texttt" in s:
            s = s.replace("\\texttt{", "\\mathtt{")
        return original_set_text(self, s)

    Text.set_text = set_text  # type: ignore[method-assign]


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("用法：python -m fig4sci._runner <script.py>", file=sys.stderr)
        return 2

    script = Path(args[0]).resolve()
    if not script.is_file():
        print(f"错误：找不到脚本 {script}", file=sys.stderr)
        return 2

    workdir = script.parent
    sys.path.insert(0, str(workdir))
    os.chdir(workdir)  # 让脚本里的 ./figures 相对路径落在脚本所在目录
    (workdir / "figures").mkdir(parents=True, exist_ok=True)

    # 交给被运行脚本的 sys.argv 必须干净：只有脚本自身，否则带 argparse 的脚本会报错
    sys.argv = [str(script)]

    strict = any(os.getenv(flag, "").strip() not in ("", "0", "false") for flag in _TEX_FLAGS)
    if not latex_available() and not strict:
        patch_usetex()
        print(
            "[fig4sci] 未检测到 LaTeX，text.usetex 已降级为 mathtext 渲染"
            "（设 FIG4SCI_STRICT_TEX=1 可关闭该降级）",
            file=sys.stderr,
        )

    runpy.run_path(str(script), run_name="__main__")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
