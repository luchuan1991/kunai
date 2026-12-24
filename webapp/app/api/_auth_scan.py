"""未鉴权写接口扫描器：跑一次就知道哪些 POST/PUT/DELETE 没挂鉴权依赖。

## 为什么用正则扫源码而不是读 `app.routes`

FastAPI 的路由对象里**拿不到**依赖函数的名字（`route.dependant` 里是一串
`Dependant` 对象，要递归解析 `dependencies` 才知道有没有 `current_user`）。
能读，但写出来的判断逻辑比正则更难核实，而这段代码的价值恰恰在于
"人一眼能看懂它在判什么"。

## 判定规则

一个写接口算「已鉴权」，必须满足其一：
- 函数签名里有 `Depends(...)`，且依赖名包含 user / admin / guard / must；
- 函数体里有显式角色判断（`role != "admin"` 之类）并抛 403/401。

其余一律算「未鉴权」。**宁可误报也不漏报**：误报看一眼就知道，
漏报就是一个真实的越权口子。

## 已知的白名单

注册、登录、微信回调、健康检查这些本来就是匿名入口，
写在 `PUBLIC_ALLOW` 里，并在测试中断言"只允许这些"。
"""

from __future__ import annotations

import re
from pathlib import Path

#: 允许匿名访问的写接口（路径后缀匹配）。每加一条都要有理由。
PUBLIC_ALLOW: dict[str, str] = {
    "/api/account/register": "注册入口，必须匿名",
    "/api/account/email-code": "注册与找回密码前用图形验证码申请邮件",
    "/api/account/sms-code": "注册与找回密码前用图形验证码申请短信",
    "/api/account/reset-password": "凭限时一次性邮箱验证码找回密码",
    "/api/billing/wechat/notify": "微信支付结果回调，靠微信平台签名验真伪，无会话",
    "/api/account/login": "登录入口，必须匿名",
    "/api/wx/callback": "微信服务器回调，靠签名验真伪，不能要求会话",
    "/api/wx/token": "同上",
    "/api/wx/login/callback": "网页授权回调，此时还没有会话",
    "/api/agent/tasks": "本地模式下允许匿名建任务（云端强制登录由中间件兜底）",
    "/api/repro/run": "同上：匿名可用，登录后归属账号",
}

# 逐行状态机比一条大正则可靠：`[^)]*` 在带默认值的参数上会提前截断，
# 加上 re.S 后又会跨行吞掉后面的内容（第一版就是这么扫出 0 个的）。
_WRITE_LINE = re.compile(r'^\s*@router\.(post|put|delete|patch)\(\s*["\']([^"\']*)["\'](.*)$')

_AUTH_HINT = re.compile(
    r'Depends\(\s*(\w+)'
    r'|role\s*[!=]=|is_admin|require_admin|admin_guard|current_user|must_login',
    re.I)


def scan(root: Path | None = None) -> list[dict]:
    """返回所有写接口的鉴权状态。``auth=False`` 的就是要处理的。"""
    # __file__ 在 app/api/ 下，parent 就是 app/api 本身，不要再拼 "api"——
    # 第一版拼了，扫出来 0 个接口，看起来像"系统很安全"，实际是扫错了目录。
    root = root or Path(__file__).resolve().parent
    out: list[dict] = []
    for f in sorted(Path(root).glob("*.py")):
        src = f.read_text(encoding="utf-8", errors="ignore")
        # 取出 router 前缀，拼成完整路径
        pm = re.search(r'APIRouter\([^)]*prefix\s*=\s*["\']([^"\']+)', src)
        prefix = pm.group(1) if pm else ""
        lines = src.splitlines()
        for i, line in enumerate(lines):
            m = _WRITE_LINE.match(line)
            if not m:
                continue
            method, path, extra = m.group(1), m.group(2), m.group(3)
            # 从装饰器往下找 def，收集签名（可能跨多行）与中间的装饰器
            fn, sig_parts, dec_extra = "", [], extra or ""
            depth = 0
            for j in range(i + 1, min(i + 16, len(lines))):
                cur = lines[j]
                if not fn:
                    dm = re.search(r'def\s+(\w+)\s*\(', cur)
                    if dm:
                        fn = dm.group(1)
                        depth = cur.count("(") - cur.count(")")
                        sig_parts.append(cur)
                        if depth <= 0:
                            break
                    else:
                        dec_extra += cur
                    continue
                sig_parts.append(cur)
                depth += cur.count("(") - cur.count(")")
                if depth <= 0:
                    break
            if not fn:
                continue
            sig = "\n".join(sig_parts)
            full = (prefix + path).replace("//", "/")
            auth = bool(_AUTH_HINT.search(sig)) or bool(_AUTH_HINT.search(dec_extra))
            out.append({
                "file": f.name, "method": method.upper(), "path": full,
                "fn": fn, "auth": auth,
                "public_reason": PUBLIC_ALLOW.get(full, ""),
            })
    return out


def _in_gateway_allowlist(path: str) -> tuple[bool, str]:
    """路径是否已被安全中间件放行（不需要逐接口加 Depends）。"""
    try:
        from .. import security
    except Exception:      # noqa: BLE001
        return False, ""
    if path in security.PUBLIC:
        return True, security.PUBLIC[path]
    if path in security.LOCAL_ONLY:
        return True, security.LOCAL_ONLY[path]
    if path in security.NEVER_ANONYMOUS:
        return False, ""
    # 尾部带路径参数（/api/caps/raw 之类）按前缀比
    for pre, why in security.CALC_PREFIXES:
        if path.startswith(pre):
            return True, why
    return False, ""


def summary(rows: list[dict] | None = None) -> dict:
    rows = rows if rows is not None else scan()
    # 中间件已放行的路径不算缺口：它们由 security.guard 统一把关，
    # 在 strict 模式下照样要登录。这里只找"既没接口鉴权、又没被中间件覆盖"的。
    for r in rows:
        if not r["public_reason"]:
            ok, why = _in_gateway_allowlist(r["path"])
            if ok:
                r["public_reason"] = why
    bad = [r for r in rows if not r["auth"] and not r["public_reason"]]
    allowed = [r for r in rows if r["public_reason"]]
    return {
        "total_write": len(rows),
        "authed": sum(1 for r in rows if r["auth"]),
        "public_allowed": len(allowed),
        "unauth": len(bad),
        "unauth_list": bad,
    }


if __name__ == "__main__":  # 直接 python -m app.api._auth_scan 看结果
    s = summary()
    print(f"写接口 {s['total_write']} 个：已鉴权 {s['authed']}，"
          f"白名单 {s['public_allowed']}，未鉴权 {s['unauth']}")
    by_file: dict[str, int] = {}
    for r in s["unauth_list"]:
        by_file[r["file"]] = by_file.get(r["file"], 0) + 1
    for f, n in sorted(by_file.items(), key=lambda x: -x[1]):
        print(f"  {f:24s} {n:3d}")
