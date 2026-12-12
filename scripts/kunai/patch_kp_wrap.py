"""补丁：把 solutions/packages 中剩余的 kunai 绝对路径字面量统一包一层解析。

处理对象：赋值语句里的 'E:/kunai/...' 字符串（dataset.py 的默认标签路径、
preprocess_*.py 的默认目录等）。行尾注释、docstring、print 文案不动。

做法：字面量 -> _KP(字面量)，并在文件头注入 _KP 定义（自包含，不依赖导入顺序）。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# 只匹配引号包裹、以 E:/kunai 或 D:/kunai 开头的字面量。
# 必须把可选的 r/R 前缀一起捕获：若只替换引号部分，r'E:/...' 会变成 r_KP(...)，
# 语法合法但运行时 NameError，且 ruff 与 py_compile 都发现不了。
LITERAL = re.compile(r"""(r?)('|")E:/(kunai[^'"]*)\2""")
ASSIGN = re.compile(r"^\s*[A-Za-z_][A-Za-z0-9_]*\s*=")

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


def main() -> int:
    apply = "--apply" in sys.argv
    files = 0
    hits = 0
    for base in ("solutions", "packages"):
        for f in sorted((ROOT / base).rglob("*.py")):
            if "__pycache__" in f.parts:
                continue
            with open(f, encoding="utf-8", newline="") as fh:
                text = fh.read()
            if "E:/kunai" not in text:
                continue

            crlf = "\r\n" in text
            lines = text.split("\r\n" if crlf else "\n")
            changed = 0
            for i, line in enumerate(lines):
                code = line.split("#", 1)[0]
                if not code.strip() or "def " in code or "print(" in code or "raise " in code:
                    continue
                if "E:/kunai" not in code or "_KP(" in code:
                    continue
                if not ASSIGN.match(code):
                    continue
                # 只处理纯赋值：字面量之前不能出现左括号，
                # 否则说明它在函数调用参数里（如 get_param），已由补丁兜住，不必重复包装
                prefix = code.split("E:/kunai", 1)[0]
                if "(" in prefix:
                    continue
                new_code = LITERAL.sub(
                    lambda m: f"_KP({m.group(1)}{m.group(2)}E:/{m.group(3)}{m.group(2)})",
                    code,
                )
                if new_code != code:
                    lines[i] = new_code + ("#" + line.split("#", 1)[1] if "#" in line else "")
                    changed += 1

            if not changed:
                continue
            new_text = ("\r\n" if crlf else "\n").join(lines)
            if "def _KP" not in new_text:
                helper = HELPER.replace("\n", "\r\n") if crlf else HELPER
                anchor = "from __future__ import annotations"
                if anchor in new_text:
                    pos = new_text.find("\n", new_text.find(anchor)) + 1
                    new_text = new_text[:pos] + helper + new_text[pos:]
                else:
                    new_text = helper.lstrip("\r\n") + new_text

            files += 1
            hits += changed
            print(f"{'WRITE' if apply else 'WOULD'} {changed}x  {f.relative_to(ROOT)}")
            if apply:
                with open(f, "w", encoding="utf-8", newline="") as fh:
                    fh.write(new_text)

    print(f"\n合计 {hits} 处 / {files} 文件")
    if not apply:
        print("预演模式，未写入。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
