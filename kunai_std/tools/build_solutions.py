"""42 条研究设计 → 去重后的英文方案库（Zkey 命名，`solutions/data/solutions.json`）。

去重口径
--------
同一套设计只保留一条，"单中心 / 多中心"不作为两条方案的区别，而是**同一条方案的参数**：
``centers`` 列声明它支持哪些中心数，实际执行时用 ``center_col`` 切换（空=单中心，
填列名=按中心留出验证集）。这样 sol1（单中心）与 sol2（多中心+调参）合并为一条。

合并依据不是拍脑袋，而是"模态 × 任务 × 核心特征"三元组相同：

* 模态：radiomics / deep / pathology / habitat / tabular / text / proprietary
* 任务：binary / multiclass / survival / longitudinal / mechanism
* 核心特征：是否瘤内瘤周、是否多模态融合、是否生境、是否 Delta、是否 MIL

``merged_from`` 保留原始 sol 编号，任何时候都能回查"这条是从哪几条合过来的"。

用法::

    python kunai_std/tools/build_solutions.py
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

REGISTRY = Path(__file__).resolve().parent.parent / "solutions" / "data" / "registry.json"
OUT = Path(__file__).resolve().parent.parent / "solutions" / "data" / "solutions.json"

#: 合并表：一条 = 一个唯一研究设计。``merged`` 必须覆盖 original 42 条，且不重复。
MERGES: list[dict] = [
    {
        "id": "rad_clinical_binary", "name": "Radiomics + Clinical (Binary)",
        "task": "binary", "recipe": "radiomics_binary",
        "centers": ["single", "multi"], "merged": ["sol1", "sol2"],
        "parameters": {"tuning": "optional (grid search on the modelling step)"},
        "desc": "Intratumoral radiomics with clinical baseline; single- or multi-centre, "
                "optional hyper-parameter search.",
    },
    {
        "id": "rad_intratumor_peritumor", "name": "Intratumoral + Peritumoral Radiomics",
        "task": "binary", "recipe": "radiomics_binary",
        "centers": ["single", "multi"], "merged": ["sol3", "sol18"],
        "parameters": {"ring_mm": [3, 5, 10], "region_comparison": "any pairwise"},
        "desc": "Tumour and peritumoral rings extracted separately, then compared "
                "across regions and modalities.",
    },
    {
        "id": "rad_multimodal_fusion", "name": "Multimodal Radiomics Fusion",
        "task": "binary", "recipe": "radiomics_binary",
        "centers": ["single", "multi"], "merged": ["sol4", "sol7", "sol10"],
        "parameters": {"modalities": ["CT", "MR"], "registration": "optional",
                       "comparison": "early fusion vs modality-wise"},
        "desc": "Features from several sequences fused at feature level, with optional "
                "registration and modality-wise comparison.",
    },
    {
        "id": "rad_delta", "name": "Radiomics Delta (Pre vs Post)",
        "task": "binary", "recipe": "radiomics_binary",
        "centers": ["single", "multi"], "merged": ["sol13"],
        "parameters": {"delta": "post - pre or ratio"},
        "desc": "Longitudinal feature change between two time points used as the predictor.",
    },
    {
        "id": "rad_survival", "name": "Radiomics + Clinical (Survival)",
        "task": "survival", "recipe": "radiomics_survival",
        "centers": ["single", "multi"], "merged": ["sol14"],
        "parameters": {"horizon_months": 60},
        "desc": "Lasso-Cox signature, KM by median risk, C-index and time-dependent AUC.",
    },
    {
        "id": "rad_multiclass", "name": "Radiomics + Clinical (Multiclass)",
        "task": "multiclass", "recipe": "radiomics_multiclass",
        "centers": ["single", "multi"], "merged": ["sol20"],
        "parameters": {"strategy": "one-vs-rest report per class"},
        "desc": "Multi-class outcome; each class evaluated as one-vs-rest to avoid a "
                "single inflated accuracy figure.",
    },
    {
        "id": "rad_habitat", "name": "Habitat / Sub-region Analysis",
        "task": "binary", "recipe": "habitat",
        "centers": ["single", "multi"], "merged": ["sol9", "sol17", "sol21"],
        "parameters": {"k_habitats": 3, "region": "intratumoral / peritumoral"},
        "desc": "Intensity-based habitat partitioning inside the ROI, plus the "
                "unsupervised intratumoral heterogeneity score.",
    },
    {
        "id": "rad_segmentation", "name": "Automatic Segmentation",
        "task": "binary", "recipe": "segmentation",
        "centers": [], "merged": ["sol22"],
        "parameters": {"model": "2D U-Net per slice"},
        "desc": "Auto-delineation front-end that feeds any radiomics pipeline.",
    },
    {
        "id": "deep2d_binary", "name": "Deep Learning 2D (Binary)",
        "task": "binary", "recipe": "deep_binary",
        "centers": ["single", "multi"], "merged": ["sol5", "sol29"],
        "parameters": {"backbone": "resnet18", "cv": "optional 5-fold"},
        "desc": "Transfer-learning classifier on 2D slices (or crops) only, with "
                "cross-validation for stability.",
    },
    {
        "id": "deep_radiomics_fusion", "name": "Deep + Radiomics Fusion",
        "task": "binary", "recipe": "deep_binary",
        "centers": ["single", "multi"],
        "merged": ["sol8", "sol11", "sol12", "sol15", "sol25", "sol36", "sol37", "sol38"],
        "parameters": {"depth": ["2d", "2.5d", "3d"], "segmentation_frontend": "optional",
                       "web_calculator": "ZkeyWeb variant"},
        "desc": "Deep features (2D / 2.5D multi-channel / 3D) fused with radiomics and "
                "clinical variables; includes interpretability and ZkeyWeb calculator variants.",
    },
    {
        "id": "deep_radiomics_survival", "name": "Radiomics + Deep Learning (Survival)",
        "task": "survival", "recipe": "radiomics_survival",
        "centers": ["single", "multi"], "merged": ["sol26", "sol27", "sol39"],
        "parameters": {"depth": ["2d", "2.5d", "3d"]},
        "desc": "Deep features combined with radiomics for survival endpoints; the deep "
                "branch supplies the signature, Cox supplies the risk score.",
    },
    {
        "id": "deep_radiomics_multiclass", "name": "Deep + Radiomics (Multiclass)",
        "task": "multiclass", "recipe": "radiomics_multiclass",
        "centers": ["single", "multi"], "merged": ["sol35"],
        "parameters": {"depth": "2d", "strategy": "one-vs-rest"},
        "desc": "Multi-class outcome with deep + radiomics features, reported per class.",
    },
    {
        "id": "pathology_weakly_supervised", "name": "Pathology Weakly Supervised (incl. MIL)",
        "task": "binary", "recipe": "pathology",
        "centers": ["single", "multi"], "merged": ["sol6", "sol16", "sol23", "sol30",
                                                  "sol31", "sol41"],
        "parameters": {"supervision": ["weakly", "fully"], "aggregation": ["attention", "MIL"],
                       "endpoint": ["binary", "survival"]},
        "desc": "Whole-slide pipeline: patch extraction, weakly supervised training, "
                "Transformer/MIL aggregation. Blocked here — needs openslide and a GPU.",
    },
    {
        "id": "pathology_supervised_multiclass", "name": "Pathology Fully Supervised (Multiclass)",
        "task": "multiclass", "recipe": "pathology",
        "centers": ["single", "multi"], "merged": ["sol19"],
        "parameters": {"fusion": "multi-sequence"},
        "desc": "Patch-level supervision with multi-class labels and multi-sequence fusion.",
    },
    {
        "id": "tabular_clinical", "name": "Structured Clinical Data (Transformer)",
        "task": "binary", "recipe": "tabular",
        "centers": ["single", "multi"], "merged": ["sol32", "sol40"],
        "parameters": {"encoder": ["transformer", "gbdt"], "endpoint": ["binary", "survival"]},
        "desc": "Tabular clinical series modelled with a Transformer or gradient boosting.",
    },
    {
        "id": "text_clinical", "name": "Clinical Text + Tabular",
        "task": "binary", "recipe": "text",
        "centers": ["single", "multi"], "merged": ["sol33"],
        "parameters": {"vectorizer": "char n-gram TF-IDF"},
        "desc": "Free-text clinical notes turned into TF-IDF features and combined with "
                "structured variables.",
    },
    {
        "id": "zkeynet", "name": "ZkeyNet / ZkeyNet Ultra (Proprietary)",
        "task": "binary", "recipe": "proprietary",
        "centers": ["single", "multi"], "merged": ["sol28", "sol34"],
        "parameters": {"inputs": "multi", "outputs": "multi"},
        "desc": "ZkeyNet family: multi-input multi-output end-to-end networks. "
                "Blocked — structure and weights are not open-source.",
    },
    {
        "id": "mechanism_plus", "name": "Mechanism Plus (Omics / Pathway)",
        "task": "mechanism", "recipe": "mechanism",
        "centers": [], "merged": ["sol42"],
        "coverage": "full",
        "coverage_note": "图 10 张（原 36 张）；七板块齐全，单板块图更少",
        "parameters": {"libraries": ["KEGG", "GO", "Hallmark"]},
        "desc": "Mechanistic add-on: differential expression, enrichment and signature "
                "construction on top of the imaging model.",
    },
    {
        "id": "longitudinal_exposure", "name": "Environmental Exposure Trajectory",
        "task": "longitudinal", "recipe": "tabular_survival",
        "centers": ["single", "multi"], "merged": ["sol24"],
        "parameters": {"model": ["LMM", "GEE", "trajectory k-means"]},
        "desc": "Repeated exposure measurements analysed as trajectories and linked to "
                "spatiotemporal outcomes.",
    },
]

_ORDER = {"full": 2, "partial": 1, "blocked": 0}


def main() -> int:
    reg = {r["id"]: r for r in json.loads(REGISTRY.read_text(encoding="utf-8"))["solutions"]}
    seen: list[str] = []
    out = []
    for m in MERGES:
        members = [reg[s] for s in m["merged"] if s in reg]
        missing = [s for s in m["merged"] if s not in reg]
        if missing:
            raise SystemExit(f"{m['id']}: registry 里没有 {missing}")
        seen.extend(m["merged"])

        # 覆盖度取成员里最好的一档：合并后能力是并集，不能因为某成员要 GPU 就整条判 blocked
        coverage = m.get("coverage") or max(
            (x["coverage"] for x in members), key=lambda c: _ORDER[c])
        gaps = [f"{x['id']}: {x['gap']}" for x in members if x["gap"]]
        if m.get("coverage_note"):
            gaps.append(m["coverage_note"])
        tags: list[str] = []
        for x in members:
            for t in x["tags"]:
                if t not in tags:
                    tags.append(t)
        out.append({
            "id": m["id"], "name": m["name"], "task": m["task"], "recipe": m["recipe"],
            "centers": m["centers"], "merged_from": m["merged"],
            "parameters": m["parameters"], "desc": m["desc"],
            "coverage": coverage, "gaps": gaps, "tags": tags,
            "original_steps": sum(x["steps_total"] for x in members),
            # 只留原方案编号；目录名里有厂商前缀，方案库本身按 Zkey 命名，不把旧名带进来
            "plans": m["merged"],
            "provenance": "data/registry.json",
        })

    dup = [s for s, c in Counter(seen).items() if c > 1]
    dropped = sorted(set(reg) - set(seen), key=lambda s: int(s[3:]))
    if dup:
        raise SystemExit(f"以下原始方案被重复合并：{dup}")
    if dropped:
        raise SystemExit(f"以下原始方案没有归入任何方案：{dropped}")

    payload = {
        "count": len(out),
        "original_count": len(reg),
        "naming": "Zkey",
        "note": "单中心/多中心不是两条方案，而是同一条的 centers 参数；"
                "执行时用 center_col 切换（空=单中心，填列名=按中心留出验证集）",
        "solutions": out,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"{len(reg)} 条原始方案 → {len(out)} 条唯一设计 → {OUT}")
    print("  任务：", dict(Counter(x["task"] for x in out)))
    print("  覆盖：", dict(Counter(x["coverage"] for x in out)))
    multi = [x["id"] for x in out if "multi" in x["centers"]]
    print(f"  支持多中心（含单中心）：{len(multi)} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
