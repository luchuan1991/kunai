"""R 模板注册表：五个常用图族的可运行模板 + 版式脚手架。

模板是一等资产（随包分发），不是文档里的代码片段——这样 `fig4sci-rmd new` 能直接
落地成可改数据的脚本，而 `fig4sci-rmd doctor` 能对它们逐个做语法检查。
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

ASSET_DIR = Path(__file__).resolve().parent / "r_assets"

#: 版式脚手架：色板、theme_fig4sci()、save_pub()、read_input()
SCAFFOLD = ASSET_DIR / "scaffold.R"


@dataclass(frozen=True)
class Template:
    """一个 R 模板的元信息。"""

    family: str
    filename: str
    title: str
    csv_columns: str
    requires: tuple[str, ...] = ("ggplot2",)
    width_mm: int = 89
    height_mm: int = 70
    note: str = ""


#: 家族名（小写）→ 模板。别名见 ALIASES
TEMPLATES: dict[str, Template] = {
    "grouped_bar": Template(
        family="grouped_bar",
        filename="grouped_bar.R",
        title="分组柱状图（可带误差线）",
        csv_columns="category, group, value[, sd]",
        width_mm=89,
        height_mm=70,
    ),
    "trend": Template(
        family="trend",
        filename="trend.R",
        title="多序列趋势折线（可带 uncertainty ribbon）",
        csv_columns="x, series, y[, sd]",
        width_mm=89,
        height_mm=70,
    ),
    "heatmap": Template(
        family="heatmap",
        filename="heatmap.R",
        title="热图（geom_tile，可注数值）",
        csv_columns="row, col, value[, label]",
        width_mm=89,
        height_mm=80,
        note="富注释/行列聚类热图改用 ComplexHeatmap，见 references/r-workflow.md",
    ),
    "forest": Template(
        family="forest",
        filename="forest.R",
        title="森林图（HR/OR/β + 95% CI）",
        csv_columns="label, estimate, ci_low, ci_high",
        width_mm=89,
        height_mm=60,
    ),
    "box": Template(
        family="box",
        filename="box.R",
        title="分组箱线图（叠加原始点）",
        csv_columns="group, value",
        width_mm=89,
        height_mm=70,
    ),
}

#: 中英文别名，方便直接说"画个森林图"
ALIASES: dict[str, str] = {
    "bar": "grouped_bar",
    "bars": "grouped_bar",
    "grouped": "grouped_bar",
    "柱状": "grouped_bar",
    "柱状图": "grouped_bar",
    "line": "trend",
    "lines": "trend",
    "折线": "trend",
    "趋势": "trend",
    "heat": "heatmap",
    "热图": "heatmap",
    "forestplot": "forest",
    "森林": "forest",
    "森林图": "forest",
    "boxplot": "box",
    "箱线": "box",
    "箱线图": "box",
}


def list_templates() -> list[Template]:
    """按固定顺序返回全部模板。"""
    return list(TEMPLATES.values())


def resolve(family: str) -> Template:
    """把用户输入（含别名、大小写、去空格）解析成模板。"""
    key = family.strip().lower().replace("-", "_").replace(" ", "_")
    key = ALIASES.get(key, key)
    if key not in TEMPLATES:
        available = ", ".join(TEMPLATES)
        raise KeyError(f"没有模板 {family!r}；可用：{available}")
    return TEMPLATES[key]


def asset_path(family: str) -> Path:
    """返回模板文件路径（不改动包内文件）。"""
    path = ASSET_DIR / resolve(family).filename
    if not path.is_file():
        raise FileNotFoundError(f"模板文件缺失：{path}")
    return path


def materialize(family: str, target_dir: str | Path) -> list[Path]:
    """把脚手架 + 指定模板复制到目标目录，返回被写入的文件路径。

    复制而非引用包内路径：用户改数据、调版式都在自己目录里进行，
    包升级不会覆盖他们的改动。
    """
    template = resolve(family)
    out = Path(target_dir).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []
    for source in (SCAFFOLD, ASSET_DIR / template.filename):
        if not source.is_file():
            raise FileNotFoundError(f"资产缺失：{source}")
        destination = out / source.name
        shutil.copy2(source, destination)
        written.append(destination)
    return written


def missing_assets() -> list[str]:
    """列出缺失的 R 资产，供 doctor 自检。"""
    expected = [SCAFFOLD, *(ASSET_DIR / tpl.filename for tpl in TEMPLATES.values())]
    return [path.name for path in expected if not path.is_file()]
