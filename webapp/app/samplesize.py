"""分析工具与临床统计共用样本量和把握度计算。"""

from kunai_std.stats._power import DESIGNS, run

__all__ = ["DESIGNS", "run", "demo"]


def demo(design: str) -> dict:
    return {
        "means2": {"design": "means2", "delta": 5.0, "sd": 12.0,
                   "note": "两组均值差 5、共同 SD 12（效应量 d≈0.42，中等偏小）。"},
        "props2": {"design": "props2", "p1": 0.40, "p2": 0.25,
                   "note": "对照组 40%、试验组 25%（绝对差 15 个百分点）。"},
        "auc": {"design": "auc", "auc": 0.75,
                "note": "新诊断指标的目标 AUC 0.75，与 0.5（抛硬币）比较。"},
        "cox": {"design": "cox", "hr": 0.70, "event_rate": 0.35,
                "note": "预设 HR=0.70，计划随访期内总体事件率为 35%。"},
    }.get(design) or {"design": "means2", "delta": 5.0, "sd": 12.0}
