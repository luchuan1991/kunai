"""下载夹一键装技能的测试。

核心约束（每条都是实测中踩出来的）：
  1. 必须按内容识别，不能按文件名猜——下载夹混着 PDF/exe/docx；
  2. 同批多个技能时，未被引用的文件**不能静默归入**（会串内容）；
  3. 清理只动属于该技能的文件，无关文件要留着；
  4. 默认是 dry-run，不加 --all 不写任何东西。
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

# 本文件在 webapp/tests/ 下，仓库根要往上三级
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import ingest_skill as I  # noqa: E402


def make_dir(base: Path, files: dict[str, str], age: float = 100) -> Path:
    """造一个"下载夹"：所有文件统一回拨 mtime，模拟同批下载。"""
    base.mkdir(parents=True, exist_ok=True)
    t = time.time() - age
    for name, text in files.items():
        p = base / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        os.utime(p, (t, t))
    return base


# ---------------------------------------------------------------------------
# 识别
# ---------------------------------------------------------------------------
def test_finds_skill_by_skill_md(tmp_path):
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: alpha\ndescription: 测试\n---\n见 `references/a.md`\n",
        "a.md": "# a",
    })
    cands = I.find_skill_candidates(d)
    assert len(cands) == 1
    assert cands[0]["name"] == "alpha"


def test_ignores_non_skill_files(tmp_path):
    """PDF / exe / docx 不能进包——它们不是技能内容。"""
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: alpha\n---\n",
        "paper.pdf": "x", "setup.exe": "x", "doc.docx": "x",
    })
    cand = I.find_skill_candidates(d)[0]
    names = [f.name for f in cand["files"]]
    assert "paper.pdf" not in names
    assert "setup.exe" not in names
    assert "doc.docx" not in names


def test_skill_md_without_name_skipped(tmp_path):
    """没有 name 的 SKILL.md 不是技能入口（可能只是同名文档）。"""
    d = make_dir(tmp_path / "dl", {"SKILL.md": "# 这不是技能\n"})
    assert I.find_skill_candidates(d) == []


def test_old_files_excluded_by_time_window(tmp_path):
    """三天前的文件不属于今天这批。"""
    d = make_dir(tmp_path / "dl", {"SKILL.md": "---\nname: alpha\n---"})
    old = d / "old-paper.pdf"
    old.write_text("x")
    os.utime(old, (time.time() - 259200, time.time() - 259200))
    cand = I.find_skill_candidates(d)[0]
    assert "old-paper.pdf" not in [f.name for f in cand["files"]]


# ---------------------------------------------------------------------------
# 包内结构
# ---------------------------------------------------------------------------
def test_referenced_files_go_to_right_place(tmp_path):
    """`references/x.md`、`assets/y.md`、`scripts/z.py` 各归各位。"""
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": ("---\nname: alpha\n---\n"
                     "见 `references/r.md` 与 `assets/t.md`，脚本 `scripts/s.py`\n"),
        "r.md": "# r", "t.md": "# t", "s.py": "print(1)",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _unsure = I.plan_package(cand, d)
    assert "references/r.md" in mapping
    assert "assets/t.md" in mapping
    assert "scripts/s.py" in mapping


def test_markdown_link_refs_recognized(tmp_path):
    """markdown 链接形式 `](references/x.md)` 也要认。"""
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: alpha\n---\n详见 [规则](references/rules.md)\n",
        "rules.md": "# rules",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert "references/rules.md" in mapping


def test_generic_names_only_from_same_batch(tmp_path):
    """LICENSE.txt 太通用，必须确认在同一批里才归入。"""
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: alpha\n---",
        "LICENSE.txt": "MIT",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert "LICENSE.txt" in mapping


# ---------------------------------------------------------------------------
# 存疑文件：最容易出错的地方
# ---------------------------------------------------------------------------
def test_unreferenced_file_flagged_not_silently_included(tmp_path):
    """未被引用的文件必须标为存疑，不能默认就当成本技能附件。

    实测场景：alpha 和 beta 同时下载，beta.md 会被时间窗口抓进 alpha 的批次。
    如果静默归入，装出来的 alpha 里就混了 beta 的内容。
    """
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: alpha\n---\n见 `references/alpha-ref.md`\n",
        "alpha-ref.md": "# alpha",
        "beta.md": "# beta 属于另一个技能",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, unsure = I.plan_package(cand, d)
    assert "references/alpha-ref.md" in mapping
    assert "references/beta.md" not in mapping, "未引用文件被静默归入了"
    assert [f.name for f in unsure] == ["beta.md"]


def test_multiple_notices_do_not_collide(tmp_path):
    """多个 NOTICE 不能互相覆盖（贴源许可要求每个模块各自保留）。"""
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: alpha\n---",
        "NOTICE": "MIT A", "NOTICE (1)": "MIT B", "NOTICE (2)": "MIT C",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    notices = [k for k in mapping if k.startswith("references/NOTICE-")]
    assert len(notices) == 3, f"NOTICE 数量不对：{notices}"
    dests = {v.name for k, v in mapping.items() if k in notices}
    assert dests == {"NOTICE", "NOTICE (1)", "NOTICE (2)"}, "NOTICE 内容被覆盖"


# ---------------------------------------------------------------------------
# 显示名
# ---------------------------------------------------------------------------
def test_display_name_from_openai_yaml(tmp_path):
    """中文名优先取 openai.yaml 的 display_name。"""
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: alpha\n---",
        "openai.yaml": "interface:\n  display_name: 技能甲\n",
    })
    cand = I.find_skill_candidates(d)[0]
    assert cand["title"] == "技能甲"


# ---------------------------------------------------------------------------
# 打包
# ---------------------------------------------------------------------------
def test_zip_has_top_level_folder(tmp_path):
    """包内必须有顶层目录：直接解压到 skills/ 会散一地。"""
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: alpha\n---",
        "r.md": "# r",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    out = tmp_path / "out.zip"
    I.build_zip("alpha", mapping, out)
    import zipfile

    names = zipfile.ZipFile(out).namelist()
    assert all(n.startswith("alpha/") for n in names), names


def test_dry_run_writes_nothing(tmp_path, monkeypatch):
    """不加 --all 不能有任何副作用。"""
    d = make_dir(tmp_path / "dl", {"SKILL.md": "---\nname: alpha\n---"})
    before = {p.name for p in d.iterdir()}
    monkeypatch.setattr(sys, "argv", ["ingest_skill.py", "--src", str(d)])
    assert I.main() == 0
    after = {p.name for p in d.iterdir()}
    assert before == after, f"dry-run 产生了副作用：{after - before}"


# ---------------------------------------------------------------------------
# --approve：跳过审核
# ---------------------------------------------------------------------------
def test_approve_flag_skips_review(tmp_path, monkeypatch):
    """加 --approve 后状态直接是 approved（个人环境一步到位）。"""
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: ap-test\n---",
        "r.md": "# r",
    })
    skills = tmp_path / "skills"
    monkeypatch.setenv("KUNAI_SKILLS_DIR", str(skills))
    monkeypatch.setenv("KUNAI_VAR_DIR", str(tmp_path / "var"))
    monkeypatch.delenv("KUNAI_REQUIRE_REVIEW", raising=False)
    monkeypatch.setattr(sys, "argv",
                        ["ingest_skill.py", "--src", str(d), "--all", "--approve"])
    assert I.main() == 0
    from app import accounts, skill_market as mk

    accounts.init_db()
    mk.init_db()
    rec = mk.get("ap-test")
    assert rec is not None
    assert rec["status"] == "approved", f"状态应为 approved，实际 {rec['status']}"
    # 审核备注要能追溯：谁、为什么自动通过
    assert "ingest_skill.py" in (rec["review_note"] or ""), rec["review_note"]


def test_without_approve_stays_pending(tmp_path, monkeypatch):
    """不加 --approve 必须是待审。这是默认行为，不能因为加了开关就改掉。"""
    d = make_dir(tmp_path / "dl2", {"SKILL.md": "---\nname: pend-test\n---"})
    skills = tmp_path / "skills2"
    monkeypatch.setenv("KUNAI_SKILLS_DIR", str(skills))
    monkeypatch.setenv("KUNAI_VAR_DIR", str(tmp_path / "var2"))
    monkeypatch.delenv("KUNAI_REQUIRE_REVIEW", raising=False)
    monkeypatch.setattr(sys, "argv",
                        ["ingest_skill.py", "--src", str(d), "--all"])
    assert I.main() == 0
    from app import skill_market as mk

    rec = mk.get("pend-test")
    assert rec["status"] == "uploaded", f"应为待审，实际 {rec['status']}"


def test_require_review_env_blocks_approve(tmp_path, monkeypatch):
    """KUNAI_REQUIRE_REVIEW=1 时 --approve 必须被拒。

    这道护栏的意义：云端环境里"跳过审核"是会伤到别人的决定
    （技能对所有账号可见），不能只在个人机器上能跑就行。
    """
    d = make_dir(tmp_path / "dl3", {"SKILL.md": "---\nname: guard-test\n---"})
    monkeypatch.setenv("KUNAI_SKILLS_DIR", str(tmp_path / "skills3"))
    monkeypatch.setenv("KUNAI_VAR_DIR", str(tmp_path / "var3"))
    monkeypatch.setenv("KUNAI_REQUIRE_REVIEW", "1")
    monkeypatch.setattr(sys, "argv",
                        ["ingest_skill.py", "--src", str(d), "--all", "--approve"])
    assert I.main() == 2, "护栏未生效：--approve 被放行了"
    from app import skill_market as mk

    assert mk.get("guard-test") is None, "被拒时不应入库"


def test_approve_note_records_source(tmp_path, monkeypatch):
    """自动通过的备注里要写清来源目录，便于日后追溯。"""
    d = make_dir(tmp_path / "某批下载", {"SKILL.md": "---\nname: note-test\n---"})
    monkeypatch.setenv("KUNAI_SKILLS_DIR", str(tmp_path / "skills4"))
    monkeypatch.setenv("KUNAI_VAR_DIR", str(tmp_path / "var4"))
    monkeypatch.delenv("KUNAI_REQUIRE_REVIEW", raising=False)
    monkeypatch.setattr(sys, "argv",
                        ["ingest_skill.py", "--src", str(d), "--all", "--approve"])
    assert I.main() == 0
    from app import skill_market as mk

    note = mk.get("note-test")["review_note"]
    assert "某批下载" in note, f"备注里没有来源：{note}"


def test_rerun_treats_existing_as_success(tmp_path, monkeypatch):
    """重复运行要视为"已完成"，不能报失败。

    否则 --clean 在第二次跑时永远清不掉源文件（实测踩到：
    第一次装完想清理，重跑却因"已存在"整批失败，源文件留在下载夹）。
    """
    d = make_dir(tmp_path / "dl", {"SKILL.md": "---\nname: rerun-test\n---"})
    monkeypatch.setenv("KUNAI_SKILLS_DIR", str(tmp_path / "skills"))
    monkeypatch.setenv("KUNAI_VAR_DIR", str(tmp_path / "var"))
    monkeypatch.delenv("KUNAI_REQUIRE_REVIEW", raising=False)
    monkeypatch.setattr(sys, "argv",
                        ["ingest_skill.py", "--src", str(d), "--all", "--approve"])
    assert I.main() == 0
    # 第二次：应仍然成功（退出码 0），而不是 1
    assert I.main() == 0, "重复运行被判为失败，--clean 会因此无法完成"


# ---------------------------------------------------------------------------
# 从 LICENSE 自动补作者与许可
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("text,want", [
    ("MIT License\n\nCopyright (c) 2025 K-Dense Inc.", "K-Dense Inc."),
    ("Copyright (c) 2026 Stanislav Lozinskiy", "Stanislav Lozinskiy"),
    ("Copyright © 2024 张三", "张三"),
    ("Copyright (c) 2026 baihe26", "baihe26"),
    ("Copyright 2023 Foo Bar. All rights reserved.", "Foo Bar."),
])
def test_parse_copyright_variants(text, want):
    assert I.parse_copyright(text) == want


@pytest.mark.parametrize("text", [
    "AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES",
    "The above copyright notice and this permission notice shall be included",
    "No license is declared in the upstream repository",
    "",
])
def test_parse_copyright_ignores_boilerplate(text):
    """法律模板里的行不能当作者。取不到就返回空——编一个比留空更糟。"""
    assert I.parse_copyright(text) == ""


def test_copyright_keeps_company_period():
    """Inc. / Ltd. / Co. 的句点必须保留。

    第一版用 strip(".,;:") 一刀切，`K-Dense Inc.` 变成 `K-Dense Inc`（实测踩到）。
    """
    assert I.parse_copyright("Copyright (c) 2025 K-Dense Inc.") == "K-Dense Inc."
    assert I.parse_copyright("Copyright (c) 2020 Acme Ltd.") == "Acme Ltd."


@pytest.mark.parametrize("text,want", [
    ("MIT License\n\nCopyright (c) 2026 X", "MIT"),
    ("Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International", "CC-BY-NC-SA-4.0"),
    ("Apache License\nVersion 2.0", "Apache-2.0"),
    ("No license is declared in the upstream repository", ""),
    ("", ""),
])
def test_parse_license_type(text, want):
    assert I.parse_license_type(text) == want


def test_author_filled_from_license_on_ingest(tmp_path, monkeypatch):
    """入库时自动从 LICENSE 填作者——第三方技能的作者大多只写在 LICENSE 里。"""
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: author-test\ndescription: 测\n---",
        "LICENSE.txt": "MIT License\n\nCopyright (c) 2025 K-Dense Inc.\n",
    })
    monkeypatch.setenv("KUNAI_SKILLS_DIR", str(tmp_path / "skills"))
    monkeypatch.setenv("KUNAI_VAR_DIR", str(tmp_path / "var"))
    monkeypatch.delenv("KUNAI_REQUIRE_REVIEW", raising=False)
    monkeypatch.setattr(sys, "argv",
                        ["ingest_skill.py", "--src", str(d), "--all", "--approve"])
    assert I.main() == 0
    from app import skill_market as mk

    rec = mk.get("author-test")
    assert rec["author"] == "K-Dense Inc.", f"作者没填上：{rec['author']!r}"
    assert rec["license"] == "MIT", f"许可没填上：{rec['license']!r}"


def test_no_license_file_leaves_fields_empty(tmp_path, monkeypatch):
    """没有 LICENSE 时保持空，不能猜。

    academic-aigc-zh 就是这种情况：官方仓库根本没有 LICENSE 文件，
    README 里说"未声明许可"。这时候标成 MIT 是错的信息。
    """
    d = make_dir(tmp_path / "dl2", {"SKILL.md": "---\nname: nolic-test\n---"})
    monkeypatch.setenv("KUNAI_SKILLS_DIR", str(tmp_path / "skills2"))
    monkeypatch.setenv("KUNAI_VAR_DIR", str(tmp_path / "var2"))
    monkeypatch.delenv("KUNAI_REQUIRE_REVIEW", raising=False)
    monkeypatch.setattr(sys, "argv",
                        ["ingest_skill.py", "--src", str(d), "--all", "--approve"])
    assert I.main() == 0
    from app import skill_market as mk

    rec = mk.get("nolic-test")
    assert (rec["author"] or "") == ""
    assert (rec["license"] or "") == ""


# ---------------------------------------------------------------------------
# Author: 写法（未声明许可的文件里常见）
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("text,want", [
    ("Author: Nathan Green (GitHub: mrilikecoding).", "Nathan Green"),
    ("Author: Jane Doe", "Jane Doe"),
    ("Created by: Some Organization", "Some Organization"),
])
def test_parse_author_line(text, want):
    """未声明许可的文件往往只有 Author: 行，没有 Copyright。

    实测 argument-audit 的 LICENSE.txt 开头是
    "No license is declared ... Author: Nathan Green (GitHub: ...)"。
    只认 Copyright 会把作者漏掉。
    """
    assert I.parse_copyright(text) == want


def test_copyright_takes_priority_over_author_line():
    """两种写法都在时，Copyright 更权威，不能被 Author: 覆盖。"""
    text = ("No license is declared.\nAuthor: Jane Doe\n"
            "Copyright (c) 2026 Acme Corp.\n")
    assert I.parse_copyright(text) == "Acme Corp."


def test_author_line_strips_github_comment():
    """括号里的 GitHub 名是注释，不是作者名的一部分。"""
    assert I.parse_copyright("Author: Nathan Green (GitHub: mrilikecoding).") == "Nathan Green"


# ---------------------------------------------------------------------------
# Author: 写法（未声明许可的文件里常见）
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("text,want", [
    ("Author: Nathan Green (GitHub: mrilikecoding).", "Nathan Green"),
    ("Author: Jane Doe", "Jane Doe"),
    ("Created by: Some Organization", "Some Organization"),
])
def test_parse_author_line(text, want):
    """未声明许可的文件往往只有 Author: 行，没有 Copyright。

    实测 argument-audit 的 LICENSE.txt 开头是
    "No license is declared ... Author: Nathan Green (GitHub: ...)"。
    只认 Copyright 会把作者漏掉。
    """
    assert I.parse_copyright(text) == want


def test_copyright_takes_priority_over_author_line():
    """两种写法都在时，Copyright 更权威，不能被 Author: 覆盖。"""
    text = ("No license is declared.\nAuthor: Jane Doe\n"
            "Copyright (c) 2026 Acme Corp.\n")
    assert I.parse_copyright(text) == "Acme Corp."


def test_author_line_strips_github_comment():
    """括号里的 GitHub 名是注释，不是作者名的一部分。"""
    assert I.parse_copyright("Author: Nathan Green (GitHub: mrilikecoding).") == "Nathan Green"


# ---------------------------------------------------------------------------
# 浏览器重名下载：SKILL (1).md
# ---------------------------------------------------------------------------
def test_finds_skill_with_dedup_suffix(tmp_path):
    """``SKILL (1).md`` 要能认出来。

    浏览器在目标文件已存在时会加 `` (1)``，纯下载行为、与内容无关。
    不认的后果：用户第二次下载同名文件，工具直接报"没有找到技能包"。
    """
    d = make_dir(tmp_path / "dl", {
        "SKILL (1).md": "---\nname: beamer\n---",
        "LICENSE (1).txt": "MIT License\n\nCopyright (c) 2026 Noi1r\n",
    })
    cands = I.find_skill_candidates(d)
    assert len(cands) == 1, f"没识别出来：{cands}"
    assert cands[0]["name"] == "beamer"


def test_dedup_suffix_lands_at_correct_paths(tmp_path):
    """重名文件要落到标准位置，而不是带着 (1) 进包。"""
    d = make_dir(tmp_path / "dl", {
        "SKILL (1).md": "---\nname: beamer\n---\n见 `references/r.md`\n",
        "r (1).md": "# r",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert "SKILL.md" in mapping, f"落位不对：{list(mapping)}"
    assert mapping["SKILL.md"].name == "SKILL (1).md"
    assert "references/r.md" in mapping, f"引用文件没归位：{list(mapping)}"


@pytest.mark.parametrize("name,want", [
    ("SKILL.md", "SKILL.md"),
    ("SKILL (1).md", "SKILL.md"),
    ("SKILL (12).md", "SKILL.md"),
    ("SKILL_2.md", "SKILL.md"),
    ("SKILL-3.md", "SKILL.md"),
    ("v2-report.md", "v2-report.md"),      # 中间的数字是版本号，不能动
    ("LICENSE (1).txt", "LICENSE.txt"),
])
def test_dedup_base(name, want):
    assert I._dedup_base(name) == want


def test_notice_not_deduped(tmp_path):
    """NOTICE 不能被归一化。

    一个技能可以有多个 NOTICE（各模块自带各自的许可），
    把它们都折成 NOTICE 会互相覆盖——那是合规信息丢失，不是去重。
    """
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: multi\n---",
        "NOTICE": "MIT A", "NOTICE (1)": "MIT B", "NOTICE (2)": "MIT C",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    notices = [k for k in mapping if "NOTICE" in k]
    assert len(notices) == 3, f"NOTICE 数量不对：{notices}"
    assert {mapping[k].name for k in notices} == {"NOTICE", "NOTICE (1)", "NOTICE (2)"}


# ---------------------------------------------------------------------------
# 深层目录：examples/ evals/ tests/
# ---------------------------------------------------------------------------
def test_arbitrary_subdir_refs_keep_prefix(tmp_path):
    """`examples/x.md` 要落到 examples/x.md，不能摊平到 references/。

    早先正则写死 references|assets|scripts 三个前缀，examples/ 匹配不上，
    被当成"未被引用"丢进存疑（实测 bib-search-citation）。
    """
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: deep\n---\n见 `examples/a.md` 与 `evals/b.json`\n",
        "a.md": "# a", "b.json": "{}",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert "examples/a.md" in mapping, list(mapping)
    assert "evals/b.json" in mapping, list(mapping)


def test_deployment_path_not_treated_as_package_path(tmp_path):
    """SKILL.md 里的运行命令含部署路径，不能当包内路径。

    bib-search-citation 的文档写：
        python3 ~/.clawsgo/skills/bib-search-citation/scripts/search_bib.py
    早先版本把整段当成包内路径，文件被塞进
    `.clawsgo/skills/bib-search-citation/scripts/` 下，包结构就废了。
    """
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": ("---\nname: dep\n---\n"
                     "```\npython3 ~/.clawsgo/skills/dep/scripts/s.py\n```\n"
                     "也可 `scripts/s.py`\n"),
        "s.py": "print(1)",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert not any(".clawsgo" in k for k in mapping), f"混进部署路径：{list(mapping)}"
    assert "scripts/s.py" in mapping, list(mapping)


# ---------------------------------------------------------------------------
# .crdownload：下载中断的临时文件
# ---------------------------------------------------------------------------
def test_sniff_crdownload_python(tmp_path):
    """内容完整但没改名的 .crdownload 要认出来。

    下载到 99% 时取消/断网，文件其实完整，名字还停在 `未确认 913778.crdownload`。
    直接忽略就丢掉真正的测试文件。
    """
    p = tmp_path / "未确认 913778.crdownload"
    p.write_text('#!/usr/bin/env python3\n"""Tests for the x helper."""\n\nimport os\n',
                 encoding="utf-8")
    assert I.sniff_crdownload(p) == ".py"


def test_sniff_crdownload_incomplete_python(tmp_path):
    """语法不全的 .crdownload 不能收——那才是真的没下完。"""
    p = tmp_path / "x.crdownload"
    p.write_text("#!/usr/bin/env python3\ndef broken(:\n", encoding="utf-8")
    assert I.sniff_crdownload(p) is None


def test_crdownload_lands_in_tests_with_meaningful_name(tmp_path):
    """恢复的测试文件要有意义的名字，不是 913778.py。"""
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: cr\n---\n见 `scripts/s.py`\n",
        "s.py": "print(1)",
        "未确认 913778.crdownload":
            '#!/usr/bin/env python3\n"""Tests for the bib-search-citation helper scripts."""\n'
            "import os\n",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert any(k == "tests/test_bib_search_citation.py" for k in mapping), list(mapping)


def test_bib_samples_go_to_tests(tmp_path):
    """.bib 测试样本归 tests/：文献库技能的回归样本，作者不会在 SKILL.md 里逐个列。"""
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: bib\n---",
        "broken.bib": "@article{a, title={x}",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert "tests/broken.bib" in mapping, list(mapping)


# ---------------------------------------------------------------------------
# 作者从仓库 URI 提取
# ---------------------------------------------------------------------------
def test_author_from_repo_uri_when_no_license():
    """未声明许可的说明文件里，作者写在仓库 URI 括号中。

    "No LICENSE file in the upstream repository (bahayonghang/academic-writing-skills@1689d44)."
    许可应当留空（不猜），但作者是明确写着的，不该一起丢掉。
    """
    text = ("No LICENSE file in the upstream repository "
            "(bahayonghang/academic-writing-skills@1689d44).\nIts README states:/n"
            "  License: Academic Use Only — Not for commercial use.\n")
    assert I.parse_copyright(text) == "bahayonghang"
    assert I.parse_license_type(text) == "", "未声明许可必须留空"


# ---------------------------------------------------------------------------
# README 目录树：未被 SKILL.md 引用的文件靠它归位
# ---------------------------------------------------------------------------
README_TREE = """---\nname: tree-skill\n---\n不引用任何文件。\n"""
README_MD = ("""# 资源包

```text
tree-skill/
  README.md
  templates/
    profile.yaml
    rubric.json
  drawio/
    arch-template.drawio
```
""")


def test_readme_tree_parsed(tmp_path):
    """README 的目录树要能解析出完整路径。

    SKILL.md 只引用"用得到的"文件，模板库、图模板从不提。
    但 README 的 tree 块是作者亲手写的结构，照它放最准。
    实测 chinese-thesis-workbench：15 个文件 SKILL.md 一个都没提。
    """
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": README_TREE,
        "README.md": README_MD,
        "profile.yaml": "a: 1",
        "rubric.json": "{}",
        "arch-template.drawio": "<xml/>",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, unsure = I.plan_package(cand, d)
    assert "templates/profile.yaml" in mapping, list(mapping)
    assert "templates/rubric.json" in mapping, list(mapping)
    assert "drawio/arch-template.drawio" in mapping, list(mapping)
    assert not unsure, f"不该有存疑：{[f.name for f in unsure]}"


def test_readme_tree_merges_all_blocks(tmp_path):
    """README 里有多个树块时，不能只留项数最多的那一个。

    chinese-thesis-workbench 的 README 有两棵树：资源包树、运行时目录树。
    取"最多"会选错——运行时目录树项数更多，把真正的资源树挤掉（实测）。
    """
    readme = ("""# 说明

```text
pkg/
  templates/
    a.yaml
```

```text
context/
  workflow/
    status.md
    plan.md
    decisions.md
```
""")
    d = make_dir(tmp_path / "dl", {"SKILL.md": "---\nname: multi-tree\n---",
                                   "README.md": readme, "a.yaml": "x: 1"})
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert "templates/a.yaml" in mapping, f"资源树被挤掉了：{list(mapping)}"


def test_readme_tree_puts_root_files_at_root(tmp_path):
    """README 树里列在根层的文件（01-xxx.md）要放在包根，不是 references/。"""
    readme = """# x

```text
pkg/
  README.md
  01-guide.md
  templates/
    t.yaml
```
"""
    d = make_dir(tmp_path / "dl", {"SKILL.md": "---\nname: rootfiles\n---",
                                   "README.md": readme,
                                   "01-guide.md": "# guide", "t.yaml": "a: 1"})
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert "01-guide.md" in mapping, f"根层文件没放根：{list(mapping)}"


# ---------------------------------------------------------------------------
# 部署路径：要截出后缀，而不是整条丢弃
# ---------------------------------------------------------------------------
def test_deployment_path_yields_suffix_ref(tmp_path):
    """`~/.clawsgo/skills/x/scripts/workspace/y.py` 要截出 scripts/workspace/y.py。

    早先整条丢弃，这个脚本谁都认领不到、最后被漏掉
    （实测 chinese-thesis-workbench 的 init_thesis_workspace.py）。
    """
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": ("---\nname: dep2\n---\n"
                     "```\npython3 ~/.clawsgo/skills/dep2/scripts/workspace/y.py .\n```\n"),
        "y.py": "print(1)",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert "scripts/workspace/y.py" in mapping, list(mapping)


# ---------------------------------------------------------------------------
# 按内容认领未被引用的资料
# ---------------------------------------------------------------------------
def test_unreferenced_md_claimed_by_skill_name(tmp_path):
    """正文反复提到技能名的 md，即使未被引用也应归入 references/。"""
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: thesis-kit\n---",
        "gates.md": "Use with thesis-kit before delivery.\nthesis-kit checks gates.",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, unsure = I.plan_package(cand, d)
    assert "references/gates.md" in mapping, list(mapping)


def test_unreferenced_md_claimed_by_topic(tmp_path):
    """通篇不提技能名、但命中两个主题词的，也算本技能。

    reference-selection.md 开头只说 "Chinese undergraduate thesis"，
    一个字没提 chinese-thesis-workbench，但显然是它的规则文件。
    """
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: chinese-thesis-workbench\n---",
        "sel.md": "Use when selecting bibliography entries for a Chinese undergraduate "
                  "thesis. The school thesis template overrides defaults.",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert "references/sel.md" in mapping, list(mapping)


def test_unrelated_md_not_claimed(tmp_path):
    """无关文件不能被硬抢——主题匹配要过阈值。"""
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: chinese-thesis-workbench\n---",
        "other.md": "# 完全无关的另一件事\n讲的是别的东西。",
    })
    cand = I.find_skill_candidates(d)[0]
    _mapping, unsure = I.plan_package(cand, d)
    assert [f.name for f in unsure] == ["other.md"], "无关文件被误认领了"


# ---------------------------------------------------------------------------
# README 目录树：未被 SKILL.md 引用的文件靠它归位
# ---------------------------------------------------------------------------
README_TREE = """---\nname: tree-skill\n---\n不引用任何文件。\n"""
README_MD = ("""# 资源包

```text
tree-skill/
  README.md
  templates/
    profile.yaml
    rubric.json
  drawio/
    arch-template.drawio
```
""")


def test_readme_tree_parsed(tmp_path):
    """README 的目录树要能解析出完整路径。

    SKILL.md 只引用"用得到的"文件，模板库、图模板从不提。
    但 README 的 tree 块是作者亲手写的结构，照它放最准。
    实测 chinese-thesis-workbench：15 个文件 SKILL.md 一个都没提。
    """
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": README_TREE,
        "README.md": README_MD,
        "profile.yaml": "a: 1",
        "rubric.json": "{}",
        "arch-template.drawio": "<xml/>",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, unsure = I.plan_package(cand, d)
    assert "templates/profile.yaml" in mapping, list(mapping)
    assert "templates/rubric.json" in mapping, list(mapping)
    assert "drawio/arch-template.drawio" in mapping, list(mapping)
    assert not unsure, f"不该有存疑：{[f.name for f in unsure]}"


def test_readme_tree_merges_all_blocks(tmp_path):
    """README 里有多个树块时，不能只留项数最多的那一个。

    chinese-thesis-workbench 的 README 有两棵树：资源包树、运行时目录树。
    取"最多"会选错——运行时目录树项数更多，把真正的资源树挤掉（实测）。
    """
    readme = ("""# 说明

```text
pkg/
  templates/
    a.yaml
```

```text
context/
  workflow/
    status.md
    plan.md
    decisions.md
```
""")
    d = make_dir(tmp_path / "dl", {"SKILL.md": "---\nname: multi-tree\n---",
                                   "README.md": readme, "a.yaml": "x: 1"})
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert "templates/a.yaml" in mapping, f"资源树被挤掉了：{list(mapping)}"


def test_readme_tree_puts_root_files_at_root(tmp_path):
    """README 树里列在根层的文件（01-xxx.md）要放在包根，不是 references/。"""
    readme = """# x

```text
pkg/
  README.md
  01-guide.md
  templates/
    t.yaml
```
"""
    d = make_dir(tmp_path / "dl", {"SKILL.md": "---\nname: rootfiles\n---",
                                   "README.md": readme,
                                   "01-guide.md": "# guide", "t.yaml": "a: 1"})
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert "01-guide.md" in mapping, f"根层文件没放根：{list(mapping)}"


# ---------------------------------------------------------------------------
# 部署路径：要截出后缀，而不是整条丢弃
# ---------------------------------------------------------------------------
def test_deployment_path_yields_suffix_ref(tmp_path):
    """`~/.clawsgo/skills/x/scripts/workspace/y.py` 要截出 scripts/workspace/y.py。

    早先整条丢弃，这个脚本谁都认领不到、最后被漏掉
    （实测 chinese-thesis-workbench 的 init_thesis_workspace.py）。
    """
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": ("---\nname: dep2\n---\n"
                     "```\npython3 ~/.clawsgo/skills/dep2/scripts/workspace/y.py .\n```\n"),
        "y.py": "print(1)",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert "scripts/workspace/y.py" in mapping, list(mapping)


# ---------------------------------------------------------------------------
# 按内容认领未被引用的资料
# ---------------------------------------------------------------------------
def test_unreferenced_md_claimed_by_skill_name(tmp_path):
    """正文反复提到技能名的 md，即使未被引用也应归入 references/。"""
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: thesis-kit\n---",
        "gates.md": "Use with thesis-kit before delivery.\nthesis-kit checks gates.",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, unsure = I.plan_package(cand, d)
    assert "references/gates.md" in mapping, list(mapping)


def test_unreferenced_md_claimed_by_topic(tmp_path):
    """通篇不提技能名、但命中两个主题词的，也算本技能。

    reference-selection.md 开头只说 "Chinese undergraduate thesis"，
    一个字没提 chinese-thesis-workbench，但显然是它的规则文件。
    """
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: chinese-thesis-workbench\n---",
        "sel.md": "Use when selecting bibliography entries for a Chinese undergraduate "
                  "thesis. The school thesis template overrides defaults.",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert "references/sel.md" in mapping, list(mapping)


def test_unrelated_md_not_claimed(tmp_path):
    """无关文件不能被硬抢——主题匹配要过阈值。"""
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: chinese-thesis-workbench\n---",
        "other.md": "# 完全无关的另一件事\n讲的是别的东西。",
    })
    cand = I.find_skill_candidates(d)[0]
    _mapping, unsure = I.plan_package(cand, d)
    assert [f.name for f in unsure] == ["other.md"], "无关文件被误认领了"


# ---------------------------------------------------------------------------
# 同名不同内容：不能静默"跳过"并假装装好了
# ---------------------------------------------------------------------------
def test_same_content_detects_identical(tmp_path, monkeypatch):
    """内容一致时返回 True（真正重复入库才可跳过）。"""
    lib = tmp_path / "skills" / "dup"
    (lib).mkdir(parents=True)
    (lib / "SKILL.md").write_text("---\nname: dup\n---", encoding="utf-8")
    monkeypatch.setattr(I, "__file__", str(tmp_path / "scripts" / "ingest_skill.py"))
    (tmp_path / "scripts").mkdir()
    src = tmp_path / "src.md"
    src.write_text("---\nname: dup\n---", encoding="utf-8")
    assert I._same_content("dup", "dup", {"SKILL.md": src}) is True


def test_same_content_detects_different(tmp_path, monkeypatch):
    """同名但内容不同时必须返回 False。

    实测 citation-management：库里那份 34 KB（11/23 装的），用户新下的这份 15 KB，
    早先被静默"跳过"、界面还显示 ✓ 已通过审核，然后源文件被 --clean 删掉。
    用户以为装上了，其实一行新代码都没进库。
    """
    lib = tmp_path / "skills" / "dup"
    lib.mkdir(parents=True)
    (lib / "SKILL.md").write_text("---\nname: dup\n# 旧版 34KB\n---", encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    monkeypatch.setattr(I, "__file__", str(tmp_path / "scripts" / "ingest_skill.py"))
    src = tmp_path / "src.md"
    src.write_text("---\nname: dup\n# 新版 15KB\n---", encoding="utf-8")
    assert I._same_content("dup", "dup", {"SKILL.md": src}) is False


def test_same_content_missing_lib_dir(tmp_path, monkeypatch):
    """库里找不到目录 → False。宁可报冲突，也不要当"已装好"。"""
    (tmp_path / "scripts").mkdir()
    monkeypatch.setattr(I, "__file__", str(tmp_path / "scripts" / "ingest_skill.py"))
    src = tmp_path / "x.md"
    src.write_text("x", encoding="utf-8")
    assert I._same_content("nope", "nope", {"SKILL.md": src}) is False


def test_same_content_ignores_platform_openai_yaml(tmp_path, monkeypatch):
    """平台的 openai.yaml 不算差异——那份是入库时补的，库里可能没有。"""
    lib = tmp_path / "skills" / "dup"
    lib.mkdir(parents=True)
    (lib / "SKILL.md").write_text("x", encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    monkeypatch.setattr(I, "__file__", str(tmp_path / "scripts" / "ingest_skill.py"))
    src = tmp_path / "src.md"
    src.write_text("x", encoding="utf-8")
    oai = tmp_path / "openai.yaml"
    oai.write_text("interface: {}", encoding="utf-8")
    assert I._same_content("dup", "dup", {"SKILL.md": src, "openai.yaml": oai}) is True


# ---------------------------------------------------------------------------
# 同名不同内容：不能静默"跳过"并假装装好了
# ---------------------------------------------------------------------------
def test_same_content_detects_identical(tmp_path, monkeypatch):
    """内容一致时返回 True（真正重复入库才可跳过）。"""
    lib = tmp_path / "skills" / "dup"
    (lib).mkdir(parents=True)
    (lib / "SKILL.md").write_text("---\nname: dup\n---", encoding="utf-8")
    monkeypatch.setattr(I, "__file__", str(tmp_path / "scripts" / "ingest_skill.py"))
    (tmp_path / "scripts").mkdir()
    src = tmp_path / "src.md"
    src.write_text("---\nname: dup\n---", encoding="utf-8")
    assert I._same_content("dup", "dup", {"SKILL.md": src}) is True


def test_same_content_detects_different(tmp_path, monkeypatch):
    """同名但内容不同时必须返回 False。

    实测 citation-management：库里那份 34 KB（11/23 装的），用户新下的这份 15 KB，
    早先被静默"跳过"、界面还显示 ✓ 已通过审核，然后源文件被 --clean 删掉。
    用户以为装上了，其实一行新代码都没进库。
    """
    lib = tmp_path / "skills" / "dup"
    lib.mkdir(parents=True)
    (lib / "SKILL.md").write_text("---\nname: dup\n# 旧版 34KB\n---", encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    monkeypatch.setattr(I, "__file__", str(tmp_path / "scripts" / "ingest_skill.py"))
    src = tmp_path / "src.md"
    src.write_text("---\nname: dup\n# 新版 15KB\n---", encoding="utf-8")
    assert I._same_content("dup", "dup", {"SKILL.md": src}) is False


def test_same_content_missing_lib_dir(tmp_path, monkeypatch):
    """库里找不到目录 → False。宁可报冲突，也不要当"已装好"。"""
    (tmp_path / "scripts").mkdir()
    monkeypatch.setattr(I, "__file__", str(tmp_path / "scripts" / "ingest_skill.py"))
    src = tmp_path / "x.md"
    src.write_text("x", encoding="utf-8")
    assert I._same_content("nope", "nope", {"SKILL.md": src}) is False


def test_same_content_ignores_platform_openai_yaml(tmp_path, monkeypatch):
    """平台的 openai.yaml 不算差异——那份是入库时补的，库里可能没有。"""
    lib = tmp_path / "skills" / "dup"
    lib.mkdir(parents=True)
    (lib / "SKILL.md").write_text("x", encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    monkeypatch.setattr(I, "__file__", str(tmp_path / "scripts" / "ingest_skill.py"))
    src = tmp_path / "src.md"
    src.write_text("x", encoding="utf-8")
    oai = tmp_path / "openai.yaml"
    oai.write_text("interface: {}", encoding="utf-8")
    assert I._same_content("dup", "dup", {"SKILL.md": src, "openai.yaml": oai}) is True


# ---------------------------------------------------------------------------
# 根目录脚本：技能名后直接跟文件名
# ---------------------------------------------------------------------------
def test_root_level_script_from_deploy_path(tmp_path):
    """`~/.clawsgo/skills/x/render.py` → 包根 render.py。

    有些技能只有一个根级脚本，不走 scripts/ 子目录
    （clawsgo-figure 就是如此）。早先部署路径截不到 PACKAGE_DIRS 就整条丢掉，
    结果这个技能只剩 SKILL.md 一个文件。
    """
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": ("---\nname: clawsgo-figure\n---\n"
                     "```\npython3 ~/.clawsgo/skills/clawsgo-figure/render.py demo.figure\n```\n"),
        "render.py": "#!/usr/bin/env python3\n",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert "render.py" in mapping, f"根级脚本没归位：{list(mapping)}"


def test_bare_filename_allowed_at_root(tmp_path):
    """不带目录的裸文件名按包根处理，不能被"必须是已知目录"的检查挡掉。"""
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: bare\n---\n见 `helper.py`\n",
        "helper.py": "print(1)",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert "helper.py" in mapping, list(mapping)


def test_deploy_path_of_other_skill_still_ignored(tmp_path):
    """提到了**别的**技能名，仍不能当包内路径。

    这条防"为修 A 而放开过头"：clawsgo-figure 里如果出现
    `~/.clawsgo/skills/other-skill/x.py`，那个 x.py 不属于本包。
    """
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": ("---\nname: mine\n---\n"
                     "```\npython3 ~/.clawsgo/skills/other-skill/x.py\n```\n"),
        "x.py": "print(1)",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert "x.py" not in mapping, f"别的技能的脚本被误收：{list(mapping)}"


# ---------------------------------------------------------------------------
# 根目录脚本：技能名后直接跟文件名
# ---------------------------------------------------------------------------
def test_root_level_script_from_deploy_path(tmp_path):
    """`~/.clawsgo/skills/x/render.py` → 包根 render.py。

    有些技能只有一个根级脚本，不走 scripts/ 子目录
    （clawsgo-figure 就是如此）。早先部署路径截不到 PACKAGE_DIRS 就整条丢掉，
    结果这个技能只剩 SKILL.md 一个文件。
    """
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": ("---\nname: clawsgo-figure\n---\n"
                     "```\npython3 ~/.clawsgo/skills/clawsgo-figure/render.py demo.figure\n```\n"),
        "render.py": "#!/usr/bin/env python3\n",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert "render.py" in mapping, f"根级脚本没归位：{list(mapping)}"


def test_bare_filename_allowed_at_root(tmp_path):
    """不带目录的裸文件名按包根处理，不能被"必须是已知目录"的检查挡掉。"""
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: bare\n---\n见 `helper.py`\n",
        "helper.py": "print(1)",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert "helper.py" in mapping, list(mapping)


def test_deploy_path_of_other_skill_still_ignored(tmp_path):
    """提到了**别的**技能名，仍不能当包内路径。

    这条防"为修 A 而放开过头"：clawsgo-figure 里如果出现
    `~/.clawsgo/skills/other-skill/x.py`，那个 x.py 不属于本包。
    """
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": ("---\nname: mine\n---\n"
                     "```\npython3 ~/.clawsgo/skills/other-skill/x.py\n```\n"),
        "x.py": "print(1)",
    })
    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d)
    assert "x.py" not in mapping, f"别的技能的脚本被误收：{list(mapping)}"


# ---------------------------------------------------------------------------
# --layout：以上游目录树为准
# ---------------------------------------------------------------------------
def test_layout_overrides_reference_guess(tmp_path):
    """布局是权威依据，能覆盖靠引用猜出来的位置。

    cover-letter 的 SKILL.md 里 `presubmission_check.py` 是裸文件名，
    被"裸名按包根"规则放到了根；上游结构说它在 scripts/。
    若不覆盖，包里会同时出现包根副本和 scripts/ 副本。
    """
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: lay\n---\n见 presubmission_check.py\n",
        "presubmission_check.py": "print(1)",
    })
    up = tmp_path / "up"
    (up / "scripts").mkdir(parents=True)
    (up / "scripts" / "presubmission_check.py").write_text("print(1)", encoding="utf-8")

    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d, up)
    assert "scripts/presubmission_check.py" in mapping, list(mapping)
    assert "presubmission_check.py" not in mapping, "包根多出一份副本"


def test_layout_places_unreferenced_files(tmp_path):
    """SKILL.md 完全没提的文件，靠布局也能正确归位。

    实测 cover-letter：49 个文件里 SKILL.md 只提了 10 个，
    templates/ 的 10 个期刊模板被全塞进 references/。
    """
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: lay2\n---\n什么也不引用\n",
        "nature.md": "# nature", "acm.md": "# acm", "prompt.md": "# p",
    })
    up = tmp_path / "up"
    (up / "templates").mkdir(parents=True)
    (up / "examples").mkdir(parents=True)
    (up / "templates" / "nature.md").write_text("# nature", encoding="utf-8")
    (up / "templates" / "acm.md").write_text("# acm", encoding="utf-8")
    (up / "examples" / "prompt.md").write_text("# p", encoding="utf-8")

    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d, up)
    assert "templates/nature.md" in mapping, list(mapping)
    assert "templates/acm.md" in mapping, list(mapping)
    assert "examples/prompt.md" in mapping, list(mapping)


def test_layout_handles_nested_dirs(tmp_path):
    """三层嵌套目录（evals/fixtures/multifile/sections/）要能还原。"""
    d = make_dir(tmp_path / "dl", {
        "SKILL.md": "---\nname: lay3\n---",
        "abstract.tex": "x",
    })
    up = tmp_path / "up"
    deep = up / "evals" / "fixtures" / "multifile" / "sections"
    deep.mkdir(parents=True)
    (deep / "abstract.tex").write_text("x", encoding="utf-8")

    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d, up)
    assert "evals/fixtures/multifile/sections/abstract.tex" in mapping, list(mapping)


def test_layout_missing_files_are_ignored(tmp_path):
    """布局里有、下载夹里没有的文件，跳过即可，不能报错。"""
    d = make_dir(tmp_path / "dl", {"SKILL.md": "---\nname: lay4\n---", "a.md": "x"})
    up = tmp_path / "up"
    (up / "templates").mkdir(parents=True)
    (up / "templates" / "a.md").write_text("x", encoding="utf-8")
    (up / "templates" / "absent.md").write_text("y", encoding="utf-8")

    cand = I.find_skill_candidates(d)[0]
    mapping, _ = I.plan_package(cand, d, up)
    assert "templates/a.md" in mapping
    assert "templates/absent.md" not in mapping
