"""方案模板落盘、示例重跑与目录指标汇总。"""
from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from kunai_std.solutions import latex, manuscript, study, workspace  # noqa: E402

NAME = 'tpl_test_omics_cluster'

# 本模块只测方案工作台逻辑与接口返回格式；鉴权中间件由 test_security.py 覆盖。
KUNAI_TEST_SECURITY = "off"


@pytest.fixture()
def project(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace, "SOLUTIONS", tmp_path / "solutions")
    monkeypatch.setattr(workspace, "STATE", tmp_path / "state")
    return NAME


def test_create_with_plan_doc(project):
    doc = '# 多组学整合分型\n\n1. 数据整备\n2. SNF 融合\n'
    p = workspace.create_project(project, None, '模板：多组学整合分型', {'方案说明.md': doc})
    assert p['note'] == '模板：多组学整合分型'
    reg = workspace._load_registry().get(project, {})
    assert reg.get('docs') == ['方案说明.md']
    # 新建方案落在可写状态目录，不写仓库里的 solutions/
    directory = workspace._projects_root() / NAME
    assert Path(p['path']) == directory.resolve()
    written = (directory / '方案说明.md').read_text(encoding='utf-8')
    assert 'SNF 融合' in written
    assert not (workspace.SOLUTIONS / NAME).exists()


@pytest.mark.parametrize('bad', ['../evil.md', 'sub/plan.md', 'plan.txt', '.hidden.md'])
def test_reject_unsafe_filenames(project, bad):
    with pytest.raises(ValueError):
        workspace.create_project(project, None, '', {bad: 'x'})
    # 创建失败不该留下半个方案目录
    assert not (workspace._projects_root() / NAME).exists()


def test_example_survives_reopen_and_stays_out_of_model_ranking(project):
    pid = "pred_model_demo"
    example = {"id": "pred_model", "columns": ["模型", "AUC"], "rows": [["示例", 0.97]]}
    created = workspace.create_project(pid, example=example)
    assert created["has_example"] and created["example"] == example
    assert workspace.summarize(pid)["n_rows"] == 0

    latest = dict(example, rows=[["示例", 0.99]])
    workspace.save_example(pid, latest)
    with pytest.raises(ValueError):
        workspace.save_example(pid, dict(example, id="wrong"))
    with pytest.raises(ValueError):
        workspace.save_example(pid, dict(example, rows=[["示例", float("nan")]]))
    assert workspace.get_project(pid)["example"] == latest
    (workspace._project_dir(pid) / "metrics.json").write_text('{"AUC": 0.74}', encoding="utf-8")
    summary = workspace.summarize(pid)
    assert summary["example"] == latest
    assert summary["best"]["值"] == 0.74
    assert summary["n_rows"] == 1


def test_reject_mismatched_example_before_registering(project):
    with pytest.raises(ValueError):
        workspace.create_project(project, example={"id": "other"})
    assert not (workspace._projects_root() / project).exists()
    assert project not in workspace._load_registry()


def test_study_archive_preserves_previous_run_on_error(project, monkeypatch):
    workspace.create_project(project)
    monkeypatch.setattr(study, "_figure", lambda result, target: target.write_bytes(b"figure"))
    data = dict(title="研究方案", time="2026-12-14", question="研究问题", source="本地示例",
                method="回归", summary="留出集", gap="独立验证", columns=["模型", "AUC"],
                rows=[["临床", 0.75]])
    report = study.publish(project, data)
    with pytest.raises(ValueError):
        study.publish(project, dict(data, rows=[["临床", float("nan")]]))
    assert study.latest(project) == report
    path = workspace.STATE / project / "study" / report["run"]
    with zipfile.ZipFile(path / "study.zip") as archive:
        assert set(archive.namelist()) == {"draft.md", "metrics.csv", "figure.png", "result.json"}
        assert json.loads(archive.read("result.json")) == report
        assert "独立验证" in archive.read("draft.md").decode()
    assert workspace.summarize(project)["n_rows"] == 0


def test_manuscript_edits_keep_the_original_estimates_and_detect_conflicts(project):
    report = dict(pid=project, run="123", no=11, source="CT/images", method="LR",
                  columns=["模型", "AUC", "95% 下限", "95% 上限"],
                  rows=[["临床", 0.67, 0.54, 0.79], ["组学", 0.75, 0.62, 0.86], ["联合", 0.81, 0.69, 0.91]],
                  summary="原始 237 例，配对纳入 237 例，训练 188 例，留出 49 例。变化 +0.140（配对 95% 区间 -0.05 至 +0.32）")
    folder = workspace.STATE / project / "study" / "123" / "manuscripts" / "1"
    original = latex.current(folder, report)
    source = original["source"]
    latex._check(source)
    assert "interval spans zero" in source
    assert "AUC 0.810" in source
    assert source.count(r"\pending{") == 12
    edited = source.replace(r"\pending{Authors, affiliations, corresponding author and contact}",
                            manuscript.tex("A & B_1"))
    latex._check(edited)
    assert r"A \& B\_1" in edited
    saved = latex.save(folder, report, edited, original["revision"])
    assert latex.save(folder, report, edited, original["revision"]) == saved
    with pytest.raises(ValueError, match="其他窗口"):
        latex.save(folder, report, source, original["revision"])
    assert latex.current(folder, report) == saved
    assert latex.current(folder.parent / "2", report) == original
    with pytest.raises(ValueError, match="第 .* 行"):
        latex._check(source.replace("Abstract", r"\unknowncommand"))


def test_coverage_uses_topic_for_different_numbering(project):
    ids = {n: pid for pid, n in study._directory_ids().items()}
    for n in (6, 34, 40, 41, 42):
        (workspace.SOLUTIONS / ids[n]).mkdir(parents=True)
    items = study.coverage({"scikit-learn"})["items"]
    solutions = {row["name"].lower().split(".")[0]: row for row in items if row["group"] == "comp9"}
    assert solutions["sol40"]["pid"] == ids[34]
    assert solutions["sol42"]["pid"] is None
    assert solutions["sol42"]["template"] == "rad_mech_dx"
    assert {row.get("skill") for row in items if row.get("skill")} == {"scikit-learn"}


def test_rerun_updates_draft_and_rolls_back_on_write_failure(project, monkeypatch):
    pid = "pred_model_demo"
    workspace.create_project(pid)
    example = {"id": "pred_model", "rows": [["A", 0.71]], "columns": ["模型", "AUC"]}
    workspace.save_example(pid, example, draft="初稿")
    directory = workspace._project_dir(pid)
    draft = directory / workspace.EXAMPLE_DRAFT
    assert draft.read_text(encoding="utf-8") == "初稿"
    draft.write_text("用户修改", encoding="utf-8")
    current = dict(example, rows=[["A", 0.78]])
    workspace.save_example(pid, current, draft="最新初稿")
    backups = (workspace.STATE / pid / "drafts").glob("*.md")
    assert any(f.read_text(encoding="utf-8") == "用户修改" for f in backups)

    replace = Path.replace

    def locked_result(src, target):
        if target == directory / workspace.EXAMPLE_FILE:
            raise PermissionError("文件占用")
        return replace(src, target)

    monkeypatch.setattr(Path, "replace", locked_result)
    with pytest.raises(PermissionError):
        workspace.save_example(pid, example, draft="未完成的初稿")
    assert draft.read_text(encoding="utf-8") == "最新初稿"
    assert workspace.get_project(pid)["example"] == current


def test_repeat_split_keeps_only_current_partitions(project, tmp_path):
    workspace.create_project(project)
    src = tmp_path / "data.csv"
    src.write_text("ID,label\n" + "".join(f"{i:03d},{i % 2}\n" for i in range(100)), encoding="utf-8")
    out = tmp_path / "split"
    workspace.split_labels(project, str(src), str(out), test_ratio=0.1)
    assert (out / "test.csv").is_file()
    summary = workspace.split_labels(project, str(src), str(out), test_ratio=0)
    assert not (out / "test.csv").exists()
    assert summary["counts"] == {"train": 80, "val": 20}
    assert "000," in (out / "labels_split.csv").read_text(encoding="utf-8-sig")
    assert len(workspace._run_records(project)) == 2
    assert workspace.summarize(project)["n_rows"] == 0

    (out / "test.csv").write_text("独立数据", encoding="utf-8")
    workspace.split_labels(project, str(src), str(out), val_ratio=0)
    assert (out / "test.csv").read_text(encoding="utf-8") == "独立数据"
    assert not (out / "val.csv").exists()
    before = (out / "labels_split.csv").read_bytes()
    for options in ({"val_ratio": -0.2}, {"test_ratio": 0.8}, {"center_col": "missing"}):
        with pytest.raises((ValueError, KeyError)):
            workspace.split_labels(project, str(src), str(out), **options)
        assert before == (out / "labels_split.csv").read_bytes()


def test_new_project_uses_writable_state_and_legacy_solutions_stay_readable(project):
    """服务器上仓库 solutions/ 属 root 只读，新建方案必须写到 STATE，不能写回仓库。"""
    src = workspace.SOLUTIONS / "tpl_src"
    (src / "sub").mkdir(parents=True)
    (src / "config.yaml").write_text("task_column: label\n", encoding="utf-8")
    (src / "main.py").write_text("choices=['data','train','eval']\n", encoding="utf-8")
    legacy = workspace.SOLUTIONS / "legacy_proj"
    legacy.mkdir()
    (legacy / "config.yaml").write_text("task_column: label\n", encoding="utf-8")
    before = sorted(str(p.relative_to(workspace.SOLUTIONS)) for p in workspace.SOLUTIONS.rglob("*"))

    created = workspace.create_project(project, template="tpl_src")

    assert Path(created["path"]) == (workspace._projects_root() / project).resolve()
    copied = workspace._projects_root() / project
    assert (copied / "config.yaml").is_file() and (copied / "sub").is_dir()
    assert sorted(str(p.relative_to(workspace.SOLUTIONS)) for p in workspace.SOLUTIONS.rglob("*")) == before

    ids = {p["id"] for p in workspace.list_projects()}
    assert {project, "legacy_proj", "tpl_src"} <= ids
    assert workspace.get_project("legacy_proj")["id"] == "legacy_proj"
    assert workspace.get_project(project)["modes"] == ["data", "train", "eval"]

    # 与仓库内已有目录同名时不遮蔽，直接拒绝
    with pytest.raises(FileExistsError):
        workspace.create_project("legacy_proj")


def test_new_project_root_prefers_state_copy_over_repo(project):
    created = workspace.create_project(project)
    legacy = workspace.SOLUTIONS / project
    legacy.mkdir(parents=True)
    (legacy / "config.yaml").write_text("task_column: label\n", encoding="utf-8")
    assert Path(created["path"]) == (workspace._projects_root() / project).resolve()
    found = [p for p in workspace.list_projects() if p["id"] == project]
    assert len(found) == 1
    assert Path(found[0]["path"]) == (workspace._projects_root() / project).resolve()


def test_research_api_always_answers_json(project, monkeypatch):
    from app.main import app
    from fastapi.testclient import TestClient

    client = TestClient(app)
    resp = client.post("/api/research", json={
        "name": "omics_cluster_api", "note": "模板：多组学整合分型",
        "files": {"方案说明.md": "# 多组学整合分型\n"},
        "example": {"id": "omics_cluster", "time": "2026-12-25 20:00:00",
                    "source": "三组学矩阵 · 180 例", "method": "SNF 分型，3 簇，K = 20",
                    "summary": "各簇样本量 60 / 60 / 60",
                    "columns": ["数据", "轮廓系数"], "rows": [["SNF 融合", 0.42]]}})
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("application/json")
    body = resp.json()
    assert body["ok"] is True
    project_dir = (workspace._projects_root() / "omics_cluster_api").resolve()
    assert Path(body["project"]["path"]) == project_dir
    assert body["project"]["has_example"] is True
    assert (project_dir / workspace.EXAMPLE_FILE).is_file()
    assert (project_dir / "方案说明.md").is_file()

    def denied(*args, **kwargs):
        raise PermissionError(13, "Permission denied", "/opt/kunai/solutions/omics_cluster_x")

    monkeypatch.setattr(workspace, "create_project", denied)
    resp = client.post("/api/research", json={"name": "omics_cluster_api2", "note": ""})
    assert resp.status_code == 500
    assert resp.headers["content-type"].startswith("application/json")
    assert "无法写入方案目录" in resp.json()["detail"]

    # 其他未捕获异常也不再返回纯文本 500（前端会显示成「返回不是 JSON」）
    monkeypatch.setattr(workspace, "list_projects", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    raw = TestClient(app, raise_server_exceptions=False)
    resp = raw.get("/api/research")
    assert resp.status_code == 500
    assert resp.headers["content-type"].startswith("application/json")
    assert resp.json()["ok"] is False


def test_font_stack_recognizes_linux_noto_registered_as_jp(monkeypatch):
    """服务器上 matplotlib 只登记 Noto Sans CJK JP，字体栈必须接受它。"""
    from kunai_std.core import fonts

    monkeypatch.setattr(fonts, "_installed", {"Liberation Sans", "Noto Sans CJK JP", "DejaVu Sans"})
    stack = fonts.font_stack("zh")
    assert "Noto Sans CJK JP" in stack
    assert stack.index("Noto Sans CJK JP") < stack.index("DejaVu Sans")


def test_study_figure_renders_chinese_with_shared_font_stack(tmp_path):
    import warnings

    from matplotlib import rcParams

    from kunai_std.core import fonts

    have = fonts._available()
    if not any(f in have for f in fonts._FAMILY_SANS_ZH if f != "DejaVu Sans"):
        pytest.skip("本机没有中文字体")
    target = tmp_path / "figure.png"
    data = {"columns": ["策略", "平均 AUC", "标准差"],
            "rows": [["早期融合（拼接特征）", 0.8055, 0.0401],
                     ["晚期融合（各自预测再平均）", 0.7873, 0.0503]]}
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        study._figure(data, target)
    assert target.is_file() and target.stat().st_size > 1000
    assert list(rcParams["font.family"]) == fonts.font_stack("zh")
    missing = [str(w.message) for w in caught if "missing from font" in str(w.message)]
    assert not missing, missing


SOL32 = "sol32.structured_data-Transformer-temporal-single_multi_center"
SOL37 = ("sol37.2.5D_multichannel_deep_transfer_learning-"
         "single_multi_center-radiomic_features-fusion-clinical")


def test_example_status_reports_missing_cohort(monkeypatch, tmp_path):
    """服务器未部署示例数据时要给出明确中文原因，而不是泄漏开发机路径。"""
    monkeypatch.delenv("KUNAI_ONEKEY_DS", raising=False)
    monkeypatch.setenv("KUNAI_COHORT_DIR", str(tmp_path / "missing"))
    status = study.example_status(SOL37)
    assert status["example_ready"] is False
    assert "KUNAI_COHORT_DIR" in status["example_reason"]
    with pytest.raises(ValueError, match="KUNAI_COHORT_DIR"):
        study.compute(SOL32)

    root = tmp_path / "cohort"
    (root / "CT").mkdir(parents=True)
    monkeypatch.setenv("KUNAI_COHORT_DIR", str(root))
    status = study.example_status(SOL37)
    assert status["example_ready"] is False
    assert "CT/label_multicenter.csv" in status["example_reason"]
    assert "CT/images" in status["example_reason"]
    with pytest.raises(ValueError, match="CT/label_multicenter.csv"):
        study.compute(SOL32)

    for rel in study.required_data(SOL37):
        (root / rel).mkdir(parents=True, exist_ok=True)
    assert study.example_status(SOL37) == {"example_ready": True, "example_reason": ""}
