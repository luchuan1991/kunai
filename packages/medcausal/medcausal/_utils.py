"""medcausal 共享私有工具模块（单一事实来源，CRITICAL）。

本模块集中实现全包共用的底层统计工具，业务模块只做
``from medcausal._utils import ...`` 单向依赖（禁止重复实现）。包括：

1. 输入类型与校验（``_as_float_array`` / ``_check_lengths_equal`` / ``_check_binary`` / ``_check_ps``）
2. 数值稳定性（``_clip_ps`` / ``_trim_weights`` / ``_ess`` / ``_safe_divide`` / ``_stabilize_iptw``）
3. 稳健方差（``_sandwich_se`` / ``_hajek_iptw_se``）——唯一实现，全包复用
4. 显著性（``_z_to_p`` / ``_ci_bounds``）
5. 平衡性（``_weighted_smd`` / ``_check_balance``）
6. bootstrap（``_bootstrap`` / ``_percentile_ci``）
7. 交叉拟合（``_predict_value`` / ``_cross_fit_predict``）
8. 多重比较（``_adjust_pvalues``）
9. 向后兼容（``_UnpackableDict``）

依赖边界：本模块仅在顶层导入 numpy 与 scipy.stats.norm，sklearn 在
``_cross_fit_predict`` 内局部导入，保证 ``import medcausal`` 不触发 pandas/statsmodels。
"""

from __future__ import annotations

from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple, Union

import numpy as np
from scipy.stats import norm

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
        arrays: 变量名 -> 数组 的映射（如 {"y": y, "treatment": t, "ps": ps}）。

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
    if len(lengths) > 0 and lengths[0] == 0:
        raise ValueError("输入不能为空数组")


def _check_binary(x, name: str = "treatment") -> np.ndarray:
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


def _check_ps(ps, eps: float = 1e-3) -> np.ndarray:
    """校验倾向得分 ps ∈ [0, 1] 并自动截断。

    参数:
        ps: 倾向得分向量 (n,)。
        eps: 截断下限，实际截断到 [eps, 1-eps]。

    返回:
        _clip_ps(ps, eps)，即截断后的 (n,) 数组。
    """
    ps = _as_float_array(ps, name="倾向得分 ps")
    return _clip_ps(ps, eps)


# ============================================================================
# 数值稳定性
# ============================================================================


def _clip_ps(ps, eps: float = 1e-3) -> np.ndarray:
    """倾向得分截断 np.clip(ps, eps, 1-eps)，防除零与 log 下溢。

    eps 为全局默认截断常量（1e-3，可配置）。
    """
    ps = np.asarray(ps, dtype=float)
    return np.clip(ps, eps, 1.0 - eps)


def _trim_weights(weights, trim_quantile: float = 0.95) -> Tuple[np.ndarray, int, np.ndarray]:
    """权重缩尾：w = np.minimum(w, quantile(w, trim_quantile))。

    参数:
        weights: 原始权重向量 (n,)。
        trim_quantile: 缩尾分位（默认 0.95）。None 或 >=1 表示不缩尾。

    返回:
        (w_trimmed, n_trimmed, trimmed_mask)：
        w_trimmed 为缩尾后权重，n_trimmed 为被缩尾个体数，trimmed_mask 为布尔掩码。
    """
    weights = _as_float_array(weights, name="权重 weights")
    if trim_quantile is None or trim_quantile >= 1.0:
        return weights.copy(), 0, np.zeros(len(weights), dtype=bool)
    q = float(np.quantile(weights, float(trim_quantile)))
    w = np.minimum(weights, q)
    trimmed_mask = weights > q
    return w, int(trimmed_mask.sum()), trimmed_mask


def _ess(weights) -> float:
    """有效样本量 ESS = (Σw)² / Σw²。"""
    weights = _as_float_array(weights, name="权重 weights")
    return float(np.sum(weights) ** 2 / np.sum(weights ** 2))


def _safe_divide(num, den, fill: float = 0.0) -> np.ndarray:
    """安全除法：|den| < 1e-8 处置为 fill，否则逐元素相除，防除零。"""
    num = np.asarray(num, dtype=float)
    den = np.asarray(den, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(np.abs(den) < 1e-8, fill, num / den)


def _stabilize_iptw(treatment, ps, target: str = "ATE") -> np.ndarray:
    """稳定化 IPTW 权重（用于横断面）。

    参数:
        treatment: 处理指示 (n,)，0/1。
        ps: 倾向得分 (n,)，已截断。
        target: "ATE" 或 "ATT"。

    返回:
        (n,) 权重向量。

    公式:
        - ATE：分子 T·p̄ + (1-T)(1-p̄)，分母 T·ps + (1-T)(1-ps)，p̄=mean(T)。
        - ATT：处理组权重 = 1，对照组权重 = ps / (1-ps)。
    """
    treatment = _check_binary(treatment, "处理 treatment")
    ps = _as_float_array(ps, name="倾向得分 ps")
    if target == "ATT":
        w = np.ones_like(ps)
        control = treatment == 0
        w[control] = ps[control] / (1.0 - ps[control])
        return w
    if target != "ATE":
        raise ValueError(f"未知 target：{target}（可选 ATE/ATT）")
    pbar = float(np.mean(treatment))
    num = treatment * pbar + (1.0 - treatment) * (1.0 - pbar)
    den = treatment * ps + (1.0 - treatment) * (1.0 - ps)
    return _safe_divide(num, den)


# ============================================================================
# 稳健方差（唯一实现，全包复用）
# ============================================================================


def _sandwich_cov(X, weights, resid, cov_type: str = "HC0") -> np.ndarray:
    """加权回归稳健（sandwich）协方差矩阵（full V，供 delta 法）。

    参数:
        X: 设计矩阵 (n, p)（含截距列）。
        weights: 回归权重 (n,)（WLS 的权重，非平方）。
        resid: 残差 (n,)。
        cov_type: "HC0" 或 "HC1"。

    返回:
        V = bread · meat · bread，形状 (p, p)，其中
        bread = (X'WX)^{-1}，meat = X'·diag(w²·resid²)·X。
    """
    X = np.asarray(X, dtype=float)
    weights = np.asarray(weights, dtype=float)
    resid = np.asarray(resid, dtype=float)
    n, p = X.shape
    bread = np.linalg.inv((X * weights[:, None]).T @ X)
    meat = (X * (weights ** 2 * resid ** 2)[:, None]).T @ X
    if cov_type == "HC1":
        meat = meat * (n / max(n - p, 1))
    elif cov_type != "HC0":
        raise ValueError(f"未知 cov_type：{cov_type}（可选 HC0/HC1）")
    return bread @ meat @ bread


def _sandwich_se(X, weights, resid, cov_type: str = "HC0") -> np.ndarray:
    """加权回归稳健（sandwich）标准误（sqrt(diag(V))）。

    参数:
        X: 设计矩阵 (n, p)（含截距列）。
        weights: 回归权重 (n,)（WLS 的权重，非平方）。
        resid: 残差 (n,)。
        cov_type: "HC0"（Eicker-White）或 "HC1"（乘 n/(n-p)）。

    返回:
        sqrt(diag(V))，形状 (p,)。其中 V = bread · meat · bread，
        bread = (X'WX)^{-1}，meat = X'·diag(w²·resid²)·X（HC0）。
    """
    return np.sqrt(np.diag(_sandwich_cov(X, weights, resid, cov_type)))


def _hajek_iptw_se(y, treatment, weights, target: str = "ATE") -> float:
    """Hájek IPTW 影响函数稳健标准误（修复旧版 np.var(w*y)/n 的错误方差）。

    参数:
        y: 结局变量 (n,)。
        treatment: 处理指示 (n,)，0/1。
        weights: IPTW 权重 (n,)（ATE/ATT 对应的权重方案）。
        target: "ATE" 或 "ATT"（影响估计量均值定义，SE 公式一致）。

    返回:
        稳健标准误（float）。

    公式:
        μ1 = ΣwTy/ΣwT，μ0 = Σw(1-T)y/Σw(1-T)；
        ψ_i = T_i·w_i·(y_i-μ1)/π̄1 - (1-T_i)·w_i·(y_i-μ0)/π̄0，
        其中 π̄1 = ΣwT/n，π̄0 = Σw(1-T)/n；
        SE = sqrt(Σψ²/n²)。
    """
    y = _as_float_array(y, name="结局 y")
    treatment = _check_binary(treatment, "处理 treatment")
    weights = _as_float_array(weights, name="权重 weights")
    _check_lengths_equal({"y": y, "treatment": treatment, "weights": weights})
    n = len(y)
    w1 = weights * treatment
    w0 = weights * (1.0 - treatment)
    mu1 = _safe_divide(np.sum(w1 * y), np.sum(w1), fill=0.0)
    mu0 = _safe_divide(np.sum(w0 * y), np.sum(w0), fill=0.0)
    pi1 = np.sum(w1) / n
    pi0 = np.sum(w0) / n
    term1 = _safe_divide(treatment * weights * (y - mu1), pi1)
    term0 = _safe_divide((1.0 - treatment) * weights * (y - mu0), pi0)
    psi = term1 - term0
    return float(np.sqrt(np.sum(psi ** 2) / n ** 2))


# ============================================================================
# 显著性
# ============================================================================


def _z_to_p(z) -> float:
    """双侧 p 值 2*(1-Φ(|z|))，下界 1e-300 防下溢为 0。"""
    return float(max(2.0 * (1.0 - norm.cdf(abs(float(z)))), 1e-300))


def _ci_bounds(effect, se, alpha: float = 0.05) -> Tuple[float, float]:
    """effect ± z_{1-α/2}·se 置信区间，z = scipy.stats.norm.ppf(1-α/2)。"""
    z = float(norm.ppf(1.0 - alpha / 2.0))
    return float(effect - z * se), float(effect + z * se)


# ============================================================================
# 平衡性
# ============================================================================


def _wmean(x: np.ndarray, w: Optional[np.ndarray]) -> float:
    """加权均值；w=None 时退化为普通均值。"""
    x = np.asarray(x, dtype=float)
    if w is None:
        return float(np.mean(x))
    den = float(np.sum(w))
    if den < 1e-12:
        return float("nan")
    return float(np.sum(w * x) / den)


def _wvar(x: np.ndarray, w: Optional[np.ndarray]) -> float:
    """加权总体方差（Σw(x-μ)²/Σw）；w=None 时退化为 np.var（ddof=0，与旧版一致）。"""
    x = np.asarray(x, dtype=float)
    if w is None:
        return float(np.var(x))
    den = float(np.sum(w))
    if den < 1e-12:
        return float("nan")
    mu = float(np.sum(w * x) / den)
    return float(np.sum(w * (x - mu) ** 2) / den)


def _weighted_smd(X, treatment, weights=None, binary_vars=None) -> np.ndarray:
    """加权标准化均差 SMD（每协变量）。

    参数:
        X: 协变量矩阵 (n, p)。
        treatment: 处理指示 (n,)，0/1。
        weights: 可选权重 (n,)；None 时退化为未加权 SMD（与旧版逐位一致）。
        binary_vars: 布尔数组 (p,)，标记二分类变量（走加权比例差）；None 时全部按连续处理。

    返回:
        (p,) SMD 绝对值数组。连续变量 = 加权均值差 / 加权合并标准差
        （合并方差 = (var1+var0)/2 + 1e-8）；二分类 = |p1 - p0|。
    """
    X = _as_float_array(X, name="协变量 X")
    treatment = _check_binary(treatment, "处理 treatment")
    if X.ndim == 1:
        X = X.reshape(-1, 1)
    n, p = X.shape
    if len(treatment) != n:
        raise ValueError(f"协变量 X 与处理 treatment 长度不一致：X={n}, treatment={len(treatment)}")
    if binary_vars is None:
        binary_vars = np.zeros(p, dtype=bool)
    else:
        binary_vars = np.asarray(binary_vars, dtype=bool).reshape(-1)
        if len(binary_vars) != p:
            raise ValueError(
                f"binary_vars 长度 {len(binary_vars)} 与协变量列数 {p} 不一致"
            )
    if weights is not None:
        weights = _as_float_array(weights, name="权重 weights")
        if len(weights) != n:
            raise ValueError(f"权重 weights 长度 {len(weights)} 与样本量 {n} 不一致")
    t1 = treatment == 1
    t0 = treatment == 0
    smds = np.zeros(p, dtype=float)
    for j in range(p):
        x = X[:, j]
        x1 = x[t1]
        x0 = x[t0]
        w1 = None if weights is None else weights[t1]
        w0 = None if weights is None else weights[t0]
        if binary_vars[j]:
            p1 = _wmean(x1, w1)
            p0 = _wmean(x0, w0)
            smds[j] = abs(p1 - p0)
        else:
            mu1 = _wmean(x1, w1)
            mu0 = _wmean(x0, w0)
            var1 = _wvar(x1, w1)
            var0 = _wvar(x0, w0)
            smds[j] = abs(mu1 - mu0) / np.sqrt((var1 + var0) / 2.0 + 1e-8)
    return smds


def _check_balance(X, treatment, weights=None, smd_threshold: float = 0.1,
                   core_threshold: float = 0.05, core_mask=None) -> dict:
    """加权前后平衡性诊断（供 propensity / msm 复用）。

    参数:
        X: 协变量矩阵 (n, p)。
        treatment: 处理指示 (n,)。
        weights: 可选权重 (n,)。
        smd_threshold: 普通混杂 SMD 阈值（默认 0.1）。
        core_threshold: 核心混杂 SMD 阈值（默认 0.05）。
        core_mask: 布尔数组 (p,)，标记核心混杂。

    返回:
        {"smd_unweighted", "smd_weighted", "balanced", "failed_vars"}。
        failed_vars 为未通过阈值的变量下标列表（int）。
    """
    X = _as_float_array(X, name="协变量 X")
    if X.ndim == 1:
        X = X.reshape(-1, 1)
    p = X.shape[1]
    treatment = _check_binary(treatment, "处理 treatment")
    smd_un = _weighted_smd(X, treatment, weights=None)
    smd_w = _weighted_smd(X, treatment, weights=weights)
    if core_mask is None:
        core_mask = np.zeros(p, dtype=bool)
    else:
        core_mask = np.asarray(core_mask, dtype=bool).reshape(-1)
    thresholds = np.where(core_mask, core_threshold, smd_threshold)
    failed = smd_w > thresholds
    failed_vars = [int(i) for i in np.where(failed)[0]]
    return {
        "smd_unweighted": smd_un,
        "smd_weighted": smd_w,
        "balanced": bool(np.all(~failed)),
        "failed_vars": failed_vars,
    }


# ============================================================================
# bootstrap
# ============================================================================


def _bootstrap(fn: Callable, *arrays, n_bootstrap: int = 1000,
               random_state: int = 42) -> np.ndarray:
    """对每个 array 按行（axis=0）有放回重采样，调用 fn(*resampled)。

    参数:
        fn: 只依赖传入数组的估计函数（闭包内绑定其它参数），返回标量。
        *arrays: 参与重采样的数组（第一维长度一致）。
        n_bootstrap: 重采样次数。
        random_state: 随机种子。

    返回:
        (n_bootstrap,) 估计序列。
    """
    arrays = [_as_float_array(a, name="bootstrap 输入") for a in arrays]
    _check_lengths_equal({f"array{i}": a for i, a in enumerate(arrays)})
    n = len(arrays[0])
    rng = np.random.default_rng(random_state)
    out = np.zeros(n_bootstrap, dtype=float)
    for b in range(n_bootstrap):
        idx = rng.integers(0, n, size=n)
        resampled = [a[idx] for a in arrays]
        out[b] = float(fn(*resampled))
    return out


def _percentile_ci(boot, alpha: float = 0.05) -> Tuple[float, float]:
    """百分位 bootstrap 置信区间 = (quantile(α/2), quantile(1-α/2))。"""
    boot = np.asarray(boot, dtype=float)
    return float(np.quantile(boot, alpha / 2.0)), float(np.quantile(boot, 1.0 - alpha / 2.0))


# ============================================================================
# 交叉拟合（自 dml.py 下沉，aipw/cate 复用）
# ============================================================================


def _predict_value(model, X) -> np.ndarray:
    """统一预测接口：分类器返回 predict_proba[:, 1]，回归器返回 predict。"""
    X = np.asarray(X, dtype=float)
    if hasattr(model, "predict_proba"):
        return model.predict_proba(X)[:, 1]
    return model.predict(X)


def _cross_fit_predict(model, X, y, n_splits: int = 5, random_state: int = 42) -> np.ndarray:
    """K 折 out-of-fold 交叉拟合预测（sklearn KFold + clone）。

    在其余 K-1 折训练、当前折预测，避免 ML 模型过拟合带来的正则化偏差。
    """
    from sklearn.base import clone
    from sklearn.model_selection import KFold

    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    kf = KFold(n_splits=n_splits, shuffle=True, random_state=random_state)
    oof = np.zeros(len(y), dtype=float)
    for train_idx, val_idx in kf.split(X):
        m = clone(model)
        m.fit(X[train_idx], y[train_idx])
        oof[val_idx] = _predict_value(m, X[val_idx])
    return oof


# ============================================================================
# 多重比较
# ============================================================================


def _adjust_pvalues(pvals, method: str = "bonferroni") -> np.ndarray:
    """多重比较校正 p 值。

    参数:
        pvals: 原始 p 值数组。
        method: "bonferroni" | "holm" | "none"。

    返回:
        校正后 p 值数组（与输入同形状）。
    """
    p = np.asarray(pvals, dtype=float)
    m = len(p)
    if method == "none":
        return p.copy()
    if method == "bonferroni":
        return np.minimum(p * m, 1.0)
    if method == "holm":
        order = np.argsort(p)
        p_sorted = p[order]
        ranks = m - np.arange(m)  # m, m-1, ..., 1
        adjusted_sorted = np.minimum(ranks * p_sorted, 1.0)
        adjusted_sorted = np.maximum.accumulate(adjusted_sorted)
        adjusted = np.empty(m, dtype=float)
        adjusted[order] = adjusted_sorted
        return adjusted
    raise ValueError(f"未知多重比较校正方法：{method}（可选 bonferroni/holm/none）")


# ============================================================================
# 向后兼容
# ============================================================================


class _UnpackableDict(dict):
    """dict 子类：__iter__ 按 unpack_order 产出值，支持 tuple 解包。

    用于 ``mr_ivw`` / ``mr_egger`` 保持旧 tuple 解包语义：
        beta, se = mr_ivw(...)
        slope, intercept = mr_egger(...)

    参数:
        unpack_order: 键名列表，__iter__ 依次产出这些键对应的值；
            缺省为 dict 插入顺序。

    语义差异（重要）:
        - ``d["key"]`` / ``d.items()`` / ``len(d)``：仍是普通 dict 语义，
          ``len(d)`` 返回**键的数量**（不是 unpack_order 长度）。
        - ``list(d)`` / 迭代 / tuple 解包：仅按 ``unpack_order`` 产出**值**，
          不会产出键。故 ``beta, se = d`` 可行，但 ``dict(d)`` 或
          ``for k in d`` 得到的是值而非键。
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
    "_check_ps",
    "_clip_ps",
    "_trim_weights",
    "_ess",
    "_safe_divide",
    "_stabilize_iptw",
    "_sandwich_cov",
    "_sandwich_se",
    "_hajek_iptw_se",
    "_z_to_p",
    "_ci_bounds",
    "_weighted_smd",
    "_check_balance",
    "_bootstrap",
    "_percentile_ci",
    "_predict_value",
    "_cross_fit_predict",
    "_adjust_pvalues",
    "_UnpackableDict",
]
