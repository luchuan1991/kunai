"""零依赖 .docx 三线表写出（不装 python-docx，内网也能用）。

只实现三线表需要的最小 OOXML 子集
--------------------------------
* 表格上下框线 1.5 pt、表头下框线 0.75 pt、无竖线
* 表头跨页重复（``tblHeader``）、单元格垂直居中
* 中文字体宋体 + 西文 Times New Roman，字号可控
* 表题在表上方居左加粗，表注在表下方小一号

刻意不支持的功能：合并单元格、图片、页眉页脚——三线表用不到，加了只会引入 bug。
"""
from __future__ import annotations

import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

_A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

_CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
</Types>"""

_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

_DOC_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""

_STYLES = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="{_W_NS}">
<w:docDefaults><w:rPrDefault><w:rPr>
<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="宋体"/>
<w:sz w:val="21"/><w:szCs w:val="21"/>
</w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr><w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/></w:pPr></w:pPrDefault>
</w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
</w:styles>"""


def _run(text: str, bold: bool = False, size_half_pt: int = 21) -> str:
    b = "<w:b/>" if bold else ""
    return (
        "<w:r><w:rPr>" + b + f'<w:sz w:val="{size_half_pt}"/><w:szCs w:val="{size_half_pt}"/>'
        "</w:rPr>"
        f'<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'
    )


def _para(text: str, bold: bool = False, align: str = "left", size_half_pt: int = 21,
          space_after: int = 0) -> str:
    return (
        f'<w:p><w:pPr><w:jc w:val="{align}"/>'
        f'<w:spacing w:before="0" w:after="{space_after}" w:line="240" w:lineRule="auto"/>'
        "</w:pPr>" + _run(text, bold, size_half_pt) + "</w:p>"
    )


def _cell(text: str, width: int, align: str = "center", bold: bool = False,
          bottom: int = 0, size_half_pt: int = 21) -> str:
    borders = ""
    if bottom:
        borders = (
            "<w:tcBorders>"
            f'<w:bottom w:val="single" w:sz="{bottom}" w:space="0" w:color="000000"/>'
            "</w:tcBorders>"
        )
    return (
        "<w:tc><w:tcPr>"
        f'<w:tcW w:w="{width}" w:type="dxa"/>' + borders +
        '<w:vAlign w:val="center"/>'
        '<w:tcMar><w:top w:w="30" w:type="dxa"/><w:bottom w:w="30" w:type="dxa"/>'
        '<w:left w:w="60" w:type="dxa"/><w:right w:w="60" w:type="dxa"/></w:tcMar>'
        "</w:tcPr>"
        f'<w:p><w:pPr><w:jc w:val="{align}"/><w:spacing w:before="0" w:after="0" '
        'w:line="240" w:lineRule="auto"/></w:pPr>'
        + _run(str(text), bold, size_half_pt) + "</w:p></w:tc>"
    )


def _char_width(v: str) -> int:
    """估算显示宽度：中文/全角按 2，其余按 1。"""
    return sum(2 if ord(ch) > 127 else 1 for ch in str(v))


def _column_widths(rows: list[list[str]], total: int = 8300) -> list[int]:
    ncol = max(len(r) for r in rows)
    raw = [1] * ncol
    for r in rows:
        for j in range(ncol):
            v = r[j] if j < len(r) else ""
            raw[j] = max(raw[j], min(_char_width(v), 40))
    # 首列稍宽（变量名），其余按内容长度分配
    raw[0] = max(raw[0], 8)
    s = sum(raw)
    widths = [max(700, int(total * r / s)) for r in raw]
    scale = total / sum(widths)
    return [int(w * scale) for w in widths]


def write_docx_table(
    path: str | Path,
    rows: list[list[str]],
    title: str | None = None,
    note: str | None = None,
    font_size_pt: float = 10.5,
    first_col_align: str = "left",
) -> Path:
    """把二维文本写成三线表 .docx。

    ``rows`` 第一行视为表头；空字符串单元格照常保留（三线表的缩进层次靠它）。
    """
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        raise ValueError("表格内容为空")
    ncol = max(len(r) for r in rows)
    norm = [[str(c) if c is not None else "" for c in r] + [""] * (ncol - len(r)) for r in rows]
    widths = _column_widths(norm)
    size = int(round(font_size_pt * 2))

    body: list[str] = []
    if title:
        body.append(_para(title, bold=True, align="left", size_half_pt=size + 1, space_after=60))

    border = (
        "<w:tblBorders>"
        '<w:top w:val="single" w:sz="12" w:space="0" w:color="000000"/>'
        '<w:bottom w:val="single" w:sz="12" w:space="0" w:color="000000"/>'
        '<w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        "</w:tblBorders>"
    )
    body.append(
        "<w:tbl><w:tblPr>"
        '<w:tblW w:w="0" w:type="auto"/><w:jc w:val="center"/>'
        '<w:tblLayout w:type="fixed"/>' + border +
        '<w:tblCellMar><w:top w:w="30" w:type="dxa"/><w:bottom w:w="30" w:type="dxa"/>'
        "</w:tblCellMar></w:tblPr><w:tblGrid>"
        + "".join(f'<w:gridCol w:w="{w}"/>' for w in widths)
        + "</w:tblGrid>"
    )

    for i, r in enumerate(norm):
        header = i == 0
        trpr = "<w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>" if header else "<w:trPr><w:cantSplit/></w:trPr>"
        cells = []
        for j, val in enumerate(r):
            align = first_col_align if j == 0 else "center"
            cells.append(
                _cell(val, widths[j], align=align, bold=header,
                      bottom=6 if header else 0, size_half_pt=size)
            )
        body.append(f"<w:tr>{trpr}" + "".join(cells) + "</w:tr>")
    body.append("</w:tbl>")

    if note:
        body.append(_para(note, align="left", size_half_pt=max(16, size - 2), space_after=0))

    sect = (
        "<w:sectPr>"
        '<w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1440" w:right="1134" w:bottom="1440" w:left="1134" '
        'w:header="851" w:footer="992" w:gutter="0"/>'
        "</w:sectPr>"
    )
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{_W_NS}"><w:body>' + "".join(body) + sect + "</w:body></w:document>"
    )

    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _CONTENT_TYPES)
        z.writestr("_rels/.rels", _RELS)
        z.writestr("word/_rels/document.xml.rels", _DOC_RELS)
        z.writestr("word/styles.xml", _STYLES)
        z.writestr("word/document.xml", document)
    return p
