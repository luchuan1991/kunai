"""Device-bound cryptographic identity for the Windows desktop product.

The device identity is an Ed25519 key pair.  Only the public key and the
derived device code leave the computer.  The raw private key is wrapped by
Windows DPAPI before it is written to disk, so copying the product directory
to another Windows account or computer does not copy the usable identity.
"""

from __future__ import annotations

import base64
import ctypes
import hashlib
import json
import os
import platform
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_IDENTITY_PATH = PROJECT_ROOT / "runtime" / "membership" / "device_identity.bin"
IDENTITY_SCHEMA_VERSION = 1
APP_NAMESPACE = b"com.huangsir.radiomics.device-identity.v1"
CHALLENGE_CONTEXT = b"HUANGSIR-LICENSE-CHALLENGE-V1\n"
MAX_IDENTITY_FILE_BYTES = 16384

# Do not import ctypes.wintypes at module import time.  CPython ships that module on
# non-Windows platforms too, but loading it there can fail while defining Windows-only
# scalar codes.  Fixed-width aliases keep this module importable for Linux CI; the DPAPI
# constructor below still fails closed before touching any Windows DLL.
_WIN_DWORD = ctypes.c_uint32
_WIN_BOOL = ctypes.c_int32
_WIN_LPCWSTR = ctypes.c_wchar_p


class DeviceIdentityError(RuntimeError):
    """Base error for device identity failures."""


class DeviceCryptoUnavailable(DeviceIdentityError):
    """Raised when the supported Ed25519 implementation is unavailable."""


class DeviceProtectionError(DeviceIdentityError):
    """Raised when the local private key cannot be protected or recovered."""


def _b64url_encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _b64url_decode(value: str, max_bytes: int = 4096) -> bytes:
    text = str(value or "").strip()
    if not text or len(text) > max_bytes * 2:
        raise DeviceIdentityError("设备身份数据格式无效。")
    try:
        decoded = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (TypeError, ValueError) as exc:
        raise DeviceIdentityError("设备身份数据格式无效。") from exc
    if len(decoded) > max_bytes:
        raise DeviceIdentityError("设备身份数据超出限制。")
    return decoded


def _load_ed25519() -> Any:
    try:
        # cryptography 45.0.7 is the pinned final client build for Python 3.7.
        # Hide only its lifecycle notice in the customer console; all runtime,
        # signature and key-storage errors still propagate normally.
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                message=r"Python 3\.7 is no longer supported by the Python core team.*",
                category=UserWarning,
            )
            from cryptography.hazmat.primitives import serialization
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    except (ImportError, OSError) as exc:
        raise DeviceCryptoUnavailable(
            "设备授权组件缺失，请重新执行一键部署后再启动。"
        ) from exc
    return Ed25519PrivateKey, serialization


def crypto_available() -> bool:
    try:
        _load_ed25519()
    except DeviceCryptoUnavailable:
        return False
    return True


class SecretProtector:
    """Small interface that keeps identity storage testable."""

    def protect(self, plaintext: bytes) -> bytes:
        raise NotImplementedError

    def unprotect(self, ciphertext: bytes) -> bytes:
        raise NotImplementedError


class _DataBlob(ctypes.Structure):
    _fields_ = [
        ("cbData", _WIN_DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_ubyte)),
    ]


class WindowsDpapiProtector(SecretProtector):
    """Protect secrets for the current Windows user with DPAPI."""

    CRYPTPROTECT_UI_FORBIDDEN = 0x1

    def __init__(self, entropy: bytes = APP_NAMESPACE) -> None:
        if platform.system().lower() != "windows":
            raise DeviceProtectionError("设备授权当前仅支持 Windows DPAPI。")
        self._entropy = bytes(entropy)
        self._crypt32 = ctypes.windll.crypt32
        self._kernel32 = ctypes.windll.kernel32
        self._configure_api()

    def _configure_api(self) -> None:
        self._crypt32.CryptProtectData.argtypes = [
            ctypes.POINTER(_DataBlob),
            _WIN_LPCWSTR,
            ctypes.POINTER(_DataBlob),
            ctypes.c_void_p,
            ctypes.c_void_p,
            _WIN_DWORD,
            ctypes.POINTER(_DataBlob),
        ]
        self._crypt32.CryptProtectData.restype = _WIN_BOOL
        self._crypt32.CryptUnprotectData.argtypes = [
            ctypes.POINTER(_DataBlob),
            ctypes.c_void_p,
            ctypes.POINTER(_DataBlob),
            ctypes.c_void_p,
            ctypes.c_void_p,
            _WIN_DWORD,
            ctypes.POINTER(_DataBlob),
        ]
        self._crypt32.CryptUnprotectData.restype = _WIN_BOOL
        self._kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        self._kernel32.LocalFree.restype = ctypes.c_void_p

    @staticmethod
    def _blob(value: bytes) -> Any:
        data = bytes(value)
        buffer = (ctypes.c_ubyte * max(1, len(data)))()
        if data:
            ctypes.memmove(buffer, data, len(data))
        blob = _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
        return blob, buffer

    def _last_error(self, operation: str) -> DeviceProtectionError:
        error_code = ctypes.get_last_error() or self._kernel32.GetLastError()
        return DeviceProtectionError("{}失败（Windows 错误 {}）。".format(operation, error_code))

    def protect(self, plaintext: bytes) -> bytes:
        if not plaintext:
            raise DeviceProtectionError("不能保护空的设备密钥。")
        source, source_buffer = self._blob(plaintext)
        entropy, entropy_buffer = self._blob(self._entropy)
        output = _DataBlob()
        ok = self._crypt32.CryptProtectData(
            ctypes.byref(source),
            "HuangSir Radiomics Device Identity",
            ctypes.byref(entropy),
            None,
            None,
            self.CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(output),
        )
        del source_buffer, entropy_buffer
        if not ok:
            raise self._last_error("设备密钥保护")
        try:
            return ctypes.string_at(output.pbData, output.cbData)
        finally:
            if output.pbData:
                self._kernel32.LocalFree(output.pbData)

    def unprotect(self, ciphertext: bytes) -> bytes:
        if not ciphertext:
            raise DeviceProtectionError("设备密钥文件为空。")
        source, source_buffer = self._blob(ciphertext)
        entropy, entropy_buffer = self._blob(self._entropy)
        output = _DataBlob()
        ok = self._crypt32.CryptUnprotectData(
            ctypes.byref(source),
            None,
            ctypes.byref(entropy),
            None,
            None,
            self.CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(output),
        )
        del source_buffer, entropy_buffer
        if not ok:
            raise self._last_error("设备密钥恢复")
        try:
            return ctypes.string_at(output.pbData, output.cbData)
        finally:
            if output.pbData:
                self._kernel32.LocalFree(output.pbData)


def derive_device_code(public_key: bytes) -> str:
    """Create a readable, privacy-preserving code from a public key."""

    if len(public_key) != 32:
        raise DeviceIdentityError("设备公钥长度无效。")
    digest = hashlib.sha256(APP_NAMESPACE + b"\x00" + public_key).digest()[:13]
    compact = base64.b32encode(digest).decode("ascii").rstrip("=")[:20]
    return "HS-" + "-".join(compact[index : index + 5] for index in range(0, 20, 5))


def challenge_message(challenge_id: str, nonce: str, device_code: str) -> bytes:
    values = []
    for name, value, maximum in (
        ("challengeId", challenge_id, 160),
        ("nonce", nonce, 512),
        ("deviceCode", device_code, 64),
    ):
        text = str(value or "").strip()
        if not text or len(text) > maximum or any(ord(char) < 33 or ord(char) > 126 for char in text):
            raise DeviceIdentityError("{}格式无效。".format(name))
        values.append(text.encode("ascii"))
    return CHALLENGE_CONTEXT + b"\n".join(values)


@dataclass
class DeviceIdentity:
    """Usable device identity; raw private bytes are never exposed."""

    _private_key: Any
    public_key: bytes
    device_code: str
    regenerated: bool = False

    @classmethod
    def from_private_bytes(cls, private_bytes: bytes, regenerated: bool = False) -> "DeviceIdentity":
        Ed25519PrivateKey, serialization = _load_ed25519()
        if len(private_bytes) != 32:
            raise DeviceIdentityError("设备私钥长度无效。")
        try:
            private_key = Ed25519PrivateKey.from_private_bytes(private_bytes)
            public_key = private_key.public_key().public_bytes(
                encoding=serialization.Encoding.Raw,
                format=serialization.PublicFormat.Raw,
            )
        except (TypeError, ValueError) as exc:
            raise DeviceIdentityError("设备密钥无效。") from exc
        return cls(private_key, public_key, derive_device_code(public_key), regenerated)

    @classmethod
    def generate(cls, regenerated: bool = False) -> Any:
        Ed25519PrivateKey, serialization = _load_ed25519()
        private_key = Ed25519PrivateKey.generate()
        private_bytes = private_key.private_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PrivateFormat.Raw,
            encryption_algorithm=serialization.NoEncryption(),
        )
        public_key = private_key.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        return cls(private_key, public_key, derive_device_code(public_key), regenerated), private_bytes

    @property
    def public_key_b64(self) -> str:
        return _b64url_encode(self.public_key)

    def sign_challenge(self, challenge_id: str, nonce: str) -> str:
        signature = self._private_key.sign(
            challenge_message(challenge_id, nonce, self.device_code)
        )
        return _b64url_encode(signature)

    def public_payload(self) -> dict:
        return {
            "deviceCode": self.device_code,
            "publicKey": self.public_key_b64,
            "algorithm": "Ed25519",
        }


class DeviceIdentityStore:
    def __init__(
        self,
        path: Optional[Path] = None,
        protector: Optional[SecretProtector] = None,
    ) -> None:
        self.path = Path(path or DEFAULT_IDENTITY_PATH).expanduser().resolve()
        self.protector = protector or WindowsDpapiProtector()

    def _read_private_bytes(self) -> bytes:
        try:
            if self.path.stat().st_size > MAX_IDENTITY_FILE_BYTES:
                raise DeviceIdentityError("设备身份文件超出限制。")
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            raise DeviceIdentityError("设备身份文件无法读取。") from exc
        if not isinstance(payload, dict) or payload.get("schemaVersion") != IDENTITY_SCHEMA_VERSION:
            raise DeviceIdentityError("设备身份文件版本无效。")
        protected = _b64url_decode(str(payload.get("protectedPrivateKey", "")))
        try:
            return self.protector.unprotect(protected)
        except DeviceProtectionError:
            raise
        except Exception as exc:
            raise DeviceProtectionError("设备密钥无法在当前电脑恢复。") from exc

    def _write_private_bytes(self, private_bytes: bytes) -> None:
        protected = self.protector.protect(private_bytes)
        payload = {
            "schemaVersion": IDENTITY_SCHEMA_VERSION,
            "protection": "windows-dpapi-current-user",
            "protectedPrivateKey": _b64url_encode(protected),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(self.path.name + ".tmp")
        try:
            temporary.write_text(
                json.dumps(payload, ensure_ascii=True, separators=(",", ":")) + "\n",
                encoding="utf-8",
            )
            os.replace(str(temporary), str(self.path))
        except OSError as exc:
            try:
                temporary.unlink()
            except OSError:
                pass
            raise DeviceProtectionError("设备身份文件无法保存。") from exc

    def load_or_create(self) -> DeviceIdentity:
        if self.path.exists():
            try:
                return DeviceIdentity.from_private_bytes(self._read_private_bytes())
            except (DeviceIdentityError, DeviceProtectionError):
                # A copied DPAPI blob cannot be opened on the new device.  A new
                # identity deliberately makes that copy Free until it is bound.
                identity, private_bytes = DeviceIdentity.generate(regenerated=True)
                self._write_private_bytes(private_bytes)
                return identity
        identity, private_bytes = DeviceIdentity.generate()
        self._write_private_bytes(private_bytes)
        return identity


def load_device_identity(
    path: Optional[Path] = None,
    protector: Optional[SecretProtector] = None,
) -> DeviceIdentity:
    return DeviceIdentityStore(path=path, protector=protector).load_or_create()


__all__ = [
    "APP_NAMESPACE",
    "CHALLENGE_CONTEXT",
    "DEFAULT_IDENTITY_PATH",
    "DeviceCryptoUnavailable",
    "DeviceIdentity",
    "DeviceIdentityError",
    "DeviceIdentityStore",
    "DeviceProtectionError",
    "SecretProtector",
    "WindowsDpapiProtector",
    "challenge_message",
    "crypto_available",
    "derive_device_code",
    "load_device_identity",
]
