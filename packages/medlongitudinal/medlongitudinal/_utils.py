"""medlongitudinal 共享私有工具模块（单一事实来源，CRITICAL）。

本模块集中实现全包共用的底层工具，业务模块只做
``from medlongitudinal._utils import ...`` 单向依赖（禁止重复实现）。包括：

1. 输入类型与校验（``_as_float_array`` / ``_check_lengths_equal`` / ``_check_binary`` / ``_as_codes``）
2. 长/宽格式转换（``validate_long`` / ``long_to_wide`` / ``wide_to_long``，pandas 局部 import）
3. 数值稳定性与显著性（``_safe_divide`` / ``_z_to_p`` / ``_ci_bounds`` / ``_auc_roc`` /
   ``_confusion`` / ``_trapz``）——纯 numpy/math，**不引 scipy/sklearn**
4. 轨迹特征向量化核心（``_group_ols_linear`` / ``_group_velocity`` / ``_group_quadratic`` /
   ``_group_residual_std`` / ``_group_cv`` / ``_group_auc`` / ``_group_change_point`` /
   ``_group_stats``）——``np.bincount`` + 批量 ``np.linalg.solve`` + ``np.maximum.reduceat``，
   禁止逐患者 Python 循环
5. 样条/多项式基（``_ns_basis`` / ``_poly_basis``，R8 用）
6. 依赖懒加载（``_lazy`` / ``_get_pandas``）
7. 结果组装与兼容（``_result`` / ``_UnpackableDict``）

依赖边界：本模块顶层仅 import numpy/math/importlib/warnings/typing，
**不 import pandas/scipy/statsmodels/lifelines/torch/matplotlib**，
保证 ``import medlongitudinal`` 不触发任何重依赖。
"""

from __future__ import annotations

import importlib
import math
import warnings
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

# ============================================================================
# 类型与校验
# ============================================================================


def _as_float_array(x, name: str = "输入") -> np.ndarray:
    """把任意序列（含 pandas Series/DataFrame）转为浮点 numpy 数组并校验。

    参数:
        x: 输入向量或矩阵（list / tuple / np.ndarray / pandas 对象均可）。
        name: 变量名，用于报错信息。

    返回:
        np.ndarray（至少 1 维，dtype=float）。

    异常:
        ValueError: 输入为空、无法转数值、含 NaN 或无穷值时抛出（中文信息含 name）。
    """
    try:
        arr = np.asarray(x, dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} 无法转换为数值数组：{exc}") from exc
    if arr.size == 0:
        raise ValueError(f"{name} 为空，不能是空数组")
    if not np.isfinite(arr).all():
        raise ValueError(f"{name} 含 NaN 或无穷值")
    return np.atleast_1d(arr)


def _check_lengths_equal(arrays: Dict[str, np.ndarray]) -> None:
    """校验 dict 中所有数组第一维长度两两一致。

    参数:
        arrays: 变量名 -> 数组 的映射（如 {"y": y, "t": t, "sid": sid}）。

    异常:
        ValueError: 长度不一致时抛出，列出所有变量名与长度（中文）。
    """
    names: List[str] = list(arrays.keys())
    lengths: List[int] = []
    for value in arrays.values():
        arr = np.asarray(value)
        lengths.append(arr.shape[0] if arr.ndim > 0 else 1)
    if len(set(lengths)) > 1:
        detail = "、".join(f"{n}={l}" for n, l in zip(names, lengths))
        raise ValueError(f"输入长度不一致：{detail}")
    if lengths and lengths[0] == 0:
        raise ValueError("输入不能为空数组")


def _check_binary(x, name: str = "分组") -> np.ndarray:
    """校验变量取值必须属于 {0, 1}。

    参数:
        x: 待校验向量。
        name: 变量名，用于报错信息。

    返回:
        校验后的浮点数组 (n,)。

    异常:
        ValueError: 存在 0/1 之外的取值时抛出（中文）。
    """
    arr = _as_float_array(x, name=name)
    uniq = np.unique(arr)
    if not np.all(np.isin(uniq, [0.0, 1.0])):
        raise ValueError(f"{name} 必须为二元变量（取值 ∈ {{0, 1}}），当前取值：{uniq.tolist()}")
    return arr


def _factorize_first_appearance(x: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """无 pandas 兜底的「首次出现序」因子化。

    参数:
        x: 一维数组（元素需可哈希，或经 NaN 特殊处理）。

    返回:
        (codes, uniques)，codes∈[0,K) 按首次出现序，uniques 为对应唯一值。
    """
    mapping: Dict = {}
    codes = np.empty(x.shape[0], dtype=np.int64)
    uniques: List = []
    for i in range(x.shape[0]):
        v = x[i]
        key = "__nan__" if isinstance(v, float) and math.isnan(v) else v
        if key not in mapping:
            mapping[key] = len(uniques)
            uniques.append(v)
        codes[i] = mapping[key]
    return codes, np.asarray(uniques)


def _as_codes(x) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """pd.factorize 语义的分组编码：返回 (codes, sizes, offsets)。

    codes∈[0,K) 按首次出现序；sizes=np.bincount(codes)；offsets=cumsum 起始（长度 K+1）。
    供所有分组向量化入口复用（内部局部 import pandas 或手写首次出现序兜底）。

    参数:
        x: 一维数组（如 subject_id 列）。

    返回:
        (codes, sizes, offsets)，codes 为 int64 (n,)，sizes 为 int64 (K,)，offsets 为 int64 (K+1,)。
    """
    x = np.asarray(x)
    try:
        import pandas as pd  # noqa: PLC0415（局部 import，避免重依赖顶层触发）

        codes, _ = pd.factorize(x, sort=False)
        codes = np.asarray(codes, dtype=np.int64)
    except ImportError:
        codes, _ = _factorize_first_appearance(x)
    k = int(codes.max()) + 1 if codes.size > 0 else 0
    sizes = np.bincount(codes, minlength=k)
    offsets = np.concatenate(([0], np.cumsum(sizes)))
    return codes.astype(np.int64), sizes.astype(np.int64), offsets.astype(np.int64)


# ============================================================================
# 长/宽格式（pandas 局部 import）
# ============================================================================


def _get_pandas():
    """薄封装 _lazy("pandas", "pandas")，返回 pandas 模块。所有 DataFrame 构造统一经此。"""
    return _lazy("pandas", "pandas", extra="pandas")


def validate_long(data, subject_id: str = "subject_id", time: str = "time",
                  value: str = "value"):
    """校验并清洗长格式纵向数据（pandas 局部 import）。

    步骤：
    1. 必须为 pandas.DataFrame 且含 subject_id/time/value 三列；
    2. time/value 数值化（无法转换置 NaN）；
    3. 丢弃 value/time 为 NaN 的行并 warnings.warn 计数；
    4. 同一 (subject_id, time) 重复时对 value 取均值（其余列取首个值）并告警；
    5. 按 (subject_id, time) 排序后返回。

    参数:
        data: 长格式 DataFrame。
        subject_id: 患者 ID 列名。
        time: 时点列名。
        value: 指标值列名。

    返回:
        排序去重后的 pandas.DataFrame。
    """
    pd = _get_pandas()
    if not isinstance(data, pd.DataFrame):
        raise ValueError("data 必须是 pandas.DataFrame（长格式）")
    required = [subject_id, time, value]
    missing = [c for c in required if c not in data.columns]
    if missing:
        raise ValueError(f"长格式数据缺少必需列：{missing}")
    df = data.copy()
    df[time] = pd.to_numeric(df[time], errors="coerce")
    df[value] = pd.to_numeric(df[value], errors="coerce")

    nan_time = int(df[time].isna().sum())
    nan_value = int(df[value].isna().sum())
    if nan_value > 0:
        warnings.warn(f"已丢弃 value 为 NaN 的 {nan_value} 行", stacklevel=2)
    if nan_time > 0:
        warnings.warn(f"已丢弃 time 为 NaN 的 {nan_time} 行", stacklevel=2)
    df = df.dropna(subset=[time, value])

    dup_mask = df.duplicated(subset=[subject_id, time], keep=False)
    if bool(dup_mask.any()):
        warnings.warn(
            f"检测到 {int(dup_mask.sum())} 行重复的 (subject_id, time)，已对 value 取均值",
            stacklevel=2,
        )
        other_cols = [c for c in df.columns if c not in (subject_id, time, value)]
        agg = {value: "mean"}
        for c in other_cols:
            agg[c] = "first"
        df = df.groupby([subject_id, time], as_index=False, sort=False).agg(agg)

    df = df.sort_values([subject_id, time], kind="mergesort").reset_index(drop=True)
    return df


def long_to_wide(data, subject_id: str = "subject_id", time: str = "time",
                 value: str = "value", feature: Optional[str] = None):
    """长→宽格式转换。

    每患者一行；列名为 ``t_{time}``（无 feature）或 MultiIndex ``(feature, time)``（有 feature）；
    时点缺失置 NaN；返回 index=subject_id 的 DataFrame。

    参数:
        data: 长格式 DataFrame。
        subject_id: 患者 ID 列名。
        time: 时点列名。
        value: 指标值列名。
        feature: 多指标列名（可选）。

    返回:
        pandas.DataFrame（宽格式）。
    """
    pd = _get_pandas()
    if not isinstance(data, pd.DataFrame):
        raise ValueError("data 必须是 pandas.DataFrame（长格式）")
    if feature is None:
        df = validate_long(data, subject_id, time, value)
        wide = df.pivot(index=subject_id, columns=time, values=value)
        wide.columns = [f"t_{c}" for c in wide.columns]
    else:
        if feature not in data.columns:
            raise ValueError(f"缺少 feature 列：{feature}")
        df = data.copy()
        df[time] = pd.to_numeric(df[time], errors="coerce")
        df[value] = pd.to_numeric(df[value], errors="coerce")
        df = df.dropna(subset=[time, value])
        wide = df.pivot_table(
            index=subject_id, columns=[feature, time], values=value, aggfunc="mean"
        )
    return wide


def wide_to_long(data, subject_id: str = "subject_id",
                 feature: Optional[str] = None):
    """宽→长格式转换。

    接受两种列命名：
    1. 无 feature：列名 ``t_{time}``（如 t_0/t_6/t_12）；
    2. 有 feature：MultiIndex ``(feature, time)``。

    参数:
        data: 宽格式 DataFrame（index=subject_id，或含 subject_id 列）。
        subject_id: 患者 ID 列名。
        feature: 多指标时输出 feature 列的列名（默认 "feature"）。

    返回:
        长格式 pandas.DataFrame(subject_id, time, value[, feature])。
    """
    pd = _get_pandas()
    if not isinstance(data, pd.DataFrame):
        raise ValueError("data 必须是 pandas.DataFrame（宽格式）")
    df = data.copy()
    feature_name = feature if feature is not None else "feature"

    if isinstance(df.columns, pd.MultiIndex):
        # MultiIndex (feature, time)
        if subject_id not in df.columns.get_level_values(0):
            # subject_id 是索引
            if df.index.name != subject_id:
                df.index.name = subject_id
            long = df.stack(level=[0, 1], future_stack=True).reset_index(name="value")
        else:
            # subject_id 是普通列（首层）
            long = df.set_index(subject_id).stack(
                level=[0, 1], future_stack=True
            ).reset_index(name="value")
        long.columns = [subject_id, feature_name, "time", "value"]
        long["time"] = pd.to_numeric(long["time"], errors="coerce")
        return long

    value_cols = [c for c in df.columns if c != subject_id]
    if subject_id not in df.columns:
        df = df.reset_index()
        if subject_id not in df.columns:
            df = df.rename(columns={df.columns[0]: subject_id})
    long = df.melt(
        id_vars=[subject_id], value_vars=value_cols, var_name="time", value_name="value"
    )
    long["time"] = pd.to_numeric(
        long["time"].astype(str).str.replace(r"^t_", "", regex=True), errors="coerce"
    )
    return long


# ============================================================================
# 数值稳定性与显著性（纯 numpy/math，零 scipy）
# ============================================================================


def _safe_divide(num, den, fill: float = 0.0, eps: float = 1e-8) -> np.ndarray:
    """安全除法：|den| < eps 处置为 fill，否则逐元素相除，防除零。

    参数:
        num: 分子数组。
        den: 分母数组。
        fill: 分母近零时填入的值（默认 0.0；delta 相对变化用 np.nan）。
        eps: 分母绝对值阈值。

    返回:
        逐元素相除结果数组（shape 与广播后一致）。
    """
    num = np.asarray(num, dtype=float)
    den = np.asarray(den, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(np.abs(den) < eps, fill, num / den)


def _z_to_p(z) -> float:
    """双侧 p 值 = erfc(|z|/√2)，下界 1e-300 防下溢为 0（math.erfc，不依赖 scipy）。

    参数:
        z: 标准正态检验统计量。

    返回:
        双侧 p 值（float，≥1e-300）。
    """
    return float(max(math.erfc(abs(float(z)) / math.sqrt(2.0)), 1e-300))


def _norminv(p: float) -> float:
    """标准正态 CDF 的反函数 Φ⁻¹(p)（Acklam 有理近似，相对误差 <1.2e-9，不依赖 scipy）。

    参数:
        p: 概率 ∈ (0,1)。

    返回:
        标准正态分位数 z 使 Φ(z)=p。
    """
    p = float(p)
    if p <= 0.0:
        return -math.inf
    if p >= 1.0:
        return math.inf

    # Acklam 算法系数
    a = [
        -3.969683028665376e01,
        2.209460984245205e02,
        -2.759285104469687e02,
        1.383577518672690e02,
        -3.066479806614716e01,
        2.506628277459239e00,
    ]
    b = [
        -5.447609879822406e01,
        1.615858368580409e02,
        -1.556989798598866e02,
        6.680131188771972e01,
        -1.328068155288572e01,
    ]
    c = [
        -7.784894002430293e-03,
        -3.223964580411365e-01,
        -2.400758277161838e00,
        -2.549732539343734e00,
        4.374664141464968e00,
        2.938163982698783e00,
    ]
    d = [
        7.784695709041462e-03,
        3.224671290700398e-01,
        2.445134137142996e00,
        3.754408661907416e00,
    ]
    plow = 0.02425
    phigh = 1.0 - plow

    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        num = ((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]
        den = (((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0
        return num / den
    if p <= phigh:
        q = p - 0.5
        r = q * q
        num = ((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]
        den = ((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0
        return num * q / den
    q = math.sqrt(-2.0 * math.log(1.0 - p))
    num = ((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]
    den = (((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0
    return -num / den


def _erfcinv(y: float) -> float:
    """erfc 的反函数（纯 math 手写，不依赖 scipy）。

    erfc(x)=y ⇔ x = −Φ⁻¹(y/2)/√2。

    参数:
        y: 互补误差函数值 ∈ (0,2)。

    返回:
        x 使 erfc(x)=y。
    """
    y = float(y)
    if y <= 0.0:
        return math.inf
    if y >= 2.0:
        return -math.inf
    return -_norminv(y / 2.0) / math.sqrt(2.0)


def _ci_bounds(effect, se, alpha: float = 0.05) -> Tuple[float, float]:
    """effect ± z_{1-α/2}·se 置信区间，z = √2·erfcinv(α)（手写 _erfcinv，不依赖 scipy）。

    α=0.05 时 z=1.959963984540054。

    参数:
        effect: 点估计（系数尺度）。
        se: 标准误（与 effect 同尺度）。
        alpha: 双侧显著性水平。

    返回:
        (ci_low, ci_high)。
    """
    z = math.sqrt(2.0) * _erfcinv(alpha)
    effect = float(effect)
    se = float(se)
    return float(effect - z * se), float(effect + z * se)


def _auc_roc(y_true, y_score) -> float:
    """ROC AUC，numpy 秩和 Mann-Whitney 公式（y_true∈{0,1}）。

    处理并列分数（ties 取平均秩）。空类（无正或负样本）或全同分返回 0.5。

    参数:
        y_true: 二分类标签 (n,)。
        y_score: 预测分数 (n,)（越大越倾向正类）。

    返回:
        AUC（float）。
    """
    y_true = np.asarray(y_true, dtype=float)
    y_score = np.asarray(y_score, dtype=float)
    n = y_score.shape[0]
    n_pos = int(np.sum(y_true == 1))
    n_neg = int(np.sum(y_true == 0))
    if n_pos == 0 or n_neg == 0:
        return 0.5
    order = np.argsort(y_score, kind="mergesort")
    sorted_scores = y_score[order]
    ranks = np.empty(n, dtype=float)
    i = 0
    while i < n:
        j = i + 1
        while j < n and sorted_scores[j] == sorted_scores[i]:
            j += 1
        # 1-based 平均秩
        avg_rank = (i + j - 1) / 2.0 + 1.0
        ranks[order[i:j]] = avg_rank
        i = j
    sum_ranks_pos = float(np.sum(ranks[y_true == 1]))
    auc = (sum_ranks_pos - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg)
    return float(auc)


def _confusion(y_true, y_pred) -> Dict[str, float]:
    """二分类混淆指标。

    参数:
        y_true: 真实标签 (n,) ∈ {0,1}。
        y_pred: 预测标签 (n,) ∈ {0,1}。

    返回:
        {"accuracy", "sensitivity", "specificity"}；无正/负类时对应项 NaN。
    """
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    n = len(y_true)
    tp = float(np.sum((y_pred == 1) & (y_true == 1)))
    tn = float(np.sum((y_pred == 0) & (y_true == 0)))
    fp = float(np.sum((y_pred == 1) & (y_true == 0)))
    fn = float(np.sum((y_pred == 0) & (y_true == 1)))
    accuracy = (tp + tn) / n if n > 0 else float("nan")
    sensitivity = tp / (tp + fn) if (tp + fn) > 0 else float("nan")
    specificity = tn / (tn + fp) if (tn + fp) > 0 else float("nan")
    return {
        "accuracy": float(accuracy),
        "sensitivity": float(sensitivity),
        "specificity": float(specificity),
    }


def _trapz(y, x=None) -> float:
    """梯形积分兼容封装：优先 np.trapezoid，numpy<2 回退 np.trapz。

    供 AUC 与测试交叉校验。

    参数:
        y: 被积函数值 (n,)。
        x: 采样点 (n,)（None 时默认等距 0..n-1）。

    返回:
        定积分（float）。
    """
    y = np.asarray(y, dtype=float)
    if x is None:
        x = np.arange(len(y), dtype=float)
    else:
        x = np.asarray(x, dtype=float)
    if hasattr(np, "trapezoid"):
        return float(np.trapezoid(y, x))
    return float(np.trapz(y, x))


# ============================================================================
# 轨迹向量化核心（供 trajectory.py 调用）
# ============================================================================


def _group_ols_linear(t, y, sid, sizes) -> Tuple[np.ndarray, np.ndarray]:
    """分组 OLS 线性拟合（向量化）。

    slope = Σ(t−t̄)(y−ȳ)/Σ(t−t̄)²，intercept = ȳ − slope·t̄。
    Sxx<1e-12 → slope=NaN。

    参数:
        t: 时点 (n,)。
        y: 指标值 (n,)。
        sid: 分组编码 (n,) ∈ [0,K)。
        sizes: 每组样本数 (K,)。

    返回:
        (slope(K,), intercept(K,))。
    """
    t = np.asarray(t, dtype=float)
    y = np.asarray(y, dtype=float)
    sid = np.asarray(sid, dtype=np.int64)
    sizes = np.asarray(sizes, dtype=np.int64)
    k = sizes.shape[0]
    mean_t = np.bincount(sid, weights=t, minlength=k) / np.maximum(sizes, 1)
    mean_y = np.bincount(sid, weights=y, minlength=k) / np.maximum(sizes, 1)
    tc = t - mean_t[sid]
    yc = y - mean_y[sid]
    sxx = np.bincount(sid, weights=tc * tc, minlength=k)
    sxy = np.bincount(sid, weights=tc * yc, minlength=k)
    with np.errstate(divide="ignore", invalid="ignore"):
        slope = np.where(sxx > 1e-12, sxy / sxx, np.nan)
    intercept = mean_y - slope * mean_t
    return slope, intercept


def _group_velocity(t, y, sizes, offsets) -> np.ndarray:
    """velocity = (y_last − y_first)/(t_last − t_first)；时间跨度≈0 → NaN。

    参数:
        t: 时点 (n,)。
        y: 指标值 (n,)。
        sizes: 每组样本数 (K,)。
        offsets: 每组起始下标 (K+1,)。

    返回:
        velocity (K,)。
    """
    t = np.asarray(t, dtype=float)
    y = np.asarray(y, dtype=float)
    sizes = np.asarray(sizes, dtype=np.int64)
    offsets = np.asarray(offsets, dtype=np.int64)
    y_first = y[offsets[:-1]]
    y_last = y[offsets[1:] - 1]
    t_first = t[offsets[:-1]]
    t_last = t[offsets[1:] - 1]
    dt = t_last - t_first
    with np.errstate(divide="ignore", invalid="ignore"):
        velocity = np.where(np.abs(dt) > 1e-12, (y_last - y_first) / dt, np.nan)
    return velocity


def _group_quadratic(t, y, sid, sizes) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """分组二次回归 y=b0+b1·t+b2·t²（批量正规方程，向量化）。

    S0..S4=bincount(t^k)、Sy/Sty/St2y=bincount(t^k·y)；A(K,3,3)、b(K,3)；
    ``coef=np.linalg.solve(A,b)``（批量）；n<3 或 A 奇异 → 对应行 NaN。
    acceleration = b2（PRD 定义「二阶项系数」，非 2·b2）。

    参数:
        t: 时点 (n,)。
        y: 指标值 (n,)。
        sid: 分组编码 (n,) ∈ [0,K)。
        sizes: 每组样本数 (K,)。

    返回:
        (b0(K,), b1(K,), b2(K,))，b2 即加速度。
    """
    t = np.asarray(t, dtype=float)
    y = np.asarray(y, dtype=float)
    sid = np.asarray(sid, dtype=np.int64)
    sizes = np.asarray(sizes, dtype=np.int64)
    k = sizes.shape[0]
    t2 = t * t
    s0 = sizes.astype(float)
    s1 = np.bincount(sid, weights=t, minlength=k)
    s2 = np.bincount(sid, weights=t2, minlength=k)
    s3 = np.bincount(sid, weights=t2 * t, minlength=k)
    s4 = np.bincount(sid, weights=t2 * t2, minlength=k)
    sy = np.bincount(sid, weights=y, minlength=k)
    sty = np.bincount(sid, weights=t * y, minlength=k)
    st2y = np.bincount(sid, weights=t2 * y, minlength=k)

    a = np.empty((k, 3, 3), dtype=float)
    a[:, 0, 0] = s0
    a[:, 0, 1] = s1
    a[:, 0, 2] = s2
    a[:, 1, 0] = s1
    a[:, 1, 1] = s2
    a[:, 1, 2] = s3
    a[:, 2, 0] = s2
    a[:, 2, 1] = s3
    a[:, 2, 2] = s4
    b = np.stack([sy, sty, st2y], axis=1)

    coef = np.full((k, 3), np.nan, dtype=float)
    valid = sizes >= 3
    if np.any(valid):
        try:
            # 批量 solve 要求 RHS 为 (K, 3, 1)（见 numpy gufunc 签名 (m,m),(m,n)->(m,n)）
            sol = np.linalg.solve(a[valid], b[valid][:, :, None])[:, :, 0]
            coef[valid] = sol
        except np.linalg.LinAlgError:
            # 单个奇异矩阵回退到逐组求解（仅在病态数据下触发）
            for idx in np.where(valid)[0]:
                try:
                    coef[idx] = np.linalg.solve(a[idx], b[idx])
                except np.linalg.LinAlgError:
                    coef[idx] = np.nan
    return coef[:, 0], coef[:, 1], coef[:, 2]


def _group_residual_std(t, y, sid, sizes, slope, intercept) -> np.ndarray:
    """线性拟合残差标准差（波动度）。

    resid = y − (intercept + slope·t)；SSE = bincount(resid²)；
    fluctuation = sqrt(SSE/max(n−2,1))；n<3 → NaN。

    参数:
        t: 时点 (n,)。
        y: 指标值 (n,)。
        sid: 分组编码 (n,)。
        sizes: 每组样本数 (K,)。
        slope: 线性斜率 (K,)。
        intercept: 线性截距 (K,)。

    返回:
        fluctuation (K,)。
    """
    t = np.asarray(t, dtype=float)
    y = np.asarray(y, dtype=float)
    sid = np.asarray(sid, dtype=np.int64)
    sizes = np.asarray(sizes, dtype=np.int64)
    slope = np.asarray(slope, dtype=float)
    intercept = np.asarray(intercept, dtype=float)
    k = sizes.shape[0]
    resid = y - (intercept[sid] + slope[sid] * t)
    sse = np.bincount(sid, weights=resid * resid, minlength=k)
    dof = np.maximum(sizes - 2, 1).astype(float)
    with np.errstate(invalid="ignore", divide="ignore"):
        fluctuation = np.sqrt(sse / dof)
    return np.where(sizes >= 3, fluctuation, np.nan)


def _group_cv(y, sid, sizes) -> np.ndarray:
    """变异系数 cv = std(y, ddof=0)/mean(y)；mean≈0 → NaN。

    参数:
        y: 指标值 (n,)。
        sid: 分组编码 (n,)。
        sizes: 每组样本数 (K,)。

    返回:
        cv (K,)。
    """
    y = np.asarray(y, dtype=float)
    sid = np.asarray(sid, dtype=np.int64)
    sizes = np.asarray(sizes, dtype=np.int64)
    k = sizes.shape[0]
    mean_y = np.bincount(sid, weights=y, minlength=k) / np.maximum(sizes, 1)
    yc = y - mean_y[sid]
    var_g = np.bincount(sid, weights=yc * yc, minlength=k) / np.maximum(sizes, 1)
    std_g = np.sqrt(np.maximum(var_g, 0.0))
    with np.errstate(divide="ignore", invalid="ignore"):
        cv = np.where(np.abs(mean_y) > 1e-12, std_g / mean_y, np.nan)
    return cv


def _group_auc(t, y, sid, sizes) -> np.ndarray:
    """分段梯形积分 AUC（向量化，非均匀时间步正确）。

    inc = 0.5·diff(t)·(y[1:]+y[:-1])；跨患者边界置 0；
    auc = bincount(sid[:-1], weights=inc, minlength=K)；n<2 → NaN。

    参数:
        t: 时点 (n,)。
        y: 指标值 (n,)。
        sid: 分组编码 (n,)。
        sizes: 每组样本数 (K,)。

    返回:
        auc (K,)。
    """
    t = np.asarray(t, dtype=float)
    y = np.asarray(y, dtype=float)
    sid = np.asarray(sid, dtype=np.int64)
    sizes = np.asarray(sizes, dtype=np.int64)
    k = sizes.shape[0]
    dt = np.diff(t)
    inc = 0.5 * dt * (y[:-1] + y[1:])
    boundary = sid[:-1] != sid[1:]
    inc = np.where(boundary, 0.0, inc)
    auc = np.bincount(sid[:-1], weights=inc, minlength=k)
    return np.where(sizes >= 2, auc, np.nan)


def _group_change_point(t, y, sid, sizes, offsets) -> np.ndarray:
    """转折点 = 一阶差分绝对值峰值「到达时点」t_{j+1}（向量化）。

    dy = diff(y)；跨边界置 -inf；分组 argmax 向量化：
    seg_max = maximum.reduceat(|dy|, offsets[:-1]) → is_max 掩码 →
    rank（非 max 置 INT_MAX）→ minimum.reduceat 取每组首个 max 索引 j →
    change_point = t[j+1]；n<2 或 |dy| 全 0 → NaN。

    参数:
        t: 时点 (n,)。
        y: 指标值 (n,)。
        sid: 分组编码 (n,)。
        sizes: 每组样本数 (K,)。
        offsets: 每组起始下标 (K+1,)。

    返回:
        change_point (K,)。
    """
    t = np.asarray(t, dtype=float)
    y = np.asarray(y, dtype=float)
    sid = np.asarray(sid, dtype=np.int64)
    sizes = np.asarray(sizes, dtype=np.int64)
    offsets = np.asarray(offsets, dtype=np.int64)
    k = sizes.shape[0]
    dy = np.diff(y)
    n1 = dy.shape[0]
    if n1 == 0:
        # 无任何差分（n<=1）：全部组无转折点 → NaN
        return np.full(k, np.nan, dtype=float)

    boundary = sid[:-1] != sid[1:]
    ady = np.where(boundary, -np.inf, np.abs(dy))

    # 对 sizes<2 的组（无差分）做越界保护：reduceat 起始下标须 < n1，截断到 n1-1
    starts = np.minimum(offsets[:-1], n1 - 1)
    seg_max = np.maximum.reduceat(ady, starts)
    is_max = (ady == seg_max[sid[:-1]]) & np.isfinite(ady)
    rank = np.where(is_max, np.arange(n1, dtype=np.int64), np.iinfo(np.int64).max)
    first = np.minimum.reduceat(rank, starts)

    change_point = np.full(k, np.nan, dtype=float)
    valid = (sizes >= 2) & (seg_max > 0.0) & np.isfinite(seg_max)
    change_point[valid] = t[first[valid] + 1]
    return change_point


def _group_stats(t, y, sid, sizes, offsets) -> Dict[str, np.ndarray]:
    """轨迹特征聚合入口：调用上述全部，返回各 (K,) 数组。

    返回键：
    ``slope, intercept, velocity, acceleration, fluctuation, cv, auc, change_point``。

    参数:
        t: 时点 (n,)。
        y: 指标值 (n,)。
        sid: 分组编码 (n,)。
        sizes: 每组样本数 (K,)。
        offsets: 每组起始下标 (K+1,)。

    返回:
        dict[str, np.ndarray]，每个值长度 K。
    """
    t = np.asarray(t, dtype=float)
    y = np.asarray(y, dtype=float)
    sid = np.asarray(sid, dtype=np.int64)
    sizes = np.asarray(sizes, dtype=np.int64)
    offsets = np.asarray(offsets, dtype=np.int64)

    slope, intercept = _group_ols_linear(t, y, sid, sizes)
    velocity = _group_velocity(t, y, sizes, offsets)
    _, _, acceleration = _group_quadratic(t, y, sid, sizes)
    fluctuation = _group_residual_std(t, y, sid, sizes, slope, intercept)
    cv = _group_cv(y, sid, sizes)
    auc = _group_auc(t, y, sid, sizes)
    change_point = _group_change_point(t, y, sid, sizes, offsets)

    sparse = sizes < 2
    slope = np.where(sparse, np.nan, slope)
    velocity = np.where(sparse, np.nan, velocity)
    acceleration = np.where(sparse, np.nan, acceleration)
    fluctuation = np.where(sparse, np.nan, fluctuation)
    auc = np.where(sparse, np.nan, auc)
    change_point = np.where(sparse, np.nan, change_point)

    return {
        "slope": slope,
        "intercept": intercept,
        "velocity": velocity,
        "acceleration": acceleration,
        "fluctuation": fluctuation,
        "cv": cv,
        "auc": auc,
        "change_point": change_point,
    }


# ============================================================================
# 样条/多项式基（R8 用，numpy 手写）
# ============================================================================


def _ns_basis(x, knots) -> np.ndarray:
    """自然三次样条基（Hastie 截断幂构造，numpy 手写，不引 R）。

    knots = 内结点升序，K = len(knots)：
    B[:,0]=1；B[:,1]=x；
    d_k(x) = ((x−knots[k])₊³ − (x−knots[K−1])₊³) / (knots[K−1]−knots[k])；
    B[:,k+2] = d_k(x) − d_{K−2}(x)，k=0..K−3。

    返回 (n, K)；[knots[0], knots[K−1]] 外线性外推。

    参数:
        x: 采样点 (n,)。
        knots: 内结点（升序，≥2 个）。

    返回:
        基矩阵 (n, K)。
    """
    x = np.asarray(x, dtype=float).reshape(-1)
    knots = np.asarray(knots, dtype=float).reshape(-1)
    n_knots = len(knots)
    if n_knots < 2:
        raise ValueError("自然三次样条至少需要 2 个内结点")
    if np.any(np.diff(knots) <= 0):
        raise ValueError("knots 必须严格升序")

    xx = x[:, None]  # (n, 1)
    kk = knots[None, :]  # (1, K)
    xi_last = knots[n_knots - 1]

    def _pos_cube(z: np.ndarray) -> np.ndarray:
        return np.maximum(z, 0.0) ** 3

    num = _pos_cube(xx - kk[:, :-1]) - _pos_cube(xx - xi_last)  # (n, K-1)
    den = xi_last - kk[:, :-1]  # (1, K-1)
    d = num / den  # (n, K-1)

    b = np.empty((x.shape[0], n_knots), dtype=float)
    b[:, 0] = 1.0
    b[:, 1] = x
    d_last = d[:, n_knots - 2]  # d_{K-2}
    for kkidx in range(n_knots - 2):
        b[:, kkidx + 2] = d[:, kkidx] - d_last
    return b


def _poly_basis(x, degree: int) -> np.ndarray:
    """多项式基 [1, x, x², ..., x^degree]，返回 (n, degree+1)。（R8 poly_degree 用）

    参数:
        x: 采样点 (n,)。
        degree: 多项式最高阶（≥0）。

    返回:
        基矩阵 (n, degree+1)。
    """
    x = np.asarray(x, dtype=float).reshape(-1)
    if int(degree) < 0:
        raise ValueError("degree 必须 ≥ 0")
    return np.column_stack([x ** k for k in range(int(degree) + 1)])


# ============================================================================
# 依赖懒加载
# ============================================================================


def _lazy(mod: str, pkg: str, extra: Optional[str] = None):
    """importlib.import_module(mod)；失败抛 ImportError 友好提示（中文，附 pip install）。

    参数:
        mod: 模块路径（如 "statsmodels.regression.mixed_linear_model"）。
        pkg: 展示名（如 "statsmodels"）。
        extra: optional-dependencies 组名（如 "torch" → medlongitudinal[torch]）。

    返回:
        导入的模块对象。

    异常:
        ImportError: 缺失依赖时抛出，含安装提示。
    """
    try:
        return importlib.import_module(mod)
    except ImportError as exc:
        if extra is not None:
            hint = (
                f"缺少 {pkg} 依赖，请执行 pip install medlongitudinal[{extra}]"
                f"（或 pip install {pkg}）"
            )
        else:
            hint = f"缺少 {pkg} 依赖，请执行 pip install {pkg}"
        raise ImportError(hint) from exc


# ============================================================================
# 结果组装与兼容
# ============================================================================


def _result(effect, se, ci_low, ci_high, p_value, **extra) -> dict:
    """统一组装主效应 dict：{effect, se, ci_low, ci_high, p_value} + extra。

    数值一律 float(...) 包裹（JSON 可序列化）。

    参数:
        effect: 主效应点估计（系数尺度）。
        se: 标准误。
        ci_low: 95% CI 下界。
        ci_high: 95% CI 上界。
        p_value: Wald 双侧 p 值。
        **extra: 追加键（如 hazard_ratio / fixed_effects / model 等）。

    返回:
        dict。
    """
    out = {
        "effect": float(effect),
        "se": float(se),
        "ci_low": float(ci_low),
        "ci_high": float(ci_high),
        "p_value": float(p_value),
    }
    out.update(extra)
    return out


class _UnpackableDict(dict):
    """dict 子类：__iter__ 按 unpack_order 产出值，支持 tuple 解包（与 medcausal 同设计）。

    参数:
        unpack_order: 键名列表，__iter__ 依次产出这些键对应的值；
            缺省为 dict 插入顺序。

    语义差异（重要）:
        - ``d["key"]`` / ``d.items()`` / ``len(d)``：仍是普通 dict 语义，
          ``len(d)`` 返回**键的数量**（不是 unpack_order 长度）。
        - ``list(d)`` / 迭代 / tuple 解包：仅按 ``unpack_order`` 产出**值**。
    """

    def __init__(self, *args, unpack_order: Optional[Iterable[str]] = None, **kwargs):
        super().__init__(*args, **kwargs)
        if unpack_order is None:
            self._unpack_order = list(self.keys())
        else:
            self._unpack_order = list(unpack_order)

    def __iter__(self):
        return iter(self[key] for key in self._unpack_order)


__all__ = [
    "_as_float_array",
    "_check_lengths_equal",
    "_check_binary",
    "_as_codes",
    "_factorize_first_appearance",
    "validate_long",
    "long_to_wide",
    "wide_to_long",
    "_safe_divide",
    "_z_to_p",
    "_ci_bounds",
    "_auc_roc",
    "_confusion",
    "_trapz",
    "_group_ols_linear",
    "_group_velocity",
    "_group_quadratic",
    "_group_residual_std",
    "_group_cv",
    "_group_auc",
    "_group_change_point",
    "_group_stats",
    "_ns_basis",
    "_poly_basis",
    "_lazy",
    "_get_pandas",
    "_result",
    "_UnpackableDict",
]
