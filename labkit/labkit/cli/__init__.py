"""labkit 命令行入口.

  python -m labkit.cli env                 探测环境
  python -m labkit.cli gpu                 探测远程 GPU 节点
  python -m labkit.cli run  <demo>         跑内置演示图
  python -m labkit.cli status <run_id>     查看某次运行状态
  python -m labkit.cli list                列出历史运行
  python -m labkit.cli resume <run_id>     续跑
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from ..core.store import Store
from ..env import detect_environment
from ..remote import RemoteGPU, RemoteTarget

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "work"
DB = ROOT / "config" / "labkit.db"


def _setup_log() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )


def cmd_env(args: argparse.Namespace) -> int:
    rep = detect_environment()
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0

    py = rep["python"]
    print(f"Python   {py['version']}  {py['executable']}")
    print("\nPython 库:")
    for name, ver in py["libs"].items():
        mark = "OK  " if ver else "MISS"
        print(f"  {mark} {name:14s} {ver or ''}")
    print("\nLaTeX:")
    for name, info in rep["latex"].items():
        print(f"  {'OK  ' if info['ok'] else 'MISS'} {name:10s} {info['path'] or ''}")
    print("\n其他:")
    for name, info in rep["tools"].items():
        print(f"  {'OK  ' if info['ok'] else 'MISS'} {name:10s} {info['path'] or ''}")

    missing = [k for k, v in py["libs"].items() if not v]
    no_tex = not any(v["ok"] for v in rep["latex"].values())
    if missing:
        print(f"\n缺少 Python 库: {', '.join(missing)}")
    if no_tex:
        print("\n未检测到 TeX 发行版: .tex 只能生成不能编译, 需装 TeX Live + ctex + beamer")
    return 0


def cmd_gpu(args: argparse.Namespace) -> int:
    target = RemoteTarget(host=args.host, port=args.port,
                          conda_env=args.conda_env,
                          connect_timeout=args.timeout)
    info = RemoteGPU(target).probe()
    print(json.dumps(info, ensure_ascii=False, indent=2))
    if not info["reachable"]:
        print("\n诊断: " + str(info.get("error", "未知")))
        return 1
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    from ..demo import build_demo_graph
    from ..graph import Scheduler
    from ..loop import RetryPolicy

    store = Store(DB)
    g = build_demo_graph()
    print(g.describe())
    sch = Scheduler(g, store, WORK, max_workers=args.workers,
                    retry=RetryPolicy(max_attempts=args.retries))
    res = sch.run(force=args.force or [])
    print("\n结果:", json.dumps(res.as_dict(), ensure_ascii=False, indent=2))
    return 0 if res.status == "success" else 1


def cmd_status(args: argparse.Namespace) -> int:
    store = Store(DB)
    run = store.get_run(args.run_id)
    if not run:
        print(f"未找到 run {args.run_id}")
        return 2
    print(f"run {run['run_id']}  {run['name']}  status={run['status']}")
    print("节点计数:", store.summary(run["run_id"]))
    print()
    for n in store.all_nodes(run["run_id"]):
        mark = {"success": "✓", "failed": "✗", "running": "…",
                "pending": "·", "skipped": "-"}.get(n["status"], "?")
        err = f"  {n['error'][:70]}" if n.get("error") else ""
        print(f"  {mark} {n['node_id']:24s} {n['status']:9s} "
              f"attempt={n['attempt']}{err}")
    arts = store.artifacts(args.run_id)
    if arts:
        print(f"\n产物 {len(arts)} 个:")
        for a in arts:
            print(f"  [{a['kind'] or '-':8s}] {a['path']}")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    store = Store(DB)
    with store.tx() as conn:
        rows = conn.execute(
            "SELECT run_id,name,status,created_at FROM runs ORDER BY created_at DESC LIMIT ?",
            (args.limit,)).fetchall()
    if not rows:
        print("暂无运行记录")
        return 0
    for r in rows:
        import time as _t
        ts = _t.strftime("%Y-%m-%d %H:%M", _t.localtime(r["created_at"]))
        print(f"{r['run_id']}  {ts}  {r['status']:11s} {r['name']}")
    return 0


def cmd_resume(args: argparse.Namespace) -> int:
    from ..demo import build_demo_graph
    from ..graph import Scheduler
    store = Store(DB)
    if not store.get_run(args.run_id):
        print(f"未找到 run {args.run_id}")
        return 2
    g = build_demo_graph()
    sch = Scheduler(g, store, WORK, max_workers=args.workers)
    res = sch.run(resume_run_id=args.run_id)
    print(json.dumps(res.as_dict(), ensure_ascii=False, indent=2))
    return 0 if res.status == "success" else 1


def main(argv: list[str] | None = None) -> int:
    _setup_log()
    p = argparse.ArgumentParser("labkit", description="科研长程执行编排")
    sub = p.add_subparsers(dest="cmd", required=True)

    e = sub.add_parser("env", help="探测 Python/R/LaTeX 环境")
    e.add_argument("--json", action="store_true")
    e.set_defaults(func=cmd_env)

    gpu = sub.add_parser("gpu", help="探测远程 GPU 节点")
    gpu.add_argument("--host", default="ai4")
    gpu.add_argument("--port", type=int, default=22)
    gpu.add_argument("--conda-env", default=None)
    gpu.add_argument("--timeout", type=int, default=10)
    gpu.set_defaults(func=cmd_gpu)

    r = sub.add_parser("run", help="运行演示图")
    r.add_argument("--workers", type=int, default=4)
    r.add_argument("--retries", type=int, default=2)
    r.add_argument("--force", nargs="*", default=None)
    r.set_defaults(func=cmd_run)

    s = sub.add_parser("status", help="查看运行详情")
    s.add_argument("run_id")
    s.set_defaults(func=cmd_status)

    l = sub.add_parser("list", help="列出历史运行")
    l.add_argument("--limit", type=int, default=20)
    l.set_defaults(func=cmd_list)

    rs = sub.add_parser("resume", help="续跑指定 run")
    rs.add_argument("run_id")
    rs.add_argument("--workers", type=int, default=4)
    rs.set_defaults(func=cmd_resume)

    args = p.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
