"""meddl — 深度学习模块。

kunai 的深度学习能力层，包含三部分：

- ``backbones``：模型库（CNN / Transformer / U-Net / 检测 / 多模态融合等网络定义），
  通过 ``meddl.backbones`` 访问。
- ``pretrained``：预训练权重大本营桥接，通过 ``meddl.pretrained`` 访问，
  以本地 ``pretrain/`` 权重替代运行时联网下载（离线优先）。
- 端到端方案：``end2end_binary`` / ``end2end_multiclass`` / ``end2end_multilabel`` /
  ``end2end_regression`` / ``end2end_survival`` / ``feature_extraction_{2d,3d,text}`` /
  ``image_detection`` / ``image_segmentation``，位于 ``packages/meddl/`` 下，按各子目录的
  ``main.py`` / ``README.md`` 脚本化运行（它们是完整的论文级流水线，而非 import 库）。

设计约定
--------
``import meddl`` 本身**不触发任何重依赖**（torch / monai 等）。子模块在首次访问时
按需懒加载，避免在无 GPU / 未装 torch 环境下 ``import`` 即失败。
"""

__version__ = "0.1.0"

# ``backbones`` / ``pretrained`` / ``end2end_*`` 等物理上位于本包的**上一级目录**
# （packages/meddl/），而非 meddl/ 内部。扩展 __path__ 使其成为可直接导入的子包，
# 这样 ``from meddl.backbones.models import resnet`` 无需预先 import 即可解析。
import os as _os

_path_self = _os.path.dirname(_os.path.abspath(__file__))
_path_parent = _os.path.dirname(_path_self)
__path__ = [_path_self, _path_parent]

# 可被 ``meddl.<name>`` 懒加载访问的子模块（均位于 packages/meddl/ 下）
_SUBS = [
    "backbones",
    "pretrained",
    "end2end_binary",
    "end2end_multiclass",
    "end2end_multilabel",
    "end2end_regression",
    "end2end_survival",
    "feature_extraction_2d",
    "feature_extraction_3d",
    "feature_extraction_text",
    "image_detection",
    "image_segmentation",
]


def __getattr__(name: str):
    """按需加载 packages/meddl/ 下的子模块，并注册到 ``meddl.<name>`` 命名空间。"""
    if name in _SUBS:
        import importlib
        import os
        import sys

        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if root not in sys.path:
            sys.path.insert(0, root)
        mod = importlib.import_module(name)
        sys.modules[__name__ + "." + name] = mod
        return mod
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = list(_SUBS)
