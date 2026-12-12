"""SSH 通道：AutoDL 上唯一真正可用的执行路径。

来历（2026-11-29 实测）：原设计走 Jupyter 守候通道（传文件 → start_command 等 go 文件），
但同一实例上 **Jupyter 与 SSH 看到的不是同一套文件系统**——Jupyter 传的 run.sh，
ssh 进去 `ls` 不到；start_command 写的 state.txt，Jupyter 也看不到。加上镜像里
`python` 不在非登录 shell 的 PATH，守候脚本必然失败。

改成 pscp/ssh：传文件、执行（`bash -lc` 才有 conda 的 PATH）、打包回产物。
下面锁住这条通道里最容易写错的几处。
"""
from __future__ import annotations

import io
import sys
import tarfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "packages") not in sys.path:
    sys.path.insert(0, str(REPO / "packages"))

from medcompute import ssh_runner  # noqa: E402


def _tar(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def test_untar_strips_outputs_prefix() -> None:
    """产物键要与原 Jupyter 通道一致（都相对 outputs/），否则上层取 metrics.json 会 miss。"""
    blob = _tar({"outputs/metrics.json": b'{"auc":0.9}', "outputs/sub/a.txt": b"x"})
    got = ssh_runner._untar(blob)
    assert got["metrics.json"] == b'{"auc":0.9}'
    assert got["sub/a.txt"] == b"x"


def test_untar_survives_garbage() -> None:
    """远端没产出时 tar 可能是空/损坏，不能因此抛异常把整个任务判失败。"""
    assert ssh_runner._untar(b"not a tar") == {}


def test_requires_host_and_port() -> None:
    with pytest.raises(ValueError):
        ssh_runner.SshRunner(host="", port=0)


def test_from_instance_reads_snapshot_fields() -> None:
    """字段名来自 AutoDL snapshot：proxy_host / ssh_port / root_password。"""
    r = ssh_runner.from_instance({
        "proxy_host": "connect.bjb1.seetacloud.com", "ssh_port": 41139,
        "root_password": "abc",
    })
    assert r.host == "connect.bjb1.seetacloud.com" and r.port == 41139
    assert r.password == "abc"


def test_bash_wrapper_has_no_crlf() -> None:
    """CRLF 会让 bash 把 `job.py\\r` 当文件名（实测报 can't open file 'job.py'）。"""
    from app.compute_jobs import to_bash

    assert b"\r\n" not in to_bash("print(1)\n").encode()
    assert b"\r\n" not in to_bash("print(1)\r\n").encode()
