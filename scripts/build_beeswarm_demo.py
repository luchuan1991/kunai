"""把「蜂巢小提琴图」的长表收成紧凑 JSON，供卡片示例数据用。

输入 data/charts/box_violin/蜂巢小提琴图.xlsx：三列 feature / ident / expression（5620 行长表）。
输出 webapp/static/tools/beeswarm/demo_data.json：
  {"genes": [...], "groups": [...], "mat": {"ACTA2|Fibroblast": [v, v, ...], ...}}
"""
from __future__ import annotations

import json
import sys
from collections import OrderedDict
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "charts" / "box_violin" / "蜂巢小提琴图.xlsx"
OUT = ROOT / "webapp" / "static" / "tools" / "beeswarm" / "demo_data.json"


def main() -> int:
    if not SRC.exists():
        print("缺文件：" + str(SRC))
        return 1
    ws = openpyxl.load_workbook(SRC, data_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    head = [str(c).strip().lower() if c is not None else '' for c in rows[0]]
    try:
        ig = head.index('feature') if 'feature' in head else 0
        it = head.index('ident') if 'ident' in head else 1
        iv = head.index('expression') if 'expression' in head else 2
    except ValueError:
        ig, it, iv = 0, 1, 2

    genes, groups = [], []
    mat: "OrderedDict[str, list]" = OrderedDict()
    for r in rows[1:]:
        if not r or r[ig] is None:
            continue
        g, t = str(r[ig]).strip(), str(r[it]).strip()
        try:
            v = round(float(r[iv]), 4)
        except (TypeError, ValueError):
            continue
        if g not in genes:
            genes.append(g)
        if t not in groups:
            groups.append(t)
        mat.setdefault(g + '|' + t, []).append(v)

    payload = {
        "source": "data/charts/box_violin/蜂巢小提琴图.xlsx（长表 feature/ident/expression）",
        "genes": genes, "groups": groups, "mat": mat,
        "n": sum(len(v) for v in mat.values()),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('%d 基因 × %d 分组，%d 个观测值，%d KB'
          % (len(genes), len(groups), payload["n"], round(OUT.stat().st_size / 1024)))
    print('基因:', genes)
    print('分组:', groups)
    print('每格点数:', {k: len(v) for k, v in list(mat.items())[:6]}, '...')
    return 0


if __name__ == '__main__':
    sys.exit(main())
