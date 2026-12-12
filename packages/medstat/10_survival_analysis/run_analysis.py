"""生存分析 KM + Log-rank — 使用真实生存数据。"""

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
from survival_analysis import fit_and_plot, test as logrank_test

DATA = _KP("E:/kunai/data/clinical/survival_data.csv")
df = pd.read_csv(DATA)
print(f"数据: {df.shape[0]} 例，生存时间 = TTS，事件 = label，分组 = Cov_Smk")

print("\n【Log-rank 检验（按 Cov_Smk 分组）】")
logrank = logrank_test(df, duration="TTS", event="label", group="Cov_Smk")
print(logrank.to_string(index=False))

fig = fit_and_plot(df, duration="TTS", event="label", group="Cov_Smk")
out = Path(__file__).parent / "output" / "figures" / "km_survival.png"
out.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(out, dpi=300, bbox_inches="tight")
print(f"\nKM 曲线已保存: {out}")
