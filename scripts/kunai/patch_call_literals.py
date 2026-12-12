"""补齐 read_csv(...) / Path(...) 调用内部的硬编码路径。

前一个补丁只处理「纯赋值且字面量前无左括号」的情况，以避免给 get_param
调用重复包装。但 read_csv("E:/...")、Path("E:/...") 这类是真需要处理的，
单独收敛到本脚本。

对本轮命中的文件，若尚未定义 _KP，则一并注入。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

READ_CSV = re.compile(r"read_csv\(\s*(r?)(['\"])((?:E|D):/kunai[^'\"]*)\2")
PATH_CALL = re.compile(r"Path\(\s*(r?)(['\"])((?:E|D):/kunai[^'\"]*)\2")

HELPER = '''

def _KP(value):
    """把历史 kunai 绝对路径重写为当前仓库根下的路径。

    自包含实现：向上查找 kunai_paths.py 并委托其 legacy_to_current。
    找不到时原样返回，不改变原有行为。
    """
    try:
        import sys as _sys
        from pathlib import Path as _Path
        _here = _Path(__file__).resolve()
        for _p in [_here, *_here.parents]:
            if (_p / "kunai_paths.py").is_file():
                if str(_p) not in _sys.path:
                    _sys.path.insert(0, str(_p))
                from kunai_paths import legacy_to_current
                return legacy_to_current(value)
    except Exception:
        pass
    return value

'''


def inject(text: str) -> str:
    if "def _KP" in text:
        return text
    m = re.search(r"^(?:from|import)\s+\S+.*$", text, re.M)
    if not m:
        return text
    end = text.find("\n", m.end()) + 1
    return text[:end] + HELPER + text[end:]


def main() -> int:
    apply = "--apply" in sys.argv
    files = hits = 0
    for base in ("solutions", "packages"):
        for f in sorted((ROOT / base).rglob("*.py")):
            if "__pycache__" in f.parts:
                continue
            text = f.read_text(encoding="utf-8")
            if "E:/kunai" not in text and "D:/kunai" not in text:
                continue

            n = 0

            def wrap(m):
                nonlocal n
                n += 1
                return f"{m.group(0).split('(')[0]}(_KP({m.group(1)}{m.group(2)}{m.group(3)}{m.group(2)})"

            new = READ_CSV.sub(wrap, text)
            new = PATH_CALL.sub(wrap, new)
            if not n:
                continue

            new = inject(new)
            if "def _KP" not in new:
                print("SKIP(无法注入)", f.relative_to(ROOT))
                continue

            files += 1
            hits += n
            print(f"{'WRITE' if apply else 'WOULD'} {n}x  {f.relative_to(ROOT)}")
            if apply:
                f.write_text(new, encoding="utf-8")

    print(f"\n合计 {hits} 处 / {files} 文件")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
