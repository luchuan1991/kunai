"""一键生成规范三线表：把 Result 里的任意表直接导成 Word / HTML / CSV。

三线表规范（GB/T 与国内期刊通用）
--------------------------------
* 只有三条横线：顶线（1.5 pt）、表头下线（0.75 pt）、底线（1.5 pt），无竖线
* 表题在表上方，表注在表下方；表注交代缩略语、检验方法、P 值记号
* 数字对齐：同一列小数点对齐，P 值保留 3 位（<0.001 直书）

为什么不依赖 python-docx
------------------------
医院内网装机时 python-docx 常因 lxml 编译失败装不上。三线表只需要极小一部分 OOXML，
本模块自带写出器（:mod:`kunai_std.stats._docx_table`），产物 Word 直接可开、可续排。
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from ..core.config import RunContext, load
from ..core.result import Result
from ._docx_table import write_docx_table

FORMATS = ("docx", "html", "csv")

_CSS = """
body{font-family:"Times New Roman","宋体",serif;font-size:10.5pt;}
table.three-line{border-collapse:collapse;margin:8px 0;}
table.three-line th,table.three-line td{padding:3px 8px;text-align:center;}
table.three-line thead th{border-top:1.5pt solid #000;border-bottom:0.75pt solid #000;}
table.three-line tbody tr:last-child td{border-bottom:1.5pt solid #000;}
table.three-line td:first-child,table.three-line th:first-child{text-align:left;}
caption{caption-side:top;text-align:left;font-weight:bold;padding-bottom:4px;}
.note{font-size:9pt;text-align:left;color:#333;}
"""


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    """把 NaN 置空、浮点统一 4 位、列名去空白，避免 Word 里出现 nan。"""
    out = df.copy()
    out.columns = [str(c).strip() for c in out.columns]
    for c in out.columns:
        if pd.api.types.is_float_dtype(out[c]):
            out[c] = out[c].map(lambda v: "" if pd.isna(v) else f"{v:.4g}")
        elif out[c].dtype == object:
            out[c] = out[c].map(lambda v: "" if v is None or (isinstance(v, float) and pd.isna(v)) else v)
    return out.fillna("")


def _runs_root() -> Path:
    """运行记录根目录。三线表要能"接着上一条结果"排版，而不是让用户重传一张统计表。"""
    return Path(load().out_dir) / "runs"


def _load_run_table(run_ref: str, table_key: str | None) -> tuple[pd.DataFrame, str]:
    """从已有运行记录里取一张表（默认优先 table1.csv）。

    ``run_ref`` 支持三种写法：完整目录、run_id、run_id 前缀（唯一匹配时）。
    """
    p = Path(run_ref)
    if not p.is_dir():
        root = _runs_root()
        cand = root / run_ref
        if cand.is_dir():
            p = cand
        else:
            hits = sorted(d for d in root.glob(f"{run_ref}*") if d.is_dir())
            if len(hits) != 1:
                raise FileNotFoundError(
                    f"找不到运行记录 {run_ref}（匹配到 {len(hits)} 条）；请填完整 run_id")
            p = hits[0]
    tables = p / "tables"
    if not tables.is_dir():
        raise FileNotFoundError(f"{p.name} 下没有 tables/，这条运行没有可排版的表")
    files = sorted(tables.glob("*.csv"))
    if not files:
        raise FileNotFoundError(f"{p.name}/tables 里没有 CSV")
    if table_key:
        want = table_key if table_key.endswith(".csv") else f"{table_key}.csv"
        target = tables / want
        if not target.exists():
            raise FileNotFoundError(f"没有 {want}，可选：{[f.stem for f in files]}")
        f = target
    else:
        prefer = [f for f in files if f.stem == "table1"] or files
        f = prefer[0]
    return pd.read_csv(f, encoding="utf-8-sig"), f.stem


def three_line_table(
    data: Result | pd.DataFrame | None = None,
    title: str | None = None,
    note: str | None = None,
    run: RunContext | None = None,
    table_key: str | None = None,
    basename: str | None = None,
    formats: tuple[str, ...] = FORMATS,
    font_size_pt: float = 10.5,
    out_dir: str | Path | None = None,
    from_run: str | None = None,
) -> Result:
    """把一张表导出为三线表文件（默认 .docx + .html + .csv 三份）。

    参数
    ----
    data
        ``Result``（取其中一张表）或直接给 ``DataFrame``。
    table_key
        ``data`` 是 Result 时指定取哪张表；默认第一张。
    basename
        输出文件名（不含扩展名），默认用表名。
    out_dir
        指定输出目录；默认落在本次 run 的 ``tables/`` 下。
    """
    if data is None:
        if not from_run:
            raise ValueError("要么上传一张表，要么用 from_run 指定一条运行记录")
        df, used = _load_run_table(from_run, table_key)
        title = title or f"表 {used}"
        basename = basename or f"三线表_{used}"
    elif isinstance(data, Result):
        if not data.tables:
            raise ValueError("该 Result 没有任何表可导出")
        key = table_key or next(iter(data.tables))
        if key not in data.tables:
            raise KeyError(f"表 {key} 不存在，可选：{list(data.tables)}")
        df = data.tables[key]
        title = title or f"表 {key}"
        run = run or data.run
        basename = basename or f"三线表_{key}"
    else:
        df = data
        basename = basename or "三线表"

    clean = _clean(df)
    res = Result.create("规范三线表", run, rows=int(clean.shape[0]), cols=int(clean.shape[1]))

    target = Path(out_dir) if out_dir else res.run.tables_dir
    target.mkdir(parents=True, exist_ok=True)
    stem = basename.replace("/", "_").replace("\\", "_")
    written: list[str] = []

    if "docx" in formats:
        p = write_docx_table(
            target / f"{stem}.docx",
            [list(clean.columns)] + clean.astype(str).values.tolist(),
            title=title, note=note, font_size_pt=font_size_pt,
        )
        written.append(str(p))

    if "html" in formats:
        head = "".join(f"<th>{c}</th>" for c in clean.columns)
        body = "".join(
            "<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>"
            for row in clean.astype(str).values.tolist()
        )
        caption = f"<caption>{title}</caption>" if title else ""
        note_html = f'<p class="note">{note}</p>' if note else ""
        html = (
            "<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'>"
            f"<style>{_CSS}</style></head><body>"
            f"<table class='three-line'>{caption}<thead><tr>{head}</tr></thead>"
            f"<tbody>{body}</tbody></table>{note_html}</body></html>"
        )
        p = target / f"{stem}.html"
        p.write_text(html, encoding="utf-8")
        written.append(str(p))

    if "csv" in formats:
        p = target / f"{stem}.csv"
        clean.to_csv(p, index=False, encoding="utf-8-sig")
        written.append(str(p))

    res.add_table("three_line", clean)
    res.add_metric("files", written)
    res.add_text(
        "三线表已导出：" + "、".join(Path(w).suffix.lstrip(".").upper() for w in written)
        + "；顶线/底线 1.5 pt、表头线 0.75 pt、无竖线。"
    )
    if note:
        res.add_text(f"表注：{note}")
    res.save()
    return res
