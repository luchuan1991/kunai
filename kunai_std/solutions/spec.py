"""方案编排：把一条论文流水线写成可校验、可续跑、可复现的声明式规格。

为什么需要"方案"这一层
----------------------
一条影像组学论文的流程是固定的：基线表 → 特征筛选 → 建模 → 评价 → 校准 → 列线图。
散在 notebook 里跑，问题有三个：

1. **不知道跑到哪一步**：第 4 步报错，前 3 步的产物在哪、参数是什么，全靠翻日志
2. **改一个参数要全跑**：只想重跑建模，却得从头执行
3. **复现不了**：三个月后审稿人问"当时用了哪个 λ"，没有记录

本模块把流程写成 JSON 规格（:class:`SolutionSpec`），由 :class:`~.runner.SolutionRunner`
执行。每个步骤只声明**调用哪个函数、传什么参数**，算法本体仍在各能力线里，
所以方案层不会长成第二套实现。

规格文件长这样::

    {
      "id": "rad-binary-01",
      "name": "影像组学二分类",
      "task": "binary",
      "data": "features.csv",
      "vars": {"outcome": "label", "features": ["f1", "f2"]},
      "steps": [
        {"id": "table1", "call": "kunai_std.stats.table1",
         "params": {"by": "{outcome}"}, "desc": "基线表"},
        {"id": "model", "call": "kunai_std.ml.train_classifier",
         "params": {"outcome": "{outcome}", "features": "{features}"},
         "depends_on": ["table1"]}
      ]
    }

``params`` 里 ``{name}`` 会被 ``vars`` 替换；列名改变时只改 ``vars``，不用动步骤。
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

#: 任务类型 → 该任务必须提供的变量（缺了就不该开始跑）
TASK_REQUIRED_VARS: dict[str, tuple[str, ...]] = {
    "binary": ("outcome",),
    "multiclass": ("outcome",),
    "regression": ("outcome",),
    "survival": ("time", "event"),
    "segmentation": (),
    "unsupervised": (),
    "descriptive": (),
}


@dataclass
class StepSpec:
    """一个步骤：调用某个函数，参数可引用变量。"""

    id: str
    call: str
    params: dict[str, Any] = field(default_factory=dict)
    depends_on: list[str] = field(default_factory=list)
    optional: bool = False
    desc: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> StepSpec:
        return cls(
            id=str(d["id"]),
            call=str(d["call"]),
            params=dict(d.get("params") or {}),
            depends_on=list(d.get("depends_on") or []),
            optional=bool(d.get("optional", False)),
            desc=str(d.get("desc", "")),
        )


@dataclass
class SolutionSpec:
    """一条完整方案。``steps`` 的顺序即默认执行顺序（也支持依赖拓扑序）。"""

    id: str
    name: str
    steps: list[StepSpec]
    task: str = "binary"
    data: str | None = None
    vars: dict[str, Any] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)

    # -- 序列化 -----------------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "id": self.id, "name": self.name, "task": self.task,
            "data": self.data, "vars": self.vars, "meta": self.meta,
            "steps": [asdict(s) for s in self.steps],
        }

    def save(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return p

    @classmethod
    def from_dict(cls, d: dict) -> SolutionSpec:
        steps = [StepSpec.from_dict(s) for s in d.get("steps") or []]
        spec = cls(
            id=str(d["id"]), name=str(d.get("name") or d["id"]), steps=steps,
            task=str(d.get("task", "binary")), data=d.get("data"),
            vars=dict(d.get("vars") or {}), meta=dict(d.get("meta") or {}),
        )
        return spec

    @classmethod
    def load(cls, path: str | Path) -> SolutionSpec:
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    # -- 校验 -------------------------------------------------------------
    def validate(self) -> list[str]:
        """返回问题清单（空表示可执行）。只报"必然出错"的问题，不挑剔风格。"""
        problems: list[str] = []
        if not self.steps:
            problems.append("没有任何步骤")
        ids = [s.id for s in self.steps]
        dup = {i for i in ids if ids.count(i) > 1}
        if dup:
            problems.append(f"步骤 id 重复：{sorted(dup)}")
        for s in self.steps:
            if "." not in s.call:
                problems.append(f"步骤 {s.id}: call 必须是点路径（如 kunai_std.stats.table1）")
            for dep in s.depends_on:
                if dep not in ids:
                    problems.append(f"步骤 {s.id}: 依赖的 {dep} 不存在")
        missing = [v for v in TASK_REQUIRED_VARS.get(self.task, ()) if v not in self.vars]
        if missing:
            problems.append(f"任务 {self.task} 缺少变量：{missing}")
        try:
            self.topo_order()
        except ValueError as exc:
            problems.append(str(exc))
        return problems

    def topo_order(self) -> list[StepSpec]:
        """按依赖拓扑排序；有环则抛错（有环的流程永远跑不完）。"""
        by_id = {s.id: s for s in self.steps}
        done: set[str] = set()
        order: list[StepSpec] = []
        visiting: set[str] = set()

        def visit(sid: str) -> None:
            if sid in done:
                return
            if sid in visiting:
                raise ValueError(f"步骤依赖成环：{sid}")
            visiting.add(sid)
            for dep in by_id[sid].depends_on:
                if dep in by_id:
                    visit(dep)
            visiting.discard(sid)
            done.add(sid)
            order.append(by_id[sid])

        for s in self.steps:
            visit(s.id)
        return order

    def step(self, step_id: str) -> StepSpec:
        for s in self.steps:
            if s.id == step_id:
                return s
        raise KeyError(f"没有步骤 {step_id!r}；可用：{[s.id for s in self.steps]}")

    # -- 变量渲染 ---------------------------------------------------------
    def render(self, value: Any) -> Any:
        """把 ``"{outcome}"`` 替换成 ``vars["outcome"]``；整值占位时保留原类型。"""
        if isinstance(value, str):
            if value.startswith("{") and value.endswith("}") and value.count("{") == 1:
                key = value[1:-1]
                if key not in self.vars:
                    raise KeyError(f"变量 {key!r} 未定义（vars 里只有 {sorted(self.vars)}）")
                return self.vars[key]
            out = value
            for k, v in self.vars.items():
                out = out.replace("{" + k + "}", str(v))
            return out
        if isinstance(value, list):
            return [self.render(v) for v in value]
        if isinstance(value, dict):
            return {k: self.render(v) for k, v in value.items()}
        return value
