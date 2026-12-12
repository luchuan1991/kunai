"""路径与参数配置（兼容多套命名约定，避免并发覆盖冲突）。"""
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


BASE_DIR = Path(__file__).resolve().parent.parent.parent  # 包根目录
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
OUTPUT_DIR = BASE_DIR / "output"
TABLE_DIR = OUTPUT_DIR / "tables"
FIGURE_DIR = OUTPUT_DIR / "figures"

# 兼容另一套命名
RAW_DATA_PATH = RAW_DIR
OUTPUT_PATH = OUTPUT_DIR
TABLE_OUTPUT = TABLE_DIR
FIGURE_OUTPUT = FIGURE_DIR

# 内置数据集兜底
DEFAULT_DATASET = RAW_DIR / "clinical.csv"
CLINICAL_DATA_PATH = Path(_data_root() + "/clinical/clinical.csv")

ALPHA = 0.05
CONFIDENCE_LEVEL = 0.95
RANDOM_SEED = 42

# PSM 参数
CALIPER = 0.2          # 卡钳（PS 标准差比例）
RATIO = 1              # 每个治疗样本匹配的对照数
SMD_THRESHOLD = 0.1    # SMD < 0.1 视为平衡良好
