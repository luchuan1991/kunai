"""本机大模型连接设置：服务商 / 端点 / 模型 / 密钥。

优先级：本文件（用户在前端填的） > 环境变量 > 内置默认
理由：用户既然在前端点过「保存」，就应当以他填的为准；环境变量留给批量部署的同学。

安全说明（必须让用户知道）
    - 密钥明文存在 var/llm_settings.json，只有本机进程能读（Windows 上 chmod 不生效）；
    - 接口永远不回传密钥，只回传"是否已设置 + 末四位"；
    - 不要把 var/ 放进共享盘或提交进 git（.gitignore 已排除）。
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from .config import VAR_DIR

SETTINGS = VAR_DIR / "llm_settings.json"
_cache: dict = {"mtime": 0.0, "data": {}}


def _read() -> dict:
    try:
        mt = SETTINGS.stat().st_mtime
    except OSError:
        return {}
    if _cache["mtime"] == mt:
        return _cache["data"]
    try:
        data = json.loads(SETTINGS.read_text(encoding="utf-8"))
    except Exception:                                            # noqa: BLE001
        data = {}
    _cache.update({"mtime": mt, "data": data if isinstance(data, dict) else {}})
    return _cache["data"]


def get(key: str, default: str = "") -> str:
    data = _read()
    v = data.get(key)
    if isinstance(v, str) and v.strip():
        return v.strip()
    return default


def effective(kind: str) -> str:
    """kind: base_url | api_key | model | provider"""
    file_val = get(kind)
    if file_val:
        return file_val
    env = {
        "base_url": "KUNAI_LLM_BASE_URL",
        "api_key": "KUNAI_LLM_API_KEY",
        "model": "KUNAI_LLM_MODEL",
        "provider": "KUNAI_LLM_PROVIDER",
    }.get(kind)
    if env:
        v = os.getenv(env, "").strip()
        if v:
            return v
    if kind == "api_key":
        return "EMPTY"
    return ""


def save(payload: dict) -> dict:
    """只接受白名单字段；空串表示"清掉这一项，回落到环境变量"。"""
    cur = dict(_read())
    for k in ("provider", "base_url", "api_key", "model"):
        if k in payload and payload[k] is not None:
            v = str(payload[k]).strip()
            if v:
                cur[k] = v
            else:
                cur.pop(k, None)
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps(cur, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        SETTINGS.chmod(0o600)
    except OSError:
        pass
    _cache["mtime"] = 0.0          # 让下一次读取重新加载
    return public()


def public() -> dict:
    key = effective("api_key")
    has_key = bool(key) and key != "EMPTY"
    return {
        "provider": effective("provider"),
        "base_url": effective("base_url"),
        "model": effective("model"),
        "has_key": has_key,
        "key_hint": ("****" + key[-4:]) if has_key and len(key) > 4 else ("已设置" if has_key else ""),
        "from_file": bool(_read()),
        "path": str(SETTINGS),
    }
