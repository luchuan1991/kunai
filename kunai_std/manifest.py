"""统一的「结果 → 前端 manifest」转换。

gaps_driver 与 cap_driver 都要把 Result 变成前端能直接渲染的结构，两份实现一定会漂。
这里收口成一份，字段如下（前端按这个契约渲染）：

::

    {
      "ok": true, "name": "生存分析", "line": "stats",
      "run_id": "...", "run_dir": "...", "elapsed": 1.23,
      "metrics": {...},                       # 关键指标（float 保留 4 位）
      "tables": {"表名": {rows, cols, columns, preview, csv}},
      "figures": [{name, rel, kb, svg}],
      "text": [...], "warnings": [...],
      "value": "非 Result 返回值的字符串形式"   # 可选
    }
"""
from __future__ import annotations

import json
from pathlib import Path


def result_manifest(res, name: str = "", line: str = "", elapsed: float = 0.0,
                    params: dict | None = None) -> dict:
    tables = {}
    for tname, df in res.tables.items():
        tables[tname] = {
            "rows": int(df.shape[0]),
            "cols": int(df.shape[1]),
            "columns": [str(c) for c in df.columns],
            "preview": json.loads(df.head(8).to_json(orient="records", force_ascii=False)),
            "csv": f"tables/{tname}.csv",
        }
    figures = []
    for p in res.figures:
        try:
            figures.append({"name": p.name, "rel": f"figures/{p.name}",
                            "kb": round(p.stat().st_size / 1024, 1)})
            if p.suffix.lower() == ".png":
                figures[-1]["svg"] = p.with_suffix(".svg").is_file()
        except OSError:
            figures.append({"name": p.name, "rel": f"figures/{p.name}", "kb": None})
    return {
        "ok": True,
        "name": name or res.name,
        "line": line,
        "run_id": res.run.run_id,
        "run_dir": str(res.run.dir),
        "elapsed": round(elapsed, 2),
        "params": params or {},
        "metrics": {str(k): (round(v, 4) if isinstance(v, float) else v)
                    for k, v in res.metrics.items()},
        "tables": tables,
        "figures": figures,
        "text": list(res.text),
        "warnings": list(res.warnings),
    }


def value_manifest(value, name: str = "", line: str = "", elapsed: float = 0.0,
                   params: dict | None = None) -> dict:
    """非 Result 返回（DataFrame/dict/标量）也要能显示，别让前端白屏。"""
    import pandas as pd

    if isinstance(value, pd.DataFrame):
        # 这里必须是 .core（同包），写成 ..core 会越过顶层包：
        # 凡返回裸 DataFrame 的命令（如 agent skills）都会 ImportError
        from .core.result import Result

        res = Result.create(name or "结果")
        res.add_table("结果", value)
        # 裸 DataFrame 原来没有任何指标，网页上显示「无指标」，看着像没跑出东西。
        # 这几个是通用可读摘要（富集表还会有显著条数），对任何表都成立。
        res.add_metric("行数", int(value.shape[0]))
        res.add_metric("列数", int(value.shape[1]))
        for col in ("fdr", "q", "padj", "FDR", "adj.P.Val"):
            if col in value.columns:
                v = pd.to_numeric(value[col], errors="coerce")
                res.add_metric(f"{col} < 0.05 条数", int((v < 0.05).sum()))
                break
        for col in ("term", "pathway", "通路", "name"):
            if col in value.columns and len(value):
                res.add_text(f"共 {len(value)} 条结果；首行为「{value[col].iloc[0]}」。")
                break
        return result_manifest(res, name=name, line=line, elapsed=elapsed, params=params)
    if isinstance(value, dict):
        # 直接把 dict 塞进 metrics 会让整条预测向量摊在指标卡上：
        # 融合命令返回 {"weights": DataFrame, "fused_ref": 540 维数组, ...}，
        # 前端只能把它渲染成 540 个数字连成的字符串。这里按类型分流：
        # DataFrame → 表；一维/二维数组 → 只留条数、均值与前几个值；
        # 标量 → 指标；嵌套 dict 逐层展开。
        import numpy as np

        from .core.result import Result

        res = Result.create(name or "结果")
        for key, v in value.items():
            if v is None:                      # 拆分里没启用的那一份（如 val=0）不占位
                continue
            if isinstance(v, pd.DataFrame):
                if v.empty:
                    continue
                res.add_table(str(key), v)
                res.add_metric(f"{key}（行数）", int(len(v)))
            elif isinstance(v, pd.Series):
                res.add_table(str(key), v.to_frame("值"))
            elif isinstance(v, dict):
                scalars = {k2: v2 for k2, v2 in v.items()
                           if isinstance(v2, (int, float, str, bool, np.integer, np.floating))}
                if scalars:
                    res.add_table(str(key), pd.DataFrame(
                        [{"项目": k2, "取值": v2} for k2, v2 in scalars.items()]))
                else:
                    res.add_metric(f"{key}（键数）", len(v))
            elif isinstance(v, (list, tuple, np.ndarray)):
                arr = np.asarray(v)
                if arr.dtype.kind in "ifu" and arr.size:
                    flat = arr.ravel()
                    res.add_metric(f"{key}（个数）", int(flat.size))
                    res.add_metric(f"{key} 均值", round(float(np.nanmean(flat)), 4))
                    preview = np.round(flat[:10], 4).tolist()
                    res.add_text(f"{key} 前 {len(preview)} 个值：{preview}")
                else:
                    res.add_metric(f"{key}（个数）", int(len(v)))
            else:
                res.add_metric(str(key), v)
        return result_manifest(res, name=name, line=line, elapsed=elapsed, params=params)
    # 对象列表（如即插即用模块清单返回 list[PnpSpec]）原来一路落到最下面的
    # str() 分支，网页上只显示一行被截断的字符串——清单类命令等于没用
    if isinstance(value, (list, tuple)) and value:
        import dataclasses

        first = value[0]
        if isinstance(first, dict) or dataclasses.is_dataclass(first):
            rows = [dataclasses.asdict(x) if dataclasses.is_dataclass(x) else dict(x)
                    for x in value]
            return value_manifest(pd.DataFrame(rows), name=name, line=line,
                                  elapsed=elapsed, params=params)
    return {"ok": True, "name": name, "line": line, "elapsed": round(elapsed, 2),
            "params": params or {}, "metrics": {"返回值": str(value)[:500]},
            "tables": {}, "figures": [], "text": [], "warnings": []}


def write_manifest(payload: dict, path: str | Path | None) -> None:
    if not path:
        return
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
