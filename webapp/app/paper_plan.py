"""从数据画像到「能出什么论文」的确定性推荐。

为什么需要这一层
----------------
``advisor.py`` 回答的是「这批数据能跑哪些**分析**」。但用户的目标不是跑分析，
是**出一篇能投的论文**。两者的差别很关键：

- 分析路线告诉你「可以做 Cox」，不告诉你「做出来是预后模型论文，需要 KM + 校准 + DCA 三张图，
  按 TRIPOD+AI 写，缺外部验证就投不了高分刊」
- 论文路线把「分析 → 图表 → 规范 → 期刊 → 缺口」串成一条**可交付的路径**

所以本模块的输出不是"方法清单"，是**论文产出的工作流**：
每一步都标明是「跑分析」「出图」还是「写段落」，出图步骤直接引用
``chart_catalog`` 里真实存在的图 id（217 张图库），点了就能出图。

诚实原则
--------
匹配度是**确定性规则打分**，不是模型预测。缺关键条件时 ``fit`` 直接为 0 并说明缺什么，
不给出"看起来能发"的假希望。每个方案都带 ``gaps``——缺这些条件，文章写出来也过不了审。

与 ``tcm_outputs.PAPER_TRACKS`` 的分工
------------------------------------
那边按**研究设计类型**给中医药特有的报告规范与期刊（CARE / STRICTA / CONSORT-CHM）；
这边按**数据形态**反推可选设计与需要的图表。两者互补，不重复。
"""
from __future__ import annotations

from typing import Any, Callable

from . import gap_fix

# ---------------------------------------------------------------------------
# 图表引用校验：出图步骤里写的 chart id 必须真实存在于 chart_catalog
# ---------------------------------------------------------------------------
def _chart(cid: str, why: str = "") -> dict[str, str]:
    """声明一张必需图。``cid`` 由测试对 ``chart_catalog`` 校验，写错即测试失败。"""
    return {"chart": cid, "why": why}


#: 论文原型。顺序即推荐优先级（同等匹配度时按此排序）。
ARCHETYPES: tuple[dict[str, Any], ...] = (
    {
        "id": "prognosis",
        "label": "预后模型论文",
        "design": "回顾性/前瞻性队列 + 生存分析",
        "guidelines": ["TRIPOD+AI", "STROBE"],
        "journals": ["BMC Medicine", "Frontiers in Oncology", "Clinical Kidney Journal"],
        "figures": [
            _chart("km", "各组生存曲线，主图之一"),
            _chart("forest", "多因素 Cox 的 HR 森林图"),
            _chart("roc_multi", "时间依赖 ROC 或各模型对比"),
            _chart("calibration", "校准曲线——只报 AUC 会被要求补"),
            _chart("dca", "决策曲线，证明临床净获益"),
            _chart("nomogram", "列线图，让模型能被床旁使用"),
        ],
        "analyses": ["descriptive", "table1", "km", "cox", "roc", "calibration", "dca"],
        "outputs": ["基线表", "KM 曲线", "Cox 结果表", "ROC", "校准曲线", "DCA", "列线图"],
    },
    {
        "id": "diagnosis",
        "label": "诊断/预测模型论文",
        "design": "横断面或队列 + 二分类预测",
        "guidelines": ["TRIPOD+AI", "STARD"],
        "journals": ["European Radiology", "BMC Medical Research Methodology",
                     "Frontiers in Medicine"],
        "figures": [
            _chart("roc", "主结果的 ROC 与 AUC"),
            _chart("calibration", "校准——判别与校准必须一起报"),
            _chart("dca", "临床决策曲线"),
            _chart("nomogram", "可落地的评分工具"),
            _chart("box_sig", "阳性/阴性组的指标分布差异"),
        ],
        "analyses": ["descriptive", "table1", "hypothesis", "logistic", "roc", "calibration", "dca"],
        "outputs": ["基线表", "单因素/多因素表", "ROC", "校准曲线", "DCA", "评分表"],
    },
    {
        "id": "association",
        "label": "横断面关联论文",
        "design": "横断面 + 多因素回归",
        "guidelines": ["STROBE"],
        "journals": ["BMJ Open", "Frontiers in Public Health", "PLOS ONE"],
        "figures": [
            _chart("bar_grouped", "分组构成与主要指标对比"),
            _chart("box", "连续变量的组间分布"),
            _chart("forest", "多因素回归的效应量"),
            _chart("heatmap", "变量间相关结构"),
        ],
        "analyses": ["descriptive", "table1", "hypothesis", "logistic"],
        "outputs": ["基线表", "组间比较表", "多因素回归表", "相关热图"],
    },
    {
        "id": "intervention",
        "label": "干预/疗效对比论文",
        "design": "对照研究（随机或非随机）+ 倾向得分匹配",
        "guidelines": ["CONSORT", "STROBE"],
        "journals": ["BMC Medicine", "Frontiers in Pharmacology", "BMJ Open"],
        "figures": [
            _chart("diff_box", "主要结局的组间差异"),
            _chart("forest_group", "亚组分析森林图"),
            _chart("km", "若结局含时间维度"),
            _chart("bar_grouped", "次要结局对比"),
        ],
        "analyses": ["descriptive", "table1", "hypothesis", "psm", "subgroup"],
        "outputs": ["基线表（匹配前后）", "主要结局分析", "亚组森林图", "敏感性分析"],
    },
    {
        "id": "omics",
        "label": "组学差异论文",
        "design": "病例对照 + 高维差异分析",
        "guidelines": ["STROBE-ME", "MIxS（元数据）"],
        "journals": ["Frontiers in Microbiology", "Journal of Ethnopharmacology",
                     "Chinese Medicine (BMC)"],
        "figures": [
            _chart("volcano", "差异特征火山图，组学论文的门面"),
            _chart("heatmap", "差异特征聚类热图"),
            _chart("pca_biplot", "样本整体结构（β 多样性/主成分）"),
            _chart("upset", "多组差异特征的交集"),
            _chart("box_sig", "关键特征的组间验证"),
        ],
        "analyses": ["descriptive", "table1", "hypothesis"],
        "outputs": ["差异特征表", "火山图", "热图", "PCA/PCoA", "交集图"],
    },
    {
        "id": "tcm_syndrome",
        "label": "证候客观化论文",
        "design": "证候分组 + 客观指标关联",
        "guidelines": ["STROBE", "TRIPOD+AI（若建模型）"],
        "journals": ["Chinese Journal of Integrative Medicine", "Chinese Medicine (BMC)",
                     "Journal of Traditional Chinese Medical Sciences"],
        "figures": [
            _chart("diff_box", "各证候组的客观指标差异"),
            _chart("heatmap", "证候 × 指标的关联矩阵"),
            _chart("roc_multi", "指标组合区分证候的能力"),
            _chart("radar", "证候的多维特征画像"),
        ],
        "analyses": ["descriptive", "table1", "hypothesis", "logistic"],
        "outputs": ["证候分组基线表", "组间差异", "关联热图", "判别能力"],
    },
)


def _fit_rule(arch: str, p: dict[str, Any]) -> tuple[float, list[str], list[str]]:
    """返回 (匹配度, 理由, 缺口 id 列表)。

    **缺关键条件时直接 0，不给假希望。**
    缺口返回的是 ``gap_fix.GAP`` 的键而不是文本——文本由 ``gap_fix.text()`` 单点生成，
    这样「结论」与「补齐路径」永远指向同一条记录，不会出现文本改了而路径没跟上的漂移。
    """
    rows = int(p.get("rows") or 0)
    n_num = int(p.get("n_numeric") or 0)
    n_cat = int(p.get("n_categorical") or 0)
    has_dur = bool(p.get("has_duration"))
    has_event = bool(p.get("has_event"))
    has_bin = bool(p.get("has_binary_label"))
    has_multi = bool(p.get("has_multiclass_label"))
    has_group = bool(p.get("has_group"))
    small = bool(p.get("small_sample"))
    modality = str(p.get("modality") or "")

    why: list[str] = []
    gaps: list[str] = []

    # ---- 预后 ----
    if arch == "prognosis":
        if not (has_dur and has_event):
            miss = []
            if not has_dur:
                miss.append("missing_duration")
            if not has_event:
                miss.append("missing_event")
            return 0.0, [], miss
        fit = 0.72
        why.append("检出随访时间与结局事件列，可直接做生存分析")
        if rows >= 300:
            fit += 0.16
            why.append(f"{rows} 行，满足 Cox 的 EPV 经验下限")
        else:
            gaps.append("epv")
        if small:
            fit -= 0.12
            gaps.append("sample_size_small")
        gaps.append("external_validation")
        return min(fit, 0.98), why, gaps

    # ---- 诊断/预测 ----
    if arch == "diagnosis":
        if not (has_bin or has_multi):
            return 0.0, [], ["missing_binary_outcome"]
        fit = 0.66
        why.append("检出分类结局列，可建预测模型"
                   + ("（多分类需拆二分类）" if has_multi and not has_bin else ""))
        if n_num >= 3:
            fit += 0.14
            why.append(f"{n_num} 个数值特征，够做多因素建模")
        else:
            gaps.append("feature_scarcity")
        if rows >= 200:
            fit += 0.1
        else:
            gaps.append("epv")
        gaps.append("gold_standard")
        if has_multi and not has_bin:
            gaps.append("verification_bias")
        # 有随访时间却把事件当普通二分类，会丢弃删失信息、偏倚事件率估计。
        # 这是方法学错误，不是风格差异，所以直接降权并写进缺口。
        if has_dur and has_event:
            fit -= 0.16
            gaps.append("censoring_misuse")
        return min(fit, 0.96), why, gaps

    # ---- 横断面关联 ----
    if arch == "association":
        if n_num + n_cat < 3:
            return 0.0, [], ["too_few_variables"]
        fit = 0.5
        why.append(f"{n_num} 个数值 + {n_cat} 个类别变量，可做描述与关联")
        if has_group or has_bin:
            fit += 0.14
            why.append("存在分组/结局列，可做组间比较")
        if rows >= 200:
            fit += 0.1
        if has_dur or has_event:
            why.append("数据含时间维度，可升级为生存分析（见预后模型路线）")
        gaps.append("causal_limit")
        return min(fit, 0.9), why, gaps

    # ---- 干预/疗效 ----
    if arch == "intervention":
        if not has_group:
            return 0.0, [], ["missing_group"]
        fit = 0.58
        why.append("检出分组列，可做组间效应比较")
        if has_dur and has_event:
            fit += 0.14
            why.append("含时间与结局，可做生存型疗效评价")
        if rows >= 150:
            fit += 0.12
        else:
            gaps.append("psm_residual")
        gaps.append("confounding")
        gaps.append("adherence")
        return min(fit, 0.94), why, gaps

    # ---- 组学 ----
    if arch == "omics":
        is_omics = modality in ("omics", "microbiome", "spectra") or n_num >= 30
        if not is_omics:
            return 0.0, [], ["not_omics"]
        fit = 0.62
        why.append(f"检出高维特征（{n_num} 个数值列），符合组学差异分析形态")
        if has_group:
            fit += 0.16
            why.append("有分组列，可做组间差异")
        else:
            gaps.append("omics_no_group")
        gaps.append("batch_effect")
        gaps.append("negative_control")
        gaps.append("multiplicity")
        return min(fit, 0.92), why, gaps

    # ---- 证候客观化 ----
    if arch == "tcm_syndrome":
        has_syndrome = bool(p.get("has_syndrome")) or any(
            k in " ".join(str(x) for x in (p.get("column_names") or []))
            for k in ("证", "舌", "脉", "苔"))
        if not has_syndrome:
            return 0.0, [], ["syndrome_definition"]
        fit = 0.6
        why.append("检出具中医特征（证候/舌/脉/苔）的列")
        gaps.append("syndrome_kappa")
        gaps.append("syndrome_grader")
        return min(fit, 0.88), why, gaps

    return 0.0, [], []


def _workflow(arch: dict[str, Any]) -> list[dict[str, str]]:
    """把「跑分析 → 出图 → 写段落」串成一条可执行工作流。

    这是用户真正要的东西：不是方法清单，是**到论文的路径**。
    """
    steps: list[dict[str, str]] = []
    n = 0
    for a in arch["analyses"]:
        n += 1
        steps.append({"order": n, "kind": "analysis", "ref": a, "label": f"跑分析：{a}"})
    for f in arch["figures"]:
        n += 1
        steps.append({"order": n, "kind": "figure", "ref": f["chart"],
                      "label": f"出图：{f['chart']}", "why": f["why"]})
    n += 1
    steps.append({"order": n, "kind": "write", "ref": arch["guidelines"][0],
                  "label": f"按 {arch['guidelines'][0]} 写 Methods 与结果段"})
    n += 1
    steps.append({"order": n, "kind": "write", "ref": "abstract",
                  "label": "写摘要（背景-方法-结果-结论四段式）"})
    return steps


def plans(profile: dict[str, Any]) -> list[dict[str, Any]]:
    """按数据画像返回论文路线，按匹配度降序。``fit == 0`` 的不返回。

    返回项含 ``workflow``（分析→出图→写作），可直接驱动前端渲染与用户选择。
    """
    out: list[dict[str, Any]] = []
    for arch in ARCHETYPES:
        fit, why, gap_ids = _fit_rule(arch["id"], profile)
        if fit <= 0:
            continue
        details = [gap_fix.detail(g, profile) for g in gap_ids]
        details = [d for d in details if d]        # 目录里没有的 id 直接丢弃，不编造
        out.append({
            "id": arch["id"],
            "label": arch["label"],
            "design": arch["design"],
            "fit": round(fit, 3),
            "fit_pct": round(fit * 100),
            "why": why,
            # gaps 保持纯文本（向后兼容、便于直接展示）
            "gaps": [d["text"] for d in details],
            # gaps_detail 带严重度 + 补齐路径，前端点开即用
            "gaps_detail": details,
            "blockers": sum(1 for d in details if d["severity"] == "blocker"),
            "guidelines": arch["guidelines"],
            "journals": arch["journals"],
            "figures": arch["figures"],
            "outputs": arch["outputs"],
            "workflow": _workflow(arch),
            "figure_count": len(arch["figures"]),
            "step_count": len(arch["analyses"]) + len(arch["figures"]) + 2,
        })
    out.sort(key=lambda x: (-x["fit"], x["id"]))

    # 一条都不匹配时给出可执行的下一步，而不是空白
    if not out:
        return []
    return out


def summary(profile: dict[str, Any]) -> dict[str, Any]:
    """给前端的头部摘要：这批数据最可能出什么、出几篇。"""
    ps = plans(profile)
    if not ps:
        return {
            "ok": True,
            "count": 0,
            "top": None,
            "note": "没找到匹配的论文路线。通常是缺「结局列」或「分组列」——"
                    "在对话里说明哪一列是结局，我再按你的口径重算。",
        }
    best = ps[0]
    return {
        "ok": True,
        "count": len(ps),
        "top": best["id"],
        "top_label": best["label"],
        "note": f"最匹配「{best['label']}」（{best['fit_pct']}%）："
                f"{best['figure_count']} 张图 + {best['step_count']} 步，"
                f"按 {best['guidelines'][0]} 写。",
        "disclaimer": (
            "匹配度是**规则打分**，不是模型预测。缺口列出的条件不补齐，"
            "文章写出来也过不了审——尤其是外部验证与证候判定一致性这两项。"
        ),
    }
