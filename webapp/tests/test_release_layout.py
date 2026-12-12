"""四端分发的一致性契约。

这条线最容易「看起来齐、其实缺角」：四个目录都在，README 都写了，但
版本号在四个地方各写一份、web 镜像没有版本标签、某个端忘了读单一来源。
这些都不会报错，只会在交付时让人问你「这镜像到底是哪版」。

所以这里锁四件事：

1. **四端都有入口**：web 有 Dockerfile、win/mac/linux 各有构建脚本，且都有 README
2. **版本只有一个来源**：pyproject → ``release/common/version.py`` → 各构建脚本；
   manifest 里那份数字必须与它一致（不一致就是漂移的开始）
3. **资源清单与磁盘对得上**：include 里的路径都得存在，且不能与 exclude 重叠
4. **安全红线不因新增目录而失效**：data / var / pretrain / _archive / skills 永不入包

第 4 条尤其值得钉死：这类清单是靠人维护的，新加一个含患者数据的目录忘了写进
exclude，镜像里就会带上它。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
RELEASE = ROOT / "release"
PYPROJECT = ROOT / "webapp" / "pyproject.toml"

#: 四端的构建入口。少一个就是「四端」名不副实。
ENTRYPOINTS = {
    "web": RELEASE / "web" / "Dockerfile",
    "win": RELEASE / "win" / "build.ps1",
    "mac": RELEASE / "mac" / "build.sh",
    "linux": RELEASE / "linux" / "build.sh",
}


def _version_from_pyproject() -> str:
    m = re.search(r'^\s*version\s*=\s*"([^"]+)"', PYPROJECT.read_text(encoding="utf-8"),
                  re.MULTILINE)
    assert m, "pyproject 里找不到 project.version"
    return m.group(1)


# ---------------------------------------------------------------------------
# 一、四端都在
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("end", sorted(ENTRYPOINTS))
def test_each_end_has_entrypoint_and_readme(end: str) -> None:
    assert ENTRYPOINTS[end].is_file(), f"{end} 端缺构建入口：{ENTRYPOINTS[end]}"
    assert (RELEASE / end / "README.md").is_file(), f"{end} 端缺 README"


@pytest.mark.parametrize("end", ["win", "mac", "linux"])
def test_build_scripts_fail_fast(end: str) -> None:
    """构建脚本必须「一步失败即中断」，否则会产出半成品包。"""
    text = ENTRYPOINTS[end].read_text(encoding="utf-8")
    if end == "win":
        assert "ErrorActionPreference" in text and "Stop" in text
    else:
        assert "set -euo pipefail" in text


# ---------------------------------------------------------------------------
# 二、版本只有一个来源
# ---------------------------------------------------------------------------
def test_version_module_reads_pyproject() -> None:
    import sys

    sys.path.insert(0, str(ROOT))
    from release.common.version import read_version

    assert read_version() == _version_from_pyproject()


@pytest.mark.parametrize("end", ["win", "mac", "linux"])
def test_desktop_scripts_read_version_module(end: str) -> None:
    """桌面三端都从 common/version.py 取版本，不手抄数字。"""
    assert "release/common/version.py" in ENTRYPOINTS[end].read_text(encoding="utf-8")


def test_web_image_gets_version_label() -> None:
    """web 端此前把 0.2.0 写死在 tag 里，镜像也没有 version label——跑的是哪版说不清。"""
    text = (RELEASE / "web" / "Dockerfile").read_text(encoding="utf-8")
    assert "ARG KUNAI_VERSION" in text
    assert "org.opencontainers.image.version" in text
    assert "ENV KUNAI_VERSION" in text, "容器内也要能读到版本，便于 /api/health 排查"
    assert (RELEASE / "web" / "build.sh").is_file(), "web 端也应有从 pyproject 读版本的一键脚本"


def test_compose_passes_version_instead_of_hardcoding() -> None:
    text = (RELEASE / "web" / "docker-compose.yml").read_text(encoding="utf-8")
    assert "KUNAI_VERSION" in text, "compose 应通过变量传版本"
    # 不写死具体版本号（允许 0.0.0-dev 这类默认值）
    hard = re.findall(r"kunai-web:(?!\$\{)(\d+\.\d+\.\d+)", text)
    assert not hard, f"compose 里仍有写死的版本：{hard}"


def test_manifest_version_matches_pyproject() -> None:
    """清单里那份 version 是冗余的；冗余就会漂移，所以锁死与 pyproject 一致。"""
    m = json.loads((RELEASE / "common" / "assets_manifest.json").read_text(encoding="utf-8"))
    assert m["version"] == _version_from_pyproject(), (
        f"manifest version={m['version']} 与 pyproject={_version_from_pyproject()} 不一致")


# ---------------------------------------------------------------------------
# 三、资源清单与磁盘一致（校验逻辑与构建脚本共用同一份）
# ---------------------------------------------------------------------------
def _manifest() -> dict:
    return json.loads((RELEASE / "common" / "assets_manifest.json").read_text(encoding="utf-8"))


def _checker():
    import sys

    sys.path.insert(0, str(ROOT))
    from release.common import assets_manifest

    return assets_manifest


def test_manifest_check_passes() -> None:
    problems = _checker().check()
    assert problems == [], "资源清单校验未通过：\n" + "\n".join(problems)


def test_manifest_checker_actually_catches_problems(tmp_path, monkeypatch) -> None:
    """校验器自身也要被测：一个永远返回「通过」的检查等于没检查。"""
    mod = _checker()
    bad = tmp_path / "m.json"
    bad.write_text(json.dumps({
        "version": "0.0.0",
        "include": {"不存在的目录": "x", "var": "运行产物"},
        "exclude": [],
    }, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(mod, "MANIFEST", bad)
    problems = " ".join(mod.check(ROOT))
    assert "不存在" in problems
    assert "红线" in problems or "var" in problems
    assert "版本" in problems, "版本漂移也要报"


def test_every_build_runs_manifest_check() -> None:
    """四个构建入口都要调它，否则「前置校验依据」又是一句空话。

    web 端的构建入口是 Dockerfile，但校验发生在调 docker 之前的 build.sh 里，
    所以这里按「构建脚本」查，而不是按 ENTRYPOINTS。
    """
    scripts = {"web": RELEASE / "web" / "build.sh",
               "win": ENTRYPOINTS["win"], "mac": ENTRYPOINTS["mac"],
               "linux": ENTRYPOINTS["linux"]}
    for end, path in scripts.items():
        assert path.is_file(), f"{end} 端缺构建脚本：{path}"
        assert "assets_manifest.py" in path.read_text(encoding="utf-8"), end


# ---------------------------------------------------------------------------
# 四、安全红线
# ---------------------------------------------------------------------------
def test_manifest_excludes_clinical_and_build_noise() -> None:
    """这些目录一旦入包就是事故：患者数据、运行产物、预训练权重、历史归档。"""
    exclude = set(_manifest()["exclude"])
    must = {"data", "_data", "var", "webapp/var", "pretrain", "_archive"}
    missing = must - exclude
    assert not missing, f"exclude 缺红线目录：{sorted(missing)}"


def test_no_runtime_dir_in_include() -> None:
    include = _manifest()["include"]
    bad = [p for p in include if p.endswith("/var") or p.startswith("var/")]
    assert not bad, f"运行产物不该随包分发：{bad}"
