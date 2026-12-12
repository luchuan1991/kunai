"""样本量计算 — 接入平台核心库 medstat.sample_size。

medstat 的 sample_size.py 提供 6 个纯函数，覆盖常见研究设计的样本量估算。
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _paths  # noqa: F401  加入平台核心库路径

from sample_size import (
    two_proportions,
    two_means,
    paired_means,
    one_proportion,
    survival_logrank,
    noninferiority_proportions,
)

print("【样本量估算】α=0.05，power=0.80（默认）")
print(f"  两独立样本率比较:    {two_proportions(0.30, 0.50)} 例/组")
print(f"  两独立样本均数比较:  {two_means(58, 52, sd=12)} 例/组")
print(f"  配对样本均数:        {paired_means(delta=3, sd_diff=5)} 例")
print(f"  单组率（vs 已知率）:  {one_proportion(0.50, 0.65)} 例")
print(f"  生存分析 Log-rank:    {survival_logrank(hr=0.7, p_event=0.4)} 例")
print(f"  非劣效（率）:         {noninferiority_proportions(0.85, 0.85, 0.10)} 例/组")
