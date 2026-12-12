"""A real three-line table (三线表) in Word.

python-docx exposes no border API, and its built-in table styles are all wrong
for a journal: ``Table Grid`` draws every gridline, and ``Light Shading Accent 1``
(which this project's existing report exporter uses) adds vertical rules and cell
shading. A three-line table has exactly three horizontal rules and nothing else:

    ===========================================   <- top rule,    1.5 pt
     Characteristic   Group A   Group B    P
    -------------------------------------------   <- header rule, 0.75 pt
     Age              ...       ...        ...
     Sex              ...       ...        ...
    ===========================================   <- bottom rule, 1.5 pt

So this module writes the OOXML directly. Border widths are given in eighths of
a point (``w:sz``), hence sz=12 for 1.5 pt and sz=6 for 0.75 pt.

Chinese and Western text need separate font declarations in Word: ``w:ascii``
governs Latin glyphs and ``w:eastAsia`` governs CJK glyphs. Setting only
``run.font.name`` leaves Chinese characters rendering in whatever the theme
picks, which is why mixed-language tables so often come out looking wrong.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

from .errors import StatsInputError


# Border weights in eighths of a point.
TOP_RULE_SZ = 12       # 1.5 pt
HEADER_RULE_SZ = 6     # 0.75 pt
BOTTOM_RULE_SZ = 12    # 1.5 pt

DEFAULT_LATIN_FONT = "Times New Roman"
DEFAULT_EASTASIA_FONT = "宋体"
DEFAULT_FONT_SIZE = 9.0
DEFAULT_TITLE_SIZE = 10.5

ALIGNMENT_MAP = {
    "left": WD_ALIGN_PARAGRAPH.LEFT,
    "center": WD_ALIGN_PARAGRAPH.CENTER,
    "right": WD_ALIGN_PARAGRAPH.RIGHT,
}


def _border_element(tag: str, style: str, size: int) -> OxmlElement:
    element = OxmlElement(tag)
    element.set(qn("w:val"), style)
    element.set(qn("w:sz"), str(size))
    element.set(qn("w:space"), "0")
    element.set(qn("w:color"), "000000")
    return element


def _apply_three_line_frame(table) -> None:
    """Top and bottom rules on the table; every other border explicitly off."""

    tblPr = table._tbl.tblPr
    for existing in tblPr.findall(qn("w:tblBorders")):
        tblPr.remove(existing)

    borders = OxmlElement("w:tblBorders")
    borders.append(_border_element("w:top", "single", TOP_RULE_SZ))
    borders.append(_border_element("w:left", "none", 0))
    borders.append(_border_element("w:bottom", "single", BOTTOM_RULE_SZ))
    borders.append(_border_element("w:right", "none", 0))
    borders.append(_border_element("w:insideH", "none", 0))
    borders.append(_border_element("w:insideV", "none", 0))
    tblPr.append(borders)


def _apply_header_rule(row) -> None:
    """The 0.75 pt rule under the header, drawn cell by cell."""

    for cell in row.cells:
        tcPr = cell._tc.get_or_add_tcPr()
        for existing in tcPr.findall(qn("w:tcBorders")):
            tcPr.remove(existing)
        borders = OxmlElement("w:tcBorders")
        borders.append(_border_element("w:bottom", "single", HEADER_RULE_SZ))
        tcPr.append(borders)


def _repeat_header_across_pages(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    header = OxmlElement("w:tblHeader")
    header.set(qn("w:val"), "true")
    trPr.append(header)


def _clear_shading(cell) -> None:
    """Kill any inherited cell fill — journals want a white table."""

    tcPr = cell._tc.get_or_add_tcPr()
    for existing in tcPr.findall(qn("w:shd")):
        tcPr.remove(existing)
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), "FFFFFF")
    tcPr.append(shading)


def _style_run(
    run,
    latin_font: str,
    eastasia_font: str,
    size: float,
    bold: bool,
    italic: bool = False,
) -> None:
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    run.font.name = latin_font
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    rFonts.set(qn("w:ascii"), latin_font)
    rFonts.set(qn("w:hAnsi"), latin_font)
    rFonts.set(qn("w:cs"), latin_font)
    # Without this, Word renders CJK glyphs in the theme's default East Asian font.
    rFonts.set(qn("w:eastAsia"), eastasia_font)


def _write_cell(
    cell,
    text: str,
    align: str,
    latin_font: str,
    eastasia_font: str,
    size: float,
    bold: bool = False,
    indent_level: int = 0,
) -> None:
    _clear_shading(cell)
    cell.text = ""
    paragraph = cell.paragraphs[0]
    paragraph.alignment = ALIGNMENT_MAP.get(align, WD_ALIGN_PARAGRAPH.LEFT)

    paragraph_format = paragraph.paragraph_format
    paragraph_format.space_before = Pt(1.5)
    paragraph_format.space_after = Pt(1.5)
    paragraph_format.line_spacing = 1.0
    if indent_level > 0:
        # Categorical levels sit indented under their parent variable.
        paragraph_format.left_indent = Pt(12.0 * indent_level)

    run = paragraph.add_run(str(text if text is not None else ""))
    _style_run(run, latin_font, eastasia_font, size, bold)


def render_three_line_table(
    document: Document,
    spec: Dict[str, object],
    latin_font: str = DEFAULT_LATIN_FONT,
    eastasia_font: str = DEFAULT_EASTASIA_FONT,
    font_size: float = DEFAULT_FONT_SIZE,
    title_size: float = DEFAULT_TITLE_SIZE,
    bold_header: bool = True,
) -> None:
    """Append one three-line table (title + table + footnotes) to a document."""

    columns = spec.get("columns") or []
    rows = spec.get("rows") or []
    if not columns:
        raise StatsInputError("三线表缺少列定义。")

    # ---- title ---------------------------------------------------------------------
    title_text = str(spec.get("title", "") or "")
    if title_text:
        title = document.add_paragraph()
        title.alignment = WD_ALIGN_PARAGRAPH.LEFT
        title.paragraph_format.space_before = Pt(6)
        title.paragraph_format.space_after = Pt(3)
        _style_run(
            title.add_run(title_text), latin_font, eastasia_font, title_size, bold=True
        )

    # ---- table ---------------------------------------------------------------------
    table = document.add_table(rows=1, cols=len(columns))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    # Any inherited style would re-introduce gridlines or shading.
    try:
        table.style = document.styles["Table Normal"]
    except KeyError:
        pass

    _apply_three_line_frame(table)

    header_row = table.rows[0]
    for index, column in enumerate(columns):
        _write_cell(
            header_row.cells[index],
            str(column.get("label", "")),
            "center" if index > 0 else str(column.get("align", "left")),
            latin_font,
            eastasia_font,
            font_size,
            bold=bold_header,
        )
    _apply_header_rule(header_row)
    _repeat_header_across_pages(header_row)

    for row_spec in rows:
        cells_map = row_spec.get("cells", {})
        indent = int(row_spec.get("indent", 0) or 0)
        bold = bool(row_spec.get("bold", False))
        row = table.add_row()
        for index, column in enumerate(columns):
            key = str(column.get("key", ""))
            value = cells_map.get(key, "") if isinstance(cells_map, dict) else ""
            _write_cell(
                row.cells[index],
                "" if value is None else str(value),
                str(column.get("align", "left")),
                latin_font,
                eastasia_font,
                font_size,
                bold=bold,
                indent_level=indent if index == 0 else 0,
            )

    # ---- footnotes -------------------------------------------------------------------
    for note in spec.get("footnotes") or []:
        if not str(note).strip():
            continue
        paragraph = document.add_paragraph()
        paragraph.paragraph_format.space_before = Pt(1)
        paragraph.paragraph_format.space_after = Pt(1)
        _style_run(
            paragraph.add_run(str(note)),
            latin_font,
            eastasia_font,
            max(7.5, font_size - 1.0),
            bold=False,
        )

    document.add_paragraph()


def export_three_line_tables(
    output_path: object,
    specs: List[Dict[str, object]],
    document_title: str = "",
    latin_font: str = DEFAULT_LATIN_FONT,
    eastasia_font: str = DEFAULT_EASTASIA_FONT,
    font_size: float = DEFAULT_FONT_SIZE,
    bold_header: bool = True,
) -> Path:
    """Write one or more three-line tables into a single .docx."""

    if not specs:
        raise StatsInputError("没有可导出的表格。")

    path = Path(str(output_path))
    path.parent.mkdir(parents=True, exist_ok=True)

    document = Document()
    if document_title:
        heading = document.add_paragraph()
        heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _style_run(
            heading.add_run(document_title),
            latin_font,
            eastasia_font,
            14.0,
            bold=True,
        )

    for spec in specs:
        render_three_line_table(
            document,
            spec,
            latin_font=latin_font,
            eastasia_font=eastasia_font,
            font_size=font_size,
            bold_header=bold_header,
        )

    document.save(str(path))
    return path


def describe_border_geometry() -> Dict[str, object]:
    """Exposed so the test suite can assert the rules are the widths we claim."""

    return {
        "topRulePt": TOP_RULE_SZ / 8.0,
        "headerRulePt": HEADER_RULE_SZ / 8.0,
        "bottomRulePt": BOTTOM_RULE_SZ / 8.0,
        "verticalRules": False,
        "shading": False,
    }


__all__ = [
    "describe_border_geometry",
    "export_three_line_tables",
    "render_three_line_table",
]
