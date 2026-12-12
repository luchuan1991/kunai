"""脚本执行器安全测试：目录穿越拦截、执行开关、CLI 白名单。"""

import pytest

from app import runner


def test_resolve_script_blocks_path_traversal():
    """目录穿越（../、绝对路径逃逸）必须被拦截。"""
    for evil in (
        "../secret.py",
        "..\\secret.py",
        "1_clinical_statistics/../../etc/passwd",
        "C:/Windows/System32/notepad.py",
        "/etc/passwd",
    ):
        with pytest.raises((ValueError, FileNotFoundError)):
            runner.resolve_script(evil)


def test_resolve_script_accepts_valid_script():
    """合法脚本 id 应能解析到 scripts 目录内。"""
    path = runner.resolve_script("1_clinical_statistics/01_descriptive_statistics.py")
    assert path.name == "01_descriptive_statistics.py"
    assert str(path.resolve()).startswith(str(runner.SCRIPTS_DIR.resolve()))


def test_run_script_disabled_without_switch(monkeypatch):
    """执行开关关闭时，run_script 直接返回 disabled，不执行任何代码。"""
    monkeypatch.setattr(runner, "ALLOW_SCRIPT_EXECUTION", False)
    result = runner.run_script("1_clinical_statistics/01_descriptive_statistics")
    assert result["status"] == "disabled"
    assert "禁用" in result["message"]


def test_run_radiomics_cli_rejects_non_whitelist(monkeypatch):
    """影像组学 CLI 白名单：仅允许 python -m pipeline.run_pipeline。"""
    monkeypatch.setattr(runner, "ALLOW_SCRIPT_EXECUTION", True)
    for evil_cli in (
        "whoami",
        "python -c 'import os; os.system(\"whoami\")'",
        "python -m malicious.module",
        "python -m pipeline.run_pipeline; rm -rf /",
        "python --version",
    ):
        result = runner.run_radiomics_cli(evil_cli)
        assert result["status"] == "error"
        assert "仅允许" in result["message"]


def test_run_radiomics_cli_disabled_without_switch(monkeypatch):
    """执行开关关闭时，run_radiomics_cli 也返回 disabled。"""
    monkeypatch.setattr(runner, "ALLOW_SCRIPT_EXECUTION", False)
    result = runner.run_radiomics_cli("python -m pipeline.run_pipeline --help")
    assert result["status"] == "disabled"
