"""临床统计 84 条命令的全量验收：真实示例数据 → 指标 / 表 / 图。

用法::

    python scripts/stats_smoke.py                # 全跑
    python scripts/stats_smoke.py --only table1,survival,km
    python scripts/stats_smoke.py --out _data/stats_smoke

产出
----
* ``_data/stats_smoke/runs/``      每条命令自己的 run 目录（metrics.json / tables / figures）
* ``_data/stats_smoke/figures/``   汇总的图（按 <编号>_<序号>.png 命名，便于翻看）
* ``_data/stats_smoke/report.csv`` 逐条结果（状态 / 耗时 / 表数 / 图数 / 指标数 / 错误）
* ``_data/stats_smoke/summary.md`` 人读版汇总
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "_data" / "stats_smoke"

# 必须在 import kunai_std 之前设：config 在导入时读环境
os.environ.setdefault("KUNAI_DATA_DIR", str(ROOT / "_data"))
os.environ.setdefault("KUNAI_OUT_DIR", str(OUT / "runs"))
os.environ.setdefault("KUNAI_PROGRESS", "0")

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

import stats_smoke_cases as CASES  # noqa: E402


def _resolve_data(case: dict, data: dict[str, pd.DataFrame]) -> tuple[list, dict]:
    """把 case 的 data / prep 解析成函数实参。"""
    from kunai_std.core.registry import find_entry

    kwargs: dict = dict(case["kw"])

    if case.get("prep"):
        kwargs.update(CASES.PREPS[case["prep"]]())

    tag = case.get("data")
    if tag is None:
        return [], kwargs
    if tag == "GBD_PATH":
        p = OUT / "gbd_demo.csv"
        p.parent.mkdir(parents=True, exist_ok=True)
        CASES.build_gbd_table().to_csv(p, index=False, encoding="utf-8-sig")
        return [str(p)], kwargs
    if tag == "META":
        return [CASES.build_meta_table()], kwargs
    if tag == "NMA":
        return [CASES.build_nma_table()], kwargs

    df = data[tag]
    # 每条命令拿自己的副本：命令内部若改了列（分箱/编码），不能污染其他命令
    return [df.copy()], kwargs


def run_one(case: dict, data: dict[str, pd.DataFrame], fig_dir: Path,
            out_tables: Path) -> dict:
    from kunai_std.core.registry import find_entry

    t0 = time.time()
    row = {"id": case["id"], "entry": case["entry"], "status": "?", "sec": 0.0,
           "metrics": 0, "tables": 0, "figures": 0, "error": "", "run_dir": "",
           "fig_files": []}
    try:
        args, kwargs = _resolve_data(case, data)
        cap = find_entry(case["entry"])
        if cap is None:
            raise KeyError(f"registry 里没有 {case['entry']}")
        fn = cap.load()
        res = fn(*args, **kwargs)
    except Exception as exc:  # 单条失败不能中断整批
        msg = f"{type(exc).__name__}: {exc}"
        # 环境缺 R / 缺包不是代码缺陷，单列一档，避免混进「失败」里
        row["status"] = "SKIP" if ("Rscript" in msg or "未找到 R" in msg) else "FAIL"
        row["error"] = msg
        row["sec"] = round(time.time() - t0, 1)
        row["trace"] = traceback.format_exc()[-1600:]
        plt.close("all")
        return row

    row["status"] = "OK"
    row["sec"] = round(time.time() - t0, 1)
    # 数据读取/纯计算类命令直接返回 DataFrame（gbd_read 就是），不产 Result：
    # 如实记成「表 1 张」，并在备注里写明，避免看报告的人以为什么都没产出
    if isinstance(res, plt.Figure):
        # 少数绘图命令返回 Figure 而不是 Result：判成功，并把图落到汇总目录
        row["figures"] = 1
        row["note"] = "返回 matplotlib Figure"
        try:
            dst = fig_dir / f"{case['id']}_1.png"
            res.savefig(dst, dpi=300, bbox_inches="tight")
            row["fig_files"] = [dst.name]
        except Exception:
            pass
        plt.close(res)
        return row
    if isinstance(res, pd.DataFrame):
        row["tables"] = 1
        row["metrics"] = 1
        row["note"] = f"返回数据框 {res.shape[0]}×{res.shape[1]}"
        try:
            res.to_csv(out_tables / f"{case['id']}.csv", index=False, encoding="utf-8-sig")
        except OSError:
            pass
        plt.close("all")
        return row
    if res is not None:
        row["metrics"] = len(getattr(res, "metrics", {}) or {})
        row["tables"] = len(getattr(res, "tables", {}) or {})
        figs = list(getattr(res, "figures", []) or [])
        row["figures"] = len(figs)
        run_dir = getattr(getattr(res, "run", None), "dir", None)
        row["run_dir"] = str(run_dir) if run_dir else ""
        # 汇总图：复制到统一目录，编号保证顺序
        for i, f in enumerate(figs, 1):
            try:
                src = Path(f)
                if not src.exists():
                    continue
                dst = fig_dir / f"{case['id']}_{i}{src.suffix or '.png'}"
                shutil.copy2(src, dst)
                row["fig_files"].append(dst.name)
            except OSError:
                continue
        row["warn"] = " | ".join((getattr(res, "warnings", []) or [])[:2])[:200]
    plt.close("all")
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="只跑这几条（逗号分隔的编号）")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--report-only", action="store_true",
                    help="不重跑，只用已有 report.json 重建 summary.md")
    args = ap.parse_args()

    out = Path(args.out)
    fig_dir = out / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    (out / "tables").mkdir(parents=True, exist_ok=True)
    (out / "runs").mkdir(parents=True, exist_ok=True)

    if args.report_only:
        old = json.loads((out / "report.json").read_text(encoding="utf-8"))
        return _write_report(pd.DataFrame(old), out)

    data = CASES.datasets()
    all_cases = CASES.cases()
    only = {s.strip() for s in args.only.split(",") if s.strip()}
    todo = [c for c in all_cases if not only or c["id"] in only]

    print(f"共 {len(all_cases)} 条，本次执行 {len(todo)} 条", flush=True)
    rows = []
    for i, case in enumerate(todo, 1):
        row = run_one(case, data, fig_dir, out / "tables")
        rows.append(row)
        flag = "OK  " if row["status"] == "OK" else "FAIL"
        print(f"[{i:>2}/{len(todo)}] {flag} {case['id']:<15} "
              f"{row['sec']:>5.1f}s  表{row['tables']} 图{row['figures']} "
              f"指标{row['metrics']}  {row['error'][:70]}", flush=True)

    df = pd.DataFrame(rows)
    # --only 只写部分报告：否则一次抽查就把全量结论覆盖成 1 条（踩过）
    stem = "report" if not only else "report_partial"
    df.drop(columns=["fig_files"], errors="ignore").to_csv(
        out / f"{stem}.csv", index=False, encoding="utf-8-sig")
    (out / f"{stem}.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

    return _write_report(df, out)


def _write_report(df: pd.DataFrame, out: Path) -> int:
    ok = int((df["status"] == "OK").sum())
    fail = df[df["status"] == "FAIL"]
    skip = df[df["status"] == "SKIP"]
    total_figs = int(df["figures"].sum())
    lines = [
        "# 临床统计全量验收",
        "",
        f"- 执行：**{len(df)}** 条，通过 **{ok}**，失败 **{len(fail)}**，"
        f"环境跳过 **{len(skip)}**",
        f"- 产出图：**{total_figs}** 张（`figures/`），表：**{int(df['tables'].sum())}** 张",
        f"- 总耗时：{df['sec'].sum():.0f} 秒",
        "",
        "| 编号 | 状态 | 秒 | 表 | 图 | 指标 | 备注 |",
        "|---|---|---|---|---|---|---|",
    ]
    for _, r in df.iterrows():
        # pandas 会把空值读成 NaN，直接切片会报 'float' not subscriptable
        note = str(r.get("error") or r.get("warn") or "")[:80].replace("|", "/")
        lines.append(f"| {r['id']} | {r['status']} | {r['sec']} | {r['tables']} | "
                     f"{r['figures']} | {r['metrics']} | {note} |")
    if len(fail):
        lines += ["", "## 失败详情", ""]
        for _, r in fail.iterrows():
            lines += [f"### {r['id']}", "```", str(r.get("trace", r["error"]))[-1200:], "```"]
    (out / "summary.md").write_text("\n".join(lines), encoding="utf-8")

    print(f"\n通过 {ok}/{len(df)}，失败 {len(fail)}，跳过 {len(skip)}，"
          f"图 {total_figs} 张 → {out}", flush=True)
    return 0 if not len(fail) else 1


if __name__ == "__main__":
    raise SystemExit(main())
