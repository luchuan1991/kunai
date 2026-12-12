"""medml — 机器学习 / 影像组学模块。

kunai 的传统机器学习与影像组学能力层。代码组织：

- ``structured/``：多中心结构化数据建模（分类 / 回归 / 生存分析），可复用代码位于各子目录的
  ``src/`` 下；通过 ``medml.structured`` 访问。
- 顶层 ``config.yaml`` / ``requirements*.txt`` / ``validate_system.sh``：全局配置与依赖。

设计约定
--------
``import medml`` 本身**不触发任何重依赖**（torch / sklearn / pyradiomics 等）。
``structured`` 是空命名空间包，仅在访问到具体 ``src.*`` 子模块时才触发重依赖。
"""

import importlib
import os
import sys

__version__ = "0.1.0"

# structured 与 medml 包平级（packages/medml/structured），
# 通过命名空间包机制挂载为 medml.structured。
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

# 本地开源算法库（去 onekey 化）：zkey_algo / utils 已内迁到 packages/medml，
# 让 structured 内部 `from zkey_algo ... import` 解析到开源重实现，而非私有 onekey 库。
_ALGO_ROOT = _ROOT  # packages/medml（含 zkey_algo/ 与 utils/ 别名层）
if _ALGO_ROOT not in sys.path:
    sys.path.insert(0, _ALGO_ROOT)


def _load_structured():
    """导入顶层 ``structured`` 命名空间包并注册为 ``medml.structured``。"""
    mod = importlib.import_module("structured")
    sys.modules[__name__ + ".structured"] = mod
    globals()["structured"] = mod
    return mod


# 预先挂载，保证 `from medml.structured.X import Y` 形式可用。
# structured 为空命名空间包，不触发 torch/sklearn/shap 等重依赖。
try:
    _load_structured()
except Exception:  # pragma: no cover - 导入失败时退化为按需加载
    pass


def __getattr__(name: str):
    """按需加载兜底（供部分 import 路径访问属性时使用）。"""
    if name == "structured":
        return _load_structured()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = ["structured"]
