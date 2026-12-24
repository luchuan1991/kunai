"""科研智能体的权限模型：主体 × 资源 × 动作 → 决策。

为什么单独一层
--------------
平台已有的三层防护各管一段，但都不回答「智能体此刻能不能做这件事」：

* ``security.py`` 管**HTTP 入口**（谁在调接口）；
* ``sandbox.py`` 管**命令执行**（能跑哪个程序）；
* ``audit_log.py`` 管**留痕**（做过什么）。

智能体是这三层中间的那个主体：它以某个用户的身份、在某个任务里、
对某个资源发起读/写/执行。缺一层显式策略，就只能靠每个调用点各自判断，
而"各自判断"的下场和鉴权中间件出现前一样——漏一处就是一个越权口子。

三条设计原则
------------
1. **默认拒绝。** 表里没有的组合一律 deny，不做"看起来合理就放行"。
2. **智能体不继承管理员权限。** 任务是管理员建的，智能体也只按
   ``agent_role`` 的最小权限行事——否则"管理员跑的任务"就成了提权通道。
3. **决策是纯函数。** 不读文件、不连数据库、不打日志。留痕由调用方
   通过 :func:`agent_guard.audit` 做，这样策略层能在没有 IO 的环境里被穷举测试。

动作只有三种
------------
``read`` / ``write`` / ``execute``。不设 ``delete``：删除是 write 的特例，
单独放开会让"清理旧产物"这类动作绕过写保护。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

__all__ = [
    "Action", "Effect", "Principal", "Resource", "Decision",
    "decide", "policy_table", "AGENT_ROLES", "RESOURCE_KINDS",
]


class Action(str, Enum):
    """三种动作。刻意不设 delete —— 删除归入 write，避免绕过写保护。"""

    READ = "read"
    WRITE = "write"
    EXECUTE = "execute"


class Effect(str, Enum):
    """决策结果。四种，不是两种。

    ``DEGRADE`` 与 ``ESCALATE`` 的区别：
    前者**继续干活**（换一条等价但权限更低的路径，结果标注降级）；
    后者**停下来**（需要人给一个当前主体拿不到的东西）。把两者混为一谈，
    智能体就会在该等的时候自作主张，在能降级的时候直接失败。
    """

    ALLOW = "allow"
    DENY = "deny"
    DEGRADE = "degrade"
    ESCALATE = "escalate"


#: 智能体角色。与 ``agent_collab.ROLES`` 对齐，但这里只取权限相关的部分。
AGENT_ROLES = ("planner", "coder", "executor")

#: 资源种类。新增种类必须同时在 :data:`_MATRIX` 里登记，否则默认拒绝。
RESOURCE_KINDS = (
    "workspace",      # 本任务工作区
    "user_files",     # 发起用户自己上传的资料
    "user_memory",    # 发起用户自己的成功经验记忆
    "catalog",        # 管理员建立的内容：内置技能 / 工具 / 数据库 / 模型
    "platform",       # 平台自身：源码、配置、数据库、运行目录
    "server",         # 服务器上的 kunai 部署目录与宿主机敏感路径
    "secret",         # 任何密钥与凭证（不分归属）
    "other_user",     # 其他用户的数据
    "network",        # 外部网络
)


@dataclass(frozen=True)
class Principal:
    """发起动作的主体。

    ``role`` 是**用户**的角色（guest/user/admin），``agent_role`` 是**智能体**
    在协作中的角色。两者分开是因为它们回答不同的问题：前者决定"这个人是谁"，
    后者决定"这个智能体此刻处在流程的哪一环"。

    ``agent_role`` 为空表示这是用户直接发起的动作（走 HTTP 接口），
    不经过智能体，权限按用户角色判断。
    """

    uid: int = 0
    role: str = "guest"
    agent_role: str = ""
    task_id: str = ""

    @property
    def is_agent(self) -> bool:
        return bool(self.agent_role)

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


@dataclass(frozen=True)
class Resource:
    """被访问的资源。

    ``owner`` 是归属用户 id：``-1`` 表示平台/无归属，``0`` 表示匿名本机用户。
    归属判断只看这一个字段，不看路径字符串——路径可以被构造，归属不能。
    """

    kind: str
    ref: str = ""
    owner: int = -1

    def __post_init__(self) -> None:
        if self.kind not in RESOURCE_KINDS:
            raise ValueError(f"未登记的资源种类：{self.kind}")


@dataclass(frozen=True)
class Decision:
    """一次决策的结果。``rule`` 是命中的规则名，用于审计与排查。"""

    effect: Effect
    reason: str
    rule: str
    detail: dict[str, Any] = field(default_factory=dict)

    @property
    def allowed(self) -> bool:
        return self.effect in (Effect.ALLOW, Effect.DEGRADE)

    def to_dict(self) -> dict[str, Any]:
        return {"effect": self.effect.value, "reason": self.reason, "rule": self.rule,
                **self.detail}


# ---------------------------------------------------------------------------
# 规则表
# ---------------------------------------------------------------------------
# 键：(资源种类, 动作) → (效果, 规则名, 理由)
# 只写**不是**默认拒绝的组合。表里查不到 = deny。
_MATRIX: dict[tuple[str, Action], tuple[Effect, str, str]] = {
    # ---- 本任务工作区：智能体唯一可写的地方 ----
    ("workspace", Action.READ): (Effect.ALLOW, "ws-read", "任务工作区可读"),
    ("workspace", Action.WRITE): (Effect.ALLOW, "ws-write", "任务工作区可写（产物与中间文件）"),
    ("workspace", Action.EXECUTE): (Effect.ALLOW, "ws-exec", "任务工作区可执行白名单命令"),

    # ---- 发起用户自己的资料：只读。原始数据不可被智能体改写 ----
    ("user_files", Action.READ): (Effect.ALLOW, "own-files-read", "可读本任务已授权的上传资料"),
    # write / execute 不在表里 → 默认拒绝

    # ---- 发起用户自己的记忆 ----
    ("user_memory", Action.READ): (Effect.ALLOW, "own-memory-read", "可检索本人成功经验"),
    ("user_memory", Action.WRITE): (Effect.ALLOW, "own-memory-write", "可写入本人成功经验"),

    # ---- 管理员建立的内容：只读，永远不可写 ----
    ("catalog", Action.READ): (Effect.ALLOW, "catalog-read", "可读已审核的技能/工具/数据源说明"),
    # write / execute 不在表里 → 默认拒绝

    # ---- 平台自身：只读，且只读公开配置 ----
    ("platform", Action.READ): (Effect.ALLOW, "platform-read", "可读平台公开配置与算法库"),
    # write / execute 不在表里 → 默认拒绝

    # ---- 外部网络：只允许白名单出站，由 agent_guard 在调用点复核 ----
    ("network", Action.READ): (Effect.DEGRADE, "net-allowlist", "仅允许白名单数据源，且须脱敏"),
}

#: 归属不符时覆盖为拒绝的资源种类。跨用户访问没有任何例外。
_OWNERSHIP_REQUIRED = {"user_files", "user_memory", "workspace"}

#: 任何主体、任何动作都拒绝的资源。写在矩阵外是为了让"绝对禁止"不依赖查表顺序。
_ABSOLUTE_DENY: dict[str, str] = {
    "secret": "密钥与凭证不参与任何智能体动作；需要时由服务端在进程内代为使用",
    "other_user": "跨用户数据一律不可访问",
    "server": "服务器上的 kunai 部署目录与宿主机敏感路径不在智能体可达范围内",
}


def _owns(principal: Principal, resource: Resource) -> bool:
    """归属判断。

    工作区按 ``task_id`` 归属（同一用户的两任务互不可写）；
    用户资料与记忆按 ``uid`` 归属。
    """
    if resource.kind == "workspace":
        return bool(principal.task_id) and resource.ref == principal.task_id
    return int(resource.owner) == int(principal.uid)


def decide(principal: Principal, action: Action, resource: Resource) -> Decision:
    """返回一次权限决策。**不产生任何副作用。**"""
    # 1. 绝对禁止优先于一切（包括管理员身份）
    if resource.kind in _ABSOLUTE_DENY:
        return Decision(Effect.DENY, _ABSOLUTE_DENY[resource.kind],
                        f"absolute-deny:{resource.kind}")

    # 2. 归属校验优先于能力表：能力够但不是你的东西，同样拒绝
    if resource.kind in _OWNERSHIP_REQUIRED and not _owns(principal, resource):
        return Decision(
            Effect.DENY,
            f"资源不属于当前主体（kind={resource.kind}）",
            "ownership",
            {"owner": int(resource.owner), "uid": int(principal.uid)},
        )

    # 3. 能力表
    hit = _MATRIX.get((resource.kind, action))
    if hit is None:
        return Decision(Effect.DENY,
                        f"未授权的动作：{resource.kind}.{action.value}",
                        "default-deny")

    effect, rule, reason = hit

    # 4. 角色收窄：planner / coder 不得执行；它们只产出计划与规格
    if action is Action.EXECUTE and principal.is_agent \
            and principal.agent_role in ("planner", "coder"):
        return Decision(
            Effect.DENY,
            f"{principal.agent_role} 角色不得执行命令，只产出计划与执行规格",
            "role-no-exec",
            {"agent_role": principal.agent_role},
        )

    # 5. 写操作只给 executor；planner / coder 改计划不改数据
    if action is Action.WRITE and principal.is_agent \
            and principal.agent_role in ("planner", "coder") \
            and resource.kind in ("workspace", "user_memory"):
        return Decision(
            Effect.DENY,
            f"{principal.agent_role} 角色不得写入 {resource.kind}，只修订计划",
            "role-no-write",
            {"agent_role": principal.agent_role},
        )

    # 6. 智能体不继承管理员权限。管理员身份在智能体侧**不产生任何额外能力**：
    #    剥离后按普通用户继续判定（能力表本身不含管理员专属项，所以剥离即等价于
    #    "没有任何额外能力"）。这里只在**结果会被管理员身份改变**时留痕：
    #    智能体写自己工作区是它的本职，不该被降级成只读——那会让管理员建的任务全部跑不动。
    #    真正要防的"管理员身份让智能体读到别人数据"，由第 1、2 步的绝对禁止
    #    与归属校验拦，不依赖这一步。
    if principal.is_agent and principal.is_admin:
        return Decision(effect, reason, rule,
                        {"admin_stripped": True, "effective_role": "user"})

    return Decision(effect, reason, rule)


def policy_table() -> list[dict[str, str]]:
    """导出规则表，供前端展示与文档生成。避免"文档写一套、代码跑另一套"。"""
    rows = []
    for kind in RESOURCE_KINDS:
        for action in Action:
            if kind in _ABSOLUTE_DENY:
                rows.append({"resource": kind, "action": action.value, "effect": "deny",
                             "rule": f"absolute-deny:{kind}", "reason": _ABSOLUTE_DENY[kind]})
                continue
            hit = _MATRIX.get((kind, action))
            if hit is None:
                rows.append({"resource": kind, "action": action.value, "effect": "deny",
                             "rule": "default-deny", "reason": "未登记的组合默认拒绝"})
            else:
                rows.append({"resource": kind, "action": action.value,
                             "effect": hit[0].value, "rule": hit[1], "reason": hit[2]})
    return rows
