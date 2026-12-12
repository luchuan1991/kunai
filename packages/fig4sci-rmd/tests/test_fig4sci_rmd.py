"""fig4sci-rmd 回归测试。

设计前提：**测试机可能没有 R**（当前开发机就没有）。因此：
- 资产、模板注册、命令构造、偏好读写、CLI 分支 —— 全部用假数据验证；
- 真正调用 Rscript 的路径只测「缺失时的失败行为」，不假装能跑 R。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from fig4sci_rmd import (
    MINIMAL_PACKAGES,
    SCAFFOLD,
    asset_path,
    check_script_syntax,
    install_hint,
    installed_packages,
    list_templates,
    materialize,
    probe,
    read_backend,
    resolve,
    write_backend,
)
from fig4sci_rmd.runner import build_command, run_script
from fig4sci_rmd.templates import ALIASES, ASSET_DIR, missing_assets


def test_template_registry():
    templates = list_templates()
    assert len(templates) == 5
    families = {tpl.family for tpl in templates}
    assert families == {"grouped_bar", "trend", "heatmap", "forest", "box"}
    assert all(tpl.csv_columns for tpl in templates)


def test_asset_files_exist():
    assert SCAFFOLD.is_file()
    assert missing_assets() == []
    for name in ("scaffold.R", "grouped_bar.R", "trend.R", "heatmap.R", "forest.R", "box.R"):
        path = ASSET_DIR / name
        assert path.is_file(), name
        assert "source(Sys.getenv" in path.read_text(encoding="utf-8") or name == "scaffold.R"


def test_resolve_aliases():
    assert resolve("forest").family == "forest"
    assert resolve("森林图").family == "forest"
    assert resolve("Bar").family == "grouped_bar"
    assert resolve("箱线图").family == "box"
    assert set(ALIASES.values()) <= {tpl.family for tpl in list_templates()}
    with pytest.raises(KeyError):
        resolve("no_such_family")


def test_asset_path_and_materialize(tmp_path):
    assert asset_path("trend").name == "trend.R"

    written = materialize("trend", tmp_path / "proj")
    names = sorted(p.name for p in written)
    assert names == ["scaffold.R", "trend.R"]
    assert all(p.is_file() for p in written)

    # 落地后的脚本应以相对路径找到 scaffold（同目录），便于用户直接改
    assert 'Sys.getenv("FIG4SCI_SCAFFOLD", "scaffold.R")' in (
        tmp_path / "proj" / "trend.R"
    ).read_text(encoding="utf-8")


def test_build_command_uses_vanilla_and_basename():
    cmd = build_command(Path("/data/work/plot.R"), "/usr/bin/Rscript")
    assert cmd == ["/usr/bin/Rscript", "--vanilla", "plot.R"]  # 不带绝对路径进日志


def test_run_script_dry_run(tmp_path):
    script = tmp_path / "plot.R"
    script.write_text('source("scaffold.R")\n', encoding="utf-8")
    result = run_script(script, out_dir=tmp_path / "out", dry_run=True, rscript="Rscript")
    assert result.dry_run and result.ok
    assert result.out_dir == (tmp_path / "out").resolve()
    assert result.out_dir.is_dir()
    assert result.command == ["Rscript", "--vanilla", "plot.R"]
    assert result.produced == []


def test_run_script_requires_r(tmp_path, monkeypatch):
    """没有 Rscript 时必须明确报错，不能静默产出空目录。"""
    monkeypatch.delenv("FIG4SCI_RSCRIPT", raising=False)
    monkeypatch.setattr("fig4sci_rmd.runtime.shutil.which", lambda _name: None)

    script = tmp_path / "plot.R"
    script.write_text("print(1)\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="Rscript"):
        run_script(script, out_dir=tmp_path / "out")


def test_probe_without_r(monkeypatch):
    monkeypatch.delenv("FIG4SCI_RSCRIPT", raising=False)
    monkeypatch.setattr("fig4sci_rmd.runtime.shutil.which", lambda _name: None)

    env = probe()
    assert not env.available
    assert env.error and "Rscript" in env.error
    assert install_hint(list(MINIMAL_PACKAGES)).startswith("Rscript -e")


def test_installed_packages_parsing(monkeypatch):
    """解析 Rscript 的 TRUE/FALSE 输出，不依赖真实 R。"""

    class FakeCompleted:
        returncode = 0
        stdout = "ggplot2 TRUE \npatchwork FALSE \n"
        stderr = ""

    monkeypatch.setattr("fig4sci_rmd.runtime._run", lambda *a, **k: FakeCompleted())
    status = installed_packages("Rscript", ("ggplot2", "patchwork"))
    assert status == {"ggplot2": True, "patchwork": False}


def test_check_syntax_reports_failure(monkeypatch):
    class FakeCompleted:
        returncode = 1
        stdout = ""
        stderr = "Error in parse(file = ...) : unexpected '}'\n"

    monkeypatch.setattr("fig4sci_rmd.runtime._run", lambda *a, **k: FakeCompleted())
    passed, detail = check_script_syntax("Rscript", Path("bad.R"))
    assert passed is False
    assert "unexpected" in detail


def test_backend_roundtrip(tmp_path, monkeypatch):
    config = tmp_path / "backend.json"
    monkeypatch.setenv("FIG4SCI_BACKEND_CONFIG", str(config))

    assert read_backend() == {}
    path = write_backend("r")
    assert path == config
    assert read_backend()["backend"] == "r"

    with pytest.raises(ValueError):
        write_backend("matlab")


def test_backend_reads_legacy_config(tmp_path, monkeypatch):
    """旧 nature-skills 配置应被兼容读取，避免迁移丢偏好。"""
    config = tmp_path / "backend.json"
    monkeypatch.setenv("FIG4SCI_BACKEND_CONFIG", str(config))
    legacy = tmp_path / "legacy.json"
    legacy.write_text('{"backend": "r"}', encoding="utf-8")
    monkeypatch.setattr("fig4sci_rmd.backend.LEGACY_CONFIG", legacy)

    saved = read_backend()
    assert saved["backend"] == "r"
    assert saved["source"] == str(legacy)


def test_cli_smoke(tmp_path, monkeypatch, capsys):
    from fig4sci_rmd import cli

    assert cli.main(["templates"]) == 0
    assert "grouped_bar" in capsys.readouterr().out

    assert cli.main(["new", "森林图", "--out", str(tmp_path / "p")]) == 0
    assert (tmp_path / "p" / "forest.R").is_file()

    assert cli.main(["backend"]) == 0
    monkeypatch.setenv("FIG4SCI_BACKEND_CONFIG", str(tmp_path / "b.json"))
    assert cli.main(["backend", "python"]) == 0
    assert read_backend()["backend"] == "python"

    # 缺 R 时 doctor 必须失败，而不是假装通过
    monkeypatch.delenv("FIG4SCI_RSCRIPT", raising=False)
    monkeypatch.setattr("fig4sci_rmd.runtime.shutil.which", lambda _name: None)
    assert cli.main(["doctor"]) == 1
    assert "FAIL" in capsys.readouterr().out


def test_cli_check_merges_scaffold(tmp_path, monkeypatch, capsys):
    """R 的字体/导出设置在 scaffold.R 里，check 必须合并后判定，不能误报 FAIL。"""
    pytest.importorskip("fig4sci")
    from fig4sci_rmd import cli

    materialize("forest", tmp_path / "proj")
    assert cli.main(["check", str(tmp_path / "proj" / "forest.R")]) == 0
    out = capsys.readouterr().out
    assert "scaffold.R" in out
    assert "READY" in out


def test_doctor_with_available_r(monkeypatch, capsys):
    """R 可用时 doctor 应报告版本与按任务依赖，不应把缺包算成 FAIL。"""
    from fig4sci_rmd import cli, runtime

    all_names = {
        *MINIMAL_PACKAGES,
        "svglite",
        "ragg",
        *(name for pkgs in runtime.PACKAGES_BY_TASK.values() for name in pkgs),
    }
    fake = runtime.REnv(
        rscript="Rscript", version="R version 4.4.1", packages={n: True for n in all_names}
    )
    monkeypatch.setattr(cli, "probe", lambda **_kw: fake)
    monkeypatch.setattr(cli, "check_script_syntax", lambda *_a, **_k: (True, "语法通过"))

    assert cli.main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "R version 4.4.1" in out
    assert "任务依赖" in out
    assert "FAIL" not in out


def test_run_script_collects_outputs(tmp_path, monkeypatch):
    """用假的 Rscript（替换 subprocess.run）验证产物收集逻辑。"""
    script = tmp_path / "plot.R"
    script.write_text("source('scaffold.R')\n", encoding="utf-8")
    out = tmp_path / "out"

    def fake_run(cmd, cwd=None, env=None, capture_output=None, text=None, timeout=None, check=None):
        target = Path(env["FIG4SCI_OUT"])
        (target / "fig1.pdf").write_bytes(b"%PDF-1.4 fake")
        (target / "fig1.png").write_bytes(b"\x89PNG fake")

        class Done:
            returncode = 0
            stdout = "saved: fig1.pdf"
            stderr = ""

        return Done()

    monkeypatch.setattr("fig4sci_rmd.runner.subprocess.run", fake_run)
    from fig4sci_rmd.runner import run_script as rs

    result = rs(script, out_dir=out, rscript="Rscript")
    assert result.ok
    names = sorted(p.name for p in result.produced)
    assert names == ["fig1.pdf", "fig1.png"]
    assert result.command == ["Rscript", "--vanilla", "plot.R"]
