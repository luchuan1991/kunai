"""科研智能体的协作/记忆/交互开关。

这些开关刻意与 ``config.yaml`` 的 ``agent:`` 段和同名环境变量同时兼容：
- 本机用户改 ``config.yaml`` 即可生效；
- 部署到服务器时用环境变量覆盖，不必改镜像里的配置文件；
- 未配置时走下面的默认值，旧的 ``loop`` 任务行为完全不变。

为什么不做成数据库里的用户设置
------------------------------
这些是**执行策略**，不是业务数据。放进数据库会带来版本升级时的迁移负担，
而且不同部署（本机 / 医院内网 / 云端）本来就应该用配置区分。
"""
from __future__ import annotations

import os

from .config import CONFIG


def _section() -> dict:
    value = CONFIG.get("agent") or {}
    return value if isinstance(value, dict) else {}


def _flag(env_name: str, config_key: str, default: bool) -> bool:
    raw = os.getenv(env_name)
    if raw is not None and raw.strip() != "":
        return raw.strip().lower() in ("1", "true", "yes", "on")
    value = _section().get(config_key, default)
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _number(env_name: str, config_key: str, default, cast):
    raw = os.getenv(env_name)
    if raw is not None and raw.strip() != "":
        try:
            return cast(raw)
        except (TypeError, ValueError):
            return default
    try:
        return cast(_section().get(config_key, default))
    except (TypeError, ValueError):
        return default


#: 是否允许 ``mode="collab"`` 走多角色协作。关掉后所有任务回到旧的单线程编排。
COLLAB_ENABLED = _flag("KUNAI_AGENT_COLLAB", "collab", True)

#: 新建任务默认是否在规划后停一次，等用户确认/修改研究路径。
#: 默认关闭：老任务和自动化脚本不应被一次人工确认卡住。
INTERACTIVE_DEFAULT = _flag("KUNAI_AGENT_INTERACTIVE", "interactive_default", False)

#: 成功经验记忆检索。关掉后 planner/coder/executor 都不再读写记忆。
MEMORY_ENABLED = _flag("KUNAI_AGENT_MEMORY", "memory", True)

#: 每个阶段最多注入几条历史成功经验。
MEMORY_TOP_K = max(0, _number("KUNAI_AGENT_MEMORY_TOPK", "memory_top_k", 3, int))

#: 低于该相似度的记忆不注入，避免把无关案例硬塞给模型/步骤。
MEMORY_MIN_SCORE = max(0.0, _number("KUNAI_AGENT_MEMORY_MIN_SCORE", "memory_min_score",
                                    0.12, float))

#: executor 失败后允许 coder 修复并重跑的次数。默认 1 次；0 表示不重试。
MAX_REPAIRS = max(0, _number("KUNAI_AGENT_MAX_REPAIRS", "max_repairs", 1, int))
