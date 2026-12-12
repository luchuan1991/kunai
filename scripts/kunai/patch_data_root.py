"""补丁：把 medstat 各子项目 config.py 的硬编码数据根改为自解析。

原写法 `os.getenv("KUNAI_DATA_DIR", "E:/kunai/data")` 的问题：
默认值是他人机器上的绝对路径，接收方没设环境变量时必然找不到数据。

改为调用注入的 _data_root()：环境变量优先 > 向上查找仓库根 > 当前目录回退。
不依赖 kunai_paths 是否在 sys.path，保证包被单独安装时也能工作。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

VARIANTS = [
    'os.getenv("KUNAI_DATA_DIR", "E:/kunai/data")',
    "os.getenv('KUNAI_DATA_DIR', 'E:/kunai/data')",
    'os.getenv("KUNAI_DATA_DIR", r"E:/kunai/data")',
]

HELPER = '''

def _data_root():
    """数据根目录：KUNAI_DATA_DIR 优先，其次向上查找仓库根，最后回退当前目录。"""
    env = os.getenv("KUNAI_DATA_DIR", "").strip()
    if env:
        return env
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "kunai_paths.py").is_file():
            return str(parent / "data")
    for parent in here.parents:
        if (parent / "packages").is_dir() and (parent / "solutions").is_dir():
            return str(parent / "data")
    return str(Path.cwd() / "data")

'''


def inject_helper(text: str) -> str:
    """在 pathlib 导入之后插入辅助函数，只插一次。"""
    if "_data_root" in text and "def _data_root" in text:
        return text
    anchor = "from pathlib import Path"
    idx = text.find(anchor)
    if idx < 0:
        return text
    end = text.find("\n", idx) + 1
    return text[:end] + HELPER + text[end:]


def main() -> int:
    apply = "--apply" in sys.argv
    hits = 0
    files = 0
    skipped = []
    for base in ("packages", "solutions"):
        for f in sorted((ROOT / base).rglob("*.py")):
            if "__pycache__" in f.parts:
                continue
            with open(f, encoding="utf-8", newline="") as fh:
                text = fh.read()
            if "KUNAI_DATA_DIR" not in text:
                continue
            new = text
            n = 0
            for v in VARIANTS:
                if v in new:
                    n += new.count(v)
                    new = new.replace(v, "_data_root()")
            if not n:
                continue
            new = inject_helper(new)
            if "def _data_root" not in new:
                skipped.append(f)
                continue
            files += 1
            hits += n
            print(f"{'WRITE' if apply else 'WOULD'} {n}x  {f.relative_to(ROOT)}")
            if apply:
                with open(f, "w", encoding="utf-8", newline="") as fh:
                    fh.write(new)
    print(f"\n合计 {hits} 处 / {files} 文件")
    if skipped:
        print(f"跳过(未找到注入点) {len(skipped)}:")
        for f in skipped:
            print("  SKIP", f.relative_to(ROOT))
    if not apply:
        print("预演模式，未写入。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
