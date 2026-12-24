"""用户选择的模型（工作台输入区那个下拉）。

* 记两个字段：用户希望用哪个模型，以及它来自**哪个 profile**（厂商）。
  只记模型名是不够的——deepseek 与 codex 可能有同名模型，
  只按名字路由会把 A 厂的模型名发到 B 厂的端点。
* 用户接了自己的 Key（user_llm 启用中）时不看这个值——自己的 Key 优先，见 agent_llm.effective。
* 读取点：api/chat 的流式对话、agent_llm.effective（智能体与研究框架这类需要模型的步骤）。
* 服务端校验：只接受**当前可选列表**里存在的模型（含多厂商 profile 上的），
  避免写进一个调不通的名字。
"""
from __future__ import annotations

import time

from . import accounts, llm_providers

SCHEMA = """
CREATE TABLE IF NOT EXISTS user_model_pref (
    user_id    INTEGER PRIMARY KEY,
    model      TEXT NOT NULL DEFAULT '',
    profile_id TEXT NOT NULL DEFAULT '',
    updated_at REAL NOT NULL
);
"""

#: 旧库补列。CREATE TABLE IF NOT EXISTS 不会给已有表加列。
_MIGRATIONS = (("profile_id", "TEXT NOT NULL DEFAULT ''"),)


def init_db() -> None:
    with accounts._conn() as conn:  # noqa: SLF001
        conn.executescript(SCHEMA)
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(user_model_pref)").fetchall()}
        for name, decl in _MIGRATIONS:
            if cols and name not in cols:
                conn.execute(f"ALTER TABLE user_model_pref ADD COLUMN {name} {decl}")
        conn.commit()


def _valid(user_id: int, model: str, profile_id: str) -> bool:
    """这个 (模型, profile) 组合现在还可选吗。

    必须按 ``(profile_id, model)`` 成对校验：只校验模型名的话，
    管理员停用某个 profile 之后，用户存的选择会指向一个已不可用的端点。
    """
    if not model:
        return True
    for c in choices(user_id):
        if c["id"] == model and c.get("profile_id", "") == profile_id:
            return True
    return False


def get(user_id: int) -> str:
    """用户选过的模型；没选过或已不可用返回空串（调用方回落到服务商默认）。"""
    if int(user_id or 0) <= 0:
        return ""
    try:
        with accounts._conn() as conn:  # noqa: SLF001
            row = conn.execute("SELECT model, profile_id FROM user_model_pref WHERE user_id=?",
                               (int(user_id),)).fetchone()
        if not row or not row["model"]:
            return ""
        return row["model"] if _valid(int(user_id), row["model"], row["profile_id"]) else ""
    except Exception:  # noqa: BLE001 读偏好失败按没选处理
        return ""


def get_profile(user_id: int) -> str:
    """用户选模型时一并记下的 profile；没选过返回空串（按用途自动路由）。"""
    if int(user_id or 0) <= 0:
        return ""
    try:
        with accounts._conn() as conn:  # noqa: SLF001
            row = conn.execute("SELECT model, profile_id FROM user_model_pref WHERE user_id=?",
                               (int(user_id),)).fetchone()
        if not row or not row["model"] or not row["profile_id"]:
            return ""
        # 模型已失效时 profile 也不该单独生效，否则会"用 A 厂端点跑 B 厂模型"
        return row["profile_id"] if _valid(int(user_id), row["model"], row["profile_id"]) else ""
    except Exception:  # noqa: BLE001
        return ""


def set(user_id: int, model: str, profile_id: str = "") -> str:
    uid = int(user_id or 0)
    if uid <= 0:
        raise ValueError("请先登录")
    model = (model or "").strip()
    profile_id = (profile_id or "").strip()
    if model and not _valid(uid, model, profile_id):
        raise ValueError(f"没有可选的模型：{model}")
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute(
            "INSERT INTO user_model_pref(user_id,model,profile_id,updated_at) VALUES(?,?,?,?)"
            " ON CONFLICT(user_id) DO UPDATE SET model=excluded.model,"
            " profile_id=excluded.profile_id, updated_at=excluded.updated_at",
            (uid, model, profile_id, time.time()))
        conn.commit()
    return model


#: 可选模型：显示名与积分倍率。越强、越贵的版本每次调用扣得越多。
#: 以 1.0 为标准档。倍率按服务商实际单价拉开档次：
#: DeepSeek（输入 2 / 输出 8 元每百万 token）明显低于 GPT（5 / 15）与 Claude（15 / 75），
#: 同一任务里 GPT 系模型应比 DeepSeek 多消耗 3～6 倍积分。
MODEL_META = {
    "gpt-6.3-astra": ("GPT-6.3 Astra", 3.0),
    "gpt-6.2-sol": ("GPT-6.2 Sol", 2.0),
    "gpt-6.1-sol": ("GPT-6.1 Sol", 1.5),
    "gpt-6-sol": ("GPT-6 Sol", 1.2),
    "gpt-5.6-sol": ("GPT-5.6 Sol", 1.0),
    "deepseek-flash": ("DeepSeek Flash", 0.3),
    "deepseek-v4-pro": ("DeepSeek V4 Pro", 0.5),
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
    "claude-opus-5-5": ("Claude Opus 5.5", 5.0),
    "claude-sonnet-5-5": ("Claude Sonnet 5.5", 1.5),
    "claude-haiku-5-5": ("Claude Haiku 5.5", 0.3),
}

#: 表里没有的模型按名称判断档位：轻量版便宜，旗舰版贵。
_CHEAP = ("flash", "lite", "turbo", "mini", "nano", "haiku", "small")
_PRICEY = ("pro", "max", "plus", "opus", "large", "ultra")


def label(model: str) -> str:
    return MODEL_META.get(model, (model, 1.0))[0]


def factor(model: str) -> float:
    """积分倍率：按用户选的版本对每次扣费加权。"""
    from . import llm_costing

    try:
        configured = llm_costing.model_multiplier(model)
    except llm_costing.LLMUsageLimit:
        # A broken remote rate card must not prevent local tasks or model selection.
        configured = None
    if configured is not None:
        return configured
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
    """下拉里能选的模型。

    三类来源，**跨厂商**而不是只有当前那一家：
    1. 多厂商 profile 上启用的模型（``llm_profiles``，可能同时有 deepseek 和 codex）；
    2. 平台默认服务商提供的（``llm_config`` 单活配置，旧部署的兼容路径）；
    3. 用户自己 Key 里的那一个。

    ``profile_id`` 字段让前端能标明"这个模型来自哪个 profile"，
    同名模型（如两家的 ``gpt-4o``）不会混在一起。
    """
    from . import user_llm

    out: list[dict] = []
    # 去重容器用 dict 而不是 set：本模块有个同名函数 ``set()``，
    # 写 ``set[tuple[str, str]]`` 会解析到那个函数而不是内置类型（实测踩到 TypeError）。
    seen: dict = {}

    try:
        from . import llm_profiles

        for m in llm_profiles.available_models():
            key = (m["profile_id"], m["id"])
            if key in seen:
                continue
            seen[key] = True
            out.append({**m, "source": "platform"})
    except Exception:  # noqa: BLE001 多厂商层异常不该让下拉整个空掉
        pass

    for m in _platform_models():
        if ("", m) in seen:
            continue
        # 多厂商 profile 已经提供的模型，不再以"平台"重复列一遍
        # （否则同一个 deepseek-flash 会出现两条，一条属于 profile、一条属于平台）。
        if any(c["id"] == m and c.get("profile_id") for c in out):
            continue
        seen[("", m)] = True
        out.append({"id": m, "name": label(m), "tag": "平台", "factor": factor(m),
                    "profile_id": "", "source": "platform"})

    if user_id:
        # 个人 Key 表缺失（老库、或启动时建表失败）不该让整个下拉崩掉：
        # 少了这一段只是"看不到自己的 Key"，崩掉是"选不了任何模型"。
        try:
            for c in user_llm.list_configs(int(user_id)):
                if c["model"] and ("own:" + c["provider"], c["model"]) not in seen:
                    out.append({"id": c["model"], "name": c["model"], "tag": c["name"],
                                "factor": 0, "profile_id": "", "source": "own"})
        except Exception:  # noqa: BLE001
            pass
    return out


def effective_model(user_id: int) -> str:
    """用户实际会用的模型：选了就用选的，没选用服务商默认。"""
    from . import agent_llm

    return get(user_id) or agent_llm.default_model(user_id)
