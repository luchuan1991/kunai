"""Device-bound membership validation for the desktop product.

The customer application never contains a server secret.  It proves
possession of its DPAPI-protected device key with a one-time challenge, then
accepts only an entitlement signed by the server's Ed25519 private key.
"""

from __future__ import annotations

import base64
import hmac
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from .device_identity import (
    DEFAULT_IDENTITY_PATH,
    DeviceCryptoUnavailable,
    DeviceIdentity,
    DeviceIdentityError,
    DeviceIdentityStore,
    DeviceProtectionError,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CACHE_PATH = PROJECT_ROOT / "runtime" / "membership" / "entitlement.json"
APP_ID = "com.huangsir.radiomics.desktop"
APP_VERSION = os.environ.get("HUANGSIR_APP_VERSION", "0.1.0").strip() or "0.1.0"
ENTITLEMENT_CONTEXT = b"HUANGSIR-LICENSE-ENTITLEMENT-V1\n"
MAX_REMOTE_RESPONSE_BYTES = 65536
MAX_ENTITLEMENT_BYTES = 32768
DEFAULT_TIMEOUT_SECONDS = 8.0
MAX_CHALLENGE_LIFETIME_SECONDS = 600
CLOCK_SKEW_SECONDS = 300


class MembershipError(RuntimeError):
    """Base error for safe, user-facing membership failures."""


class MembershipConfigurationError(MembershipError):
    """Raised when the client trust or endpoint configuration is invalid."""


class MembershipNetworkError(MembershipError):
    """Raised for temporary connectivity failures that may use signed cache."""


class MembershipProtocolError(MembershipError):
    """Raised when a server response violates the signed protocol."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: Optional[datetime]) -> datetime:
    current = value or _utc_now()
    if current.tzinfo is None:
        return current.replace(tzinfo=timezone.utc)
    return current.astimezone(timezone.utc)


def _iso_utc(value: datetime) -> str:
    return _as_utc(value).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_iso_utc(value: object, field: str) -> datetime:
    text = str(value or "").strip()
    if not text or len(text) > 40:
        raise MembershipProtocolError("授权字段 {} 无效。".format(field))
    normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        parsed = datetime.fromisoformat(normalized)
    except (TypeError, ValueError) as exc:
        raise MembershipProtocolError("授权字段 {} 无效。".format(field)) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _b64url_encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _b64url_decode(value: object, maximum: int, field: str) -> bytes:
    text = str(value or "").strip()
    if not text or len(text) > maximum * 2:
        raise MembershipProtocolError("{}格式无效。".format(field))
    try:
        decoded = base64.b64decode(
            (text + "=" * (-len(text) % 4)).encode("ascii"),
            altchars=b"-_",
            validate=True,
        )
    except (UnicodeEncodeError, ValueError) as exc:
        raise MembershipProtocolError("{}格式无效。".format(field)) from exc
    if len(decoded) > maximum:
        raise MembershipProtocolError("{}超出限制。".format(field))
    return decoded


def _server_public_key_bytes(value: Optional[Any] = None) -> bytes:
    configured = value
    if configured is None:
        configured = os.environ.get("HUANGSIR_LICENSE_SERVER_PUBLIC_KEY", "").strip()
    if isinstance(configured, bytes):
        key_bytes = configured
    else:
        if not str(configured or "").strip():
            raise MembershipConfigurationError("尚未配置授权服务器公钥。")
        key_bytes = _b64url_decode(configured, 64, "授权服务器公钥")
    if len(key_bytes) != 32:
        raise MembershipConfigurationError("授权服务器公钥长度无效。")
    return key_bytes


def _clean_ascii(value: object, field: str, maximum: int) -> str:
    text = str(value or "").strip()
    if not text or len(text) > maximum or any(ord(char) < 33 or ord(char) > 126 for char in text):
        raise MembershipProtocolError("{}格式无效。".format(field))
    return text


def _validate_api_base(value: Optional[str] = None) -> str:
    api_url = str(
        value if value is not None else os.environ.get("HUANGSIR_LICENSE_API_URL", "")
    ).strip()
    if not api_url:
        raise MembershipConfigurationError("尚未配置云端设备授权地址。")
    parsed = urlparse(api_url)
    local_hosts = {"127.0.0.1", "localhost", "::1"}
    secure = parsed.scheme == "https"
    local_development = parsed.scheme == "http" and parsed.hostname in local_hosts
    if not (secure or local_development):
        raise MembershipConfigurationError("设备授权服务必须使用 HTTPS。")
    if parsed.username or parsed.password or parsed.query or parsed.fragment or not parsed.hostname:
        raise MembershipConfigurationError("设备授权服务地址格式无效。")
    return api_url.rstrip("/")


def _timeout_seconds() -> float:
    try:
        value = float(os.environ.get("HUANGSIR_LICENSE_TIMEOUT", DEFAULT_TIMEOUT_SECONDS))
    except (TypeError, ValueError):
        value = DEFAULT_TIMEOUT_SECONDS
    return min(20.0, max(2.0, value))


def _post_json(url: str, payload: Mapping[str, Any]) -> Dict[str, Any]:
    encoded = json.dumps(dict(payload), ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    request = Request(
        url,
        data=encoded,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "HuangSir-Radiomics/{}".format(APP_VERSION),
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=_timeout_seconds()) as response:
            raw = response.read(MAX_REMOTE_RESPONSE_BYTES + 1)
    except HTTPError as exc:
        raise MembershipProtocolError("云端授权拒绝了本次校验。") from exc
    except (URLError, OSError, TimeoutError) as exc:
        raise MembershipNetworkError("暂时无法连接云端授权服务。") from exc
    if len(raw) > MAX_REMOTE_RESPONSE_BYTES:
        raise MembershipProtocolError("云端授权响应超出限制。")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, json.JSONDecodeError) as exc:
        raise MembershipProtocolError("云端授权响应格式无效。") from exc
    if not isinstance(data, dict):
        raise MembershipProtocolError("云端授权响应格式无效。")
    return data


def verify_entitlement_envelope(
    envelope: Mapping[str, Any],
    server_public_key: Any,
    expected_device_code: str,
    now: Optional[datetime] = None,
    offline: bool = False,
) -> Dict[str, Any]:
    """Verify a server-signed entitlement and return its safe public claims."""

    if not isinstance(envelope, Mapping):
        raise MembershipProtocolError("授权凭证结构无效。")
    payload_bytes = _b64url_decode(envelope.get("payload"), MAX_ENTITLEMENT_BYTES, "授权载荷")
    signature = _b64url_decode(envelope.get("signature"), 128, "授权签名")
    if len(signature) != 64:
        raise MembershipProtocolError("授权签名长度无效。")
    public_key_bytes = _server_public_key_bytes(server_public_key)
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except (ImportError, OSError) as exc:
        raise DeviceCryptoUnavailable("设备授权组件缺失，请重新执行一键部署。") from exc
    try:
        Ed25519PublicKey.from_public_bytes(public_key_bytes).verify(
            signature,
            ENTITLEMENT_CONTEXT + payload_bytes,
        )
    except (InvalidSignature, TypeError, ValueError) as exc:
        raise MembershipProtocolError("授权签名校验失败。") from exc
    try:
        claims = json.loads(payload_bytes.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, json.JSONDecodeError) as exc:
        raise MembershipProtocolError("授权载荷格式无效。") from exc
    if not isinstance(claims, dict) or int(claims.get("schemaVersion", 0) or 0) != 1:
        raise MembershipProtocolError("授权载荷版本无效。")

    device_code = str(claims.get("deviceCode", "")).strip()
    if not hmac.compare_digest(device_code, str(expected_device_code or "")):
        raise MembershipProtocolError("授权凭证与本机设备不匹配。")
    tier = str(claims.get("tier", "FREE")).strip().upper()
    if tier not in {"FREE", "VIP"}:
        raise MembershipProtocolError("授权等级无效。")
    nickname = str(claims.get("nickname", "") or "").strip()
    if len(nickname) > 40 or any(ord(char) < 32 for char in nickname):
        raise MembershipProtocolError("会员昵称格式无效。")
    if tier == "VIP" and not nickname:
        raise MembershipProtocolError("VIP 授权缺少会员昵称。")

    current = _as_utc(now)
    issued_at = _parse_iso_utc(claims.get("issuedAt"), "issuedAt")
    expires_at = _parse_iso_utc(claims.get("expiresAt"), "expiresAt")
    offline_until = _parse_iso_utc(claims.get("offlineUntil"), "offlineUntil")
    if issued_at > current + timedelta(seconds=CLOCK_SKEW_SECONDS):
        raise MembershipProtocolError("授权签发时间异常。")
    if expires_at <= current:
        raise MembershipProtocolError("设备授权已经到期。")
    if offline and offline_until <= current:
        raise MembershipProtocolError("离线授权窗口已经到期。")
    if offline_until > expires_at:
        raise MembershipProtocolError("离线授权期限超出会员有效期。")

    raw_features = claims.get("features", [])
    if not isinstance(raw_features, list) or len(raw_features) > 64:
        raise MembershipProtocolError("授权能力列表无效。")
    features = []
    for value in raw_features:
        feature = str(value or "").strip()
        if not feature or len(feature) > 80 or any(ord(char) < 33 or ord(char) > 126 for char in feature):
            raise MembershipProtocolError("授权能力标识无效。")
        features.append(feature)

    return {
        "schemaVersion": 1,
        "deviceCode": device_code,
        "tier": tier,
        "nickname": nickname,
        "licenseId": str(claims.get("licenseId", "") or "")[:128],
        "issuedAt": _iso_utc(issued_at),
        "expiresAt": _iso_utc(expires_at),
        "offlineUntil": _iso_utc(offline_until),
        "features": features,
    }


def _status_from_claims(
    claims: Mapping[str, Any],
    provider: str,
    message: str,
    cloud_status: str,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    tier = str(claims.get("tier", "FREE")).upper()
    return {
        "state": "vip" if tier == "VIP" else "free",
        "tier": tier,
        "nickname": str(claims.get("nickname", "") or ""),
        "deviceCode": str(claims.get("deviceCode", "") or ""),
        "licenseId": str(claims.get("licenseId", "") or ""),
        "expiresAt": str(claims.get("expiresAt", "") or ""),
        "offlineUntil": str(claims.get("offlineUntil", "") or ""),
        "features": list(claims.get("features", []) or []),
        "verified": True,
        "provider": provider,
        "cloudStatus": cloud_status,
        "message": message,
        "checkedAt": _iso_utc(_as_utc(now)),
    }


def _free_status(
    device_code: str = "",
    message: str = "当前设备未绑定 VIP，已进入 Free 模式。",
    cloud_status: str = "unmatched",
    provider: str = "local",
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    return {
        "state": "free",
        "tier": "FREE",
        "nickname": "",
        "deviceCode": str(device_code or ""),
        "licenseId": "",
        "expiresAt": "",
        "offlineUntil": "",
        "features": [],
        "verified": False,
        "provider": provider,
        "cloudStatus": cloud_status,
        "message": message,
        "checkedAt": _iso_utc(_as_utc(now)),
    }


def _cache_path(value: Optional[Path] = None) -> Path:
    if value is not None:
        return Path(value).expanduser().resolve()
    configured = os.environ.get("HUANGSIR_LICENSE_CACHE", "").strip()
    return Path(configured).expanduser().resolve() if configured else DEFAULT_CACHE_PATH


def _read_cached_envelope(path: Path) -> Mapping[str, Any]:
    try:
        if path.stat().st_size > MAX_REMOTE_RESPONSE_BYTES:
            raise MembershipProtocolError("本地授权缓存超出限制。")
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise MembershipProtocolError("本地授权缓存无法读取。") from exc
    envelope = data.get("entitlement") if isinstance(data, dict) else None
    if not isinstance(envelope, dict):
        raise MembershipProtocolError("本地授权缓存格式无效。")
    return envelope


def _write_cached_envelope(path: Path, envelope: Mapping[str, Any], now: Optional[datetime] = None) -> None:
    data = {
        "schemaVersion": 1,
        "cachedAt": _iso_utc(_as_utc(now)),
        "entitlement": {
            "payload": str(envelope.get("payload", "")),
            "signature": str(envelope.get("signature", "")),
            "keyId": str(envelope.get("keyId", "") or ""),
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    try:
        temporary.write_text(
            json.dumps(data, ensure_ascii=True, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        os.replace(str(temporary), str(path))
    except OSError as exc:
        try:
            temporary.unlink()
        except OSError:
            pass
        raise MembershipError("本地授权缓存无法保存。") from exc


def _try_offline_cache(
    cache_path: Path,
    server_public_key: bytes,
    device_code: str,
    now: Optional[datetime],
) -> Optional[Dict[str, Any]]:
    if not cache_path.exists():
        return None
    try:
        claims = verify_entitlement_envelope(
            _read_cached_envelope(cache_path),
            server_public_key,
            device_code,
            now=now,
            offline=True,
        )
    except (MembershipError, DeviceIdentityError):
        return None
    return _status_from_claims(
        claims,
        provider="signed-cache",
        cloud_status="offline",
        message="云端暂不可达，正在使用服务器签名的离线授权。",
        now=now,
    )


def _validate_challenge(data: Mapping[str, Any], now: Optional[datetime]) -> Dict[str, str]:
    challenge_id = _clean_ascii(data.get("challengeId"), "challengeId", 160)
    nonce = _clean_ascii(data.get("nonce"), "nonce", 512)
    expires_text = str(data.get("expiresAt", "") or "")
    expires_at = _parse_iso_utc(expires_text, "challenge.expiresAt")
    current = _as_utc(now)
    if expires_at <= current - timedelta(seconds=CLOCK_SKEW_SECONDS):
        raise MembershipProtocolError("云端挑战已经过期。")
    if expires_at > current + timedelta(seconds=MAX_CHALLENGE_LIFETIME_SECONDS + CLOCK_SKEW_SECONDS):
        raise MembershipProtocolError("云端挑战有效期异常。")
    return {"challengeId": challenge_id, "nonce": nonce, "expiresAt": expires_text}


def resolve_membership(
    force_refresh: bool = False,
    identity_store: Optional[DeviceIdentityStore] = None,
    identity_path: Optional[Path] = None,
    cache_path: Optional[Path] = None,
    api_url: Optional[str] = None,
    server_public_key: Optional[Any] = None,
    post_json: Optional[Callable[[str, Mapping[str, Any]], Dict[str, Any]]] = None,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Resolve Free/VIP automatically; all failures fail closed to Free."""

    current = _as_utc(now)
    try:
        store = identity_store or DeviceIdentityStore(path=identity_path or DEFAULT_IDENTITY_PATH)
        identity = store.load_or_create()
    except (DeviceIdentityError, DeviceProtectionError, DeviceCryptoUnavailable) as exc:
        return _free_status(
            message=str(exc),
            cloud_status="identity-unavailable",
            provider="local",
            now=current,
        )

    regenerated_message = "设备身份已在本机重新生成，需重新绑定后才能使用 VIP。" if identity.regenerated else ""
    try:
        public_key = _server_public_key_bytes(server_public_key)
    except MembershipError as exc:
        return _free_status(
            identity.device_code,
            regenerated_message or str(exc),
            cloud_status="unconfigured",
            provider="local",
            now=current,
        )

    target_cache = _cache_path(cache_path)
    try:
        base_url = _validate_api_base(api_url)
    except MembershipConfigurationError as exc:
        cached = _try_offline_cache(target_cache, public_key, identity.device_code, current)
        if cached:
            return cached
        return _free_status(
            identity.device_code,
            regenerated_message or str(exc),
            cloud_status="unconfigured",
            provider="local",
            now=current,
        )

    sender = post_json or _post_json
    try:
        challenge_data = sender(
            base_url + "/challenge",
            {
                "schemaVersion": 1,
                "appId": APP_ID,
                "appVersion": APP_VERSION,
                "deviceCode": identity.device_code,
                "publicKey": identity.public_key_b64,
                "algorithm": "Ed25519",
                "forceRefresh": bool(force_refresh),
            },
        )
        challenge = _validate_challenge(challenge_data, current)
        verify_data = sender(
            base_url + "/verify",
            {
                "schemaVersion": 1,
                "appId": APP_ID,
                "appVersion": APP_VERSION,
                "challengeId": challenge["challengeId"],
                "deviceCode": identity.device_code,
                "signature": identity.sign_challenge(challenge["challengeId"], challenge["nonce"]),
            },
        )
        envelope = verify_data.get("entitlement")
        if not isinstance(envelope, dict):
            raise MembershipProtocolError("云端未返回签名授权凭证。")
        claims = verify_entitlement_envelope(
            envelope,
            public_key,
            identity.device_code,
            now=current,
            offline=False,
        )
        _write_cached_envelope(target_cache, envelope, now=current)
    except MembershipNetworkError as exc:
        cached = _try_offline_cache(target_cache, public_key, identity.device_code, current)
        if cached:
            return cached
        return _free_status(
            identity.device_code,
            str(exc) + " 当前按 Free 权限运行。",
            cloud_status="offline",
            provider="cloud",
            now=current,
        )
    except (MembershipError, DeviceIdentityError, DeviceCryptoUnavailable) as exc:
        return _free_status(
            identity.device_code,
            str(exc) + " 当前按 Free 权限运行。",
            cloud_status="invalid",
            provider="cloud",
            now=current,
        )

    tier = str(claims.get("tier", "FREE")).upper()
    if tier == "VIP":
        message = "设备授权校验成功。"
    else:
        message = "当前设备未绑定 VIP，已进入 Free 模式。"
    return _status_from_claims(
        claims,
        provider="cloud",
        cloud_status="verified",
        message=message,
        now=current,
    )
__all__ = [
    "APP_ID",
    "DEFAULT_CACHE_PATH",
    "ENTITLEMENT_CONTEXT",
    "MembershipConfigurationError",
    "MembershipError",
    "MembershipNetworkError",
    "MembershipProtocolError",
    "resolve_membership",
    "verify_entitlement_envelope",
]
