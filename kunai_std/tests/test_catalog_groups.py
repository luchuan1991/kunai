"""分组规则测试：入口不许掉回「其他」，前端分组表必须覆盖后端全部命令。

这两条都是踩过的坑：
* 后端关键词没命中 → 32 个入口挤进「其他」，左侧导航等于没有；
* 前端 STATS_GROUPS 只登记一部分 → 临床统计页出现「其他 27」，后端改好了医生端看不到。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "webapp"))


@pytest.fixture(scope="module")
def caps():
    from app import cap_catalog as cc

    return cc.build()["caps"]


def test_no_entry_falls_into_other_group(caps):
    other = sorted(c["entry"] for c in caps if c["group"] == "其他")
    assert not other, f"这些入口又掉回「其他」了：{other[:10]}"


def test_every_entry_has_group_and_desc(caps):
    bad = [c["entry"] for c in caps if not c["group"] or not c["desc"]]
    assert not bad, f"分组或说明为空：{bad[:10]}"


def test_stats_stages_cover_every_stats_command(caps):
    """前端按研究顺序分组，所有 stats 命令必须归到某个阶段。

    分组定义从 STATS_GROUPS 迁移为 STATS_STAGES，命令现在位于每个阶段的
    ``names`` 字段中。解析这一事实源，避免测试继续盯着已删除的旧名称。
    """
    js = (ROOT / "webapp" / "static" / "assets" / "pages.js").read_text(encoding="utf-8")
    block = re.search(r"const STATS_STAGES = \[(.*?)\n\];", js, re.S)
    assert block, "pages.js 里找不到 STATS_STAGES"
    listed = set(re.findall(r"names:\s*\[(.*?)\]", block.group(1), re.S))
    listed = {name for group in listed for name in re.findall(r"'([^']+)'", group)}
    stats = {c["name"] for c in caps if c["line"] == "stats"}
    missing = sorted(stats - listed)
    assert not missing, f"这些命令没进人工分组表（左树会落到「其他」）：{missing}"


def test_group_override_keys_match_real_entries():
    """点名覆盖不许写错名字：写了但没人用的键说明拼错了，等于没生效。

    基准必须用 dump 里的**原始** name：catalog 输出会把 adapter 入口改名
    （radiomics_run → pipeline），拿改名后的清单比对会把有效键判成死键。
    """
    from app import cap_catalog as cc

    raw = cc.ensure_dump().get("caps", [])
    pairs = {(c.get("line", ""), c.get("name", "")) for c in raw}
    dead = [k for k in cc.GROUP_OVERRIDE_BY_LINE if k not in pairs]
    assert not dead, f"GROUP_OVERRIDE_BY_LINE 里有匹配不到入口的键：{dead[:10]}"


def test_validate_prediction_data_params_are_paths_not_enums(caps):
    """验证集的 train/valid/test 是**文件路径**，不能落进全局 ENUMS["test"]（检验方法）。

    真实症状：下拉里是 auto / t / welch / mannwhitney…，选了 "auto" 之后
    驱动把 "auto" 当成数据文件路径去读，报"数据文件不存在：auto"。
    """
    entry = next(c for c in caps
                 if c["entry"] == "kunai_std.stats.predflow:validate_prediction")
    by = {p["name"]: p for p in entry["params"]}
    for name in ("train", "valid", "test"):
        assert by[name]["type"] == "data", f"{name} 应是文件路径框，实际 {by[name]['type']}"
        assert not (by[name].get("choices") or []), f"{name} 不该有下拉选项"
    assert "文件" in by["train"]["label"]


def test_stepwise_is_select_with_known_values(caps):
    """逐步方向是枚举：渲染成文本框时医生不知道能填什么，填中文必报错。"""
    for name in ("prediction_flow", "cox_prediction_flow", "train_screen"):
        entry = next(c for c in caps
                     if c["entry"] == f"kunai_std.stats.predflow:{name}")
        p = next(p for p in entry["params"] if p["name"] == "stepwise")
        assert p["type"] == "select"
        assert set(p["choices"]) >= {"none", "forward", "backward"}
        # 值必须是英文 key（函数只认这些），中文放在 choice_labels 里
        assert "逐步" in p.get("choice_labels", {}).get("none", "")


def test_fusion_matrices_are_file_inputs(caps):
    """融合的两个打分矩阵是 CSV 文件，必须是文件路径框。

    按文本渲染时用户填路径，函数把它当矩阵做 float() →
    ``could not convert string to float: 'data/ml_demo/views_ref.csv'``。
    """
    entry = next(c for c in caps if c["entry"] == "kunai_std.ml.fusion:fuse_views")
    by = {p["name"]: p for p in entry["params"]}
    assert by["scores_ref"]["type"] == "data"
    assert by["scores_test"]["type"] == "data"
    assert "矩阵" in by["scores_ref"]["label"]


def test_feature_task_has_no_unrelated_choices(caps):
    """特征筛选的 task 是二分类/生存/多分类，不能混进 synth（合成数据）与 sr。"""
    entry = next(c for c in caps if c["entry"] == "kunai_std.ml.features:select_features")
    p = next(p for p in entry["params"] if p["name"] == "task")
    assert p["type"] == "select"
    assert set(p["choices"]) == {"auto", "binary", "survival", "multiclass"}
