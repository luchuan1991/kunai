"""medspectra — 光谱化学计量学工具包。

模块：
- preprocessing: SNV/MSC/SG 平滑/导数
- variable_selection: CARS/UVE/SPA
- modeling: PLSR/SVR + RPD
- sensor_features: 电子眼 CIELAB 色度
"""

from .preprocessing import snv, msc, savgol, derivative
from .modeling import plsr, svr_model, rpd, rmse

__all__ = [
    "snv", "msc", "savgol", "derivative",
    "plsr", "svr_model", "rpd", "rmse",
]
