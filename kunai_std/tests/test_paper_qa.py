"""论文类型问答库：路由、缺口披露、文档与命令一致性。"""
from __future__ import annotations

import argparse

from kunai_std.core.paper_qa import (
    LIMITS,
    PAPER_TYPES,
    match_question,
    matrix,
    summary,
    to_markdown,
)


def test_summary_matches_definitions():
    s = summary()
    assert s["可做"] == sum(1 for p in PAPER_TYPES if p.status == "full")
    assert s["部分可做"] == sum(1 for p in PAPER_TYPES if p.status == "partial")
    assert s["暂不可做"] == len(LIMITS)
    assert s["问句总数"] == sum(len(p.questions) for p in PAPER_TYPES)
    assert s["问句总数"] >= 100


def test_routes_clinical_questions():
    """典型问法必须落到正确的论文类型，这是这一层存在的唯一理由。"""
    cases = {
        "NHANES 多周期合并权重怎么处理": "public_db",
        "每次透析都要预测低血压": "dynamic_pred",
        "想做一个术后并发症的预测模型": "prediction",
        "两个医院数据做竞争风险分析": "survival_adv",
        "舌图能算苔质指标吗": "tcm_objective",
        "三种术式两两比较能做网状 Meta 吗": "nma",
        "随访数据想算某因素的 HR": "cohort",
    }
    for q, want in cases.items():
        hits = match_question(q, top_k=3)
        assert hits, q
        assert hits[0]["编号"] == want, (q, hits[0]["论文类型"])


def test_unsupported_is_visible_not_silent():
    """做不了的要能查到，而不是让用户试半天。"""
    hits = match_question("访谈资料怎么做质性研究", top_k=2)
    assert hits[0]["能否实现"] == "暂不可做"
    assert "质性" in hits[0]["论文类型"]
    assert hits[0]["入口"]  # 必须给出替代路径


def test_every_type_has_reproduce_path():
    for pt in PAPER_TYPES:
        assert pt.reproduce, f"{pt.key} 缺复现路径"
        assert len(pt.reproduce) >= 10


def test_matrix_covers_three_tiers():
    df = matrix()
    tiers = set(df["能否实现"])
    assert {"可做", "部分可做", "暂不可做"} <= tiers
    assert len(df) == len(PAPER_TYPES) + len(LIMITS)


def test_markdown_contains_reproduce_column():
    md = to_markdown()
    assert "复现路径" in md
    assert "暂不可做" in md
    for pt in PAPER_TYPES[:5]:
        assert pt.name in md


def test_cli_commands_point_to_real_subcommands():
    """文档里的命令必须真能跑；写错命令比不写更糟。"""
    import shlex

    from kunai_std.cli import build_parser

    ap = build_parser()
    paths: set[str] = set()

    def walk(p, prefix: str = "") -> None:
        for a in p._actions:
            if isinstance(a, argparse._SubParsersAction):
                for name, sub in a.choices.items():
                    q = f"{prefix} {name}".strip()
                    paths.add(q)
                    walk(sub, q)

    walk(ap)
    for pt in PAPER_TYPES:
        toks = shlex.split(pt.cli.replace("python -m kunai_std", "").strip())
        if not toks:
            continue
        key = " ".join(toks[:2])
        assert key in paths or toks[0] in paths, (pt.key, key)
