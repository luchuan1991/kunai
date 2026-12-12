"""读表入口一致性：列名探测与跑分析必须"看到同一张表"。

真实场景里医生上传的表通常是：Excel 导出（UTF-8 带 BOM 或 GB18030）、
列名带空格、缺失用 ``-``/``无``/``NA`` 混着写。平台有两处会读这张表：

* 前端选列时走 ``/api/harness/profile``（``app/api/harness._read_table``）；
* 真正跑统计时走驱动 ``kunai_std.cap_driver._load_df``。

两者一旦各用一套编码与清洗规则，就会出现"这里能选到这一列、跑起来说列不存在"。
本测试锁死"两条路读出来完全一样"，并覆盖编码与缺失记号。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

WEBAPP = Path(__file__).resolve().parents[1]
REPO = WEBAPP.parent
sys.path.insert(0, str(WEBAPP))
sys.path.insert(0, str(REPO))

RAW = " 年龄 , 性别 ,C反应蛋白\n50,男,-\n60,女,无\n55,男,3.2\n"


@pytest.mark.parametrize("enc", ["utf-8-sig", "utf-8", "gbk", "gb18030"])
def test_encodings_read_the_same(tmp_path, enc):
    from kunai_std.core.io import read_table

    p = tmp_path / f"d_{enc}.csv"
    p.write_bytes(RAW.encode(enc))
    df = read_table(p)
    assert list(df.columns) == ["年龄", "性别", "C反应蛋白"], f"{enc} 下列名没去掉两端空格"
    assert df["年龄"].tolist() == [50, 60, 55]


def test_missing_tokens_are_normalized(tmp_path):
    from kunai_std.core.io import read_table

    p = tmp_path / "miss.csv"
    p.write_text("a,b,c,d\n1,NA,无,-\n2,,未知,0\n", encoding="utf-8")
    df = read_table(p)
    assert df["b"].isna().sum() == 2
    assert df["c"].isna().sum() >= 1
    assert df["d"].isna().sum() == 1


def test_both_entry_points_agree(tmp_path):
    """profile 侧与 driver 侧的列名/取值必须逐一对齐。"""
    from app.api.harness import _read_table
    from kunai_std.cap_driver import _load_df

    p = tmp_path / "dirty.csv"
    p.write_bytes(RAW.encode("gb18030"))

    a, b = _load_df(str(p)), _read_table(str(p))
    assert list(a.columns) == list(b.columns)
    assert a.shape == b.shape
    assert a["C反应蛋白"].isna().sum() == b["C反应蛋白"].isna().sum() == 2


def test_xlsx_readable(tmp_path):
    from kunai_std.core.io import read_table

    p = tmp_path / "t.xlsx"
    pd.DataFrame({"年龄": [50, 60], "性别": ["男", "女"]}).to_excel(p, index=False)
    df = read_table(p)
    assert list(df.columns) == ["年龄", "性别"] and len(df) == 2


def test_missing_file_message(tmp_path):
    from kunai_std.core.io import read_table

    with pytest.raises(FileNotFoundError) as exc:
        read_table(tmp_path / "nope.csv")
    assert "不存在" in str(exc.value)
