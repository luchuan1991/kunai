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


def effective(user_id: int = 0) -> dict:
    """返回 {base_url, model, key, ready, own}。key 只在进程内使用，不外传。

    键名与 ``llm_config`` 对齐（provider/base_url/api_key/model），不另造一套。
    ``user_id`` 有启用的自有 Key 时优先用它（own=True，计费侧据此不扣额度）。
    """
    if user_id:
        from . import user_llm
        own = user_llm.active_config(int(user_id))
        if own and own.get("protocol", "openai") != "openai":
            return {"base_url": "", "model": own["model"], "key": "", "ready": False, "own": True}
        if own:
            base = (own["base_url"] or "").rstrip("/")
            return {"base_url": base, "model": own["model"] or DEFAULT_MODEL, "key": own["key"],
                    "ready": bool(base), "own": True}
    cfg = llm_config.connection()
    base = cfg["base_url"]
    model = cfg["model"] or DEFAULT_MODEL
    if user_id:
        # 用户在输入区选过版本时，按他选的走（没选就用服务商默认）
        from . import user_model

        model = user_model.get(int(user_id)) or model
    key = cfg["api_key"]
    if key == "EMPTY":
        key = ""
    ready = bool(base) and "chat/completions" not in base
    return {"base_url": base, "model": model, "key": key, "ready": ready, "own": False}


def status(user_id: int = 0) -> dict:
    e = effective(user_id)
    return {"ready": e["ready"], "base_url": e["base_url"], "model": e["model"], "own": e["own"]}


def default_model(user_id: int = 0) -> str:
    return effective(user_id)["model"]


def chat(prompt: str, system: str = "", max_tokens: int = 1200,
         timeout: int = 90, user_id: int = 0) -> tuple[str, int, int]:
    """调 OpenAI 兼容端点。返回 (text, tokens_in, tokens_out)。未配置则抛 RuntimeError。"""
    e = effective(user_id)
    if not e["ready"]:
        raise RuntimeError("未配置大模型端点")
    body = {
        "model": e["model"],
        "messages": ([{"role": "system", "content": system}] if system else [])
        + [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0.3,
    }
    req = urllib.request.Request(
        e["base_url"] + "/chat/completions",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {e['key']}"} if e["key"] else {"Content-Type":
                                                                          "application/json"},
        method="POST",
    )
    try:
        data = llm_costing.request_json(req, user_id=user_id, model=e["model"],
                                        max_tokens=max_tokens, timeout=timeout, own_key=e["own"])
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"模型端点返回 HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError(f"模型端点不可达：{type(exc).__name__}") from exc
    text = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
    usage = data.get("usage") or {}
    return text, int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)
