"""注册防线：开关 + 邀请码 + 频次限制。

为什么需要这三层
----------------
公开注册在多用户上线后是第一个被攻击面。三种典型刷法，对策各不同：

1. **批量脚本注册**（几秒钟几十个账号）→ 同 IP 频次限制。
   注意：频次限制只能挡住"脚本"，挡不住换 IP 的，所以还要第 2 层。
2. **无门槛注册**（谁都能进）→ 注册开关 + 邀请码。
   你自己的用途是"给别人用"，最稳的是**默认只允许邀请注册**：
   你在后台生成邀请码，发给具体的人。这样既不用买短信，也不怕被刷。
3. **短信轰炸**（如果接了短信验证）→ 同一手机号 60 秒冷却 + 每日上限。

设计原则：**默认关闭公开注册**。开通与否是显式决策，不是默认放开。
本地单机（uid=0）不受影响——那时候没有"别人"。
"""
from __future__ import annotations

import os
import time
from collections import defaultdict

#: 是否允许任何人自助注册。默认 False（只允许邀请码）。
#: ``KUNAI_OPEN_SIGNUP=1`` 才放开。上线初期强烈建议保持关闭。
OPEN_SIGNUP = os.getenv("KUNAI_OPEN_SIGNUP", "0").strip() in ("1", "true", "yes")

#: 是否**彻底关闭**自助注册：门户不显示注册入口，只能由管理员在后台建号。
#: 默认 True。设为 ``KUNAI_ADMIN_ONLY_SIGNUP=0`` 可恢复"邀请码注册"的老行为。
#:
#: 与 OPEN_SIGNUP 的区别：
#:   ADMIN_ONLY=1  → 注册接口直接 403，连邀请码都不认（前端连入口都没有）
#:   ADMIN_ONLY=0  → 回到邀请码制，有邀请码的人可以自己注册
#: 两者同时为真时 ADMIN_ONLY 优先——它更强。
ADMIN_ONLY_SIGNUP = os.getenv("KUNAI_ADMIN_ONLY_SIGNUP", "1").strip() in ("1", "true", "yes")

#: 同一 IP 在一小时内最多注册几个账号（仅 OPEN_SIGNUP 打开时生效）
MAX_SIGNUP_PER_IP_HOUR = int(os.getenv("KUNAI_SIGNUP_PER_IP_HOUR", "3"))
#: 同一 IP 一天最多几个（防止隔小时刷）
MAX_SIGNUP_PER_IP_DAY = int(os.getenv("KUNAI_SIGNUP_PER_IP_DAY", "6"))

# 进程内滑动窗口。多进程部署（uvicorn --workers >1）时各进程独立计数，
# 实际阈值会翻倍——所以默认值取得保守。要精确就上 Redis，本地单机不值当。
_hits: dict[str, list[float]] = defaultdict(list)


def _prune(key: str, window: float, now: float) -> list[float]:
    items = [t for t in _hits[key] if now - t < window]
    _hits[key] = items
    return items


def note_signup(ip: str) -> None:
    """记一次**成功**的注册。只在这里写入计数。

    分成 hour 与 day 两个键，是因为两者的窗口不同；
    若 check_signup_rate 里也写，一次注册会被记两遍，阈值就减半了。
    """
    now = time.time()
    _hits[f"ip:{ip or 'unknown'}"].append(now)
    _hits[f"day:{ip or 'unknown'}"].append(now)


def check_signup_rate(ip: str) -> str | None:
    """返回拒绝理由；None 表示放行。"""
    now = time.time()
    key = f"ip:{ip or 'unknown'}"
    # 只读窗口计数，不在这里写：check 可能被调用多次（预检 + 实际注册），
    # 每次调用都记一笔会让"3 次上限"变成"2 次就拒"。
    hour = _prune(key, 3600, now)
    if len(hour) >= MAX_SIGNUP_PER_IP_HOUR:
        return (f"同一网络一小时最多注册 {MAX_SIGNUP_PER_IP_HOUR} 个账号，"
                "请稍后再试或联系管理员开通。")
    day_key = f"day:{ip or 'unknown'}"
    day = _prune(day_key, 86400, now)
    if len(day) >= MAX_SIGNUP_PER_IP_DAY:
        return f"同一网络今天注册次数已达上限（{MAX_SIGNUP_PER_IP_DAY} 个）。"
    return None


def signup_allowed(invite: str = "") -> tuple[bool, str]:
    """是否允许本次自助注册。

    规则（自上而下，先命中先返回）：
      * ADMIN_ONLY_SIGNUP=1 → 一律拒绝，连邀请码也不认
      * 有邀请码 → 允许（邀请码本身由 accounts 校验有效性）
      * 无邀请码 → 仅当 OPEN_SIGNUP=1 时允许

    注意：本函数只管**用户在门户自己注册**这条路。管理员在后台建号
    走 ``api/admin_console.py`` 的 ``console_create_user``，不经过这里——
    那是"授权行为"，不是"自助注册"，不该被这条策略拦截。
    """
    if ADMIN_ONLY_SIGNUP:
        return False, "本站已关闭自助注册，请联系管理员为你开通账号。"
    if (invite or "").strip():
        return True, ""
    if OPEN_SIGNUP:
        return True, ""
    return False, "本站采用邀请注册：请向管理员索取邀请码，或由管理员在后台为你开通账号。"


def status() -> dict:
    """给门户/管理台显示当前注册策略。

    ``allow_self_signup`` 是给前端用的总开关：为 False 时门户**不该渲染注册表单**，
    免得用户填完一页才被告知不能注册。它把 ADMIN_ONLY 与 OPEN_SIGNUP 两种
    历史开关收敛成一个布尔值，前端不必理解两者的关系。
    """
    allow_self = (not ADMIN_ONLY_SIGNUP) and OPEN_SIGNUP
    return {"open_signup": OPEN_SIGNUP,
            "admin_only": ADMIN_ONLY_SIGNUP,
            "allow_self_signup": allow_self,
            "invite_required": (not ADMIN_ONLY_SIGNUP) and (not OPEN_SIGNUP),
            "per_ip_hour": MAX_SIGNUP_PER_IP_HOUR,
            "per_ip_day": MAX_SIGNUP_PER_IP_DAY}
