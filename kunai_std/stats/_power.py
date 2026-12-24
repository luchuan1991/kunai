"""前瞻性样本量规划与指定可分析例数下的把握度。"""

from __future__ import annotations

import math
from fractions import Fraction

from scipy.special import ndtr, ndtri
from scipy.stats import nct, t


DESIGNS = {
    "means2": "两独立样本均数比较（等方差 t 检验）",
    "props2": "两独立样本率比较（合并方差 Z 检验）",
    "auc": "单个诊断 AUC 与 0.5 比较",
    "cox": "Cox 生存分析（Schoenfeld 事件法）",
}

METHODS = {
    "means2": "两组独立、正态且方差相同。自由度为 n₁+n₂−2，非中心参数为 |Δ| / (σ√(1/n₁+1/n₂))，按非中心 t 分布计算拒绝概率。",
    "props2": "独立二项样本，采用正态近似。零假设下使用按样本量加权的合并率，备择下分别计算两组方差，未采用连续性校正。",
    "auc": "假设病例和对照独立，指标连续。按 Hanley–McNeil 方差近似，Q₁=A/(2−A)，Q₂=2A²/(1+A)。分别代入 0.5 和目标 AUC 计算检验阈值与把握度。",
    "cox": "假设比例风险成立、删失独立。Schoenfeld 所需事件数 D=⌈(z临界+z把握度)² / [π(1−π)·ln²(HR)]⌉，π 为分组占比。按随访期总体事件率换算例数。",
}
GROUPS = {
    "means2": ("第 1 组", "第 2 组"),
    "props2": ("对照组", "试验组"),
    "auc": ("病例组", "对照组"),
    "cox": ("对照组", "试验组"),
}


def _number(payload, key, default=None):
    try:
        value = float(payload.get(key, default))
    except (ValueError, TypeError, OverflowError):
        raise ValueError(f"请填写有效数值（{key}）") from None
    if not math.isfinite(value):
        raise ValueError(f"{key} 必须为有限数值")
    return value


def _count(payload, key):
    value = _number(payload, key)
    if not value.is_integer() or not 2 <= value <= 2**53 - 1:
        raise ValueError(f"{key} 须为至少 2 的有效整数")
    return int(value)


def _auc_variance(a, cases, controls):
    # Hanley–McNeil 方差。两项写成因式分解形式以减少接近 1 时的相消。
    q1_diff = a * (1 - a) ** 2 / (2 - a)
    q2_diff = a**2 * (1 - a) / (1 + a)
    return (a * (1 - a) + (cases - 1) * q1_diff + (controls - 1) * q2_diff) / (cases * controls)


def _power_function(design, values, alpha, sided):
    critical = -ndtri(alpha / sided)

    def normal_power(effect, se_null, se_alt):
        cutoff = critical * se_null
        probability = ndtr((effect - cutoff) / se_alt)
        if sided == 2:
            probability += ndtr((-effect - cutoff) / se_alt)
        return float(probability)

    if design == "means2":
        delta, sd = values["delta"], values["sd"]
        if sd <= 0 or delta == 0:
            raise ValueError("均值差须非零，共同标准差须为正")

        def power(n1, n2):
            df = n1 + n2 - 2
            nc = abs(delta) / sd / math.sqrt(1 / n1 + 1 / n2)
            cutoff = t.isf(alpha / sided, df)
            probability = nct.sf(cutoff, df, nc)
            if sided == 2:
                probability += nct.cdf(-cutoff, df, nc)
            return float(probability)

    elif design == "props2":
        p1, p2 = values["p1"], values["p2"]
        if not (0 < p1 < 1 and 0 < p2 < 1) or p1 == p2:
            raise ValueError("两组率须在 0 与 1 之间且互不相同")

        def power(n1, n2):
            pooled = (n1 * p1 + n2 * p2) / (n1 + n2)
            se0 = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
            se1 = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
            return normal_power(abs(p1 - p2), se0, se1)

    elif design == "auc":
        auc = values["auc"]
        if not 0.5 < auc < 1:
            raise ValueError("目标 AUC 须在 0.5 与 1 之间")

        def power(n1, n2):
            se0 = math.sqrt(_auc_variance(0.5, n1, n2))
            se1 = math.sqrt(_auc_variance(auc, n1, n2))
            return normal_power(auc - 0.5, se0, se1)

    else:
        hr, rate = values["hr"], values["event_rate"]
        if hr <= 0 or hr == 1 or not 0 < rate <= 1:
            raise ValueError("HR 须为正且不等于 1，事件率须大于 0 且至多为 1")

        def power(n1, n2):
            information = rate * n1 * n2 / (n1 + n2)
            return normal_power(abs(math.log(hr)) * math.sqrt(information), 1, 1)

    return power


def run(payload: dict) -> dict:
    design = payload.get("design", "means2")
    mode = payload.get("mode", "n")
    if design not in DESIGNS or mode not in ("n", "power"):
        raise ValueError("请选择有效的设计与计算方向")
    alpha = _number(payload, "alpha", 0.05)
    sided = _number(payload, "sided", 2)
    ratio = _number(payload, "ratio", 1)
    loss = _number(payload, "loss", 0)
    target = _number(payload, "power", 0.8)
    if not 0 < alpha < 0.5 or alpha / 2 == 0:
        raise ValueError("α 须在 0 与 0.5 之间")
    if sided not in (1, 2):
        raise ValueError("检验侧数只能为 1 或 2")
    sided = int(sided)
    if ratio <= 0 or not 0 <= loss < 0.8:
        raise ValueError("分配比须为正，失访率须在 [0, 0.8) 内")
    if not alpha < target < 1:
        raise ValueError("目标把握度须大于 α 且小于 1")

    keys = {"means2": ("delta", "sd"), "props2": ("p1", "p2"),
            "auc": ("auc",), "cox": ("hr", "event_rate")}
    values = {key: _number(payload, key) for key in keys[design]}
    power = _power_function(design, values, alpha, sided)
    allocation = Fraction(str(ratio))
    if mode == "power" and payload.get("n2") is not None:
        allocation = Fraction(_count(payload, "n2"), _count(payload, "n1"))
        ratio = float(allocation)

    def second(n):
        return max(2, math.ceil(n * allocation))

    def achieved(n):
        n2 = second(n)
        if n + n2 > 2**53 - 1:
            raise ValueError("所需例数超出可精确表示范围，请核对效应量和分配比")
        result = power(n, n2)
        if not math.isfinite(result):
            raise ValueError("当前参数超出数值计算范围，请核对效应量和显著性水平")
        return min(1.0, max(0.0, result))

    def required_events(n1, n2):
        zsum = -ndtri(alpha / sided) + ndtri(target)
        return math.ceil((zsum / math.log(values["hr"])) ** 2 * ((n1 + n2) / n1) * ((n1 + n2) / n2))

    def meets_target(n):
        if achieved(n) < target:
            return False
        if design == "cox":
            n2 = second(n)
            return (n + n2) * values["event_rate"] >= required_events(n, n2)
        return True

    if mode == "n":
        lower, upper = 1, 2
        while not meets_target(upper):
            lower, upper = upper, upper * 2
        while upper - lower > 1:
            mid = (lower + upper) // 2
            if meets_target(mid):
                upper = mid
            else:
                lower = mid
        n1 = upper
    else:
        n1 = _count(payload, "n1")

    n2 = second(n1)
    total = n1 + n2
    actual_power = achieved(n1)
    retention = 1 - Fraction(str(loss))
    need, need2 = math.ceil(n1 / retention), math.ceil(n2 / retention)
    group1, group2 = GROUPS[design]
    notes = [f"可分析样本为{group1} {n1} 例、{group2} {n2} 例，共 {total} 例。"]
    if loss:
        notes.append(f"按 {loss:.4g} 的失访比例分别向上取整，计划招募{group1} {need} 例、{group2} {need2} 例。")
    if sided == 1:
        if design == "means2":
            direction = "第 2 组均值高于第 1 组" if values["delta"] > 0 else "第 2 组均值低于第 1 组"
        elif design == "props2":
            direction = "试验组率高于对照组" if values["p2"] > values["p1"] else "试验组率低于对照组"
        elif design == "cox":
            direction = "HR > 1" if values["hr"] > 1 else "HR < 1"
        else:
            direction = "AUC > 0.5"
        notes.append(f"单侧备择假设为{direction}，需在研究方案中预先指定。")
    if design == "props2":
        pooled = (n1 * values["p1"] + n2 * values["p2"]) / total
        if min(n1, n2) * min(pooled, 1 - pooled) < 5:
            notes.append("零假设下有期望格数小于 5，正态近似精度有限。")
    events = expected_events = None
    if design == "cox":
        events = required_events(n1, n2)
        expected_events = total * values["event_rate"]
        notes.append("事件率应对应计划随访期。若其估计已计入失访，请将额外失访率设为 0。")

    grid = sorted({max(2, round(n1 * k / 10)) for k in range(2, 21)})
    curve = [{"n1": g, "n2": second(g), "power": achieved(g)} for g in grid]
    return {
        "design": design, "design_cn": DESIGNS[design], "mode": mode,
        "alpha": alpha, "sided": sided, "ratio": ratio, "loss": loss,
        "parameters": values, "target_power": target, "target_met": actual_power >= target,
        "unit_name": group1 + "例数", "groups": [group1, group2],
        "n1": n1, "n2": n2, "total": total,
        "n1_adj": need, "n2_adj": need2, "total_adj": need + need2,
        "power": actual_power, "events": events, "expected_events": expected_events,
        "curve": curve, "notes": notes, "method": METHODS[design],
        "caveat": "按预先设定的效应量和独立样本设计计算。请在方案中记录效应量来源和失访依据。",
    }
