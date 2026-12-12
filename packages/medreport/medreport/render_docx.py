"""Word 报告渲染器：ReportModel → .docx（python-docx，直接从 model 产出，不做 HTML 解析）。

样式取自 model.theme（journal_style profile/colors）：标题字号、正文字号、字体族、
强调色均映射到 python-docx 的 run 属性与 eastAsia 字体（保证中文正常显示）。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .model import ReportModel, ReportSection, ReportTable

# python-docx 为唯一第三方依赖；延迟 import 使 medreport 包在未安装 docx 时也能被
# 正常 import（仅渲染 Word 时报错），避免拖累 env_check / HTML 报告等其它能力。
_DOCX_MODULES = None


def _docx_modules():
    global _DOCX_MODULES
    if _DOCX_MODULES is None:
        try:
            from docx import Document
            from docx.enum.text import WD_ALIGN_PARAGRAPH
            from docx.oxml.ns import qn
            from docx.shared import Pt, RGBColor
        except ImportError as exc:
            raise RuntimeError(
                "缺少 python-docx 依赖，无法生成 Word 报告；请 pip install python-docx"
            ) from exc
        _DOCX_MODULES = (Document, WD_ALIGN_PARAGRAPH, qn, Pt, RGBColor)
    return _DOCX_MODULES


def _hex_to_rgb(color: str):
    _, _, _, _, RGBColor = _docx_modules()
    text = (color or "#274E70").lstrip("#")
    try:
        return RGBColor(int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16))
    except (ValueError, IndexError):
        return RGBColor(0x27, 0x4E, 0x70)


def _set_run_font(run, theme: dict[str, Any], *, size: float, bold: bool = False,
                  color: str | None = None) -> None:
    _, _, qn, Pt, _ = _docx_modules()
    profile = dict(theme.get("profile") or {})
    font_name = str(profile.get("fontFamily", "Microsoft YaHei") or "Microsoft YaHei")
    run.font.name = font_name
    run.font.size = Pt(float(size))
    run.bold = bool(bold)
    if color:
        run.font.color.rgb = _hex_to_rgb(color)
    # 显式设置东亚字体，否则中文会退化为默认字体
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), font_name)


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        if value == int(value):
            return str(int(value))
        return ("%.4f" % value).rstrip("0").rstrip(".")
    return str(value)


class DocxRenderer:
    """把 ReportModel 渲染为 .docx 文件（写入磁盘）。"""

    def render(self, model: ReportModel, path: str | Path) -> str:
        Document, WD_ALIGN_PARAGRAPH, _, _, _ = _docx_modules()
        theme = dict(model.theme or {})
        profile = dict(theme.get("profile") or {})
        base_size = float(profile.get("baseFontSize", 10.5))
        title_size = float(profile.get("titleSize", 13.0))
        colors = list(theme.get("colors") or [])
        accent = colors[0] if colors else "#274E70"

        doc = Document()
        # 全局正文样式
        normal = doc.styles["Normal"]
        normal.font.name = str(profile.get("fontFamily", "Microsoft YaHei"))
        normal.font.size = _docx_pt(base_size)

        # 标题
        title_p = doc.add_heading("", level=0)
        title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = title_p.add_run(model.title)
        _set_run_font(run, theme, size=title_size + 6, bold=True, color=accent)

        # 元信息
        for key, value in model.meta.items():
            p = doc.add_paragraph()
            r1 = p.add_run(f"{key}：")
            _set_run_font(r1, theme, size=base_size - 1, bold=True, color=accent)
            r2 = p.add_run(_cell_text(value))
            _set_run_font(r2, theme, size=base_size - 1)

        for section in model.sections:
            self._render_section(doc, section, theme, base_size, title_size, accent)

        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        doc.save(str(out))
        return str(out)

    def _render_section(self, doc, section: ReportSection, theme: dict[str, Any],
                        base_size: float, title_size: float, accent: str) -> None:
        h = doc.add_heading("", level=1)
        hr = h.add_run(section.heading)
        _set_run_font(hr, theme, size=title_size, bold=True, color=accent)

        for paragraph in section.paragraphs:
            for i, line in enumerate(str(paragraph).split("\n")):
                p = doc.add_paragraph()
                r = p.add_run(line)
                _set_run_font(r, theme, size=base_size, bold=(i == 0))

        for table in section.tables:
            self._render_table(doc, table, theme, base_size, accent)

        for fig in section.figures:
            self._render_figure(doc, fig, theme, base_size)

    def _render_table(self, doc, table: ReportTable, theme: dict[str, Any],
                      base_size: float, accent: str) -> None:
        caption = doc.add_paragraph()
        cr = caption.add_run(table.name)
        _set_run_font(cr, theme, size=base_size - 1, bold=True, color=accent)

        if not table.columns:
            return
        t = doc.add_table(rows=1, cols=len(table.columns))
        t.style = "Light Grid Accent 1"
        hdr = t.rows[0].cells
        for idx, col in enumerate(table.columns):
            hdr[idx].text = ""
            run = hdr[idx].paragraphs[0].add_run(_cell_text(col))
            _set_run_font(run, theme, size=base_size - 1, bold=True, color="#FFFFFF")
        for row in table.rows:
            cells = t.add_row().cells
            for idx in range(len(table.columns)):
                value = row[idx] if idx < len(row) else ""
                cells[idx].text = ""
                run = cells[idx].paragraphs[0].add_run(_cell_text(value))
                _set_run_font(run, theme, size=base_size - 1)
        doc.add_paragraph()

    def _render_figure(self, doc, fig, theme: dict[str, Any], base_size: float) -> None:
        _, WD_ALIGN_PARAGRAPH, _, _, _ = _docx_modules()
        path = Path(fig.path)
        if not path.is_file():
            return
        try:
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run()
            run.add_picture(str(path), width=None)
        except Exception:  # noqa: BLE001 - 单张图插入失败不阻断整份报告
            return
        if fig.caption:
            cap = doc.add_paragraph()
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cr = cap.add_run(f"{fig.name}" + (f" · {fig.caption}" if fig.caption else ""))
            _set_run_font(cr, theme, size=base_size - 1, color=None)


def _docx_pt(size: float):
    _, _, _, Pt, _ = _docx_modules()
    return Pt(float(size))


def render_docx(model: ReportModel, path: str | Path) -> str:
    """便捷入口：等价于 ``DocxRenderer().render(model, path)``。"""
    return DocxRenderer().render(model, path)
