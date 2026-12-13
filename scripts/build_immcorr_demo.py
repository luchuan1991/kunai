"""把「细胞丰度与基因表达量的相关性热图」三张示例表收成一份紧凑 JSON。

数据来源（data/ 下）：
  细胞丰度与基因表达量的相关性热图.xlsx     —— 基因 × 样本 表达量
  细胞丰度与基因表达量的相关性热图 (1).xlsx —— 样本 × 免疫细胞 丰度（CIBERSORT 输出）
  细胞丰度与基因表达量的相关性热图 (2).xlsx —— 要展示的基因清单

输出 webapp/static/tools/immcorr/demo_data.json，页面「示例数据」直接加载，
这样卡片一打开就是真实数据的图，不用每次手动粘三张表。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "webapp" / "static" / "tools" / "immcorr" / "demo_data.json"

EXPR = DATA / "omics" / "细胞丰度与基因表达量的相关性热图.xlsx"
ABUND = DATA / "omics" / "细胞丰度与基因表达量的相关性热图 (1).xlsx"
GENES = DATA / "omics" / "细胞丰度与基因表达量的相关性热图 (2).xlsx"


def num(v):
    try:
        return round(float(str(v).replace(',', '')), 4)
    except (TypeError, ValueError):
        return None


def read_expr(path: Path):
    ws = openpyxl.load_workbook(path, data_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    head = [str(c).strip() if c is not None else '' for c in rows[0]]
    samples = [c for c in head[1:] if c]
    genes, mat = [], []
    for r in rows[1:]:
        g = str(r[0]).strip() if r[0] is not None else ''
        if not g:
            continue
        vals = [num(r[i + 1]) for i in range(len(samples))]
        if any(v is None for v in vals):
            continue
        genes.append(g)
        mat.append(vals)
    return {"genes": genes, "samples": samples, "mat": mat}


def read_abund(path: Path):
    ws = openpyxl.load_workbook(path, data_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    head = [str(c).strip() if c is not None else '' for c in rows[0]]
    cells = [c for c in head[1:] if c]
    samples = []
    mat = [[] for _ in cells]
    for r in rows[1:]:
        s = str(r[0]).strip() if r[0] is not None else ''
        if not s:
            continue
        vals = [num(r[i + 1]) for i in range(len(cells))]
        if any(v is None for v in vals):
            continue
        samples.append(s)
        for k, v in enumerate(vals):
            mat[k].append(v)
    return {"cells": cells, "samples": samples, "mat": mat}


def read_genes(path: Path):
    ws = openpyxl.load_workbook(path, data_only=True).active
    out = []
    for i, r in enumerate(ws.iter_rows(min_row=2, values_only=True)):
        g = str(r[0]).strip() if r and r[0] is not None else ''
        if g and g.lower() != 'genes':
            out.append(g)
    return out


def main() -> int:
    for p in (EXPR, ABUND, GENES):
        if not p.exists():
            print('缺文件：' + str(p))
            return 1
    expr = read_expr(EXPR)
    ab = read_abund(ABUND)
    genes = read_genes(GENES)
    shared = [s for s in expr["samples"] if s in set(ab["samples"])]
    payload = {
        "source": "data/细胞丰度与基因表达量的相关性热图（三张表）",
        "expr": expr,
        "abund": ab,
        "genes": genes,
        "nShared": len(shared),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('表达 %d 基因 × %d 样本；丰度 %d 细胞类型 × %d 样本；选定基因 %d 个（共有样本 %d）'
          % (len(expr["genes"]), len(expr["samples"]), len(ab["cells"]), len(ab["samples"]),
             len(genes), len(shared)))
    print('写入', OUT, round(OUT.stat().st_size / 1024), 'KB')
    hit = [g for g in genes if g in set(expr["genes"])]
    print('基因清单里能在表达表找到的：%d / %d' % (len(hit), len(genes)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
