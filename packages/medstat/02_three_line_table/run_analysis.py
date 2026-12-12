"""三线表（Table 1）生成 — 使用真实临床数据。"""

#!/usr/bin/env python3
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
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import pandas as pd
from three_line_table import generate_table1

DATA = _KP("E:/kunai/data/clinical/clinical.csv")
df = pd.read_csv(DATA)
print(f"数据: {df.shape[0]} 例 × {df.shape[1]} 列")

out = Path(__file__).parent / "output" / "tables" / "table1.xlsx"
out.parent.mkdir(parents=True, exist_ok=True)

table = generate_table1(
    df,
    group_col="chemotherapy",
    continuous=["age", "BMI"],
    categorical=["gender", "degree", "Tstage", "smoke", "drink"],
    output=str(out),
)
print("\n【Table 1 三线表】")
print(table.to_string(index=False))
print(f"\n已保存: {out}")
