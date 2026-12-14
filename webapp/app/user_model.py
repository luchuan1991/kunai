"""用户选择的模型（工作台输入区那个下拉）。

* 只记一个字段：用户希望用哪个**平台模型**（服务商由管理员配置）。
* 用户接了自己的 Key（user_llm 启用中）时不看这个值——自己的 Key 优先，见 agent_llm.effective。
* 读取点：api/chat 的流式对话、agent_llm.effective（智能体与研究框架这类需要模型的步骤）。
* 服务端校验：只接受当前服务商列表里存在的模型，避免写进一个调不通的名字。
"""
from __future__ import annotations

import time

from . import accounts, llm_providers

SCHEMA = """
CREATE TABLE IF NOT EXISTS user_model_pref (
    user_id    INTEGER PRIMARY KEY,
    model      TEXT NOT NULL DEFAULT '',
    updated_at REAL NOT NULL
);
"""


def init_db() -> None:
    with accounts._conn() as conn:  # noqa: SLF001
        conn.executescript(SCHEMA)
        conn.commit()


def get(user_id: int) -> str:
    """用户选过的模型；没选过返回空串（调用方回落到服务商默认）。"""
    if int(user_id or 0) <= 0:
        return ""
    try:
        with accounts._conn() as conn:  # noqa: SLF001
            row = conn.execute("SELECT model FROM user_model_pref WHERE user_id=?",
                               (int(user_id),)).fetchone()
        pref = row["model"] if row else ""
        return pref if pref and pref in _platform_models() else ""
    except Exception:  # noqa: BLE001 读偏好失败按没选处理
        return ""


def set(user_id: int, model: str) -> str:
    uid = int(user_id or 0)
    if uid <= 0:
        raise ValueError("请先登录")
    model = (model or "").strip()
    allowed = {c["id"] for c in choices(uid)}
    if model and model not in allowed:
        raise ValueError(f"当前服务商没有这个模型：{model}")
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute(
            "INSERT INTO user_model_pref(user_id,model,updated_at) VALUES(?,?,?)"
            " ON CONFLICT(user_id) DO UPDATE SET model=excluded.model, updated_at=excluded.updated_at",
            (uid, model, time.time()))
        conn.commit()
    return model


#: 可选模型：显示名与积分倍率。越强、越贵的版本每次调用扣得越多。
#: 以 1.0 为标准档。国产模型的倍率按各家轻量版 / 标准版 / 旗舰版的相对价位估算，
#: 上线后应按服务商实际价格调整。
MODEL_META = {
    "gpt-6.3-astra": ("GPT-6.3 Astra", 2.0),
    "gpt-6.2-sol": ("GPT-6.2 Sol", 1.5),
    "gpt-6.1-sol": ("GPT-6.1 Sol", 1.0),
    "gpt-6-sol": ("GPT-6 Sol", 0.8),
    "gpt-5.6-sol": ("GPT-5.6 Sol", 0.6),
    "deepseek-flash": ("DeepSeek Flash", 0.5),
    "deepseek-v4-pro": ("DeepSeek V4 Pro", 1.5),
    "qwen-turbo": ("通义 Turbo", 0.4),
    "qwen-plus": ("通义 Plus", 0.8),
    "qwen-max": ("通义 Max", 2.0),
    "qwen-vl-max": ("通义 VL Max", 2.0),
    "glm-4-flash": ("GLM-4 Flash", 0.3),
    "glm-4-long": ("GLM-4 Long", 1.0),
    "glm-4-plus": ("GLM-4 Plus", 1.5),
    "glm-4v-plus": ("GLM-4V Plus", 1.5),
    "moonshot-v1-8k": ("Kimi 8K", 0.6),
    "moonshot-v1-32k": ("Kimi 32K", 1.0),
    "moonshot-v1-128k": ("Kimi 128K", 2.0),
    "doubao-lite-32k": ("豆包 Lite", 0.4),
    "doubao-pro-32k": ("豆包 Pro", 1.0),
    "doubao-vision-pro-32k": ("豆包 Vision Pro", 1.2),
    "hunyuan-turbo": ("混元 Turbo", 1.0),
    "hunyuan-pro": ("混元 Pro", 1.5),
    "ernie-3.5-8k": ("文心 3.5", 0.6),
    "ernie-4.0-8k": ("文心 4.0", 1.5),
    "abab6.5s-chat": ("MiniMax abab6.5s", 0.8),
}

#: 表里没有的模型按名称判断档位：轻量版便宜，旗舰版贵。
_CHEAP = ("flash", "lite", "turbo", "mini", "nano", "haiku", "small")
_PRICEY = ("pro", "max", "plus", "opus", "large", "ultra")


def label(model: str) -> str:
    return MODEL_META.get(model, (model, 1.0))[0]


def factor(model: str) -> float:
    """积分倍率：按用户选的版本对每次扣费加权。"""
    if model in MODEL_META:
        return MODEL_META[model][1]
    words = (model or "").lower().replace("_", "-").split("-")
    if any(w in words for w in _CHEAP):
        return 0.5
    if any(w in words for w in _PRICEY):
        return 1.5
    return 1.0


def _platform_models() -> list[str]:
    from . import llm_config

    current = llm_config.public()
    prov = llm_providers.get(current["provider"] or llm_providers.DEFAULT_PROVIDER) or {}
    models = [current["model"], *(prov.get("models") or [])]
    return list(dict.fromkeys(m for m in models if m))


def choices(user_id: int = 0) -> list[dict]:
    """下拉里能选的模型：当前服务商提供的 + 用户自己 Key 里的那一个。"""
    from . import user_llm

    out = []
    for m in _platform_models():
        out.append({"id": m, "name": label(m), "tag": "平台", "factor": factor(m)})
    if user_id:
        for c in user_llm.list_configs(int(user_id)):
            if c["model"]:
                out.append({"id": c["model"], "name": c["model"], "tag": c["name"], "factor": 0})
    return out


def effective_model(user_id: int) -> str:
    """用户实际会用的模型：选了就用选的，没选用服务商默认。"""
    from . import agent_llm

    return get(user_id) or agent_llm.default_model(user_id)
