"""配置：环境暴露-轨迹关联分析方案的超参与路径。"""

# 合成研究规模
N_SUBJECTS = 300
N_STATIONS = 12
LAG_DAYS = 7

# 微环境修正：室内暴露相对室外衰减系数
INDOOR_FACTOR = 0.6

# IDW 幂次（空间插值）
IDW_POWER = 2.0

# 停留点检测阈值
STAY_DIST_M = 200.0
STAY_TIME_MIN = 10.0

# 分布滞后衰减（近期权重高）
LAG_DECAY = 0.7
