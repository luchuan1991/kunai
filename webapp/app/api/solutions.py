"""方案工作台 API：多方案管理、参数网格队列、数据分发、指标汇总、论文生成。

与 ``/api/caps`` 的分工：caps 是「单条命令」，这里是「一个研究方案」——
它有自己的配置、参数网格、多阶段（data/train/eval）与结果目录。
"""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException, Depends
from ..auth_dep import current_user
from pydantic import BaseModel, Field

_REPO = Path(__file__).resolve().parents[3]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from kunai_std.solutions import workspace  # noqa: E402

# 前缀用 /api/research：/api/solutions 被 platform.py 的只读扫描占用，
# /api/projects 被既有 projects.py 占用，两者都不能复用
router = APIRouter(prefix="/api/research", tags=["research"])


class CreateBody(BaseModel):
    name: str
    template: str | None = None
    note: str = ""
    files: dict | None = None     # 方案说明.md 之类，键必须是 *.md 且不含路径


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
    return {"ok": True, "projects": workspace.list_projects()}


@router.post("")
def create_project(body: CreateBody, user: dict = Depends(current_user)):
    try:
        proj = workspace.create_project(body.name, body.template, body.note, body.files)
    except (ValueError, FileExistsError) as exc:
        raise HTTPException(400, str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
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
    return {"ok": True, "project": proj, "runs": runs}


@router.patch("/{pid}")
def update_project(pid: str, body: UpdateBody, user: dict = Depends(current_user)):
    try:
        proj = workspace.update_project(pid, note=body.note, name=body.name,
                                        config=body.config)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "project": proj}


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
