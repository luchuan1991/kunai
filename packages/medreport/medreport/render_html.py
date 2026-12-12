"""HTML 报告渲染器：ReportModel → 单文件 HTML 字符串（纯字符串模板，零新依赖）。

图片以 base64 内嵌，保证导出的 report.html 可离线独立打开。CSS 变量取自
model.theme（journal_style profile/colors），六段结构与 ReportModel.sections 一一对应。
"""

from __future__ import annotations

import base64
import html as _html
from pathlib import Path
from typing import Any, Optional

from .model import ReportModel, ReportSection, ReportTable


def _esc(value: Any) -> str:
    return _html.escape("" if value is None else str(value))


def _theme_css(theme: dict[str, Any]) -> str:
    profile = dict(theme.get("profile") or {})
    colors = list(theme.get("colors") or [])
    accent = colors[0] if colors else "#274E70"
    secondary = colors[1] if len(colors) > 1 else "#5F8FAF"
    font_family = str(profile.get("fontFamily", "Arial") or "Arial")
    fallbacks = profile.get("fallbackFonts", [])
    if not isinstance(fallbacks, list):
        fallbacks = []
    base_size = float(profile.get("baseFontSize", 10.5))
    title_size = float(profile.get("titleSize", 13.0))
    ink = str(profile.get("ink", "#202728"))
    muted = str(profile.get("muted", "#6D7574"))
    background = str(profile.get("background", "#FFFFFF"))
    font_stack = ", ".join([font_family] + [str(f) for f in fallbacks] + ["sans-serif"])
    return f"""
:root{{
  --rp-font:{font_stack};
  --rp-base:{base_size}pt;
  --rp-title:{title_size}pt;
  --rp-ink:{ink};
  --rp-muted:{muted};
  --rp-bg:{background};
  --rp-accent:{accent};
  --rp-accent2:{secondary};
  --rp-line:#D9DEDB;
}}"""


def _image_to_data_uri(path: str) -> str:
    p = Path(path)
    if not p.is_file():
        return ""
    ext = p.suffix.lower().lstrip(".") or "png"
    mime = "jpeg" if ext in ("jpg", "jpeg") else (ext if ext in ("png", "gif", "svg", "webp") else "png")
    data = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:image/{mime};base64,{data}"


def _render_table(table: ReportTable) -> str:
    head = "".join(f"<th>{_esc(c)}</th>" for c in table.columns)
    body_rows = []
    for row in table.rows:
        cells = "".join(f"<td>{_esc(c)}</td>" for c in row)
        body_rows.append(f"<tr>{cells}</tr>")
    return (f'<div class="rp-caption">{_esc(table.name)}</div>'
            f'<table class="rp-table"><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(body_rows)}</tbody></table>')


def _render_figure(fig, index: int) -> str:
    uri = _image_to_data_uri(fig.path)
    if not uri:
        return ""
    caption = _esc(fig.caption) if fig.caption else ""
    return (f'<figure class="rp-figure"><img src="{uri}" alt="{_esc(fig.name)}">'
            f'<figcaption>图{index:02d} {caption}</figcaption></figure>')


def _render_section(section: ReportSection) -> str:
    paragraphs = "".join(
        f"<p>{_esc(p).replace(chr(10), '<br>')}</p>" for p in section.paragraphs
    )
    tables = "".join(_render_table(t) for t in section.tables)
    figures = "".join(_render_figure(f, i) for i, f in enumerate(section.figures, start=1))
    return (f'<section class="rp-section"><h2>{_esc(section.heading)}</h2>'
            f'{paragraphs}{tables}{figures}</section>')


class HtmlRenderer:
    """把 ReportModel 渲染为单文件 HTML 字符串。"""

    def render(self, model: ReportModel) -> str:
        css = _theme_css(model.theme)
        meta_rows = "".join(
            f'<div class="rp-meta-row"><span>{_esc(k)}</span><b>{_esc(v)}</b></div>'
            for k, v in model.meta.items()
        )
        sections = "".join(_render_section(s) for s in model.sections)
        return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(model.title)}</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:var(--rp-font);font-size:var(--rp-base);color:var(--rp-ink);background:#f4f6f8;line-height:1.7}}
{css}
.rp-page{{max-width:900px;margin:24px auto;background:var(--rp-bg);border-radius:10px;box-shadow:0 2px 16px rgba(0,0,0,.08);overflow:hidden}}
.rp-head{{padding:28px 36px;border-bottom:4px solid var(--rp-accent);background:linear-gradient(135deg,var(--rp-accent),var(--rp-accent2));color:#fff}}
.rp-head h1{{font-size:calc(var(--rp-title) + 6pt);font-weight:700;letter-spacing:.5px}}
.rp-meta{{display:flex;flex-wrap:wrap;gap:14px 28px;margin-top:16px;font-size:calc(var(--rp-base) - 1pt)}}
.rp-meta-row span{{opacity:.75;margin-right:6px}}
.rp-meta-row b{{font-weight:600}}
.rp-body{{padding:12px 36px 36px}}
.rp-section{{margin:22px 0}}
.rp-section h2{{font-size:var(--rp-title);color:var(--rp-accent);margin-bottom:12px;padding-left:10px;border-left:4px solid var(--rp-accent2)}}
.rp-section p{{margin:6px 0;white-space:pre-line}}
.rp-caption{{font-size:calc(var(--rp-base) - 1pt);color:var(--rp-muted);margin:10px 0 4px;font-weight:600}}
.rp-table{{width:100%;border-collapse:collapse;font-size:calc(var(--rp-base) - 1.5pt);margin-bottom:14px}}
.rp-table th,.rp-table td{{border:1px solid var(--rp-line);padding:6px 8px;text-align:left;vertical-align:top}}
.rp-table th{{background:var(--rp-accent);color:#fff;font-weight:600}}
.rp-table tbody tr:nth-child(even){{background:#f7f9fa}}
.rp-figure{{margin:16px 0}}
.rp-figure img{{max-width:100%;border:1px solid var(--rp-line);border-radius:8px}}
.rp-figure figcaption{{font-size:calc(var(--rp-base) - 1pt);color:var(--rp-muted);margin-top:6px;text-align:center}}
@media print{{body{{background:#fff}}.rp-page{{box-shadow:none;margin:0}}}}
</style>
</head>
<body>
<div class="rp-page">
  <div class="rp-head"><h1>{_esc(model.title)}</h1><div class="rp-meta">{meta_rows}</div></div>
  <div class="rp-body">{sections}</div>
</div>
</body>
</html>"""


def render_html(model: ReportModel) -> str:
    """便捷入口：等价于 ``HtmlRenderer().render(model)``。"""
    return HtmlRenderer().render(model)
