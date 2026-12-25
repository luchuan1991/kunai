"""方案工作台 API：多方案管理、参数网格队列、数据分发、指标汇总、论文生成。

与 ``/api/caps`` 的分工：caps 是「单条命令」，这里是「一个研究方案」——
它有自己的配置、参数网格、多阶段（data/train/eval）与结果目录。
"""
from __future__ import annotations

import json
import re
import sys
import threading
from pathlib import Path

from fastapi import APIRouter, HTTPException, Depends, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from ..auth_dep import current_user
from pydantic import BaseModel, ConfigDict, Field, model_validator

_REPO = Path(__file__).resolve().parents[3]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from kunai_std.solutions import latex, study, workspace, zotero  # noqa: E402

# 前缀用 /api/research：/api/solutions 被 platform.py 的只读扫描占用，
# /api/projects 被既有 projects.py 占用，两者都不能复用
router = APIRouter(prefix="/api/research", tags=["research"])
_study_lock = threading.Lock()


class ExampleTable(BaseModel):
    model_config = ConfigDict(strict=True, allow_inf_nan=False, str_max_length=512)
    columns: list[str] = Field(min_length=2, max_length=16)
    rows: list[list[str | int | float]] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def check_width(self):
        if any(len(row) != len(self.columns) for row in self.rows):
            raise ValueError("示例数据与列名数量不一致")
        return self


class ExampleResult(ExampleTable):
    id: str = Field(pattern=r"^[a-z0-9_]+$", max_length=64)
    time: str
    source: str
    method: str
    summary: str
    input: ExampleTable | None = None

    @model_validator(mode="after")
    def check_metric(self):
        if any(isinstance(row[1], str) for row in self.rows):
            raise ValueError("示例指标必须为数值")
        return self


class ExampleUpdate(ExampleResult):
    draft: str | None = Field(default=None, max_length=65536)


class TemplateStudy(ExampleResult):
    title: str
    question: str
    gap: str


class CreateBody(BaseModel):
    name: str
    template: str | None = None
    note: str = ""
    files: dict | None = None     # 方案说明.md 之类，键必须是 *.md 且不含路径
    example: ExampleResult | None = None


class UpdateBody(BaseModel):
    note: str | None = None
    name: str | None = None
    config: dict | None = None


class GridBody(BaseModel):
    space: dict[str, list] = Field(default_factory=dict)


class QueueBody(BaseModel):
    space: dict[str, list] = Field(default_factory=dict)
    mode: str = "train"
    python: str | None = None


class SplitBody(BaseModel):
    label_csv: str
    out_dir: str
    val_ratio: float = 0.2
    test_ratio: float = 0.0
    center_col: str = ""
    seed: int = 42
    id_col: str = "ID"
    label_col: str = "label"


class PaperBody(BaseModel):
    out_dir: str | None = None
    title: str = ""
    template: str = ""
    decimals: int = 3


@router.get("")
def list_projects():
    projects = workspace.list_projects()
    for p in projects:
        p["design"] = study.design(p["id"])
        if p["design"]:
            p.update(study.example_status(p["id"]))
        report = study.latest(p["id"])
        if report:
            p["study"] = {"time": report["time"], "run": report["run"],
                          "networks": [log["name"] for log in report.get("training", [])]}
    return {"ok": True, "projects": projects}


@router.get("/coverage")
def coverage():
    from .. import skill_market
    skills = {r["name"] for r in skill_market._load_rows("name,status")
              if r["status"] in ("approved", "installed")}
    return {"ok": True, **study.coverage(skills)}


@router.post("")
def create_project(body: CreateBody, user: dict = Depends(current_user)):
    try:
        example = body.example.model_dump(exclude_none=True) if body.example else None
        proj = workspace.create_project(body.name, body.template, body.note, body.files, example)
    except (ValueError, FileExistsError) as exc:
        raise HTTPException(400, str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(500, f"无法写入方案目录：{exc.strerror or exc}") from exc
    return {"ok": True, "project": proj}


@router.get("/{pid}")
def get_project(pid: str):
    try:
        proj = workspace.get_project(pid)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    runs = [{"id": r["id"], "mode": r["mode"], "status": r["status"],
             "n_total": r["n_total"], "n_done": r["n_done"], "n_fail": r["n_fail"],
             "started": r.get("started")} for r in workspace._run_records(pid)]
    proj["design"] = study.design(pid)
    if proj["design"]:
        proj.update(study.example_status(pid))
    proj["study"] = study.latest(pid)
    return {"ok": True, "project": proj, "runs": runs}


@router.post("/{pid}/study")
def run_study(pid: str, body: TemplateStudy | None = None, user: dict = Depends(current_user)):
    try:
        workspace.get_project(pid)
        with _study_lock:
            if body is None:
                result = study.compute(pid)
            else:
                if study.number(pid) or body.id != pid.rpartition("_")[0]:
                    raise ValueError("模板与方案不匹配")
                result = body.model_dump(exclude_none=True)
            return {"ok": True, "study": study.publish(pid, result)}
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except (ValueError, OSError, ImportError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/{pid}/study/{run}/{filename}")
def study_file(pid: str, run: str, filename: str, user: dict = Depends(current_user)):
    allowed = {"draft.md", "metrics.csv", "figure.png", "validation.png", "result.json", "study.zip"}
    if not run.isdecimal() or filename not in allowed:
        raise HTTPException(404, "不存在的产物")
    try:
        workspace.get_project(pid)
    except KeyError as exc:
        raise HTTPException(404, "未找到方案") from exc
    path = workspace.STATE / pid / "study" / run / filename
    if not path.is_file():
        raise HTTPException(404, "产物不存在，请重新运行")
    return FileResponse(path, filename=pid.split(".")[0] + "_" + filename,
                        content_disposition_type="inline" if filename.endswith(".png") else "attachment")


class ManuscriptEdit(BaseModel):
    source: str = Field(max_length=200000)
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")


def _run_folder(pid, run, user):
    try:
        return latex.load(pid, run, user["id"])
    except FileNotFoundError as exc:
        raise HTTPException(404, "没有找到对应的研究记录") from exc


@router.get("/{pid}/manuscript/{run}/zotero")
def manuscript_zotero(pid: str, run: str, request: Request,
                     q: str = Query(default="", max_length=160), start: int = Query(default=0, ge=0),
                     user: dict = Depends(current_user)):
    if (not request.client or request.client.host not in {"127.0.0.1", "::1"}
            or request.url.hostname not in {"127.0.0.1", "::1", "localhost"}
            or any(name in request.headers for name in ("forwarded", "x-forwarded-for", "x-forwarded-host"))
            or request.headers.get("sec-fetch-site") not in {None, "same-origin"}):
        raise HTTPException(403, "Zotero 文献库只能从本机 Kunai 工作台访问。")
    _run_folder(pid, run, user)
    try:
        data = zotero.search(q.strip(), start)
    except zotero.ZoteroUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    return JSONResponse({"ok": True, **data}, headers={"Cache-Control": "no-store"})


@router.get("/{pid}/manuscript/{run}")
def manuscript_draft(pid: str, run: str, user: dict = Depends(current_user)):
    directory, report, folder = _run_folder(pid, run, user)
    versions = []
    for path in sorted(directory.parent.glob("*/result.json"), reverse=True):
        if path.parent.name.isdecimal():
            prior = json.loads(path.read_text(encoding="utf-8")).get("time", "")
            versions.append({"run": path.parent.name, "time": prior,
                             "edited": (path.parent / "manuscripts" / folder.name / "draft.json").is_file()})
    prompts = re.findall(r"\\pending\{([^{}]*)\}", latex.manuscript.generate(report))
    return {"ok": True, "title": report["title"], "gap": report["gap"], "versions": versions,
            "user": user["id"], "prompts": prompts,
            **latex.current(folder, report)}


@router.put("/{pid}/manuscript/{run}")
def save_manuscript(pid: str, run: str, body: ManuscriptEdit, user: dict = Depends(current_user)):
    _, report, folder = _run_folder(pid, run, user)
    try:
        draft = latex.save(folder, report, body.source, body.revision)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"ok": True, "revision": draft["revision"]}


@router.post("/{pid}/manuscript/{run}/compile")
def compile_manuscript(pid: str, run: str, revision: str, user: dict = Depends(current_user)):
    directory, report, folder = _run_folder(pid, run, user)
    draft = latex.current(folder, report)
    if draft["revision"] != revision:
        raise HTTPException(409, "稿件已更新，请重新打开最新版本。")
    try:
        if revision == latex.digest(latex.manuscript.generate(report)):
            folder = folder.parent / "generated"
        info = latex.build(directory, report, folder, draft)
        return {"ok": True, **info}
    except (OSError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/{pid}/manuscript/{run}/{revision}/{filename}")
def manuscript_asset(pid: str, run: str, revision: str, filename: str, inline: bool = False, user: dict = Depends(current_user)):
    _, _, folder = _run_folder(pid, run, user)
    if not re.fullmatch(r"[a-f0-9]{64}", revision) or not re.fullmatch(r"main\.pdf|submission\.zip|page-\d+\.png", filename):
        raise HTTPException(404, "文件不存在")
    for root in (folder, folder.parent / "generated"):
        path = root / revision[:24] / filename
        if path.is_file():
            return FileResponse(path, filename=pid.split(".")[0] + "_" + filename,
                                content_disposition_type="inline" if inline or filename.endswith(".png") else "attachment")
    raise HTTPException(404, "请先编译当前版本")


@router.patch("/{pid}")
def update_project(pid: str, body: UpdateBody, user: dict = Depends(current_user)):
    try:
        proj = workspace.update_project(pid, note=body.note, name=body.name,
                                        config=body.config)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(409, f"方案配置写入失败：{exc.strerror or exc}") from exc
    return {"ok": True, "project": proj}


@router.put("/{pid}/example")
def save_example(pid: str, body: ExampleUpdate, user: dict = Depends(current_user)):
    try:
        result = body.model_dump(exclude_none=True, exclude={"draft"})
        workspace.save_example(pid, result, draft=body.draft)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(409, "示例文件写入失败，请关闭占用文件的程序后重试") from exc
    return {"ok": True}


@router.post("/{pid}/grid")
def grid_preview(pid: str, body: GridBody, user: dict = Depends(current_user)):
    try:
        return {"ok": True, **workspace.grid_preview(pid, body.space)}
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/{pid}/queue")
def start_queue(pid: str, body: QueueBody, user: dict = Depends(current_user)):
    try:
        out = workspace.start_queue(pid, body.space, mode=body.mode, python=body.python)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, **out}


@router.get("/{pid}/queue/{run_id}")
def queue_status(pid: str, run_id: str):
    try:
        return {"ok": True, **workspace.queue_status(pid, run_id)}
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/{pid}/metrics")
def metrics(pid: str):
    try:
        return {"ok": True, **workspace.summarize(pid)}
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/{pid}/split")
def split(pid: str, body: SplitBody, user: dict = Depends(current_user)):
    try:
        out = workspace.split_labels(pid, body.label_csv, body.out_dir,
                                     val_ratio=body.val_ratio,
                                     test_ratio=body.test_ratio,
                                     center_col=body.center_col, seed=body.seed,
                                     id_col=body.id_col, label_col=body.label_col)
    except (FileNotFoundError, KeyError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(409, "无法写入划分结果，请检查输出目录并关闭已打开的表格") from exc
    return {"ok": True, **out}


@router.post("/{pid}/paper")
def paper(pid: str, body: PaperBody, user: dict = Depends(current_user)):
    try:
        out = workspace.generate_paper(pid, body.out_dir, body.title, body.template,
                                       body.decimals)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"{type(exc).__name__}: {exc}") from exc
    return {"ok": True, **out}
