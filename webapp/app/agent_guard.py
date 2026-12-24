"""权限拦截与审计：把 :mod:`agent_policy` 的决策接到真实执行口上。

四个拦截点
----------
1. :func:`guard_path`   —— 任何要落到文件系统上的读写，先过路径守卫；
2. :func:`guard_command` —— 进沙箱前再核一次命令与参数（沙箱自己也核，双保险）；
3. :func:`guard_output`  —— 产物与模型输出出站前扫敏感信息；
4. :func:`guard_network` —— 出站请求只允许白名单主机。

为什么路径守卫要单独做
----------------------
实测（2026-12-15）：``sandbox._guard_args`` 只检查**绝对路径**参数，
``cat ../../../secret.txt`` 能读到工作区外的文件。沙箱的 cwd 边界是对的，
但参数里的相对路径没被解析成绝对路径再比对，等于边界只挡了一半。
这里统一按"解析后的真实路径"判断，相对穿越与符号链接一并拦住。

降级而不是报错
--------------
拦截分两类：**该拒绝的拒绝**（越权、跨用户、密钥），**能降级的降级**
（换等价路径、标注后继续）。把两类都做成 raise，智能体就会在
"只是路径写法不规范"这种小事上整体失败——那是可用性问题，不是安全问题。
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any, Iterable

from .agent_policy import Action, Decision, Effect, Principal, Resource, decide

__all__ = [
    "PolicyDenied", "PolicyEscalate",
    "guard_path", "guard_command", "guard_output", "guard_network",
    "audit", "redact", "SERVER_MARKERS", "NETWORK_ALLOWLIST",
]


class PolicyDenied(PermissionError):
    """越权：必须拒绝，不重试、不降级。"""

    def __init__(self, decision: Decision):
        self.decision = decision
        super().__init__(f"[{decision.rule}] {decision.reason}")


class PolicyEscalate(RuntimeError):
    """需要人工介入：当前主体拿不到所需的东西，停下来问人。"""

    def __init__(self, decision: Decision):
        self.decision = decision
        super().__init__(f"[{decision.rule}] {decision.reason}")


# ---------------------------------------------------------------------------
# 路径守卫
# ---------------------------------------------------------------------------
#: 服务器上 kunai 部署与宿主敏感路径的特征。命中即判为 ``server`` 资源。
#: 写成特征而不是完整路径，是因为部署位置会变（/data/kunai、/opt/kunai、
#: D:\kunai 都有可能），而"这些名字意味着什么"不会变。
SERVER_MARKERS: tuple[str, ...] = (
    "/data/kunai", "/opt/kunai", "/srv/kunai", "/root/.kunai",
    "/var/lib/kunai", "/etc/kunai",
    ".kunai-backup.pass", "llm-master.key", "llm.key", "gpu.key",
    "/.ssh/", "/.aws/", "/.kube/", "/etc/shadow", "/etc/passwd",
    "id_rsa", "id_ed25519", ".env",
)

#: 平台自身目录：智能体只读，不可写。
_PLATFORM_MARKERS: tuple[str, ...] = (
    "/webapp/app/", "/kunai_std/", "/packages/", "/config/", "/licensing/",
    "/deploy/", "/agents/", "/skills/",
)


def _classify(resolved: Path, workspace: Path) -> str:
    """把一个已解析的路径归到资源种类。顺序即优先级。"""
    posix = resolved.as_posix().lower()
    if any(m in posix for m in SERVER_MARKERS):
        return "server"
    if resolved == workspace or workspace in resolved.parents:
        return "workspace"
    if any(m in posix for m in _PLATFORM_MARKERS):
        return "platform"
    return "other_user"      # 工作区与平台之外的路径，一律按"不是你的"处理


def guard_path(path: str | Path, action: Action, principal: Principal, *,
               workspace: Path, allow_platform_read: bool = True) -> Decision:
    """路径级权限判定。**解析后再判**，相对穿越与符号链接都拦得住。

    ``allow_platform_read``：智能体读技能说明、算法库是正常需求（``catalog``/
    ``platform`` 只读已放行）。写平台目录永远拒绝，不受这个开关影响。
    """
    workspace = Path(workspace).resolve()
    try:
        resolved = Path(path).expanduser().resolve()
    except (OSError, ValueError) as exc:
        raise PolicyDenied(Decision(Effect.DENY, f"路径无法解析：{exc}", "bad-path")) from exc

    kind = _classify(resolved, workspace)
    if kind == "workspace":
        resource = Resource("workspace", ref=principal.task_id, owner=principal.uid)
    elif kind == "platform":
        resource = Resource("platform", ref=str(resolved))
    elif kind == "server":
        resource = Resource("server", ref=str(resolved))
    else:
        # 工作区与平台之外、又没命中服务器特征的路径：按"不是你的东西"处理。
        # 归到 other_user 而不是 server，审计里才能分清"误入他人数据"与
        # "试图碰服务器部署目录"——两者的严重程度与排查方向都不同。
        resource = Resource("other_user", ref=str(resolved), owner=-1)

    decision = decide(principal, action, resource)

    # 平台只读：写一律拒绝，读按开关
    if kind == "platform":
        if action is not Action.READ or not allow_platform_read:
            decision = Decision(Effect.DENY,
                                f"平台目录不可{'读' if action is Action.READ else '写'}：{resolved.name}",
                                "platform-readonly")
        else:
            decision = Decision(Effect.ALLOW, "可读平台公开文件", "platform-read")

    if decision.effect is Effect.DENY:
        audit("agent_policy", principal, decision,
              target=str(resolved)[:200], action=action.value)
        raise PolicyDenied(decision)
    if decision.effect is Effect.ESCALATE:
        raise PolicyEscalate(decision)
    return decision


# ---------------------------------------------------------------------------
# 命令守卫
# ---------------------------------------------------------------------------
#: 参数里出现这些片段即拒绝。沙箱按可执行名白名单，挡不住参数里的越权。
_DANGEROUS_ARGS = re.compile(
    r"(\.\./|\.\.\\)"                       # 相对穿越
    r"|(^|[/\\])etc[/\\](shadow|passwd|sudoers)"
    r"|(^|[/\\])\.ssh[/\\]"
    r"|(^|[/\\])\.aws[/\\]"
    r"|\.kunai-backup\.pass"
    r"|(^|[/\\])\.env($|[/\\])"
    r"|--?password|--?token|--?api[-_]?key"
    r"|(^|\s)chmod\s+(-R\s+)?777"
    r"|curl\s+.*\|\s*(ba)?sh"               # 下载即执行
    r"|rm\s+(-[a-z]*[rf][a-z]*)\s+/",       # 删根
    re.I)


def guard_command(argv: list[str], principal: Principal, *, workspace: Path) -> Decision:
    """进沙箱前的命令复核。沙箱自己还会再核一遍，这里负责参数语义。"""
    joined = " ".join(str(a) for a in argv)
    hit = _DANGEROUS_ARGS.search(joined)
    if hit:
        decision = Decision(Effect.DENY,
                            f"命令参数命中越权特征：{hit.group(0)[:60]}",
                            "dangerous-arg", {"argv0": str(argv[0])[:60]})
        audit("agent_policy", principal, decision, action=Action.EXECUTE.value,
              target=joined[:200])
        raise PolicyDenied(decision)

    # 参数里的路径逐个过路径守卫（绝对路径沙箱会拦，相对路径这里拦）
    for token in argv[1:]:
        if not token or token.startswith("-"):
            continue
        cand = token.split("=", 1)[-1] if token.startswith("--") else token
        if not (("/" in cand) or ("\\" in cand) or cand.startswith("~")):
            continue
        target = cand if not Path(cand).is_absolute() else cand
        probe = Path(target)
        if not probe.is_absolute():
            probe = Path(workspace) / probe
        guard_path(probe, Action.READ, principal, workspace=workspace)

    return Decision(Effect.ALLOW, "命令参数未命中越权特征", "cmd-ok")


# ---------------------------------------------------------------------------
# 敏感信息扫描
# ---------------------------------------------------------------------------
#: 出站内容里不许出现的东西。命中即脱敏；命中"凭证"类直接拒绝出站。
_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("api_key", re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b"), "redact"),
    ("bearer", re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{20,}", re.I), "redact"),
    ("aws_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "redact"),
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "block"),
    ("sealed_blob", re.compile(r"\b(dpapi1|aes1):[A-Za-z0-9+/=]{16,}"), "block"),
    ("pass_file", re.compile(r"kunai-backup\.pass", re.I), "block"),
    ("basic_auth", re.compile(r"://[^/\s:@]+:[^/\s:@]{6,}@"), "redact"),
    ("cn_idcard", re.compile(r"\b[1-9]\d{5}(19|20)\d{2}(0[1-9]|1[0-2])"
                             r"(0[1-9]|[12]\d|3[01])\d{3}[\dXx]\b"), "redact"),
    ("cn_phone", re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"), "redact"),
)

_REDACTED = "«已脱敏»"


def redact(text: str) -> tuple[str, list[str]]:
    """按模式脱敏。返回 (脱敏后文本, 命中的模式名)。``block`` 类同样脱敏，
    是否拒绝出站由调用方按 :func:`scan_secrets` 的结果决定。"""
    hits: list[str] = []
    out = str(text or "")
    for name, pattern, _level in _SECRET_PATTERNS:
        if pattern.search(out):
            hits.append(name)
            out = pattern.sub(_REDACTED, out)
    return out, hits


def scan_secrets(text: str) -> list[str]:
    """只报告命中，不改文本。"""
    return [name for name, pattern, _ in _SECRET_PATTERNS if pattern.search(str(text or ""))]


def guard_output(text: str, principal: Principal, *, target: str = "") -> str:
    """产物 / 模型输出出站前扫描。

    命中凭证类（``block``）→ 拒绝出站并留痕，因为"脱敏后的密钥残片"仍可能
    被用来定位凭证；命中可脱敏类 → 脱敏后放行，并在产物里留下标记，
    让用户看得见"这里原本有东西被处理过"。
    """
    blocked = [name for name, pattern, level in _SECRET_PATTERNS
               if level == "block" and pattern.search(str(text or ""))]
    if blocked:
        decision = Decision(Effect.DENY, f"输出含凭证类敏感信息：{'、'.join(blocked)}",
                            "secret-in-output", {"patterns": blocked})
        audit("agent_secret_blocked", principal, decision, target=target[:200])
        raise PolicyDenied(decision)

    clean, hits = redact(text)
    if hits:
        audit("agent_secret_redacted", principal,
              Decision(Effect.DEGRADE, f"输出已脱敏：{'、'.join(hits)}", "secret-redacted",
                       {"patterns": hits}),
              target=target[:200])
    return clean


# ---------------------------------------------------------------------------
# 网络守卫
# ---------------------------------------------------------------------------
#: 允许智能体出站的主机。只放**官方 API**：文献检索走 NCBI E-utilities，
#: 不内置任何需要绕过验证码或付费墙的实现。
NETWORK_ALLOWLIST: tuple[str, ...] = (
    "eutils.ncbi.nlm.nih.gov",
    "api.crossref.org",
    "api.semanticscholar.org",
    "api.openalex.org",
    "api.biorxiv.org",
    "www.ebi.ac.uk",
)


def guard_network(url: str, principal: Principal) -> Decision:
    """出站主机白名单。回环地址放行（本机服务不算外发）。"""
    from urllib.parse import urlsplit

    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError as exc:
        raise PolicyDenied(Decision(Effect.DENY, f"URL 无法解析：{exc}", "bad-url")) from exc

    if host in ("127.0.0.1", "localhost", "::1"):
        return Decision(Effect.ALLOW, "本机回环，不出网", "net-loopback")

    decision = decide(principal, Action.READ, Resource("network", ref=host))
    if host not in NETWORK_ALLOWLIST:
        decision = Decision(Effect.DENY, f"主机不在出站白名单：{host or '(空)'}",
                            "net-not-allowlisted")
    if decision.effect is Effect.DENY:
        audit("agent_policy", principal, decision, action=Action.READ.value, target=host)
        raise PolicyDenied(decision)
    return decision


# ---------------------------------------------------------------------------
# 审计
# ---------------------------------------------------------------------------
def audit(event: str, principal: Principal, decision: Decision, *,
          target: str = "", action: str = "") -> dict[str, Any]:
    """写一条权限事件。

    **只记决策与目标，不记内容。** 审计日志本身若含密钥或患者数据，
    等于把泄漏面从产物挪到了没人管权限的日志文件。
    """
    from . import audit_log

    detail = {
        "rule": decision.rule,
        "effect": decision.effect.value,
        "action": action or "",
        "target": target,
        "agent_role": principal.agent_role,
        "task_id": principal.task_id,
    }
    try:
        return audit_log.record(event, principal.task_id or "",
                                f"{decision.rule} · {decision.reason}"[:400],
                                detail=detail, actor=f"u{principal.uid}")
    except ValueError:
        # 事件类型未登记：退到通用事件，不让审计失败拖垮主流程
        try:
            return audit_log.record("verify", principal.task_id or "",
                                    f"[{event}] {decision.rule}"[:400],
                                    detail=detail, actor=f"u{principal.uid}")
        except Exception:  # noqa: BLE001
            return {"ok": False}
    except Exception:  # noqa: BLE001
        return {"ok": False}
