"""质心 PCoA + PERMANOVA：把两张 xlsx 收成示例数据。

丰度表是 ASV × 样本（首列表头 name），分组表是样本 + 组名。
输出 otu 主序的矩阵（与原表一致），前端按需转成样本主序算距离。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
SRC_AB = ROOT / "data" / "microbiome" / "质心PCoA+PERMANOVA分析1.xlsx"
SRC_GP = ROOT / "data" / "microbiome" / "质心PCoA+PERMANOVA分析.xlsx"
OUT = ROOT / "webapp" / "static" / "tools" / "pcoacen" / "demo_data.json"


def main() -> int:
    for p in (SRC_AB, SRC_GP):
        if not p.exists():
            print("缺文件：" + str(p))
            return 1

    ws = openpyxl.load_workbook(SRC_AB, data_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    head = [str(c).strip() if c is not None else "" for c in rows[0]]
    samples = head[1:]
    otus, mat = [], []
    for r in rows[1:]:
        if r[0] is None or str(r[0]).strip() == "":
            continue
        otus.append(str(r[0]).strip())
        mat.append([round(float(v), 6) if isinstance(v, (int, float)) else 0.0 for v in r[1:1 + len(samples)]])

    groups = []
    for r in openpyxl.load_workbook(SRC_GP, data_only=True).active.iter_rows(values_only=True):
        if r[0] is None or str(r[0]).strip() == "":
            continue
        groups.append([str(r[0]).strip(), str(r[1]).strip() if r[1] is not None else ""])

    keep = [g for g in groups if g[0] in samples]
    dropped = [s for s in samples if s not in {g[0] for g in keep}]

    payload = {
        "source": "data/质心PCoA+PERMANOVA分析(1).xlsx + .xlsx",
        "samples": samples, "otus": otus, "mat": mat, "groups": keep,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    from collections import Counter
    c = Counter(g[1] for g in keep)
    print("%d ASV × %d 样本 / %d 组 %s / %d KB" % (len(otus), len(samples), len(c), dict(c),
                                                  round(OUT.stat().st_size / 1024)))
    if dropped:
        print("分组表里没有这些样本，示例里按未分组处理：" + "、".join(dropped))
    return 0


if __name__ == "__main__":
    sys.exit(main())
