# cython: language_level=3
# 兼容 monai>=1.3：迁移自 MONAI 的 3D 分割/分类网络依赖 monai.utils 的
# ``alias`` / ``export`` 装饰器（仅用于 MONAI 内部组件注册，非功能必需），
# 新版 monai 已移除。此处注入 no-op shim，保证 ``from monai.utils import alias, export``
# 仍可解析，且必须在 ``from . import models`` 之前完成。
try:
    import monai.utils as _monai_utils

    if not hasattr(_monai_utils, "alias"):
        def _alias(*_args, **_kwargs):
            def _wrap(obj):
                return obj
            return _wrap

        _monai_utils.alias = _alias

    if not hasattr(_monai_utils, "export"):
        def _export(*_args, **_kwargs):
            def _wrap(obj):
                return obj
            return _wrap

        _monai_utils.export = _export
except ImportError:
    pass  # 未安装 monai 时由调用方按需处理

from . import io
from . import models
from . import ops
from . import transforms
from . import utils

__VERSION__ = '5.6.15'
_image_backend = 'PIL'


def set_image_backend(backend):
    """
    Specifies the package used to load images.

    Args:
        backend (string): Name of the image backend. one of {'PIL', 'accimage'}.
            The :mod:`accimage` package uses the Intel IPP library. It is
            generally faster than PIL, but does not support as many operations.
    """
    global _image_backend
    if backend not in ['PIL', 'accimage']:
        raise ValueError("Invalid backend '{}'. Options are 'PIL' and 'accimage'"
                         .format(backend))
    _image_backend = backend


def get_image_backend():
    """
    Gets the name of the package used to load images
    """
    return _image_backend
