"""补丁：修正 27 处失效的路径比较。

原代码用 `if mydir == 'E:/kunai/...'` 判断「是否在使用默认示例数据」。
mydir 经 get_param 重写后已指向当前仓库，该比较恒为 False，提示永久失效。
改为判断配置项是否为空，语义正确，且不依赖任何绝对路径。

用法：
    python _archive/patch_path_compare.py           # 预演
    python _archive/patch_path_compare.py --apply   # 写入
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PATTERN = re.compile(
    r"if mydir == 'E:/kunai/data/imaging/CT':\r?\n"
    r"(?P<indent>[ \t]+)print\('正在使用Zkey数据[^']*'\)"
)

REPLACEMENT = (
    "if not get_param('radio_dir', None):\r\n"
    r"\g<indent>print(f'未配置 radio_dir，使用默认示例数据：{mydir}')"
)


def main() -> int:
    apply = "--apply" in sys.argv
    files = 0
    hits = 0
    for f in sorted(ROOT.glob("solutions/**/*.py")):
        if "__pycache__" in f.parts:
            continue
        with open(f, encoding="utf-8", newline="") as fh:
            text = fh.read()
        if "if mydir == 'E:/kunai" not in text:
            continue
        new_text, n = PATTERN.subn(REPLACEMENT, text)
        if n:
            files += 1
            hits += n
            print(f"{'WRITE' if apply else 'WOULD'} {n}x  {f.relative_to(ROOT)}")
            if apply:
                with open(f, "w", encoding="utf-8", newline="") as fh:
                    fh.write(new_text)
        else:
            print(f"UNMATCHED     {f.relative_to(ROOT)}")
    print(f"\n合计 {hits} 处 / {files} 文件")
    if not apply:
        print("预演模式，未写入。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
