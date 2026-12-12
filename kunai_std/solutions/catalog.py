"""内置方案目录：把常见研究设计做成"填列名就能跑"的模板。

设计取舍
--------
不照搬成百上千条固定流程——论文设计千变万化，硬编码的方案目录最后一定没人用。
这里只给 **5 个覆盖 80% 场景的骨架**，每个骨架的步骤都调用本库真实存在的函数，
用户只需在 ``vars`` 里填列名（``outcome`` / ``features`` / ``time`` / ``event``），
或者增删步骤。模板是起点，不是牢笼。

| 模板 | 适用 | 步骤 |
|------|------|------|
| ``tabular_binary`` | 表格数据二分类（临床预测模型） | 基线表 → 单/多因素 → 建模 → 可解释性 |
| ``tabular_survival`` | 表格数据生存分析 | 基线表 → KM+Cox → PH 假设 |
| ``radiomics_binary`` | 影像组学二分类（需 images/masks 目录） | 端到端组学流水线 |
| ``radiomics_survival`` | 影像组学 + 生存 | 端到端组学流水线（生存模式） |
| ``tune_binary`` | 已有特征，要比模型/调参 | 网格搜索 → 用最优参数重训 |

用法::

    from kunai_std.solutions import catalog
    spec = catalog.build("tabular_binary", data="data.csv",
                         outcome="label", features=["age", "crp"])
    spec.save("my_plan.solution.json")
    catalog.list_templates()
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .spec import SolutionSpec, StepSpec


def _tabular_binary() -> SolutionSpec:
    return SolutionSpec(
        id="tabular_binary", name="表格数据二分类", task="binary",
        vars={"outcome": "label", "features": ["age", "crp"]},
        meta={"说明": "临床预测模型最常用链路；features 换成自己的变量即可"},
        steps=[
            StepSpec(id="baseline", call="kunai_std.stats.table1", desc="基线表（Table 1）",
                     params={"by": "{outcome}"}),
            StepSpec(id="univariate", call="kunai_std.stats.uni_multivar",
                     desc="单因素+多因素回归（筛变量）",
                     params={"y": "{outcome}", "candidates": "{features}"}),
            StepSpec(id="model", call="kunai_std.ml.train_classifier", desc="训练并评价模型",
                     params={"outcome": "{outcome}", "features": "{features}"},
                     depends_on=["univariate"]),
            StepSpec(id="explain", call="kunai_std.ml.explain_model", desc="置换重要性+系数",
                     params={"outcome": "{outcome}", "features": "{features}"},
                     depends_on=["model"], optional=True),
        ],
    )


def _tabular_survival() -> SolutionSpec:
    return SolutionSpec(
        id="tabular_survival", name="表格数据生存分析", task="survival",
        vars={"time": "duration", "event": "event", "features": ["age", "crp"]},
        meta={"说明": "KM + Log-rank + Cox，随后做 PH 假设检验"},
        steps=[
            StepSpec(id="baseline", call="kunai_std.stats.table1", desc="基线表",
                     params={}),
            StepSpec(id="survival", call="kunai_std.stats.survival_analysis",
                     desc="KM + Log-rank + Cox",
                     params={"time": "{time}", "event": "{event}", "covariates": "{features}"}),
            StepSpec(id="ph_test", call="kunai_std.stats.cox_zph", desc="比例风险假设检验",
                     params={"time": "{time}", "event": "{event}", "xs": "{features}"},
                     depends_on=["survival"], optional=True),
        ],
    )


def _radiomics_binary() -> SolutionSpec:
    return SolutionSpec(
        id="radiomics_binary", name="影像组学二分类", task="binary",
        vars={"root": "data/lung", "outcome": "label"},
        meta={"说明": "root 下需有 images/ 与 masks/；无 mask 先跑 dl seg-train 自动勾画"},
        steps=[
            StepSpec(id="pipeline", call="kunai_std.radiomics.run_pipeline",
                     desc="特征提取→筛选→建模→评价→报告",
                     params={"_as_object": "kunai_std.radiomics.RadiomicsConfig",
                             "root": "{root}", "clinical": "{clinical}",
                             "outcome": "{outcome}", "task": "binary"}),
        ],
    )


def _radiomics_survival() -> SolutionSpec:
    return SolutionSpec(
        id="radiomics_survival", name="影像组学生存分析", task="survival",
        vars={"root": "data/lung", "time": "duration", "event": "event"},
        meta={"说明": "临床表需含 time/event 两列"},
        steps=[
            StepSpec(id="pipeline", call="kunai_std.radiomics.run_pipeline",
                     desc="组学流水线（生存模式：Cox + C-index）",
                     params={"_as_object": "kunai_std.radiomics.RadiomicsConfig",
                             "root": "{root}", "clinical": "{clinical}",
                             "time": "{time}", "event": "{event}", "task": "survival"}),
        ],
    )


def _tune_binary() -> SolutionSpec:
    return SolutionSpec(
        id="tune_binary", name="调参与模型比较", task="binary",
        vars={"outcome": "label", "features": ["age", "crp"]},
        meta={"说明": "先把 grid 换成要比较的模型/参数；CV 结果会全表保留"},
        steps=[
            StepSpec(id="search", call="kunai_std.ml.grid_search", desc="网格搜索（CV AUC）",
                     params={"outcome": "{outcome}", "features": "{features}", "grid": {}}),
            StepSpec(id="final", call="kunai_std.ml.train_classifier",
                     desc="用选定模型做最终训练与评价",
                     params={"outcome": "{outcome}", "features": "{features}",
                             "model": "logit_np"},
                     depends_on=["search"], optional=True),
        ],
    )


#: 模板 id → 构造函数
TEMPLATES = {
    "tabular_binary": _tabular_binary,
    "tabular_survival": _tabular_survival,
    "radiomics_binary": _radiomics_binary,
    "radiomics_survival": _radiomics_survival,
    "tune_binary": _tune_binary,
}


def list_templates() -> pd.DataFrame:
    """列出模板：id / 名称 / 任务类型 / 步骤数 / 说明。"""
    rows = []
    for key, make in TEMPLATES.items():
        spec = make()
        rows.append({"模板": key, "名称": spec.name, "任务": spec.task,
                     "步骤数": len(spec.steps), "说明": spec.meta.get("说明", "")})
    return pd.DataFrame(rows)


def build(template: str, data: str | None = None, solution_id: str | None = None,
          **variables) -> SolutionSpec:
    """按模板生成方案对象，并用给定变量覆盖默认 ``vars``。

    ``build("tabular_binary", data="d.csv", outcome="死亡", features=["年龄", "CRP"])``
    """
    if template not in TEMPLATES:
        raise KeyError(f"没有模板 {template!r}；可用：{sorted(TEMPLATES)}")
    spec = TEMPLATES[template]()
    if data:
        spec.data = data
    spec.vars.update(variables)
    if solution_id:
        spec.id = solution_id
        spec.name = f"{spec.name}（{solution_id}）"
    # radiomics 模板缺 clinical 时给空值，避免渲染时报"变量未定义"
    if template.startswith("radiomics"):
        spec.vars.setdefault("clinical", "")
    return spec


def save_templates(directory: str | Path) -> list[Path]:
    """把全部模板落成 JSON，方便在编辑器里改造后再加载。"""
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for key, make in TEMPLATES.items():
        p = out / f"{key}.solution.json"
        make().save(p)
        paths.append(p)
    return paths
