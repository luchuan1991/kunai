"""样本量与把握度：四类常见设计，闭式公式，给定 n 反算 power。

四类：两均数、两率、诊断 AUC（Hanley–McNeil）、Cox 生存（Schoenfeld 事件数）。

写这个模块的两个理由：
1. 标书与伦理申请里「样本量依据」是必填项，而大多数人只会照抄 G*Power 的截图，
   说不清公式里每个字母是什么；
2. 把握度必须能和「实际能收到多少病例」对上 —— 所以要能反过来算：
   手上只有 60 例，这个研究到底能检出多大的效应。

所有公式都按「零假设下的方差」口径写（两率用合并 p̄、AUC 用 A=0.5 处的方差）。
只按备择假设的方差算会把样本量低估 20%–40%，这在标书里是硬伤。
"""

from __future__ import annotations

import math


def _phi(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _z(p: float) -> float:
    """标准正态分位数（二分法，够快也够准）。"""
    if not 0 < p < 1:
        raise ValueError("概率必须在 0 与 1 之间")
    lo, hi = -10.0, 10.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if _phi(mid) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


DESIGNS = {
    "means2": "两均数比较（t 检验）",
    "props2": "两率比较（卡方）",
    "auc": "诊断 AUC（vs 0.5）",
    "cox": "Cox 生存（事件数）",
}


def _n_means2(delta, sd, za, zb, ratio):
    if sd <= 0:
        raise ValueError("标准差必须为正")
    if abs(delta) < 1e-12:
        raise ValueError("组间差值不能为 0")
    return (1.0 + 1.0 / ratio) * (za + zb) ** 2 * sd ** 2 / delta ** 2


def _power_means2(n1, delta, sd, za, ratio):
    return _phi(abs(delta) * math.sqrt(n1) / (sd * math.sqrt(1.0 + 1.0 / ratio)) - za)


def _n_props2(p1, p2, za, zb, ratio):
    for p in (p1, p2):
        if not 0 < p < 1:
            raise ValueError("率必须在 0 与 1 之间（不含端点）")
    if abs(p1 - p2) < 1e-9:
        raise ValueError("两组的率不能相同")
    pbar = (p1 + ratio * p2) / (1.0 + ratio)
    num = za * math.sqrt((1 + 1 / ratio) * pbar * (1 - pbar)) \
        + zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2) / ratio)
    return num ** 2 / (p1 - p2) ** 2


def _power_props2(n1, p1, p2, za, ratio):
    pbar = (p1 + ratio * p2) / (1.0 + ratio)
    se0 = math.sqrt((1 + 1 / ratio) * pbar * (1 - pbar))
    se1 = math.sqrt(p1 * (1 - p1) + p2 * (1 - p2) / ratio)
    return _phi((abs(p1 - p2) * math.sqrt(n1) - za * se0) / se1)


def _auc_coef(A: float, ratio: float) -> tuple[float, float]:
    """Hanley–McNeil 的渐近方差系数：v0 取 A=0.5（零假设），v1 取备择 A。"""
    def v(a):
        q1 = a / (2 - a)
        q2 = 2 * a * a / (1 + a)
        return ((q1 - a * a) + ratio * (q2 - a * a)) / ratio
    return v(0.5), v(A)


def _n_auc(A, za, zb, ratio):
    if not 0.5 < A < 1:
        raise ValueError("AUC 必须落在 0.5 与 1 之间（诊断价值越大越接近 1）")
    v0, v1 = _auc_coef(A, ratio)
    return (za * math.sqrt(v0) + zb * math.sqrt(v1)) ** 2 / (A - 0.5) ** 2


def _power_auc(n1, A, za, ratio):
    v0, v1 = _auc_coef(A, ratio)
    return _phi(((A - 0.5) * math.sqrt(n1) - za * math.sqrt(v0)) / math.sqrt(v1))


def _n_cox(hr, event_rate, za, zb, ratio):
    if hr <= 0:
        raise ValueError("HR 必须为正")
    if abs(math.log(hr)) < 1e-9:
        raise ValueError("HR 不能等于 1")
    if not 0 < event_rate <= 1:
        raise ValueError("事件率必须在 (0, 1] 之间")
    p1 = 1.0 / (1.0 + ratio)
    p2 = ratio / (1.0 + ratio)
    events = (za + zb) ** 2 / math.log(hr) ** 2 / (p1 * p2)
    return events / event_rate, events


def _power_cox(n_total, hr, event_rate, za, ratio):
    p1 = 1.0 / (1.0 + ratio)
    p2 = ratio / (1.0 + ratio)
    events = n_total * event_rate
    return _phi(math.sqrt(events * p1 * p2) * abs(math.log(hr)) - za)


def run(payload: dict) -> dict:
    design = str(payload.get("design") or "means2")
    if design not in DESIGNS:
        raise ValueError(f"未知设计：{design}")
    mode = str(payload.get("mode") or "n")
    alpha = float(payload.get("alpha") or 0.05)
    sided = int(payload.get("sided") or 2)
    ratio = float(payload.get("ratio") or 1.0)
    loss = float(payload.get("loss") or 0.0)
    if not 0 < alpha < 0.5:
        raise ValueError("α 应在 0 与 0.5 之间")
    if sided not in (1, 2):
        raise ValueError("单双侧只能是 1 或 2")
    if ratio <= 0:
        raise ValueError("分配比必须为正")
    if not 0 <= loss < 0.8:
        raise ValueError("失访率应在 0 与 0.8 之间")

    power_target = float(payload.get("power") or 0.8)
    za = _z(1 - alpha / sided)
    zb = _z(power_target) if mode == "n" else 0.0

    notes = []
    extra = {}
    if design == "means2":
        delta = float(payload.get("delta") or 0.0)
        sd = float(payload.get("sd") or 0.0)
        n_fn = lambda n: _n_means2(delta, sd, za, zb, ratio)        # noqa: E731
        pw_fn = lambda n: _power_means2(n, delta, sd, za, ratio)    # noqa: E731
        uname = "每组例数"
    elif design == "props2":
        p1 = float(payload.get("p1") or 0.0)
        p2 = float(payload.get("p2") or 0.0)
        n_fn = lambda n: _n_props2(p1, p2, za, zb, ratio)           # noqa: E731
        pw_fn = lambda n: _power_props2(n, p1, p2, za, ratio)       # noqa: E731
        uname = "每组例数"
    elif design == "auc":
        A = float(payload.get("auc") or 0.0)
        n_fn = lambda n: _n_auc(A, za, zb, ratio)                   # noqa: E731
        pw_fn = lambda n: _power_auc(n, A, za, ratio)               # noqa: E731
        uname = "病例组例数"
    else:
        hr = float(payload.get("hr") or 0.0)
        ev = float(payload.get("event_rate") or 0.0)
        # _n_cox 返回的是「总例数」，而其余三类返回的是「每组例数」。
        # 这里必须换算，否则 Cox 那栏会把总数当每组数（之前就多算了一倍）。
        n_fn = lambda n: _n_cox(hr, ev, za, zb, ratio)[0] / (1.0 + ratio)      # noqa: E731
        pw_fn = lambda n: _power_cox(n * (1.0 + ratio), hr, ev, za, ratio)     # noqa: E731
        uname = "每组例数"

    if mode == "n":
        n1 = n_fn(0)
        n1 = max(2, int(math.ceil(n1)))
        achieved = pw_fn(n1)
    elif mode == "power":
        n1 = int(payload.get("n1") or 0)
        if n1 < 2:
            raise ValueError("反算把握度需要给出每组例数（≥2）")
        achieved = pw_fn(n1)
    else:
        raise ValueError("mode 只能是 n（求样本量）或 power（求把握度）")

    n2 = max(2, int(math.ceil(n1 * ratio)))
    total = n1 + n2
    need = int(math.ceil(n1 / (1 - loss))) if loss > 0 else n1
    need2 = int(math.ceil(n2 / (1 - loss))) if loss > 0 else n2

    if mode == "power":
        notes.append(f"每组 {n1} 例时可达到约 {achieved * 100:.1f}% 的把握度"
                     f"（α={alpha}，{'双' if sided == 2 else '单'}侧）")
        if achieved < 0.8:
            notes.append("低于 80%：要么加例数，要么把目标效应放大（例如只做亚组或改用连续结局）")
    else:
        notes.append(f"每组 {n1} 例（合计 {total} 例）即可达到 {achieved * 100:.1f}% 把握度")

    if design == "cox":
        ev_need = math.ceil(total * float(payload.get("event_rate") or 0))
        extra["events"] = ev_need
        notes.append(f"按事件率 {float(payload.get('event_rate')):.0%} 估算，随访期内需要约 {ev_need} 个终点事件；"
                     "事件数不够时加例数不如延长随访")
    if loss > 0:
        notes.append(f"按 {loss:.0%} 失访/脱落校正后需招募每组 {need} 例（合计 {need + need2} 例）")
    notes.append("把握度是对「预设效应量」而言的：效应量拍得越大，算出来的 n 越小。"
                 "所以标书里必须写清效应量的来源（既往研究、预试验、临床最小重要差异），"
                 "而不是只贴一个数字")

    # 把握度曲线（给图用）
    base = n1
    grid = [max(2, int(round(base * k))) for k in (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9,
                                                   1.0, 1.25, 1.5, 2.0)]
    curve = [{"n1": g, "power": round(min(0.999, pw_fn(g)), 4)} for g in grid]

    return {
        "design": design,
        "design_cn": DESIGNS[design],
        "mode": mode,
        "alpha": alpha,
        "sided": sided,
        "ratio": ratio,
        "loss": loss,
        "unit_name": uname,
        "n1": n1,
        "n2": n2,
        "total": total,
        "n1_adj": need,
        "n2_adj": need2,
        "total_adj": need + need2,
        "power": round(achieved, 4),
        "events": extra.get("events"),
        "curve": curve,
        "notes": notes,
        "caveat": "闭式公式给的是「近似」样本量：非正态、聚类、重复测量、协变量调整都会改变它。"
                  "写进标书前建议用模拟或 G*Power 交叉核对一次，并把公式与参数一起写出来。",
    }


def demo(design: str) -> dict:
    return {
        "means2": {"design": "means2", "delta": 5.0, "sd": 12.0,
                   "note": "两组均值差 5、共同 SD 12（效应量 d≈0.42，中等偏小）。"},
        "props2": {"design": "props2", "p1": 0.40, "p2": 0.25,
                   "note": "对照组 40%、试验组 25%（绝对差 15 个百分点）。"},
        "auc": {"design": "auc", "auc": 0.75,
                "note": "新诊断指标的目标 AUC 0.75，与 0.5（抛硬币）比较。"},
        "cox": {"design": "cox", "hr": 0.70, "event_rate": 0.35,
                "note": "HR=0.70（风险下降 30%），随访期内事件率约 35%。"},
    }.get(design) or {"design": "means2", "delta": 5.0, "sd": 12.0}
