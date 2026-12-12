"""术语校验：拿中医传承辅助平台的权威词表校平台自建的证候/治法规则表。

## 解决什么问题

``syndrome_rules.SYNDROME_RULES`` 是人工整理的 ~20 条示例级规则，证候名是自由文本
（「肝郁气滞」「脾虚湿盛」）。下游做统计、做回顾性队列、跟 HIS 诊断码对齐时，
必须先知道：**这个名字在权威词表里到底叫不叫这个**，还是应该归到哪个正名。

平台原来没有这层校验，导致同一证候在医案里写成三种叫法（「肝郁气滞」「肝气郁结」
「肝郁」），频次统计就散成了三条。本模块提供三件事：

1. ``check_syndrome(name)``：在权威词表里找正名/近似名，给出匹配类型与置信度；
2. ``check_rule_table()``：把整套 ``SYNDROME_RULES`` 过一遍，输出覆盖报告；
3. ``normalize(name)``：给出建议正名（命中则替换，未命中保留原名并标记）。

## 匹配策略（从严到宽，逐级降级并标注）

| 级别 | 判据 | 置信度 |
|---|---|---|
| ``exact``   | 去「证」字后完全一致 | 1.0 |
| ``contains``| 一方包含另一方，且短的一方 ≥3 字 | 0.8 |
| ``fuzzy``   | 字符集 Jaccard ≥ 0.67，且长度差 ≤2 | 0.5–0.7 |
| ``none``    | 都不满足 | 0 |

**不做语义等价判断**（「肝郁」与「肝气郁结」算不算同一个，需要专家终审）。本模块只
给出候选与置信度，由调用方或界面提示人工确认——这是平台上「医学内容人工终审」的
一贯口径。

## 依赖

权威词表来自 ``app.heritage``（中医传承辅助平台解密库）。该模块不可用时，
本模块所有函数返回 ``available=False`` 而不是抛异常——术语校验是增强项，
不该让主流程因为缺一个可选库就跑不动。
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

#: 去「证」字后匹配（词表里的证候名多带「证」后缀，规则表里的多不带）
_SUFFIXES = ("证", "类")


def _strip(name: str) -> str:
    s = (name or "").strip()
    for suf in _SUFFIXES:
        if s.endswith(suf) and len(s) > len(suf) + 1:
            s = s[: -len(suf)]
    return s


def _jaccard(a: str, b: str) -> float:
    sa, sb = set(a), set(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


@dataclass
class Match:
    """一条匹配结果。"""
    query: str
    canonical: str = ""
    kind: str = "none"          # exact / contains / fuzzy / none
    score: float = 0.0
    candidates: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.kind != "none"


def _load_vocab() -> tuple[list[str], list[str], bool]:
    """取证候与治法词表；基座模块缺失时返回空表 + False。"""
    try:
        from app import heritage  # 延迟导入：medtcm 可独立安装，不强依赖 webapp
    except Exception:  # noqa: BLE001
        return [], [], False
    try:
        return heritage.syndromes(), heritage.therapies(), True
    except Exception:  # noqa: BLE001
        return [], [], False


def available() -> bool:
    """权威词表是否可用。"""
    syn, _, ok = _load_vocab()
    return bool(ok and syn)


def check(name: str, vocab: Iterable[str] | None = None,
          fuzzy_threshold: float = 0.67) -> Match:
    """在词表里查一个名称，返回匹配类型与候选。

    ``vocab`` 不传则用权威证候表。候选最多给 5 个，按分数降序。
    """
    syn, _, _ok = _load_vocab()
    pool = list(vocab) if vocab is not None else syn
    q = (name or "").strip()
    if not q or not pool:
        return Match(query=q)

    qn = _strip(q)
    exact = [c for c in pool if _strip(c) == qn]
    if exact:
        return Match(query=q, canonical=exact[0], kind="exact", score=1.0,
                     candidates=exact[:5])

    cont = [c for c in pool
            if (qn in _strip(c) or _strip(c) in qn)
            and min(len(qn), len(_strip(c))) >= 3]
    if cont:
        # 越接近原长越可信：按长度差排序
        cont.sort(key=lambda c: abs(len(_strip(c)) - len(qn)))
        return Match(query=q, canonical=cont[0], kind="contains", score=0.8,
                     candidates=cont[:5])

    scored = []
    for c in pool:
        cn = _strip(c)
        j = _jaccard(qn, cn)
        if abs(len(cn) - len(qn)) > 3:
            continue
        if j >= fuzzy_threshold:
            scored.append((j, c, "fuzzy"))
        elif j >= 0.5 and len(set(qn) & set(cn)) >= 2:
            # 语序不同的同义写法（「湿热下注」↔「下焦湿热」）Jaccard 必然偏低，
            # 但共有 2 个以上实义字，作为低置信候选给出，不参与自动改名。
            scored.append((j, c, "loose"))
    if scored:
        scored.sort(key=lambda x: -x[0])
        best = scored[0]
        kind = best[2]
        score = round(min(0.7, best[0]) if kind == "fuzzy" else min(0.5, best[0]), 2)
        return Match(query=q, canonical=best[1], kind=kind, score=score,
                     candidates=[c for _, c, _ in scored[:5]])

    return Match(query=q)


def normalize(name: str, min_score: float = 0.8) -> dict:
    """给出建议正名。低于 ``min_score`` 时保留原名并标 ``unchanged``。

    默认阈值 0.8 意味着只采纳 ``exact`` 与 ``contains``，``fuzzy`` 一律不改——
    自动改名比不改名危险得多。
    """
    m = check(name)
    if m.ok and m.score >= min_score:
        return {"input": name, "canonical": m.canonical, "changed": m.canonical != name,
                "kind": m.kind, "score": m.score}
    return {"input": name, "canonical": name, "changed": False,
            "kind": m.kind, "score": m.score, "note": "未达自动改名阈值，保留原名"}


def check_rule_table() -> dict:
    """把 ``SYNDROME_RULES`` 整套过一遍，输出覆盖率报告。

    返回：
    - ``total`` / ``matched`` / ``rate``：命中率；
    - ``rows``：每条规则的匹配明细（未命中的单列，供人工补正）；
    - ``advice``：下一步该做什么。
    """
    try:
        from .syndrome_rules import SYNDROME_RULES
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "error": f"读不到规则表：{exc}"}

    if not available():
        return {"available": False,
                "error": "权威证候词表不可用（app.heritage 缺数据）。",
                "total": len(SYNDROME_RULES)}

    rows = []
    for rule in SYNDROME_RULES:
        name = str(rule.get("syndrome", "")).strip()
        if not name:
            continue
        m = check(name)
        rows.append({
            "rule_name": name,
            "kind": m.kind,
            "score": m.score,
            "canonical": m.canonical,
            "candidates": m.candidates,
        })
    matched = sum(1 for r in rows if r["kind"] != "none")
    unmatched = [r["rule_name"] for r in rows if r["kind"] == "none"]
    return {
        "available": True,
        "total": len(rows),
        "matched": matched,
        "rate": round(matched / len(rows), 4) if rows else 0.0,
        "rows": rows,
        "unmatched": unmatched,
        "advice": (
            "contains/fuzzy 命中的建议人工确认正名后再改规则表；"
            "unmatched 的可能是词表未收录的复合证或自拟证，保留原名但在统计时单独标注。"
        ),
    }


def therapy_check() -> dict:
    """治法词表校验（与 :func:`check_rule_table` 同口径，对象换成 ``formulas[].principle``）。

    规则表里的治则是短句（「疏肝解郁，理气止痛」），按逗号切开逐段匹配。
    """
    try:
        from .syndrome_rules import SYNDROME_RULES
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "error": str(exc)}

    _, ther, ok = _load_vocab()
    if not ok or not ther:
        return {"available": False, "error": "权威治法词表不可用"}

    seen: dict[str, dict] = {}
    for rule in SYNDROME_RULES:
        for f in rule.get("formulas", []):
            for part in str(f.get("principle", "")).replace("，", ",").split(","):
                part = part.strip()
                if not part or part in seen:
                    continue
                m = check(part, vocab=ther)
                seen[part] = {"kind": m.kind, "score": m.score,
                              "canonical": m.canonical, "candidates": m.candidates[:3]}
    matched = sum(1 for v in seen.values() if v["kind"] != "none")
    return {
        "available": True,
        "total": len(seen),
        "matched": matched,
        "rate": round(matched / len(seen), 4) if seen else 0.0,
        "rows": [{"principle": k, **v} for k, v in seen.items()],
    }
