"""研究任务的一键报告导出：任务信息 + 执行步骤 + 研究初稿(research.md) + 图表 + 产物清单。

Word 与独立 HTML 共用同一份任务数据，不依赖外部模板。
"""
from __future__ import annotations

import base64
import html as _html
import io
import re
import time
from pathlib import Path

_IMAGE_SUFFIX = {".png", ".jpg", ".jpeg"}


def _safe_name(text: str) -> str:
    s = re.sub(r'[\\/:*?"<>|\s]+', "_", str(text or "").strip())
    return s.strip("_")[:60] or "研究任务"


def _fmt_time(ts) -> str:
    try:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(ts)))
    except (TypeError, ValueError, OSError):
        return ""


def _fmt_dur(task: dict) -> str:
    a = task.get("started_at") or task.get("created_at")
    b = task.get("ended_at") or time.time()
    try:
        s = max(0.0, float(b) - float(a))
    except (TypeError, ValueError):
        return ""
    if s < 60:
        return f"{s:.1f} 秒"
    return f"{int(s // 60)} 分 {int(s % 60):02d} 秒"


def _load(task_id: str):
    from . import agent_store

    task = agent_store.get_task(task_id)
    if not task:
        raise FileNotFoundError("任务不存在")
    steps = agent_store.steps_view(task_id)
    arts = agent_store.artifacts(task_id)
    return task, steps, arts


def _md_blocks(text: str) -> list[tuple]:
    """把研究初稿/research.md 解析成少量块：标题/列表/表格/段落/代码。"""
    lines = (text or "").replace("\r\n", "\n").split("\n")
    blocks: list[tuple] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.strip().startswith("```"):
            i += 1
            code = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i]); i += 1
            i += 1
            blocks.append(("code", "\n".join(code)))
            continue
        m = re.match(r"^(#{1,4})\s+(.*)$", line)
        if m:
            blocks.append(("h", len(m.group(1)), m.group(2).strip()))
            i += 1
            continue
        # 简单 markdown 表格
        if line.strip().startswith("|") and i + 1 < len(lines) and re.match(
                r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$", lines[i + 1]):
            def cells(x):
                return [c.strip() for c in x.strip().strip("|").split("|")]
            head = cells(line)
            i += 2
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(cells(lines[i])); i += 1
            blocks.append(("table", head, rows))
            continue
        if re.match(r"^\s*[-*+]\s+", line) or re.match(r"^\s*\d+[.)]\s+", line):
            txt = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", line).strip()
            blocks.append(("li", txt))
            i += 1
            continue
        if not line.strip():
            i += 1
            continue
        para = [line.strip()]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(
                r"^(#{1,4}\s|\s*[-*+]\s|\s*\d+[.)]\s|\s*\||```)", lines[i]):
            para.append(lines[i].strip()); i += 1
        blocks.append(("p", " ".join(para)))
    return blocks


def _inline_md(text: str) -> str:
    """HTML 用：去掉常见行内 Markdown 标记并转义。"""
    s = _html.escape(str(text or ""))
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    return s


def _steps_rows(steps: list[dict]) -> list[tuple[str, str, str, str, str]]:
    rows = []
    status_map = {"ok": "完成", "done": "完成", "failed": "失败", "skipped": "跳过",
                  "running": "运行中", "waiting": "待确认", "queued": "排队"}
    for s in steps:
        dur = ""
        if s.get("started_at"):
            end = s.get("ended_at") or time.time()
            try:
                sec = max(0.0, float(end) - float(s["started_at"]))
                dur = f"{sec:.1f}s"
            except (TypeError, ValueError):
                dur = ""
        note = (s.get("error") or s.get("detail") or "").strip().replace("\n", " ")[:160]
        rows.append((str(s.get("seq", "")), str(s.get("name") or ""),
                     status_map.get(str(s.get("status") or ""), str(s.get("status") or "")),
                     dur, note))
    return rows


def _artifacts_view(arts: list[dict], ws: Path):
    figs, files = [], []
    for a in arts:
        name = str(a.get("name") or "")
        p = Path(str(a.get("path") or ""))
        if not p.is_absolute():
            p = ws / p
        try:
            p = p.resolve()
            inside = str(p).startswith(str(ws.resolve()))
        except OSError:
            inside = False
        exists = inside and p.is_file()
        size = int(a.get("size") or (p.stat().st_size if exists else 0) or 0)
        ext = p.suffix.lower()
        entry = {"name": name, "kind": a.get("kind") or "", "size": size,
                 "path": p if exists else None, "exists": exists, "ext": ext}
        files.append(entry)
        if exists and ext in _IMAGE_SUFFIX and name.lower() != "deliverable.zip":
            figs.append(entry)
    return figs, files


def _find_research_text(arts: list[dict], ws: Path) -> tuple[str, str]:
    for name in ("research.md", "README.md", "solution.md"):
        for a in arts:
            if str(a.get("name") or "") == name:
                p = Path(str(a.get("path") or ""))
                if not p.is_absolute():
                    p = ws / p
                try:
                    if p.is_file():
                        return name, p.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    pass
    return "", ""


# ---------------------------------------------------------------------------
# Word
# ---------------------------------------------------------------------------
def _write_docx(task, steps, arts, ws: Path, path: Path) -> None:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt

    doc = Document()
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Cm(2.2)
    normal = doc.styles["Normal"]
    normal.font.name = "Microsoft YaHei"
    normal.font.size = Pt(10.5)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    for hname in ("Heading 1", "Heading 2", "Heading 3", "Title"):
        try:
            st = doc.styles[hname]
            st.font.name = "Microsoft YaHei"
            st.element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        except KeyError:
            pass

    def add_table(head, rows, widths=None):
        t = doc.add_table(rows=1, cols=len(head))
        t.style = "Table Grid"
        for j, c in enumerate(head):
            cell = t.rows[0].cells[j]
            cell.text = str(c)
            for r in cell.paragraphs[0].runs:
                r.bold = True
        for row in rows:
            cells = t.add_row().cells
            for j in range(len(head)):
                cells[j].text = str(row[j] if j < len(row) else "")
        return t

    doc.add_heading((task.get("title") or "研究任务") + " 研究报告", level=1)

    doc.add_heading("一、任务信息", level=2)
    info = [
        ("任务标题", task.get("title") or ""),
        ("任务描述", task.get("prompt") or ""),
        ("状态", task.get("status") or ""),
        ("模式", task.get("mode") or ""),
        ("创建时间", _fmt_time(task.get("created_at"))),
        ("耗时", _fmt_dur(task)),
        ("使用模型", task.get("model") or "平台默认"),
    ]
    if task.get("error"):
        info.append(("错误信息", str(task.get("error"))[:500]))
    add_table(["项目", "内容"], info)

    doc.add_heading("二、执行步骤", level=2)
    rows = _steps_rows(steps)
    if rows:
        add_table(["序号", "步骤", "状态", "耗时", "说明"], rows)
    else:
        doc.add_paragraph("（暂无执行步骤）")

    rname, rtext = _find_research_text(arts, ws)
    if rtext.strip():
        doc.add_heading("三、研究结果与初稿", level=2)
        for b in _md_blocks(rtext):
            if b[0] == "h":
                lvl = min(3, max(1, b[1] - 1))
                doc.add_heading(b[2], level=lvl)
            elif b[0] == "li":
                doc.add_paragraph(b[1], style="List Bullet")
            elif b[0] == "code":
                p = doc.add_paragraph()
                run = p.add_run(b[1])
                run.font.name = "Consolas"
                run.font.size = Pt(8.5)
            elif b[0] == "table":
                head, trows = b[1], b[2]
                if head:
                    add_table(head, trows[:200])
            else:
                doc.add_paragraph(b[1])

    figs, files = _artifacts_view(arts, ws)
    if figs:
        doc.add_heading("四、图表", level=2)
        for i, fig in enumerate(figs, 1):
            try:
                doc.add_picture(str(fig["path"]), width=Cm(15.0))
                doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
            except Exception as exc:  # noqa: BLE001
                doc.add_paragraph(f"（图片 {fig['name']} 无法嵌入：{exc}）")
            cap = doc.add_paragraph(f"图 {i}  {fig['name']}")
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER

    if files:
        doc.add_heading("五、产物清单", level=2)
        frows = []
        for f in files:
            label = f["name"] + ("" if f["exists"] else "（文件已清理）")
            frows.append((label, f["kind"], f"{f['size'] / 1024:.1f} KB" if f["size"] else "—"))
        add_table(["产物", "类型", "大小"], frows)

    doc.add_heading("附：说明", level=2)
    doc.add_paragraph(
        "本报告由 Kunai 研究智能体自动汇总生成，内容来自该任务的执行记录与工作区产物。"
        "完整原始文件（含代码、数据、LaTeX/PDF、可复现包）可通过任务页「打包下载」或产物列表获取。"
    )
    doc.save(str(path))


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------
def _write_html(task, steps, arts, ws: Path, path: Path) -> None:
    e = _html.escape
    parts = [
        "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>",
        f"<title>{e(str(task.get('title') or '研究任务'))} 研究报告</title>",
        "<style>body{font-family:'Microsoft YaHei','Noto Sans CJK SC',Arial,sans-serif;"
        "max-width:980px;margin:32px auto;padding:0 24px;color:#1f2a37;line-height:1.7;}"
        "h1{border-bottom:3px solid #0f6b5c;padding-bottom:8px;}h2{margin-top:28px;color:#0f4f45;}"
        "h3{margin-top:20px;}table{border-collapse:collapse;width:100%;margin:10px 0 18px;font-size:13px;}"
        "th,td{border:1px solid #cfd8e3;padding:6px 8px;text-align:left;vertical-align:top;}"
        "th{background:#eef4f8;}figure{margin:16px 0;text-align:center;}figure img{max-width:100%;}"
        "figcaption{font-size:12px;color:#5b6777;margin-top:4px;}.meta{color:#5b6777;font-size:12px;}"
        "code{background:#eef2f7;padding:1px 4px;border-radius:4px;}pre{background:#1f2633;color:#e6ebf3;"
        "padding:10px 12px;border-radius:8px;overflow:auto;font-size:12.5px;}ul{padding-left:22px;}"
        "@media print{body{margin:0;max-width:none;}}</style></head><body>",
        f"<h1>{e(str(task.get('title') or '研究任务'))} 研究报告</h1>",
        f"<div class='meta'>任务编号 {e(str(task.get('id') or ''))} · 生成于 {time.strftime('%Y-%m-%d %H:%M:%S')}</div>",
        "<h2>一、任务信息</h2><table><tbody>",
    ]
    info = [("任务描述", task.get("prompt") or ""), ("状态", task.get("status") or ""),
            ("模式", task.get("mode") or ""), ("创建时间", _fmt_time(task.get("created_at"))),
            ("耗时", _fmt_dur(task)), ("使用模型", task.get("model") or "平台默认")]
    if task.get("error"):
        info.append(("错误信息", str(task.get("error"))[:500]))
    for k, v in info:
        parts.append(f"<tr><th style='width:150px'>{e(k)}</th><td>{e(str(v))}</td></tr>")
    parts.append("</tbody></table>")

    parts.append("<h2>二、执行步骤</h2>")
    rows = _steps_rows(steps)
    if rows:
        parts.append("<table><thead><tr><th>序号</th><th>步骤</th><th>状态</th><th>耗时</th><th>说明</th></tr></thead><tbody>")
        for r in rows:
            parts.append("<tr>" + "".join(f"<td>{e(x)}</td>" for x in r) + "</tr>")
        parts.append("</tbody></table>")
    else:
        parts.append("<p>（暂无执行步骤）</p>")

    rname, rtext = _find_research_text(arts, ws)
    if rtext.strip():
        parts.append("<h2>三、研究结果与初稿</h2>")
        for b in _md_blocks(rtext):
            if b[0] == "h":
                lvl = min(4, b[1] + 1)
                parts.append(f"<h{lvl}>{_inline_md(b[2])}</h{lvl}>")
            elif b[0] == "li":
                parts.append(f"<ul><li>{_inline_md(b[1])}</li></ul>")
            elif b[0] == "code":
                parts.append(f"<pre><code>{e(b[1])}</code></pre>")
            elif b[0] == "table":
                head, trows = b[1], b[2]
                parts.append("<table><thead><tr>" + "".join(f"<th>{_inline_md(c)}</th>" for c in head) + "</tr></thead><tbody>")
                for r in trows:
                    parts.append("<tr>" + "".join(f"<td>{_inline_md(r[j] if j < len(r) else '')}</td>"
                                                  for j in range(len(head))) + "</tr>")
                parts.append("</tbody></table>")
            else:
                parts.append(f"<p>{_inline_md(b[1])}</p>")

    figs, files = _artifacts_view(arts, ws)
    if figs:
        parts.append("<h2>四、图表</h2>")
        for i, fig in enumerate(figs, 1):
            try:
                b64 = base64.b64encode(fig["path"].read_bytes()).decode("ascii")
                mime = "image/png" if fig["ext"] == ".png" else "image/jpeg"
                parts.append(f"<figure><img src='data:{mime};base64,{b64}' alt='{e(fig['name'])}'>"
                             f"<figcaption>图 {i}  {e(fig['name'])}</figcaption></figure>")
            except OSError:
                parts.append(f"<p>图 {i}：{e(fig['name'])}（读取失败）</p>")
    if files:
        parts.append("<h2>五、产物清单</h2><table><thead><tr><th>产物</th><th>类型</th><th>大小</th></tr></thead><tbody>")
        for f in files:
            label = f["name"] + ("" if f["exists"] else "（文件已清理）")
            size = f"{f['size'] / 1024:.1f} KB" if f["size"] else "—"
            parts.append(f"<tr><td>{e(label)}</td><td>{e(f['kind'])}</td><td>{size}</td></tr>")
        parts.append("</tbody></table>")
    parts.append("<h2>附：说明</h2><p>本报告由 Kunai 研究智能体自动汇总生成，内容来自该任务的执行记录与工作区产物。"
                 "完整原始文件可通过任务页「打包下载」或产物列表获取。</p></body></html>")
    path.write_text("".join(parts), encoding="utf-8")


def build_report(task_id: str, fmt: str = "docx") -> tuple[Path, str, str]:
    fmt = (fmt or "docx").lower().strip()
    if fmt not in ("docx", "html"):
        raise ValueError("报告格式只支持 docx 或 html")
    from . import agent_store

    task, steps, arts = _load(task_id)
    ws = agent_store.workspace(task_id)
    out_dir = ws / ".reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / ("report." + fmt)
    if fmt == "docx":
        _write_docx(task, steps, arts, ws, target)
        media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    else:
        _write_html(task, steps, arts, ws, target)
        media = "text/html; charset=utf-8"
    filename = f"{_safe_name(task.get('title') or '研究任务')}_研究报告_{task_id}.{fmt}"
    return target, filename, media
