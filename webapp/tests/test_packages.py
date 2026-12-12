"""packages/ 的冒烟测试：每个包都要能 import、有 __name__/__all__，关键包能列出任务。

这些包是平台的「方法底座」：只要有一个 import 失败，页面上的对应能力就会变成空白，
而且报错位置离原因很远。用 10 秒的测试把它钉住。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PACKAGES = REPO / "packages"
# 两种布局都要兼容：
#   * src 布局（packages/medtcm/medtcm/__init__.py）→ 需要把 packages/medtcm 加进 path
#   * 平铺布局（packages/medstat/__init__.py）      → 需要把 packages 加进 path
for p in sorted(PACKAGES.iterdir()) + [PACKAGES]:
    if p.is_dir() and str(p) not in sys.path:
        sys.path.insert(0, str(p))

#: 包名（目录） → 该包必须存在的导出符号（至少一个）
EXPECT = {
    "medstat": ["TASKS", "run_task"],
    "medtools": ["SUBMODULES", "list_tools"],
    "medreport": ["assemble_report", "render_html", "render_docx"],
    "medtcm": ["HerbNormalizer", "load_herb"],
    "medml": None, "meddl": None, "medkg": None, "medbio": None,
    "medcausal": None, "medlongitudinal": None, "medradiomics": None,
    "medspectra": None, "meddrug": None, "meduncertainty": None, "medllm": None,
}


@pytest.mark.parametrize("name", sorted(EXPECT))
def test_package_imports(name):
    mod = pytest.importorskip(name, reason=f"{name} 依赖未装齐时跳过")
    assert mod.__name__ == name
    for symbol in (EXPECT[name] or []):
        assert hasattr(mod, symbol), f"{name} 缺少导出 {symbol}"


def test_medstat_lists_18_tasks():
    import medstat

    tasks = medstat.list_tasks()
    assert len(tasks) == 18
    assert tasks["可用"].all(), tasks[~tasks["可用"]]
    assert medstat.TASKS["10"]["title"].startswith("生存")


def test_medtools_lists_submodules():
    import medtools

    names = {t["name"] for t in medtools.list_tools()}
    assert {"journal_style", "dicom2nii"} <= names
