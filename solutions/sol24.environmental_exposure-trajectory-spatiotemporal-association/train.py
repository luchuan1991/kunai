"""核心分析：轨迹预处理 → 暴露面重建 → 个体动态暴露 → 关联与因果稳健性。

对应文章方法学主线：
  多源时空数据(GPS/手机信令) → 轨迹刻画人群移动 → 个体动态环境暴露 → 关联分析
因果稳健性环节复用平台核心库 medcausal（E-value / 倾向得分 IPTW / SMD），
把"观察性暴露-健康关联"从单纯回归升级为可抗辩的因果证据。
"""

import numpy as np

from dataset import to_xy, LAT0, LON0, M_PER_DEG_LAT, M_PER_DEG_LON, cum_weights


# ───────────────────────── 1. 轨迹预处理 ─────────────────────────
def stay_point_detection(lat, lon, hours, dist_thresh_m=200.0, time_thresh_min=10.0):
    """经典停留点检测（Li et al. 2008）：连续落在半径 R 内且时长 ≥ T 的聚类记为停留点。

    返回：[(lat, lon, start_h, end_h, duration_min), ...]
    """
    x, y = to_xy(lat, lon)
    n = len(lat)
    stays = []
    i = 0
    while i < n:
        j = i + 1
        while j < n:
            d = np.hypot(x[j] - x[i], y[j] - y[i])
            if d > dist_thresh_m:
                break
            j += 1
        # 点 i..j-1 落在半径内
        if j - i >= 2:
            dur = (hours[j - 1] - hours[i]) * 60.0
            if dur >= time_thresh_min:
                cx, cy = float(np.mean(x[i:j])), float(np.mean(y[i:j]))
                clon = LON0 + cx / M_PER_DEG_LON
                clat = LAT0 + cy / M_PER_DEG_LAT
                stays.append((clat, clon, float(hours[i]), float(hours[j - 1]), dur))
        i = max(j, i + 1)
    return stays


# ───────────────────────── 2. 暴露面重建（IDW） ─────────────────────────
def _station_values_at_hour(meta, hour):
    """各监测站在给定时刻（标量或数组）的浓度，相邻整点线性插值。

    返回形状：(n_stations,) 当 hour 为标量；(n_stations, n_points) 当 hour 为数组。
    """
    ts = meta["station_ts"]
    hour = np.asarray(hour, float)
    h0 = np.floor(hour).astype(int) % 24
    h1 = (h0 + 1) % 24
    frac = hour - np.floor(hour)
    return ts[:, h0] * (1 - frac) + ts[:, h1] * frac


def idw_interpolate(sx, sy, sval, qx, qy, power=2.0):
    """反距离加权空间插值。sx,sy,sval: 站点；qx,qy: 查询点。"""
    qx = np.atleast_1d(np.asarray(qx, float))
    qy = np.atleast_1d(np.asarray(qy, float))
    out = np.empty(len(qx))
    for k in range(len(qx)):
        d = np.hypot(sx - qx[k], sy - qy[k])
        d = np.where(d < 1e-6, 1e-6, d)
        w = 1.0 / d ** power
        sv = sval[:, k] if sval.ndim == 2 else sval
        out[k] = float(np.sum(w * sv) / np.sum(w))
    return out


def estimate_point_exposure(lat, lon, hour, meta, power=2.0):
    """对轨迹点（数组）估计暴露：整点插值取各站浓度 → 空间 IDW。"""
    sx, sy = to_xy(meta["stations_lat"], meta["stations_lon"])
    sval = _station_values_at_hour(meta, hour)   # (S, n) 或 (S,)
    qx, qy = to_xy(lat, lon)
    n = len(qx)
    out = np.empty(n)
    for k in range(n):
        sv = sval[:, k] if sval.ndim == 2 else sval
        out[k] = idw_interpolate(sx, sy, sv, qx[k], qy[k], power)[0]
    return out


# ───────────────────────── 3. 个体动态暴露 ─────────────────────────
def time_weighted_exposure(point_exposure, micro, indoor_factor=0.6, weights=None):
    """时间加权平均暴露，含微环境修正（室内衰减 indoor_factor）。

    点等时间间隔（10 分钟），可按 weights 加权；微环境为室内者暴露乘以 indoor_factor。
    """
    point_exposure = np.asarray(point_exposure, float)
    micro = np.asarray(micro)
    adj = point_exposure * np.where(micro == 1, indoor_factor, 1.0)
    if weights is None:
        weights = np.ones_like(adj)
    return float(np.sum(adj * weights) / np.sum(weights))


# ───────────────────────── 4. 关联分析（Logistic + 分布滞后） ─────────────────────────
def _logistic_irls(X, y, n_iter=100, tol=1e-8):
    """IRLS 逻辑回归，返回系数 beta、OR、95% CI、P。"""
    X = np.asarray(X, float)
    y = np.asarray(y, float)
    n, p = X.shape
    beta = np.zeros(p)
    for _ in range(n_iter):
        eta = X @ beta
        phat = 1.0 / (1.0 + np.exp(-eta))
        phat = np.clip(phat, 1e-6, 1 - 1e-6)
        z = eta + (y - phat) / (phat * (1 - phat))
        W = (phat * (1 - phat))[:, None]
        XWX = X.T @ (X * W)
        XWz = X.T @ (W[:, 0] * z)
        try:
            beta_new = np.linalg.solve(XWX, XWz)
        except np.linalg.LinAlgError:
            beta_new = np.linalg.pinv(XWX) @ XWz
        if np.max(np.abs(beta_new - beta)) < tol:
            beta = beta_new
            break
        beta = beta_new
    # 方差（信息矩阵逆）
    phat = np.clip(1.0 / (1.0 + np.exp(-(X @ beta))), 1e-6, 1 - 1e-6)
    W = (phat * (1 - phat))[:, None]
    cov = np.linalg.pinv(X.T @ (X * W))
    se = np.sqrt(np.maximum(np.diag(cov), 1e-12))
    orr = np.exp(beta)
    lo = np.exp(beta - 1.96 * se)
    hi = np.exp(beta + 1.96 * se)
    z = beta / se
    pval = 2 * (1 - _norm_cdf(np.abs(z)))
    return {"beta": beta, "or": orr, "ci_lo": lo, "ci_hi": hi, "p": pval}


def _norm_cdf(x):
    import math
    return 0.5 * (1 + np.vectorize(math.erf)(np.asarray(x, float) / np.sqrt(2)))


def _try_import_medcausal():
    """优先复用平台核心库 medcausal（E-value / 倾向得分 IPTW / SMD）。"""
    try:
        import paths
        paths.setup("medcausal")
        import medcausal
        return (medcausal.evalue, medcausal.propensity_score,
                medcausal.ipw_estimate, medcausal.smd, True)
    except Exception:  # 兜底：自包含实现，保证可运行
        return None, None, None, None, False


def _self_evalue(risk_ratio):
    rr = risk_ratio if risk_ratio >= 1 else 1.0 / risk_ratio
    if rr < 1:
        return 1.0
    return rr + (rr * (rr - 1)) ** 0.5


def _weighted_smd(X, treatment, ps, clip=0.05):
    """IPTW 加权后的标准化均差（SMD<0.1 视为均衡）。"""
    ps = np.clip(ps, clip, 1 - clip)
    w = treatment / ps + (1 - treatment) / (1 - ps)
    wt = w * treatment
    wc = w * (1 - treatment)
    smds = []
    for j in range(X.shape[1]):
        xt = X[treatment == 1, j]
        xc = X[treatment == 0, j]
        wt_sub = w[treatment == 1]
        wc_sub = w[treatment == 0]
        mt = np.sum(wt_sub * xt) / np.sum(wt_sub)
        mc = np.sum(wc_sub * xc) / np.sum(wc_sub)
        vt = np.sum(wt_sub * (xt - mt) ** 2) / np.sum(wt_sub)
        vc = np.sum(wc_sub * (xc - mc) ** 2) / np.sum(wc_sub)
        s = np.sqrt((vt + vc) / 2 + 1e-8)
        smds.append(abs((mt - mc) / s))
    return np.array(smds)


def run_pipeline(meta=None, df_cov=None, indoor_factor=0.6, idw_power=2.0):
    """端到端：遍历受试者估算个体动态暴露 → 关联分析 → 因果稳健性。"""
    if meta is None or df_cov is None:
        from dataset import make_study
        meta, df_cov = make_study()

    ev, prop_score, ipw_est, smd_fn, used_pkg = _try_import_medcausal()
    n_subj = len(meta["subjects"])
    lag_days = meta["lag_days"]
    cw = cum_weights(lag_days)  # [当日, 历史日1..L]，近期权重最高

    est_daily = np.empty(n_subj)        # 当日轨迹 TWA 暴露
    est_history = np.empty((n_subj, lag_days))  # 历史各日暴露
    # 暴露面重建精度验证（IDW vs 真值）
    all_true, all_est = [], []

    sx, sy = to_xy(meta["stations_lat"], meta["stations_lon"])
    # 居所处逐时 IDW 日均（历史日重建基准）
    home_daily_idw = {}
    for s in range(n_subj):
        sub = meta["subjects"][s]
        # 当日轨迹点级暴露（IDW） + 微环境修正 + TWA
        pe = estimate_point_exposure(sub["gps_lat"], sub["gps_lon"], sub["gps_hour"], meta, idw_power)
        est_daily[s] = time_weighted_exposure(pe, sub["micro"], indoor_factor)
        # 验证：与真值点级暴露（室外）对比，评估暴露面重建精度
        all_true.append(sub["true_point"])
        all_est.append(pe)
        # 历史日：居所 IDW 日均 × 逐日天气因子
        if sub["id"] not in home_daily_idw:
            hl = sub["home"][0]; hlo = sub["home"][1]
            vals = [_station_values_at_hour(meta, float(h)) for h in meta["hours_grid"]]
            # 居所 IDW（空间），对 24 小时取均值
            qx, qy = to_xy(np.full(24, hl), np.full(24, hlo))
            idw_h = idw_interpolate(sx, sy, np.array(vals).T, qx, qy, idw_power)
            home_daily_idw[sub["id"]] = float(np.mean(idw_h))
        base_home = home_daily_idw[sub["id"]]
        est_history[s] = base_home * sub["history_factor"]

    all_true = np.concatenate(all_true)
    all_est = np.concatenate(all_est)

    # 累积暴露（统一加权）：当日轨迹日(权重最高) + 历史逐日(衰减)
    cum_est = cw[0] * est_daily.copy()
    for d in range(lag_days):
        cum_est += cw[d + 1] * est_history[:, d]

    # ── 暴露面重建精度 ──
    rmse = float(np.sqrt(np.mean((all_est - all_true) ** 2)))
    mae = float(np.mean(np.abs(all_est - all_true)))
    ss_res = np.sum((all_true - all_est) ** 2)
    ss_tot = np.sum((all_true - all_true.mean()) ** 2)
    r2 = float(1 - ss_res / ss_tot)

    # ── 主关联：Logistic 回归（校正年龄/BMI/吸烟/SES）──
    X0 = np.column_stack([
        cum_est, df_cov["age"], df_cov["bmi"],
        df_cov["smoke"].astype(float), df_cov["ses"],
    ])
    xmean, xstd = X0.mean(0), X0.std(0) + 1e-8   # 原始特征尺度（供推理标准化）
    X = (X0 - xmean) / xstd                        # 标准化便于系数可比
    y = df_cov["outcome"].astype(float)
    adj = _logistic_irls(np.column_stack([np.ones(len(y)), X]), y)
    crude = _logistic_irls(
        np.column_stack([np.ones(len(y)), (cum_est - cum_est.mean()) / cum_est.std()]), y)

    # ── E-value（未测量混杂稳健性）──
    or_exposure = float(adj["or"][1])
    ev_val = (ev(or_exposure) if used_pkg else _self_evalue(or_exposure))

    # ── IPTW 因果稳健性（高/低暴露二分类处理）──
    iptw = {}
    if used_pkg:
        treat = (cum_est > np.median(cum_est)).astype(int)
        Xc = np.column_stack([df_cov["age"], df_cov["bmi"],
                              df_cov["smoke"].astype(float), df_cov["ses"]])
        Xc = (Xc - Xc.mean(0)) / (Xc.std(0) + 1e-8)
        ps = prop_score(Xc, treat)
        estimate = ipw_est(y, treat, ps)
        if isinstance(estimate, dict):
            ate = estimate["effect"]
            ci = (estimate["ci_low"], estimate["ci_high"])
        else:
            ate, ci = estimate
        smd_before = smd_fn(Xc, treat)
        smd_after = _weighted_smd(Xc, treat, ps)
        iptw = {"ate": ate, "ci": ci,
                "smd_max_before": float(smd_before.max()),
                "smd_max_after": float(smd_after.max()),
                "smd_balanced": bool(smd_after.max() < 0.1)}

    # ── 分布滞后模型（各滞后日独立系数）──
    Xlag = np.column_stack([
        est_daily] + [est_history[:, d] for d in range(lag_days)] + [
        df_cov["age"], df_cov["bmi"], df_cov["smoke"].astype(float)])
    Xlag = (Xlag - Xlag.mean(0)) / (Xlag.std(0) + 1e-8)
    dlm = _logistic_irls(np.column_stack([np.ones(len(y)), Xlag]), y)

    return {
        "n_subj": n_subj,
        "exposure_surface_rmse": rmse, "exposure_surface_mae": mae, "exposure_surface_r2": r2,
        "used_medcausal": used_pkg,
        "or_crude": float(crude["or"][1]), "or_crude_p": float(crude["p"][1]),
        "or_adj": or_exposure, "or_adj_lo": float(adj["ci_lo"][1]),
        "or_adj_hi": float(adj["ci_hi"][1]), "or_adj_p": float(adj["p"][1]),
        "evalue": float(ev_val),
        "iptw": iptw,
        "dlm_coef": dlm["beta"][1:1 + lag_days + 1].tolist(),  # [当日, 历史日1..L] 系数
        "cum_est": cum_est, "y": y,
        "model": {
            "beta": adj["beta"],
            "xmean": xmean, "xstd": xstd,  # 原始特征均值/标准差（供个体推理标准化）
        },
    }
