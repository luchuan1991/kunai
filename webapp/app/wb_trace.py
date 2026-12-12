"""思维链路：把「系统为了给出这个推荐查阅了哪些资产」摊开给用户看。

定位要先说清
------------
这**不是**大模型的隐式思维过程（那是不可核验的），而是**确定性溯源**：

    数据画像查了哪几列 → 拿哪些方案做了打分 → 选中哪条路线
    → 这条路线包含哪些分析与出图步骤 → 用了哪张图的模板 → 该参考哪些技能与文档

为什么值得做：用户要的是"你能不能出论文"，他必须能判断这个推荐**凭什么**。
只给一句"建议你做预后模型"，用户没法验证；把 KM/校准/DCA 三张图和 TRIPOD+AI
摊开，他能立刻发现"我没有外部验证队列"——这种反馈比推荐本身更有价值。

每条链路都带 ``source``：指向真实文件或真实接口。测试会校验引用的技能目录与图 id
确实存在，防止链路上写了不存在的东西。
"""
from __future__ import annotations

from typing import Any

from . import chart_catalog, paper_plan

REPO_ROOT_SKILLS = "skills"

#: 论文原型 → 该查阅的技能（目录名必须真实存在于 ``skills/``，由测试校验）。
#: 选材原则：每个原型至少覆盖「设计 / 统计 / 写作 / 核验」四环，缺一环就是链路断裂。
PLAN_SKILLS: dict[str, tuple[tuple[str, str], ...]] = {
    "prognosis": (
        ("clinical-study-design-workbench", "确认队列设计与纳排标准"),
        ("clinical-research-stats-workbench", "Cox / 时间依赖 ROC / 校准的实现口径"),
        ("fig4sci", "KM、森林图、列线图的出版规格"),
        ("clinical-research-manuscript-writing", "Methods 与 Results 的写法"),
        ("evidence-based-writing-guard", "防止把关联写成因果"),
        ("reference-verifier", "参考文献逐条核验"),
    ),
    "diagnosis": (
        ("clinical-study-design-workbench", "明确金标准与盲法判读"),
        ("clinical-research-stats-workbench", "ROC/校准/DCA 三联报告"),
        ("fig4sci", "ROC 与校准曲线的排版规范"),
        ("clinical-research-manuscript-writing", "STARD/TRIPOD 对应段落"),
        ("statistics-review", "审稿人常挑的统计问题自查"),
    ),
    "association": (
        ("clinical-study-design-workbench", "横断面设计的因果边界"),
        ("clinical-research-stats-workbench", "多因素回归与混杂控制"),
        ("fig4sci", "组间比较图与相关热图"),
        ("evidence-based-writing-guard", "横断面不能推断因果的表述约束"),
    ),
    "intervention": (
        ("clinical-study-design-workbench", "对照设计与分配隐藏"),
        ("clinical-research-stats-workbench", "PSM 与亚组分析"),
        ("fig4sci", "差异箱线图与亚组森林图"),
        ("clinical-research-manuscript-writing", "CONSORT 流程图与条目"),
        ("reviewer-response", "预判疗效类文章的常见质疑"),
    ),
    "omics": (
        ("clinical-study-design-workbench", "采样 SOP 与元数据最小集"),
        ("clinical-research-stats-workbench", "多重检验校正与批次效应"),
        ("fig4sci", "火山图、热图、PCoA 的规范"),
        ("evidence-based-writing-guard", "功能预测的局限性表述"),
        ("literature-search", "同类队列的可比性检索"),
    ),
    "tcm_syndrome": (
        ("clinical-research-topic-workbench", "证候客观化的科学问题收敛"),
        ("clinical-study-design-workbench", "辨证一致性（Kappa）的设计"),
        ("clinical-research-stats-workbench", "证候分组的多重比较"),
        ("fig4sci", "证候 × 指标关联热图"),
        ("evidence-based-writing-guard", "中医术语的规范表述"),
    ),
}

#: 数据治理环节必查的文档（路径相对仓库根，测试校验存在性）。
GOVERNANCE_DOCS: tuple[tuple[str, str], ...] = (
    ("docs/arch/中医药统一支撑能力.md", "八域能力与缺口的权威口径"),
)


def _profile_steps(profile: dict[str, Any]) -> list[dict[str, Any]]:
    """第一阶段：数据画像查到了什么。**只报检测到的事实，不猜。**"""
    p = profile or {}
    facts: list[str] = []
    if p.get("rows"):
        facts.append(f"{p['rows']} 行 × {p.get('n_cols', '?')} 列")
    if p.get("n_numeric"):
        facts.append(f"{p['n_numeric']} 个数值列")
    if p.get("n_categorical"):
        facts.append(f"{p['n_categorical']} 个类别列")
    for key, label in (("has_duration", "随访时间列"), ("has_event", "结局事件列"),
                       ("has_group", "分组列"), ("has_binary_label", "二分类结局"),
                       ("has_multiclass_label", "多分类结局"), ("has_date", "日期列")):
        if p.get(key):
            facts.append(label)

    missing = []
    for key, label in (("has_duration", "随访时间"), ("has_event", "结局事件"),
                       ("has_group", "分组标记")):
        if not p.get(key):
            missing.append(label)

    return [{
        "stage": "画像",
        "kind": "profile",
        "id": "profile",
        "label": "数据画像",
        "detail": "、".join(facts) or "仅取得行数与列数",
        "why": "推荐的全部依据来自这一步；改口径（例如指定哪列是结局）会改变后续全部结论",
        "source": "app/advisor.py::build_profile",
        "missing": missing,
    }]


def _score_step(profile: dict[str, Any]) -> list[dict[str, Any]]:
    """第二阶段：拿哪些论文原型打了分，各自多少。"""
    ps = paper_plan.plans(profile)
    if not ps:
        return [{
            "stage": "打分",
            "kind": "score",
            "id": "none",
            "label": "论文路线打分",
            "detail": "没有原型达到可执行阈值",
            "why": "通常缺结局列或分组列；补上后重算",
            "source": "app/paper_plan.py::plans",
        }]
    rows = [f"{x['label']} {x['fit_pct']}%" for x in ps]
    return [{
        "stage": "打分",
        "kind": "score",
        "id": "score",
        "label": f"论文路线打分（{len(ps)} 条）",
        "detail": "；".join(rows),
        "why": "规则打分，不是模型预测；同一条数据两次请求结果完全一致",
        "source": "app/paper_plan.py::_fit_rule",
    }]


def _plan_step(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """第三阶段：选中的路线具体是什么设计、按什么规范写。"""
    return [{
        "stage": "路线",
        "kind": "plan",
        "id": plan["id"],
        "label": plan["label"],
        "detail": f"{plan['design']} · 匹配 {plan['fit_pct']}% · 报告规范 "
                  + "、".join(plan["guidelines"]),
        "why": "、".join(plan.get("why") or []) or "按数据形态匹配",
        "source": f"app/paper_plan.py::ARCHETYPES[{plan['id']}]",
        "gaps": plan.get("gaps") or [],
    }]


def _workflow_steps(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """第四阶段：这条路线要走的每一步。

    只收「分析」与「写作」——出图单独成阶段（``_figure_steps``），
    否则同一张图会在链路里出现两次，用户会以为要出 12 张图。
    """
    out = []
    n = 0
    for s in plan.get("workflow") or []:
        if s["kind"] == "figure":
            continue
        n += 1
        kind_label = {"analysis": "分析任务", "write": "写作"}.get(s["kind"], "步骤")
        out.append({
            "stage": "工作流",
            "kind": s["kind"],
            "id": s["ref"],
            "label": s["label"],
            "detail": f"第 {n} 步 · {kind_label}",
            "why": s.get("why") or "",
            "source": ("app/analysis_registry.py" if s["kind"] == "analysis"
                       else "app/paper_plan.py::_workflow"),
            "order": n,
        })
    return out


def _figure_steps(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """第五阶段：出图用的模板是哪张、在哪个工具里。**图 id 必须真实存在。**"""
    out = []
    for f in plan.get("figures") or []:
        c = chart_catalog.find(f["chart"])
        if not c:
            continue
        out.append({
            "stage": "作图",
            "kind": "figure",
            "id": f["chart"],
            "label": f"{c.get('name', f['chart'])}（{f['chart']}）",
            "detail": f"{f['why']} · 工具 {c.get('tool') or '内置引擎'} · 图库分类 {c.get('cat', '—')}",
            "why": f["why"],
            "source": f"app/chart_catalog.py::CHARTS[{f['chart']}]",
            "entry": c.get("entry") or "",
        })
    return out


def _skill_steps(plan_id: str) -> list[dict[str, Any]]:
    """第六阶段：该查阅哪些技能。目录必须真实存在于 ``skills/``。"""
    out = []
    for name, why in PLAN_SKILLS.get(plan_id, ()):
        out.append({
            "stage": "技能",
            "kind": "skill",
            "id": name,
            "label": name,
            "detail": why,
            "why": why,
            "source": f"skills/{name}/SKILL.md",
        })
    return out


def _governance_steps() -> list[dict[str, Any]]:
    """第七阶段：数据合规口径（有真实患者数据时才会用到的前置关卡）。"""
    return [{
        "stage": "合规",
        "kind": "doc",
        "id": "tcm_capability",
        "label": "数据治理口径",
        "detail": why,
        "why": "涉及真实患者数据前必须核对脱敏与伦理要求",
        "source": path,
    } for path, why in GOVERNANCE_DOCS]


def build(profile: dict[str, Any], plan_id: str | None = None) -> dict[str, Any]:
    """构造完整思维链路。

    ``plan_id`` 为空时取匹配度最高的那条路线——与前端默认展示一致。
    """
    ps = paper_plan.plans(profile)
    if not ps:
        steps = _profile_steps(profile) + _score_step(profile)
        return {
            "ok": True,
            "plan": None,
            "stages": ["画像", "打分"],
            "steps": steps,
            "stats": {"steps": len(steps), "skills": 0, "figures": 0},
            "disclaimer": (
                "这是**确定性溯源**，不是大模型的隐式推理。每条的 source 都指向真实文件或接口，可逐项核对。"
            ),
        }

    plan = next((x for x in ps if x["id"] == plan_id), ps[0])
    steps: list[dict[str, Any]] = []
    steps += _profile_steps(profile)
    steps += _score_step(profile)
    steps += _plan_step(plan)
    steps += _workflow_steps(plan)
    steps += _figure_steps(plan)
    steps += _skill_steps(plan["id"])
    steps += _governance_steps()

    return {
        "ok": True,
        "plan": {
            "id": plan["id"], "label": plan["label"],
            "fit_pct": plan["fit_pct"], "guidelines": plan["guidelines"],
            "journals": plan["journals"],
        },
        "stages": ["画像", "打分", "路线", "工作流", "作图", "技能", "合规"],
        "steps": steps,
        "stats": {
            "steps": len(steps),
            "analyses": sum(1 for s in steps if s["kind"] == "analysis"),
            "figures": sum(1 for s in steps if s["kind"] == "figure"),
            "skills": sum(1 for s in steps if s["kind"] == "skill"),
            "writes": sum(1 for s in steps if s["kind"] == "write"),
        },
        "disclaimer": (
            "这是**确定性溯源**，不是大模型的隐式推理。每条的 source 都指向真实文件或接口，可逐项核对。"
        ),
    }
