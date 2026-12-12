"""方案编排（solutions）：把论文流水线写成声明式规格，逐步执行、断点续跑、留痕。

| 需求 | 入口 |
|------|------|
| 用现成模板起一条流程 | :func:`catalog.build` / :func:`catalog.list_templates` |
| 查 19 条唯一研究设计（由 42 条原方案去重） | :func:`library.list_solutions` / :func:`library.recipe` |
| 把某条设计变成可执行规格 | :func:`library.build` / :func:`library.code` |
| 自己定义步骤 | :class:`SolutionSpec` + :class:`StepSpec` |
| 执行（单步/全部/续跑） | :class:`SolutionRunner` |
| 状态与凭证 | :meth:`SolutionRunner.status` / :meth:`SolutionRunner.report` |

两层的关系：``catalog`` 是**通用模板**（5 个，覆盖常见设计）；
``library`` 是**方案库**（42 条原方案去重为 19 条唯一设计，英文命名、Zkey 系列）。
单/多中心不作为两条方案，而是同一条的 ``centers`` 参数：执行时用 ``center_col`` 切换。
方案层只做编排，算法全在 ``stats`` / ``ml`` / ``radiomics`` / ``dl`` 里。
"""
from __future__ import annotations

from . import catalog, library
from .runner import SolutionRunner
from .spec import SolutionSpec, StepSpec

__all__ = ["SolutionSpec", "StepSpec", "SolutionRunner", "catalog", "library"]
