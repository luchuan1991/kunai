"""极简二维码生成（字节模式、纠错等级 M、版本 1–10）→ PNG data URL。

用途只有一个：把微信支付 Native 下单返回的 ``code_url`` 画成可扫描的二维码。
不引入 qrcode 等第三方包——算法本身是固定的公开规范，纯标准库 + Pillow 足够。
"""
from __future__ import annotations

import base64
import io

from PIL import Image

# version -> (每块纠错码字数, [(块数, 每块数据码字数), ...])
_BLOCKS: dict[int, tuple[int, list[tuple[int, int]]]] = {
    1: (10, [(1, 16)]),
    2: (16, [(1, 28)]),
    3: (26, [(1, 44)]),
    4: (18, [(2, 32)]),
    5: (24, [(2, 43)]),
    6: (16, [(4, 27)]),
    7: (18, [(4, 31)]),
    8: (22, [(2, 38), (2, 39)]),
    9: (22, [(3, 36), (2, 37)]),
    10: (26, [(4, 43), (1, 44)]),
}
_ALIGN: dict[int, list[int]] = {
    1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34],
    7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50],
}
_REMAINDER = {1: 0, 2: 7, 3: 7, 4: 7, 5: 7, 6: 7, 7: 0, 8: 0, 9: 0, 10: 0}

_EXP = [0] * 512
_LOG = [0] * 256
_v = 1
for _i in range(255):
    _EXP[_i] = _v
    _LOG[_v] = _i
    _v <<= 1
    if _v & 0x100:
        _v ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _rs_generator(n: int) -> list[int]:
    g = [1]
    for i in range(n):
        nxt = [0] * (len(g) + 1)
        for j, coef in enumerate(g):
            nxt[j] ^= coef
            nxt[j + 1] ^= _gf_mul(coef, _EXP[i])
        g = nxt
    return g


def _rs_encode(data: list[int], n: int) -> list[int]:
    gen = _rs_generator(n)
    res = [0] * n
    for byte in data:
        factor = byte ^ res[0]
        res = res[1:] + [0]
        for j in range(n):
            res[j] ^= _gf_mul(gen[j + 1], factor)
    return res


def _pick_version(nbytes: int) -> int:
    for version in range(1, 11):
        total = sum(count * data for count, data in _BLOCKS[version][1])
        count_bits = 8 if version < 10 else 16
        if 4 + count_bits + nbytes * 8 <= total * 8:
            return version
    raise ValueError("二维码内容过长")


def _data_codewords(payload: bytes, version: int) -> list[int]:
    ec, spec = _BLOCKS[version]
    total = sum(count * data for count, data in spec)
    capacity = total * 8
    bits: list[int] = []

    def put(value: int, n: int) -> None:
        for i in range(n - 1, -1, -1):
            bits.append((value >> i) & 1)

    put(0b0100, 4)
    put(len(payload), 8 if version < 10 else 16)
    for b in payload:
        put(b, 8)
    bits.extend([0] * min(4, capacity - len(bits)))
    while len(bits) % 8:
        bits.append(0)
    words = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pads = (0xEC, 0x11)
    i = 0
    while len(words) < total:
        words.append(pads[i % 2])
        i += 1
    return words


def _interleave(words: list[int], version: int) -> list[int]:
    ec_len, spec = _BLOCKS[version]
    blocks, pos = [], 0
    for count, data_len in spec:
        for _ in range(count):
            chunk = words[pos:pos + data_len]
            pos += data_len
            blocks.append((chunk, _rs_encode(chunk, ec_len)))
    out: list[int] = []
    longest = max(len(chunk) for chunk, _ in blocks)
    for i in range(longest):
        for chunk, _ in blocks:
            if i < len(chunk):
                out.append(chunk[i])
    for i in range(ec_len):
        for _, ec_words in blocks:
            out.append(ec_words[i])
    return out


def _format_bits(mask: int, ec_bits: int = 0b00) -> int:
    """ec_bits：L=01, M=00, Q=11, H=10。"""
    data = (ec_bits << 3) | mask
    rem = data << 10
    for i in range(14, 9, -1):
        if rem & (1 << i):
            rem ^= 0x537 << (i - 10)
    return ((data << 10) | rem) ^ 0x5412


def _version_bits(version: int) -> int:
    rem = version << 12
    for i in range(17, 11, -1):
        if rem & (1 << i):
            rem ^= 0x1F25 << (i - 12)
    return (version << 12) | rem


def _matrix(payload: bytes) -> list[list[int]]:
    version = _pick_version(len(payload))
    size = 17 + 4 * version
    mat: list[list[int | None]] = [[None] * size for _ in range(size)]
    func = [[False] * size for _ in range(size)]

    def setf(r: int, c: int, v: int) -> None:
        if 0 <= r < size and 0 <= c < size:
            mat[r][c] = v
            func[r][c] = True

    for cr, cc in ((3, 3), (3, size - 4), (size - 4, 3)):
        for dr in range(-4, 5):
            for dc in range(-4, 5):
                dist = max(abs(dr), abs(dc))
                setf(cr + dr, cc + dc, 1 if dist <= 1 or dist == 3 else 0)
    for i in range(8, size - 8):
        bit = 1 if i % 2 == 0 else 0
        setf(6, i, bit)
        setf(i, 6, bit)
    centers = _ALIGN[version]
    for i, r0 in enumerate(centers):
        for j, c0 in enumerate(centers):
            if (i, j) in ((0, 0), (0, len(centers) - 1), (len(centers) - 1, 0)):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    setf(r0 + dr, c0 + dc, 0 if max(abs(dr), abs(dc)) == 1 else 1)
    setf(4 * version + 9, 8, 1)  # 固定黑模块
    for c in range(9):
        if c != 6:
            setf(8, c, 0)
    for r in range(9):
        if r != 6:
            setf(r, 8, 0)
    for i in range(8):
        setf(size - 1 - i, 8, 0)
    for i in range(8):
        setf(8, size - 1 - i, 0)
    if version >= 7:
        for i in range(18):
            a, b = size - 11 + i % 3, i // 3
            setf(b, a, 0)
            setf(a, b, 0)

    words = _interleave(_data_codewords(payload, version), version)
    bits: list[int] = []
    for byte in words:
        for i in range(7, -1, -1):
            bits.append((byte >> i) & 1)
    bits.extend([0] * _REMAINDER[version])

    idx, col, upward = 0, size - 1, True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for row in rows:
            for c in (col, col - 1):
                if not func[row][c]:
                    mat[row][c] = bits[idx] if idx < len(bits) else 0
                    idx += 1
        col -= 2
        upward = not upward

    # 掩码 0：(row + col) % 2 == 0 时翻转数据模块
    for r in range(size):
        for c in range(size):
            if not func[r][c] and (r + c) % 2 == 0:
                mat[r][c] ^= 1

    fmt = _format_bits(0)
    for i in range(15):
        bit = (fmt >> i) & 1
        if i <= 5:
            mat[i][8] = bit
        elif i == 6:
            mat[7][8] = bit
        elif i == 7:
            mat[8][8] = bit
        elif i == 8:
            mat[8][7] = bit
        else:
            mat[8][14 - i] = bit
        if i < 8:
            mat[8][size - 1 - i] = bit
        else:
            mat[size - 15 + i][8] = bit
    if version >= 7:
        vbits = _version_bits(version)
        for i in range(18):
            bit = (vbits >> i) & 1
            a, b = size - 11 + i % 3, i // 3
            mat[b][a] = bit
            mat[a][b] = bit
    return [[int(v or 0) for v in row] for row in mat]


def qr_matrix(text: str) -> list[list[int]]:
    return _matrix(text.encode("utf-8"))


def png_data_url(text: str, scale: int = 6, border: int = 4) -> str:
    """返回 data:image/png;base64,...（黑码白底，带 4 模块静区）。"""
    mat = _matrix(text.encode("utf-8"))
    size = len(mat)
    n = size + 2 * border
    img = Image.new("L", (n * scale, n * scale), 255)
    px = img.load()
    for r in range(size):
        for c in range(size):
            if mat[r][c]:
                y0, x0 = (r + border) * scale, (c + border) * scale
                for y in range(y0, y0 + scale):
                    for x in range(x0, x0 + scale):
                        px[x, y] = 0
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
