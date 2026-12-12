"""G13 前瞻性验证设计辅助：算得出样本量与监测边界，但**不执行**试验。

对应通用问题 Q13
----------------
已有回顾性模型（AUC 已知）→ 设计样本量充分、偏倚可控的前瞻验证，使结论能支撑
「模型上线后改善临床结局」而不只是「模型准确」。

边界（必须写进方法学段）
----------------------
本模块只做四件可计算的事：样本量、序贯监测边界、报告清单、偏倚核对表。
**不做**受试者管理、随机化实施、伦理流程 —— 这些是研究执行，不是代码问题。
用回顾性数据声称「疗效改善」是方法学错误，审稿人一问就穿。

命令
----
    kunai-std stats rct-plan --auc 0.80 --prevalence 0.2 --looks 3
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.gaputil import progress
from ..core.result import Result


@dataclass
class RCTConfig:
    auc: float = 0.80
    prevalence: float = 0.20
    alpha: float = 0.05
    power: float = 0.80
    looks: int = 3
    delta_event: float = 0.03    # 两组事件率的绝对差（3 个百分点）
    half_width: float = 0.05     # AUC 的 95%CI 半宽目标
    dropout: float = 0.10
    device: str = "auto"         # 保留字段：纯统计计算，不占加速器；仅为表单统一


def _se_auc(auc: float, n1: float, n0: float) -> float:
    """Hanley-McNeil 的 AUC 标准误。"""
    q1 = auc / (2 - auc)
    q2 = 2 * auc**2 / (1 + auc)
    var = (auc * (1 - auc) + (n1 - 1) * (q1 - auc**2) + (n0 - 1) * (q2 - auc**2)) / (n1 * n0)
    return float(np.sqrt(max(var, 1e-12)))


def _n_for_precision(auc: float, prevalence: float, alpha: float, half_width: float = 0.05) -> int:
    """求最小 n，使 AUC 的 95%CI 半宽 ≤ half_width（验证性研究的常规精度要求）。

    注意：只要求「CI 下限 >0.5」会算出 30 例这种临床无意义的数字 —— 那不是验证，
    只是证明「比抛硬币强」。验证性研究必须给精度目标，这条审稿人会盯。
    """
    z = st.norm.ppf(1 - alpha / 2)
    lo, hi = 10, 100000
    for _ in range(80):
        mid = (lo + hi) // 2
        n1 = max(int(mid * prevalence), 2)
        n0 = max(mid - n1, 2)
        if z * _se_auc(auc, n1, n0) <= half_width:
            hi = mid
        else:
            lo = mid + 1
    return int(hi)


def _obf_boundaries(looks: int, alpha: float) -> pd.DataFrame:
    """Lan-DeMets α 消耗 + O'Brien-Fleming 近似边界（独立增量假设）。

    两样本序贯设计下，OBF 的经典结论是「前期极严、期末接近名义 α」，
    这里给出每个 look 的累计 α 消耗与名义双侧 α、z 界值。
    """
    ts = np.arange(1, looks + 1) / looks
    spend = 2 * (1 - st.norm.cdf(st.norm.ppf(1 - alpha / 2) / np.sqrt(ts)))
    rows = []
    prev = 0.0
    for t, c in zip(ts, spend):
        inc = max(c - prev, 1e-8)
        z = st.norm.ppf(1 - inc / 2)
        rows.append({"分析次数": len(rows) + 1, "信息比例": round(float(t), 2),
                     "累计α消耗": round(float(c), 4), "本次名义α(双侧)": round(float(inc), 4),
                     "z 界值": round(float(z), 3)})
        prev = c
    return pd.DataFrame(rows)


def rct_plan(cfg: RCTConfig | None = None, run: RunContext | None = None,
             auc: float | None = None, prevalence: float | None = None,
             looks: int | None = None) -> Result:
    cfg = cfg or RCTConfig()
    if auc is not None:
        cfg.auc = auc
    if prevalence is not None:
        cfg.prevalence = prevalence
    if looks is not None:
        cfg.looks = looks
    res = Result.create("G13 前瞻性验证设计", run, auc=cfg.auc)

    progress("计算样本量与序贯边界…")
    n = _n_for_precision(cfg.auc, cfg.prevalence, cfg.alpha, cfg.half_width)
    n_inflated = int(np.ceil(n / (1 - cfg.dropout)))
    events = int(np.ceil(n * cfg.prevalence))
    se = _se_auc(cfg.auc, max(int(n * cfg.prevalence), 2), max(n - int(n * cfg.prevalence), 2))

    # 两组比较（模型辅助 vs 常规）所需的样本量：按 AUC 提升折算成比例差
    p0 = cfg.prevalence
    p1 = min(p0 + cfg.delta_event, 0.95)
    pbar = (p0 + p1) / 2
    z_a = st.norm.ppf(1 - cfg.alpha / 2)
    z_b = st.norm.ppf(cfg.power)
    n_per_arm = int(np.ceil(2 * (z_a + z_b) ** 2 * pbar * (1 - pbar) / max((p1 - p0) ** 2, 1e-9)))

    rows = [
        {"方案": "单组准确性验证（AUC 精度）", "样本量": n, "说明":
         f"95%CI 半宽 ≤{cfg.half_width}；SE(AUC)≈{se:.3f}；事件数≈{events}"},
        {"方案": "考虑 {:.0%} 脱落".format(cfg.dropout), "样本量": n_inflated, "说明": "入组数"},
        {"方案": "两组优效（模型辅助 vs 常规）", "样本量": n_per_arm * 2,
         "说明": f"每组 {n_per_arm}，按事件率 {p0:.0%}→{p1:.0%} 折算"},
    ]
    res.add_table("样本量估算", pd.DataFrame(rows))
    res.add_table("序贯监测边界（O'Brien-Fleming 近似）", _obf_boundaries(cfg.looks, cfg.alpha))

    checklist = pd.DataFrame([
        {"清单项": "研究类型与适用报告规范", "要求": "TRIPOD+AI（预测模型）或 CONSORT-AI（干预试验）",
         "平台支持": "提供清单，需人工填写"},
        {"清单项": "样本量与事件数", "要求": "报告计算依据（α、power、预期效应）",
         "平台支持": "本命令直接产出"},
        {"清单项": "序贯/提前终止", "要求": "若做中期分析必须预设边界与 α 消耗",
         "平台支持": "本命令产出 OBF 边界"},
        {"清单项": "盲法与分配隐藏", "要求": "评估者盲、结局判定盲", "平台支持": "不支持（研究执行）"},
        {"清单项": "注册与伦理", "要求": "试验注册号、伦理批件号", "平台支持": "不支持（研究执行）"},
        {"清单项": "模型版本冻结", "要求": "上线前锁定权重与预处理，记录容器/镜像哈希",
         "平台支持": "部分：serving 可导出 run_id 与数据指纹"},
        {"清单项": "结局定义与判定", "要求": "硬终点优先，软终点需盲法裁定", "平台支持": "不支持（研究执行）"},
        {"清单项": "缺失与失访", "要求": "报告比例并做敏感性分析", "平台支持": "部分：stats 有缺失处理"},
        {"清单项": "报告「模型准确」≠「改善结局」", "要求": "必须报告患者相关结局",
         "平台支持": "提醒项"},
    ])
    res.add_table("报告与偏倚核对清单", checklist)

    res.add_metric("AUC", cfg.auc)
    res.add_metric("患病率", cfg.prevalence)
    res.add_metric("最小样本量", n)
    res.add_metric("含脱落样本量", n_inflated)
    res.add_metric("预期事件数", events)
    res.add_metric("两组方案总样本", n_per_arm * 2)
    res.add_text("本命令只做设计辅助：样本量与监测边界可算，受试者管理、随机化、伦理流程"
                 "必须在平台之外完成。用回顾性数据声称疗效改善是方法学错误。")
    res.save()
    return res
