"""把「β 多样性进化树」两张表压成示例数据。

    data/microbiome/多样性进化树.xlsx       OTU × 样本 丰度表
    data/microbiome/多样性进化树 (1).xlsx   样本 × 分组

输出 webapp/static/tools/betatree/demo_data.json：
    {"otus": [...], "samples": [...], "mat": [[...]], "groups": {"A_1": "A", ...}}
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "microbiome" / "多样性进化树.xlsx"
SRC_G = ROOT / "data" / "microbiome" / "多样性进化树 (1).xlsx"
OUT = ROOT / "webapp" / "static" / "tools" / "betatree" / "demo_data.json"


def main() -> int:
    if not SRC.exists():
        print("缺文件：" + str(SRC))
        return 1
    ws = openpyxl.load_workbook(SRC, data_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    head = [str(c).strip() if c is not None else "" for c in rows[0]]
    samples = [h for h in head[1:] if h]
    otus, mat = [], []
    for r in rows[1:]:
        if r[0] is None:
            continue
        otus.append(str(r[0]).strip())
        line = []
        for c in r[1:len(samples) + 1]:
            try:
                line.append(int(round(float(c or 0))))
            except (TypeError, ValueError):
                line.append(0)
        mat.append(line)

    groups: dict[str, str] = {}
    if SRC_G.exists():
        w2 = openpyxl.load_workbook(SRC_G, data_only=True).active
        for r in w2.iter_rows(min_row=2, values_only=True):
            if r[0] and r[1]:
                groups[str(r[0]).strip()] = str(r[1]).strip()

    payload = {
        "source": "data/microbiome/多样性进化树.xlsx + 多样性进化树 (1).xlsx",
        "otus": otus, "samples": samples, "mat": mat, "groups": groups,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("%d OTU × %d 样本，分组 %d 个，%d KB"
          % (len(otus), len(samples), len(set(groups.values())), round(OUT.stat().st_size / 1024)))
    print("分组:", sorted(set(groups.values())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
