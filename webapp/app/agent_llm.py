"""任务里的模型调用：只做"研究框架生成"这一类需要语言归纳的步骤。

为什么默认不依赖模型
--------------------
平台的价值是**流程可跑通、结论可核对**，模型的加入只是让"框架"这一节写得好听。
所以：没配模型时整条任务照样跑完（规则的 IMRaD 骨架），配了就多一步润色，
并在步骤名里标出用了哪个模型——用户必须知道哪一段是模型写的。

复用 ``llm_config``（与对话页同一套设置），不另存一份密钥。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from . import llm_config, llm_costing

DEFAULT_MODEL = "gpt-6.1-sol"


def effective(user_id: int = 0, purpose: str = "reasoning", profile_id: str = "") -> dict:
    """返回 {base_url, model, key, ready, own, provider, profile_id, source}。

    key 只在进程内使用，不外传。

    优先级（从高到低）：
    1. 用户自己启用的 Key（own=True，计费侧据此不扣额度）；
    2. 显式指定的 profile；
    3. 按 ``purpose`` 路由到的多厂商 profile（见 :mod:`llm_profiles`）；
    4. 平台默认（``llm_config`` 单活配置，保证旧部署行为不变）。

    ``purpose`` 让智能体按"这一步要干什么"选厂商，而不是按模型名——
    用户不需要知道背后是 deepseek 还是 codex。
    """
    if user_id:
        from . import user_llm
        own = user_llm.active_config(int(user_id))
        if own and own.get("protocol", "openai") != "openai":
            return {"base_url": "", "model": own["model"], "key": "", "ready": False,
                    "own": True, "provider": own.get("provider", ""), "profile_id": "",
                    "protocol": own.get("protocol", "openai"), "source": "own-key"}
        if own:
            base = (own["base_url"] or "").rstrip("/")
            return {"base_url": base, "model": own["model"] or DEFAULT_MODEL, "key": own["key"],
                    "ready": bool(base), "own": True, "provider": own.get("provider", ""),
                    "profile_id": "", "protocol": "openai", "source": "own-key"}

    # 用户在输入区选过模型时，**连同它的 profile 一起用**。
    # 只取模型名会让"用 A 厂端点跑 B 厂模型"成为可能——两家可能有同名模型，
    # 而端点不认这个名字时表现是 400，看起来像模型下线了，很难定位。
    picked_model, picked_profile = "", ""
    if user_id:
        from . import user_model

        picked_model = user_model.get(int(user_id))
        picked_profile = user_model.get_profile(int(user_id))

    if not profile_id and picked_profile:
        profile_id = picked_profile

    # 用户只记了模型名（旧偏好、或从"平台"条目选进来的）时，按模型反查它所属的
    # profile，否则会把 A 厂的模型名发到按用途路由出的 B 厂端点，表现为 400。
    if not profile_id and picked_model:
        try:
            from . import llm_profiles

            for m in llm_profiles.available_models():
                if m["id"] == picked_model and m.get("profile_id"):
                    profile_id = m["profile_id"]
                    break
        except Exception:  # noqa: BLE001 查找失败按原路由走
            pass

    # 多厂商路由：解析失败或未配置时静默回落到平台默认，不让路由配错变成
    # "整个平台不能对话"。
    try:
        from . import llm_profiles

        routed = llm_profiles.resolve(purpose, profile_id=profile_id)
    except Exception:  # noqa: BLE001 路由层异常不该阻断对话
        routed = {"ok": False}

    if routed.get("ok"):
        base = (routed.get("base_url") or "").rstrip("/")
        model = routed.get("model") or DEFAULT_MODEL
        if picked_model:
            # 显式选了模型：profile 已按上面的规则与模型对齐
            model = picked_model
        return {"base_url": base, "model": model, "key": routed.get("api_key") or "",
                "ready": bool(base) and "chat/completions" not in base, "own": False,
                "provider": routed.get("provider", ""), "profile_id": routed.get("profile_id", ""),
                "protocol": routed.get("protocol") or "openai",
                "source": routed.get("source", "")}

    cfg = llm_config.connection()
    base = cfg["base_url"]
    model = cfg["model"] or DEFAULT_MODEL
    if picked_model:
        model = picked_model
    key = cfg["api_key"]
    if key == "EMPTY":
        key = ""
    ready = bool(base) and "chat/completions" not in base
    return {"base_url": base, "model": model, "key": key, "ready": ready, "own": False,
            "provider": cfg.get("provider", ""), "profile_id": "",
            "protocol": cfg.get("protocol") or "openai",
            "source": "platform-default"}


def status(user_id: int = 0, purpose: str = "reasoning") -> dict:
    e = effective(user_id, purpose)
    return {"ready": e["ready"], "base_url": e["base_url"], "model": e["model"],
            "own": e["own"], "provider": e.get("provider", ""),
            "profile_id": e.get("profile_id", ""), "source": e.get("source", "")}


def default_model(user_id: int = 0, purpose: str = "reasoning") -> str:
    return effective(user_id, purpose)["model"]


def chat(prompt: str, system: str = "", max_tokens: int = 1200,
         timeout: int = 90, user_id: int = 0, purpose: str = "reasoning",
         profile_id: str = "", reference: str = "") -> tuple[str, int, int]:
    """调 OpenAI 兼容端点。返回 (text, tokens_in, tokens_out)。未配置则抛 RuntimeError。

    ``purpose`` 决定路由到哪家厂商：规划/审查走 ``reasoning``，成稿走 ``writing``，
    看图走 ``vision``，抽取走 ``fast``。返回前对模型输出做敏感信息扫描——
    模型可能把提示词里夹带的密钥原样复述出来。
    """
    e = effective(user_id, purpose, profile_id)
    if not e["ready"]:
        raise RuntimeError("未配置大模型端点")
    proto = e.get("protocol") or "openai"
    if proto == "anthropic":
        base = (e["base_url"] or "").rstrip("/")
        url = base + ("/messages" if base.endswith("/v1") else "/v1/messages")
        body = {"model": e["model"], "max_tokens": max_tokens,
                "messages": [{"role": "user", "content": prompt}], "temperature": 0.3}
        if system:
            body["system"] = system
        headers = {"Content-Type": "application/json", "anthropic-version": "2023-06-01"}
        if e["key"]:
            headers["x-api-key"] = e["key"]
    else:
        url = e["base_url"] + "/chat/completions"
        body = {
            "model": e["model"],
            "messages": ([{"role": "system", "content": system}] if system else [])
            + [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": 0.3,
        }
        headers = {"Content-Type": "application/json",
                   "Authorization": f"Bearer {e['key']}"} if e["key"] else {"Content-Type":
                                                                             "application/json"}
    if not e["own"] and not llm_costing.is_loopback(e["base_url"]):
        llm_costing.cache_prefix(body, e["base_url"], "agent", anthropic=proto == "anthropic",
                                 stable_system=system, reference=reference)
    if reference and isinstance(body["messages"][-1]["content"], str):
        body["messages"][-1]["content"] = reference + prompt
    req = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        data = llm_costing.request_json(req, user_id=user_id, model=e["model"],
                                        max_tokens=max_tokens, timeout=timeout, own_key=e["own"])
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"模型端点返回 HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError(f"模型端点不可达：{type(exc).__name__}") from exc
    if proto == "anthropic":
        text = "".join(b.get("text", "") for b in (data.get("content") or [])
                       if isinstance(b, dict) and b.get("type") == "text").strip()
    else:
        text = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
    tokens = llm_costing.usage_tokens(data.get("usage"), proto)

    from . import agent_guard, agent_policy

    principal = agent_policy.Principal(uid=int(user_id or 0), role="user",
                                       agent_role="executor")
    text = agent_guard.guard_output(text, principal, target="llm-response")
    return text, tokens["input"], tokens["output"]
