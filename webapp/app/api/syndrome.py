"""中医辨证论治辅助 API（三层架构：知识层 + 规则层 + 应用层）。

- POST /api/syndrome/differentiate   -> 四诊输入 → 候选证型 + 可追溯证据链 + 方药依据 + 审查
- POST /api/syndrome/review          -> 对一组中药做配伍（十八反/十九畏）+ 剂量审查
- GET  /api/syndrome/meta            -> 规则表/权重/阈值元信息

对应需求 TCM-11。数据来自 ``medtcm.syndrome``（规则打分 + 证据链）＋ ``meddrug``
（十八反十九畏）＋ HERB 属性库（内置小样本兜底）。诚实标注：仅供科研/教学参考。
"""

from __future__ import annotations

import sys
from typing import List, Optional

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import syndrome_latent
from ..analysis_service import load_upload
from ..auth_dep import current_user
from ..config import package_paths

for _p in package_paths():
    if _p not in sys.path:
        sys.path.insert(0, _p)

from medtcm import (  # noqa: E402
    MIN_SCORE,
    TOP_K,
    W_PULSE,
    W_SYM,
    W_TONGUE,
    SYNDROME_RULES,
    candidates_to_dicts,
    differentiate,
    review_formula,
)

router = APIRouter(prefix="/api/syndrome", tags=["syndrome"])

def _uid_of(user: dict | None) -> int:
    """会话 → user_id。匿名（本地单用户）为 0，对应历史数据目录 u0。"""
    return int((user or {}).get("id") or 0)



class DifferentiateRequest(BaseModel):
    symptoms: List[str] = Field(default_factory=list, description="症状列表（标准术语）")
    tongue: List[str] = Field(default_factory=list, description="舌象列表")
    pulse: List[str] = Field(default_factory=list, description="脉象列表")
    top_k: int = Field(default=TOP_K, ge=1, le=20)
    min_score: float = Field(default=MIN_SCORE, ge=0.0, le=1.0)


class HerbInput(BaseModel):
    name: str
    dose: Optional[str] = ""
    unit: Optional[str] = ""


class ReviewRequest(BaseModel):
    herbs: List[HerbInput] = Field(default_factory=list, description="中药列表（含剂量/单位）")


@router.post("/differentiate")
async def api_differentiate(req: DifferentiateRequest):
    """四诊输入 → 候选证型 + 证据链 + 方药依据 + 审查。"""
    candidates = differentiate(
        req.symptoms, req.tongue, req.pulse,
        top_k=req.top_k, min_score=req.min_score,
    )
    return {
        "ok": True,
        "weights": {"w_sym": W_SYM, "w_tongue": W_TONGUE, "w_pulse": W_PULSE},
        "candidates": candidates_to_dicts(candidates),
        "total": len(candidates),
        "hint": "未匹配到证候时，请补充/规范四诊信息（症状/舌象/脉象术语）；本结果仅供科研/教学参考，不构成诊疗建议。",
    }


@router.post("/review")
async def api_review(req: ReviewRequest):
    """对一组中药做配伍 + 剂量审查。"""
    review = review_formula([h.model_dump() for h in req.herbs])
    return {
        "ok": True,
        "incompatibilities": [list(t) for t in review.incompatibilities],
        "dose_alerts": review.dose_alerts,
        "safe": review.safe,
    }


@router.get("/meta")
async def api_meta():
    """返回规则表/权重/阈值元信息（API/前端只读，不硬编码）。

    额外附 ``vocab``：规则表证候名与权威词表（中医传承辅助平台，656 条）的匹配情况。
    规则表是人工整理的示例级数据，直接用它的名字做统计会因异写散成多条，
    所以把「该不该改名、能改成什么」摆出来，由人确认。
    """
    from medtcm import term_check

    return {
        "ok": True,
        "syndrome_count": len(SYNDROME_RULES),
        "syndromes": [r["syndrome"] for r in SYNDROME_RULES],
        "weights": {"w_sym": W_SYM, "w_tongue": W_TONGUE, "w_pulse": W_PULSE},
        "min_score": MIN_SCORE,
        "top_k": TOP_K,
        "vocab": term_check.check_rule_table(),
    }


@router.get("/vocab")
async def api_vocab(name: str = ""):
    """查单个证候名在权威词表里的正名与候选。

    ``name`` 为空时返回整套规则表的校验报告（与 ``/meta`` 的 ``vocab`` 同源，
    单列出来是为了页面能直接刷新这一块而不重拉全部元信息）。
    """
    from medtcm import term_check

    if not name.strip():
        return {"ok": True, "report": term_check.check_rule_table()}
    m = term_check.check(name)
    return {"ok": True, "query": name, "kind": m.kind, "score": m.score,
            "canonical": m.canonical, "candidates": m.candidates}


@router.get("/principles")
async def api_principles():
    """规则表里「治则」短句与权威治法词表的对照（人工终审用）。"""
    from medtcm import term_check

    return {"ok": True, **term_check.therapy_check()}


# ---------------------------------------------------------------------------
# 证候的「无金标测量」：一致性 → 潜类别 → 误分类校正
# ---------------------------------------------------------------------------
class LatentRequest(BaseModel):
    """患者 × 判读者 的标签矩阵。

    ``raters`` 是列名（多位医师，或多套指标体系）。**≥3 列才能估计敏感度/特异度**；
    2 列时只做一致性——这一点在返回里会写明，不会偷偷给一个识别不出的数字。
    """
    file_id: str
    raters: List[str] = Field(min_length=2, max_length=12)
    positive_class: Optional[str] = Field(default=None, description="哪一类算「有证候」，用于计算 Se/Sp")
    n_classes: int | str = Field(default=2, description="2/3/4 或 auto（按 BIC 选）")
    n_boot: int = Field(default=0, ge=0, le=500, description="bootstrap 次数，0 表示不算区间")


class InvarianceRequest(BaseModel):
    """跨中心测量不变性：判读矩阵 + 中心列。"""
    file_id: str
    raters: List[str] = Field(min_length=2, max_length=12)
    group_col: str = Field(description="中心/机构列")
    positive_class: Optional[str] = None
    n_classes: int = Field(default=2, ge=2, le=5)


class CorrectRequest(BaseModel):
    """把错分效应换算成真实效应（用于组学指标、α 多样性、代谢物丰度）。"""
    file_id: str
    y_col: str = Field(description="连续指标列（如 Shannon 指数、某菌属相对丰度）")
    group_col: str = Field(description="观测到的分组列（证候标签）")
    se: float = Field(gt=0, lt=1)
    sp: float = Field(gt=0, lt=1)
    positive: Optional[str] = Field(default=None, description="分组列里哪一类算阳性；缺省取非多数类")
    prevalence: Optional[float] = Field(default=None, gt=0, lt=1)
    grid_steps: int = Field(default=3, ge=0, le=5, description=">0 时另做 Se/Sp 网格敏感性分析")


def _pick_labels(req: LatentRequest, uid: int) -> pd.DataFrame:
    df = load_upload(req.file_id, uid)
    missing = [c for c in req.raters if c not in df.columns]
    if missing:
        raise HTTPException(400, f"这些列不在数据里：{missing}；可选列：{list(df.columns)[:20]}")
    sub = df[req.raters].copy()
    for c in sub.columns:
        if sub[c].notna().sum() == 0:
            raise HTTPException(400, f"列「{c}」全为空，无法作为判读者")
    return sub


@router.post("/latent")
async def api_latent(req: LatentRequest, user: dict = Depends(current_user)):
    """一致性 + 无金标潜类别模型（Hui–Walter / Dawid–Skene）。

    返回三段，任何一段都不省略：

    1. **一致性**：一致率、Fleiss κ、Gwet AC1、PABAK、Krippendorff α、逐对矩阵。
       只报 κ 在证候研究里必然被问「为什么和一致率差这么远」。
    2. **潜类别**（≥3 位判读者时）：真实患病率、每位判读者的 Se/Sp、后验概率、
       条件独立诊断。2 位判读者时返回 ``ok=false`` 并说明不可识别。
    3. **怎么写进论文**：``methods_sentence`` 给一段可直接改写的方法学描述。
    """
    labels = _pick_labels(req, _uid_of(user))
    cats = sorted({str(v) for v in labels.values.ravel() if pd.notna(v)})
    pos = req.positive_class
    if pos is not None and pos not in cats:
        raise HTTPException(400, f"positive_class「{pos}」不在判读类别里：{cats}")

    try:
        ag = syndrome_latent.agreement(labels)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    out: dict = {"ok": True, "agreement": ag, "categories": cats,
                 "positive_class": pos, "latent": None, "bootstrap": None,
                 "methods_sentence": _methods_sentence(ag, None, pos, len(req.raters))}

    n_classes = req.n_classes
    if isinstance(n_classes, str) and n_classes != "auto":
        raise HTTPException(400, "n_classes 只能是整数或 'auto'")
    try:
        if n_classes == "auto":
            out["model_selection"] = syndrome_latent.select_n_classes(labels, ks=(2, 3, 4))
            n_classes = out["model_selection"]["best_by_bic"] or 2
        fit = syndrome_latent.fit_latent_class(
            labels, int(n_classes), positive_class=pos)
    except ValueError as exc:
        # 判读者 <3 或样本不足：不是错误，是「这一步做不了」，说清原因
        out["latent"] = {"ok": False, "reason": str(exc)}
        out["methods_sentence"] = _methods_sentence(ag, None, pos, len(req.raters))
        return out

    posteriors = fit.pop("posteriors")
    fit["ok"] = True
    out["latent"] = fit
    out["posteriors"] = [
        {"row": int(i), "prob": [round(float(x), 4) for x in posteriors[i]],
         "hard_class": fit["class_label"][int(posteriors[i].argmax())],
         "confidence": round(float(posteriors[i].max()), 4)}
        for i in range(len(posteriors))
    ]
    try:
        strat = syndrome_latent.label_strategies(posteriors, m=10)
        # 逐例标签与 m 次抽样太长，不下发；只给计数与说明，逐例由 /latent 的 posteriors 自行取
        strat.pop("hard", None)
        strat.pop("imputations", None)
        out["label_strategies"] = strat
    except ValueError:
        pass
    if req.n_boot:
        out["bootstrap"] = syndrome_latent.bootstrap_ci(
            labels, int(n_classes), n_boot=req.n_boot, positive_class=pos)
    out["methods_sentence"] = _methods_sentence(ag, fit, pos, len(req.raters))
    return out


def _methods_sentence(ag: dict, fit: dict | None, pos: str | None, n_raters: int) -> str:
    """可直接改写进 Methods 的一段话。数字全部来自结果，模板不做任何推断。"""
    s = (f"证候判定由 {n_raters} 位医师独立完成（互盲）。"
         f"一致率为 {ag['observed_agreement']:.1%}，Fleiss κ={ag['fleiss_kappa']:.3f}，"
         f"Gwet AC1={ag['gwet_ac1']:.3f}，PABAK={ag['pabak']:.3f}。")
    if fit:
        share = fit.get("positive_share")
        # 没指定阳性类时 positive_share 为 None：这时候格式化会抛 TypeError，
        # 而且硬报一个"阳性率"也没有意义——阴性/阳性没定义，谈不上阳性率。
        head = ("因缺乏金标准，采用潜类别模型（Hui–Walter/Dawid–Skene）估计判读表现："
                + (f"估计真实阳性率为 {share:.1%}；" if share is not None else ""))
        per_rater = [f"{r['rater']} 敏感度 {r['sensitivity']:.2f}/特异度 {r['specificity']:.2f}"
                     for r in fit["raters"] if r.get("sensitivity") is not None]
        if per_rater:
            s += head + "；".join(per_rater) + "。"
        else:
            s += head + ("未指定阳性类，故未按阳性/阴性拆分报告敏感度与特异度；"
                         "各判读者的判读分布见附表。")
        s += (f"模型假设各判读者在给定真实证候后条件独立，最大残差 "
              f"{max((x['max_abs_diff'] for x in fit['local_dependence']), default=0):.2f}。")
    else:
        s += ("由于判读者数量不足（<3），本研究仅报告一致性，不估计敏感度与特异度。")
    return s


@router.post("/invariance")
async def api_invariance(req: InvarianceRequest, user: dict = Depends(current_user)):
    """跨中心测量不变性（多组潜类别）。

    回答的是「这两个中心的数据能不能合」：判读标准一致（metric）才能合并；
    不一致（configural）时合并会把**判读差异**误读成**人群差异**——
    这是多中心研究里最难在事后发现的一类错误。
    """
    labels = _pick_labels(req, _uid_of(user))
    df = load_upload(req.file_id, _uid_of(user))
    if req.group_col not in df.columns:
        raise HTTPException(400, f"列「{req.group_col}」不在数据里")
    groups = df[req.group_col].tolist()
    cats = sorted({str(v) for v in labels.values.ravel() if pd.notna(v)})
    if req.positive_class is not None and req.positive_class not in cats:
        raise HTTPException(400, f"positive_class「{req.positive_class}」不在判读类别里：{cats}")
    try:
        r = syndrome_latent.compare_invariance(
            labels, groups, req.n_classes, positive_class=req.positive_class)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    # fits 里的 gamma 等大数组不下发，只留参数与分组摘要
    r["fits"] = {k: {kk: vv for kk, vv in v.items() if kk in ("invariance", "loglik", "n_params",
                                                              "bic", "aic", "per_group")}
                 for k, v in r["fits"].items()}
    return {"ok": True, **r}


@router.post("/correct")
async def api_correct(req: CorrectRequest, user: dict = Depends(current_user)):
    """把「用错分标签做的组学比较」换算成真实效应，并给样本量代价。

    这是 P0 的落地方式：证候标签必然有错分，直接比较两组得到的差异是被压缩过的。
    不校正也能发文章，但必须写清「效应可能被低估」，否则结论方向会被质疑。
    """
    df = load_upload(req.file_id, _uid_of(user))
    for c in (req.y_col, req.group_col):
        if c not in df.columns:
            raise HTTPException(400, f"列「{c}」不在数据里；可选列：{list(df.columns)[:20]}")
    y = pd.to_numeric(df[req.y_col], errors="coerce")
    if y.notna().sum() == 0:
        raise HTTPException(400, f"列「{req.y_col}」无法解析为数值，请换一列连续指标")
    grp = df[req.group_col]
    levels = [v for v in pd.unique(grp.dropna())]
    if len(levels) != 2:
        raise HTTPException(400, f"分组列需要恰好 2 个取值，实际 {len(levels)} 个：{levels[:6]}")
    pos = req.positive
    if pos is None:
        counts = grp.value_counts()
        pos = counts.idxmin()          # 少数类作阳性：与「有证候」的现实分布一致
    if pos not in levels:
        raise HTTPException(400, f"positive「{pos}」不在分组取值里：{levels}")

    try:
        res = syndrome_latent.correct_mean_difference(
            y.tolist(), grp.tolist(), se=req.se, sp=req.sp,
            prevalence=req.prevalence, positive=pos)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    out = {"ok": True, "positive": str(pos), "n": int(len(df)),
           "y_col": req.y_col, "group_col": req.group_col, "correction": res}
    if req.grid_steps:
        out["sensitivity"] = syndrome_latent.sensitivity_grid(
            y.tolist(), grp.tolist(), steps=req.grid_steps, positive=pos)
    if res.get("identified"):
        out["sample_size_note"] = (
            f"若现场 Se/Sp 为 {req.se:.2f}/{req.sp:.2f}，要在错分下保持同等检验效能，"
            f"样本量需约为原来的 {res['n_inflation']:.1f} 倍。")
    return out


@router.get("/measurement-meta")
async def api_measurement_meta():
    """方法学元信息：指标阈值、检验假设、报告清单。前端与文档都从这里取，不各自硬编码。"""
    return {
        "ok": True,
        "agreement_metrics": [
            {"key": "fleiss_kappa", "label": "Fleiss κ", "band": "≥0.6 可用，<0.4 不可用",
             "caveat": "分布偏斜时被压低（Kappa 悖论），不可单独报告"},
            {"key": "gwet_ac1", "label": "Gwet AC1", "band": "≥0.6 可用",
             "caveat": "对偏斜更稳健，证候研究建议与 κ 并列"},
            {"key": "pabak", "label": "PABAK", "band": "== 2×一致率−1",
             "caveat": "最保守的线性换算，便于向临床解释"},
            {"key": "krippendorff_alpha", "label": "Krippendorff α", "band": "≥0.667 暂定，≥0.8 可靠",
             "caveat": "允许缺失与判读者数不等，是唯一在这种情况下正确的指标"},
        ],
        "latent_model": {
            "name": "Hui–Walter / Dawid–Skene 潜类别模型",
            "requirements": ["≥3 名判读者（或 ≥3 套独立指标体系）", "≥20 例", "报告条件独立检验"],
            "assumptions": ["给定真实类别后判读者相互独立", "类别数正确", "无差异错分"],
            "cannot": "两名判读者时敏感度/特异度不可识别；不得声称「谁判得更准」",
        },
        "misclassification": {
            "attenuation": "观测效应 ≈ 真实效应 ×(Se+Sp−1)",
            "n_inflation": "样本量需 ×1/(Se+Sp−1)²",
            "refuse_when": "Se+Sp≤1：判定体系不比随机好，校正无意义，结论应为「不可用」",
        },
        "reporting_checklist": [
            "写明「无金标准」，并说明为何无法获得",
            "报告 ≥3 个一致性指标（κ / AC1 / PABAK 或 α），不只报 κ",
            "报告判读者资质、培训与是否互盲",
            "报告潜类别模型的条件独立检验结果与类别数选择依据",
            "组学关联同时报告「按硬标签」与「按后验/校正后」两套结果",
            "讨论中写明错分方向（非差异 / 差异）及其对结论的可能影响",
        ],
    }
