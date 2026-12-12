"""PCoA 分析：在质心 PCoA 的示例数据上加一份 Bray-Curtis 距离矩阵。

同一批样本、同一个距离，用「丰度表」和用「距离矩阵」算出来的坐标必须一致——
这份矩阵就是给页面里那个「文件类型」开关做对拍用的。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "webapp" / "static" / "tools" / "pcoacen" / "demo_data.json"
OUT = ROOT / "webapp" / "static" / "tools" / "pcoa" / "demo_data.json"


def bray(col_a, col_b):
    num = sum(abs(x - y) for x, y in zip(col_a, col_b))
    den = sum(x + y for x, y in zip(col_a, col_b))
    return round(num / den, 6) if den else 0.0


def main() -> int:
    if not SRC.exists():
        print("缺文件：" + str(SRC) + "（先跑 scripts/build_pcoacen_demo.py）")
        return 1
    d = json.loads(SRC.read_text(encoding="utf-8"))
    samples = d["samples"]
    cols = [[d["mat"][i][j] for i in range(len(d["otus"]))] for j in range(len(samples))]
    n = len(samples)
    dist = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            v = bray(cols[i], cols[j])
            dist[i][j] = v
            dist[j][i] = v

    payload = dict(d)
    payload["distSamples"] = samples
    payload["dist"] = dist
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    off = [dist[i][j] for i in range(n) for j in range(n) if i != j]
    print("%d × %d 距离矩阵 / 非对角最小 %.3f 最大 %.3f / %d KB"
          % (n, n, min(off), max(off), round(OUT.stat().st_size / 1024)))
    print("样本：", samples)
    return 0


if __name__ == "__main__":
    sys.exit(main())
