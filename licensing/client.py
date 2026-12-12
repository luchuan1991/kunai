"""kunai 客户端授权 SDK。

用法
----
在算法入口处调用一次即可，失败抛 ``LicenseError``：

    from licensing.client import require_license
    require_license(feature="meddl")        # 只校验是否含 meddl 权限

    # 或显式管理
    lic = LicenseClient()
    info = lic.ensure(feature="medstat")
    print(info["customer"], info["expires_at"])

设计取舍（Windows 单机场景）
---------------------------
1. **机器码用注册表 MachineGuid**，不是 MAC 地址。医生机器换网卡、插拔外接
   显卡坞很常见，MAC 会漂移；MachineGuid 只在重装系统时变化，稳定性最好。
2. **每日续期、7 天离线宽限**。医院内网常有断网维护，宽限期不能太短；
   但也不能太长，否则断网就等于永久授权。
3. **防系统时间回拨**。缓存里记 ``last_seen_ts``，若发现当前时间显著早于
   上次记录，直接判定异常——否则改系统时间就能绕过到期。
4. 缓存文件不加密，但**不含可用信息**：token 本身带签名，篡改即验签失败。
"""
from __future__ import annotations

import base64
import ctypes
import hashlib
import json
import os
import platform
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

GRACE_DAYS = 7                       # 离线宽限期
HEARTBEAT_SECONDS = 24 * 3600        # 心跳间隔
CLOCK_SKEW_TOLERANCE = 3600          # 允许的时钟误差
CACHE_NAME = ".kunai_license.json"

BASE = Path(__file__).resolve().parent
PUB_PATH = BASE / "public_key.pem"
SERVER = os.getenv("KUNAI_LICENSE_SERVER", "https://license.example.com").rstrip("/")
LICENSE_KEY = os.getenv("KUNAI_LICENSE_KEY", "")


class LicenseError(RuntimeError):
    """授权不通过。message 面向最终用户，应当可直接显示。"""


# ---------------------------------------------------------------------------
# 机器码
# ---------------------------------------------------------------------------
def _windows_machine_guid() -> str:
    import winreg

    with winreg.OpenKey(
        winreg.HKEY_LOCAL_MACHINE,
        r"SOFTWARE\Microsoft\Cryptography",
        0,
        winreg.KEY_READ | winreg.KEY_WOW64_64KEY,
    ) as k:
        return str(winreg.QueryValueEx(k, "MachineGuid")[0])


def _volume_serial(drive: str = "C:\\") -> str:
    """系统盘卷序列号，格式化会变，重装以外的硬件改动不影响。"""
    serial = ctypes.c_uint(0)
    ok = ctypes.windll.kernel32.GetVolumeInformationW(  # type: ignore[attr-defined]
        ctypes.c_wchar_p(drive), None, 0, ctypes.byref(serial), None, None, None, 0
    )
    return f"{serial.value:08X}" if ok else ""


def _linux_machine_id() -> str:
    for p in ("/etc/machine-id", "/var/lib/dbus/machine-id",
              "/sys/class/dmi/id/product_uuid"):
        try:
            s = Path(p).read_text().strip()
            if s:
                return s
        except OSError:
            continue
    return ""


def machine_id() -> str:
    """返回 32 位十六进制机器指纹。原始硬件信息不外传，只上传哈希。"""
    parts: list[str] = [platform.node()]
    if sys.platform == "win32":
        try:
            parts.append(_windows_machine_guid())
        except OSError:
            parts.append("no-guid")
        parts.append(_volume_serial())
    else:
        parts.append(_linux_machine_id())

    raw = "|".join(p for p in parts if p).encode("utf-8", "ignore")
    return hashlib.sha256(raw).hexdigest()[:32]


# ---------------------------------------------------------------------------
# 缓存
# ---------------------------------------------------------------------------
def _cache_path() -> Path:
    """优先用户目录，避免 Program Files 无写权限。"""
    root = Path(os.getenv("LOCALAPPDATA") or Path.home())
    d = root / "kunai"
    d.mkdir(parents=True, exist_ok=True)
    return d / CACHE_NAME


def _read_cache() -> dict:
    try:
        return json.loads(_cache_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_cache(data: dict) -> None:
    try:
        _cache_path().write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass  # 缓存写失败不影响本次运行


# ---------------------------------------------------------------------------
# 验签
# ---------------------------------------------------------------------------
def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def verify_token(token: str, pub_pem: bytes) -> dict:
    """校验签名并返回 payload。签名不通过抛 LicenseError。"""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        body, sig = token.split(".")
    except ValueError as exc:
        raise LicenseError("授权文件格式错误") from exc

    pub = serialization.load_pem_public_key(pub_pem)
    if not isinstance(pub, Ed25519PublicKey):
        raise LicenseError("内置公钥类型错误")
    try:
        pub.verify(_b64d(sig), _b64d(body))
    except Exception as exc:  # InvalidSignature 等
        raise LicenseError("授权校验失败：文件可能被修改或并非本产品签发") from exc
    return json.loads(_b64d(body))


# ---------------------------------------------------------------------------
# 主客户端
# ---------------------------------------------------------------------------
class LicenseClient:
    def __init__(self, server: str = SERVER, key: str = LICENSE_KEY,
                 pub_path: Path = PUB_PATH, timeout: float = 8.0) -> None:
        self.server = server.rstrip("/")
        self.key = key
        self.pub_path = pub_path
        self.timeout = timeout
        self._mid = machine_id()

    # -- 网络 --------------------------------------------------------------
    def _post(self, path: str, payload: dict) -> dict:
        req = urllib.request.Request(
            self.server + path,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        ctx = ssl.create_default_context()
        with urllib.request.urlopen(req, timeout=self.timeout, context=ctx) as resp:
            return json.loads(resp.read().decode())

    # -- 校验 --------------------------------------------------------------
    def _check_local(self, token: str) -> dict:
        if not self.pub_path.exists():
            raise LicenseError("缺少授权公钥文件 public_key.pem，安装包不完整")
        payload = verify_token(token, self.pub_path.read_bytes())

        if payload.get("mid") != self._mid:
            raise LicenseError("该授权不属于本机。如需迁移，请联系服务商解绑")

        now = datetime.now(timezone.utc)
        exp = payload.get("exp", "")
        if exp and now.date() > datetime.fromisoformat(exp).date():
            raise LicenseError(f"授权已于 {exp} 到期，请续费后重试")
        return payload

    def _check_clock(self, cache: dict) -> None:
        last = float(cache.get("last_seen_ts", 0) or 0)
        if last and time.time() < last - CLOCK_SKEW_TOLERANCE:
            raise LicenseError(
                "检测到系统时间被向前调整。请恢复正确时间后重试，否则授权无法校验"
            )

    def _refresh(self) -> str:
        """向服务器换取新 token。网络失败抛 ConnectionError，授权失败抛 LicenseError。"""
        if not self.key:
            raise LicenseError("未配置授权码，请运行激活程序或设置 KUNAI_LICENSE_KEY")
        try:
            data = self._post("/license", {"key": self.key, "machine_id": self._mid})
        except urllib.error.HTTPError as exc:
            try:
                detail = json.loads(exc.read().decode()).get("detail", "")
            except Exception:
                detail = ""
            raise LicenseError(detail or f"授权被拒绝（HTTP {exc.code}）") from exc
        except (urllib.error.URLError, socket.timeout, OSError) as exc:
            raise ConnectionError(str(exc)) from exc
        return data["token"]

    # -- 对外入口 ----------------------------------------------------------
    def ensure(self, feature: str | None = None, force_online: bool = False) -> dict:
        """确保授权有效；返回 payload（含 customer / expires_at / features）。"""
        cache = _read_cache()
        self._check_clock(cache)

        token = cache.get("token", "")
        if token:
            try:
                payload = self._check_local(token)
            except LicenseError:
                payload = {}
            else:
                age = time.time() - float(cache.get("last_ok_ts", 0) or 0)
                if age < HEARTBEAT_SECONDS and not force_online:
                    return self._finish(payload, feature)

        # 需要联网续期
        try:
            token = self._refresh()
            payload = self._check_local(token)
            cache.update(token=token, last_ok_ts=time.time(), last_seen_ts=time.time())
            _write_cache(cache)
            return self._finish(payload, feature)
        except ConnectionError:
            # 离线：靠上次成功时间 + 宽限期
            last_ok = float(cache.get("last_ok_ts", 0) or 0)
            if not last_ok:
                raise LicenseError(
                    "首次使用需联网激活。请检查网络或联系管理员完成离线激活"
                ) from None
            offline_days = (time.time() - last_ok) / 86400
            if offline_days > GRACE_DAYS:
                raise LicenseError(
                    f"已离线 {offline_days:.0f} 天，超过 {GRACE_DAYS} 天宽限期。"
                    "请连接网络后重试"
                ) from None
            try:
                payload = self._check_local(cache.get("token", ""))
            except LicenseError:
                raise LicenseError("授权已失效且无法联网续期，请检查网络") from None
            cache["last_seen_ts"] = time.time()
            _write_cache(cache)
            return self._finish(payload, feature, offline_days=offline_days)

    @staticmethod
    def _finish(payload: dict, feature: str | None, offline_days: float = 0) -> dict:
        if feature and feature not in payload.get("feat", []):
            raise LicenseError(f"当前授权不含「{feature}」模块，请升级授权范围")
        payload["offline_days"] = round(offline_days, 1)
        return payload


_default: LicenseClient | None = None


def require_license(feature: str | None = None) -> dict:
    """模块级快捷入口，内部复用单例，避免重复读盘。"""
    global _default
    if _default is None:
        _default = LicenseClient()
    return _default.ensure(feature=feature)


if __name__ == "__main__":
    try:
        info = LicenseClient().ensure()
        print("授权正常")
        print(f"  客户：{info.get('sub')}")
        print(f"  到期：{info.get('exp')}")
        print(f"  模块：{', '.join(info.get('feat', []))}")
        print(f"  机器码：{machine_id()}")
    except LicenseError as exc:
        print(f"授权失败：{exc}")
        raise SystemExit(1) from exc
