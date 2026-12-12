"""报告导出编排：manifest + 分析产物 + provenance → ReportModel → report.html / report.docx。

管道（与 ``docs/p0-融入-ARCH.md`` §1/#4 对齐）：
1. 读 ``var/analysis/<run_id>/manifest.json``（产物清单）与 ``provenance.json``（复现信息）；
2. 从 ``analysis_registry`` 取任务 label/desc；
3. ``medreport.assemble_report`` 用模板字符串拼出六段报告（无 LLM）；
4. ``render_html`` / ``render_docx`` 分别产出 ``report.html`` / ``report.docx``（同一 ReportModel）；
5. 把两份报告登记进 manifest.artifacts（kind="report"），下载走现有 artifact 端点。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Optional

from fastapi import HTTPException

from .analysis_artifacts import build_manifest
from .analysis_registry import get_task
from .config import (
    ANALYSIS_DIR,
    REPORT_DEFAULT_PALETTE,
    REPORT_DEFAULT_STYLE,
    REPORT_DOCX_NAME,
    REPORT_HTML_NAME,
    package_paths,
)
from .provenance import read_provenance


def _ensure_packages_importable() -> None:
    """把 packages 入口注入 sys.path，使 ``medreport`` 与 ``journal_style`` 可 import。"""
    for p in package_paths():
        if p not in sys.path:
            sys.path.insert(0, p)


_ensure_packages_importable()

_MEDREPORT_IMPORT_ERROR = ""
try:
    from medreport import assemble_report, render_docx, render_html  # noqa: E402
    _MEDREPORT_AVAILABLE = True
except Exception as _exc:  # noqa: BLE001 - medreport 缺失不阻断应用启动，仅报告功能不可用
    assemble_report = render_docx = render_html = None  # type: ignore
    _MEDREPORT_AVAILABLE = False
    _MEDREPORT_IMPORT_ERROR = str(_exc)


def _report_artifact_dict(run_id: str, name: str, size: int) -> dict[str, Any]:
    return {
        "name": name,
        "kind": "report",
        "url": f"/api/workbench/artifact/{run_id}/{name}",
        "size": size,
    }


def _register_artifacts(out_dir: Path, manifest: dict[str, Any],
                        new_artifacts: list[dict[str, Any]]) -> None:
    """把报告产物追加进 manifest.artifacts（去重），回写 manifest.json。"""
    existing = {a.get("name") for a in manifest.get("artifacts", [])}
    merged = list(manifest.get("artifacts", []))
    for a in new_artifacts:
        if a["name"] not in existing:
            merged.append(a)
    manifest["artifacts"] = merged
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def generate_report(run_id: str, style: Optional[str] = None,
                    palette: Optional[str] = None) -> dict[str, Any]:
    """为一次已完成的运行生成 report.html + report.docx，返回产物条目列表。"""
    manifest = build_manifest(run_id)
    if manifest is None:
        raise HTTPException(status_code=404, detail="结果不存在或已被清理")
    if manifest.get("status") not in ("completed", None):
        raise HTTPException(status_code=400,
                            detail=f"仅已完成的分析可导出报告（当前状态：{manifest.get('status')}）")

    out_dir = ANALYSIS_DIR / run_id
    task_id = str(manifest.get("analysis_task") or manifest.get("task_id") or "")
    task_meta = get_task(task_id) or {"label": task_id, "desc": ""}
    provenance = read_provenance(run_id) or {}

    if not _MEDREPORT_AVAILABLE:
        raise HTTPException(
            status_code=500,
            detail=f"报告模块不可用：{_MEDREPORT_IMPORT_ERROR}",
        )

    theme = {
        "styleId": style or REPORT_DEFAULT_STYLE,
        "paletteId": palette or REPORT_DEFAULT_PALETTE,
    }

    try:
        model = assemble_report(manifest, out_dir, task_meta, provenance, theme)
        html_path = out_dir / REPORT_HTML_NAME
        docx_path = out_dir / REPORT_DOCX_NAME
        html_path.write_text(render_html(model), encoding="utf-8")
        render_docx(model, docx_path)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 - 报告生成失败要明确回给前端
        raise HTTPException(status_code=500, detail=f"报告生成失败：{exc}") from exc

    html_size = html_path.stat().st_size if html_path.is_file() else 0
    docx_size = docx_path.stat().st_size if docx_path.is_file() else 0
    artifacts = [
        _report_artifact_dict(run_id, REPORT_HTML_NAME, html_size),
        _report_artifact_dict(run_id, REPORT_DOCX_NAME, docx_size),
    ]
    _register_artifacts(out_dir, manifest, artifacts)

    return {
        "ok": True,
        "run_id": run_id,
        "artifacts": artifacts,
    }
