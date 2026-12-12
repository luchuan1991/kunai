"""缺口线命令行：``kunai-std gap <g1..g13|list|verify>``。

与 :mod:`kunai_std.cli` 分离，避免主文件继续膨胀；注册方式为 ``register(subparsers)``。
"""
from __future__ import annotations

import json
import sys

import pandas as pd

from . import gaps as G


def _show(res, as_json: bool = False) -> int:
    if as_json:
        print(json.dumps({"run_id": res.run.run_id, "name": res.name, "metrics": res.metrics,
                          "run_dir": str(res.run.dir), "warnings": res.warnings},
                         ensure_ascii=False, indent=2, default=str))
        return 0
    print(res)
    print(f"  产物目录：{res.run.dir}")
    for w in res.warnings:
        print(f"  ! {w}")
    return 0


def _env() -> int:
    """设备 / 目录 / 可移植性三件事一次看清（部署前先跑这个）。"""
    from .core import portability
    from .core.config import load
    from .core.device import report

    info = report(None)
    cfg = load()
    print("设备：")
    for k, v in info.items():
        print(f"  {k:<8} {v}")
    print("目录：")
    print(f"  data_dir {cfg.data_dir}")
    print(f"  out_dir  {cfg.out_dir}")
    print("可移植性：")
    df = portability.audit()
    print(f"  {portability.summary(df)}")
    if not df.empty:
        with pd.option_context("display.width", 200, "display.max_colwidth", 40):
            print(df[["文件", "行号", "规则", "级别"]].to_string(index=False))
    print("提示：kunai-std gap verify --device npu:0 --amp   # 昇腾全量验收")
    return 0


def cmd_gap(args) -> int:
    if args.action == "list":
        rows = [{"缺口": v["id"], "能力": v["title"], "通用问题": v["q"],
                 "代码位置": v["module"], "验收线": v["accept"], "依赖": v["needs"]}
                for v in G.GAPS.values()]
        df = pd.DataFrame(rows)
        with pd.option_context("display.width", 200, "display.max_colwidth", 46):
            print(df.to_string(index=False))
        print("\n用法：kunai-std gap g10 --demo    （13 条全部：kunai-std gap verify）")
        return 0

    if args.action == "env":
        return _env()

    if args.action == "verify":
        gids = [g.strip().lower() for g in args.only.split(",")] if args.only else None
        if args.out:
            out = args.out
        else:
            from .core.config import load

            out = str(load().data_dir / "gap_verify.csv")
        df = G.verify_gaps(gids, epochs=args.epochs, out_csv=out,
                           device=args.device, amp=args.amp)
        with pd.option_context("display.width", 200, "display.max_colwidth", 40):
            print(df[["缺口", "能力", "状态", "关键指标"]].to_string(index=False))
        ok = int((df["状态"] == "通过").sum())
        print(f"\n{ok}/{len(df)} 条通过；验收表：{out}")
        return 0 if ok == len(df) else 1

    try:
        res = G.run_gap(args.action, demo=not args.data, epochs=args.epochs, seed=args.seed,
                        procs=args.procs, device=args.device, amp=args.amp)
    except RuntimeError as exc:  # 缺 torch 等前置条件：一句话说清，不刷堆栈
        print(f"{exc}", file=sys.stderr)
        return 2
    return _show(res, args.json)


def register(sub) -> None:
    p = sub.add_parser("gap", help="缺口线 G1–G13：自监督/报告生成/扩散/GNN/联邦/反卷积/分子/智能体/中医/分割/DDP/前瞻设计")
    acts = p.add_subparsers(dest="action", required=True)

    sp = acts.add_parser("list", help="列出 13 个缺口与验收线")
    sp.set_defaults(func=cmd_gap)

    sp = acts.add_parser("env", help="设备/目录/可移植性自检（部署到昇腾前先跑）")
    sp.set_defaults(func=cmd_gap)

    sp = acts.add_parser("verify", help="13 条全部在小数据上跑一遍，出验收表")
    sp.add_argument("--only", default=None, help="只跑部分，如 g1,g10")
    sp.add_argument("--epochs", type=int, default=None, help="统一缩小训练轮数（冒烟用）")
    sp.add_argument("--out", default=None, help="验收表输出路径")
    sp.add_argument("--device", default=None,
                    help="设备：auto | npu:0 | cuda:0 | cpu（默认跟随 KUNAI_DEVICE）")
    sp.add_argument("--amp", action="store_true", help="NPU/CUDA 上用 bf16 混合精度")
    sp.set_defaults(func=cmd_gap)

    for key, info in G.GAPS.items():
        sp = acts.add_parser(key, help=f"{info['id']} {info['title']}（{info['q']}）")
        sp.add_argument("--demo", action="store_true", help="用内置合成数据跑通（默认开启）")
        sp.add_argument("--data", default=None, help="真实数据路径")
        sp.add_argument("--epochs", type=int, default=None)
        sp.add_argument("--seed", type=int, default=42)
        sp.add_argument("--procs", type=int, default=2, help="G12 用：进程数")
        sp.add_argument("--device", default=None,
                        help="设备：auto | npu:0 | cuda:0 | cpu（默认跟随 KUNAI_DEVICE）")
        sp.add_argument("--amp", action="store_true", help="NPU/CUDA 上用 bf16 混合精度")
        sp.add_argument("--json", action="store_true")
        sp.set_defaults(func=cmd_gap)


__all__ = ["register", "cmd_gap"]
