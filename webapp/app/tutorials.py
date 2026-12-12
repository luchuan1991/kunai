"""教学教程服务（P1）。

读取 ``docs/教程/<task_id>.md`` 手写教程，合并
- ``analysis_registry`` 的 task ``label/desc/param_schema``（任务说明与参数口径唯一事实来源）；
- ``static/sample/manifest.json`` 的推荐默认参数与示例文件；

输出结构化 JSON + 极简 md→HTML（纯字符串模板，不引入 marked/jinja2，与
report_service 的「纯模板拼装」哲学一致）。

**安全**：md→HTML 先转义全部文本再套用 markdown 标记，杜绝 XSS；task_id 一律
白名单校验拒绝目录穿越。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .analysis_registry import get_task as registry_get_task
from .analysis_registry import list_tasks as registry_list_tasks
from .config import SAMPLE_MANIFEST_FILENAME, STATIC_DIR, TUTORIALS_DIR

# task_id 白名单（教程文件名 = registry task_id）。
_TASK_ID_RE = re.compile(r"[A-Za-z0-9_-]+")

# 扩展阅读引用：task_id -> 资产库章节 + 课程模块（与各篇 md「扩展阅读」段落一致）。
REFERENCES: dict[str, list[dict[str, Any]]] = {
    "descriptive": [
        {"asset_chapter": 57, "asset_title": "临床数据清洗与 R 数据处理范式", "course": "01-clinical-statistics"},
        {"asset_chapter": 7, "asset_title": "数据采集与质控", "course": "01-clinical-statistics"},
    ],
    "table1": [
        {"asset_chapter": 2, "asset_title": "临床预测模型方法论", "course": "01-clinical-statistics"},
    ],
    "hypothesis": [
        {"asset_chapter": 2, "asset_title": "临床预测模型方法论", "course": "01-clinical-statistics"},
    ],
    "logistic": [
        {"asset_chapter": 2, "asset_title": "临床预测模型方法论", "course": "01-clinical-statistics"},
    ],
    "cox": [
        {"asset_chapter": 54, "asset_title": "临床预测模型与影像组学进阶技术", "course": "01-clinical-statistics"},
    ],
    "km": [
        {"asset_chapter": 2, "asset_title": "临床预测模型方法论", "course": "01-clinical-statistics"},
    ],
    "psm": [
        {"asset_chapter": 23, "asset_title": "因果推断与孟德尔随机化", "course": "01-clinical-statistics"},
    ],
    "subgroup": [
        {"asset_chapter": 2, "asset_title": "临床预测模型方法论", "course": "01-clinical-statistics"},
    ],
    "ml_feature_select": [
        {"asset_chapter": 25, "asset_title": "标准化代码库工程", "course": "02-machine-learning"},
    ],
    "ml_model": [
        {"asset_chapter": 2, "asset_title": "临床预测模型方法论", "course": "02-machine-learning"},
    ],
    "ml_evaluate": [
        {"asset_chapter": 2, "asset_title": "临床预测模型方法论", "course": "02-machine-learning"},
    ],
    "ml_interpretability": [
        {"asset_chapter": 2, "asset_title": "临床预测模型方法论", "course": "02-machine-learning"},
    ],
}


def _escape(text: str) -> str:
    """先转义 HTML 特殊字符，任何 md 内容都不会被当作标签执行。"""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _inline(text: str) -> str:
    """处理行内标记（在已转义文本上套用，保证 XSS 安全）。"""
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", text)
    return text


class TutorialService:
    """教程读取 + registry/manifest 合并 + 极简 md→HTML。"""

    def __init__(self) -> None:
        self._manifest: dict[str, Any] | None = None

    # ------------------------------------------------------------------ manifest
    def manifest(self) -> dict[str, Any]:
        if self._manifest is None:
            path = STATIC_DIR / "sample" / SAMPLE_MANIFEST_FILENAME
            if not path.is_file():
                raise LookupError("示例清单 manifest.json 不存在")
            try:
                self._manifest = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError) as exc:
                raise LookupError("示例清单 manifest.json 不可读") from exc
        return self._manifest

    def _task_entry(self, task_id: str) -> dict[str, Any]:
        return (self.manifest().get("tasks") or {}).get(task_id, {})

    # ------------------------------------------------------------------ 读取
    def _validate_task_id(self, task_id: str) -> str:
        task_id = str(task_id or "").strip()
        if not task_id or not _TASK_ID_RE.fullmatch(task_id):
            raise LookupError("教程不存在")
        return task_id

    def _load_md(self, task_id: str) -> str:
        task_id = self._validate_task_id(task_id)
        path = TUTORIALS_DIR / f"{task_id}.md"
        if not path.is_file():
            raise LookupError(f"教程不存在：{task_id}")
        try:
            return path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise LookupError(f"教程不可读：{task_id}") from exc

    # ------------------------------------------------------------------ 列表 / 详情
    def list(self) -> list[dict[str, Any]]:
        tasks = registry_list_tasks()
        result: list[dict[str, Any]] = []
        for task in tasks:
            tid = task["id"]
            entry = self._task_entry(tid)
            result.append({
                "task_id": tid,
                "label": task["label"],
                "track": task["track"],
                "sample": entry.get("sample"),
                "params": entry.get("params", {}),
                "summary": task.get("desc", ""),
            })
        return result

    def get(self, task_id: str) -> dict[str, Any]:
        task_id = self._validate_task_id(task_id)
        task = registry_get_task(task_id)
        if task is None:
            raise LookupError(f"教程不存在：{task_id}")
        md = self._load_md(task_id)
        entry = self._task_entry(task_id)
        return {
            "task_id": task_id,
            "label": task["label"],
            "track": task["track"],
            "desc": task.get("desc", ""),
            "param_schema": task.get("param_schema", []),
            "html": self._md_to_html(md),
            "params": entry.get("params", {}),
            "sample": entry.get("sample"),
            "references": REFERENCES.get(task_id, []),
        }

    # ------------------------------------------------------------------ md→HTML
    def _md_to_html(self, md: str) -> str:
        """极简 Markdown 渲染（标题/列表/代码/表格/引用/加粗），安全转义。"""
        lines = md.splitlines()
        out: list[str] = []
        in_code = False
        code_buf: list[str] = []
        list_tag: str | None = None
        list_buf: list[str] = []
        table_buf: list[str] = []

        def flush_list() -> None:
            nonlocal list_tag, list_buf
            if list_tag and list_buf:
                out.append(f"<{list_tag}>" + "".join(f"<li>{x}</li>" for x in list_buf) + f"</{list_tag}>")
            list_tag = None
            list_buf = []

        def flush_table() -> None:
            nonlocal table_buf
            if not table_buf:
                return
            rows: list[list[str]] = []
            for line in table_buf:
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                rows.append(cells)
            table_buf = []
            if not rows:
                return
            header = rows[0]
            body_start = 1
            if len(rows) > 1 and all(re.fullmatch(r":?-{2,}:?", c) for c in rows[1]):
                body_start = 2
            html_rows = ["<tr>" + "".join(f"<th>{_inline(_escape(c))}</th>" for c in header) + "</tr>"]
            for row in rows[body_start:]:
                html_rows.append("<tr>" + "".join(f"<td>{_inline(_escape(c))}</td>" for c in row) + "</tr>")
            out.append('<table class="table">' + "".join(html_rows) + "</table>")

        i = 0
        while i < len(lines):
            line = lines[i].rstrip()
            stripped = line.strip()
            if stripped.startswith("```"):
                flush_list()
                flush_table()
                if not in_code:
                    in_code = True
                    code_buf = []
                else:
                    out.append("<pre><code>" + "\n".join(code_buf) + "</code></pre>")
                    in_code = False
                i += 1
                continue
            if in_code:
                code_buf.append(_escape(line))
                i += 1
                continue
            if not stripped:
                flush_list()
                flush_table()
                i += 1
                continue
            if stripped.startswith("### "):
                flush_list(); flush_table()
                out.append("<h3>" + _inline(_escape(stripped[4:])) + "</h3>")
            elif stripped.startswith("## "):
                flush_list(); flush_table()
                out.append("<h2>" + _inline(_escape(stripped[3:])) + "</h2>")
            elif stripped.startswith("# "):
                flush_list(); flush_table()
                out.append("<h1>" + _inline(_escape(stripped[2:])) + "</h1>")
            elif stripped.startswith("|"):
                flush_list()
                table_buf.append(line)
            elif stripped.startswith("- "):
                flush_table()
                if list_tag != "ul":
                    flush_list(); list_tag = "ul"
                list_buf.append(_inline(_escape(stripped[2:])))
            elif re.match(r"^\d+\.\s", stripped):
                flush_table()
                if list_tag != "ol":
                    flush_list(); list_tag = "ol"
                list_buf.append(_inline(_escape(re.sub(r"^\d+\.\s", "", stripped))))
            elif stripped.startswith(">"):
                flush_list(); flush_table()
                out.append("<blockquote>" + _inline(_escape(stripped.lstrip(">").strip())) + "</blockquote>")
            elif stripped in ("---", "***"):
                flush_list(); flush_table()
                out.append("<hr>")
            else:
                flush_list(); flush_table()
                out.append("<p>" + _inline(_escape(stripped)) + "</p>")
            i += 1
        flush_list()
        flush_table()
        if in_code:
            out.append("<pre><code>" + "\n".join(code_buf) + "</code></pre>")
        return "\n".join(out)
