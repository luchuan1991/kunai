"""头像：首次随机分配后固定、换预设、随机换、上传校验。"""

from __future__ import annotations

import io
import os
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="kunai_avatar_test_"))
os.environ["KUNAI_VAR_DIR"] = str(_TMP)

WEBAPP = Path(__file__).resolve().parent.parent
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))

from app import config as _cfg  # noqa: E402

_cfg.VAR_DIR = _TMP

from app import accounts as _acc  # noqa: E402

_acc.ACCOUNTS_DIR = _TMP / "accounts"
_acc.DB_PATH = _TMP / "accounts" / "account.db"
_acc._PHONE_SALT = None

from app import avatars  # noqa: E402

avatars.DIR = _TMP / "avatars"


@pytest.fixture(scope="module", autouse=True)
def _db():
    from _isolation import isolate

    isolate(_TMP)
    _acc.init_db()
    avatars.init_db()


_n = [0]


def _user() -> int:
    _n[0] += 1
    return int(_acc.create_user(phone=f"1360000{_n[0]:04d}", nickname="", password="kunai123")["id"])


def _png(w=400, h=300, fmt="PNG") -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (w, h), (40, 90, 160)).save(buf, fmt)
    return buf.getvalue()


def test_twelve_presets_exist_on_disk():
    static = WEBAPP / "static" / "assets" / "img" / "avatars"
    assert len(avatars.PRESETS) == 12
    for pid, _ in avatars.PRESETS:
        assert (static / f"{pid}.svg").is_file(), pid


def test_first_read_assigns_and_stays_fixed():
    uid = _user()
    first = avatars.info(uid)
    assert first["kind"] == "preset" and first["id"] in avatars.PRESET_IDS
    for _ in range(5):
        assert avatars.info(uid)["id"] == first["id"], "随机分配后不应每次读取都变"


def test_set_preset_and_reject_unknown():
    uid = _user()
    assert avatars.set_preset(uid, "a07")["id"] == "a07"
    with pytest.raises(ValueError):
        avatars.set_preset(uid, "zz")


def test_randomize_changes_avatar():
    uid = _user()
    avatars.set_preset(uid, "a01")
    assert avatars.randomize(uid)["id"] != "a01"


def test_upload_is_squared_and_served():
    from PIL import Image

    uid = _user()
    a = avatars.save_upload(uid, _png(400, 300, "JPEG"))
    assert a["kind"] == "upload" and a["url"].startswith(f"/api/avatar/{uid}?v=")
    with Image.open(avatars.upload_path(uid)) as im:
        assert im.size == (avatars.SIZE, avatars.SIZE)
    # 换回预设后不再用上传图
    assert avatars.set_preset(uid, "a03")["kind"] == "preset"


def test_upload_rejects_bad_input():
    uid = _user()
    with pytest.raises(ValueError):
        avatars.save_upload(uid, b"")
    with pytest.raises(ValueError):
        avatars.save_upload(uid, b"not an image at all")
    with pytest.raises(ValueError):
        avatars.save_upload(uid, b"0" * (avatars.MAX_UPLOAD + 1))
    with pytest.raises(ValueError):
        avatars.save_upload(uid, _png(fmt="BMP"))
