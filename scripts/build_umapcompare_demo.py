"""把 UMAP 细胞亚群比对表收成示例数据（4 列 → 4 个数组，坐标保留 2 位）。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "omics" / "UMAP细胞亚群比对.xlsx"
OUT = ROOT / "webapp" / "static" / "tools" / "umapcompare" / "demo_data.json"


def main() -> int:
    if not SRC.exists():
        print("缺文件：" + str(SRC))
        return 1
    ws = openpyxl.load_workbook(SRC, data_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    head = [str(c).strip() if c is not None else '' for c in rows[0]]
    types, groups = [], []
    x, y, ti, gi = [], [], [], []
    for r in rows[1:]:
        if r[0] is None or r[2] is None or r[3] is None:
            continue
        try:
            a, b = round(float(r[0]), 2), round(float(r[1]), 2)
        except (TypeError, ValueError):
            continue
        t, g = str(r[2]).strip(), str(r[3]).strip()
        if t not in types:
            types.append(t)
        if g not in groups:
            groups.append(g)
        x.append(a); y.append(b); ti.append(types.index(t)); gi.append(groups.index(g))
    payload = {"source": "data/omics/UMAP细胞亚群比对.xlsx", "columns": head,
               "types": types, "groups": groups, "x": x, "y": y, "t": ti, "g": gi}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('%d 细胞 / %d 亚群 / %d 分组，%d KB' % (len(x), len(types), len(groups), round(OUT.stat().st_size/1024)))
    print('列名:', head, '分组:', groups)
    return 0


if __name__ == '__main__':
    sys.exit(main())
