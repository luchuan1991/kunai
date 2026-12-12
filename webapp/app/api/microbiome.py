"""微生物生信后端接口：SPIEC-EASI-MB 网络 + LinDA 差异丰度。

为什么单独一组接口
------------------
前端已经把「先看一眼」的分析做完了（Spearman 共现、LEfSe-like）。这里只承接
两件前端算不动的活：需要稳定性重抽样的网络，和需要线性模型 + FDR 的差异丰度。

约定
----
* 入参就是前端内存里的表：``{samples, ids, mat, taxa, groups}``，省掉一次文件上传；
* 出参统一 ``{ok: true, ...}``，失败 ``{ok: false, error}``（与其余接口一致）；
* 所有方法名、参数、随机种子都回传，前端直接写进图注，避免「方法说不清」。
"""
from __future__ import annotations

from typing import Dict, List, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from .. import microbiome_core as core

router = APIRouter(prefix="/api/microbiome", tags=["microbiome"])


class TablePayload(BaseModel):
    samples: List[str] = Field(default_factory=list)
    ids: List[str] = Field(default_factory=list)
    mat: List[List[float]] = Field(default_factory=list)
    taxa: List[str] = Field(default_factory=list)
    groups: Dict[str, str] = Field(default_factory=dict)


class NetworkRequest(TablePayload):
    topN: int = 30
    subsamples: int = 10
    threshold: float = 0.6
    lambda_scale: float = 0.3
    seed: int = 2026
    minPrev: float = 0.1


class LindaRequest(TablePayload):
    reference: Optional[str] = None
    minPrev: float = 0.1
    minRel: float = 1e-4


def _guard(fn, *args, **kwargs):
    """把算法异常翻译成接口错误，不让 500 直接糊到用户脸上。"""
    try:
        return fn(*args, **kwargs)
    except (ValueError, RuntimeError) as exc:
        return {"ok": False, "error": str(exc)}


@router.get("/status")
def status() -> dict:
    return {
        "ok": True,
        "numpy": core.HAS_NUMPY,
        "methods": [
            {"id": "spieceasi_mb", "name": core.METHOD_NETWORK, "endpoint": "/api/microbiome/network"},
            {"id": "linda", "name": core.METHOD_LINDA, "endpoint": "/api/microbiome/linda"},
        ],
        "notes": core.NOTES,
    }


@router.post("/network")
def network(req: NetworkRequest) -> dict:
    if not core.HAS_NUMPY:
        return {"ok": False, "error": "后端缺少 numpy：pip install numpy，或改用前端 Spearman 方法"}

    def run() -> dict:
        counts, ids, groups, taxa = core.from_payload(req.model_dump())
        res = core.spieceasi_mb(
            counts,
            taxa=taxa,
            top_n=req.topN,
            subsamples=req.subsamples,
            threshold=req.threshold,
            lambda_scale=req.lambda_scale,
            seed=req.seed,
            min_prev=req.minPrev,
        )
        # 用特征 id 替换节点名（taxa 是分类注释，节点标签仍是 OTU 号）
        for nd in res["nodes"]:
            nd["id"] = ids[nd["index"]] if nd["index"] < len(ids) else nd["id"]
        return {
            "ok": True,
            "method": res["method"],
            "nodes": res["nodes"],
            "edges": res["edges"],
            "params": res["params"],
            "stability": res["stability"],
            "notes": res["notes"],
            "n_samples": res["n_samples"],
            "elapsed": res["elapsed"],
        }

    return _guard(run)


@router.post("/linda")
def linda(req: LindaRequest) -> dict:
    if not core.HAS_NUMPY:
        return {"ok": False, "error": "后端缺少 numpy：pip install numpy，或改用前端 LEfSe-like 方法"}

    def run() -> dict:
        counts, ids, groups, taxa = core.from_payload(req.model_dump())
        ordered = [groups[s] for s in req.samples]
        res = core.linda(
            counts, ordered, reference=req.reference,
            min_prev=req.minPrev, min_rel=req.minRel,
        )
        rel = core.relative_abundance(counts)
        rows = []
        for r in res["rows"]:
            f = r["feature"]
            rows.append({
                **r,
                "id": ids[f] if f < len(ids) else f"OTU{f + 1}",
                "taxon": (taxa[f] if f < len(taxa) and taxa[f] else (ids[f] if f < len(ids) else f"OTU{f + 1}")),
                "mean_rel": float(rel[f].mean()),
            })
        rows.sort(key=lambda x: (x["q"], -abs(x["log2fc"])))
        return {
            "ok": True,
            "method": res["method"],
            "reference": res["reference"],
            "levels": res["levels"],
            "rows": rows,
            "n_features_tested": res["n_features_tested"],
            "n_samples": res["n_samples"],
            "df": res["df"],
            "elapsed": res["elapsed"],
            "notes": [
                "log2FC = 组均 CLR 与参照组均值之差 / ln2，可正可负。",
                "q 为 BH 校正后的 FDR；建议同时报告效应量与 q，不要只看 q。",
                "CLR 是组成性数据变换，log2FC 不等于绝对丰度的倍数变化。",
            ],
        }

    return _guard(run)
