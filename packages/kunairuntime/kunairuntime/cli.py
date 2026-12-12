"""kunairuntime 命令行入口。

用法::

    kunairt doctor                              引擎 + 设备体检
    kunairt host add gpu-lab ubuntu 192.168.1.10 --port 22 --key ~/.ssh/id_ed25519
    kunairt host list
    kunairt host probe gpu-lab
    kunairt host rm gpu-lab
    kunairt run --spec graph.json --run-id demo   跑一张任务图（可断点续跑）
    kunairt status demo --spec graph.json         查看状态
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import Runtime


def _rt(args: argparse.Namespace) -> Runtime:
    return Runtime(root=args.root, host=args.host)


def cmd_doctor(args: argparse.Namespace) -> int:
    rt = _rt(args)
    eng = rt.engines()
    dev = rt.device()
    report = {
        "engines": eng.summary(),
        "python_detail": eng.python,
        "r_detail": eng.r,
        "latex_detail": eng.latex,
        "device": dev.to_dict(),
        "hosts": rt.hosts.list_public(),
        "root": str(rt.paths.root),
    }
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        s = eng.summary()
        print(f"kunai runtime @ {rt.paths.root}")
        print(f"  Python  {s['python']}  {'OK' if s['python_ok'] else '缺包: ' + ', '.join(eng.python['missing'])}")
        print(f"  R       {s['r'] or '未安装'}  {'OK' if s['r_ok'] else eng.r.get('detail', '')}")
        print(f"  LaTeX   {s['latex'] or '未安装'}  {'OK' if s['latex_ok'] else eng.latex.get('detail', '')}")
        print(f"  设备    {dev.kind}/{dev.scope} {dev.name} {dev.memory_gb}GB"
              + (f" @{dev.host}" if dev.host else ""))
        print(f"  主机    {len(report['hosts'])} 台已登记")
    return 0


def cmd_host(args: argparse.Namespace) -> int:
    rt = _rt(args)
    if args.host_action == "add":
        key = ""
        if args.key:
            key = Path(args.key).expanduser().read_text(encoding="utf-8")
        h = rt.hosts.add(args.alias, args.user, args.address, args.port,
                         private_key=key, description=args.desc or "")
        print(json.dumps(h.to_public(), ensure_ascii=False, indent=2))
    elif args.host_action == "list":
        print(json.dumps(rt.hosts.list_public(), ensure_ascii=False, indent=2))
    elif args.host_action == "probe":
        print(json.dumps(rt.hosts.probe_all() if args.alias == "*" else
                         rt.hosts.probe(args.alias), ensure_ascii=False, indent=2))
    elif args.host_action == "rm":
        ok = rt.hosts.remove(args.alias)
        print("已删除" if ok else "别名不存在")
    return 0


def _load_graph(spec_path: str):
    from .graph import Task, TaskGraph

    data = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    tasks = [Task(**n) for n in data.get("nodes", data if isinstance(data, list) else [])]
    return TaskGraph(tasks)


def cmd_run(args: argparse.Namespace) -> int:
    rt = _rt(args)
    graph = _load_graph(args.spec)
    summary = rt.loop.run(graph, args.run_id, force=args.force)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["complete"] else 1


def cmd_status(args: argparse.Namespace) -> int:
    rt = _rt(args)
    graph = _load_graph(args.spec) if args.spec else None
    rows = rt.loop.status(args.run_id, graph)
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="kunairt", description="kunai 统一科研运行时")
    p.add_argument("--root", default=None, help="仓库根目录（默认 KUNAI_RUNTIME_HOME 或 cwd）")
    p.add_argument("--host", default=None, help="默认 SSH 主机别名")
    sub = p.add_subparsers(dest="command", required=True)

    d = sub.add_parser("doctor", help="引擎与设备体检")
    d.add_argument("--json", action="store_true")
    d.set_defaults(func=cmd_doctor)

    h = sub.add_parser("host", help="SSH 主机管理")
    hs = h.add_subparsers(dest="host_action", required=True)
    ha = hs.add_parser("add", help="登记主机")
    ha.add_argument("alias")
    ha.add_argument("user")
    ha.add_argument("address")
    ha.add_argument("--port", type=int, default=22)
    ha.add_argument("--key", help="私钥文件路径（内容会复制进 var/runtime/ssh_keys/）")
    ha.add_argument("--desc", default="")
    hl = hs.add_parser("list", help="列出主机（不含私钥）")
    hp = hs.add_parser("probe", help="探活")
    hp.add_argument("alias", help="别名或 * 表示全部")
    hr = hs.add_parser("rm", help="删除主机")
    hr.add_argument("alias")
    h.set_defaults(func=cmd_host)

    r = sub.add_parser("run", help="执行任务图（支持断点续跑）")
    r.add_argument("--spec", required=True, help="DAG 定义 JSON")
    r.add_argument("--run-id", required=True)
    r.add_argument("--force", action="store_true", help="强制重跑已完成步骤")
    r.set_defaults(func=cmd_run)

    s = sub.add_parser("status", help="查看运行状态")
    s.add_argument("run_id")
    s.add_argument("--spec", default=None)
    s.set_defaults(func=cmd_status)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, KeyError, FileNotFoundError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
