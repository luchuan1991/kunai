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
    written = (workspace.SOLUTIONS / NAME / '方案说明.md').read_text(encoding='utf-8')
    assert 'SNF 融合' in written


@pytest.mark.parametrize('bad', ['../evil.md', 'sub/plan.md', 'plan.txt', '.hidden.md'])
def test_reject_unsafe_filenames(project, bad):
    with pytest.raises(ValueError):
        workspace.create_project(project, None, '', {bad: 'x'})
    # 创建失败不该留下半个方案目录
    assert not (workspace.SOLUTIONS / NAME).exists()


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
    (workspace.SOLUTIONS / pid / "metrics.json").write_text('{"AUC": 0.74}', encoding="utf-8")
    summary = workspace.summarize(pid)
    assert summary["example"] == latest
    assert summary["best"]["值"] == 0.74
    assert summary["n_rows"] == 1


def test_reject_mismatched_example_before_registering(project):
    with pytest.raises(ValueError):
        workspace.create_project(project, example={"id": "other"})
    assert not (workspace.SOLUTIONS / project).exists()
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
    directory = workspace.SOLUTIONS / pid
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
