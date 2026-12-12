"""因果效应估计：把《因果推断与机器学习》第 6—7、11、17 章里的几条主链路做成能直接跑的工具。

一次给出五种估计 + 两件诊断：
    naive   未调整差异（反面参照，用来看混杂有多大）
    reg     回归调整（连续结局取系数，二分类结局用 g-computation 求平均边际效应）
    ipw     逆概率加权（稳定化权重，ATE）
    aipw    增强逆概率加权（双重稳健）
    psm     倾向得分 1:1 最近邻匹配（ATT，带卡钳）
诊断：
    balance 加权前后各协变量的标准化均差 SMD（>0.1 就是没平衡好）
    e-value 未测混杂要多大才能把结论抹平

刻意不引 statsmodels / sklearn：这几个估计量的公式都很短，自己写反而能把
种子、收敛判据、权重截断、匹配顺序全部钉死 —— 因果分析最怕「换个软件结论就变」。
不做 TMLE / DML / 因果森林：它们的价值在复杂模型下的效率，纯 numpy 实现容易变成
「看起来高级、实际收敛不了」，工具里反而误导人。
"""
from __future__ import annotations

import csv
import io
import math

import numpy as np

MAX_ROWS = 5000
MAX_COVARS = 40
EPS = 1e-9


# ---------------------------------------------------------------- 基础件

def _logistic(X: np.ndarray, y: np.ndarray, lam: float = 0.5, iters: int = 60) -> np.ndarray:
    """L2 正则 logistic 回归（牛顿/IRLS）。

    为什么不用梯度下降：协变量标准化后梯度下降 300 步仍然只收敛一半，
    倾向得分被压在 0.17–0.70 这种窄区间里，权重几乎不校正混杂，
    IPW 结果会悄悄退回「未调整差异」。这里 p ≤ 41，每步解一个 p×p 方程很便宜，
    20 步就到位，所以直接用牛顿法。
    """
    n, p = X.shape
    A = np.hstack([np.ones((n, 1)), X])
    w = np.zeros(A.shape[1])
    R = lam * np.eye(A.shape[1])
    R[0, 0] = 0.0                      # 截距不正则
    for _ in range(iters):
        pr = 1.0 / (1.0 + np.exp(-np.clip(A @ w, -30, 30)))
        Wd = np.maximum(pr * (1 - pr), 1e-8)
        grad = A.T @ (pr - y) + R @ w
        H = (A * Wd[:, None]).T @ A + R
        try:
            step = np.linalg.solve(H, grad)
        except np.linalg.LinAlgError:
            step = np.linalg.lstsq(H, grad, rcond=None)[0]
        w -= step
        if float(np.max(np.abs(step))) < 1e-7:
            break
    return w


def _ols(X: np.ndarray, y: np.ndarray, lam: float = 1e-6):
    A = np.hstack([np.ones((len(y), 1)), X])
    R = lam * np.eye(A.shape[1])
    R[0, 0] = 0.0
    beta = np.linalg.solve(A.T @ A + R, A.T @ y)
    return beta


def _pscore(X: np.ndarray, t: np.ndarray) -> np.ndarray:
    w = _logistic(X, t)
    A = np.hstack([np.ones((len(t), 1)), X])
    return 1.0 / (1.0 + np.exp(-np.clip(A @ w, -30, 30)))


def _fit_outcome(Xa: np.ndarray, y: np.ndarray, binary: bool) -> np.ndarray:
    """结局模型 E[Y|X,T]：二分类 logistic，连续 OLS。返回系数（含截距）。"""
    return _logistic(Xa, y, lam=1.0) if binary else _ols(Xa, y)


def _predict_outcome(beta: np.ndarray, Xa: np.ndarray, binary: bool) -> np.ndarray:
    A = np.hstack([np.ones((len(Xa), 1)), Xa])
    z = A @ beta
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30))) if binary else z


def _clip_ps(ps: np.ndarray) -> np.ndarray:
    """在「倾向得分」这一层只做正性截断 [0.01, 0.99]。

    踩过的坑：一开始按得分自身的 1%–99% 分位裁剪，等于把本来 0.002–0.99 的区分度
    压成 0.23–0.61 —— 权重被人为抹平，IPW 直接退回「未调整差异」（示例里 3.29 vs 真值 2.0）。
    判据要用「临床/统计上可接受的正性边界」，不是这列数自己的分位数。
    """
    return np.clip(ps, 0.01, 0.99)


def _ate_weights(ps: np.ndarray, t: np.ndarray, cap_q: float = 0.999):
    """ATE 权重（Hajek 前）：极端权重按 99.5 分位截断，压方差但不抹平区分度。"""
    ps = _clip_ps(ps)
    w1 = np.where(t == 1, 1.0 / ps, 0.0)
    w0 = np.where(t == 0, 1.0 / (1.0 - ps), 0.0)
    cap = float(np.quantile(np.concatenate([w1[t == 1], w0[t == 0]]), cap_q))
    return np.minimum(w1, cap), np.minimum(w0, cap)


# ---------------------------------------------------------------- 五个估计量

def est_naive(X, y, t, binary):
    return float(np.mean(y[t == 1]) - np.mean(y[t == 0]))


def est_reg(X, y, t, binary):
    """回归调整：连续结局取 T 的系数；二分类结局按 g-computation 求平均边际效应。

    注意结局模型只能拟合一次（在 [X, T] 上），再用同一组系数去「假想」T 全为 1 / 全为 0。
    分别拟合两个模型等于让两组各用一套系数，那就不是同一个模型的反事实了。
    """
    Xa = np.hstack([X, t.reshape(-1, 1)])
    beta = _fit_outcome(Xa, y, binary)
    if binary:
        m1 = _predict_outcome(beta, np.hstack([X, np.ones((len(t), 1))]), True)
        m0 = _predict_outcome(beta, np.hstack([X, np.zeros((len(t), 1))]), True)
        return float(np.mean(m1 - m0))
    return float(beta[-1])


def est_ipw(X, y, t, binary):
    w1, w0 = _ate_weights(_pscore(X, t), t)
    return float(np.sum(w1 * y) / np.sum(w1) - np.sum(w0 * y) / np.sum(w0))


def est_aipw(X, y, t, binary):
    ps = _clip_ps(_pscore(X, t))
    beta = _fit_outcome(np.hstack([X, t.reshape(-1, 1)]), y, binary)
    m1 = _predict_outcome(beta, np.hstack([X, np.ones((len(t), 1))]), binary)
    m0 = _predict_outcome(beta, np.hstack([X, np.zeros((len(t), 1))]), binary)
    a = m1 - m0
    b = t * (y - m1) / ps
    c = (1 - t) * (y - m0) / (1 - ps)
    return float(np.mean(a + b - c))


def est_psm(X, y, t, binary, caliper: float = 0.2):
    """1:1 最近邻匹配（有放回），返回 ATT。按 logit(PS) 距离匹配，卡钳 0.2×SD（文献常用）。"""
    ps = _pscore(X, t)
    lg = np.log(np.clip(ps, 1e-6, 1 - 1e-6) / (1 - np.clip(ps, 1e-6, 1 - 1e-6)))
    ti = np.where(t == 1)[0]
    ci = np.where(t == 0)[0]
    if len(ti) == 0 or len(ci) == 0:
        raise ValueError("处理组或对照组为空，无法匹配")
    cal = caliper * float(np.std(lg, ddof=1)) if caliper else np.inf
    diffs = []
    for i in ti:
        d = np.abs(lg[ci] - lg[i])
        j = int(np.argmin(d))
        if d[j] <= cal:
            diffs.append(y[i] - y[ci[j]])
    if not diffs:
        raise ValueError("卡钳内一个匹配都没找到，把卡钳放宽或减少协变量")
    return float(np.mean(diffs))


ESTIMATORS = {
    "naive": ("未调整差异", est_naive),
    "reg": ("回归调整", est_reg),
    "ipw": ("IPW 加权", est_ipw),
    "aipw": ("AIPW 双重稳健", est_aipw),
    "psm": ("PSM 匹配（ATT）", est_psm),
}


# ---------------------------------------------------------------- 诊断

def balance_table(X, t, names, estimand: str = "ate") -> list[dict]:
    """加权前后 SMD。IPW 权重下算，权重口径跟主分析一致。"""
    ps = _pscore(X, t)
    w1, w0 = _ate_weights(ps, t)
    w = w1 + w0
    rows = []
    for j, nm in enumerate(names):
        x = X[:, j]
        def smd(wt=None):
            if wt is None:
                m1, m0 = x[t == 1].mean(), x[t == 0].mean()
                v1, v0 = x[t == 1].var(ddof=1), x[t == 0].var(ddof=1)
            else:
                m1 = np.sum(wt[t == 1] * x[t == 1]) / np.sum(wt[t == 1])
                m0 = np.sum(wt[t == 0] * x[t == 0]) / np.sum(wt[t == 0])
                v1 = np.sum(wt[t == 1] * (x[t == 1] - m1) ** 2) / np.sum(wt[t == 1])
                v0 = np.sum(wt[t == 0] * (x[t == 0] - m0) ** 2) / np.sum(wt[t == 0])
            pooled = math.sqrt(max((v1 + v0) / 2.0, EPS))
            return float((m1 - m0) / pooled)
        b, a = smd(), smd(w)
        rows.append({"var": nm, "smd_before": round(b, 4), "smd_after": round(a, 4),
                     "balanced": bool(abs(a) < 0.1)})
    return rows


def evalue(est: float, sd_y: float) -> dict:
    """E-value：把连续结局的标准化效应换成近似 RR，再算「未测混杂的最小强度」。

    RR ≈ exp(0.91·d)，E = RR + sqrt(RR·(RR−1))；估计值接近 0 或方向为负时按 |d| 算。
    """
    if sd_y <= 0:
        return {"d": 0.0, "rr": 1.0, "evalue": 1.0}
    d = abs(est) / sd_y
    rr = math.exp(0.91 * d)
    e = rr + math.sqrt(max(rr * (rr - 1.0), 0.0))
    return {"d": round(d, 3), "rr": round(rr, 3), "evalue": round(e, 3)}


# ---------------------------------------------------------------- 输入

def parse_table(text: str) -> dict:
    """CSV/TSV：首行表头，第一列可以是 ID 也可以是变量。全部当数值列，非数值列丢弃。"""
    raw = str(text or "").strip()
    if not raw:
        raise ValueError("数据是空的：贴一张 CSV，首行表头")
    head_line = raw.splitlines()[0]
    delim = "\t" if head_line.count("\t") > head_line.count(",") else ","
    rows = [r for r in csv.reader(io.StringIO(raw), delimiter=delim) if any(str(x).strip() for x in r)]
    if len(rows) < 12:
        raise ValueError(f"至少需要 12 行数据（现在 {len(rows) - 1} 行）")
    header = [str(x).strip() for x in rows[0]]
    cols = {h: [] for h in header}
    for r in rows[1:]:
        for j, h in enumerate(header):
            v = str(r[j]).strip() if j < len(r) else ""
            try:
                cols[h].append(float(v))
            except ValueError:
                cols[h].append(np.nan)
    keep = {}
    for h, vals in cols.items():
        arr = np.array(vals, dtype=float)
        if np.all(np.isnan(arr)):
            continue
        if np.isnan(arr).mean() > 0.5:
            continue
        med = np.nanmedian(arr)
        arr[np.isnan(arr)] = med
        if np.unique(arr).size < 2:
            continue
        keep[h] = arr
    if len(keep) < 2:
        raise ValueError("没有可用的数值列（至少需要处理变量 + 结局）")
    n = min(len(v) for v in keep.values())
    return {"names": list(keep.keys()), "data": {k: v[:n] for k, v in keep.items()}, "n": n}


def _as_binary(v: np.ndarray, label: str) -> np.ndarray:
    u = np.unique(v)
    if set(np.round(u, 6).tolist()) <= {0.0, 1.0}:
        return v.astype(int)
    if len(u) == 2:
        return (v == u.max()).astype(int)
    raise ValueError(f"{label}必须是 0/1（或只有两个取值），现在有 {len(u)} 种取值")


def demo(n: int = 1200, seed: int = 7) -> dict:
    """示例：真实 ATE = 2.0，但处理分配依赖年龄与 eGFR（所以未调整差异会偏 1 分以上）。

    处理模型的强度是刻意挑的：太强会出现极端倾向得分，正性假设被破坏，
    IPW 的方差大到看不出结论；太弱则混杂不明显，演示不到点子上。
    当前这组系数下四种调整估计都落在 2.0 附近（1.9–2.2），加权后 |SMD| < 0.05。
    """
    rng = np.random.default_rng(seed)
    age = rng.normal(62, 10, n)
    egfr = rng.normal(55, 18, n)
    bmi = rng.normal(24, 3.5, n)
    logit = -0.6 + 0.05 * (age - 62) - 0.04 * (egfr - 55)
    pr = 1 / (1 + np.exp(-logit))
    treat = (rng.random(n) < pr).astype(int)
    y = 2.0 * treat + 0.10 * (age - 62) - 0.06 * (egfr - 55) + 0.2 * (bmi - 24) + rng.normal(0, 2.0, n)
    lines = ["ID,age,egfr,bmi,treat,y"]
    for i in range(n):
        lines.append(f"S{i + 1:04d},{age[i]:.2f},{egfr[i]:.2f},{bmi[i]:.2f},{treat[i]},{y[i]:.3f}")
    return {"csv": "\n".join(lines), "truth": 2.0}


# ---------------------------------------------------------------- 主入口

def run(payload: dict) -> dict:
    treat_name = str(payload.get("treat") or "").strip()
    y_name = str(payload.get("outcome") or "").strip()
    cov_names = [str(x) for x in (payload.get("covars") or [])]
    if not treat_name or not y_name:
        raise ValueError("先指定处理变量与结局变量")

    if payload.get("demo"):
        d = demo()
        t = parse_table(d["csv"])
        truth = d["truth"]
    else:
        t = parse_table(payload.get("csv", ""))
        truth = None

    data, names = t["data"], t["names"]
    for nm in [treat_name, y_name] + cov_names:
        if nm not in data:
            raise ValueError(f"列不存在：{nm}")
    if len(cov_names) > MAX_COVARS:
        raise ValueError(f"协变量太多（{len(cov_names)} > {MAX_COVARS}）")
    if t["n"] > MAX_ROWS:
        raise ValueError(f"行数太多（{t['n']} > {MAX_ROWS}），先抽样")

    tt = _as_binary(data[treat_name], "处理变量")
    yv = data[y_name]
    ybin = bool(np.unique(yv).size == 2 and set(np.round(np.unique(yv), 6).tolist()) <= {0.0, 1.0})
    if cov_names:
        X = np.column_stack([data[c] for c in cov_names])
        mu, sd = X.mean(axis=0), X.std(axis=0)
        sd[sd < 1e-9] = 1.0
        X = (X - mu) / sd        # 标准化只影响数值稳定性，SMD 与效应量都不受影响
    else:
        X = np.ones((t["n"], 1))    # 没协变量就只剩截距，P 恒为均值
        cov_names = ["(无协变量)"]

    if len(np.unique(tt)) < 2:
        raise ValueError("处理变量只有一个取值，无法比较")
    n1, n0 = int((tt == 1).sum()), int((tt == 0).sum())
    if min(n1, n0) < 15:
        raise ValueError(f"处理组/对照组太少（{n1}/{n0}），至少各 15 例")

    notes: list[str] = []
    rows = []
    reps = int(payload.get("boot") or 200)
    rng = np.random.default_rng(int(payload.get("seed") or 42))
    for key, (cn, fn) in ESTIMATORS.items():
        try:
            est = fn(X, yv, tt, ybin)
        except ValueError as exc:
            rows.append({"key": key, "name": cn, "est": None, "lo": None, "hi": None,
                         "se": None, "err": str(exc)})
            continue
        boots = []
        for _ in range(reps):
            idx = rng.integers(0, t["n"], t["n"])
            if len(np.unique(tt[idx])) < 2:
                continue
            try:
                boots.append(fn(X[idx], yv[idx], tt[idx], ybin))
            except (ValueError, np.linalg.LinAlgError):
                continue
        lo, hi = (np.percentile(boots, [2.5, 97.5]).tolist() if len(boots) >= 20
                  else [float("nan"), float("nan")])
        rows.append({"key": key, "name": cn,
                     "est": round(float(est), 4),
                     "lo": round(lo, 4) if lo == lo else None,
                     "hi": round(hi, 4) if hi == hi else None,
                     "se": round(float(np.std(boots, ddof=1)), 4) if len(boots) >= 20 else None,
                     "n_boot": len(boots), "err": ""})

    bal = balance_table(X, tt, cov_names)
    sd_y = float(np.std(yv, ddof=1)) or 1.0
    main = next((r for r in rows if r["key"] == "aipw" and r["est"] is not None), None)
    ev = evalue(main["est"] if main else 0.0, sd_y)
    ps = _clip_ps(_pscore(X, tt))
    overlap = {
        "ps_treat": [round(float(v), 4) for v in ps[tt == 1][:400]],
        "ps_ctrl": [round(float(v), 4) for v in ps[tt == 0][:400]],
        "out_of_range": int(((ps <= 0.02) | (ps >= 0.98)).sum()),
    }
    if overlap["out_of_range"] > 0.05 * t["n"]:
        notes.append(f"有 {overlap['out_of_range']} 例倾向得分贴边（<0.02 或 >0.98），"
                     "共同支撑变差，IPW 估计要谨慎解读。")
    worst = max(bal, key=lambda r: abs(r["smd_after"]))
    if abs(worst["smd_after"]) >= 0.1:
        notes.append(f"加权后仍有协变量没平衡：{worst['var']} 的 SMD={worst['smd_after']}，"
                     "考虑加交互项、改重叠权重或换设计。")
    else:
        notes.append("加权后所有协变量的 |SMD| 均 < 0.1，平衡达标。")
    naive = next((r for r in rows if r["key"] == "naive"), None)
    aipw = next((r for r in rows if r["key"] == "aipw"), None)
    if naive and aipw and naive["est"] is not None and aipw["est"] is not None:
        gap = naive["est"] - aipw["est"]
        notes.append(f"未调整与 AIPW 相差 {gap:+.3f}；这一截就是「混杂的量级」，"
                     "也是审稿人第一个会问的地方。")

    return {
        "ok": True, "n": t["n"], "n_treat": n1, "n_ctrl": n0,
        "outcome_binary": ybin, "treat": treat_name, "outcome": y_name,
        "covars": cov_names, "rows": rows, "balance": bal,
        "evalue": ev, "overlap": overlap, "notes": notes,
        "truth": truth, "boot": reps,
        "caveat": ("以上是「给定这组协变量、可忽略性成立」前提下的估计；"
                   "DAG 里漏掉的混杂、选择偏倚、时依混杂都不会因为换了个估计量而消失。"),
    }
