"""medtools — 医学工具集。

DICOM/NIfTI 读写转换、标注、预处理、可视化、批次校正、期刊风格图表。

子模块：
- `journal_style`：六套期刊风格可视化（从黄老师影像组学系统集成）
- `dicom2nii` / `annotation` / `preprocessing` / `batch_correction` / `visualization`：脚本式子模块
"""

# ---------------------------------------------------------------------------
# 统一导出：子模块按需 import（工具集里有些模块依赖 heavy 包，导入即全部加载会拖慢门户启动）
# ---------------------------------------------------------------------------
import importlib

__version__ = "0.1.0"

#: 子模块名 → 一句话说明
SUBMODULES = {
    "journal_style": "六套期刊风格图表",
    "dicom2nii": "DICOM 序列 → NIfTI",
    "annotation": "标注与勾画辅助",
    "preprocessing": "影像预处理",
    "batch_correction": "批次效应校正",
    "visualization": "通用可视化",
}
__all__ = ["SUBMODULES", "get", "list_tools", "__version__"]


def get(name: str):
    """按名字取子模块（延迟导入，缺依赖时抛带提示的 ImportError）。"""
    if name not in SUBMODULES:
        raise KeyError(f"没有这个子模块：{name}（可用：{sorted(SUBMODULES)}）")
    try:
        return importlib.import_module(f"{__name__}.{name}")
    except ImportError as exc:
        raise ImportError(f"medtools.{name} 依赖未装齐：{exc}") from exc


def list_tools() -> list[dict]:
    return [{"name": k, "desc": v} for k, v in SUBMODULES.items()]
