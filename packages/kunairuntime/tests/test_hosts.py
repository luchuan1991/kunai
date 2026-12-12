"""SSH 主机注册表测试：不连真实主机，只测存储、私钥安全与序列化。"""
from __future__ import annotations

import json

from kunairuntime.hosts import HostRegistry
from kunairuntime.paths import RuntimePaths


def test_add_list_key_isolated(tmp_path):
    p = RuntimePaths(tmp_path)
    reg = HostRegistry(p)
    h = reg.add("gpu-lab", "ubuntu", "192.168.1.10", port=22,
                private_key="-----BEGIN PRIVATE KEY-----\nSECRET\n-----END PRIVATE KEY-----")
    assert h.target == "ubuntu@192.168.1.10"
    assert h.key_fingerprint and h.key_fingerprint != "SECRET"

    # 注册表不含私钥正文
    data = json.loads(p.hosts_file.read_text(encoding="utf-8"))
    assert "SECRET" not in p.hosts_file.read_text(encoding="utf-8")
    assert data["schema"] == "kunai.runtime.hosts.v1"
    assert data["hosts"]["gpu-lab"]["key_ref"].endswith("gpu-lab.pem")

    # 私钥单独落盘且存在
    assert p.key_path("gpu-lab").exists()
    assert "SECRET" in p.key_path("gpu-lab").read_text(encoding="utf-8")


def test_public_view_never_leaks_key(tmp_path):
    p = RuntimePaths(tmp_path)
    reg = HostRegistry(p)
    reg.add("h1", "u", "10.0.0.1", private_key="TOPSECRET")
    pub = reg.list_public()[0]
    dumped = json.dumps(pub, ensure_ascii=False)
    assert "TOPSECRET" not in dumped
    assert pub["key_present"] is True


def test_remove_deletes_key(tmp_path):
    p = RuntimePaths(tmp_path)
    reg = HostRegistry(p)
    reg.add("h1", "u", "10.0.0.1", private_key="K")
    assert reg.remove("h1") is True
    assert reg.get("h1") is None
    assert not p.key_path("h1").exists()
    assert reg.remove("h1") is False


def test_bad_alias_rejected(tmp_path):
    p = RuntimePaths(tmp_path)
    reg = HostRegistry(p)
    try:
        reg.add("../evil", "u", "host")
    except ValueError:
        pass
    else:
        raise AssertionError("目录穿越别名未被拒绝")


def test_port_range(tmp_path):
    reg = HostRegistry(RuntimePaths(tmp_path))
    try:
        reg.add("h", "u", "host", port=70000)
    except ValueError:
        pass
    else:
        raise AssertionError("越界端口未被拒绝")
