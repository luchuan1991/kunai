"""构建 inferCNV 用的基因座顺序表（HGNC cytoband → 线性基因序）。

inferCNV 需要一个 gene_order_file（chr / start / end）。本机没有 GTF 或
Biomart 注释，只有 HGNC complete set 里的 `location`（细胞遗传带，如 17q21.31）。
细胞遗传带足以给基因定序：同一条染色体内按「p 臂由外向内、q 臂由内向外」排序，
和 hg38 上 start 坐标的单调方向一致；误差只出现在同一个带内部（那里本来也只有
几十个基因，按符号排）。所以本表给的是**顺序**，不是碱基坐标。

输出 webapp/static/tools/infercnv/gene_pos_hsa.json：
  {"genome": "HGNC cytoband (hg38 order)", "built": "...",
   "genes": "A1BG,A1CF,...",              # 已按基因组顺序排好，索引即位置
   "chr": [{"n":"1","a":0,"b":2153}, ...]} # 每条染色体的基因区间 [a, b)
"""
from __future__ import annotations

import csv
import gzip
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "webapp" / "var" / "do" / "hgnc_complete_set.txt.gz"
OUT = ROOT / "webapp" / "static" / "tools" / "infercnv" / "gene_pos_hsa.json"

BAND = re.compile(r'^(?:chr)?(\d{1,2}|X|Y)(?:p|q)(\d+(?:\.\d+)?)?')
CHR_ORDER = {str(i): i for i in range(1, 23)}
CHR_ORDER.update({'X': 23, 'Y': 24})


def parse_loc(loc: str):
    """'17q21.31' → (17, 'q', 21.31)；带范围/多段的取第一段。认不出返回 None。"""
    loc = (loc or '').strip()
    if not loc:
        return None
    head = re.split(r'[;,]', loc)[0].strip()
    m = re.match(r'^(?:chr)?(\d{1,2}|X|Y)(p|q)(\d+(?:\.\d+)?)', head)
    if not m:
        return None
    chrom, arm, band = m.group(1), m.group(2), float(m.group(3))
    if chrom not in CHR_ORDER:
        return None
    # p 臂：带号越大越靠近端粒（排在前面）；q 臂：带号越大越靠近端粒（排在后面）
    key = (CHR_ORDER[chrom], 0 if arm == 'p' else 1, -band if arm == 'p' else band)
    return key


def main() -> int:
    if not SRC.exists():
        print('缺 HGNC 文件：' + str(SRC))
        return 1
    rows, seen = [], {}
    with gzip.open(SRC, 'rt', encoding='utf-8', errors='replace') as f:
        r = csv.reader(f, delimiter='\t')
        head = next(r)
        i_sym, i_loc, i_grp = head.index('symbol'), head.index('location'), head.index('locus_group')
        for row in r:
            sym = row[i_sym].strip()
            if not sym or sym in seen:
                continue
            key = parse_loc(row[i_loc])
            if key is None:
                continue
            seen[sym] = 1
            rows.append((key, sym, row[i_grp]))
    rows.sort(key=lambda x: x[0])

    genes = [r[1] for r in rows]
    chr_spans = []
    prev = None
    for i, (key, sym, _g) in enumerate(rows):
        name = {v: k for k, v in CHR_ORDER.items()}[key[0]]
        if name != prev:
            chr_spans.append({'n': name, 'a': i, 'b': i + 1})
            prev = name
        else:
            chr_spans[-1]['b'] = i + 1

    OUT.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        'genome': 'HGNC cytoband（hg38 顺序；只给顺序，不是碱基坐标）',
        'built': date.today().isoformat(),
        'source': 'HGNC complete set · location 列',
        'n': len(genes),
        'genes': ','.join(genes),
        'chr': chr_spans,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('写入', OUT, len(genes), '个基因，', len(chr_spans), '条染色体，',
          round(OUT.stat().st_size / 1024), 'KB')
    print('前 5 个：', genes[:5], '后 3 个：', genes[-3:])
    print('染色体区间：', [(c['n'], c['b'] - c['a']) for c in chr_spans][:6], '...')
    return 0


if __name__ == '__main__':
    sys.exit(main())
