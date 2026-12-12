"""纵向轨迹模型：LCGA / 组基轨迹（GBTM 的可估版本）。

为什么不用 K-means 分轨迹
------------------------
K-means 只按"点的距离"分组，给不出三样投稿必需的东西：

* **每组的轨迹形状**（截距、斜率、曲率）及其标准误；
* **每个人属于各组的概率**（后验概率），据此算分组准确度 AvePP；
* **组数的选择依据**（BIC、熵、最小组成员比例）。

审稿人问"为什么是 3 组不是 4 组"，K-means 答不上来。

方法定位
--------
本模块实现 **LCGA**（latent class growth analysis，组内无随机效应，只有组间差异）。
完整的 GBTM（Nagin）在每组内还有随机截距/斜率，参数更多、对样本量要求更高，
通常用 `traj`/`lcmm`（R）拟合。两者的组数选择指标与解释方式一致；
LCGA 在中等样本（数百人）下更稳，也是临床护理/公卫论文里最常见的做法。

模型
----
第 k 组的轨迹是时间多项式::

    y_it = β_k0 + β_k1·t + β_k2·t² + … + ε,   ε ~ N(0, σ²)

个体 i 属于第 k 组的先验概率 π_k，后验概率::

    r_ik ∝ π_k · N(y_i | X_i β_k, σ²)

用 EM 估计，σ² 可选「各组独立」或「各组共用」；默认共用（参数少、更稳）。

组数怎么定
----------
同时看三个指标，别只看 BIC：

* **BIC**：越小越好，但样本大时会一直鼓励加组；
* **AvePP**：每组成员对其所属组的平均后验概率，>0.7 说明分得清；
* **最小组比例**：<5% 的组通常是噪声，临床上也不可解释。

本模块给 ``bic_table``，并对"BIC 继续下降但 AvePP 掉到 0.6 以下"的情形明确提示。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from ..core.validate import require_columns


def _design(t: np.ndarray, degree: int, center: float | None = None) -> np.ndarray:
    """时间多项式设计矩阵（含截距），t 先中心化以降低共线。

    ``center`` 必须传**训练集**的时间均值：预测新时间点时若各自重新中心化，
    截距与斜率的含义会跟着变，预测值整体错位（本项目踩过）。
    """
    tc = t - (t.mean() if center is None else center)
    cols = [np.ones_like(tc)]
    for d in range(1, degree + 1):
        cols.append(tc ** d)
    return np.column_stack(cols)


def _fit_once(Y: np.ndarray, X: np.ndarray, k: int, seed: int,
              n_init: int = 8, max_iter: int = 200, tol: float = 1e-7,
              common_sigma: bool = True) -> dict:
    """单次 EM（k 组），以**人**为单位计算似然。

    ``Y`` 形状 (n_person, n_times)，``X`` 形状 (n_times, p)：同一人的各次测量
    共用一个设计矩阵。似然按人求和（``ll_i = log Σ_k π_k Π_t N(y_it)``），
    后验概率也是"这个人属于第 k 组"的概率。若按观测点当独立个体，
    同一个人会被拆成多个样本，AvePP 与组占比都会被重复计数。
    """
    n, nt = Y.shape
    p = X.shape[1]
    y_flat = Y.ravel()
    X_rep = np.tile(X, (n, 1))          # (n*nt, p)
    best = None
    rng = np.random.default_rng(seed)

    def em(resp: np.ndarray) -> dict:
        for it in range(max_iter):
            nk = resp.sum(axis=0) + 1e-8
            pi = nk / n
            betas = np.zeros((k, p))
            for j in range(k):
                w = np.repeat(resp[:, j], nt)
                XtW = X_rep.T * w
                try:
                    betas[j] = np.linalg.solve(XtW @ X_rep + 1e-8 * np.eye(p), XtW @ y_flat)
                except np.linalg.LinAlgError:
                    betas[j] = np.linalg.lstsq(X_rep * np.sqrt(w)[:, None],
                                               y_flat * np.sqrt(w), rcond=None)[0]
            eta = X @ betas.T                      # (nt, k)
            resid = Y[:, :, None] - eta[None, :, :]  # (n, nt, k)
            if common_sigma:
                var = float((resp[:, None, :] * resid ** 2).sum() / (n * nt))
                sig = np.full(k, max(var, 1e-8))
            else:
                sig = np.array([
                    max(float((resp[:, j][:, None] * resid[:, :, j] ** 2).sum() / (nk[j] * nt)), 1e-8)
                    for j in range(k)
                ])
            logd = (-0.5 * np.log(2 * np.pi * sig)[None, None, :]
                    - resid ** 2 / (2 * sig)[None, None, :])     # (n, nt, k)
            ll_ik = np.log(np.clip(pi, 1e-12, None))[None, :] + logd.sum(axis=1)  # (n, k)
            mx = ll_ik.max(axis=1, keepdims=True)
            wgt = np.exp(ll_ik - mx)
            new = wgt / wgt.sum(axis=1, keepdims=True)
            ll = float((mx + np.log(wgt.sum(axis=1, keepdims=True))).sum())
            if np.max(np.abs(new - resp)) < tol:
                resp = new
                break
            resp = new
        return {"resp": resp, "iter": it + 1, "loglik": ll, "pi": pi,
                "beta": betas, "sigma": sig}

    for _ in range(n_init):
        # 初始化：按个体均值分位切 k 段各自 OLS 起步，比随机初始化稳
        order = np.argsort(Y.mean(axis=1))
        chunks = np.array_split(order, k)
        resp0 = np.zeros((n, k))
        for j, idx in enumerate(chunks):
            resp0[idx, j] = 1.0
        out = em(resp0)
        out.update({"k": k, "p": p, "nt": nt, "n": n})
        if best is None or out["loglik"] > best["loglik"]:
            best = out
        seed += 1
    return best


def _metrics(fit: dict, n: int) -> dict:
    """BIC / AIC / 熵 / AvePP / 最小组比例（n 为人数）。"""
    k = fit["k"]
    p = fit["p"]
    npar = (k - 1) + k * p + 1
    ll = fit["loglik"]
    bic = -2 * ll + npar * np.log(n)
    aic = -2 * ll + 2 * npar
    resp = fit["resp"]
    ent = (1 - float(np.sum(-resp * np.log(np.clip(resp, 1e-12, None))) / (n * np.log(k)))
           if k > 1 else 1.0)
    avepp = float(np.mean(resp.max(axis=1)))
    share = np.bincount(resp.argmax(axis=1), minlength=k) / n
    return {"k": k, "npar": npar, "loglik": ll, "bic": bic, "aic": aic,
            "entropy": ent, "avepp": avepp,
            "min_share": float(share.min()), "share": share}


def trajectory_lcga(
    df: pd.DataFrame,
    y: str,
    time: str,
    subject: str,
    k_range: tuple[int, int] = (2, 4),
    degree: int = 1,
    common_sigma: bool = True,
    min_share: float = 0.05,
    seed: int = 42,
    digits: int = 3,
    plot: bool = True,
    run: RunContext | None = None,
) -> Result:
    """组基轨迹（LCGA）：自动选组数，输出轨迹参数、分组与轨迹图。

    参数
    ----
    ``y`` / ``time`` / ``subject``
        长表：一行一个测量点（同一人多行），给出结局、时间、个体 ID。
    ``k_range``
        尝试的组数范围，默认 2–4。
    ``degree``
        时间多项式阶数：1=线性，2=二次（最常见），3=三次。
    ``common_sigma``
        各组共用残差方差（默认，参数少更稳）；``False`` 允许各组不同。
    ``min_share``
        最小组成员比例，低于它的组视为噪声，不参与"最优组数"选择。

    输出
    ----
    ``bic_table``：各组数的 BIC/AIC/熵/AvePP/最小占比；
    ``trajectory_params``：最优模型的组参数（截距/斜率/曲率）与组占比；
    ``class_membership``：每个人的后验概率与所属组；
    ``trajectory_plot``：各组拟合轨迹（含观测均值点）。

    最优组数的规则：在 ``min_share`` 满足的模型里取 BIC 最小者；
    若该模型 AvePP<0.6，退回组数更少、AvePP 更高的那个，并给出提示。
    """
    cols = list(dict.fromkeys([y, time, subject]))
    require_columns(df, cols, "轨迹模型")
    data = df[cols].copy()
    for c in (y, time):
        data[c] = pd.to_numeric(data[c], errors="coerce")
    data = data[np.isfinite(data[y]) & np.isfinite(data[time])].dropna()
    if data[subject].nunique() < 20:
        raise ValueError(f"个体仅 {data[subject].nunique()} 例，轨迹模型至少需要 20 人")
    if len(data) < 60:
        raise ValueError(f"观测点仅 {len(data)} 个，轨迹模型至少需要 60 个测量点")

    # 每个人必须有完整的时间序列才能用 LCGA（组内平衡数据）
    wide = data.pivot_table(index=subject, columns=time, values=y, aggfunc="mean")
    n_obs = wide.notna().sum(axis=1)
    keep_ids = n_obs[n_obs >= max(2, int(wide.shape[1] * 0.5))].index
    dropped = int(len(wide) - len(keep_ids))
    wide = wide.loc[keep_ids]
    if len(wide) < 20:
        raise ValueError("可用个体不足 20 例（测量点太少），无法拟合轨迹")

    times = np.asarray(wide.columns, dtype=float)
    Y = wide.to_numpy(dtype=float)
    # 缺失点用该人已有值的线性插值补（LCGA 需要矩形数据）
    for i in range(Y.shape[0]):
        row = Y[i]
        ok = np.isfinite(row)
        if ok.sum() >= 2 and not ok.all():
            row[~ok] = np.interp(times[~ok], times[ok], row[ok])
    ok_rows = np.isfinite(Y).all(axis=1)
    Y = Y[ok_rows]
    if len(Y) < 20:
        raise ValueError("补齐后可用个体不足 20 例，无法拟合轨迹")
    wide = wide.loc[ok_rows]
    X = _design(times, degree)
    tbar = float(times.mean())
    n_person = Y.shape[0]

    rows, fits, mets = [], {}, []
    for k in range(int(k_range[0]), int(k_range[1]) + 1):
        fit = _fit_once(Y, X, k, seed=seed, common_sigma=common_sigma)
        mm = _metrics(fit, n_person)
        fits[k] = fit
        mets.append(mm)
        rows.append({
            "组数 k": k, "参数个数": mm["npar"],
            "对数似然": round(mm["loglik"], digits),
            "AIC": round(mm["aic"], digits), "BIC": round(mm["bic"], digits),
            "熵": round(mm["entropy"], digits), "AvePP": round(mm["avepp"], digits),
            "最小组占比": f"{mm['min_share']:.1%}",
        })
    bic_tbl = pd.DataFrame(rows)

    ok = [m for m in mets if m["min_share"] >= min_share]
    if not ok:
        ok = mets
    best = min(ok, key=lambda m: m["bic"])
    fallback = None
    if best["avepp"] < 0.6:
        better = [m for m in ok if m["AvePP"] >= 0.6]
        if better:
            fallback = best
            best = min(better, key=lambda m: m["bic"])

    fit = fits[best["k"]]
    res = Result.create(
        "组基轨迹模型（LCGA）", run, n_person=int(n_person),
        n_obs=int(Y.size),
        k=int(best["k"]), degree=int(degree), bic=round(best["bic"], 2),
        avepp=round(best["avepp"], 3),
    )
    res.add_table("bic_table", bic_tbl)
    if dropped:
        res.warn(f"{dropped} 人测量点不足（<50% 时间点），未纳入轨迹拟合")

    # 组参数（还原到原始时间尺度）
    names = ["截距"] + [f"时间^{d}" for d in range(1, degree + 1)]
    params = []
    for j in range(best["k"]):
        b = fit["beta"][j]
        # 原始时间尺度上的预测值，直接给三个时点，比让读者换算系数更实用
        preds = {f"t={tt:g}": float((_design(np.array([tt]), degree, tbar) @ b)[0])
                 for tt in (times.min(), float(np.median(times)), times.max())}
        row = {"组": f"组{j + 1}", "占比": f"{best['share'][j]:.1%}",
               "n": int(round(best["share"][j] * n_person))}
        row.update({k2: round(v, digits) for k2, v in preds.items()})
        for nm, coef in zip(names, b):
            row[nm] = round(float(coef), digits)
        params.append(row)
    res.add_table("trajectory_params", pd.DataFrame(params))

    # 个体分组
    resp = fit["resp"]
    grp = resp.argmax(axis=1)
    mem = pd.DataFrame({
        "ID": wide.index.astype(str),
        "所属组": [f"组{g + 1}" for g in grp],
        "最大后验概率": np.round(resp.max(axis=1), 3),
    })
    for j in range(best["k"]):
        mem[f"P(组{j + 1})"] = np.round(resp[:, j], 3)
    res.add_table("class_membership", mem)

    if plot:
        plt = style()
        fig, ax = plt.subplots(figsize=(7.2, 4.6))
        colors = ["#2f54eb", "#fa8c16", "#eb2f96", "#13c2c2", "#722ed1"]
        grid = np.linspace(times.min(), times.max(), 60)
        Xg = _design(grid, degree, tbar)
        for j in range(best["k"]):
            ax.plot(grid, Xg @ fit["beta"][j], color=colors[j % len(colors)], lw=2.2,
                    label=f"组{j + 1}（{best['share'][j]:.0%}）")
        # 观测均值散点（按最优组着色）
        for j in range(best["k"]):
            m = grp == j
            if m.sum() == 0:
                continue
            ax.scatter(np.tile(times, m.sum()), Y[m].ravel(), s=8,
                       color=colors[j % len(colors)], alpha=0.35)
        ax.set_xlabel("时间")
        ax.set_ylabel(y)
        ax.set_xlabel("时间（随访）")
        ax.set_title(f"轨迹分组（k={best['k']}，BIC={best['bic']:.1f}，AvePP={best["avepp"]:.2f}）")
        ax.legend(frameon=False)
        res.add_figure(fig, "trajectory_plot")
        plt.close(fig)

    res.add_text(
        f"在 k={k_range[0]}–{k_range[1]} 中按 BIC 选中 {best['k']} 组"
        f"（BIC={best['bic']:.1f}，熵={best['entropy']:.2f}，AvePP={best["avepp"]:.2f}）。"
    )
    if fallback is not None:
        res.warn(
            f"k={fallback['k']} 的 BIC 更低但 AvePP 仅 {fallback["avepp"]:.2f}（<0.6），"
            f"分组不够清晰，已改用 k={best['k']}；建议增加样本或减少组数再试"
        )
    if best["min_share"] < min_share:
        res.warn(f"最小组仅占 {best['min_share']:.1%}，临床上可能不可解释，建议减少组数")
    res.add_text(
        "LCGA 假设组内个体只在与组均值的残差上不同（无随机斜率）；"
        "若同一组内个体轨迹差异很大，应改用 GBTM（R 的 traj/lcmm）或加随机效应。"
    )
    res.add_text("组数不能只看 BIC：样本量大时 BIC 会持续鼓励加组，必须同时看 AvePP 与最小组成员比例。")
    res.save()
    return res
