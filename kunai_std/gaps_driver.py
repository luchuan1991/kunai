"""缺口执行驱动（webapp 子进程入口）。

为什么不让 webapp 直接调 ``run_gap``
-----------------------------------
1. **环境隔离**：webapp 可能跑在没装 torch 的解释器里，训练必须换到有 torch（最好有
   torch_npu）的解释器，子进程是最干净的边界；
2. **能停下来**：前端点「停止」时 ``terminate()`` 一下就结束，不会留下半个进程；
3. **日志能流**：``-u`` 无缓冲 + 一行一条 ``@@LOG``，前端轮询即可看到 epoch 级进度。

协议（stdout，一行一个 JSON，前面带前缀）
--------------------------------------
``@@LOG    {...}``  进度（epoch / stage / loss）
``@@RESULT {...}``  完成，带 run_dir / metrics / tables / figures
``@@ERROR  {...}``  失败，带 traceback 尾部

用法::

    python -m kunai_std.gaps_driver --gap g10 --params '{"epochs": 20}'
    python -m kunai_std.gaps_driver --spec job.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from pathlib import Path


def _emit(tag: str, payload: dict) -> None:
    sys.stdout.write(f"@@{tag} {json.dumps(payload, ensure_ascii=False, default=str)}\n")
    sys.stdout.flush()


def _manifest(res, gap: str, elapsed: float, params: dict) -> dict:
    """把 Result 转成前端能直接渲染的结构（不回传整张表，只给预览）。"""
    tables = {}
    for name, df in res.tables.items():
        tables[name] = {
            "rows": int(df.shape[0]),
            "cols": int(df.shape[1]),
            "columns": [str(c) for c in df.columns],
            "preview": json.loads(df.head(8).to_json(orient="records", force_ascii=False)),
            "csv": f"tables/{name}.csv",
        }
    figures = []
    for p in res.figures:
        try:
            figures.append({"name": p.name, "rel": f"figures/{p.name}",
                            "kb": round(p.stat().st_size / 1024, 1)})
        except OSError:
            figures.append({"name": p.name, "rel": f"figures/{p.name}", "kb": None})
    return {
        "ok": True,
        "gap": gap,
        "run_id": res.run.run_id,
        "run_dir": str(res.run.dir),
        "elapsed": round(elapsed, 2),
        "params": params,
        "metrics": {str(k): (round(v, 4) if isinstance(v, float) else v)
                    for k, v in res.metrics.items()},
        "tables": tables,
        "figures": figures,
        "text": res.text,
        "warnings": res.warnings,
    }


def run(spec: dict) -> int:
    gap = str(spec.get("gap", "")).strip().lower()
    params = dict(spec.get("params") or {})
    manifest_path = spec.get("manifest")

    from .core.gaputil import progress, set_progress_hook
    from .gaps import GAPS, run_gap

    if gap not in GAPS:
        _emit("ERROR", {"error": f"未知缺口 {gap}", "choices": list(GAPS)})
        return 2

    set_progress_hook(lambda p: _emit("LOG", p))
    info = GAPS[gap]
    progress(f"开始执行 {info['id']} {info['title']}（{info['q']}）", stage="start")
    progress(f"参数：{json.dumps(params, ensure_ascii=False)}", stage="params")

    t0 = time.time()
    try:
        res = run_gap(gap, **params)
    except Exception as exc:  # 把 traceback 尾部给前端，而不是只给一句 "失败"
        tb = traceback.format_exc().strip().splitlines()[-6:]
        _emit("ERROR", {"error": f"{type(exc).__name__}: {exc}", "traceback": tb})
        return 3
    elapsed = time.time() - t0

    payload = _manifest(res, gap, elapsed, params)
    # 落盘：即便前端断开/服务重启，也能从 run 目录把结果捡回来
    if manifest_path:
        try:
            Path(manifest_path).parent.mkdir(parents=True, exist_ok=True)
            Path(manifest_path).write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                                           encoding="utf-8")
        except OSError as exc:
            _emit("LOG", {"msg": f"manifest 写入失败：{exc}"})
    progress(f"完成，用时 {elapsed:.1f}s，产物在 {res.run.dir}", stage="done")
    _emit("RESULT", payload)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="G1–G13 执行驱动（给 webapp 用）")
    ap.add_argument("--gap", default=None, help="g1..g13")
    ap.add_argument("--params", default="{}", help="JSON 参数")
    ap.add_argument("--spec", default=None, help="spec JSON 文件（含 manifest 路径）")
    args = ap.parse_args(argv)

    if args.spec:
        spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    else:
        if not args.gap:
            ap.error("--gap 或 --spec 至少给一个")
        spec = {"gap": args.gap, "params": json.loads(args.params)}
    return run(spec)


if __name__ == "__main__":
    raise SystemExit(main())
