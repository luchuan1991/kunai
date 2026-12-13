"""按对象派生的对称加密（大模型 Key 与 GPU 凭据共用）。

为什么不用 cryptography：venv 里没有这个依赖（见 ``user_llm`` 的同款说明），
也不值得为一段几十字节的凭据引入新包。做法是标准库够用的组合：

    密钥文件（首次生成，0600） → HMAC-SHA256 派生每个对象独立的密钥流
    → 随机 nonce 异或 → 附 HMAC 校验标签

每个用途**各有一个密钥文件**（``llm.key`` / ``gpu.key``）：轮换模型 Key 的
密钥不该让已保存的 SSH 密码解不开。校验失败抛 ``ValueError``，调用方决定
是降级还是报错——凭据解不开时静默失败比报错更危险。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from pathlib import Path

NONCE = 16
TAG = 16


def load_key(path: Path) -> bytes:
    """读密钥文件；没有就生成一份。权限能设 0600 就设（Windows 上是 no-op）。"""
    path = Path(path)
    if path.exists():
        return path.read_bytes()
    path.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_bytes(32)
    path.write_bytes(key)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return key


def _stream(secret: bytes, uid: int, nonce: bytes, n: int) -> bytes:
    out, i = b"", 0
    while len(out) < n:
        out += hmac.new(secret, b"%d|" % uid + nonce + i.to_bytes(4, "big"),
                        hashlib.sha256).digest()
        i += 1
    return out[:n]


def encrypt(secret: bytes, uid: int, text: str) -> str:
    raw = text.encode("utf-8")
    nonce = secrets.token_bytes(NONCE)
    ct = bytes(a ^ b for a, b in zip(raw, _stream(secret, uid, nonce, len(raw))))
    tag = hmac.new(secret, nonce + ct, hashlib.sha256).digest()[:TAG]
    return base64.urlsafe_b64encode(nonce + tag + ct).decode()


def decrypt(secret: bytes, uid: int, blob: str) -> str:
    data = base64.urlsafe_b64decode(blob.encode())
    if len(data) < NONCE + TAG:
        raise ValueError("密文长度不对")
    nonce, tag, ct = data[:NONCE], data[NONCE:NONCE + TAG], data[NONCE + TAG:]
    want = hmac.new(secret, nonce + ct, hashlib.sha256).digest()[:TAG]
    if not hmac.compare_digest(tag, want):
        raise ValueError("密钥校验失败")
    return bytes(a ^ b for a, b in zip(ct, _stream(secret, uid, nonce, len(ct)))).decode("utf-8")


__all__ = ["load_key", "encrypt", "decrypt"]
