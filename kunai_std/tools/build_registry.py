"""合并两处方案目录，生成 `solutions/data/registry.json`（可复跑）。

数据来源
--------
* ``solutions/*``：40 条，英文 slug（radiomics/deep/...），Zkey 命名
* ``docs/feature_inventory.json``：41 条，中文名 + 真实步骤标题（来自 notebook）

两者是**同一套研究设计的两份副本**（一份开源名 Zkey，一份商业名 Onekey），
按 sol 编号合并后并集为 sol1–42：sol24 只在本仓，sol41/42 只在原平台。

为什么单独一个脚本
------------------
登记表会随来源变化（新增方案、目录改名）。把"合并规则"固化成代码，
刷新时重跑一条命令即可，不靠手工维护 42 行 JSON。

用法::

    python kunai_std/tools/build_registry.py
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

#: 仓库根：kunai_std/tools/build_registry.py → 上两级
_REPO_ROOT = Path(__file__).resolve().parents[2]
#: 方案目录默认取仓库内 solutions/；需要比对别处的副本时用环境变量指过去
KUNAI_SOLUTIONS = Path(os.getenv("KUNAI_SOLUTIONS_DIR") or (_REPO_ROOT / "solutions"))
INVENTORY = Path(__file__).resolve().parent.parent / "docs" / "feature_inventory.json"
OUT = Path(__file__).resolve().parent.parent / "solutions" / "data" / "registry.json"

RE_SOL = re.compile(r"^\s*sol\s*(\d+)", re.I)

#: 深度类型互斥（先命中先得：3D > 2.5D 多通道 > 2D），避免"3D深度学习"被同时标成 deep2d
DEPTH_RULES = (
    ("3D深度", "deep3d"), ("3d_deep", "deep3d"),
    ("2.5D", "multichannel"), ("2.5d", "multichannel"),
    ("多通道", "multichannel"), ("multichannel", "multichannel"),
    ("深度", "deep2d"), ("deep", "deep2d"),
)

#: 其余模态（可与深度共存）
MODALITY_RULES = (
    ("病理", "pathology"), ("pathology", "pathology"),
    ("生境", "habitat"), ("habitat", "habitat"),
    ("自动勾画", "segmentation"), ("segmentation", "segmentation"),
    ("文本", "text"), ("text", "text"),
    ("结构化", "tabular"), ("structured", "tabular"),
    ("多组学", "multiomics"), ("multiomics", "multiomics"),
    ("传统组学", "radiomics"), ("radiomics", "radiomics"),
)

#: 人工覆盖：源目录名无法自动推断的少数条目
OVERRIDES = {
    "sol24": {"name": "环境暴露-轨迹-时空关联",
              "tags": ["tabular", "longitudinal"]},
}

#: 标签 → 附加特征
FLAG_RULES = (
    ("调参", "tuning"), ("tuning", "tuning"),
    ("交叉验证", "cv"), ("cross_validation", "cv"),
    ("融合", "fusion"), ("fusion", "fusion"),
    ("配准", "registration"), ("registration", "registration"),
    ("Delta", "delta"), ("delta", "delta"),
    ("列线图", "nomogram"), ("nomogram", "nomogram"),
    ("Web", "web_calculator"), ("web", "web_calculator"),
    ("可解释", "interpretability"), ("interpretability", "interpretability"),
    ("OnekeyNet", "proprietary"), ("ZkeyNet", "proprietary"),
    ("Ultra", "proprietary"),
    ("MIL", "mil"),
)

#: 任务判定（先命中先得）
TASK_RULES = (
    ("生存", "survival"), ("survival", "survival"),
    ("多分类", "multiclass"), ("multiclass", "multiclass"),
    ("回归", "regression"), ("regression", "regression"),
    ("无监督", "unsupervised"), ("unsupervised", "unsupervised"),
    ("机制", "mechanism"), ("mechanism", "mechanism"),
    ("环境暴露", "longitudinal"), ("trajectory", "longitudinal"),
)


def _clean_name(text: str) -> str:
    """去掉 sol 前缀与多余空格，保留中文可读性。"""
    name = RE_SOL.sub("", text, count=1).lstrip(".、 ").strip()
    return re.sub(r"\s+", " ", name)


def _tags_of(text: str) -> list[str]:
    tags: list[str] = []
    for key, tag in DEPTH_RULES:
        if key in text:
            tags.append(tag)
            break
    for key, tag in MODALITY_RULES:
        if key in text and tag not in tags:
            tags.append(tag)
    for key, tag in FLAG_RULES:
        if key in text and tag not in tags:
            tags.append(tag)
    return tags


def _task_of(text: str, tags: list[str]) -> str:
    for key, task in TASK_RULES:
        if key in text:
            return task
    if "unsupervised" in tags:
        return "unsupervised"
    return "binary"


def _coverage_of(tags: list[str]) -> tuple[str, str]:
    """返回 (coverage, 缺口原因)。口径偏保守：需要 GPU/权重的都算部分迁移。"""
    if "proprietary" in tags:
        return "blocked", "专有网络结构（无源码/权重）"
    if "pathology" in tags:
        return "blocked", "WSI 全片流程未迁（需 openslide + 大显存）"
    if "mil" in tags:
        return "partial", "MIL 聚合需自备包级标签与特征"
    if "segmentation" in tags:
        return "partial", "自动勾画需 torch 与训练数据"
    if "deep3d" in tags or "deep2d" in tags or "multichannel" in tags:
        return "partial", "深度分支需 torch（本机未装）"
    if "mechanism" in tags:
        return "partial", "机制分析依赖外部组学/公开数据库"
    return "full", ""


def _recipe_of(tags: list[str], task: str) -> str:
    """配方 id：决定 library 生成哪些步骤。"""
    if "proprietary" in tags:
        return "proprietary"
    if "pathology" in tags:
        return "pathology"
    if "segmentation" in tags and "radiomics" not in tags:
        return "segmentation"
    if "habitat" in tags:
        return "habitat"
    if "text" in tags:
        return "text"
    if "tabular" in tags or task == "longitudinal":
        return "tabular_survival" if task == "survival" else "tabular"
    if "multiomics" in tags:
        return "multiomics"
    base = "radiomics" if "radiomics" in tags else (
        "deep" if ("deep2d" in tags or "deep3d" in tags or "multichannel" in tags) else "tabular")
    if task == "survival":
        return f"{base}_survival"
    if task == "multiclass":
        return f"{base}_multiclass"
    if task == "unsupervised":
        return "unsupervised"
    if task == "mechanism":
        return "mechanism"
    return f"{base}_binary"


def _kunai_solutions() -> dict[int, str]:
    """kunai 主仓方案：编号 → 目录名。"""
    out: dict[int, str] = {}
    if not KUNAI_SOLUTIONS.exists():
        return out
    for p in sorted(KUNAI_SOLUTIONS.iterdir()):
        if not p.is_dir():
            continue
        m = RE_SOL.match(p.name)
        if m:
            out[int(m.group(1))] = p.name
    return out


def _platform_solutions() -> dict[int, dict]:
    """原平台方案：编号 → {name, steps, count}。"""
    if not INVENTORY.exists():
        return {}
    data = json.loads(INVENTORY.read_text(encoding="utf-8"))
    out: dict[int, dict] = {}
    for sol in data.get("solutions") or []:
        m = RE_SOL.match(sol["sol"])
        if not m:
            continue
        titles = [s.get("title") or s["file"].replace(".ipynb", "") for s in sol["steps"]]
        out[int(m.group(1))] = {"dir": sol["sol"], "name": _clean_name(sol["sol"]),
                                "steps": titles, "count": sol["step_count"]}
    return out


def main() -> int:
    k = _kunai_solutions()
    o = _platform_solutions()
    ids = sorted(set(k) | set(o))
    records = []
    for sid in ids:
        pl = o.get(sid, {})
        kn = k.get(sid, "")
        text = " ".join(filter(None, [pl.get("name", ""), kn]))
        tags = _tags_of(text)
        task = _task_of(text, tags)
        name = pl.get("name") or _clean_name(kn).replace("_", "-")
        override = OVERRIDES.get(f"sol{sid}", {})
        name = override.get("name", name)
        tags = override.get("tags", tags)
        if "longitudinal" in tags and task == "binary":
            task = "longitudinal"
        coverage, gap = _coverage_of(tags)
        records.append({
            "id": f"sol{sid}",
            "name": name,
            "task": task,
            "tags": tags,
            "recipe": _recipe_of(tags, task),
            "coverage": coverage,
            "gap": gap,
            "steps_total": pl.get("count", 0),
            "step_titles": pl.get("steps", []),
            "sources": {"kunai": kn or None, "platform": pl.get("dir")},
        })

    OUT.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "count": len(records),
        "note": "两处方案目录按 sol 编号合并；coverage 为保守口径（需 GPU/权重算部分迁移）",
        "solutions": records,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    from collections import Counter

    print(f"登记 {len(records)} 条方案 → {OUT}")
    print("  任务：", dict(Counter(r["task"] for r in records)))
    print("  覆盖：", dict(Counter(r["coverage"] for r in records)))
    print("  配方：", dict(Counter(r["recipe"] for r in records)))
    only_k = [r["id"] for r in records if r["sources"]["platform"] is None]
    only_o = [r["id"] for r in records if r["sources"]["kunai"] is None]
    print(f"  仅英文 slug 副本：{only_k}｜仅原平台：{only_o}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
