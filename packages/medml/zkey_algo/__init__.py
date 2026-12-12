"""zkey_algo —— 去 onekey 化的开源重实现（本地算法库）。

替代原私有 ``zkey_algo``，仅依赖 numpy / scipy / scikit-learn / matplotlib /
seaborn / pandas 等开源库。本库已内迁 ``packages/medml/``，将其加入 ``sys.path``
即可让 ``from zkey_algo ... import`` 解析到本实现（medml 包自动注入）。
"""
import os

__version__ = "0.1.0-open"

__all__ = [
    "classification",
    "custom",
    "get_param_in_cwd",
    "init_CN",
    "segmentation",
    "structure_dnn",
    "survival",
    "ZkeyDS",
]


class ZkeyDS:
    """示例数据集路径占位对象（对齐 Onekey 的 ``ZkeyDS.ct`` 等）。

    方案脚本常用 ``from zkey_algo import ZkeyDS as okds`` 后判断
    ``mydir == okds.ct`` 以提示是否在用示例数据。这里提供空路径占位，
    使该判断恒为 False（即用户用的是自己的数据目录）。
    """

    ct = ""
    mri = ""
    pet = ""
    us = ""
    xray = ""


def get_param_in_cwd(name, default=None):
    """从当前工作目录的 ``config.yaml`` 读取参数，缺省返回 ``default``。

    支持点号路径嵌套查找，如 ``get_param_in_cwd("output.results_dir")``。
    """
    try:
        import yaml
    except Exception:
        return default
    path = os.path.join(os.getcwd(), "config.yaml")
    try:
        with open(path, encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
    except Exception:
        return default
    node = cfg
    for key in str(name).split("."):
        if isinstance(node, dict) and key in node:
            node = node[key]
        else:
            return default
    return node


def init_CN():
    """初始化 matplotlib 中文字体显示（Windows / Linux 通用）。"""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        plt.rcParams["font.sans-serif"] = [
            "SimHei", "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC",
            "Arial Unicode MS", "DejaVu Sans",
        ]
        plt.rcParams["axes.unicode_minus"] = False
    except Exception:
        pass
