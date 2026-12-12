"""报告数据模型：同一份结构化 ReportModel 供 HTML 与 Word 两种渲染器消费。

设计要点（与 ``docs/p0-融入-ARCH.md`` §3.1/§7 对齐）：
- 报告固定六段：标题/元信息、方法、结果图、结果表、结论、复现信息；
- 全部为纯数据类，序列化友好，不 import 任何渲染库；
- 表格行以 ``list[list]`` 表示，图片以 ``ReportFigure(path)`` 引用磁盘文件，
  由渲染器决定内嵌（HTML base64）还是直接插入（docx add_picture）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class ReportTable:
    """一张结果表：列名 + 行（每行一个 list，值均为 str/数字等 JSON 安全标量）。"""

    name: str                       # 展示名（中文编号，如「表01_逻辑回归结果」）
    columns: list[str] = field(default_factory=list)
    rows: list[list[Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "columns": list(self.columns),
                "rows": [list(r) for r in self.rows]}


@dataclass
class ReportFigure:
    """一张结果图：磁盘路径 + 图题（中文编号，如「图01_森林图」）。"""

    name: str                       # 展示名（中文编号）
    path: str                       # 磁盘绝对路径（渲染时读取/嵌入）
    caption: str = ""               # 图题说明


@dataclass
class ReportSection:
    """报告的一个段落：标题 + 若干正文段 + 可选表格 + 可选图。"""

    kind: str                       # meta|method|figures|tables|conclusion|reproducibility
    heading: str
    paragraphs: list[str] = field(default_factory=list)
    tables: list[ReportTable] = field(default_factory=list)
    figures: list[ReportFigure] = field(default_factory=list)


@dataclass
class ReportModel:
    """一次分析运行的完整报告模型。"""

    title: str
    meta: dict[str, Any] = field(default_factory=dict)
    sections: list[ReportSection] = field(default_factory=list)
    theme: dict[str, Any] = field(default_factory=dict)

    def section_by_kind(self, kind: str) -> Optional[ReportSection]:
        for section in self.sections:
            if section.kind == kind:
                return section
        return None
