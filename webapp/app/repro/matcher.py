"""复现方案匹配：从 solutions/ 里挑最合适的，并给出**可追溯的理由**。

为什么"选择原因"必须来自证据而不是模型
------------------------------------
报告里写"我选了 sol12，因为它最适合"，用户没法验证。而"选 sol12，因为论文
出现 radiomics×3、multi_center×1、external validation×2，与 sol12 的设计标签
radiomics-multi_center-... 逐项对应"——这是可以核对的。

所以匹配器是**规则评分**，理由由"命中了哪些特征"直接生成；
LLM 可以参与讨论，但不能替代证据。

本模块纯函数、无副作用、可单测。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[3]
SOLUTIONS = REPO / "solutions"
MAPPING = SOLUTIONS / "_mapping.json"

#: 设计标签 → 触发词。key 必须与 solutions 目录名里的分段一致。
DESIGN_TOKENS: dict[str, list[str]] = {
    "radiomics": ["radiomics", "影像组学", "texture feature", "feature extraction", "pyradiomics"],
    "single_center": ["single.center", "single institution", "单中心"],
    "multi_center": ["multi.center", "multicenter", "multiple institutions", "多中心",
                     "external validation", "外部验证"],
    "clinical": ["clinical model", "nomogram", "baseline table", "临床模型", "列线图"],
    "multimodal": ["multimodal", "multi-modal", "多模态", "fusion", "融合"],
    "with_tuning": ["hyperparameter", "grid search", "tuning", "调参", "贝叶斯优化"],
    "intratumor_peritumor": ["peritumoral", "peritumor", "瘤周", "intratumoral", "瘤内"],
    "deep_learning": ["deep learning", "cnn", "resnet", "transformer", "vit", "深度学习"],
    "survival": ["survival", "cox", "kaplan", "hazard ratio", "生存分析"],
    "omics": ["genomic", "transcriptom", "proteom", "omics", "组学"],
    "pathology": ["whole slide", "wsi", "pathology", "histopatholog", "病理"],
    "segmentation": ["segmentation", "u-net", "dice", "分割"],
    "registration": ["registration", "align", "配准"],
    "modality_comparison": ["modality comparison", "对比不同模态", "modality"],
    "brain": ["glioma", "stroke", "brain", "胶质瘤", "脑"],
    "lung": ["lung", "pulmonary", "nsclc", "肺"],
    "liver": ["liver", "hepatocellular", "肝"],
    "kidney": ["kidney", "renal", "nephro", "肾"],
}


def load_solutions() -> list[dict]:
    """读 solutions/_mapping.json（编号事实源）+ 每个目录的 README 首段。"""
    if not MAPPING.exists():
        return []
    try:
        items = json.loads(MAPPING.read_text(encoding="utf-8")).get("items", [])
    except (OSError, ValueError):
        return []
    out = []
    for it in items:
        d = SOLUTIONS / it.get("dir", "")
        if not d.is_dir():
            continue
        readme = d / "README.md"
        summary = ""
        if readme.exists():
            try:
                text = readme.read_text(encoding="utf-8", errors="ignore")
                # 取 Overview 段作为摘要：这是作者自己写的"这套方案干什么"
                m = re.search(r"##\s*Overview\s*\n(.+?)(?:\n##|\Z)", text, re.S)
                summary = (m.group(1) if m else text[:400]).strip()[:400]
            except OSError:
                pass
        design = it.get("design") or it.get("dir", "")
        out.append({"no": it.get("no"), "dir": it.get("dir"),
                    "design": design,
                    "tokens": set(design.replace(".", "-").split("-")),
                    "summary": summary})
    return out


def _corpus(parsed: dict, methods: dict) -> str:
    """拼出用于匹配的文本：题目 + 摘要 + 方法学要点。"""
    parts = [parsed.get("title") or "", parsed.get("abstract") or "",
             (parsed.get("fulltext") or "")[:20000]]
    if methods:
        parts.append(" ".join(str(v) for v in methods.values()))
    return " ".join(parts).lower()


def match(parsed: dict, methods: dict | None = None, top_k: int = 3) -> list[dict]:
    """给每个 solution 打分，返回 top_k。

    评分 = 设计标签命中权重之和，命中项本身作为理由留存。
    权重的取舍：多中心/外部验证这类**结构性特征**权重高（决定流水线形状），
    病种词权重低（病种只影响数据加载，不影响方法）。
    """
    sols = load_solutions()
    if not sols:
        return []
    corpus = _corpus(parsed, methods or {})
    weights = {"multi_center": 3, "with_tuning": 2, "multimodal": 3, "deep_learning": 3,
               "survival": 2, "omics": 2, "pathology": 2, "segmentation": 2,
               "radiomics": 3, "clinical": 2, "intratumor_peritumor": 2,
               "registration": 2, "modality_comparison": 2, "single_center": 1,
               "brain": 0.5, "lung": 0.5, "liver": 0.5, "kidney": 0.5}

    scored = []
    sols_by_dir = {s["dir"]: s for s in sols}
    for s in sols_by_dir.values():
        score = 0.0
        hits: list[str] = []
        for tok in s["tokens"]:
            for kw in DESIGN_TOKENS.get(tok, []):
                n = corpus.count(kw.lower())
                if n:
                    score += weights.get(tok, 1) * min(n, 3)
                    hits.append(f"{tok}←「{kw}」×{n}")
                    break
        # 决胜项：设计标签的"完备度"——覆盖得多说明方案本身更全，
        # 平局时优先给更完整的流水线（用户拿到手能多跑几步）。
        scored.append({**s, "score": round(score, 2), "hits": hits,
                       "covered": len(hits), "tokens": sorted(s["tokens"])})
    # 排序键：分数 → 命中项数 → 编号（小号更经典，见 _mapping.json 的 rule）
    scored.sort(key=lambda x: (-x["score"], -x["covered"], x["no"] or 999))
    # 全零说明没有任何证据支持——此时返回空列表，而不是"分最高的那个"。
    # 返回 sol1 会让用户以为"系统选中了它"，实际上是我们没有任何依据。
    if not scored or scored[0]["score"] <= 0:
        return []
    return scored[:top_k]


def explain(pick: dict, parsed: dict, level: str, tied: list[dict] | None = None) -> str:
    """把命中的特征翻译成一句人话理由。

    刻意写成"因为 A、B，所以选 C"的句式：用户读得懂，也能反驳
    （"不对，这不是多中心"——于是可以手动指定方案）。
    """
    if not pick or pick["score"] <= 0:
        return ("没有方案命中关键特征：这篇论文的方法学描述不足以匹配现有流水线。"
                "已按最通用的路径（描述性统计 + 图表重建）执行，结论仅供参考。")
    if not pick["hits"]:
        return f"按默认顺序选用 sol{pick['no']}，无强匹配特征，可信度低。"
    why = "；".join(pick["hits"][:4])
    caution = {
        "metadata_only": "注意：只拿到元数据，方法学要点来自题目与摘要，匹配可信度较低。",
        "abstract": "注意：只拿到摘要，未读到方法与结果细节，实施细节可能存在偏差。",
        "full_text": "已读到全文，按方法学段落匹配。",
    }.get(level, "")
    # 平局必须说出来。三个方案同分而强行选一个、还不告诉用户，
    # 是最容易让"复现"变成"编造"的地方。
    tie_note = ""
    if tied and len(tied) > 1 and tied[0]["score"] == tied[1]["score"]:
        others = "、".join(f"sol{t['no']}" for t in tied[1:4])
        tie_note = (f" 提示：{others} 得分相同，摘要中的信息不足以区分，"
                    "建议提供全文 PDF 或手动指定方案。")
    return f"选 sol{pick['no']}（{pick['design']}）。理由：{why}。{caution}{tie_note}"


def capability_gap(pick: dict, parsed: dict, methods: dict) -> list[str]:
    """明确指出"这套方案做不到什么"。

    这是"未解决问题/阻塞点"章节的主要来源——不列出来，用户会以为全复现了。
    """
    gaps: list[str] = []
    text = _corpus(parsed, methods)
    if methods.get("mentions_code") is False and methods.get("mentions_data") is False:
        gaps.append("论文未声明公开代码或数据，只能按方法学重建流程，数值无法逐位对齐")
    if not methods.get("n_patients"):
        gaps.append("未提取到样本量，无法核对统计功效与分割方式")
    if "radiomics" in text and not re.search(r"(feature (?:count|number)|\d+\s*features"
                                            r"|特征数|个特征)", text):
        gaps.append("未找到特征数量，无法判断特征筛选（LASSO/相关性）是否与原文一致")
    if re.search(r"(external validation|外部验证)", text) and not methods.get("has_external"):
        gaps.append("原文有外部验证，但平台无对应外部数据，只能做内部交叉验证")
    if pick and pick["score"] < 3:
        gaps.append(f"方案匹配分仅 {pick['score']}，方法学对应关系弱，需人工确认")
    return gaps
