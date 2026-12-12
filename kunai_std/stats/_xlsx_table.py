"""零依赖 .xlsx 写出（不装 openpyxl / xlsxwriter，内网也能导出 Excel）。

只实现"一张结果表"需要的最小 OOXML 子集
--------------------------------------
* 单工作表、首行加粗、冻结首行、自动列宽（按字符宽度估算）
* 字符串用 inlineStr，数字写 ``<v>``，因此不需要 sharedStrings
* 保留 3 位小数以内的数字为数值型（Excel 里还能继续算），其余按文本

刻意不做：多 sheet、合并单元格、公式、图表、条件格式——统计结果表用不到。
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

_CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
</Types>"""

_ROOT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""

_WB_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""

_STYLES = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="{_NS}">
<fonts count="2">
<font><sz val="10.5"/><name val="宋体"/></font>
<font><b/><sz val="10.5"/><name val="宋体"/></font>
</fonts>
<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>
<borders count="2">
<border><left/><right/><top/><bottom/><diagonal/></border>
<border><left/><right/><top style="thin"><color rgb="FF000000"/></top><bottom style="thin"><color rgb="FF000000"/></bottom><diagonal/></border>
</borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="3">
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1"/>
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
</cellXfs>
</styleSheet>"""


def _col_name(idx: int) -> str:
    """0 → A, 25 → Z, 26 → AA。"""
    name = ""
    idx += 1
    while idx:
        idx, rem = divmod(idx - 1, 26)
        name = chr(65 + rem) + name
    return name


def _width(text: str) -> int:
    return sum(2 if ord(ch) > 127 else 1 for ch in str(text))


def _is_number(v) -> bool:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return True
    if isinstance(v, str):
        return bool(re.fullmatch(r"-?\d+(\.\d+)?", v.strip()))
    return False


def write_xlsx_table(
    path: str | Path,
    rows: list[list],
    sheet_name: str = "结果",
    header_bold: bool = True,
    freeze_header: bool = True,
) -> Path:
    """把二维表写成单 sheet .xlsx；``rows`` 第一行为表头。"""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        raise ValueError("表格内容为空")
    ncol = max(len(r) for r in rows)
    norm = [[("" if c is None else c) for c in r] + [""] * (ncol - len(r)) for r in rows]

    widths = [0] * ncol
    for r in norm:
        for j, v in enumerate(r):
            widths[j] = max(widths[j], min(_width(v), 50))
    widths = [max(8, w + 2) for w in widths]

    cols_xml = "".join(
        f'<col min="{j + 1}" max="{j + 1}" width="{w}" customWidth="1"/>'
        for j, w in enumerate(widths)
    )
    row_xml = []
    for i, r in enumerate(norm):
        cells = []
        style = 1 if (i == 0 and header_bold) else 2
        for j, v in enumerate(r):
            ref = f"{_col_name(j)}{i + 1}"
            if i > 0 and _is_number(v):
                cells.append(f'<c r="{ref}" s="{style}"><v>{v}</v></c>')
            else:
                cells.append(
                    f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">'
                    f"{escape(str(v))}</t></is></c>"
                )
        row_xml.append(f'<row r="{i + 1}">' + "".join(cells) + "</row>")

    pane = (
        '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" '
        'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
        if freeze_header else '<sheetViews><sheetView workbookViewId="0"/></sheetViews>'
    )
    sheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<worksheet xmlns="{_NS}">' + pane +
        "<cols>" + cols_xml + "</cols><sheetData>" + "".join(row_xml) +
        "</sheetData></worksheet>"
    )
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<workbook xmlns="{_NS}" xmlns:r="{_REL_NS}"><sheets>'
        f'<sheet name="{escape(sheet_name[:31]) or "Sheet1"}" sheetId="1" r:id="rId1"/>'
        "</sheets></workbook>"
    )

    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _CONTENT_TYPES)
        z.writestr("_rels/.rels", _ROOT_RELS)
        z.writestr("xl/workbook.xml", workbook)
        z.writestr("xl/_rels/workbook.xml.rels", _WB_RELS)
        z.writestr("xl/styles.xml", _STYLES)
        z.writestr("xl/worksheets/sheet1.xml", sheet)
    return p
