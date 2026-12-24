#!/usr/bin/env python3
"""随机表产生：区组随机 + 分层随机。

用法：
    python3 make_random_table.py --n 120 --ratio 1:1 --block 4 \
        --strata center,stage --seed 20261216 --out random_table.csv

要点：
- 区组大小设 2 的倍数且不告知研究者，防止推测下一例分组；
- 分层因素按顺序组合成层，层内独立做区组随机；
- 随机种子要记录，保证可复现但不可预测；
- 随机表由独立人员保管，研究者不可见（分配隐藏是方法学核心）。
"""
from __future__ import annotations

import argparse
import csv
import random
import sys
from itertools import product


def parse_ratio(text: str) -> list[int]:
    parts = [p for p in text.replace(":", " ").split() if p]
    if len(parts) < 2:
        raise SystemExit("--ratio 至少两组，如 1:1 或 2:1")
    try:
        vals = [int(p) for p in parts]
    except ValueError:
        raise SystemExit(f"--ratio 只能含整数：{text}")
    if any(v <= 0 for v in vals):
        raise SystemExit("--ratio 每组都要 > 0")
    return vals


def block_sequence(ratio: list[int], block_size: int, rng: random.Random) -> list[int]:
    """生成一个区组的分配序列，长度为 block_size。"""
    total = sum(ratio)
    if block_size % total != 0:
        raise SystemExit(
            f"区组大小 {block_size} 必须是各组比例之和 {total} 的整数倍"
        )
    repeats = block_size // total
    seq: list[int] = []
    for group, count in enumerate(ratio, start=1):
        seq.extend([group] * count * repeats)
    rng.shuffle(seq)
    return seq


def main() -> int:
    ap = argparse.ArgumentParser(description="产生区组/分层随机表")
    ap.add_argument("--n", type=int, required=True, help="总样本量")
    ap.add_argument("--ratio", default="1:1", help="分配比例，如 1:1 或 2:1:1")
    ap.add_argument("--block", type=int, default=4, help="区组大小（默认 4）")
    ap.add_argument("--strata", default="", help="分层因素，逗号分隔")
    ap.add_argument("--strata-levels", default="",
                    help="各分层因素的水平数，逗号分隔，如 3,2 表示 3 个中心 × 2 个分期")
    ap.add_argument("--seed", type=int, default=None, help="随机种子（记录用）")
    ap.add_argument("--out", default="random_table.csv", help="输出 csv")
    args = ap.parse_args()

    if args.n <= 0:
        raise SystemExit("--n 必须 > 0")
    ratio = parse_ratio(args.ratio)
    if args.block % sum(ratio) != 0:
        raise SystemExit(
            f"区组大小 {args.block} 必须是各组比例之和 {sum(ratio)} 的整数倍"
        )

    rng = random.Random(args.seed)

    # 分层：把各因素的水平做笛卡尔积
    strata_factors = [s.strip() for s in args.strata.split(",") if s.strip()]
    levels_per: list[int] = []
    if strata_factors:
        if not args.strata_levels:
            raise SystemExit("给了 --strata 就必须给 --strata-levels（各因素水平数）")
        try:
            levels_per = [int(x) for x in args.strata_levels.split(",")]
        except ValueError:
            raise SystemExit("--strata-levels 只能含整数")
        if len(levels_per) != len(strata_factors):
            raise SystemExit("--strata 与 --strata-levels 的个数必须一致")

    if strata_factors:
        combos = list(product(*[range(1, n + 1) for n in levels_per]))
        n_strata = len(combos)
    else:
        combos = [()]
        n_strata = 1

    per_stratum = args.n // n_strata
    remainder = args.n % n_strata
    if per_stratum < args.block:
        print(
            f"警告：每层仅 {per_stratum} 例，小于区组大小 {args.block}，"
            "区组无法完整填充。",
            file=sys.stderr,
        )

    rows = []
    seq_no = 0
    for idx, combo in enumerate(combos):
        # 余数分给前几层，保证总数正好等于 n
        n_here = per_stratum + (1 if idx < remainder else 0)
        filled = 0
        while filled < n_here:
            seq = block_sequence(ratio, args.block, rng)
            for g in seq:
                if filled >= n_here:
                    break
                seq_no += 1
                row = {"seq": seq_no, "group": g}
                for name, level in zip(strata_factors, combo):
                    row[name] = level
                rows.append(row)
                filled += 1

    fields = ["seq"] + strata_factors + ["group"]
    with open(args.out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    # 核对实际分配
    from collections import Counter
    cnt = Counter(r["group"] for r in rows)
    print(f"已写出 {args.out}")
    print(f"总例数 {len(rows)}，区组大小 {args.block}，分层 {n_strata} 层")
    print("各组实际例数：" + "，".join(
        f"组{g}={cnt[g]}" for g in sorted(cnt)))
    print(f"随机种子 {args.seed if args.seed is not None else '未固定（不可复现）'}")
    if strata_factors:
        print("分层因素：" + "，".join(
            f"{name}×{n}水平" for name, n in zip(strata_factors, levels_per)))
    print("\n注意：随机表由独立人员保管，研究者不可见。")
    print("分配隐藏（顺序号不透明信封或中心随机系统）是方法学核心，")
    print("只产生随机表并不等于完成了分配隐藏。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
