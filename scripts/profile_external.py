"""探查外部数据源（默认 D:/kunai_data）的表结构，供接入配置用。
（路径可用环境变量 KUNAI_EXTERNAL_DATA 覆盖，不绑定具体盘符）

只输出「文件名 / 形状 / 列名 / 类型分布 / 缺失率」，**不打印任何单元格取值**，
避免患者信息进入日志。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd


def profile(path: Path, nrows: int = 3000) -> dict:
    try:
        df = pd.read_csv(path, nrows=nrows)
    except Exception as exc:  # noqa: BLE001
        return {"file": path.name, "error": f"{type(exc).__name__}: {str(exc)[:120]}"}
    num = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    cat = [c for c in df.columns if c not in num]
    return {
        "file": path.name,
        "rows": int(len(df)),
        "cols": int(df.shape[1]),
        "columns": [str(c) for c in df.columns],
        "numeric": [str(c) for c in num],
        "categorical": [str(c) for c in cat],
        "missing_pct": round(float(df.isna().mean().mean()) * 100, 1),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="D:/kunai_data")
    ap.add_argument("--out", default="D:/kunai/_data/external_profile.json")
    args = ap.parse_args()

    root = Path(args.root)
    files = sorted(p for p in root.rglob("*.csv")
                   if "_outputs" not in p.parts and p.stat().st_size < 200 * 1024 * 1024)
    rows = [profile(p) for p in files]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"{len(rows)} 个 CSV")
    for r in rows:
        if r.get("error"):
            print(f"  {r['file']:<36} ERR {r['error']}")
            continue
        print(f"  {r['file']:<36} {r['rows']:>6}×{r['cols']:<3} 缺失 {r['missing_pct']:>5}% "
              f"数值{len(r['numeric'])} 分类{len(r['categorical'])}")
        print(f"      {r['columns'][:12]}")
    print(f"\n写出 {out}")


if __name__ == "__main__":
    main()
