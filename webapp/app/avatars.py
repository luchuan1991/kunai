"""用户头像：12 个预设头像 + 用户自己上传。

* 新用户第一次被读取时随机分到一个预设头像，之后固定不变（不会每次刷新都换）。
* 用户可以换成另一个预设，或上传自己的图片。上传的图片在服务端校验格式、
  居中裁成正方形、缩到 256×256 存成 PNG，原图不落盘（顺带去掉 EXIF 里的位置等信息）。
* 头像存在单独的 ``user_avatars`` 表，不加到 ``users`` 上：``accounts._migrate_users``
  会按固定列重建 users 表，新列会被丢掉。
"""
from __future__ import annotations

import io
import secrets
import time

from . import accounts
from .config import VAR_DIR

#: (编号, 名称)。图片在 static/assets/img/avatars/<编号>.svg
PRESETS: list[tuple[str, str]] = [
    ("a01", "细胞"), ("a02", "分子"), ("a03", "双螺旋"), ("a04", "本草"),
    ("a05", "锥形瓶"), ("a06", "神经元"), ("a07", "培养皿"), ("a08", "晶体"),
    ("a09", "心电"), ("a10", "新芽"), ("a11", "原子"), ("a12", "胶囊"),
]
PRESET_IDS = {p[0] for p in PRESETS}
MAX_UPLOAD = 2 * 1024 * 1024
SIZE = 256
DIR = VAR_DIR / "avatars"

SCHEMA = """
CREATE TABLE IF NOT EXISTS user_avatars (
    user_id    INTEGER PRIMARY KEY,
    kind       TEXT NOT NULL,          -- preset | upload
    ref        TEXT NOT NULL,          -- 预设编号，或上传文件的版本号
    updated_at REAL NOT NULL
);
"""


def init_db() -> None:
    with accounts._conn() as conn:  # noqa: SLF001
        conn.executescript(SCHEMA)
        conn.commit()


def _preset_ver() -> str:
    """预设头像的版本号：取图片目录里最新的修改时间。换图后浏览器不会再用缓存的旧图。"""
    from .config import STATIC_DIR

    try:
        d = STATIC_DIR / "assets" / "img" / "avatars"
        return str(int(max(p.stat().st_mtime for p in d.glob("*.svg"))))
    except (OSError, ValueError):
        return "1"


_VER = _preset_ver()


def preset_url(pid: str) -> str:
    return f"/assets/img/avatars/{pid}.svg?v={_VER}"


def presets_public() -> list[dict]:
    return [{"id": i, "name": n, "url": preset_url(i)} for i, n in PRESETS]


def _row(user_id: int):
    with accounts._conn() as conn:  # noqa: SLF001
        return conn.execute("SELECT kind, ref FROM user_avatars WHERE user_id=?",
                            (int(user_id),)).fetchone()


def _write(user_id: int, kind: str, ref: str) -> None:
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute(
            "INSERT INTO user_avatars(user_id,kind,ref,updated_at) VALUES(?,?,?,?)"
            " ON CONFLICT(user_id) DO UPDATE SET kind=excluded.kind, ref=excluded.ref,"
            " updated_at=excluded.updated_at", (int(user_id), kind, ref, time.time()))
        conn.commit()


def info(user_id: int) -> dict:
    """当前头像。没有记录时随机分一个预设并记下来。"""
    uid = int(user_id or 0)
    if uid <= 0:
        return {"kind": "preset", "id": "", "url": ""}
    try:
        r = _row(uid)
        if not r:
            pid = secrets.choice(PRESETS)[0]
            _write(uid, "preset", pid)
            return {"kind": "preset", "id": pid, "url": preset_url(pid)}
        if r["kind"] == "upload" and (DIR / f"u{uid}.png").is_file():
            return {"kind": "upload", "id": "", "url": f"/api/avatar/{uid}?v={r['ref']}"}
        pid = r["ref"] if r["ref"] in PRESET_IDS else PRESETS[0][0]
        return {"kind": "preset", "id": pid, "url": preset_url(pid)}
    except Exception:  # noqa: BLE001 头像出错不该挡住登录与页面
        return {"kind": "preset", "id": PRESETS[0][0], "url": preset_url(PRESETS[0][0])}


def url(user_id: int) -> str:
    return info(user_id)["url"]


def set_preset(user_id: int, pid: str) -> dict:
    if pid not in PRESET_IDS:
        raise ValueError("没有这个头像")
    _write(user_id, "preset", pid)
    return info(user_id)


def randomize(user_id: int) -> dict:
    cur = info(user_id)
    choices = [p[0] for p in PRESETS if p[0] != cur.get("id")]
    return set_preset(user_id, secrets.choice(choices))


def save_upload(user_id: int, data: bytes) -> dict:
    """校验并保存上传的头像。只接受 PNG / JPEG / WebP / GIF，≤ 2 MB。"""
    if not data:
        raise ValueError("没有收到图片")
    if len(data) > MAX_UPLOAD:
        raise ValueError("图片不能超过 2 MB")
    from PIL import Image, ImageOps

    try:
        im = Image.open(io.BytesIO(data))
        fmt = (im.format or "").upper()
        if fmt not in ("PNG", "JPEG", "WEBP", "GIF"):
            raise ValueError("只支持 PNG、JPG、WebP、GIF 图片")
        if im.width * im.height > 40_000_000:
            raise ValueError("图片尺寸太大")
        im.seek(0)
        im = ImageOps.exif_transpose(im).convert("RGBA")
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001 Pillow 对坏文件抛的异常种类很多
        raise ValueError("无法识别这张图片") from exc
    im = ImageOps.fit(im, (SIZE, SIZE), Image.LANCZOS)
    DIR.mkdir(parents=True, exist_ok=True)
    im.save(DIR / f"u{int(user_id)}.png", "PNG", optimize=True)
    _write(user_id, "upload", secrets.token_hex(4))
    return info(user_id)


def upload_path(user_id: int):
    p = DIR / f"u{int(user_id)}.png"
    return p if p.is_file() else None
