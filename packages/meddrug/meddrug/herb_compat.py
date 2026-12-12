"""中西药配伍互斥（十八反 / 十九畏）。

对应资产库第三十七章（网络药理学中的配伍禁忌）及陈语谦 ACA 讲座（第 100 章）
的"自上而下约束"思想——把配伍禁忌做成硬约束，直接拦截违规处方。

用法：
    from meddrug import check_incompatibility
    conflicts = check_incompatibility(["甘草", "海藻", "人参", "藜芦"])
"""

from __future__ import annotations

from typing import Dict, List, Set, Tuple

# 十八反（乌头/甘草/藜芦三组）
EIGHTEEN_INCOMPATIBILITIES: Dict[str, Set[str]] = {
    "甘草": {"甘遂", "大戟", "海藻", "芫花"},
    "乌头": {"半夏", "瓜蒌", "贝母", "白蔹", "白及"},
    "藜芦": {"人参", "沙参", "丹参", "玄参", "苦参", "细辛", "芍药"},
}

# 十九畏
NINETEEN_FEARS: Dict[str, Set[str]] = {
    "硫黄": {"朴硝"},
    "水银": {"砒霜"},
    "狼毒": {"密陀僧"},
    "巴豆": {"牵牛"},
    "丁香": {"郁金"},
    "川乌": {"犀角"},
    "草乌": {"犀角"},
    "牙硝": {"三棱"},
    "官桂": {"石脂"},
    "人参": {"五灵脂"},
}

# 别名归一（常见别名映射到正名）
_ALIAS = {
    "川乌头": "川乌", "草乌头": "草乌", "附子": "乌头",
    "乌头": "乌头", "半夏": "半夏", "贝母": "贝母",
}


def _norm(name: str) -> str:
    return _ALIAS.get(name, name)


def check_incompatibility(herbs: List[str]) -> List[Tuple[str, str, str]]:
    """检测方剂中的配伍禁忌，返回 [(药A, 药B, 规则类型), ...]。"""
    herbs = [_norm(h) for h in herbs]
    conflicts = []
    for i in range(len(herbs)):
        for j in range(i + 1, len(herbs)):
            a, b = herbs[i], herbs[j]
            if b in EIGHTEEN_INCOMPATIBILITIES.get(a, set()) or \
               a in EIGHTEEN_INCOMPATIBILITIES.get(b, set()):
                conflicts.append((a, b, "十八反"))
            if b in NINETEEN_FEARS.get(a, set()) or \
               a in NINETEEN_FEARS.get(b, set()):
                conflicts.append((a, b, "十九畏"))
    return conflicts


def is_safe(herbs: List[str]) -> bool:
    """方剂是否无配伍禁忌。"""
    return len(check_incompatibility(herbs)) == 0
