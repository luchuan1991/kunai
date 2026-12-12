"""Logistic 回归 — 使用真实临床数据（单因素 → 多因素）。"""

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

sys.path.insert(0, str(Path(__file__).parent / "src"))

import pandas as pd
from logistic_regression import multivariate_fit, univariate_fit

DATA = _KP("E:/kunai/data/clinical/clinical.csv")
df = pd.read_csv(DATA)
features = ["age", "BMI", "gender", "smoke", "drink"]
print(f"数据: {df.shape[0]} 例，结局 = chemotherapy，特征 = {features}")

print("\n【单因素 Logistic 回归（粗 OR）】")
uni = univariate_fit(df, "chemotherapy", features)
print(uni.to_string(index=False))

print("\n【多因素 Logistic 回归（aOR）】")
multi = multivariate_fit(df, "chemotherapy", features)
print(multi.to_string(index=False))

out = Path(__file__).parent / "output" / "tables"
out.mkdir(parents=True, exist_ok=True)
uni.to_csv(out / "univariate.csv", index=False)
multi.to_csv(out / "multivariate.csv", index=False)
print(f"\n结果已保存: {out}")
