"""敏感常量的封存：让二进制里 ``strings`` 不出关键信息。

它解决什么
----------
明文写死的东西，逆向时一条命令就能捞出来：:

    strings kunai.exe | grep -i "https://"     # 服务端地址
    strings kunai.exe | grep -i "sk-"          # 敲错写进去的 Key

封存把这些常量变成随机字节块。**必须说清边界**：这是混淆级保护，不是密码学
保密——密钥在同一个二进制里，有决心的人一定能还原。它挡住的是随手翻看和
批量扫描，挡不住针对性逆向。真正不能泄露的东西请放服务端（T3）。

非对称的部分（授权公钥）走 :mod:`licensing`，那不是秘密，公开也无所谓。
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
from pathlib import Path
from typing import Any

BLOCK = 32
TAG = 16


# ---------------------------------------------------------------------------
# 流式混淆（sha256 计数器模式）
# ---------------------------------------------------------------------------
def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        out += hashlib.sha256(key + nonce + counter.to_bytes(8, "big")).digest()
        counter += 1
    return bytes(out[:length])


def seal(data: bytes, key: bytes) -> bytes:
    """返回 ``nonce(16) + ciphertext + mac(16)``。"""
    nonce = secrets.token_bytes(16)
    stream = _keystream(key, nonce, len(data))
    cipher = bytes(a ^ b for a, b in zip(data, stream))
    mac = hmac.new(key, nonce + cipher, hashlib.sha256).digest()[:TAG]
    return nonce + cipher + mac


def unseal(blob: bytes, key: bytes) -> bytes:
    if len(blob) < 32:
        raise ValueError("封存数据长度非法")
    nonce, cipher, mac = blob[:16], blob[16:-TAG], blob[-TAG:]
    expected = hmac.new(key, nonce + cipher, hashlib.sha256).digest()[:TAG]
    if not hmac.compare_digest(expected, mac):
        raise ValueError("封存数据校验失败，可能被修改")
    stream = _keystream(key, nonce, len(cipher))
    return bytes(a ^ b for a, b in zip(cipher, stream))


def seal_json(obj: Any, key: bytes) -> bytes:
    return seal(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode(), key)


def unseal_json(blob: bytes, key: bytes) -> Any:
    return json.loads(unseal(blob, key).decode())


# ---------------------------------------------------------------------------
# 本地保险箱
# ---------------------------------------------------------------------------
class Vault:
    """加密的本地配置。密钥不进文件，由调用方从 :mod:`medserver.security` 取。"""

    def __init__(self, path: Path, key: bytes) -> None:
        self.path = Path(path)
        self.key = key
        self._cache: dict[str, Any] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            self._cache = unseal_json(self.path.read_bytes(), self.key)
        except (ValueError, json.JSONDecodeError):
            self._cache = {}   # 密钥变了或文件被换，按空处理，不崩

    def _flush(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_bytes(seal_json(self._cache, self.key))
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    def get(self, name: str, default: Any = None) -> Any:
        return self._cache.get(name, default)

    def put(self, name: str, value: Any) -> None:
        self._cache[name] = value
        self._flush()

    def drop(self, name: str) -> None:
        if self._cache.pop(name, None) is not None:
            self._flush()


def env_or_vault(name: str, vault: Vault | None = None, default: str = "") -> str:
    """优先环境变量，其次保险箱。避免把服务端地址写死在代码里。"""
    value = os.getenv(name, "")
    if value:
        return value
    if vault is not None:
        got = vault.get(name)
        if isinstance(got, str) and got:
            return got
    return default
