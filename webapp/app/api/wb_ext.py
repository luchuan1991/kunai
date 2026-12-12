"""科研工作台扩展接口：工作区校验、资料库、只读分享、提示词增强。

为什么单独一个文件而不是塞进 chat.py
------------------------------------
chat.py 只管「把消息发给模型」，这里管「工作台周边」：目录能不能写、资料存在哪、
分享链接怎么失效。两类事情的生命周期不同，混在一个文件里会让 chat.py 越来越难读。

数据落在 webapp/var/wb/ 下，都是本机文件，不上传任何外部服务：
  var/wb/library/   上传的原文与索引 index.json
  var/wb/shares/    分享快照，一 token 一文件，删除即撤销
"""
from __future__ import annotations

import html
import io
import json
import os
import re
import secrets
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile, Depends
from ..auth_dep import current_user
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from .chat import _extract_text

router = APIRouter(prefix="/api/wb", tags=["workbench-ext"])

_VAR = Path(__file__).resolve().parents[2] / "var" / "wb"
_LIB = _VAR / "library"
_SHARE = _VAR / "shares"
for _d in (_LIB, _SHARE):
    _d.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------------------- #
# 工作区目录校验
# --------------------------------------------------------------------------- #
# 规则：用户主目录与所有非系统盘可写；系统盘根、Windows/Program Files/ProgramData
# 以及类 Unix 的 /System /usr /etc 一律只读；凭据目录需二次确认。
SYSTEM_DIRS_WIN = ("c:/windows", "c:/program files", "c:/program files (x86)",
                   "c:/programdata", "c:/$recycle.bin", "c:/recovery")
SYSTEM_DIRS_NIX = ("/system", "/library", "/usr", "/etc", "/var", "/bin", "/sbin",
                   "/boot", "/opt", "/private", "/dev", "/proc")
SENSITIVE_DIRS = (".ssh", ".aws", ".gnupg", ".docker", ".kube")


def _norm(p: Path) -> str:
    return str(p).replace("\\", "/").lower()


def _readonly_reason(path: Path) -> str:
    """返回只读原因，空串表示规则上允许写。"""
    s = _norm(path)
    home = _norm(Path.home())
    if os.name == "nt":
        sysdrive = (os.environ.get("SystemDrive") or "C:").lower() + "/"
        for pre in SYSTEM_DIRS_WIN:
            if s == pre or s.startswith(pre + "/"):
                return "位于系统目录（%s），按规则只读" % pre
        if s.startswith(sysdrive) and not (s == home or s.startswith(home + "/")):
            return "位于系统盘，按规则只读；如需写入请选择用户主目录或其他磁盘"
    else:
        for pre in SYSTEM_DIRS_NIX:
            if s == pre or s.startswith(pre + "/"):
                return "位于系统目录（%s），按规则只读" % pre
    return ""


def _needs_confirm(path: Path) -> str:
    s = _norm(path)
    for d in SENSITIVE_DIRS:
        if ("/" + d) in s or s.endswith("/" + d):
            return "凭据目录（%s），需二次确认" % d
    return ""


class PathBody(BaseModel):
    path: str


@router.post("/workspace/check")
def workspace_check(body: PathBody, user: dict = Depends(current_user)) -> dict[str, Any]:
    """校验分组绑定的目录。写探针只建一个临时文件，随即删除。"""
    raw = (body.path or "").strip()
    if not raw:
        raise HTTPException(400, "路径为空")
    p = Path(os.path.expanduser(raw))
    if not p.exists():
        return {"ok": False, "state": "missing", "path": str(p),
                "note": "目录不存在，可能是移动、卸载或网络盘未连接"}
    if not p.is_dir():
        return {"ok": False, "state": "not_dir", "path": str(p), "note": "这不是文件夹"}
    reason = _readonly_reason(p)
    confirm = _needs_confirm(p)
    writable = True
    probe_note = ""
    if reason:
        writable = False
    else:
        probe = p / (".kunai_probe_%d" % time.time_ns())
        try:
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
        except Exception as exc:  # 权限不足 / 只读挂载
            writable = False
            probe_note = "%s: %s" % (type(exc).__name__, exc)
    # 磁盘余量：样本量大时用户会在意，顺手给出
    free_gb = None
    try:
        free_gb = round(shutil.disk_usage(str(p)).free / (1024 ** 3), 1)
    except Exception:
        pass
    return {
        "ok": True,
        "state": "ready" if writable else "readonly",
        "path": str(p),
        "writable": writable,
        "readonly_reason": reason,
        "confirm": confirm,
        "probe_note": probe_note,
        "free_gb": free_gb,
    }


# --------------------------------------------------------------------------- #
# 资料库
# --------------------------------------------------------------------------- #
def _lib_index() -> dict[str, Any]:
    f = _LIB / "index.json"
    if not f.exists():
        return {"items": []}
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return {"items": []}


def _lib_save(idx: dict[str, Any]) -> None:
    (_LIB / "index.json").write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")


def _safe_name(name: str) -> str:
    return re.sub(r"[^\w.\-\u4e00-\u9fff]+", "_", name)[:80] or "file"


@router.post("/library/upload")
async def library_upload(file: UploadFile = File(...), user: dict = Depends(current_user)) -> dict[str, Any]:
    raw = await file.read()
    if len(raw) > 40 * 1024 * 1024:
        raise HTTPException(413, "单个文件上限 40MB")
    name = file.filename or "未命名"
    suffix = Path(name).suffix.lower()
    text, kind = "", "bin"
    try:
        if suffix in {".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".log", ".py", ".r", ".xml"}:
            text, kind = _extract_text(name, suffix, raw)
        elif suffix in {".pdf", ".docx", ".xlsx", ".xlsm", ".pptx"}:
            text, kind = _extract_text(name, suffix, raw)
    except HTTPException:
        kind = "bin"
    except Exception:
        kind = "bin"
    iid = "lib_" + secrets.token_hex(6)
    (_LIB / (iid + "_" + _safe_name(name))).write_bytes(raw)
    (_LIB / (iid + ".txt")).write_text(text or "", encoding="utf-8")
    idx = _lib_index()
    item = {"id": iid, "name": name, "size": len(raw), "chars": len(text or ""),
            "kind": kind, "ts": int(time.time() * 1000)}
    idx["items"].insert(0, item)
    _lib_save(idx)
    return {"ok": True, "item": item}


@router.get("/library/list")
def library_list(q: str = "") -> dict[str, Any]:
    items = _lib_index()["items"]
    if q.strip():
        ql = q.strip().lower()
        hits = []
        for it in items:
            body = ""
            f = _LIB / (it["id"] + ".txt")
            if f.exists():
                try:
                    body = f.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    body = ""
            if ql in (it["name"] + " " + body).lower():
                pos = body.lower().find(ql)
                snippet = body[max(0, pos - 30): pos + 90].replace("\n", " ") if pos >= 0 else ""
                hits.append({**it, "snippet": snippet})
        return {"ok": True, "items": hits, "total": len(items)}
    return {"ok": True, "items": items, "total": len(items)}


@router.get("/library/item/{iid}")
def library_item(iid: str) -> dict[str, Any]:
    item = next((x for x in _lib_index()["items"] if x["id"] == iid), None)
    if not item:
        raise HTTPException(404, "资料不存在")
    f = _LIB / (iid + ".txt")
    text = f.read_text(encoding="utf-8", errors="ignore") if f.exists() else ""
    return {"ok": True, "item": item, "text": text[:20000]}


class IdBody(BaseModel):
    id: str


@router.post("/library/delete")
def library_delete(body: IdBody, user: dict = Depends(current_user)) -> dict[str, Any]:
    idx = _lib_index()
    item = next((x for x in idx["items"] if x["id"] == body.id), None)
    if not item:
        raise HTTPException(404, "资料不存在")
    for f in _LIB.glob(body.id + "*"):
        try:
            f.unlink()
        except Exception:
            pass
    idx["items"] = [x for x in idx["items"] if x["id"] != body.id]
    _lib_save(idx)
    return {"ok": True}


# --------------------------------------------------------------------------- #
# 只读分享
# --------------------------------------------------------------------------- #
class ShareBody(BaseModel):
    title: str = "未命名对话"
    msgs: list[dict[str, Any]] = []
    days: int = 7
    mode: str = "login"          # public / login / code
    watermark: bool = True
    download: bool = False


def _md(text: str) -> str:
    """只做最小转换：代码块、行内代码、加粗、换行。先转义再替换。"""
    parts = str(text or "").split("```")
    out = []
    for i, seg in enumerate(parts):
        if i % 2 == 1:
            body = re.sub(r"^[a-zA-Z0-9]*\n", "", seg)
            out.append("<pre>%s</pre>" % html.escape(body))
        else:
            s = html.escape(seg)
            s = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", s)
            s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
            out.append(s.replace("\n", "<br>"))
    return "".join(out)


@router.post("/share/create")
def share_create(body: ShareBody, user: dict = Depends(current_user)) -> dict[str, Any]:
    token = secrets.token_urlsafe(12)
    rec = {
        "token": token,
        "title": body.title,
        "msgs": [{"role": m.get("role", "user"), "text": str(m.get("content") or m.get("text") or "")[:20000]}
                 for m in body.msgs][-60:],
        "mode": body.mode,
        "watermark": body.watermark,
        "download": body.download,
        "created": int(time.time()),
        "expire": int(time.time()) + body.days * 86400 if body.days else 0,
    }
    (_SHARE / (token + ".json")).write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "token": token, "url": "/api/wb/share/%s" % token,
            "expire": rec["expire"]}


@router.post("/share/revoke")
def share_revoke(user: dict = Depends(current_user)) -> dict[str, Any]:
    n = 0
    for f in _SHARE.glob("*.json"):
        try:
            f.unlink()
            n += 1
        except Exception:
            pass
    return {"ok": True, "revoked": n}


@router.get("/share/{token}", response_class=HTMLResponse)
def share_view(token: str) -> HTMLResponse:
    f = _SHARE / (token + ".json")
    if not f.exists():
        return HTMLResponse(_share_shell("链接不存在或已撤销", "<p class='empty'>该链接已被撤销，请联系分享者重新生成。</p>"), status_code=404)
    try:
        rec = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return HTMLResponse(_share_shell("链接无效", "<p class='empty'>快照读取失败。</p>"), status_code=500)
    if rec.get("expire") and time.time() > rec["expire"]:
        return HTMLResponse(_share_shell("链接已过期", "<p class='empty'>该链接已过期，请联系分享者重新生成。</p>"), status_code=410)

    wm = ""
    if rec.get("watermark"):
        tiles = "".join("<span>仅供内部查看</span>" for _ in range(60))
        wm = "<div class='wm'>%s</div>" % tiles
    rows = []
    for m in rec["msgs"]:
        who = "你" if m["role"] == "user" else "kunai"
        rows.append("<div class='sm'><div class='r'>%s</div><div>%s</div></div>"
                    % (who, _md(m["text"])))
    mode_cn = {"public": "公开链接", "login": "需登录", "code": "提取码"}.get(rec.get("mode"), "需登录")
    body = ("<div class='sh'>只读分享 · %s · %s · %s</div>%s"
            "<div class='note'>此页不可继续对话、不可修改文件；%s</div>"
            % (html.escape(rec["title"]), mode_cn,
               time.strftime("%Y-%m-%d %H:%M", time.localtime(rec["created"])),
               "".join(rows), "允许下载产物" if rec.get("download") else "下载已关闭"))
    return HTMLResponse(_share_shell(rec["title"], body, wm))


def _share_shell(title: str, body: str, wm: str = "") -> str:
    return (
        "<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<meta name='robots' content='noindex,nofollow'>"
        "<title>%s · 只读分享</title><style>"
        "body{margin:0;background:#fff;color:#1c1d21;font:14px/1.7 'PingFang SC','Microsoft YaHei',system-ui,sans-serif}"
        ".page{max-width:760px;margin:0 auto;padding:28px 20px 60px;position:relative;z-index:1}"
        ".sh{font-size:12px;color:#8f939e;border-bottom:1px solid #e8eaee;padding-bottom:12px;margin-bottom:18px}"
        ".sm{border:1px solid #e8eaee;border-radius:8px;padding:12px;margin-bottom:10px}"
        ".sm .r{font-size:11px;color:#8f939e;margin-bottom:4px}"
        "pre{background:#1f2430;color:#eef1f7;padding:10px 12px;border-radius:6px;overflow:auto;font-size:12px}"
        "code{background:#f1f2f5;padding:1px 4px;border-radius:3px}"
        ".note{margin-top:18px;font-size:12px;color:#8f939e}"
        ".empty{color:#8f939e;text-align:center;padding:60px 0}"
        ".wm{position:fixed;inset:0;pointer-events:none;overflow:hidden;opacity:.05;font-size:22px;"
        "display:flex;flex-wrap:wrap;gap:60px 40px;padding:20px;transform:rotate(-18deg) scale(1.3);color:#000}"
        "</style></head><body>%s<div class='page'><h2>%s</h2>%s</div></body></html>"
        % (html.escape(title), wm, html.escape(title), body)
    )


# --------------------------------------------------------------------------- #
# 提示词增强
# --------------------------------------------------------------------------- #
class EnhanceBody(BaseModel):
    text: str
    mode: str = "general"


@router.post("/enhance")
def enhance(body: EnhanceBody, user: dict = Depends(current_user)) -> dict[str, Any]:
    """把口语化需求改写成结构化研究指令。

    没连模型时不做假动作，直接返回 ok=False，前端降级为本地规则补齐，
    界面必须让用户知道这是「模板补齐」而不是模型改写。
    """
    src = (body.text or "").strip()
    if not src:
        raise HTTPException(400, "内容为空")
    if len(src) > 4000:
        raise HTTPException(413, "内容过长")
    try:
        from .chat import _api_key, _base_url, _model
        base, key, model = _base_url(), _api_key(), _model()
        if not base:
            return {"ok": False, "reason": "未配置模型端点"}
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": "你是医学科研写作助手。把用户的研究需求改写成更清晰的指令，"
                                             "补全研究要素：对象、暴露或干预、对照、结局、时间窗、数据类型。"
                                             "只输出改写后的文本，不要解释，不要加前后缀，控制在 300 字内。"},
                {"role": "user", "content": src},
            ],
            "temperature": 0.2,
            "stream": False,
        }
        import urllib.request
        req = urllib.request.Request(
            base.rstrip("/") + "/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + (key or "EMPTY")},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310
            data = json.loads(resp.read().decode("utf-8"))
        text = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        text = text.strip()
        if not text:
            return {"ok": False, "reason": "模型返回为空"}
        return {"ok": True, "text": text, "by": "model"}
    except Exception as exc:
        return {"ok": False, "reason": "%s: %s" % (type(exc).__name__, exc)}
