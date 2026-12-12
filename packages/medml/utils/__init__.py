"""
utils —— 兼容别名包（兼容层）。

sol1~sol39 等方案中大量使用 `from utils.comp1 import ...`、`from utils.Radiology import ...`
等写法，其真实实现位于开源算法库 `zkey_algo.custom.components.*` 中。

本包在导入时把 `utils.<子模块>` 别名到 `zkey_algo.custom.components.<子模块>`，
从而无需改动任何方案源码即可正常 import。

放置位置：本文件位于 E:/kunai/packages/medml/utils/__init__.py，
运行时需保证 E:/kunai/packages/medml 在 sys.path 中（batch_runner / medml 包已自动注入）。
"""
import importlib
import sys

_ALIASES = [
    "comp1",
    "comp2",
    "delong",
    "fusion",
    "habitat",
    "metrics",
    "ml",
    "nomogram",
    "Radiology",
    "stats",
    "survival",
    "ugly",
    "uni_multi",
]

for _name in _ALIASES:
    try:
        _mod = importlib.import_module("zkey_algo.custom.components." + _name)
        sys.modules[__name__ + "." + _name] = _mod
        globals()[_name] = _mod
    except Exception:
        # 某个子模块不可用（例如缺少可选依赖）时跳过，不影响其余模块
        pass
