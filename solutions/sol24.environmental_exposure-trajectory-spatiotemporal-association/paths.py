"""把平台核心库加入 sys.path，使方案可复用 packages（如 medcausal）。

用法：
    import paths
    paths.setup("medcausal")
    from medcausal import evalue
"""

import os
import sys

_PKG_ROOT = os.path.abspath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "packages"))


def setup(name):
    """把 packages/<name> 加入 sys.path（标准包为嵌套结构）。"""
    p = os.path.join(_PKG_ROOT, name)
    if os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)
    return p
