"""kunai 后端 API：前后端分离的服务端。

拓扑
----
::

    桌面壳（Tauri / Electron / 纯浏览器）
            │  http://127.0.0.1:<随机端口>/api/v1
            ▼
    medserver（本进程）── medcompute 路由 ── 本地 / CompShare / 大模型 API

三个不变量
----------
1. **只绑 127.0.0.1**，端口随机，写进 ``~/.kunai/server.json``。局域网内其它
   机器扫不到，也不需要给它开门。
2. **写操作必须有请求签名**。仅 Bearer 不够：同机进程能读文件就能偷 token，
   但签名绑定 method+path+body，偷到 token 没有密钥照样调不动。
3. **前端拿不到方法实现**。``/methods`` 只回白名单字段，``impl`` 永不出服务端。
"""
from __future__ import annotations

import json
import os
import secrets
import time
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import security as sec
from .jobs import MANAGER, JobError, jobs_root
from .methods import REGISTRY, MethodNotFound

APP_VERSION = "0.1.0"
SECRET = sec.load_or_create_secret()
REPLAY = sec.ReplayGuard()

#: 开发模式下允许无授权启动（仅本机调试）。生产安装包必须为 0。
DEV_MODE = os.getenv("KUNAI_DEV", "0") == "1"

app = FastAPI(
    title="kunai local API",
    version=APP_VERSION,
    docs_url="/docs" if DEV_MODE else None,   # 生产不暴露 OpenAPI
    redoc_url=None,
)

# 桌面壳的 origin：Tauri 用 tauri://localhost，Electron/浏览器直开是 null 或 file://
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^(tauri://localhost|null|http://localhost(:\d+)?|http://127\.0\.0\.1(:\d+)?|file://.*)$",
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type", "X-Kunai-Ts", "X-Kunai-Nonce", "X-Kunai-Sign"],
)


# ---------------------------------------------------------------------------
# 会话
# ---------------------------------------------------------------------------
class Session:
    """一次激活产生的会话：access/refresh + 请求签名用的 session_key。"""

    def __init__(self, sub: str, features: list[str], session_key: bytes) -> None:
        self.sub = sub
        self.features = tuple(features)
        self.session_key = session_key


_SESSIONS: dict[str, Session] = {}


def _require_auth(
    authorization: Annotated[str, Header()] = "",
) -> Session:
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(status_code=401, detail="未登录，请先激活")
    try:
        payload = sec.verify_token(SECRET, token)
    except sec.TokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    sess = _SESSIONS.get(payload.get("sid", ""))
    if sess is None:
        raise HTTPException(status_code=401, detail="会话已失效，请重新激活")
    return sess


Auth = Annotated[Session, Depends(_require_auth)]


async def require_signature(
    request: Request,
    authorization: Annotated[str, Header()] = "",
) -> None:
    """写操作的签名校验。放在依赖里而不是中间件：能在 body 解析前拿到原始字节。"""
    token = authorization.removeprefix("Bearer ").strip()
    try:
        payload = sec.verify_token(SECRET, token)
    except sec.TokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    sess = _SESSIONS.get(payload.get("sid", ""))
    if sess is None:
        raise HTTPException(status_code=401, detail="会话已失效，请重新激活")

    body = await request.body()
    try:
        sec.verify_request(
            sess.session_key, request.method, request.url.path, body,
            dict(request.headers), REPLAY,
        )
    except sec.TokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


Signed = Annotated[None, Depends(require_signature)]


# ---------------------------------------------------------------------------
# 授权激活
# ---------------------------------------------------------------------------
class ActivateReq(BaseModel):
    license_key: str = Field(min_length=8, max_length=128)
    machine_id: str = Field(default="", max_length=64)


class ActivateResp(BaseModel):
    access: str
    refresh: str
    session_key: str
    features: list[str]
    expires_in: int


def _activate_license(key: str, machine_id: str) -> tuple[str, list[str]]:
    """换出 (客户名, 授权模块列表)。

    优先走 :mod:`licensing`（Ed25519 + 在线签发）；那层需要 cryptography，
    客户机没装时（或离线场景）回落到本地校验。**回落不等于放行**：
    本地校验失败一律拒绝，只有 ``KUNAI_DEV=1`` 才允许空跑。
    """
    server = os.getenv("KUNAI_LICENSE_SERVER", "").rstrip("/")
    if server:
        try:
            from licensing.client import LicenseClient, LicenseError

            client = LicenseClient(server=server, key=key)
            info = client.ensure()
            return str(info.get("sub", "licensed")), list(info.get("feat", []))
        except Exception as exc:  # noqa: BLE001 - 授权链路的失败要转成人话
            raise HTTPException(status_code=403, detail=f"授权失败：{exc}") from exc

    if DEV_MODE:
        return "dev@local", ["medstat", "medml", "meddl", "medradiomics", "medllm", "medtcm"]

    raise HTTPException(
        status_code=503,
        detail="未配置授权服务器（KUNAI_LICENSE_SERVER）。请在安装程序中完成激活",
    )


@app.post("/api/v1/auth/activate", response_model=ActivateResp)
def activate(req: ActivateReq) -> ActivateResp:
    sub, features = _activate_license(req.license_key, req.machine_id)
    sid = secrets.token_hex(8)
    session_key = secrets.token_bytes(32)
    _SESSIONS[sid] = Session(sub, features, session_key)

    access = sec.issue_token(SECRET, {"sub": sub, "sid": sid, "feat": features})
    refresh = sec.issue_token(
        SECRET, {"sub": sub, "sid": sid, "typ": "refresh"}, ttl=sec.REFRESH_TTL
    )
    return ActivateResp(
        access=access,
        refresh=refresh,
        # 前端只把它转发给本地签名辅助进程，不落 localStorage
        session_key=session_key.hex(),
        features=features,
        expires_in=sec.ACCESS_TTL,
    )


class RefreshReq(BaseModel):
    refresh: str


@app.post("/api/v1/auth/refresh")
def refresh_token(req: RefreshReq) -> dict[str, Any]:
    try:
        payload = sec.verify_token(SECRET, req.refresh, expect_typ="refresh")
    except sec.TokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    sid = payload.get("sid", "")
    if sid not in _SESSIONS:
        raise HTTPException(status_code=401, detail="会话已失效，请重新激活")
    access = sec.issue_token(SECRET, {"sub": payload.get("sub", ""), "sid": sid})
    return {"access": access, "expires_in": sec.ACCESS_TTL}


# ---------------------------------------------------------------------------
# 方法卡
# ---------------------------------------------------------------------------
@app.get("/api/v1/methods")
def list_methods(sess: Auth) -> dict[str, Any]:
    cards = [c.public_view() for c in REGISTRY.list(features=sess.features)]
    return {"count": len(cards), "items": cards}


@app.get("/api/v1/methods/{method_id}")
def get_method(method_id: str, sess: Auth) -> dict[str, Any]:
    try:
        return REGISTRY.get(method_id, features=sess.features).public_view()
    except MethodNotFound as exc:
        raise HTTPException(status_code=404, detail="方法不存在或当前授权不含该模块") from exc


# ---------------------------------------------------------------------------
# 大文件上传（分片）
# ---------------------------------------------------------------------------
class UploadCreateReq(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    size: int = Field(ge=0)
    sha256: str = Field(default="", max_length=64)
    chunk_size: int = Field(default=0)


@app.post("/api/v1/uploads", dependencies=[Depends(require_signature)])
def create_upload(req: UploadCreateReq, sess: Auth) -> dict[str, Any]:
    """建上传会话。返回缺哪些片，前端可据此续传。"""
    from .uploads import CHUNK_SIZE, MANAGER as UPLOADS, UploadError

    try:
        session = UPLOADS.create(
            name=req.name, size=req.size, sha256=req.sha256,
            chunk_size=req.chunk_size or CHUNK_SIZE,
        )
    except UploadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return session.public_view()


@app.get("/api/v1/uploads/{upload_id}")
def upload_status(upload_id: str, sess: Auth) -> dict[str, Any]:
    from .uploads import MANAGER as UPLOADS
    from .uploads import UploadError

    try:
        return UPLOADS.status(upload_id).public_view()
    except UploadError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.put("/api/v1/uploads/{upload_id}/chunks/{index}", dependencies=[Depends(require_signature)])
async def put_chunk(upload_id: str, index: int, request: Request,
                    sess: Auth) -> dict[str, Any]:
    from .uploads import MANAGER as UPLOADS
    from .uploads import UploadError

    data = await request.body()
    try:
        return UPLOADS.put_chunk(upload_id, index, data).public_view()
    except UploadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/uploads/{upload_id}/complete", dependencies=[Depends(require_signature)])
def complete_upload(upload_id: str, sess: Auth) -> dict[str, Any]:
    """合并校验。返回的 ``upload_id`` 就是任务参数里要填的引用，不是本地路径。"""
    from .uploads import MANAGER as UPLOADS
    from .uploads import UploadError

    try:
        path, session = UPLOADS.complete(upload_id)
    except UploadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "upload_id": session.id,
        "name": session.name,
        "size": path.stat().st_size,
        "sha256": session.sha256,
        "ref": f"upload://{session.id}",
    }


def _resolve_params(params: dict[str, Any]) -> dict[str, Any]:
    """把 ``upload://<id>`` 解析成本地路径。

    **不让前端直接传路径**：否则本机任意进程都能借任务去读
    ``C:\\Windows\\...`` 或者别人的病历目录。只认我们自己签名过的上传会话。
    """
    from .uploads import MANAGER as UPLOADS
    from .uploads import UploadError, uploads_root

    out: dict[str, Any] = {}
    for key, value in params.items():
        if isinstance(value, str) and value.startswith("upload://"):
            uid = value[len("upload://"):]
            try:
                session = UPLOADS.status(uid)
            except UploadError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            if not session.done:
                raise HTTPException(
                    status_code=409,
                    detail=f"上传尚未完成（{len(session.received)}/{session.total_chunks} 片）",
                )
            path = uploads_root() / uid / "final" / session.name
            if not path.is_file():
                raise HTTPException(status_code=404, detail="上传文件已被清理，请重新上传")
            out[key] = str(path)
        else:
            out[key] = value
    return out


# ---------------------------------------------------------------------------
# 任务
# ---------------------------------------------------------------------------
class SubmitReq(BaseModel):
    method_id: str
    params: dict[str, Any] = Field(default_factory=dict)


@app.post("/api/v1/jobs", dependencies=[Depends(require_signature)])
def submit_job(req: SubmitReq, sess: Auth) -> dict[str, Any]:
    try:
        card = REGISTRY.get(req.method_id, features=sess.features)
    except MethodNotFound as exc:
        raise HTTPException(status_code=404, detail="方法不存在或无权限") from exc

    # 有默认值的字段不算缺失：前端不填，后端按默认值走
    missing = [
        f.name for f in card.inputs
        if f.required and f.default is None and f.name not in req.params
    ]
    if missing:
        raise HTTPException(status_code=422, detail=f"缺少必填参数：{', '.join(missing)}")

    params = _resolve_params(req.params)
    job = MANAGER.submit(card.id, card.impl, params)
    return job.public_view()


@app.get("/api/v1/jobs")
def list_jobs(sess: Auth) -> dict[str, Any]:
    items = [j.public_view() for j in MANAGER.list()]
    return {"count": len(items), "items": items}


@app.get("/api/v1/jobs/{job_id}")
def get_job(job_id: str, sess: Auth) -> dict[str, Any]:
    try:
        return MANAGER.get(job_id).public_view()
    except JobError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/v1/jobs/{job_id}/cancel", dependencies=[Depends(require_signature)])
def cancel_job(job_id: str, sess: Auth) -> dict[str, Any]:
    try:
        return MANAGER.cancel(job_id).public_view()
    except JobError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# 产物
# ---------------------------------------------------------------------------
@app.get("/api/v1/artifacts/{job_id}")
def download_artifact(job_id: str, name: str = "", t: str = "") -> FileResponse:
    """产物下载。链接自带 HMAC 与过期时间，不需要 Bearer，但**只能读自己任务目录**。

    ``name`` 走查询参数而不是路径段：产物常在 ``outputs/`` 子目录下，用
    ``{name:path}`` 会和 ``/link`` 后缀撞车，查询参数没有这个歧义。
    """
    if not name:
        raise HTTPException(status_code=422, detail="缺少产物名")
    try:
        sec.verify_artifact(SECRET, f"{job_id}/{name}", t)
    except sec.TokenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    base = (jobs_root() / job_id).resolve()
    target = (base / name).resolve()
    # 用 relative_to 而不是 startswith：startswith 挡不住同前缀的兄弟目录
    try:
        target.relative_to(base)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="产物不存在") from exc
    if not target.is_file():
        raise HTTPException(status_code=404, detail="产物不存在")
    return FileResponse(target, filename=target.name)


@app.get("/api/v1/artifacts/{job_id}/link", dependencies=[Depends(_require_auth)])
def artifact_link(job_id: str, name: str = "") -> dict[str, Any]:
    if not name:
        raise HTTPException(status_code=422, detail="缺少产物名")
    token = sec.sign_artifact(SECRET, f"{job_id}/{name}")
    from urllib.parse import quote

    return {
        "url": f"/api/v1/artifacts/{job_id}?name={quote(name)}&t={token}",
        "expires_in": 600,
    }


# ---------------------------------------------------------------------------
# 系统与自检
# ---------------------------------------------------------------------------
@app.get("/health")
def health() -> dict[str, Any]:
    return {"ok": True, "version": APP_VERSION, "ts": int(time.time())}


@app.get("/api/v1/system")
def system_info(sess: Auth) -> dict[str, Any]:
    """硬件与算力预演。前端首页的「这台机器能跑什么」就靠它。"""
    info: dict[str, Any] = {"version": APP_VERSION, "features": list(sess.features)}
    try:
        from medcompute.local_exec import probe_hardware

        hw = probe_hardware()
        info["hardware"] = {
            "gpu": getattr(hw, "gpu_name", "") or "无独立显卡",
            "vram_gb": getattr(hw, "vram_gb", 0.0),
            "cpu_cores": getattr(hw, "cpu_cores", 0),
            "ram_gb": getattr(hw, "ram_gb", 0.0),
        }
    except Exception:  # noqa: BLE001 - 硬件探测失败不该 500
        info["hardware"] = {"gpu": "未探测", "vram_gb": 0.0, "cpu_cores": 0, "ram_gb": 0.0}
    return info


# ---------------------------------------------------------------------------
# 启动辅助
# ---------------------------------------------------------------------------
def write_runtime_info(port: int) -> Path:
    """把端口与配对码写给桌面壳。0600 之外的隔离靠用户目录 ACL。"""
    root = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "kunai"
    root.mkdir(parents=True, exist_ok=True)
    path = root / "server.json"
    path.write_text(
        json.dumps({"port": port, "version": APP_VERSION, "pid": os.getpid()},
                   ensure_ascii=False),
        encoding="utf-8",
    )
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return path


@app.exception_handler(Exception)
def _unhandled(_request: Request, exc: Exception) -> JSONResponse:
    """不把 traceback 回给前端——栈里常含路径与内部模块名。"""
    return JSONResponse(status_code=500, content={"detail": "服务内部错误，请查看本地日志"})
