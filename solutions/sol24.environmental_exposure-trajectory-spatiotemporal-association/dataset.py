"""数据：合成多源轨迹（GPS 高频 + 手机信令低频）+ 污染物监测网 + 协变量 + 健康结局。

对应文章《人群移动与环境健康：轨迹大数据、环境暴露及其关联分析》的数据底座。
- 多源时空数据：GPS 轨迹（10 分钟/点，含速度/微环境）+ 手机信令（30 分钟/点，含基站定位误差）
- 环境暴露监测网：N 个监测站，逐小时污染物浓度（作为"暴露面真值"的稀疏采样）
- 个体日常活动：居家/工作停留点 + 通勤出行段 → 体现"精细、连续"刻画人群移动
- 健康结局：二分类（示例：呼吸道/心血管事件），由累积暴露 + 协变量驱动

教学版合成数据，便于零样本跑通整套方法；替换为真实 GPS/信令/监测站数据即可复现。
"""

import numpy as np

# ── 研究区（示例城市，约 11km × 11km）──
LAT0, LON0 = 39.90, 116.30
SPAN_DEG = 0.10
M_PER_DEG_LAT = 111000.0
M_PER_DEG_LON = 111000.0 * np.cos(np.radians(LAT0))

# 污染源（高浓度中心），用于构造空间梯度
SRC_LAT, SRC_LON = LAT0 + 0.04, LON0 + 0.05

# 室内/室外暴露衰减系数（微环境修正）：室内浓度约为室外 0.6
INDOOR_FACTOR = 0.6


def to_xy(lat, lon):
    """经纬度 → 局部米坐标（以东、北为正），便于距离/IDW 计算。"""
    x = (np.asarray(lon, float) - LON0) * M_PER_DEG_LON
    y = (np.asarray(lat, float) - LAT0) * M_PER_DEG_LAT
    return x, y


def true_field(lat, lon, hour):
    """真值暴露场（示例 PM2.5，μg/m³）：空间梯度 + 日变化 + 缓变空间扰动。

    真实研究中该"真值"不可得，只能由监测站稀疏采样后用 IDW/LUR 重建 ——
    本函数仅用于：(1) 生成监测站观测值；(2) 评估 IDW 重建精度。
    """
    lat = np.asarray(lat, float)
    lon = np.asarray(lon, float)
    hour = np.asarray(hour, float)
    base = 35.0
    d2 = (lat - SRC_LAT) ** 2 + (lon - SRC_LON) ** 2
    spatial = 35.0 * np.exp(-d2 / (2 * 0.03 ** 2))          # 近源浓度高（σ≈3.3km）
    diurnal = 10.0 * np.sin(2 * np.pi * (hour - 3) / 24.0)  # 清晨偏高
    wiggle = 3.0 * np.sin(lat * 20.0) + 2.0 * np.cos(lon * 20.0)  # 低频缓变
    return base + spatial + diurnal + wiggle


def make_stations(n_stations=12, seed=1):
    """布设监测站：随机位置 + 各站系统偏差（模拟监测代表性误差）。"""
    rng = np.random.default_rng(seed)
    lat = rng.uniform(LAT0, LAT0 + SPAN_DEG, n_stations)
    lon = rng.uniform(LON0, LON0 + SPAN_DEG, n_stations)
    bias = rng.normal(0, 3, n_stations)
    return lat, lon, bias


def _subject_trajectory(rng, home, work, n_points=144):
    """生成一名受试者一日的 GPS 轨迹（每 10 分钟一个点）。

    作息：0–8 居家，8–9 通勤，9–18 工作，18–19 通勤，19–24 居家。
    停留点（居家/工作）记为室内微环境，通勤段记为室外。
    """
    hours = np.linspace(0, 24, n_points, endpoint=False)
    lat = np.empty(n_points)
    lon = np.empty(n_points)
    micro = np.empty(n_points, dtype=int)  # 1=室内 0=室外
    for i, h in enumerate(hours):
        if 8 <= h < 9:
            f = h - 8
            lat[i] = home[0] + (work[0] - home[0]) * f + rng.normal(0, 0.0015)
            lon[i] = home[1] + (work[1] - home[1]) * f + rng.normal(0, 0.0015)
            micro[i] = 0
        elif 18 <= h < 19:
            f = h - 18
            lat[i] = work[0] + (home[0] - work[0]) * f + rng.normal(0, 0.0015)
            lon[i] = work[1] + (home[1] - work[1]) * f + rng.normal(0, 0.0015)
            micro[i] = 0
        elif 9 <= h < 18:
            lat[i] = work[0] + rng.normal(0, 0.0012)
            lon[i] = work[1] + rng.normal(0, 0.0012)
            micro[i] = 1
        else:
            lat[i] = home[0] + rng.normal(0, 0.0012)
            lon[i] = home[1] + rng.normal(0, 0.0012)
            micro[i] = 1
    x, y = to_xy(lat, lon)
    dx, dy = np.diff(x), np.diff(y)
    seg = np.sqrt(dx ** 2 + dy ** 2)
    speed = np.concatenate([[seg[0]], seg]) / 10.0  # 米/分钟（10 分钟间隔）
    return lat, lon, hours, speed, micro


def _lag_weights(L, decay=0.7):
    """分布滞后权重（近期权重高，归一化），长度 L。"""
    w = np.array([decay ** k for k in range(L)])
    return w / w.sum()


def cum_weights(L, decay=0.7):
    """累积暴露权重（长度 L+1）：索引 0 = 当日轨迹日(权重 1)，其后为历史逐日(衰减)。

    用于把"当日动态暴露 + 历史逐日暴露"统一加权为累积暴露，且令近期权重最高。
    """
    w = np.array([1.0] + [decay ** (d + 1) for d in range(L)])
    return w / w.sum()


def make_study(n_subjects=300, n_stations=12, n_points=144, lag_days=7, seed=0):
    """构建完整研究数据集。

    返回：
        meta：含逐受试者轨迹、监测站、真值场参数
        df_cov：协变量 + 结局 DataFrame（关联分析用）
    """
    rng = np.random.default_rng(seed)
    slat, slon, sbias = make_stations(n_stations, seed=seed + 1)
    hours_grid = np.arange(24)

    subjects, cov_rows, outcomes = [], [], []

    for s in range(n_subjects):
        home = (rng.uniform(LAT0, LAT0 + SPAN_DEG), rng.uniform(LON0, LON0 + SPAN_DEG))
        work = (rng.uniform(LAT0, LAT0 + SPAN_DEG), rng.uniform(LON0, LON0 + SPAN_DEG))
        lat, lon, hours, speed, micro = _subject_trajectory(rng, home, work, n_points)

        # 真值点级暴露（室外）+ 微环境修正（室内衰减）
        true_point = true_field(lat, lon, hours)
        true_point_adj = true_point * np.where(micro == 1, INDOOR_FACTOR, 1.0)

        # 手机信令：每 30 分钟采样一个粗位（基站定位误差）
        sig_mask = (np.arange(n_points) % 3 == 0)
        sig_lat = lat[sig_mask] + rng.normal(0, 0.004, int(sig_mask.sum()))
        sig_lon = lon[sig_mask] + rng.normal(0, 0.004, int(sig_mask.sum()))
        sig_hour = hours[sig_mask]

        # 当日真值时间加权暴露（微环境修正后）
        daily_true = float(np.mean(true_point_adj))

        # 历史 lag_days 日日均暴露（以居所为代表点）+ 逐日天气波动因子
        history_factor = rng.normal(1.0, 0.12, lag_days)
        hist_true = np.array([
            np.mean(true_field(home[0], home[1], hours_grid)) * history_factor[d]
            for d in range(lag_days)
        ])
        cw = cum_weights(lag_days)  # [当日, 历史日1..L] 权重
        cum_true = float(cw[0] * daily_true + np.dot(cw[1:], hist_true))  # 近期权重最高

        # 协变量
        age = rng.uniform(20, 80)
        bmi = rng.normal(27, 5)
        smoke = int(rng.random() < 0.3)
        ses = rng.uniform(0, 1)

        # 结局：累积暴露 + 协变量 驱动（逻辑模型）
        logit = -5.0 + 0.05 * cum_true + 0.03 * age + 0.04 * bmi + 0.5 * smoke
        outcome = int(rng.random() < 1 / (1 + np.exp(-logit)))

        subjects.append({
            "id": s,
            "gps_lat": lat, "gps_lon": lon, "gps_hour": hours,
            "gps_speed": speed, "micro": micro,
            "true_point_adj": true_point_adj,
            "true_point": true_point,
            "sig_lat": sig_lat, "sig_lon": sig_lon, "sig_hour": sig_hour,
            "home": home, "work": work,
            "daily_true": daily_true, "history_true": hist_true,
            "cum_true": cum_true, "history_factor": history_factor,
        })
        cov_rows.append([age, bmi, smoke, ses, outcome])
        outcomes.append(outcome)

    # 监测站逐时浓度（真值场 + 站偏差 + 测量噪声）
    station_ts = np.empty((n_stations, 24))
    for i in range(n_stations):
        station_ts[i] = (true_field(slat[i], slon[i], hours_grid)
                         + sbias[i] + rng.normal(0, 2, 24))

    cov = {
        "age": np.array([r[0] for r in cov_rows]),
        "bmi": np.array([r[1] for r in cov_rows]),
        "smoke": np.array([r[2] for r in cov_rows], dtype=float),
        "ses": np.array([r[3] for r in cov_rows]),
        "outcome": np.array([r[4] for r in cov_rows], dtype=float),
    }

    meta = {
        "subjects": subjects,
        "stations_lat": slat, "stations_lon": slon,
        "station_ts": station_ts,                 # (n_stations, 24)
        "hours_grid": hours_grid,
        "src_lat": SRC_LAT, "src_lon": SRC_LON,
        "lat0": LAT0, "lon0": LON0, "span": SPAN_DEG,
        "indoor_factor": INDOOR_FACTOR, "lag_days": lag_days,
    }
    return meta, cov


def summarize(meta, df_cov):
    """数据概览（供 --mode data 使用）。"""
    print(f"受试者：{len(meta['subjects'])} 人")
    print(f"监测站：{len(meta['stations_lat'])} 个，逐时浓度矩阵 {meta['station_ts'].shape}")
    print(f"结局患病率：{df_cov['outcome'].mean():.3f}")
    print(f"协变量：{list(df_cov.keys())}")
    sub0 = meta["subjects"][0]
    print(f"示例受试者 GPS 点数：{len(sub0['gps_lat'])}，信令点数：{len(sub0['sig_lat'])}")
    return meta, df_cov
