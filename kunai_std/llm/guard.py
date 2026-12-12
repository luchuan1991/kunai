"""出网与隐私双闸：送给大模型之前先过一遍。

医院场景的两条硬约束
------------------
1. **数据不出院**：默认只允许内网/本机端点（10./172.16-31./192.168./127./::1）。
   要连公网 API 必须显式设 ``KUNAI_LLM_ALLOW_PUBLIC=1``，并在审计日志留痕。
2. **PHI 不外发**：身份证、手机号、姓名+床号等直接标识符必须在发送前脱敏。

本模块只做"检查与脱敏"，不负责拦截（拦截由调用方决定），这样既能当门禁，
也能当"体检工具"扫描历史数据。
"""
from __future__ import annotations

import ipaddress
import os
import re
from urllib.parse import urlparse

#: 直接标识符模式（宁可多报，不可漏报）
PATTERNS = {
    "身份证": re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"),
    "手机号": re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    "住院号": re.compile(r"(?:住院号|病案号|门诊号|MRN)[:：]?\s*[A-Za-z0-9\-]{4,20}"),
    "姓名标注": re.compile(r"(?:患者|病人|姓名)[:：]\s*[\u4e00-\u9fa5]{2,4}"),
    "邮箱": re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),
    "床号": re.compile(r"\d{1,3}\s*床"),
}

_LOCAL_SUFFIX = (".local", ".internal", ".hospital", ".lan")


def is_local_endpoint(url: str) -> tuple[bool, str]:
    """判断端点是否属于内网/本机。返回 (是否本地, 说明)。"""
    try:
        host = urlparse(url).hostname or ""
    except Exception:
        return False, "URL 无法解析"
    if not host:
        return False, "URL 缺少主机名"
    low = host.lower()
    if low in {"localhost", "127.0.0.1", "::1"} or low.endswith(_LOCAL_SUFFIX):
        return True, f"本机/内网域名 {host}"
    try:
        ip = ipaddress.ip_address(low)
        if ip.is_private or ip.is_loopback:
            return True, f"私有地址 {host}"
        return False, f"公网地址 {host}"
    except ValueError:
        # 主机名不是 IP：无法判断，按"非本地"处理（保守）
        return False, f"无法确认归属的主机名 {host}"


def scan_phi(text: str) -> list[dict]:
    """扫描直接标识符，返回命中列表（类型 + 位置 + 原文）。"""
    findings = []
    for name, pat in PATTERNS.items():
        for m in pat.finditer(text or ""):
            findings.append({"类型": name, "命中": m.group(0), "位置": m.start()})
    return findings


def redact(text: str, keep_tail: int = 2) -> str:
    """脱敏：保留末 ``keep_tail`` 位便于人工核对，其余用 ``*`` 替换。"""
    out = text or ""
    for name, pat in PATTERNS.items():
        def _mask(m, k=keep_tail):
            s = m.group(0)
            if name == "姓名标注" and len(s) > 3:
                return s[:3] + "*" * (len(s) - 3)
            return "*" * max(len(s) - k, 1) + s[-k:]

        out = pat.sub(_mask, out)
    return out


def check_outbound(text: str, url: str | None = None) -> dict:
    """发送前检查：端点是否本地 + 是否含 PHI，返回可直接记日志的字典。"""
    allow_public = os.getenv("KUNAI_LLM_ALLOW_PUBLIC", "").lower() in ("1", "true", "yes")
    local, why = (is_local_endpoint(url) if url else (True, "未指定端点"))
    findings = scan_phi(text)
    reasons: list[str] = []
    if not local and not allow_public:
        reasons.append(f"端点非内网（{why}），已阻止；如确需外发请设 KUNAI_LLM_ALLOW_PUBLIC=1")
    if findings:
        kinds = sorted({f["类型"] for f in findings})
        reasons.append(f"文本含直接标识符：{kinds}，请先 redact() 再发送")
    return {
        "ok": not reasons,
        "local_endpoint": local,
        "endpoint_note": why,
        "phi_types": sorted({f["类型"] for f in findings}),
        "phi_count": len(findings),
        "reasons": reasons,
    }


def assert_safe(text: str, url: str | None = None) -> str:
    """门禁版：不安全直接抛错。返回脱敏后的文本（安全时原样返回）。"""
    verdict = check_outbound(text, url)
    if not verdict["ok"]:
        raise PermissionError("；".join(verdict["reasons"]))
    return redact(text)
