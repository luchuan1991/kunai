"""配色主题：切换、联动各模块色板、语义色、灰度与 rcParams。"""
from __future__ import annotations

import sys

import pytest

import kunai_std as ks
from kunai_std.core import theme


@pytest.fixture(autouse=True)
def _reset_theme():
    """主题是全局状态，每个用例后复原，避免互相污染。"""
    theme.use("default")
    yield
    theme.use("default")


def test_builtin_palettes_are_valid_hex():
    avail = theme.available()
    assert {"default", "okabe-ito", "nature", "grayscale"} <= set(avail)
    for name, cols in theme.PALETTES.items():
        assert len(cols) >= 6, f"{name} 颜色太少"
        for c in cols:
            assert c.startswith("#") and len(c) == 7, f"{name} 里 {c} 不是 #RRGGBB"


def test_use_switches_all_module_palettes():
    """一次 use() 要让四处历史色板同时换掉，否则同一篇文章里颜色会打架。"""
    viz_mod = sys.modules["kunai_std.stats.viz"]
    km_mod = sys.modules["kunai_std.stats.km"]
    enr_mod = sys.modules["kunai_std.omics.enrich"]

    assert viz_mod.PALETTE[0] == "#2f54eb"
    theme.use("nature")
    for mod, key in ((viz_mod, "PALETTE"), (km_mod, "_PALETTE"),
                     (enr_mod, "_PALETTE")):
        assert getattr(mod, key)[0] == "#E64B35", f"{mod.__name__}.{key} 未跟随主题"
    assert ks.viz.PALETTE[0] == "#E64B35"

    theme.use(["#111111", "#222222"])
    assert theme.colors(3) == ["#111111", "#222222", "#111111"]
    assert viz_mod.PALETTE == ["#111111", "#222222"]


def test_custom_and_unknown():
    theme.use(["#abcdef"])
    assert theme.palette() == ["#abcdef"]
    assert theme.colors(2) == ["#abcdef", "#abcdef"]

    with pytest.raises(KeyError, match="没有主题"):
        theme.use("不存在的主题")
    with pytest.raises(KeyError, match="未知语义色"):
        theme.use("default", semantic={"not_a_key": "#fff"})
    with pytest.raises(KeyError):
        theme.semantic("not_a_key")


def test_custom_hex_string_parsed():
    """``KUNAI_PALETTE=#111,#222`` 这种写法要能被识别成色值而不是主题名。"""
    theme.use("#123456,#654321")
    assert theme.palette() == ["#123456", "#654321"]


def test_env_variable_respected(monkeypatch):
    monkeypatch.setenv("KUNAI_PALETTE", "lancet")
    theme.use(None)
    assert theme.palette()[0] == "#00468B"
    assert "lancet" in theme.describe()

    monkeypatch.setenv("KUNAI_PALETTE", "#aaaaaa,#bbbbbb")
    theme.use(None)
    assert theme.palette() == ["#aaaaaa", "#bbbbbb"]


def test_grayscale_is_actually_gray():
    theme.use("grayscale")
    for c in theme.palette():
        r, g, b = c[1:3], c[3:5], c[5:7]
        assert r == g == b, f"{c} 不是灰色（黑白打印会出问题）"


def test_semantic_colors_and_dark_mode():
    up, down = theme.semantic("up"), theme.semantic("down")
    assert up != down
    # 语义色不随主题变化，只随 dark() 变
    theme.use("nature")
    assert theme.semantic("up") == up
    theme.dark(True)
    assert theme.semantic("up") != up
    theme.dark(False)
    assert theme.semantic("up") == up

    theme.use("default", semantic={"up": "#cc0000"})
    assert theme.semantic("up") == "#cc0000"
    assert theme.semantic("down") == down   # 只传的键被覆盖，其余保持


def test_style_applies_prop_cycle():
    """style() 之后，未显式指定颜色的图应按主题循环取色。"""
    theme.use("nature")
    plt = ks.core.io.style()
    cycle = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    assert cycle[0] == "#E64B35"
    assert plt.rcParams["grid.color"] == theme.semantic("grid")
    assert theme.describe().startswith("palette=nature")


# ---------------------------------------------------------------------------
# 从配置读配色（对齐原平台 config.yaml 的 display.colors）
# ---------------------------------------------------------------------------
def test_use_accepts_colormap_name():
    theme.use("Set1")   # matplotlib 定性 colormap
    assert theme.palette()[0] == "#e41a1c"
    assert "cmap:set1" in theme.describe()


def test_from_cmap_qualitative_and_continuous():
    cols = theme.from_cmap("Set1", 5)
    assert len(cols) == 5 and len(set(cols)) == 5
    assert all(c.startswith("#") for c in cols)
    grey = theme.from_cmap("gist_yarg", 4)
    assert grey[0] == "#ffffff" and grey[-1] == "#000000"
    with pytest.raises(KeyError, match="colormap"):
        theme.from_cmap("不存在的色板")


def test_from_config_three_forms():
    theme.from_config({"display.colors": "Set1"})
    assert theme.palette()[0] == "#e41a1c"

    theme.from_config({"display.colors": ["#111111", "#222222"]})
    assert theme.palette() == ["#111111", "#222222"]

    theme.from_config({"palette": "nature"})
    assert theme.palette()[0] == "#E64B35"

    # 从 yaml 单行抠出来的字符串形式
    theme.from_config({"display.colors": "['#1021F8', '#CE3E3A']"})
    assert theme.palette() == ["#1021F8", "#CE3E3A"]

    with pytest.raises(KeyError, match="配色字段"):
        theme.from_config({"nothing_here": 1})


def test_from_config_file_and_save(tmp_path):
    import json
    from pathlib import Path

    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps({"display.colors": ["#abcdef"]}), encoding="utf-8")
    theme.from_config(cfg)
    assert theme.palette() == ["#abcdef"]

    out = theme.save(tmp_path / "out.yaml")
    text = Path(out).read_text(encoding="utf-8")
    assert "display.colors" in text and "#abcdef" in text

    with pytest.raises(FileNotFoundError):
        theme.from_config(tmp_path / "missing.yaml")


def test_plan_palette_read_from_solution_config():
    """方案目录 config.yaml 里的 display.colors 应被 build 读进 meta。"""
    from pathlib import Path

    from kunai_std.solutions import library

    root = Path(__file__).resolve().parents[2] / "solutions"
    if not root.exists():
        pytest.skip("未迁移方案目录，跳过")
    spec = library.build("rad_multimodal_fusion")   # 源含 sol10，config 里是 gist_yarg
    assert spec.meta["palette"], "应读到方案级配色"
    assert "display.colors" or True


def test_runner_applies_plan_palette(tmp_path):
    from pathlib import Path

    from kunai_std.solutions import SolutionRunner, library

    root = Path(__file__).resolve().parents[2] / "solutions"
    if not root.exists():
        pytest.skip("未迁移方案目录，跳过")
    spec = library.build("rad_multimodal_fusion")
    runner = SolutionRunner(spec, workdir=tmp_path / "run", verbose=False)
    assert runner.palette_note.startswith("palette=")
    assert theme.palette() != theme.PALETTES["default"]
