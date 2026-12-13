"""β 多样性注释树图：4 张表 → 一份示例数据。

1. 丰度表   60 OTU × 56 样本（决定树的拓扑）
2. 热图     56 × 5 连续值（H7124_*，z 分数）
3. 标签热图 56 × 3 分类（Habitat / Captive-wild / Sample type）
4. 柱状图   56 × 5 分类单元计数（Unassigned / Actinophytocola / …）
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
AB = ROOT / "data" / "microbiome" / "β多样性注释树图.xlsx"
HEAT = ROOT / "data" / "microbiome" / "β多样性注释树图 (1).xlsx"
LAB = ROOT / "data" / "microbiome" / "β多样性注释树图 (2).xlsx"
BAR = ROOT / "data" / "microbiome" / "β多样性注释树图 (3).xlsx"
OUT = ROOT / "webapp" / "static" / "tools" / "annotree" / "demo_data.json"


def read_sheet(path):
    ws = openpyxl.load_workbook(path, data_only=True).active
    return [list(r) for r in ws.iter_rows(values_only=True)]


def main() -> int:
    for p in (AB, HEAT, LAB, BAR):
        if not p.exists():
            print("缺文件：" + str(p))
            return 1

    rows = read_sheet(AB)
    head = [str(c).strip() if c is not None else "" for c in rows[0]]
    samples = head[1:]
    otus, mat = [], []
    for r in rows[1:]:
        if r[0] is None or str(r[0]).strip() == "":
            continue
        otus.append(str(r[0]).strip())
        mat.append([round(float(v), 4) if isinstance(v, (int, float)) else 0 for v in r[1:1 + len(samples)]])

    def by_sample(path, numeric):
        rs = read_sheet(path)
        h = [str(c).strip() if c is not None else "" for c in rs[0]]
        cols = h[1:]
        pos = {str(r[0]).strip(): i for i, r in enumerate(rs[1:]) if r[0] is not None}
        body = rs[1:]
        out = []
        for s in samples:
            if s not in pos:
                out.append([None] * len(cols))
                continue
            r = body[pos[s]]
            if numeric:
                out.append([round(float(r[j + 1]), 4) if isinstance(r[j + 1], (int, float)) else None
                            for j in range(len(cols))])
            else:
                out.append([str(r[j + 1]).strip() if r[j + 1] is not None else "" for j in range(len(cols))])
        return {"cols": cols, "rows": out}

    heat = by_sample(HEAT, True)
    labels = by_sample(LAB, False)
    bars = by_sample(BAR, True)

    payload = {
        "source": "data/β多样性注释树图*.xlsx",
        "samples": samples, "otus": otus, "mat": mat,
        "heat": heat, "labels": labels, "bars": bars,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    miss = sum(1 for s in heat["rows"] if s[0] is None)
    print("%d OTU × %d 样本 / 热图 %d 列 / 标签 %d 列 / 柱状 %d 列 / %d KB"
          % (len(otus), len(samples), len(heat["cols"]), len(labels["cols"]), len(bars["cols"]),
             round(OUT.stat().st_size / 1024)))
    if miss:
        print("注意：%d 个样本在热图里找不到" % miss)
    return 0


if __name__ == "__main__":
    sys.exit(main())
