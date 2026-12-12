"""CFD 数值校核与降阶：网格无关性（GCI）、边界层 y+、POD/DMD 模态分解。

三个模式只做「数值方法本身」，不做求解器 —— 平台不该假装能跑 OpenFOAM / Fluent。
但网格无关性、边界层首层高度、降阶模态这三件事恰恰是「算完之后必须做、审稿人必问」
的部分，而且全是线性代数与经验式，本机能算得干净。

出处：
- 《基于 Fluent 和深度学习算法驱动的流体力学计算与应用》第 2.8 / 4.2 / 4.3 节
  （数值稳定性、边界层技术与 GCI）；
- 《基于 OpenFOAM 与深度学习驱动的流体力学计算与应用》第 2.3 节
  （POD / DMD / 自编码器与降阶模型 ROM）。
"""

from __future__ import annotations

import math

import numpy as np

MAX_SPACE = 4000
MAX_TIME = 2000


# ---------------------------------------------------------------- 通用
def _num_list(v, name: str, need: int | None = None) -> list[float]:
    try:
        out = [float(x) for x in (v or [])]
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} 必须是数字列表") from exc
    if need is not None and len(out) < need:
        raise ValueError(f"{name} 至少需要 {need} 个值，现在 {len(out)} 个")
    return out


def _fmt(v: float, nd: int = 4) -> str:
    v = float(v)
    if v != 0 and (abs(v) < 1e-4 or abs(v) >= 1e6):
        return f"{v:.3e}"
    return f"{v:.{nd}g}"


# ---------------------------------------------------------------- 网格无关性
def _celik_order(e21: float, e32: float, r21: float, r32: float):
    """Celik 等（2008）的表观精度阶 p：不动点迭代解

        p = |ln|e32/e21| + q(p)| / ln(r21),  q(p) = ln((r21^p - s)/(r32^p - s))

    s = sign(e32/e21)：单调收敛 +1，振荡收敛 -1。
    返回 (p, 状态, 说明)。
    """
    if abs(e21) < 1e-14:
        return None, "flat", "相邻两套网格的监测量几乎相同，无法反推表观阶数（可能已经收敛，也可能监测量选得不敏感）"
    if abs(e32) < 1e-14:
        return None, "flat", "较粗两套网格的监测量几乎相同，无法反推表观阶数"
    s = 1.0 if (e32 / e21) > 0 else -1.0
    p = 2.0
    for _ in range(300):
        d1, d2 = r21 ** p - s, r32 ** p - s
        if d1 <= 0 or d2 <= 0:
            return None, "oscillatory", "振荡收敛（加密后监测量来回摆），表观阶数无定义"
        q = math.log(d2 / d1)
        rhs = abs(math.log(abs(e32 / e21)) + q)
        p_new = rhs / math.log(r21)
        if not math.isfinite(p_new) or p_new <= 0:
            return None, "oscillatory", "迭代得到的表观阶数非正，判定为振荡收敛"
        if abs(p_new - p) < 1e-8:
            p = p_new
            break
        p = p_new
    else:
        return None, "oscillatory", "表观阶数迭代不收敛"
    return p, ("monotone" if s > 0 else "oscillatory"), ""


def gci(payload: dict) -> dict:
    """网格无关性指数（Roache / Celik 流程）。

    输入 grids：至少 3 套，按「从细到粗」给，每套 {"label", "h" 或 "cells", "value"}；
    若只给 cells，按 h ∝ N^(-1/dim) 折算。
    """
    grids = list(payload.get("grids") or [])
    if len(grids) < 3:
        raise ValueError("网格无关性至少要 3 套网格（细 / 中 / 粗）")
    dim = int(payload.get("dim") or 3)
    if dim not in (1, 2, 3):
        raise ValueError("dim 只能是 1 / 2 / 3")
    fs = float(payload.get("fs") or 1.25)
    thr = float(payload.get("gci_limit") or 0.05)

    rows = []
    for g in grids:
        h = g.get("h")
        if h in (None, "", 0):
            cells = float(g.get("cells") or 0)
            if cells <= 0:
                raise ValueError("每套网格要给 h（代表尺寸）或 cells（单元数）")
            h = cells ** (-1.0 / dim)
        val = float(g.get("value"))
        rows.append({"label": str(g.get("label") or f"网格{len(rows) + 1}"),
                     "h": float(h), "cells": g.get("cells"), "value": val})

    rows.sort(key=lambda x: x["h"])          # 细 → 粗
    vals = [r["value"] for r in rows]
    hs = [r["h"] for r in rows]
    if len(set(vals)) == 1:
        raise ValueError("三套网格的监测量完全一样，请确认是不是复制了同一份结果")

    diffs = [vals[i + 1] - vals[i] for i in range(len(vals) - 1)]
    r_next = [hs[i + 1] / hs[i] for i in range(len(hs) - 1)]
    if min(diffs) == 0:
        raise ValueError("有两套网格的监测量相同，无法估计离散误差")

    p, state, why = _celik_order(diffs[0], diffs[1], r_next[0], r_next[1])
    p_used = p
    notes = []
    if p is None:
        p_used = float(payload.get("p_fixed") or 2.0)
        notes.append(f"{why}；本次按 p={p_used:g}（二阶格式）估算 GCI，结论只能当参考")
    else:
        notes.append(f"表观精度阶 p={p:.2f}（不预设阶数，由三套网格反推）")
        if p < 0.5:
            notes.append("表观阶数偏低：常见于一阶迎风为主、网格质量差、或监测量本身噪声大")
        if p > 4.5:
            notes.append("表观阶数偏高：常见于加密时同时改了别的设置（时间步、湍流模型），不是纯网格加密")

    # Richardson 外推
    phi_ext = (r_next[0] ** p_used * vals[0] - vals[1]) / (r_next[0] ** p_used - 1.0)
    pairs = []
    for i in range(len(vals) - 1):
        e = abs((vals[i + 1] - vals[i]) / vals[i])
        pairs.append({
            "fine": rows[i]["label"], "coarse": rows[i + 1]["label"],
            "r": round(r_next[i], 4),
            "rel_diff": float(f"{e:.4g}"),
            "gci": float(f"{fs * e / (r_next[i] ** p_used - 1.0):.4g}"),
        })
    gci_fine = pairs[0]["gci"]
    asym = None
    if len(pairs) >= 2 and pairs[0]["gci"] > 0:
        asym = float(f"{pairs[1]['gci'] / (r_next[0] ** p_used * pairs[0]['gci']):.4g}")
        if not 0.85 <= asym <= 1.15:
            notes.append(f"渐近比 {asym:.2f} 偏离 1：还没进入渐近区，最细网格的 GCI 不可信，"
                         "应继续加密或改用三套等比网格重算")
    if max(r_next) / min(r_next) > 1.3:
        notes.append(f"加密比不齐（{'、'.join(f'{r:.2f}' for r in r_next)}）："
                     "建议统一用 r=1.3–2.0 的等比加密，否则表观阶数的估计会失真")

    ok = gci_fine < thr and (asym is None or 0.85 <= asym <= 1.15) and state == "monotone"
    if ok:
        verdict = f"通过：最细网格的 GCI={gci_fine * 100:.2f}% < {thr * 100:.0f}%，且进入渐近区"
    elif state != "monotone":
        verdict = "未通过：收敛形态不是单调的，先解决振荡再加网格"
    elif gci_fine >= thr:
        verdict = f"未通过：GCI={gci_fine * 100:.2f}% 超过 {thr * 100:.0f}%，需要继续加密"
    else:
        verdict = "存疑：GCI 达标但没进渐近区，最细网格的误差估计本身不可信"

    return {
        "grids": [{"label": r["label"], "h": float(f"{r['h']:.4g}"),
                   "cells": r["cells"], "value": r["value"]} for r in rows],
        "order": None if p is None else round(p, 3),
        "order_used": round(p_used, 3),
        "state": state,
        "extrapolated": float(f"{phi_ext:.6g}"),
        "pairs": pairs,
        "gci_fine_pct": round(gci_fine * 100, 3),
        "asymptotic_ratio": asym,
        "fs": fs,
        "passed": bool(ok),
        "verdict": verdict,
        "notes": notes,
        "caveat": "GCI 只量化「网格离散」这一项误差。时间步、湍流模型、边界条件、"
                  "迭代残差都不在里面，别把「GCI 达标」当成「结果一定对」。",
    }


# ---------------------------------------------------------------- 边界层 y+
def yplus(payload: dict) -> dict:
    """从 Re 与目标 y+ 反推首层高度，并给出边界层厚度与棱柱层总高。

    摩阻系数：平板用 Schlichting 相关式（湍流 Cf=0.058·Re^-0.2，层流 0.664/√Re），
    圆管用 Blasius（Cf=0.079·Re^-0.25）。壁面摩擦速度 u_τ=U√(Cf/2)。
    """
    rho = float(payload.get("rho") or 998.2)
    mu = float(payload.get("mu") or 1.003e-3)
    U = float(payload.get("u") or 0.0)
    L = float(payload.get("L") or 0.0)
    geom = str(payload.get("geom") or "plate")
    y_target = float(payload.get("yplus") or 1.0)
    growth = float(payload.get("growth") or 1.2)
    layers = int(payload.get("layers") or 15)
    if U <= 0 or L <= 0:
        raise ValueError("来流速度 U 与特征长度 L 都必须大于 0")
    if growth < 1.0:
        raise ValueError("棱柱层增长率必须 ≥ 1（通常 1.1–1.2）")
    if layers < 1:
        raise ValueError("层数至少 1")

    Re = rho * U * L / mu
    if geom == "pipe":
        # 圆管：L 取管径 D，特征尺度用半径 R（内流的「边界层」最终会填满管子，
        # 拿平板 δ 去比较没有意义）。
        scale = L / 2.0
        if Re < 2300:
            # Darcy 摩擦因子 f=64/Re，Fanning 的 Cf=f/4=16/Re。用 64/Re 当 Cf
            # 会把壁面剪应力高估 4 倍、首层高度低估 4 倍 —— 这个换算最容易错。
            cf = 16.0 / Re
            regime = "层流（圆管，Hagen–Poiseuille）"
        else:
            cf = 0.079 * Re ** -0.25
            regime = "湍流（Blasius 圆管）"
        delta = scale
    else:
        if Re < 5e5:
            cf = 0.664 / math.sqrt(Re)
            delta = 5.0 * L / math.sqrt(Re)
            regime = "层流（平板 Blasius）"
        else:
            cf = 0.058 * Re ** -0.2
            delta = 0.37 * L * Re ** -0.2
            regime = "湍流（平板 Schlichting）"
        scale = delta

    tau = 0.5 * cf * rho * U * U
    u_tau = math.sqrt(tau / rho)
    dy = y_target * mu / (rho * u_tau)
    total = dy * (growth ** layers - 1.0) / (growth - 1.0) if growth > 1 else dy * layers

    given = payload.get("first_layer")
    actual = None
    if given not in (None, "", 0):
        given = float(given)
        actual = rho * u_tau * given / mu

    # 壁面处理建议
    if y_target <= 1.05:
        treat, ok = "解析到壁面（低雷诺数模型 / k-ω SST 的 low-Re 形式）", True
    elif y_target < 5:
        treat, ok = "过渡区：既不够解析、也不满足壁面函数，几乎一定不准", False
    elif y_target < 30:
        treat, ok = "缓冲层：这是最不该待的区间", False
    elif y_target <= 300:
        treat, ok = "壁面函数适用区（k-ε + 标准壁面函数）", True
    else:
        treat, ok = "过粗：壁面函数也会失真，剪应力基本是猜的", False

    cover = total / scale if scale > 0 else 0.0
    # 给定首层高度与增长率，堆到 80% 特征尺度最多能放几层
    budget = 0
    acc = 0.0
    h = dy
    while acc + h <= 0.8 * scale and budget < 200:
        acc += h
        h *= growth
        budget += 1
    notes = [
        f"Re={_fmt(Re, 4)}，{regime}，Cf={_fmt(cf, 4)}，u_τ={_fmt(u_tau, 4)} m/s",
        f"{'管半径' if geom == 'pipe' else '边界层厚度 δ'}≈{_fmt(scale * 1000, 3)} mm；"
        f"{layers} 层、增长率 {growth:g} 的棱柱层总高 {_fmt(total * 1000, 3)} mm"
        f"（占该尺度的 {cover * 100:.0f}%）",
    ]
    if cover < 0.5:
        notes.append("棱柱层总高不足特征尺度的一半：y+ 达标了，但边界层根本没被网格覆盖，"
                     "应增加层数而不是继续压首层")
    if layers > budget:
        notes.append(f"按当前首层高度与增长率，堆到特征尺度 80% 只能放 {budget} 层；"
                     f"你给的 {layers} 层会把棱柱层堆到 {cover * 100:.0f}% 的尺度上，"
                     "外层单元会白白吃掉主流区的网格预算")
    if actual is not None:
        notes.append(f"按你给的首层高度 {given * 1000:.4f} mm，实际贴壁 y+≈{actual:.2f}")
    notes.append("这是平板/圆管的经验式估算，只用于布网格前的量级判断。"
                 "算完必须从求解器后处理里读实际 y+ 分布（Fluent 的 Wall Yplus、"
                 "OpenFOAM 的 yPlus 函数对象），并留 15%–20% 余量。")

    return {
        "Re": float(f"{Re:.4g}"),
        "cf": float(f"{cf:.5g}"),
        "u_tau": float(f"{u_tau:.5g}"),
        "tau_w": float(f"{tau:.5g}"),
        "delta_mm": float(f"{delta * 1000:.4g}"),
        "scale_mm": float(f"{scale * 1000:.4g}"),
        "scale_name": "管半径" if geom == "pipe" else "边界层厚度 δ",
        "layer_budget": budget,
        "first_layer_mm": float(f"{dy * 1000:.5g}"),
        "first_layer_um": float(f"{dy * 1e6:.1f}"),
        "total_prism_mm": float(f"{total * 1000:.4g}"),
        "cover_delta_pct": round(cover * 100, 1),
        "regime": regime,
        "target_yplus": y_target,
        "actual_yplus": None if actual is None else float(f"{actual:.3g}"),
        "treatment": treat,
        "target_ok": bool(ok),
        "notes": notes,
        "caveat": "y+ 目标由壁面处理方式决定：解析到壁面要 y+≈1，壁面函数要 30<y+<300；"
                  "5–30 这一段两边都不满足，是最常见的错误来源。",
    }


# ---------------------------------------------------------------- POD / DMD
def _parse_snapshots(text: str, transpose: bool = False):
    """快照矩阵：行=空间测点，列=时刻。首行/首列可带标签。"""
    lines = [ln for ln in str(text or "").replace("\r", "").split("\n") if ln.strip()]
    if len(lines) < 4:
        raise ValueError("快照矩阵至少要有 4 行（含表头）")
    delim = "\t" if "\t" in lines[0] else ","
    head = [x.strip() for x in lines[0].split(delim)]
    body = [[x.strip() for x in ln.split(delim)] for ln in lines[1:]]

    def numeric(row):
        try:
            return [float(x) for x in row]
        except ValueError:
            return None

    first = numeric(body[0])
    if first is None:                       # 第一列是标签
        labels = [r[0] for r in body]
        body = [r[1:] for r in body]
        cols = head[1:]
    else:
        labels = [f"p{i + 1}" for i in range(len(body))]
        cols = head

    X = np.array([[float(x) for x in r] for r in body], dtype=float)
    if X.shape[0] > MAX_SPACE or X.shape[1] > MAX_TIME:
        raise ValueError(f"快照太大（{X.shape[0]}×{X.shape[1]}），"
                         f"上限 {MAX_SPACE} 测点 × {MAX_TIME} 时刻")
    if transpose:
        X = X.T
        labels, cols = cols, labels
    if X.shape[0] < 2 or X.shape[1] < 4:
        raise ValueError(f"快照矩阵方向不对：现在是 {X.shape[0]} 行 × {X.shape[1]} 列，"
                         "需要「行=测点、列=时刻」，或勾选转置")
    if not np.all(np.isfinite(X)):
        raise ValueError("快照里有非数字或缺失值")
    return X, labels, cols


def _downsample(v: np.ndarray, n: int = 60) -> list[float]:
    v = np.asarray(v, dtype=float).ravel()
    if v.size <= n:
        return [round(float(x), 5) for x in v]
    idx = np.linspace(0, v.size - 1, n).round().astype(int)
    return [round(float(v[i]), 5) for i in idx]


def modal(payload: dict) -> dict:
    """POD（SVD 能量谱）与 DMD（Koopman 近似：频率 / 增长率）。

    DMD 用「精确 DMD」的截断形式：X2 ≈ A X1，A 在 X1 的主子空间上取
    A~ = U_r^H X2 V_r Σ_r^-1；特征值 λ 经 ω=ln(λ)/Δt 映射成增长率和频率。
    """
    X, s_labels, t_labels = _parse_snapshots(payload.get("csv") or "",
                                             bool(payload.get("transpose")))
    dt = float(payload.get("dt") or 0)
    if dt <= 0:
        raise ValueError("时间步 Δt 必须大于 0")
    mode_n = int(payload.get("modes") or 0)

    mean = X.mean(axis=1, keepdims=True)
    Xm = X - mean                       # 只去时间平均：保留脉动场，均值另算
    U, S, Vt = np.linalg.svd(Xm, full_matrices=False)
    energy = S ** 2
    total = float(energy.sum()) or 1.0
    ratio = energy / total
    cum = np.cumsum(ratio)
    k99 = int(np.searchsorted(cum, 0.99) + 1)
    k = mode_n if mode_n > 0 else min(6, len(S))
    k = max(1, min(k, len(S)))
    recon = U[:, :k] @ np.diag(S[:k]) @ Vt[:k]
    pod_err = float(np.linalg.norm(Xm - recon) / (np.linalg.norm(Xm) or 1.0))
    kk = max(1, min(k99, len(S)))
    recon99 = U[:, :kk] @ np.diag(S[:kk]) @ Vt[:kk]
    pod_err99 = float(np.linalg.norm(Xm - recon99) / (np.linalg.norm(Xm) or 1.0))

    # ---- DMD
    X1, X2 = Xm[:, :-1], Xm[:, 1:]
    rank = int(payload.get("rank") or 0)
    rank = rank if rank > 0 else min(20, X1.shape[1] - 1, X1.shape[0])
    rank = max(1, min(rank, min(X1.shape) - 1))
    U1, S1, V1 = np.linalg.svd(X1, full_matrices=False)
    r = min(rank, len(S1))
    Ur = U1[:, :r]
    Sr = S1[:r]
    Vr = V1[:r].conj().T
    Sr = np.maximum(Sr, 1e-12)
    Atil = Ur.conj().T @ X2 @ Vr @ np.diag(1.0 / Sr)
    lam, W = np.linalg.eig(Atil)
    Phi = X2 @ Vr @ np.diag(1.0 / Sr) @ W
    omega = np.log(lam.astype(complex)) / dt
    amp = np.linalg.lstsq(Phi, Xm[:, 0], rcond=None)[0] if Phi.size else np.zeros(0)
    order = np.argsort(-np.abs(amp))

    modes = []
    for i in order:
        w = omega[i]
        # 实数据的特征值成共轭对出现，λ 与 λ* 给同一个频率和增长率。
        # 只报 Im(ω)>0 那一支（以及纯实模态），否则表里每条频率都出现两次。
        if w.imag < -1e-9:
            continue
        f = abs(w.imag) / (2 * math.pi)
        modes.append({
            "freq": round(float(f), 4),
            "period": None if f <= 1e-9 else round(float(1.0 / f), 4),
            "growth": round(float(w.real), 4),
            "amp": round(float(abs(amp[i])) * 2.0, 4) if amp.size else 0.0,
            "stable": bool(w.real < -1e-6),
        })
        if len(modes) >= max(6, k):
            break
    dom = next((m for m in modes if m["freq"] > 1e-6), None)

    # 用前 k 个 DMD 模态重构，给一个误差量级
    dmd_err = None
    try:
        keep = order[:k]
        tgrid = np.arange(Xm.shape[1]) * dt
        rec = np.zeros(Xm.shape, dtype=complex)
        for i in keep:
            rec += np.outer(Phi[:, i], amp[i] * np.exp(omega[i] * tgrid))
        rec = rec.real
        dmd_err = float(np.linalg.norm(Xm - rec) / (np.linalg.norm(Xm) or 1.0))
    except (ValueError, np.linalg.LinAlgError):
        dmd_err = None

    notes = [
        f"快照 {X.shape[0]} 个测点 × {X.shape[1]} 个时刻，Δt={dt:g} s（采样率 {1 / dt:.3g} Hz，"
        f"可分辨频率上限 {1 / (2 * dt):.3g} Hz）",
        f"POD：前 {k99} 阶模态即占 99% 能量；截断到 {k} 阶时重构相对误差 {pod_err * 100:.2f}%",
        "DMD 给出的是「单一频率 + 固定增长率」的相干结构，适合周期性涡脱落与稳定性分析；"
        "强非线性、间歇性现象（如转捩）用它会被拍平，改用自编码器或算子学习",
    ]
    if dom and dom["period"]:
        notes.append(f"主导模态：f={dom['freq']:g} Hz（周期 {dom['period']:g} s），"
                     f"增长率 {dom['growth']:+.3g} 1/s（{'衰减' if dom['growth'] < 0 else '增长'}）")
    if dmd_err is not None:
        notes.append(f"用前 {k} 个 DMD 模态重构整段流场，相对误差 {dmd_err * 100:.2f}%")

    return {
        "n_space": int(X.shape[0]),
        "n_time": int(X.shape[1]),
        "dt": dt,
        "mode_labels": [str(x) for x in (s_labels[:8] if s_labels else [])],
        "time_labels": [str(x) for x in (t_labels[:8] if t_labels else [])],
        "pod": {
            "energy_pct": [round(float(x) * 100, 3) for x in ratio[:12]],
            "cum_pct": [round(float(x) * 100, 3) for x in cum[:12]],
            "k99": k99,
            "k_used": k,
            "recon_err_pct": round(pod_err * 100, 3),
            "recon_err99_pct": round(pod_err99 * 100, 3),
            "cutoff_hz": round(1 / (2 * dt), 4),
            "mode1_profile": _downsample(U[:, 0]),
            "coef1": _downsample((S[0] * Vt[0])),
            "coef2": _downsample((S[1] * Vt[1])) if len(S) > 1 else [],
        },
        "dmd": {
            "rank": r,
            "modes": modes,
            "dominant_freq": None if not dom else dom["freq"],
            "recon_err_pct": None if dmd_err is None else round(dmd_err * 100, 3),
        },
        "notes": notes,
        "caveat": "POD 按能量排序，能量大不等于动力学重要；DMD 的频率分辨率受采样率与"
                  "采样时长限制（Δf≈1/T）。两者都是线性分解，做超分辨率的代理模型前"
                  "先确认截断误差已经足够小。",
    }


# ---------------------------------------------------------------- 示例
def demo(mode: str) -> dict:
    if mode == "gci":
        # 圆柱绕流阻力系数，三套等比加密网格（r=√2），真值 1.31
        # 圆柱绕流 Re=100 的阻力系数，三套等比加密（r=√2），真值 1.32。
        # 数值按 φ=1.32+0.008·h² 构造，所以反推出来的表观阶数应当正好是 2 ——
        # 这是给人对表用的：如果工具算出别的数，说明流程有问题。
        grids = [
            {"label": "细 128 万", "cells": 1280000, "value": 1.3282},
            {"label": "中 45.2 万", "cells": 452000, "value": 1.3364},
            {"label": "粗 16 万", "cells": 160000, "value": 1.3528},
        ]
        return {"mode": "gci", "grids": grids, "dim": 3, "fs": 1.25,
                "note": "圆柱绕流 Re=100 的阻力系数，r=√2 等比加密，真值 1.32；反推阶数应为 2.0。"}
    if mode == "yplus":
        return {"mode": "yplus", "rho": 1050, "mu": 3.5e-3, "u": 0.35, "L": 0.006,
                "geom": "pipe", "yplus": 1.0, "growth": 1.2, "layers": 10,
                "note": "颈内动脉：ρ=1050 kg/m³、μ=3.5 mPa·s、U=0.35 m/s、D=6 mm（Re≈630，层流）。"}
    if mode == "modal":
        n_space, n_time, dt = 160, 240, 0.05
        x = np.linspace(0, 1, n_space)
        t = np.arange(n_time) * dt
        kx = 2 * math.pi * 2.0
        f0 = 1.0
        base = 1.0
        wave = 0.8 * np.sin(np.outer(kx * x, np.ones_like(t)) - 2 * math.pi * f0 * t)
        decay = 0.5 * np.exp(-0.5 * t)[None, :] * np.exp(-((x - 0.5) ** 2) / 0.02)[:, None]
        rng = np.random.default_rng(7)
        X = base + wave + decay + rng.normal(0, 0.03, (n_space, n_time))
        head = ["probe"] + [f"t{i}" for i in range(1, n_time + 1)]
        lines = [",".join(head)]
        for i in range(n_space):
            lines.append(f"x={x[i]:.3f}," + ",".join(f"{v:.4f}" for v in X[i]))
        return {"mode": "modal", "csv": "\n".join(lines), "dt": dt, "modes": 4, "rank": 6,
                "note": "圆柱尾流一维测线：行波 f=1.0 Hz + 一个衰减模态（−0.5 1/s）+ 噪声；"
                        "U=5 m/s、D=1 m 时对应 St=0.2。"}
    raise ValueError(f"未知模式：{mode}")


MODES = {"gci": "网格无关性 GCI", "yplus": "边界层 y+ 与首层高度", "modal": "POD / DMD 降阶"}


def run(payload: dict) -> dict:
    mode = str(payload.get("mode") or "gci")
    if mode == "gci":
        out = gci(payload)
    elif mode == "yplus":
        out = yplus(payload)
    elif mode == "modal":
        out = modal(payload)
    else:
        raise ValueError(f"未知模式：{mode}")
    out["mode"] = mode
    return out
