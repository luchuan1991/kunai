"""方案模板落盘：建方案时把「方案说明.md」一并写进方案目录。

不测前端渲染（那是 jsdom 冒烟的事），只盯两件事：
1) files 参数能落盘、能被 get_project 读回；
2) 文件名做白名单，别让人借这个参数往任意路径写文件。
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from kunai_std.solutions import workspace  # noqa: E402

NAME = 'tpl_test_omics_cluster'


@pytest.fixture()
def project():
    d = workspace.SOLUTIONS / NAME
    if d.exists():
        shutil.rmtree(d)
    yield NAME
    shutil.rmtree(d, ignore_errors=True)
    reg = workspace._load_registry()
    reg.pop(NAME, None)
    workspace._save_registry(reg)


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
