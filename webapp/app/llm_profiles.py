"""多厂商模型配置：同时保存多家、按用途路由、密钥按绑定加密。

与 ``llm_config`` 的关系
------------------------
``llm_config`` 是**单活**设计：顶层字段是"正在使用的那一家"，其余塞在 ``saved``。
它服务的是"一个平台配一个模型"这个旧口径，切换要来回倒腾密文。

本模块补的是另一个需求：**同时启用多家不同厂商**（例如 deepseek 做推理、
codex 做写作），按用途自动路由，而不是只能选一家。两者共存：

* ``llm_config`` 仍是**平台默认**与旧接口的兼容层；
* 本模块在它之上加一层 profiles 与路由表，路由不到时回落到 ``llm_config``。

为什么不用同一张表
------------------
``llm_config`` 的密钥绑定是 ``("platform", provider, base_url)``，
本模块用 ``("profile", profile_id, provider, base_url)``——多一段 profile_id，
这样两个 profile 指向同一服务商的不同端点时，密文互不可解。
绑定串多一段不是冗余，是让"换端点"这件事必须重新提供密钥。

路由口径
--------
``purpose`` 是用途而不是模型名：智能体按"这一步要干什么"选厂商，
用户不需要知道背后是 deepseek 还是 codex。用途分四类：

* ``reasoning``  规划、假设生成、证据审查 —— 要推理能力
* ``writing``    成稿、润色、综述 —— 要中文表达
* ``vision``     看截图、看图 —— 要多模态
* ``fast``       分类、抽取、格式化 —— 要便宜快

匹配顺序：**显式指定 profile > 用途路由 > 平台默认**。任何一步失败都回落，
不让"路由配错"变成"整个平台不能对话"。
"""

from __future__ import annotations

import json
import os
import time
from threading import RLock
from typing import Any

from . import config, llm_config, llm_providers
from kunai_std.llm import vault

PROFILES = config.VAR_DIR / "llm_profiles.json"
_lock = RLock()

#: 用途 → 默认优先级。数值越小越优先。写死在这里而不是让用户配，
#: 是因为"哪个用途该用哪类模型"是平台的产品判断，不是部署细节。
PURPOSES: dict[str, dict[str, Any]] = {
    "reasoning": {"label": "推理与规划", "prefer": ("deepseek", "codex", "zhipu", "dashscope")},
    "writing": {"label": "写作与成稿", "prefer": ("codex", "dashscope", "deepseek", "moonshot")},
    "vision": {"label": "看图与截图", "prefer": ("dashscope", "zhipu", "codex", "ark")},
    "fast": {"label": "轻量抽取", "prefer": ("deepseek", "zhipu", "dashscope", "codex")},
}

#: 路由表里允许出现的用途键。防止有人写个 typo 的 purpose 然后奇怪地不生效。
_VALID_PURPOSES = frozenset(PURPOSES)


# ---------------------------------------------------------------------------
# 读写
# ---------------------------------------------------------------------------
def _read() -> dict:
    with _lock:
        try:
            data = json.loads(PROFILES.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            return {"profiles": {}, "routes": {}}
        except (ValueError, OSError):
            raise vault.KeyProtectionError() from None
        if not isinstance(data, dict):
            raise vault.KeyProtectionError()
        data.setdefault("profiles", {})
        data.setdefault("routes", {})
        return data


def _write(data: dict) -> None:
    vault.atomic_write(PROFILES, json.dumps(data, ensure_ascii=False, indent=1).encode())


def _binding(profile_id: str, provider: str, base_url: str) -> tuple:
    return "profile", profile_id, provider, (base_url or "").rstrip("/")


def _protocol(provider: str) -> str:
    return (llm_providers.get(provider) or {}).get("protocol", "openai")


# ---------------------------------------------------------------------------
# profile 管理
# ---------------------------------------------------------------------------
def save_profile(profile_id: str, *, provider: str, base_url: str = "", model: str = "",
                 api_key: str = "", purposes: list[str] | None = None,
                 enabled: bool = True, label: str = "") -> dict:
    """新增或更新一个 profile。``api_key`` 为空时保留已存的（地址不变才允许）。"""
    pid = str(profile_id or "").strip()
    if not pid or not all(c.isalnum() or c in "-_." for c in pid):
        raise ValueError("profile 标识只能包含字母、数字、- _ .")
    p = llm_providers.get(provider)
    if not p:
        raise ValueError(f"未知服务商：{provider}")
    if purposes is not None:
        bad = [x for x in purposes if x not in _VALID_PURPOSES]
        if bad:
            raise ValueError(f"未知用途：{'、'.join(bad)}（可选：{'、'.join(sorted(_VALID_PURPOSES))}）")

    with _lock:
        data = _read()
        cur = data["profiles"].get(pid) or {}
        base = (base_url or p.get("base_url") or "").strip().rstrip("/")
        if not base:
            raise ValueError("请为这个 profile 指定模型地址")
        base = vault.endpoint(base)

        key = (api_key or "").strip()
        if key:
            blob = vault.seal(key, *_binding(pid, provider, base))
            if vault.unseal(blob, *_binding(pid, provider, base)) != key:
                raise vault.KeyProtectionError()
        elif cur.get("key_enc"):
            if (cur.get("base_url") or "").rstrip("/") != base or cur.get("provider") != provider:
                raise ValueError("更换服务商或模型地址时，请重新填写对应的 API Key")
            blob = cur["key_enc"]
        else:
            raise ValueError("请填写 API Key")

        data["profiles"][pid] = {
            "id": pid,
            "label": (label or p.get("name") or pid).strip(),
            "provider": provider,
            "base_url": base,
            "model": (model or cur.get("model") or "").strip(),
            "key_enc": blob,
            "purposes": list(purposes) if purposes is not None else list(cur.get("purposes") or []),
            "enabled": bool(enabled),
            "updated_at": time.time(),
        }
        _write(data)
        return public_profile(pid)


def remove_profile(profile_id: str) -> None:
    with _lock:
        data = _read()
        if profile_id not in data["profiles"]:
            raise ValueError("没有这个 profile")
        del data["profiles"][profile_id]
        # 指向它的路由一并清掉，否则会路由到一个已删除的 profile
        data["routes"] = {k: v for k, v in data["routes"].items() if v != profile_id}
        _write(data)


def set_enabled(profile_id: str, enabled: bool) -> dict:
    with _lock:
        data = _read()
        if profile_id not in data["profiles"]:
            raise ValueError("没有这个 profile")
        data["profiles"][profile_id]["enabled"] = bool(enabled)
        data["profiles"][profile_id]["updated_at"] = time.time()
        _write(data)
        return public_profile(profile_id)


def set_route(purpose: str, profile_id: str | None) -> dict:
    """把某个用途指到一个 profile；``None`` 表示取消显式路由，回落到自动选择。"""
    if purpose not in _VALID_PURPOSES:
        raise ValueError(f"未知用途：{purpose}")
    with _lock:
        data = _read()
        if profile_id:
            if profile_id not in data["profiles"]:
                raise ValueError("没有这个 profile")
            data["routes"][purpose] = profile_id
        else:
            data["routes"].pop(purpose, None)
        _write(data)
        return public()


# ---------------------------------------------------------------------------
# 路由
# ---------------------------------------------------------------------------
def _enabled_profiles(data: dict) -> list[dict]:
    return [p for p in data["profiles"].values()
            if p.get("enabled") and p.get("key_enc")]


def _pick(data: dict, purpose: str) -> tuple[dict | None, str]:
    """按 显式路由 > 用途偏好 > 任意可用 的顺序挑一个 profile。"""
    explicit = data["routes"].get(purpose)
    if explicit:
        hit = data["profiles"].get(explicit)
        if hit and hit.get("enabled") and hit.get("key_enc"):
            return hit, "explicit-route"
        # 显式路由指向的 profile 被停用或删除：不能静默换一个，
        # 管理员配的路由失效必须看得见。返回 None 让调用方回落到平台默认。
        return None, "route-unavailable"

    pool = _enabled_profiles(data)
    if not pool:
        return None, "no-profile"

    prefer = PURPOSES.get(purpose, {}).get("prefer", ())
    for provider in prefer:
        for prof in pool:
            if prof["provider"] == provider:
                return prof, f"purpose-prefer:{provider}"
    return pool[0], "fallback-first"


def resolve(purpose: str = "reasoning", *, profile_id: str = "",
            model: str = "") -> dict[str, Any]:
    """解析出一个可用的连接配置。

    返回 ``{ok, profile_id, provider, base_url, model, api_key, protocol, source, reason}``。
    ``api_key`` 只在进程内使用，**绝不出接口**。
    """
    purpose = purpose if purpose in _VALID_PURPOSES else "reasoning"
    data = _read()

    prof = None
    source = ""
    if profile_id:
        prof = data["profiles"].get(profile_id)
        source = "explicit-profile"
        if not prof or not prof.get("key_enc"):
            return {"ok": False, "reason": f"profile 不可用：{profile_id}", "source": source}
        if not prof.get("enabled"):
            return {"ok": False, "reason": f"profile 已停用：{profile_id}", "source": source}
    else:
        prof, source = _pick(data, purpose)

    if prof is None:
        # 回落到平台默认（llm_config 的单活配置），保证旧部署不受影响
        cfg = llm_config.connection()
        key = cfg["api_key"]
        return {"ok": key not in ("", "EMPTY"), "profile_id": "", "provider": cfg["provider"],
                "base_url": cfg["base_url"], "model": model or cfg["model"],
                "api_key": "" if key == "EMPTY" else key, "protocol": cfg["protocol"],
                "source": f"platform-default({source})",
                "reason": "" if key not in ("", "EMPTY") else "平台默认模型未配置密钥"}

    try:
        key = vault.unseal(prof["key_enc"], *_binding(prof["id"], prof["provider"],
                                                      prof["base_url"]))
    except vault.KeyProtectionError:
        return {"ok": False, "reason": f"profile 密钥无法解密，请重新填写：{prof['id']}",
                "profile_id": prof["id"], "source": source}

    return {"ok": True, "profile_id": prof["id"], "provider": prof["provider"],
            "base_url": prof["base_url"], "model": model or prof.get("model") or "",
            "api_key": key, "protocol": _protocol(prof["provider"]),
            "source": source, "reason": ""}


# ---------------------------------------------------------------------------
# 对外只读视图（不含密钥）
# ---------------------------------------------------------------------------
def public_profile(profile_id: str) -> dict:
    data = _read()
    prof = data["profiles"].get(profile_id)
    if not prof:
        raise ValueError("没有这个 profile")
    return _public(prof)


def _public(prof: dict) -> dict:
    p = llm_providers.get(prof["provider"]) or {}
    return {"id": prof["id"], "label": prof.get("label") or prof["id"],
            "provider": prof["provider"], "provider_name": p.get("name", prof["provider"]),
            "region": p.get("region", "cn"), "protocol": p.get("protocol", "openai"),
            "base_url": prof["base_url"], "model": prof.get("model", ""),
            "has_key": bool(prof.get("key_enc")), "key_hint": "已设置" if prof.get("key_enc") else "",
            "purposes": prof.get("purposes") or [], "enabled": bool(prof.get("enabled")),
            "updated_at": float(prof.get("updated_at") or 0)}


def public() -> dict:
    """给接口与前端的完整视图：所有 profile、路由表、用途说明。**不含任何密钥。**"""
    data = _read()
    return {"ok": True,
            "profiles": [_public(p) for p in
                         sorted(data["profiles"].values(), key=lambda x: x.get("id", ""))],
            "routes": dict(data["routes"]),
            "purposes": {k: {"label": v["label"], "prefer": list(v["prefer"])}
                         for k, v in PURPOSES.items()},
            "providers": [{"id": p["id"], "name": p["name"], "region": p.get("region", "cn"),
                           "protocol": p.get("protocol", "openai"),
                           "base_url": p.get("base_url", ""), "models": p.get("models") or [],
                           "note": p.get("note", "")}
                          for p in llm_providers.list_providers()],
            "platform_default": llm_config.public()}


def available_models() -> list[dict]:
    """所有启用 profile 上的可选模型。跨厂商，不是只有当前那一家。"""
    data = _read()
    from . import user_model

    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for prof in _enabled_profiles(data):
        provider = llm_providers.get(prof["provider"]) or {}
        models = [prof.get("model"), *(provider.get("models") or [])]
        for m in models:
            if not m or (prof["id"], m) in seen:
                continue
            seen.add((prof["id"], m))
            out.append({"id": m, "name": user_model.label(m), "profile_id": prof["id"],
                        "provider": prof["provider"], "tag": prof.get("label") or prof["id"],
                        "factor": user_model.factor(m)})
    return out
