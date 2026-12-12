"""读 .rds / .rda：pyreadr 子进程隔离 + 读不动时给 R 导出片段。

为什么放子进程：librdata 遇到不支持的 S4 对象（Seurat 就是）可能直接崩进程，
在 FastAPI 的进程里 try/except 拦不住段错误。子进程崩了只丢一条结果，服务还在。

复用方：KEGG 富集（marker 表）与 inferCNV（表达矩阵 + 注释）。
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

R_SNIPPET = (
    'library(Seurat)\n'
    'obj <- readRDS("seurat.rds")\n'
    'mk  <- FindAllMarkers(obj, only.pos = TRUE, logfc.threshold = 0.25)\n'
    'write.csv(mk, "markers.csv", row.names = FALSE)\n'
)

R_SNIPPET_CNV = (
    'library(Seurat)\n'
    'obj <- readRDS("seurat.rds")\n'
    'write.csv(GetAssayData(obj, assay = "RNA", slot = "data"), "expr.csv")\n'
    'write.csv(obj@meta.data[, c("celltype", "group")], "cell_anno.csv")\n'
)

_RDS_SCRIPT = r'''
import json, sys
import pyreadr
p = sys.argv[1]
try:
    d = pyreadr.read_r(p)
except Exception as e:
    print(json.dumps({"ok": False, "err": str(e)[:300]}, ensure_ascii=False))
    raise SystemExit(0)
out = {"ok": True, "tables": []}
for k, v in (d or {}).items():
    try:
        cols = [str(c) for c in v.columns]
        n, m = int(v.shape[0]), int(v.shape[1])
    except Exception:
        continue
    out["tables"].append({"name": str(k), "nrow": n, "ncol": m, "columns": cols[:60]})
    if "rows" not in out and n and m:
        idx = v.index
        if str(idx.__class__.__name__) not in ("RangeIndex",):
            v = v.copy()
            v.insert(0, "gene", [str(x) for x in idx])
            cols = ["gene"] + cols
        head = v.head(20000)
        out["rows"] = [["" if (x is None or x != x) else str(x) for x in r] for r in head.values.tolist()]
        out["columns"] = cols
print(json.dumps(out, ensure_ascii=False))
'''


def read_rds(data: bytes, filename: str = 'upload.rds') -> dict:
    if not data:
        raise ValueError("空文件")
    suffix = Path(filename).suffix or '.rds'
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / ('up' + suffix)
        p.write_bytes(data)
        try:
            cp = subprocess.run([sys.executable, '-c', _RDS_SCRIPT, str(p)],
                                capture_output=True, timeout=120)
        except subprocess.TimeoutExpired as e:
            raise ValueError("读取超时（120s）：文件太大，先在 R 里导出表格再上传") from e
    text = (cp.stdout or b'').decode('utf-8', 'replace').strip().splitlines()
    payload = None
    for line in reversed(text):
        line = line.strip()
        if line.startswith('{'):
            try:
                payload = json.loads(line)
                break
            except json.JSONDecodeError:
                continue
    if payload is None:
        err = (cp.stderr or b'').decode('utf-8', 'replace').strip().splitlines()
        raise ValueError("这个 rds 读不出来" + ("：" + err[-1] if err else "")
                         + "。Seurat 对象请在 R 里导出表格后上传。")
    payload["code"] = R_SNIPPET
    return payload
