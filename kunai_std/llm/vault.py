"""Storage and outbound policy shared by Kunai's model clients."""
from __future__ import annotations

import base64
import ctypes as ct
import hashlib
import json
import os
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit


class KeyProtectionError(ValueError):
    def __init__(self):
        super().__init__("无法保护或读取模型密钥，请检查运行账户和密钥存储配置")


def atomic_write(path: Path, data: bytes, *, create_only: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".kunai-private-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if create_only:
            os.link(name, path)
        else:
            os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


class _Blob(ct.Structure):
    _fields_ = [("size", ct.c_uint32), ("data", ct.c_void_p)]


def _windows(raw: bytes, context: bytes, *, decrypt: bool) -> bytes:
    # CurrentUser only. Never allow UI prompts from a web worker.
    crypt = ct.WinDLL("crypt32", use_last_error=True)
    free = ct.WinDLL("kernel32", use_last_error=True).LocalFree
    free.argtypes, free.restype = [ct.c_void_p], ct.c_void_p
    fn = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    ptr = ct.POINTER(_Blob)
    fn.argtypes = [ptr, ct.c_void_p, ptr, ct.c_void_p, ct.c_void_p, ct.c_uint32, ptr]
    fn.restype = ct.c_int
    buf = ct.create_string_buffer(raw)
    entropy = ct.create_string_buffer(context)
    src = _Blob(len(raw), ct.addressof(buf))
    salt = _Blob(len(context), ct.addressof(entropy))
    dst = _Blob()
    try:
        if not fn(ct.byref(src), None, ct.byref(salt), None, None, 1, ct.byref(dst)):
            raise KeyProtectionError()
        return ct.string_at(dst.data, dst.size)
    finally:
        ct.memset(buf, 0, len(raw))
        if dst.data:
            ct.memset(dst.data, 0, dst.size)
            free(dst.data)


def _server_cipher(*, create: bool):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    # Keep the wrapping key outside the workspace/database and all exports.
    configured = os.getenv("KUNAI_LLM_MASTER_FILE")
    path = Path(configured) if configured else Path.home() / ".kunai" / "llm-master.key"
    if create and not configured and not path.exists():
        try:
            atomic_write(path, os.urandom(32), create_only=True)
        except FileExistsError:
            pass
    if not path.is_absolute() or path.is_symlink() or path.stat().st_mode & 0o077:
        raise KeyProtectionError()
    master = path.read_bytes()
    if len(master) != 32:
        raise KeyProtectionError()
    return AESGCM(master)


def _context(parts: tuple) -> bytes:
    return hashlib.sha256(json.dumps(["Kunai.llm.v1", *parts]).encode()).digest()


def seal(value: str, *parts: str | int) -> str:
    try:
        raw, aad = value.encode(), _context(parts)
        if os.name == "nt":
            blob = _windows(raw, aad, decrypt=False)
            prefix = "dpapi1:"
        else:
            nonce = os.urandom(12)
            blob = nonce + _server_cipher(create=True).encrypt(nonce, raw, aad)
            prefix = "aes1:"
        return prefix + base64.b64encode(blob).decode("ascii")
    except Exception:
        raise KeyProtectionError() from None


def unseal(value: str, *parts: str | int) -> str:
    try:
        prefix, payload = value.split(":", 1)
        blob = base64.b64decode(payload, validate=True)
        aad = _context(parts)
        if prefix == "dpapi1" and os.name == "nt":
            return _windows(blob, aad, decrypt=True).decode()
        if prefix == "aes1" and os.name != "nt":
            return _server_cipher(create=False).decrypt(blob[:12], blob[12:], aad).decode()
    except Exception:
        pass
    raise KeyProtectionError()


def endpoint(url: str, *, keyed: bool = True) -> str:
    """Reject credentials inside URLs, ambiguous hosts and insecure remote transports."""
    raw = url.strip().rstrip("/")
    try:
        u = urlsplit(raw)
        if (u.hostname and u.username is None and u.port != 0 and not u.query and not u.fragment
                and "\\" not in raw and not any(ord(c) <= 32 or ord(c) == 127 for c in raw)
                and (u.scheme == "https" or (u.scheme == "http" and
                     (not keyed or u.hostname in {"localhost", "127.0.0.1", "::1"})))):
            return raw
    except ValueError:
        pass
    raise ValueError("请使用不含账号、参数或片段的 HTTPS 模型地址；本机回环地址可使用 HTTP")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def open_model(req: urllib.request.Request, *, timeout: int):
    key = req.get_header("Authorization") or req.get_header("X-api-key")
    endpoint(req.full_url, keyed=key not in (None, "", "Bearer EMPTY", "EMPTY"))
    return urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout)
