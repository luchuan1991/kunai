"""平台模型配置。可同时保存多家服务商的 Key，同一时间只有一家生效。

顶层的 provider / base_url / model / key_enc 是正在使用的那一家；其余已保存的服务商
放在 ``saved``。密钥按「服务商 + 地址」绑定加密，切换时只挪动密文，不重新加密。
只有服务进程能解出密钥，接口只回传「是否已设置」。
"""
from __future__ import annotations

import json
import os
import time
from threading import RLock

from . import config, llm_providers
from kunai_std.llm import vault

SETTINGS = config.VAR_DIR / "llm_settings.json"
_lock = RLock()
_FIELDS = ("provider", "base_url", "model")
_PROFILE = (*_FIELDS, "key_enc", "updated_at")
_SAVED = "saved"


def _write(data: dict) -> None:
    vault.atomic_write(SETTINGS, json.dumps(data, ensure_ascii=False, indent=1).encode())


def _meta(data: dict) -> dict:
    return {k: str(data.get(k) or os.getenv("KUNAI_LLM_" + k.upper(), "")).strip()
            for k in _FIELDS}


def _binding(data: dict) -> tuple[str, str, str]:
    meta = _meta(data)
    return "platform", meta["provider"], meta["base_url"].rstrip("/")


def _protocol(provider: str) -> str:
    return (llm_providers.get(provider) or {}).get("protocol", "openai")


def _protect(data: dict, key: str) -> None:
    if not key or key == "EMPTY":
        data.pop("key_enc", None)
        return
    _, provider, base = _binding(data)
    if not base:
        raise ValueError("请为平台密钥指定模型地址")
    data["base_url"] = vault.endpoint(base)
    if provider:
        data["provider"] = provider
    blob = vault.seal(key, *_binding(data))
    if vault.unseal(blob, *_binding(data)) != key:
        raise vault.KeyProtectionError()
    data["key_enc"] = blob


def _read() -> dict:
    with _lock:
        try:
            data = json.loads(SETTINGS.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            return {}
        except (ValueError, OSError):
            raise vault.KeyProtectionError() from None
        if not isinstance(data, dict) or not isinstance(data.get(_SAVED, {}), dict):
            raise vault.KeyProtectionError()
        if "api_key" in data:
            _protect(data, str(data.pop("api_key") or "").strip())
            _write(data)
        return data


def _env_key(data: dict) -> str:
    key = os.getenv("KUNAI_LLM_API_KEY", "").strip()
    if key and key != "EMPTY":
        _, provider, base = _binding({})
        if base and _binding(data)[2] == base and (not provider or _binding(data)[1] == provider):
            return key
    return ""


def _stash(data: dict) -> None:
    """把正在使用的那一家挪进 saved。没有服务商名或没有地址的记录无法再绑定，直接丢弃。"""
    pid = str(data.get("provider") or "").strip()
    profile = {k: data.pop(k) for k in _PROFILE if data.get(k)}
    for k in _PROFILE:
        data.pop(k, None)
    if pid and (profile.get("base_url") or profile.get("key_enc")):
        data.setdefault(_SAVED, {})[pid] = profile


def _switch(data: dict, provider: str) -> None:
    if provider == str(data.get("provider") or "").strip():
        return
    _stash(data)
    saved = data.get(_SAVED) or {}
    # 第一次切到某家时用它的预设地址；没有预设（自定义）时留空，由调用方填写
    preset = (llm_providers.get(provider) or {}).get("base_url", "")
    fresh = {"provider": provider, **({"base_url": preset} if preset else {})}
    data.update(saved.pop(provider, None) or fresh)
    if not saved:
        data.pop(_SAVED, None)


def connection() -> dict:
    """Resolve the endpoint and credential from the same settings snapshot."""
    data = _read()
    out = _meta(data)
    key = vault.unseal(data["key_enc"], *_binding(data)) if data.get("key_enc") else _env_key(data)
    if out["base_url"]:
        out["base_url"] = vault.endpoint(out["base_url"], keyed=bool(key))
    return {**out, "api_key": key or "EMPTY", "protocol": _protocol(out["provider"])}


def effective(kind: str) -> str:
    if kind == "api_key":
        return connection()["api_key"]
    return public().get(kind, "") if kind in _FIELDS else ""


def _apply(cur: dict, payload: dict) -> None:
    provider = str(payload.get("provider") or "").strip()
    if provider and provider != _meta(cur)["provider"]:
        _switch(cur, provider)
    old = _binding(cur)
    had_key = cur.get("key_enc") or _env_key(cur)
    before = {k: cur.get(k) for k in _PROFILE}
    for k in _FIELDS:
        if payload.get(k) is not None:
            value = str(payload[k]).strip()
            if value:
                cur[k] = value
            else:
                cur.pop(k, None)
    if payload.get("api_key") is not None:
        _protect(cur, str(payload["api_key"]).strip())
    elif had_key and _binding(cur) != old:
        raise ValueError("更换服务商或模型地址时，请重新填写对应的 API Key")
    if cur.get("base_url"):
        cur["base_url"] = vault.endpoint(cur["base_url"], keyed=bool(cur.get("key_enc") or _env_key(cur)))
    if {k: cur.get(k) for k in _PROFILE} != before:
        cur["updated_at"] = time.time()


def save(payload: dict) -> dict:
    """保存并启用。payload 里换了服务商时，原来那一家的 Key 留在已保存列表里。"""
    with _lock:
        cur = _read()
        _apply(cur, payload)
        _write(cur)
        return public()


def save_profile(provider: str, payload: dict, activate: bool = False) -> dict:
    """保存某一家。activate=False 时不改变正在使用的服务商。"""
    with _lock:
        cur = _read()
        previous = _meta(cur)["provider"]
        _apply(cur, {**payload, "provider": provider})
        if not activate and previous and previous != provider:
            _switch(cur, previous)
        _write(cur)
        return public()


def activate(provider: str) -> dict:
    with _lock:
        cur = _read()
        if provider != _meta(cur)["provider"] and provider not in (cur.get(_SAVED) or {}):
            raise ValueError("还没有保存这家服务商")
        _switch(cur, provider)
        _write(cur)
        return public()


def remove(provider: str) -> None:
    with _lock:
        cur = _read()
        if provider == _meta(cur)["provider"]:
            raise ValueError("正在使用的服务商不能删除，请先切换到其他服务商")
        saved = cur.get(_SAVED) or {}
        if provider not in saved:
            raise ValueError("还没有保存这家服务商")
        del saved[provider]
        if not saved:
            cur.pop(_SAVED, None)
        _write(cur)


def credentials(provider: str) -> dict:
    """测试连接用：返回某一家的地址、密钥和协议。只在服务进程内使用。"""
    data = _read()
    if provider == _meta(data)["provider"]:
        cfg = connection()
        return {"base_url": cfg["base_url"], "api_key": cfg["api_key"], "protocol": cfg["protocol"]}
    profile = (data.get(_SAVED) or {}).get(provider)
    if not profile:
        raise ValueError("还没有保存这家服务商")
    key = vault.unseal(profile["key_enc"], *_binding(profile)) if profile.get("key_enc") else ""
    return {"base_url": profile.get("base_url", ""), "api_key": key or "EMPTY",
            "protocol": _protocol(provider)}


def saved_list() -> dict[str, dict]:
    """已保存的服务商（不含密钥）。正在使用的那一家 active=True。"""
    data = _read()
    rows = {pid: {"provider": pid, "base_url": p.get("base_url", ""), "model": p.get("model", ""),
                  "has_key": bool(p.get("key_enc")), "active": False,
                  "updated_at": float(p.get("updated_at") or 0)}
            for pid, p in (data.get(_SAVED) or {}).items()}
    current = public()
    if current["provider"]:
        rows[current["provider"]] = {
            "provider": current["provider"], "base_url": current["base_url"], "model": current["model"],
            "has_key": current["has_key"], "active": True, "updated_at": float(data.get("updated_at") or 0)}
    return rows


def public() -> dict:
    data = _read()
    meta = _meta(data)
    has_key = bool(data.get("key_enc") or _env_key(data))
    if meta["base_url"]:
        meta["base_url"] = vault.endpoint(meta["base_url"], keyed=has_key)
    return {**meta, "has_key": has_key, "key_hint": "已设置" if has_key else "",
            "from_file": bool(data), "saved": sorted((data.get(_SAVED) or {}).keys())}
