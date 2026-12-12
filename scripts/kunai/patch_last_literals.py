"""补齐最后几处位于函数调用内部的硬编码路径。

前一轮补丁刻意跳过「字面量在函数参数内」的行（避免给 get_param 调用重复包装），
但 read_csv(...)、Path(...)、元组元素这几类属于真需要处理的，单独补齐。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

FILES = [
    "solutions/sol30.pathology-weakly_vs_fully_supervised-deep_learning-transfer_learning-single_multi_center/dataset.py",
    "solutions/sol31.pathology-weakly_supervised-deep_learning-Transformer_fusion-single_multi_center/dataset.py",
    "solutions/sol32.structured_data-Transformer-temporal-single_multi_center/dataset.py",
    "packages/medstat/08_logistic_regression/src/logistic_regression/data_loader.py",
    "packages/medstat/01_descriptive_normality/src/descriptive_normality/data_loader.py",
    "packages/medstat/18_sample_size_calculation/enhanced_sample_size_calculator.py",
]

# 1) pd.read_csv(r'...') -> pd.read_csv(_KP(r'...'))
READ_CSV = re.compile(r"read_csv\(\s*(r?['\"])((?:E|D):/kunai[^'\"]*)\1\s*\)")
# 2) Path('E:/kunai') -> Path(_KP('E:/kunai'))
PATH_CALL = re.compile(r"Path\(\s*(['\"])((?:E|D):/kunai[^'\"]*)\1\s*\)")
# 3) 列表/元组里的裸字符串元素：'E:/kunai/xxx',
BARE = re.compile(r"(?<![\w(])(['\"])((?:E|D):/kunai[^'\"]*)\1(?![\w)])")


def patch(text: str) -> tuple[str, int]:
    n = 0
    def r1(m):
        nonlocal n
        n += 1
        return f"read_csv(_KP({m.group(1)}{m.group(2)}{m.group(1)}))"
    def r2(m):
        nonlocal n
        n += 1
        return f"Path(_KP({m.group(1)}{m.group(2)}{m.group(1)}))"
    out = READ_CSV.sub(r1, text)
    out = PATH_CALL.sub(r2, out)
    return out, n


def main() -> int:
    apply = "--apply" in sys.argv
    total = 0
    for rel in FILES:
        f = ROOT / rel
        if not f.is_file():
            print("MISSING", rel)
            continue
        text = f.read_text(encoding="utf-8")
        if "def _KP" not in text:
            print("SKIP(无 _KP)", rel)
            continue
        new, n = patch(text)
        if n:
            total += n
            print(f"{'WRITE' if apply else 'WOULD'} {n}x  {rel}")
            if apply:
                f.write_text(new, encoding="utf-8")
    print(f"\n合计 {total} 处")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
