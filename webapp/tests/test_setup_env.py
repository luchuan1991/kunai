"""安装脚本的结构性校验。

不测"真的装上没有"——那要网络、要时间，属于集成测试。
这里测的是脚本本身的逻辑正确性：清单生成、参数处理、失败上报。
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SETUP = ROOT / "scripts" / "setup_env"
MANIFEST = SETUP / "manifest.json"
INSTALL = SETUP / "install.sh"


def test_manifest_exists_and_shape():
    """清单要存在，且四段齐全。"""
    assert MANIFEST.is_file(), "先跑 python3 build_manifest.py"
    d = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert set(d) == {"python", "r", "julia", "system"}, set(d)
    assert d["python"], "Python 段为空"
    assert d["r"], "R 段为空"


def test_manifest_covers_catalog():
    """清单里的条目要和目录数据一致。

    这条防的是"目录加了新包但忘了重跑 build_manifest"。
    """
    sys.path.insert(0, str(ROOT / "webapp"))
    from app import agent_catalog as ac

    d = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert set(d["python"]) == {p["slug"] for p in ac.PY_PACKAGES}
    assert set(d["r"]) == {p["slug"] for p in ac.R_PACKAGES}


def test_pip_names_are_not_none():
    """清单里的 pip 名不能有 None 或空串。

    手写 PIP_NAME 时把某个值设成 None 表示"不用装"，
    但如果误写成 None 又进了清单，pip 会报错。
    """
    d = json.loads(MANIFEST.read_text(encoding="utf-8"))
    for slug, v in d["python"].items():
        for name in v["pip"]:
            assert isinstance(name, str) and name.strip(), f"{slug} 有空的 pip 名"


def test_install_has_no_ok_count_vars():
    """计数不能写变量。

    bash 的子 shell 改不了父进程变量，用变量计会出现
    "装了 20 批但报成功 0 项"——实测踩到过。
    """
    src = INSTALL.read_text(encoding="utf-8")
    assert "ok_count=$((ok_count" not in src, "计数又写回变量了"
    assert 'echo 0 > "$STATE/ok"' in src, "计数没有落到文件"


def test_install_refuses_zero_action():
    """0 成功 0 失败必须报错，不能说"全部完成"。

    这是最坏的一种错：什么都没做，报告说做完了。
    """
    src = INSTALL.read_text(encoding="utf-8")
    assert 'if [ "$ok" -eq 0 ]' in src
    assert "没有产生任何安装动作" in src


def test_install_reports_failure_with_nonzero_exit(tmp_path):
    """指定一个不存在的解释器，脚本应以非 0 退出并写出失败原因。"""
    if not INSTALL.is_file():
        pytest.skip("install.sh 不存在")
    if not shutil.which("bash"):
        pytest.skip("没有 bash（Git Bash / WSL），跳过真执行")
    env = {"PATH": "/usr/bin:/bin", "PYTHON": "/nonexistent/python3", "HOME": str(tmp_path)}
    r = subprocess.run(["bash", str(INSTALL), "python"], cwd=str(SETUP), env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode != 0, "失败了却返回 0"
    out = r.stdout + r.stderr
    assert "失败" in out
    assert "找不到" in out


def test_install_does_not_use_set_e():
    """脚本不能 set -e。

    一个包装不上就中断整批，比跑完再报失败更糟——
    用户看到的是"跑到一半停了"，不知道整体状况。
    """
    src = INSTALL.read_text(encoding="utf-8")
    # 允许 set -uo pipefail，但不能有裸 set -e
    for line in src.splitlines():
        if line.strip().startswith("set "):
            assert "-e" not in line.split("#")[0], f"出现了 set -e：{line}"


def test_install_verifies_imports():
    """Python 段跑完要逐个校验 import。

    pip 返回 0 不等于能 import（常见于缺 libgomp）。
    """
    src = INSTALL.read_text(encoding="utf-8")
    assert "find_spec" in src, "没有 import 校验"
    assert "校验 import" in src
