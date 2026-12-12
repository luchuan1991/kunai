"""kunai 临床任务控制平面。

该模块只保存去标识化任务元数据和可校验审计记录，不接收原始病历、影像或
自由文本。实际推理应由医院内网 worker 在最小权限身份下拉取已审批任务。
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import sqlite3
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, NamedTuple

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field

from .config import BASE_DIR, CLINICAL_DB_PATH

router = APIRouter(prefix="/api/v1/clinical", tags=["clinical-control-plane"])

TASK_TRANSITIONS = {
    "queued": {"running", "cancelled"},
    "running": {"awaiting_clinician_review", "failed"},
    "awaiting_clinician_review": {"completed", "failed", "cancelled"},
    "completed": set(),
    "failed": set(),
    "cancelled": set(),
}

# RBAC 角色分级：researcher（研究）< clinician（临床）< admin（管理员）
ROLE_LEVELS = {"researcher": 0, "clinician": 1, "admin": 2}


class Principal(NamedTuple):
    """已认证的访问主体：审计主体 actor + 角色 role。"""
    actor: str
    role: str


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _db_path() -> Path:
    """允许部署环境以变量覆盖路径，便于独立、加密的运行时存储。"""
    path = Path(os.getenv("KUNAI_CLINICAL_DB_PATH", CLINICAL_DB_PATH))
    return path if path.is_absolute() else BASE_DIR / path


def _api_key() -> str | None:
    """临床 API 只接受由部署系统注入的密钥，仓库与 YAML 中不得存放密钥。"""
    value = os.getenv("KUNAI_CLINICAL_API_KEY")
    return value if value and value != "change-me" else None


def _principals() -> dict[str, str]:
    """服务端密钥→角色映射。角色由服务端判定，不信任客户端 X-Kunai-Role 头。

    优先读环境变量 KUNAI_CLINICAL_PRINCIPALS（JSON 对象，键为 API 密钥、值为角色），
    支持按用户/服务账号签发不同角色的密钥；未设置时回退单密钥
    KUNAI_CLINICAL_API_KEY（该密钥角色固定为 admin，兼容既有部署）。
    """
    raw = os.getenv("KUNAI_CLINICAL_PRINCIPALS", "").strip()
    if raw:
        try:
            mapping = json.loads(raw)
            if isinstance(mapping, dict):
                return {
                    str(k): str(v).lower()
                    for k, v in mapping.items()
                    if str(k) and str(v).lower() in ROLE_LEVELS
                }
        except (ValueError, TypeError):
            pass
    key = _api_key()
    return {key: "admin"} if key else {}


def _db_url() -> str | None:
    """PostgreSQL 连接串（可选）。未设置则回退 SQLite（自包含默认）。

    例如 ``postgresql://kunai:secret@db-host:5432/kunai_clinical``。
    启用 PG 需额外安装 ``psycopg2-binary``（或 ``psycopg``）。
    """
    url = os.getenv("KUNAI_CLINICAL_DB_URL", "").strip()
    return url or None


def require_clinical_access(
    x_kunai_api_key: str | None = Header(default=None),
    x_kunai_actor: str | None = Header(default=None),
) -> Principal:
    principals = _principals()
    if not principals:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "临床 API 未配置。请通过安全的部署密钥管理设置 KUNAI_CLINICAL_API_KEY 或 KUNAI_CLINICAL_PRINCIPALS。",
        )
    if not x_kunai_api_key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "临床 API 认证失败")
    role: str | None = None
    for candidate, candidate_role in principals.items():
        if hmac.compare_digest(x_kunai_api_key, candidate):
            role = candidate_role
            break
    if role is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "临床 API 认证失败")
    if not x_kunai_actor or not re.fullmatch(r"[A-Za-z0-9._@-]{3,128}", x_kunai_actor):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "需要有效的 X-Kunai-Actor 审计主体")
    return Principal(actor=x_kunai_actor, role=role)


def require_role(min_role: str):
    """依赖工厂：要求访问主体达到最低角色等级（researcher < clinician < admin）。"""

    def _dep(principal: Principal = Depends(require_clinical_access)) -> Principal:
        if ROLE_LEVELS[principal.role] < ROLE_LEVELS[min_role]:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"需要 {min_role} 及以上角色（当前 {principal.role}）",
            )
        return principal

    return _dep


class ModelRegistration(BaseModel):
    name: str = Field(min_length=3, max_length=128)
    version: str = Field(min_length=1, max_length=64)
    intended_use: str = Field(min_length=10, max_length=1000)
    lifecycle: Literal["research", "validated", "retired"] = "research"
    evidence_reference: str = Field(min_length=5, max_length=512)
    approved_by: str | None = Field(default=None, max_length=128)
    model_digest: str = Field(min_length=64, max_length=64)
    entrypoint: str | None = Field(default=None, max_length=200)

    def validate_for_registration(self) -> None:
        if not re.fullmatch(r"[a-fA-F0-9]{64}", self.model_digest):
            raise ValueError("model_digest 必须是 64 位 SHA-256 十六进制摘要")
        if not all(value == value.strip() for value in (self.name, self.version, self.intended_use)):
            raise ValueError("模型名称、版本和预期用途不能包含首尾空白")
        if self.entrypoint and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*:[A-Za-z_][A-Za-z0-9_]*", self.entrypoint):
            raise ValueError("entrypoint 必须是受控模块入口，例如 clinical_workloads.model:run")


class TaskCreate(BaseModel):
    # 仅接收不可逆的病例令牌，例如 case_xxx；不得填姓名、病案号、身份证号等。
    case_token: str = Field(min_length=13, max_length=133)
    data_reference: str = Field(min_length=8, max_length=512)
    model_id: str = Field(min_length=36, max_length=36)
    intent: Literal["research", "clinical_decision_support"]
    compute_target: Literal["cpu_local", "gpu_remote"] = "cpu_local"
    priority: Literal["routine", "urgent"] = "routine"
    parameters: dict[str, str | int | float | bool | None] = Field(default_factory=dict)

    def validate_for_submission(self) -> None:
        if not re.fullmatch(r"case_[A-Za-z0-9_-]{8,128}", self.case_token):
            raise ValueError("case_token 必须是去标识化的 case_ 令牌")
        if not re.fullmatch(r"mdl_[a-f0-9]{32}", self.model_id):
            raise ValueError("model_id 格式不正确")
        if not re.fullmatch(r"(?:dicom|fhir|object|dataset)://deidentified-[A-Za-z0-9._/-]+", self.data_reference):
            raise ValueError("data_reference 必须是去标识化数据的受控引用")
        if len(self.parameters) > 50:
            raise ValueError("parameters 最多允许 50 个非敏感参数")


class TaskTransition(BaseModel):
    to_status: Literal[
        "running", "awaiting_clinician_review", "completed", "failed", "cancelled"
    ]
    note: str = Field(min_length=3, max_length=500)


class TaskClaim(BaseModel):
    """院内 worker 拉取任务时提供的非患者身份标识。"""

    worker_id: str = Field(min_length=3, max_length=128)
    allowed_model_ids: list[str] = Field(default_factory=list)

    def validate_for_claim(self) -> None:
        if not re.fullmatch(r"[A-Za-z0-9._-]{3,128}", self.worker_id):
            raise ValueError("worker_id 格式不正确")
        if len(self.allowed_model_ids) > 20 or any(
            not re.fullmatch(r"mdl_[a-f0-9]{32}", model_id)
            for model_id in self.allowed_model_ids
        ):
            raise ValueError("allowed_model_ids 格式不正确或数量超限")


class ClinicalStore:
    """临床控制平面存储。

    默认 SQLite（自包含、零额外依赖）；设置 ``KUNAI_CLINICAL_DB_URL`` 后切换 PostgreSQL
    （需 ``psycopg``，方言差异集中在本类内部抽象）。
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()

    @property
    def _dialect(self) -> str:
        return "postgres" if _db_url() else "sqlite"

    @property
    def _ph(self) -> str:
        """SQL 占位符：SQLite 用 ``?``，PostgreSQL 用 ``%s``。"""
        return "%s" if self._dialect == "postgres" else "?"

    def _connect(self):
        if self._dialect == "postgres":
            import psycopg  # 延迟导入，仅 PG 部署需要
            from psycopg.rows import dict_row

            return psycopg.connect(_db_url(), row_factory=dict_row)
        path = _db_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, timeout=10, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _columns(self, conn, table: str) -> set[str]:
        """返回表当前列名集合（方言差异抽象）。"""
        if self._dialect == "postgres":
            rows = conn.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = %s",
                (table,),
            ).fetchall()
            return {r["column_name"] for r in rows}
        return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}

    def _integrity_error(self) -> type[Exception]:
        """唯一约束冲突的异常类型（方言差异抽象）。"""
        if self._dialect == "postgres":
            import psycopg.errors

            return psycopg.errors.UniqueViolation
        return sqlite3.IntegrityError

    def initialize(self) -> None:
        _id_pk = (
            "BIGSERIAL PRIMARY KEY"
            if self._dialect == "postgres"
            else "INTEGER PRIMARY KEY AUTOINCREMENT"
        )
        ddl = f"""
            CREATE TABLE IF NOT EXISTS models (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                version TEXT NOT NULL,
                intended_use TEXT NOT NULL,
                lifecycle TEXT NOT NULL,
                evidence_reference TEXT NOT NULL,
                approved_by TEXT,
                model_digest TEXT NOT NULL,
                entrypoint TEXT,
                created_at TEXT NOT NULL,
                created_by TEXT NOT NULL,
                UNIQUE(name, version)
            );
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                case_token TEXT NOT NULL,
                data_reference TEXT NOT NULL,
                model_id TEXT NOT NULL REFERENCES models(id),
                intent TEXT NOT NULL,
                priority TEXT NOT NULL,
                parameters_json TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                created_by TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                compute_target TEXT NOT NULL DEFAULT 'cpu_local',
                clinician_reviewer TEXT
            );
            CREATE TABLE IF NOT EXISTS audit_events (
                id {_id_pk},
                created_at TEXT NOT NULL,
                actor TEXT NOT NULL,
                action TEXT NOT NULL,
                resource_type TEXT NOT NULL,
                resource_id TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                previous_hash TEXT NOT NULL,
                event_hash TEXT NOT NULL UNIQUE
            );
        """
        with self._lock, self._connect() as conn:
            if self._dialect == "postgres":
                for stmt in ddl.split(";"):
                    stmt = stmt.strip()
                    if stmt:
                        conn.execute(stmt)
            else:
                conn.executescript(ddl)
            if "compute_target" not in self._columns(conn, "tasks"):
                conn.execute(
                    "ALTER TABLE tasks ADD COLUMN compute_target TEXT NOT NULL DEFAULT 'cpu_local'"
                )
            if "entrypoint" not in self._columns(conn, "models"):
                conn.execute("ALTER TABLE models ADD COLUMN entrypoint TEXT")

    def _audit(
        self, conn: Any, actor: str, action: str, resource_type: str,
        resource_id: str, metadata: dict[str, Any],
    ) -> None:
        previous = conn.execute(
            "SELECT event_hash FROM audit_events ORDER BY id DESC LIMIT 1"
        ).fetchone()
        previous_hash = previous["event_hash"] if previous else "0" * 64
        created_at = _now()
        material = _json({
            "created_at": created_at, "actor": actor, "action": action,
            "resource_type": resource_type, "resource_id": resource_id,
            "metadata": metadata, "previous_hash": previous_hash,
        })
        digest = hashlib.sha256(material.encode("utf-8")).hexdigest()
        conn.execute(
            f"""INSERT INTO audit_events
               (created_at, actor, action, resource_type, resource_id, metadata_json,
                previous_hash, event_hash) VALUES ({", ".join([self._ph] * 8)})""",
            (created_at, actor, action, resource_type, resource_id, _json(metadata), previous_hash, digest),
        )

    def register_model(self, data: ModelRegistration, actor: str) -> dict[str, Any]:
        self.initialize()
        data.validate_for_registration()
        if data.lifecycle == "validated" and not data.approved_by:
            raise ValueError("已验证模型必须记录批准责任人")
        model_id = f"mdl_{uuid.uuid4().hex}"
        created_at = _now()
        with self._lock, self._connect() as conn:
            try:
                conn.execute(
                    f"""INSERT INTO models
                       (id, name, version, intended_use, lifecycle, evidence_reference, approved_by,
                        model_digest, entrypoint, created_at, created_by) VALUES ({", ".join([self._ph] * 11)})""",
                    (model_id, data.name, data.version, data.intended_use, data.lifecycle,
                     data.evidence_reference, data.approved_by, data.model_digest.lower(),
                     data.entrypoint, created_at, actor),
                )
            except self._integrity_error() as exc:
                raise ValueError("同名同版本模型已登记") from exc
            self._audit(conn, actor, "model.registered", "model", model_id, {
                "name": data.name, "version": data.version, "lifecycle": data.lifecycle,
            "model_digest": data.model_digest.lower(), "entrypoint": data.entrypoint,
            })
        return {"id": model_id, "created_at": created_at, **data.model_dump()}

    def list_models(self) -> list[dict[str, Any]]:
        self.initialize()
        with self._connect() as conn:
            return [dict(row) for row in conn.execute(
                "SELECT * FROM models ORDER BY created_at DESC"
            ).fetchall()]

    def create_task(self, data: TaskCreate, actor: str) -> dict[str, Any]:
        self.initialize()
        data.validate_for_submission()
        task_id = f"tsk_{uuid.uuid4().hex}"
        created_at = _now()
        with self._lock, self._connect() as conn:
            model = conn.execute(f"SELECT * FROM models WHERE id = {self._ph}", (data.model_id,)).fetchone()
            if not model:
                raise LookupError("模型未登记")
            if model["lifecycle"] == "retired":
                raise ValueError("已退役模型不可创建新任务")
            if data.intent == "clinical_decision_support" and model["lifecycle"] != "validated":
                raise ValueError("临床决策支持任务只能使用已验证模型")
            conn.execute(
                f"""INSERT INTO tasks
                   (id, case_token, data_reference, model_id, intent, priority, parameters_json, status,
                    created_at, created_by, updated_at, compute_target, clinician_reviewer)
                   VALUES ({", ".join([self._ph] * 13)})""",
                (task_id, data.case_token, data.data_reference, data.model_id, data.intent,
                 data.priority, _json(data.parameters), "queued", created_at, actor, created_at,
                 data.compute_target, None),
            )
            # 审计仅保留令牌摘要，避免审计日志成为病例索引。
            self._audit(conn, actor, "task.created", "task", task_id, {
                "case_token_hash": hashlib.sha256(data.case_token.encode()).hexdigest(),
                "model_id": data.model_id, "intent": data.intent, "priority": data.priority,
                "compute_target": data.compute_target,
            })
        return self.get_task(task_id, actor, audit_read=False)

    def get_task(self, task_id: str, actor: str, audit_read: bool = True) -> dict[str, Any]:
        self.initialize()
        with self._lock, self._connect() as conn:
            row = conn.execute(f"SELECT * FROM tasks WHERE id = {self._ph}", (task_id,)).fetchone()
            if not row:
                raise LookupError("任务不存在")
            result = dict(row)
            result["parameters"] = json.loads(result.pop("parameters_json"))
            if audit_read:
                self._audit(conn, actor, "task.read", "task", task_id, {})
            return result

    def transition_task(self, task_id: str, change: TaskTransition, actor: str) -> dict[str, Any]:
        self.initialize()
        with self._lock, self._connect() as conn:
            row = conn.execute(f"SELECT * FROM tasks WHERE id = {self._ph}", (task_id,)).fetchone()
            if not row:
                raise LookupError("任务不存在")
            current = row["status"]
            if change.to_status not in TASK_TRANSITIONS[current]:
                raise ValueError(f"不允许从 {current} 迁移到 {change.to_status}")
            if change.to_status == "completed" and row["intent"] == "clinical_decision_support":
                if current != "awaiting_clinician_review":
                    raise ValueError("临床决策支持结果必须先进入人工复核")
            now = _now()
            reviewer = actor if change.to_status == "completed" else row["clinician_reviewer"]
            conn.execute(
                f"UPDATE tasks SET status={self._ph}, updated_at={self._ph}, "
                f"clinician_reviewer={self._ph} WHERE id={self._ph}",
                (change.to_status, now, reviewer, task_id),
            )
            self._audit(conn, actor, "task.transitioned", "task", task_id, {
                "from": current, "to": change.to_status, "note": change.note,
            })
        return self.get_task(task_id, actor, audit_read=False)

    def get_execution_spec(self, task_id: str, actor: str) -> dict[str, Any]:
        """返回调度所需的最小元数据，不包含病例令牌。"""
        self.initialize()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                f"""SELECT t.id, t.data_reference, t.model_id, t.intent, t.parameters_json, t.status,
                          t.compute_target, m.entrypoint, m.lifecycle
                   FROM tasks t JOIN models m ON t.model_id = m.id WHERE t.id = {self._ph}""",
                (task_id,),
            ).fetchone()
            if not row:
                raise LookupError("任务不存在")
            if row["status"] != "queued":
                raise ValueError("只有 queued 状态的任务可以调度")
            if row["lifecycle"] == "retired" or not row["entrypoint"]:
                raise ValueError("模型未配置可执行入口或已退役")
            result = dict(row)
            result["parameters"] = json.loads(result.pop("parameters_json"))
            result.pop("lifecycle")
            self._audit(conn, actor, "task.dispatch_requested", "task", task_id, {
                "compute_target": result["compute_target"], "model_id": result["model_id"],
            })
            return result

    def claim_next_task(self, claim: TaskClaim, actor: str) -> dict[str, Any] | None:
        """以原子方式把一个已排队任务交给受控 worker。

        Worker 只会看到自己声明能运行的模型任务。生产环境应使用独立 worker
        身份与队列服务替代当前试点用 API key。
        """
        self.initialize()
        claim.validate_for_claim()
        with self._lock, self._connect() as conn:
            params: list[Any] = []
            allowed_clause = ""
            if claim.allowed_model_ids:
                placeholders = ",".join(self._ph for _ in claim.allowed_model_ids)
                allowed_clause = f" AND t.model_id IN ({placeholders})"
                params.extend(claim.allowed_model_ids)
            row = conn.execute(
                """SELECT t.id FROM tasks t JOIN models m ON t.model_id = m.id
                   WHERE t.status = 'queued' AND m.lifecycle != 'retired'"""
                + allowed_clause
                + " ORDER BY CASE t.priority WHEN 'urgent' THEN 0 ELSE 1 END, t.created_at LIMIT 1",
                params,
            ).fetchone()
            if not row:
                return None
            task_id = row["id"]
            now = _now()
            conn.execute(
                f"UPDATE tasks SET status={self._ph}, updated_at={self._ph} WHERE id={self._ph}",
                ("running", now, task_id),
            )
            self._audit(conn, actor, "task.claimed", "task", task_id, {"worker_id": claim.worker_id})
        return self.get_task(task_id, actor, audit_read=False)

    def verify_audit_chain(self) -> dict[str, Any]:
        self.initialize()
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM audit_events ORDER BY id").fetchall()
        previous_hash = "0" * 64
        for row in rows:
            metadata = json.loads(row["metadata_json"])
            material = _json({
                "created_at": row["created_at"], "actor": row["actor"], "action": row["action"],
                "resource_type": row["resource_type"], "resource_id": row["resource_id"],
                "metadata": metadata, "previous_hash": previous_hash,
            })
            if row["previous_hash"] != previous_hash or hashlib.sha256(material.encode()).hexdigest() != row["event_hash"]:
                return {"valid": False, "events": len(rows), "failed_event_id": row["id"]}
            previous_hash = row["event_hash"]
        return {"valid": True, "events": len(rows), "head_hash": previous_hash}


store = ClinicalStore()


@router.get("/status")
async def clinical_status() -> dict[str, Any]:
    """不暴露密钥、数据路径、患者或模型详情的部署就绪状态。"""
    return {
        "service": "kunai-clinical-control-plane",
        "api_key_configured": _api_key() is not None,
        "raw_patient_data_accepted": False,
        "script_execution_exposed": False,
        "rbac_roles": list(ROLE_LEVELS),
        "storage_backend": "postgres" if _db_url() else "sqlite",
        "clinical_use_requires": ["validated_model", "human_review", "deidentified_data_reference"],
    }


@router.post("/models", status_code=status.HTTP_201_CREATED)
async def register_model(data: ModelRegistration, principal: Principal = Depends(require_clinical_access)):
    try:
        return store.register_model(data, principal.actor)
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


@router.get("/models")
async def list_models(_: Principal = Depends(require_role("admin"))):
    return {"models": store.list_models()}


@router.post("/tasks", status_code=status.HTTP_201_CREATED)
async def create_task(data: TaskCreate, principal: Principal = Depends(require_clinical_access)):
    try:
        return store.create_task(data, principal.actor)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc


@router.post("/tasks/claim")
async def claim_task(data: TaskClaim, principal: Principal = Depends(require_clinical_access)):
    try:
        return {"task": store.claim_next_task(data, principal.actor)}
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc


@router.post("/tasks/{task_id}/dispatch")
async def dispatch(task_id: str, principal: Principal = Depends(require_role("admin"))):
    """按任务目标执行：CPU 本机运行，GPU 通过固定 SSH 配置连接 2 号机。"""
    from .execution import dispatch_task

    try:
        return dispatch_task(task_id, principal.actor)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc


@router.get("/tasks/{task_id}")
async def get_task(task_id: str, principal: Principal = Depends(require_clinical_access)):
    try:
        return store.get_task(task_id, principal.actor)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


@router.post("/tasks/{task_id}/transition")
async def transition_task(task_id: str, data: TaskTransition, principal: Principal = Depends(require_clinical_access)):
    # 完成任务（含临床决策支持的人工复核落点）需临床医师及以上角色
    if data.to_status == "completed" and ROLE_LEVELS[principal.role] < ROLE_LEVELS["clinician"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "完成任务需 clinician 及以上角色")
    try:
        return store.transition_task(task_id, data, principal.actor)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


@router.get("/audit/verify")
async def verify_audit(_: Principal = Depends(require_role("admin"))):
    return store.verify_audit_chain()
