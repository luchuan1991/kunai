"""微信支付 v3 所需的密码学原语：只依赖标准库。

* RSA PKCS#1 v1.5 + SHA-256 签名 / 验签（解析 PEM 里的 PKCS#1 或 PKCS#8 私钥、
  X.509 SubjectPublicKeyInfo 或 PKCS#1 公钥）；
* AES-256-GCM 解密（回调 resource 的 AEAD_AES_256_GCM 密文，含 16 字节标签）。

为什么自己写：临床与云主机上不一定装了 ``cryptography``，而微信支付只用到
这两块固定算法，标准库 + 纯 Python 足够，少一个部署依赖就少一次失败。
"""
from __future__ import annotations

import base64
import hashlib
import hmac


# ---------------------------------------------------------------------------
# PEM / DER
# ---------------------------------------------------------------------------
def _pem_body(pem: str | bytes) -> bytes:
    if isinstance(pem, bytes):
        pem = pem.decode("ascii", "ignore")
    lines = [line.strip() for line in pem.splitlines()
             if line.strip() and not line.startswith("-----")]
    return base64.b64decode("".join(lines))


def _der_read(data: bytes, pos: int) -> tuple[int, bytes, int]:
    if pos + 2 > len(data):
        raise ValueError("DER 数据不完整")
    tag = data[pos]
    length = data[pos + 1]
    pos += 2
    if length & 0x80:
        n = length & 0x7F
        if n == 0 or n > 4 or pos + n > len(data):
            raise ValueError("DER 长度字段异常")
        length = int.from_bytes(data[pos:pos + n], "big")
        pos += n
    if pos + length > len(data):
        raise ValueError("DER 数据越界")
    return tag, data[pos:pos + length], pos + length


def _rsa_private_numbers(seq: bytes) -> tuple[int, int]:
    """RSAPrivateKey ::= SEQUENCE { version, n, e, d, ... } → (n, d)"""
    tag, _, pos = _der_read(seq, 0)
    if tag != 0x02:
        raise ValueError("RSAPrivateKey 结构异常")
    tag, n, pos = _der_read(seq, pos)
    if tag != 0x02:
        raise ValueError("RSA 模数缺失")
    tag, _, pos = _der_read(seq, pos)
    if tag != 0x02:
        raise ValueError("RSA 公钥指数缺失")
    tag, d, pos = _der_read(seq, pos)
    if tag != 0x02:
        raise ValueError("RSA 私钥指数缺失")
    return int.from_bytes(n, "big"), int.from_bytes(d, "big")


def _rsa_public_numbers(seq: bytes) -> tuple[int, int]:
    """RSAPublicKey ::= SEQUENCE { n, e } → (n, e)"""
    tag, n, pos = _der_read(seq, 0)
    if tag != 0x02:
        raise ValueError("RSAPublicKey 结构异常")
    tag, e, _ = _der_read(seq, pos)
    if tag != 0x02:
        raise ValueError("RSA 公钥指数缺失")
    return int.from_bytes(n, "big"), int.from_bytes(e, "big")


def rsa_private_numbers(pem: str | bytes) -> tuple[int, int]:
    seq = _der_read(_pem_body(pem), 0)[1]
    tag, _, pos = _der_read(seq, 0)          # version
    tag2, second, pos2 = _der_read(seq, pos)
    if tag2 == 0x30:                          # PKCS#8：AlgorithmIdentifier + OCTET STRING
        tag3, octets, _ = _der_read(seq, pos2)
        if tag3 != 0x04:
            raise ValueError("PKCS#8 结构异常")
        inner = _der_read(octets, 0)[1]
        return _rsa_private_numbers(inner)
    return _rsa_private_numbers(seq)


def _der_read_full(data: bytes, pos: int) -> tuple[int, bytes, bytes, int]:
    """返回 (tag, 完整 TLV 字节, 内容字节, 下一位置)。"""
    tag, content, nxt = _der_read(data, pos)
    return tag, data[pos:nxt], content, nxt


def rsa_public_numbers(pem: str | bytes) -> tuple[int, int]:
    seq = _der_read(_pem_body(pem), 0)[1]
    tag, first, pos = _der_read(seq, 0)
    if tag == 0x30:                           # SubjectPublicKeyInfo：alg + BIT STRING
        tag2, bits, _ = _der_read(seq, pos)
        if tag2 != 0x03 or not bits:
            raise ValueError("公钥 BIT STRING 结构异常")
        inner = _der_read(bits[1:], 0)[1]
        return _rsa_public_numbers(inner)
    return _rsa_public_numbers(seq)


def rsa_public_numbers_from_certificate(cert_pem: str | bytes) -> tuple[int, int]:
    """从 X.509 证书（平台证书）提取 RSA 公钥。

    Certificate ::= SEQUENCE { tbsCertificate, signatureAlgorithm, signatureValue }
    tbsCertificate ::= SEQUENCE { [0] version?, serialNumber, signature, issuer,
                                   validity, subject, subjectPublicKeyInfo, ... }
    """
    der = _pem_body(cert_pem)
    tag, _, cert, _ = _der_read_full(der, 0)
    if tag != 0x30:
        raise ValueError("证书结构异常")
    tag, _, tbs, _ = _der_read_full(cert, 0)
    if tag != 0x30:
        raise ValueError("tbsCertificate 结构异常")
    pos = 0
    tag, _, _, pos = _der_read_full(tbs, pos)
    if tag == 0xA0:                            # 显式版本号 v2/v3
        tag, _, _, pos = _der_read_full(tbs, pos)   # 跳过版本后读 serialNumber
    # serialNumber 已读过；继续跳过 signature、issuer、validity、subject
    for _ in range(4):
        tag, _, _, pos = _der_read_full(tbs, pos)
    tag, spki, _, _ = _der_read_full(tbs, pos)
    if tag != 0x30:
        raise ValueError("subjectPublicKeyInfo 结构异常")
    pem = ("-----BEGIN PUBLIC KEY-----\n" + base64.b64encode(spki).decode("ascii")
           + "\n-----END PUBLIC KEY-----\n")
    return rsa_public_numbers(pem)


# ---------------------------------------------------------------------------
# RSA PKCS#1 v1.5 + SHA-256
# ---------------------------------------------------------------------------
_SHA256_DIGEST_INFO = bytes.fromhex("3031300d060960864801650304020105000420")


def _emsa_pkcs1_v15(message: bytes, k: int) -> bytes:
    t = _SHA256_DIGEST_INFO + hashlib.sha256(message).digest()
    if k < len(t) + 11:
        raise ValueError("RSA 密钥长度不足")
    return b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t


def rsa_sign_sha256(private_key_pem: str | bytes, message: bytes) -> str:
    n, d = rsa_private_numbers(private_key_pem)
    k = (n.bit_length() + 7) // 8
    m = int.from_bytes(_emsa_pkcs1_v15(message, k), "big")
    signature = pow(m, d, n).to_bytes(k, "big")
    return base64.b64encode(signature).decode("ascii")


def rsa_verify_sha256(public_key_pem: str | bytes, message: bytes,
                      signature_b64: str) -> bool:
    try:
        n, e = rsa_public_numbers(public_key_pem)
        k = (n.bit_length() + 7) // 8
        signature = base64.b64decode(signature_b64, validate=True)
        if len(signature) != k:
            return False
        recovered = pow(int.from_bytes(signature, "big"), e, n).to_bytes(k, "big")
        return hmac.compare_digest(recovered, _emsa_pkcs1_v15(message, k))
    except (ValueError, IndexError, TypeError):
        return False


def rsa_verify_sha256_certificate(cert_pem: str | bytes, message: bytes,
                                  signature_b64: str) -> bool:
    """用 X.509 平台证书里的 RSA 公钥验签（算法同 rsa_verify_sha256）。"""
    try:
        n, e = rsa_public_numbers_from_certificate(cert_pem)
        k = (n.bit_length() + 7) // 8
        signature = base64.b64decode(signature_b64, validate=True)
        if len(signature) != k:
            return False
        recovered = pow(int.from_bytes(signature, "big"), e, n).to_bytes(k, "big")
        return hmac.compare_digest(recovered, _emsa_pkcs1_v15(message, k))
    except (ValueError, IndexError, TypeError):
        return False


# ---------------------------------------------------------------------------
# AES-256-GCM（只需 AES 加密方向）
# ---------------------------------------------------------------------------
def _gf_mul(a: int, b: int) -> int:
    out = 0
    for _ in range(8):
        if b & 1:
            out ^= a
        high = a & 0x80
        a = (a << 1) & 0xFF
        if high:
            a ^= 0x1B
        b >>= 1
    return out


def _build_sbox() -> list[int]:
    sbox = [0] * 256
    for x in range(256):
        inv = 0 if x == 0 else 1
        if x:
            base, exp = x, 254
            inv = 1
            while exp:
                if exp & 1:
                    inv = _gf_mul(inv, base)
                base = _gf_mul(base, base)
                exp >>= 1
        rot = lambda v, n: ((v << n) | (v >> (8 - n))) & 0xFF
        sbox[x] = inv ^ rot(inv, 1) ^ rot(inv, 2) ^ rot(inv, 3) ^ rot(inv, 4) ^ 0x63
    return sbox


_SBOX = _build_sbox()


def _aes_expand(key: bytes):
    if len(key) not in (16, 24, 32):
        raise ValueError("AES 密钥长度只能是 16 / 24 / 32 字节")
    nk = len(key) // 4
    nr = nk + 6
    words = [list(key[4 * i:4 * i + 4]) for i in range(nk)]
    rcon = 1
    for i in range(nk, 4 * (nr + 1)):
        temp = list(words[i - 1])
        if i % nk == 0:
            temp = temp[1:] + temp[:1]
            temp = [_SBOX[b] for b in temp]
            temp[0] ^= rcon
            rcon = _gf_mul(rcon, 2)
        elif nk > 6 and i % nk == 4:
            temp = [_SBOX[b] for b in temp]
        words.append([words[i - nk][j] ^ temp[j] for j in range(4)])
    return words, nr


def _aes_encrypt_block(words, nr: int, block: bytes) -> bytes:
    s = list(block)

    def add_round_key(round_no: int) -> None:
        for c in range(4):
            w = words[round_no * 4 + c]
            for r in range(4):
                s[4 * c + r] ^= w[r]

    add_round_key(0)
    for round_no in range(1, nr + 1):
        for i in range(16):
            s[i] = _SBOX[s[i]]
        # ShiftRows：第 r 行左移 r 格
        for r in range(1, 4):
            row = [s[4 * c + r] for c in range(4)]
            row = row[r:] + row[:r]
            for c in range(4):
                s[4 * c + r] = row[c]
        if round_no != nr:
            for c in range(4):
                a0, a1, a2, a3 = s[4 * c:4 * c + 4]
                x = lambda v: ((v << 1) ^ 0x1B) & 0xFF if v & 0x80 else (v << 1) & 0xFF
                s[4 * c] = x(a0) ^ x(a1) ^ a1 ^ a2 ^ a3
                s[4 * c + 1] = a0 ^ x(a1) ^ x(a2) ^ a2 ^ a3
                s[4 * c + 2] = a0 ^ a1 ^ x(a2) ^ x(a3) ^ a3
                s[4 * c + 3] = x(a0) ^ a0 ^ a1 ^ a2 ^ x(a3)
        add_round_key(round_no)
    return bytes(s)


def _inc32(counter: bytes) -> bytes:
    value = (int.from_bytes(counter[12:], "big") + 1) & 0xFFFFFFFF
    return counter[:12] + value.to_bytes(4, "big")


def _ghash_mul(x: int, y: int) -> int:
    z, v = 0, y
    for i in range(128):
        if (x >> (127 - i)) & 1:
            z ^= v
        v = (v >> 1) ^ (0xE1 << 120) if v & 1 else v >> 1
    return z


def _ghash(h: int, data: bytes) -> int:
    y = 0
    for i in range(0, len(data), 16):
        block = data[i:i + 16].ljust(16, b"\x00")
        y = _ghash_mul(y ^ int.from_bytes(block, "big"), h)
    return y


def aes_gcm_decrypt(key: bytes, nonce: bytes, ciphertext: bytes,
                    aad: bytes = b"") -> bytes:
    """AEAD_AES_256_GCM 解密。``ciphertext`` 末尾 16 字节为认证标签。"""
    if len(nonce) != 12:
        raise ValueError("GCM nonce 必须为 12 字节")
    if len(ciphertext) < 16:
        raise ValueError("密文长度不足")
    body, tag = ciphertext[:-16], ciphertext[-16:]
    words, nr = _aes_expand(key)
    h = int.from_bytes(_aes_encrypt_block(words, nr, bytes(16)), "big")
    j0 = nonce + b"\x00\x00\x00\x01"
    stream = bytearray()
    counter = j0
    for _ in range(0, len(body), 16):
        counter = _inc32(counter)
        stream += _aes_encrypt_block(words, nr, counter)
    plain = bytes(a ^ b for a, b in zip(body, stream))
    aad_pad = aad + b"\x00" * (-len(aad) % 16)
    body_pad = body + b"\x00" * (-len(body) % 16)
    lengths = (len(aad) * 8).to_bytes(8, "big") + (len(body) * 8).to_bytes(8, "big")
    digest = _ghash(h, aad_pad + body_pad + lengths)
    mask = _aes_encrypt_block(words, nr, j0)
    expected = bytes(a ^ b for a, b in zip(mask, digest.to_bytes(16, "big")))
    if not hmac.compare_digest(expected, tag):
        raise ValueError("GCM 认证失败")
    return plain
