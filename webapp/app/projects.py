"""课题项目管理服务（P1）。

把一个「课题」组织成若干「阶段」，每个阶段可挂 0..n 个「挂载点」：

- ``kind="analysis"``：绑定 ``task_id``（analysis_registry 12 任务）+ ``file_id`` + ``params``，
  执行时复用 ``analysis_service.run_analysis(file_id, task_id, params, actor="project")``。
- ``kind="skill"``：绑定 ``skill_path``，不后端执行，复用
  ``api/skill_executor.py::SkillExecutorService`` 生成 WorkBuddy 调用指令 / 深链。

存储为本地 JSON 快照 ``var/projects/<project_id>/project.json``（单文件即课题全量），
原子写覆盖、可 git 备份、可人工检视；不引入数据库。

**合规红线**：``project.json`` 只存去标识化元数据 + ``file_id`` / ``run_id`` 引用，
绝不落原始患者数据。
"""

from __future__ import annotations

import json
import re
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .analysis_registry import get_task as registry_get_task
from .analysis_service import run_analysis
from .config import PROJECTS_DIR

# 快照 schema 版本（与 var/analysis/<run_id>/manifest.json 的落盘风格一致）。
PROJECT_SCHEMA = "kunai.project.v1"

# 课题状态机（白名单迁移，参照 app/clinical.py::TASK_TRANSITIONS）。
# 任一非终态 → cancelled；completed / cancelled 为终态（不可再迁）。
PROJECT_STATUS_FLOW: dict[str, set[str]] = {
    "preparation": {"data_preparation", "cancelled"},
    "data_preparation": {"analyzing", "preparation", "cancelled"},
    "analyzing": {"writing", "data_preparation", "cancelled"},
    "writing": {"completed", "analyzing", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}

# 阶段状态机（白名单迁移）。done / failed 均允许回退到 pending 重跑。
STAGE_STATUS_FLOW: dict[str, set[str]] = {
    "pending": {"running", "skipped"},
    "running": {"done", "failed"},
    "done": {"pending"},
    "failed": {"pending"},
    "skipped": set(),
}

# 挂载点 kind 白名单。
MOUNT_KINDS = {"analysis", "skill"}

# 标识符安全白名单：project/stage/file/run id 一律拒绝目录穿越。
_ID_RE = re.compile(r"[A-Za-z0-9_-]+")
_PROJECT_ID_RE = re.compile(r"prj_[a-f0-9]{12}")
_STAGE_ID_RE = re.compile(r"stg_[a-f0-9]{6}")


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _validate_plain_id(value: str, label: str) -> str:
    """校验普通标识符（file_id/run_id 等），拒绝目录穿越。"""
    value = str(value or "").strip()
    if not value or not _ID_RE.fullmatch(value):
        raise ValueError(f"非法{label}")
    return value


class ProjectStore:
    """课题实体读写 + 状态机 + 阶段挂载执行 + 进度汇总。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ 读写
    def _project_path(self, pid: str) -> Path:
        pid = str(pid or "").strip()
        if not _PROJECT_ID_RE.fullmatch(pid):
            raise LookupError("课题不存在")
        return PROJECTS_DIR / pid / "project.json"

    def _read(self, pid: str, uid: int | None = None) -> dict[str, Any]:
        """读取单个课题快照；不存在抛 LookupError。

        ``uid`` 为 None 表示不做归属校验（内部调用，如进度汇总）。
        传了 uid 时，只有 ``owner_id`` 匹配才返回，否则一律抛 LookupError ——
        不抛 403，避免攻击者靠"404 还是 403"探测哪些课题 ID 存在。

        历史数据没有 ``owner_id`` 字段：迁移前建的所有课题都归 0（匿名单用户期），
        正常用户看不到；管理员可通过 list(uid=..., is_admin=True) 查看。
        """
        path = self._project_path(pid)
        if not path.is_file():
            raise LookupError("课题不存在")
        try:
            project = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            raise LookupError("课题数据损坏或不可读") from exc
        if not isinstance(project, dict) or project.get("id") != pid:
            raise LookupError("课题数据损坏")
        if uid is not None and int(project.get("owner_id") or 0) != int(uid):
            raise LookupError("课题不存在")
        project.setdefault("schema", PROJECT_SCHEMA)
        project.setdefault("stages", [])
        project.setdefault("outputs", [])
        project.setdefault("owner_id", 0)
        return project

    def _write(self, project: dict[str, Any]) -> None:
        """原子写覆盖（先写临时文件再替换，避免半写损坏）。"""
        project["updated_at"] = _now()
        project["schema"] = PROJECT_SCHEMA
        path = self._project_path(project["id"])
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(project, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        tmp.replace(path)

    def _find_stage(self, project: dict[str, Any], sid: str) -> dict[str, Any]:
        sid = str(sid or "").strip()
        if not _STAGE_ID_RE.fullmatch(sid):
            raise LookupError("阶段不存在")
        for stage in project.get("stages", []):
            if stage.get("id") == sid:
                return stage
        raise LookupError("阶段不存在")

    # ------------------------------------------------------------------ 状态机
    def _transition_project(self, project: dict[str, Any], new_status: str) -> None:
        current = project.get("status", "preparation")
        if new_status == current:
            return
        if new_status not in PROJECT_STATUS_FLOW.get(current, set()):
            raise ValueError(f"不允许从「{current}」迁移到「{new_status}」")
        project["status"] = new_status

    def _transition_stage(self, stage: dict[str, Any], new_status: str) -> None:
        current = stage.get("status", "pending")
        if new_status == current:
            return
        if new_status not in STAGE_STATUS_FLOW.get(current, set()):
            raise ValueError(f"不允许阶段从「{current}」迁移到「{new_status}」")
        stage["status"] = new_status

    # ------------------------------------------------------------------ 实体构造
    def _new_stage(self, data: dict[str, Any]) -> dict[str, Any]:
        name = str(data.get("name", "")).strip()
        if not name:
            raise ValueError("阶段名称不能为空")
        stage: dict[str, Any] = {
            "id": "stg_" + uuid.uuid4().hex[:6],
            "name": name,
            "order": int(data.get("order", 0)),
            "status": "pending",
            "mounts": [],
            "outputs": [],
            "note": str(data.get("note", "")),
        }
        for mount in data.get("mounts") or []:
            stage["mounts"].append(self._normalize_mount(mount))
        return stage

    def _normalize_mount(self, mount: dict[str, Any]) -> dict[str, Any]:
        """校验并归一化挂载点（analysis / skill）。"""
        if not isinstance(mount, dict):
            raise ValueError("挂载点必须是对象")
        kind = mount.get("kind")
        if kind not in MOUNT_KINDS:
            raise ValueError(f"挂载点 kind 非法（须为 {'/'.join(sorted(MOUNT_KINDS))}）")
        if kind == "analysis":
            task_id = _validate_plain_id(mount.get("task_id", ""), "任务 ID")
            if registry_get_task(task_id) is None:
                raise ValueError(f"未知分析任务：{task_id}")
            file_id = _validate_plain_id(mount.get("file_id", ""), "文件 ID")
            run_id = mount.get("run_id")
            if run_id is not None:
                run_id = _validate_plain_id(run_id, "运行 ID")
            return {
                "kind": "analysis",
                "task_id": task_id,
                "file_id": file_id,
                "params": dict(mount.get("params") or {}),
                "run_id": run_id,
            }
        skill_path = str(mount.get("skill_path", "")).strip()
        if not skill_path:
            raise ValueError("skill 挂载点必须提供 skill_path")
        return {"kind": "skill", "skill_path": skill_path}

    # ------------------------------------------------------------------ CRUD
    def create(self, data: dict[str, Any], owner_id: int = 0) -> dict[str, Any]:
        name = str(data.get("name", "")).strip()
        if not name:
            raise ValueError("课题名称不能为空")
        now = _now()
        project: dict[str, Any] = {
            "schema": PROJECT_SCHEMA,
            "id": "prj_" + uuid.uuid4().hex[:12],
            # 归属：多用户下所有读写都要比对这个字段。
            # 0 表示匿名单用户期创建（本地自用），其他账号永远看不到。
            "owner_id": int(owner_id or 0),
            "name": name,
            "goal": str(data.get("goal", "")).strip(),
            "cohort": data.get("cohort") or {"description": "", "n": 0, "source": ""},
            "members": data.get("members") or [],
            "status": "preparation",
            "stages": [],
            "outputs": [],
            "created_at": now,
            "updated_at": now,
        }
        for stage in data.get("stages") or []:
            project["stages"].append(self._new_stage(stage))
        with self._lock:
            self._write(project)
        return project

    def _summary(self, project: dict[str, Any]) -> dict[str, Any]:
        stages = project.get("stages", [])
        done = sum(1 for s in stages if s.get("status") == "done")
        total = len(stages)
        return {
            "id": project["id"],
            "name": project["name"],
            "goal": project.get("goal", ""),
            "status": project.get("status", "preparation"),
            "stage_count": total,
            "done_stages": done,
            "progress": round(done / total, 3) if total else 0.0,
            "created_at": project.get("created_at"),
            "updated_at": project.get("updated_at"),
        }

    def list(self, uid: int | None = 0, is_admin: bool = False) -> list[dict[str, Any]]:
        """列表（仅摘要，不含全量 stages）。

        ``uid=None`` 表示不过滤（仅供内部统计）；管理员传 ``is_admin=True`` 看全部。
        默认值是 0 而不是 None —— 漏传的调用宁可返回空列表，也不要泄露全部课题。
        """
        if not PROJECTS_DIR.is_dir():
            return []
        items: list[dict[str, Any]] = []
        for entry in PROJECTS_DIR.iterdir():
            if not entry.is_dir():
                continue
            try:
                project = self._read(entry.name)
            except LookupError:
                continue
            if not is_admin and uid is not None:
                if int(project.get("owner_id") or 0) != int(uid):
                    continue
            items.append(self._summary(project))
        items.sort(key=lambda x: x.get("updated_at") or "", reverse=True)
        return items

    def get(self, pid: str, uid: int | None = 0, is_admin: bool = False) -> dict[str, Any]:
        if is_admin:
            return self._read(pid)
        return self._read(pid, uid)

    def update(self, pid: str, patch: dict[str, Any], uid: int | None = 0,
               is_admin: bool = False) -> dict[str, Any]:
        with self._lock:
            project = self._read(pid, None if is_admin else uid)
            for key in ("name", "goal"):
                if key in patch and patch[key] is not None:
                    project[key] = str(patch[key]).strip()
            for key in ("cohort", "members"):
                if key in patch and patch[key] is not None:
                    project[key] = patch[key]
            if "status" in patch and patch["status"] is not None:
                self._transition_project(project, str(patch["status"]))
            self._write(project)
        return project

    def delete(self, pid: str, uid: int | None = 0, is_admin: bool = False) -> None:
        with self._lock:
            # 先做归属校验再动手：直接 unlink 会删掉别人的课题
            self._read(pid, None if is_admin else uid)
            path = self._project_path(pid)
            if not path.is_file():
                raise LookupError("课题不存在")
            # 仅删 project.json，不删其引用的 analysis 产物；目录为空则一并移除。
            path.unlink()
            try:
                path.parent.rmdir()
            except OSError:
                pass

    def add_stage(self, pid: str, data: dict[str, Any], uid: int | None = 0,
                  is_admin: bool = False) -> dict[str, Any]:
        with self._lock:
            project = self._read(pid, None if is_admin else uid)
            project["stages"].append(self._new_stage(data))
            self._write(project)
        return project

    def update_stage(self, pid: str, sid: str, patch: dict[str, Any], uid: int | None = 0,
                     is_admin: bool = False) -> dict[str, Any]:
        with self._lock:
            project = self._read(pid, None if is_admin else uid)
            stage = self._find_stage(project, sid)
            if "name" in patch and patch["name"] is not None:
                name = str(patch["name"]).strip()
                if not name:
                    raise ValueError("阶段名称不能为空")
                stage["name"] = name
            if "note" in patch and patch["note"] is not None:
                stage["note"] = str(patch["note"])
            if "order" in patch and patch["order"] is not None:
                stage["order"] = int(patch["order"])
            if "mounts" in patch and patch["mounts"] is not None:
                stage["mounts"] = [self._normalize_mount(m) for m in patch["mounts"]]
            if "status" in patch and patch["status"] is not None:
                self._transition_stage(stage, str(patch["status"]))
            self._write(project)
        return project

    # ------------------------------------------------------------------ 执行
    def _find_mount_index(self, stage: dict[str, Any], mount_index: int, task_id: str | None) -> int:
        mounts = stage.get("mounts", [])
        if task_id is not None:
            task_id = _validate_plain_id(task_id, "任务 ID")
            for i, mount in enumerate(mounts):
                if mount.get("kind") == "analysis" and mount.get("task_id") == task_id:
                    return i
            raise LookupError("阶段内不存在该 analysis 挂载点")
        if not isinstance(mount_index, int) or isinstance(mount_index, bool):
            raise ValueError("mount_index 必须为整数")
        if mount_index < 0 or mount_index >= len(mounts):
            raise LookupError("挂载点下标越界")
        return mount_index

    def run_analysis_mount(
        self, pid: str, sid: str, mount_index: int = 0, task_id: str | None = None,
        uid: int | None = 0, is_admin: bool = False,
    ) -> dict[str, Any]:
        """运行阶段内某个 analysis 挂载点：复用 run_analysis，成功后回写 run_id 并推进阶段。"""
        with self._lock:
            project = self._read(pid, None if is_admin else uid)
            stage = self._find_stage(project, sid)
            idx = self._find_mount_index(stage, mount_index, task_id)
            mount = stage["mounts"][idx]
            if mount.get("kind") != "analysis":
                raise ValueError("该挂载点不是 analysis 类型，无法自动执行")

            # 重跑支持：done / failed 阶段先复位到 pending，再进入 running
            # （done→pending→running、failed→pending→running 均走白名单合法迁移）。
            if stage.get("status") in ("done", "failed"):
                self._transition_stage(stage, "pending")
            self._transition_stage(stage, "running")
            self._write(project)

            try:
                manifest = run_analysis(
                    mount["file_id"], mount["task_id"], mount.get("params") or {},
                    actor="project",
                )
            except Exception as exc:  # noqa: BLE001 - 回写失败状态并透传错误
                self._transition_stage(stage, "failed")
                stage["note"] = f"运行失败：{exc}"
                self._write(project)
                raise

        # 成功后单独加锁回写（run_analysis 耗时较长，不在锁内执行；写回时再上锁）。
        with self._lock:
            project = self._read(pid)
            stage = self._find_stage(project, sid)
            run_id = manifest.get("task_id")
            if not run_id:
                raise RuntimeError("分析未返回 run_id，阶段未推进")
            mount = stage["mounts"][idx]
            mount["run_id"] = _validate_plain_id(str(run_id), "运行 ID")
            mount["params"] = dict(mount.get("params") or {})
            outputs = stage.get("outputs") or []
            artifact_ref = f"var/analysis/{run_id}"
            if artifact_ref not in outputs:
                outputs.append(artifact_ref)
            stage["outputs"] = outputs
            self._transition_stage(stage, "done")
            self._write(project)
        return manifest

    def skill_command(
        self, pid: str, sid: str, mount_index: int = 0, goal: str = "", material: str = "",
        uid: int | None = 0, is_admin: bool = False,
    ) -> dict[str, Any]:
        """为阶段内某个 skill 挂载点生成 WorkBuddy 调用指令 + 深链（不执行）。"""
        from .api.skill_executor import SkillExecutorService

        project = self._read(pid, None if is_admin else uid)
        stage = self._find_stage(project, sid)
        idx = self._find_mount_index(stage, mount_index, None)
        mount = stage["mounts"][idx]
        if mount.get("kind") != "skill":
            raise ValueError("该挂载点不是 skill 类型")
        svc = SkillExecutorService(mount["skill_path"])
        svc.resolve()
        command = svc.build_command(goal, material, [])
        deep_link = svc.build_deep_link(command, goal, material, [])
        return {
            "skill_path": mount["skill_path"],
            "skill_name": svc.name,
            "command": command,
            "deep_link": deep_link,
        }

    # ------------------------------------------------------------------ 进度
    def progress(self, pid: str, uid: int | None = 0, is_admin: bool = False) -> dict[str, Any]:
        project = self._read(pid, None if is_admin else uid)
        stages = project.get("stages", [])
        stage_progress: list[dict[str, Any]] = []
        runs: list[dict[str, Any]] = []
        for stage in stages:
            mounts = stage.get("mounts", [])
            done_mounts = sum(1 for m in mounts if m.get("run_id"))
            stage_progress.append({
                "id": stage["id"],
                "name": stage["name"],
                "status": stage.get("status", "pending"),
                "mounts_total": len(mounts),
                "mounts_done": done_mounts,
            })
            for mount in mounts:
                if mount.get("run_id"):
                    runs.append({
                        "stage_id": stage["id"],
                        "stage_name": stage["name"],
                        "run_id": mount["run_id"],
                        "task_id": mount.get("task_id"),
                    })
        total = len(stages)
        done = sum(1 for s in stages if s.get("status") == "done")
        return {
            "project_id": project["id"],
            "status": project.get("status", "preparation"),
            "done": done,
            "total": total,
            "ratio": round(done / total, 3) if total else 0.0,
            "stages": stage_progress,
            "runs": runs,
        }
