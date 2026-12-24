"""样本量计算：写标书/伦理申请时最常被追问的一页。

覆盖四类最常见的医学研究设计
--------------------------
1. **两个率比较**（两组有效率/并发症率）
2. **两个均数比较**（两组评分/指标）
3. **生存分析**（Cox，按事件数算，再按事件率折算样本量）
4. **诊断准确性**（估计灵敏度/特异度的精度）

公式来源：Chow《Sample Size Calculations in Clinical Research》与 Schoenfeld 生存公式，
全部给出可复核的中间量（Z 值、效应量），不做"黑箱出个数字"。
"""
from __future__ import annotations

import inspect
import json
import math
from decimal import Decimal
from fractions import Fraction

from ..core.config import RunContext
from ..core.result import Result
from ._power import run as plan_power


def _z(alpha: float, power: float, two_sided: bool = True) -> tuple[float, float]:
    from scipy import stats as st

    if not 0 < alpha < 0.5 or not alpha < power < 1:
        raise ValueError("α 需在 (0, 0.5) 内，把握度需大于 α 且小于 1")
    z_a = st.norm.isf(alpha / (2 if two_sided else 1))
    z_b = st.norm.ppf(power)
    return float(z_a), float(z_b)


def two_proportions(
    p1: float, p2: float, alpha: float = 0.05, power: float = 0.8, ratio: float = 1.0
) -> dict:
    """两组率比较（卡方/正态近似）。返回每组所需样本量与合计。"""
    plan = plan_power(dict(design="props2", p1=p1, p2=p2, alpha=alpha, power=power, ratio=ratio))
    result = {
        "设计": "两组率比较", "p1": p1, "p2": p2, "alpha": alpha, "power": power,
        "第一组样本量": plan["n1"], "第二组样本量": plan["n2"],
        "合计": plan["total"], "实际把握度": plan["power"], "公式": plan["method"],
    }
    result["每组样本量"] = plan["n1"]
    result["对照组样本量"] = plan["n2"]
    return result


def two_means(
    delta: float, sd: float, alpha: float = 0.05, power: float = 0.8, ratio: float = 1.0
) -> dict:
    """两组均数比较。``delta`` 为预期差值（绝对值），``sd`` 为共同标准差。"""
    if delta <= 0 or sd <= 0:
        raise ValueError("delta 与 sd 必须为正")
    plan = plan_power(dict(design="means2", delta=delta, sd=sd, alpha=alpha, power=power, ratio=ratio))
    result = {
        "设计": "两组均数比较", "差值": delta, "SD": sd, "效应量(d)": round(delta / sd, 3),
        "alpha": alpha, "power": power, "第一组样本量": plan["n1"], "第二组样本量": plan["n2"],
        "合计": plan["total"], "实际把握度": plan["power"], "公式": plan["method"],
    }
    result["每组样本量"] = plan["n1"]
    return result


def cox_events(
    hr: float, alpha: float = 0.05, power: float = 0.8, allocation: float = 0.5
) -> dict:
    """Cox 回归所需**事件数**（Schoenfeld），并给出等分配的样本量下限。"""
    if not 0 < allocation < 1:
        raise ValueError("分组占比需在 (0,1) 内")
    if not math.isfinite(hr) or hr <= 0 or hr == 1:
        raise ValueError("HR 必须为正且不等于 1")
    z_a, z_b = _z(alpha, power)
    log_hr = abs(math.log(hr))
    events = math.ceil(((z_a + z_b) ** 2) / (allocation * (1 - allocation) * log_hr**2))
    return {
        "设计": "生存分析（Cox）", "HR": hr, "alpha": alpha, "power": power,
        "所需事件数": events,
        "分组占比": allocation, "等分配下每组事件数": math.ceil(events / 2),
        "公式": "Schoenfeld",
        "提示": "样本量 = 事件数 / 预期事件发生率；例如事件率 30% → N≈"
                f"{math.ceil(events / 0.3)}",
    }


def diagnostic_accuracy(
    sensitivity: float, specificity: float, precision: float = 0.05, alpha: float = 0.05
) -> dict:
    """诊断试验：估计灵敏度/特异度到指定精度（±precision）所需样本量。"""
    from scipy import stats as st

    if not (0 < sensitivity < 1 and 0 < specificity < 1 and 0 < precision < 1 and 0 < alpha < 1):
        raise ValueError("灵敏度、特异度、精度和 α 均应在 (0,1) 内")
    z = float(st.norm.isf(alpha / 2))
    n_sens = math.ceil(z**2 * sensitivity * (1 - sensitivity) / precision**2)
    n_spec = math.ceil(z**2 * specificity * (1 - specificity) / precision**2)
    return {
        "设计": "诊断准确性", "灵敏度": sensitivity, "特异度": specificity,
        "精度(±)": precision, "病例组样本量": n_sens, "对照组样本量": n_spec,
        "合计(按患病率折算前)": n_sens + n_spec,
        "说明": f"若患病率 {n_sens/(n_sens+n_spec):.0%} 与实际不符，需按实际比例重算",
        "公式": "正态近似精度法",
    }


def one_proportion(p: float, precision: float = 0.05, alpha: float = 0.05,
                   population: float | None = None) -> dict:
    """单组率估计（横断面调查）：把率估计到 ±precision 所需样本量。

    ``population`` 给出时做有限总体校正（调查类研究常用）。
    """
    from scipy import stats as st

    if not (0 < p < 1 and 0 < precision < 1 and 0 < alpha < 1):
        raise ValueError("率、精度和 α 应在 (0,1) 内")
    if population is not None and (population < 1 or not float(population).is_integer()):
        raise ValueError("有限总体大小应为正整数")
    z = float(st.norm.ppf(1 - alpha / 2))
    n = z**2 * p * (1 - p) / precision**2
    if population:
        n = n / (1 + (n - 1) / population)
    return {
        "设计": "单组率估计", "预期率": p, "精度(±)": precision, "alpha": alpha,
        "样本量": math.ceil(n), "公式": "正态近似精度法",
        "提示": "若为整群抽样，需再乘设计效应（通常 1.5–2）",
    }


def one_mean(sd: float, precision: float = 1.0, alpha: float = 0.05) -> dict:
    """单组均数估计：把均值估计到 ±precision 所需样本量。"""
    from scipy import stats as st

    if not (sd > 0 and precision > 0 and 0 < alpha < 1):
        raise ValueError("sd 与 precision 必须为正，α 应在 (0,1) 内")
    z = float(st.norm.ppf(1 - alpha / 2))
    return {
        "设计": "单组均数估计", "SD": sd, "精度(±)": precision, "alpha": alpha,
        "样本量": math.ceil((z * sd / precision) ** 2), "公式": "正态近似精度法",
    }


def correlation(r: float, alpha: float = 0.05, power: float = 0.8) -> dict:
    """相关分析：检出相关系数 r 所需样本量（Fisher z 变换）。"""
    if not 0 < abs(r) < 1:
        raise ValueError("r 必须在 (-1,1) 且不为 0")
    z_a, z_b = _z(alpha, power)
    n = math.ceil(((z_a + z_b) / math.atanh(abs(r))) ** 2 + 3)
    return {
        "设计": "相关分析", "预期r": r, "alpha": alpha, "power": power,
        "样本量": n, "公式": "Fisher z 变换",
    }


def case_control(p0: float, odds_ratio: float, ratio: float = 1.0,
                 alpha: float = 0.05, power: float = 0.8) -> dict:
    """病例对照：已知对照暴露率 p0 与预期 OR，估计病例与对照各需多少。"""
    if not 0 < p0 < 1 or odds_ratio <= 0:
        raise ValueError("p0 需在 (0,1)，OR 需为正")
    p1 = odds_ratio * p0 / (1 - p0 + odds_ratio * p0)
    out = two_proportions(p1, p0, alpha=alpha, power=power, ratio=ratio)
    return {
        "设计": "病例对照", "对照暴露率": p0, "病例暴露率": round(p1, 4),
        "OR": odds_ratio, "alpha": alpha, "power": power,
        "病例组样本量": out["第一组样本量"], "对照组样本量": out["第二组样本量"],
        "合计": out["合计"], "公式": "两率比较（OR 折算暴露率）",
    }


def noninferiority(p1: float, p2: float, margin: float = 0.05, alpha: float = 0.025,
                   power: float = 0.8, ratio: float = 1.0) -> dict:
    """成功率越高越好，试验组 p1、对照组 p2。H0: p1 − p2 ≤ −margin。"""
    if not (0 < p1 < 1 and 0 < p2 < 1):
        raise ValueError("率必须在 (0,1) 之间")
    if not 0 < margin < 1 or not math.isfinite(ratio) or ratio <= 0:
        raise ValueError("非劣效界值应在 (0,1) 内，分配比应为正")
    z_a, z_b = _z(alpha, power, two_sided=False)
    delta = float(Decimal(str(p1)) - Decimal(str(p2)) + Decimal(str(margin)))
    if delta <= 0:
        raise ValueError("试验组成功率减对照组成功率须大于负的非劣效界值，请核对效应方向与界值")
    n1 = math.ceil((z_a + z_b) ** 2 * (p1 * (1 - p1) + p2 * (1 - p2) / ratio) / delta**2)
    n2 = math.ceil(n1 * Fraction(str(ratio)))
    return {
        "设计": "非劣效（成功率）", "试验组率": p1, "对照组率": p2, "非劣效界值": margin,
        "单侧alpha": alpha, "power": power, "距非劣效边界": delta,
        "试验组样本量": n1, "对照组样本量": n2, "合计": n1 + n2,
        "公式": "单侧 Wald 正态近似，成功率越高越好，备择假设为试验组率 − 对照组率 > −界值。",
    }


def one_proportion_test(
    p0: float, p1: float, alpha: float = 0.05, power: float = 0.8,
    two_sided: bool = True,
) -> dict:
    """单组率检验（``H0: p=p0`` vs ``H1: p=p1``），界面「单样本率估计」。

    与 :func:`one_proportion`（精度法）不同：这里给的是**检验效能**口径，
    需要两个率——零假设率 p0 与预期率 p1。

        n = [z_{1−α/2}√(p0(1−p0)) + z_{1−β}√(p1(1−p1))]² / (p1−p0)²

    单侧时 α 不折半（界面「单侧/双侧」）。
    """
    if not (0 < p0 < 1 and 0 < p1 < 1):
        raise ValueError("两个率都必须在 (0,1) 之间")
    if p0 == p1:
        raise ValueError("p0 与 p1 相同，无法计算（需要预期效应量）")
    za, zb = _z(alpha, power, two_sided)
    n = ((za * math.sqrt(p0 * (1 - p0)) + zb * math.sqrt(p1 * (1 - p1)))
         / (p1 - p0)) ** 2
    return {
        "设计": "单组率检验", "H0 率": p0, "H1 率": p1, "alpha": alpha,
        "power": power, "单双侧": "双侧" if two_sided else "单侧",
        "样本量": math.ceil(n), "公式": "正态近似（单样本率检验）",
        "提示": "若为整群抽样需乘设计效应；预期脱落率另加 10%–20%",
    }


def one_mean_test(
    mu0: float, mu1: float, sd: float, alpha: float = 0.05, power: float = 0.8,
    two_sided: bool = True,
) -> dict:
    """单组均数检验（``H0: μ=μ0`` vs ``H1: μ=μ1``），界面「单样本均数」。

        n = (z_{1−α/2} + z_{1−β})² σ² / (μ1−μ0)²
    """
    if sd <= 0:
        raise ValueError("标准差必须为正")
    d = abs(mu1 - mu0)
    if d == 0:
        raise ValueError("μ0 与 μ1 相同，无法计算")
    za, zb = _z(alpha, power, two_sided)
    n = ((za + zb) ** 2) * sd**2 / d**2
    return {
        "设计": "单组均数检验", "H0 均数": mu0, "H1 均数": mu1, "标准差": sd,
        "alpha": alpha, "power": power, "单双侧": "双侧" if two_sided else "单侧",
        "样本量": math.ceil(n), "公式": "正态近似（单样本均数检验）",
    }


def cox_sample_size(
    hr: float, event_rate: float, alpha: float = 0.05, power: float = 0.8,
    ratio: float = 1.0, two_sided: bool = True, p_event: float | None = None,
) -> dict:
    """Cox 生存分析：先算所需事件数，再按事件率换算总人数（界面「Cox回归样本量」）。

    ``event_rate`` 是随访期内预期的**事件比例**（如 5 年生存率 70% → 事件率 0.30）。
    总人数 = 事件数 / event_rate。界面里的"预期事件率"就是这个量，
    不是年发病率，两者别混。
    """
    plan = plan_power(dict(design="cox", hr=hr, event_rate=event_rate, alpha=alpha,
                           power=power, ratio=ratio, sided=2 if two_sided else 1))
    return {
        "设计": "Cox 生存分析", "HR": hr, "预期事件率": event_rate,
        "alpha": alpha, "power": power, "分配比例": ratio,
        "所需事件数": plan["events"], "预计事件数": plan["expected_events"],
        "总样本量": plan["total"], "各组样本量": [plan["n1"], plan["n2"]],
        "公式": plan["method"], "提示": plan["notes"][-1],
    }


def prediction_model_riley(
    n_candidates: int, r2: float = 0.15, shrinkage: float = 0.9,
    prevalence: float | None = None, alpha: float = 0.05,
) -> dict:
    """预测模型开发所需样本量（Riley 2020），界面「预测模型样本量」。

    ``n = p / ((S−1)·ln(1 − R²_cs/S))``，其中 ``R²_cs`` 是 Cox-Snell R²，
    由 Nagelkerke R² 与结局比例换算。``shrinkage`` 是允许的过拟合程度（常用 0.9）。

    二分类结局还要满足"每个候选参数至少 10 个事件"，两者取大。
    """
    if n_candidates < 1:
        raise ValueError("候选参数个数至少为 1")
    if not 0 < r2 < 1:
        raise ValueError("预期 R² 必须在 (0,1) 之间")
    if not 0 < shrinkage < 1:
        raise ValueError("shrinkage 必须在 (0,1) 之间（常用 0.9）")
    # Nagelkerke → Cox-Snell 的换算需要结局比例；缺省按 0.5 处理（最保守）
    p = float(prevalence) if prevalence is not None else 0.5
    if not 0 < p < 1:
        raise ValueError("结局比例应在 (0,1) 内")
    # Nagelkerke → Cox-Snell：max R²_N = 1 − exp(2·lnL0/n) = 1 − p^(2p)(1−p)^(2(1−p))
    max_r2 = 1 - (p ** (2 * p)) * ((1 - p) ** (2 * (1 - p)))
    r2_cs = r2 * max(1e-6, max_r2)
    if r2_cs >= shrinkage:
        raise ValueError("预期 Cox-Snell R² 应小于目标收缩因子")
    n = n_candidates / ((shrinkage - 1) * math.log1p(-r2_cs / shrinkage))
    n = math.ceil(n)
    events_needed = n_candidates * 10
    out = {
        "设计": "预测模型开发（Riley）", "候选参数": n_candidates,
        "预期 R²(Nagelkerke)": r2, "允许收缩": shrinkage,
        "所需样本量": n, "公式": "Riley 收缩因子准则，另列 EPV 经验法。完整开发设计还需核查模型拟合乐观偏倚与总体风险估计精度",
    }
    if prevalence:
        need = math.ceil(events_needed / prevalence)
        out["EPV≥10 所需样本量"] = need
        out["最终建议样本量"] = max(n, need)
        out["提示"] = ("最终取两条标准的最大值；"
                       "样本量不足时减少候选参数或用惩罚回归（penalized）")
    else:
        out["提示"] = "结局比例暂按 0.5 换算 R²。补充 prevalence 后可计算 EPV 经验值"
    return out


def epv_rule(
    n_candidates: int, epv: float = 10.0, train_ratio: float = 0.7,
    event_rate: float | None = None,
) -> dict:
    """按 EPV（每个变量的事件数）反推样本量，界面「EPV 样本量」。

    ``总样本量 = 候选变量数 × EPV / 训练集比例 / 事件率``。
    若只关心训练集，``train_ratio=1``。
    """
    if n_candidates < 1:
        raise ValueError("候选变量数至少为 1")
    if epv <= 0:
        raise ValueError("EPV 必须为正（常规 10，严格可用 20）")
    if not 0 < train_ratio <= 1:
        raise ValueError("训练集比例必须在 (0,1]")
    events = math.ceil(n_candidates * epv)
    out = {
        "设计": "EPV 反推样本量", "候选变量数": n_candidates, "EPV": epv,
        "训练集比例": train_ratio, "所需事件数": events, "公式": "候选参数数目 × 预设 EPV",
    }
    if event_rate is not None:
        if not 0 < event_rate < 1:
            raise ValueError("事件率需在 (0,1) 内")
        n_train = math.ceil(events / Fraction(str(event_rate)))
        n_total = math.ceil(n_train / Fraction(str(train_ratio)))
        out.update({"训练集所需例数": n_train, "总样本量": n_total, "事件率": event_rate,
                    "按事件率换算的总样本量": n_total,
                    "提示": "按事件率换算训练例数，再按训练集占比向上取整"})
    else:
        out["训练集所需例数"] = out["总样本量"] = None
        out["提示"] = "需提供事件率才能换算例数"
    out["提示"] += "。EPV 为经验标准，模型的稳定性和泛化能力需另行评估。"
    return out


def sample_size(
    kind: str = "proportions",
    run: RunContext | None = None,
    p1: float | None = None,
    p2: float | None = None,
    p: float | None = None,
    delta: float | None = None,
    sd: float | None = None,
    hr: float | None = None,
    power: float | None = None,
    alpha: float | None = None,
    ratio: float | None = None,
    sensitivity: float | None = None,
    specificity: float | None = None,
    precision: float | None = None,
    params: dict | str | None = None,
    margin: float | None = None,
    event_rate: float | None = None,
    **kwargs,
) -> Result:
    """统一入口：``kind`` ∈ {proportions, means, one_proportion, one_mean,
    correlation, case_control, noninferiority, survival, diagnostic}。

    示例::

        sample_size("proportions", p1=0.30, p2=0.15, power=0.8)
        sample_size("means", delta=5, sd=12)
        sample_size("one_proportion", p=0.2, precision=0.03)
        sample_size("correlation", r=0.3)
        sample_size("case_control", p0=0.2, odds_ratio=2.0)
        sample_size("noninferiority", p1=0.85, p2=0.88, margin=0.07)
        sample_size("survival", hr=0.7)
        sample_size("diagnostic", sensitivity=0.9, specificity=0.85)
    """
    table = {
        "proportions": two_proportions,
        "means": two_means,
        "one_proportion": one_proportion,
        "one_mean": one_mean,
        "correlation": correlation,
        "case_control": case_control,
        "noninferiority": noninferiority,
        "survival": cox_events,
        "diagnostic": diagnostic_accuracy,
        "one_proportion_test": one_proportion_test,
        "one_mean_test": one_mean_test,
        "cox_total": cox_sample_size,
        "prediction": prediction_model_riley,
        "epv": epv_rule,
    }
    if kind not in table:
        raise ValueError(f"kind 只能是 {list(table)}")

    # 原来只有 **kwargs：网页端拿不到签名，参数框根本不显示，这个入口等于点不通。
    # 现在把常用参数显式列出来（前端能渲染），其余用 params(JSON) 兜底。
    opts = {k: v for k, v in {
        "p1": p1, "p2": p2, "p": p, "delta": delta, "sd": sd, "hr": hr, "power": power,
        "alpha": alpha, "ratio": ratio, "sensitivity": sensitivity,
        "specificity": specificity, "precision": precision, "event_rate": event_rate, "margin": margin,
    }.items() if v is not None}
    if params:
        extra = params if isinstance(params, dict) else json.loads(params)
        if not isinstance(extra, dict):
            raise ValueError("params 要写成 JSON 对象，如 {\"r\":0.3}")
        opts.update(extra)
    opts.update(kwargs)

    fn = table[kind]
    allow = set(inspect.signature(fn).parameters)
    unknown = [k for k in opts if k not in allow]
    if unknown:
        raise ValueError(f"{kind} 不支持参数 {unknown}；可用：{sorted(allow)}")
    need = [k for k, prm in inspect.signature(fn).parameters.items()
            if prm.default is inspect.Parameter.empty]
    missing = [k for k in need if k not in opts]
    if missing:
        raise ValueError(f"{kind} 还缺参数：{missing}（必填 {need}）")
    out = fn(**opts)
    res = Result.create("样本量计算", run, kind=kind)
    hidden = {"公式", "设计"}
    if kind in ("means", "proportions"):
        hidden.add("对照组样本量")
        if out["第一组样本量"] == out["第二组样本量"]:
            hidden.update(("第一组样本量", "第二组样本量"))
        else:
            hidden.add("每组样本量")
    res.add_metric("主要结果", {k: v for k, v in out.items() if k not in hidden})
    res.add_text(f"{out['设计']}。{out['公式']}。请在方案中注明各参数的文献或预试验依据。".replace("。。", "。"))
    res.save()
    return res
