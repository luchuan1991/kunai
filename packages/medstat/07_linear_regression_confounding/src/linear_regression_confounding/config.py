"""linear_regression_confounding 模块配置。"""
import os
from pathlib import Path


def _data_root():
    """数据根目录：KUNAI_DATA_DIR 优先，其次向上查找仓库根，最后回退当前目录。"""
    env = os.getenv("KUNAI_DATA_DIR", "").strip()
    if env:
        return env
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "kunai_paths.py").is_file():
            return str(parent / "data")
    for parent in here.parents:
        if (parent / "packages").is_dir() and (parent / "solutions").is_dir():
            return str(parent / "data")
    return str(Path.cwd() / "data")


# 模块自包含根目录（07_linear_regression_confounding/）
BASE_DIR = Path(__file__).parent.parent.parent
RAW_DATA_PATH = BASE_DIR / "data" / "raw"
OUTPUT_PATH = BASE_DIR / "output"
TABLE_OUTPUT = OUTPUT_PATH / "tables"
FIGURE_OUTPUT = OUTPUT_PATH / "figures"

# 模块内置数据集（兜底路径）
DEFAULT_DATASET = RAW_DATA_PATH / "Quantitative_data.csv"

# 共享临床数据目录中的绝对路径兜底
CLINICAL_DATA_PATH = Path(_data_root() + "/clinical/Quantitative_data.csv")

# 显著性水平与 95% 置信区间正态分位数
ALPHA = 0.05
Z = 1.96
