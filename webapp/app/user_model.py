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
        return row["model"] if row else ""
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


#: 可选的 GPT 版本：显示名与积分倍率。越强的版本每次调用扣得越多。
MODEL_META = {
    "gpt-6.3-astra": ("GPT-6.3 Astra", 2.0),
    "gpt-6.2-sol": ("GPT-6.2 Sol", 1.5),
    "gpt-6.1-sol": ("GPT-6.1 Sol", 1.0),
    "gpt-6-sol": ("GPT-6 Sol", 0.8),
    "gpt-5.6-sol": ("GPT-5.6 Sol", 0.6),
}


def label(model: str) -> str:
    return MODEL_META.get(model, (model, 1.0))[0]


def factor(model: str) -> float:
    """积分倍率：按用户选的版本对每次扣费加权。"""
    return MODEL_META.get(model, ("", 1.0))[1]


def choices(user_id: int = 0) -> list[dict]:
    """下拉里能选的模型：当前服务商提供的 + 用户自己 Key 里的那一个。"""
    from . import user_llm

    out = []
    prov = llm_providers.get(llm_providers.DEFAULT_PROVIDER) or {}
    for m in prov.get("models") or []:
        name, f = MODEL_META.get(m, (m, 1.0))
        out.append({"id": m, "name": name, "tag": "平台", "factor": f})
    if user_id:
        for c in user_llm.list_configs(int(user_id)):
            if c["model"]:
                out.append({"id": c["model"], "name": c["model"], "tag": c["name"], "factor": 0})
    return out


def effective_model(user_id: int) -> str:
    """用户实际会用的模型：选了就用选的，没选用服务商默认。"""
    from . import agent_llm

    return get(user_id) or agent_llm.default_model(user_id)
