"""fig4sci-rmd —— fig4sci 的 R 后端。

fig4sci（matplotlib）负责 Python 出图；本包负责同一套版式契约的 R 侧：
Rscript 探测、ggplot2/patchwork 模板、渲染与产物收集、R 源码预检。

两者共享一个后端偏好（``fig4sci_rmd.backend``）：选定 R 后，不许用 Python
临时预览或替代导出——跨语言重画会让版面与字形对不上。
"""

from __future__ import annotations

from .backend import config_path, read_backend, write_backend
from .runtime import (
    MINIMAL_PACKAGES,
    PACKAGES_BY_TASK,
    REnv,
    check_script_syntax,
    find_rscript,
    install_hint,
    installed_packages,
    probe,
    r_version,
)
from .templates import SCAFFOLD, Template, asset_path, list_templates, materialize, resolve

__version__ = "1.0.0"

__all__ = [
    "MINIMAL_PACKAGES",
    "PACKAGES_BY_TASK",
    "REnv",
    "SCAFFOLD",
    "Template",
    "__version__",
    "asset_path",
    "check_script_syntax",
    "config_path",
    "find_rscript",
    "install_hint",
    "installed_packages",
    "list_templates",
    "materialize",
    "probe",
    "r_version",
    "read_backend",
    "resolve",
    "write_backend",
]
