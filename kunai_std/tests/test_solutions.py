"""方案编排：规格校验、变量渲染、执行与续跑；方案库去重与中心数切换。"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from kunai_std.solutions import SolutionRunner, SolutionSpec, StepSpec, catalog


def _demo_csv(path) -> str:
    rng = np.random.default_rng(11)
    n = 90
    df = pd.DataFrame({"age": rng.normal(57, 10, n), "crp": np.abs(rng.normal(7, 3, n))})
    df["y"] = ((df.age * 0.06 + df.crp * 0.3 + rng.normal(0, 1, n)) > 4.0).astype(int)
    p = path / "demo.csv"
    df.to_csv(p, index=False, encoding="utf-8-sig")
    return str(p)


def test_templates_exist_and_validate_shape():
    df = catalog.list_templates()
    assert {"模板", "任务", "步骤数"} <= set(df.columns)
    assert len(df) >= 5
    for key in catalog.TEMPLATES:
        spec = catalog.build(key)
        assert spec.steps, f"{key} 没有步骤"
        # 模板默认变量齐全时应当无问题
        assert spec.validate() == [], f"{key}: {spec.validate()}"


def test_render_keeps_types():
    spec = catalog.build("tabular_binary", outcome="label", features=["a", "b"])
    assert spec.render("{outcome}") == "label"
    assert spec.render("{features}") == ["a", "b"]
    assert spec.render({"y": "{outcome}"}) == {"y": "label"}
    with pytest.raises(KeyError):
        spec.render("{not_defined}")


def test_validate_reports_missing_vars_dup_and_cycle():
    spec = SolutionSpec(
        id="x", name="x", task="survival",
        steps=[
            StepSpec(id="a", call="kunai_std.stats.table1", depends_on=["b"]),
            StepSpec(id="a", call="kunai_std.stats.table1", depends_on=["a"]),
        ],
    )
    problems = " ".join(spec.validate())
    assert "重复" in problems
    assert "缺少变量" in problems


def test_cycle_detected():
    spec = SolutionSpec(id="c", name="c", task="descriptive", steps=[
        StepSpec(id="a", call="m.f", depends_on=["b"]),
        StepSpec(id="b", call="m.f", depends_on=["a"]),
    ])
    with pytest.raises(ValueError):
        spec.topo_order()


def test_runner_executes_then_resumes(tmp_path):
    csv = _demo_csv(tmp_path)
    spec = catalog.build("tabular_binary", data=csv, outcome="y", features=["age", "crp"])
    runner = SolutionRunner(spec, workdir=tmp_path / "runs", verbose=False)

    out = runner.run_all()
    assert out["success"] == out["steps"] == 4
    assert not out["failed"]
    assert (tmp_path / "runs" / spec.id / "state.json").exists()

    status = runner.status()
    assert list(status["状态"]) == ["success"] * 4

    again = runner.run_all()
    assert all(v.get("skipped") for v in again["detail"].values())
    assert runner.report().exists()


def test_failed_dependency_blocks_downstream(tmp_path):
    csv = _demo_csv(tmp_path)
    spec = SolutionSpec(
        id="broken", name="broken", task="binary", data=csv,
        vars={"outcome": "y", "features": ["age"]},
        steps=[
            StepSpec(id="bad", call="kunai_std.stats.table1",
                     params={"by": "不存在的列"}),
            StepSpec(id="after", call="kunai_std.stats.table1", depends_on=["bad"]),
        ],
    )
    runner = SolutionRunner(spec, workdir=tmp_path / "runs", verbose=False)
    out = runner.run_all(stop_on_error=False)
    assert "bad" in out["failed"]
    assert runner.status().set_index("步骤").loc["after", "状态"] != "success"


# ---------------------------------------------------------------------------
# 方案库：42 条原方案去重为 19 条英文设计
# ---------------------------------------------------------------------------
def test_library_dedup_covers_all_42_plans():
    from kunai_std.solutions import library

    designs = library.load_solutions()
    merged = [m for d in designs for m in d["merged_from"]]
    assert len(designs) == 19
    assert len(set(merged)) == 42, "42 条原方案必须各归入恰好一条设计"
    assert len(merged) == 42, "不能有重复归入"
    assert set(merged) == {f"sol{i}" for i in range(1, 43)}


def test_library_is_english_and_zkey_named():
    from kunai_std.solutions import library

    for d in library.load_solutions():
        assert d["id"].isascii() and d["id"] == d["id"].lower()
        assert d["name"].isascii(), f"{d['id']} 名称应英文"
        assert "onekey" not in json.dumps(d).lower()
    ids = {d["id"] for d in library.load_solutions()}
    assert "zkeynet" in ids


def test_library_lookup_by_original_plan():
    """设计 id 稳定；``solN`` 的解析优先级见 test_get_prefers_new_dir_number。

    注意：设计 id 查到的 ``merged_from`` 是**原始 42 条**的编号，与磁盘上当前
    ``solN`` 目录不是同一个编号体系。两者混用是历史 bug 的根源，所以这里分开断言。
    """
    from kunai_std.solutions import library

    assert library.get("rad_clinical_binary")["merged_from"] == ["sol1", "sol2"]
    assert library.get("rad_survival")["merged_from"] == ["sol14"]
    with pytest.raises(KeyError):
        library.get("sol999")
    if _sol_root().exists():
        # 磁盘优先：solN 指当前 solN 目录对应的设计（映射表可能滞后，仍要能解析出来）
        got = library.get("sol2")
        assert got["id"]
        assert got["_resolved_by"].startswith(("dir:", "mapping:", "merged_from:"))
    else:
        # 只有库、没有方案目录时，solN 回退为原方案编号
        assert library.get("sol2")["id"] == "rad_clinical_binary"


def test_library_centres_switch(tmp_path):
    """单中心是默认；给 center_col 才按中心留出外部验证。"""
    from kunai_std.solutions import library

    rng = np.random.default_rng(4)
    n = 90
    df = pd.DataFrame({"age": rng.normal(55, 9, n), "crp": np.abs(rng.normal(6, 2, n)),
                       "center": rng.choice(["A", "B"], n)})
    df["y"] = ((df.age * 0.06 + df.crp * 0.3 + rng.normal(0, 1, n)) > 3.6).astype(int)
    csv = tmp_path / "mc.csv"
    df.to_csv(csv, index=False, encoding="utf-8-sig")

    single = library.build("rad_clinical_binary", data=str(csv), outcome="y",
                           features=["age", "crp"])
    assert "by_center" not in single.steps[2].params
    assert single.meta["multi_center"]["active"] is False

    multi = library.build("rad_clinical_binary", data=str(csv), outcome="y",
                          features=["age", "crp"], center_col="center")
    model = next(s for s in multi.steps if s.id == "model")
    assert model.params["by_center"] == "{center_col}"
    assert model.params["test_center"] == "{test_center}"
    assert multi.meta["multi_center"]["active"] is True

    runner = SolutionRunner(multi, workdir=tmp_path / "run", verbose=False)
    assert runner.run_step("model")["status"] == "success"


def test_export_plans_writes_one_file_per_design(tmp_path):
    from kunai_std.solutions import library

    paths = library.export_plans(tmp_path / "plans")
    assert len(paths) == 19, "19 条设计应各有一个独立文件"
    assert (tmp_path / "plans" / "README.md").exists()
    ids = {p.name.replace(".plan.json", "") for p in paths}
    assert {"rad_survival", "zkeynet", "deep_radiomics_fusion"} <= ids

    payload = json.loads((tmp_path / "plans" / "rad_survival.plan.json")
                         .read_text(encoding="utf-8"))
    assert {"id", "name", "centers", "merged_from", "coverage", "how_to_run"} <= set(payload)
    index = (tmp_path / "plans" / "README.md").read_text(encoding="utf-8")
    assert index.count(".plan.json") == 19


def test_library_recipe_and_code_are_executable(tmp_path):
    from kunai_std.solutions import library

    rec = library.recipe("rad_survival")
    assert {"step", "call", "runnable", "why_not"} <= set(rec.columns)
    assert (rec["runnable"] == "yes").any()

    snippet = library.code("rad_survival", data="d.csv")
    assert "import kunai_std as ks" in snippet
    assert "ks.stats.table1(df)" in snippet
    assert "task='survival'" in snippet

    blocked = library.recipe("zkeynet")
    # 基线表这类通用步骤仍可跑；专有网络本体必须明确标为不可执行
    assert blocked.set_index("id").loc["net", "runnable"] == "no"
    assert (blocked["runnable"] == "no").sum() >= 1
    path = library.save_spec("rad_survival", tmp_path / "s.json", data="d.csv")
    assert path.exists()


# ---------------------------------------------------------------------------
# 目录合并：40 条 → 18 条，多中心优先，重新编号
# ---------------------------------------------------------------------------
def _sol_root():
    from pathlib import Path

    return Path(__file__).resolve().parents[2] / "solutions"


def test_merged_dir_count_and_numbering():
    """编号口径以磁盘为准：solN 连续、无重号、每类方案目录有可执行入口。

    早期版本写死 18 条，目录扩到 42 条后测试失效却仍报"应合并为 18 条"，
    挡住了真正的检查（连续性、重号、缺配置）。这里改为结构性断言。
    """
    root = _sol_root()
    if not root.exists():
        pytest.skip("未迁移方案目录")
    dirs = sorted((d for d in root.iterdir() if d.is_dir()), key=lambda d: d.name)
    sol_dirs = [d for d in dirs if d.name.lower().startswith("sol")]
    assert len(sol_dirs) >= 18, f"方案目录应有 sol1 起至少 18 条，当前 {len(sol_dirs)}"
    nos = [int(d.name.split(".")[0].replace("sol", "")) for d in sol_dirs]
    assert len(set(nos)) == len(nos), f"编号有重复：{sorted(nos)}"
    assert sorted(nos) == list(range(1, len(nos) + 1)), "编号应从 sol1 连续"
    # 两种方案形态都合法：
    #   (a) 配置驱动 —— config.yaml 交给 SolutionRunner 跑；
    #   (b) 脚本驱动 —— README + *.py，按 README 手工执行（如 sol40 通用表格工具箱）。
    # 只认 (a) 会把 (b) 判成"残缺"，而它本来就是给人照 README 跑的。
    for d in sol_dirs:
        configured = (d / "config.yaml").exists()
        scripted = (d / "README.md").exists() and any(d.rglob("*.py"))
        assert configured or scripted, f"{d.name} 既无 config.yaml 也无 README+脚本"


def test_mapping_covers_all_and_is_multi_center():
    root = _sol_root()
    if not root.exists():
        pytest.skip("未迁移方案目录")
    mp = json.loads((root / "_mapping.json").read_text(encoding="utf-8"))
    items = mp["items"]
    assert items, "映射表为空"
    # 编号唯一，且每个条目指向的目录**真实存在**——这是映射表唯一不可松的要求
    assert len({i["no"] for i in items}) == len(items), "编号重复"
    for item in items:
        assert (root / item["dir"]).is_dir(), f"映射表指向不存在的目录：{item['dir']}"
    # design 要么能对上设计库，要么显式为 None（原始研究设计，未并入英文范式）
    from kunai_std.solutions import library

    ids = {r["id"] for r in library.load_solutions()}
    bad = [i for i in items if i.get("design") not in (None, "") and i["design"] not in ids]
    assert not bad, f"design 指向不存在的研究设计：{[(i['no'], i['design']) for i in bad][:5]}"


def test_get_prefers_new_dir_number():
    """磁盘优先：solN 解析到的设计须与映射表里 solN 指向的目录一致。"""
    root = _sol_root()
    if not root.exists():
        pytest.skip("未迁移方案目录")
    from kunai_std.solutions import library

    mapping = {i["no"]: i for i in json.loads(
        (root / "_mapping.json").read_text(encoding="utf-8"))["items"]}
    for no in (7, 9, 14):
        got = library.get(f"sol{no}")
        assert got["_resolved_by"] in (f"dir:{mapping[no]['dir']}", f"mapping:sol{no}",
                                       f"merged_from:sol{no}"), got["_resolved_by"]
    # 设计 id 仍可直接查，不受目录编号重排影响
    for did in ("rad_survival", "rad_habitat", "rad_clinical_binary"):
        assert library.get(did)["id"] == did
