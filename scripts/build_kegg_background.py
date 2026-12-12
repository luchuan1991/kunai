#!/usr/bin/env python
"""构建 KEGG 背景快照：map 通路 → 化合物清单 + 各物种通路可用性。

用法：
    python scripts/build_kegg_background.py            # 增量：缺什么抓什么
    python scripts/build_kegg_background.py --orgs-only

输入
----
webapp/var/kegg/maps.txt           rest.kegg.jp/list/pathway/map 的原始输出
webapp/var/kegg/raw/mapXXXXX.txt   rest.kegg.jp/link/cpd/mapXXXXX 的原始输出
webapp/var/kegg/org/<org>.txt      rest.kegg.jp/list/pathway/<org>（脚本自己抓）

输出
----
webapp/app/data/kegg_compounds.json
    {"built": "...", "source": "...", "maps": {mid: {"name":..., "compounds":[...]}},
     "organisms": {"hsa": ["hsa00010", ...]}}

为什么落成文件而不是每次现查：见 app/kegg_service.py 顶部说明。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WEBAPP = REPO / "webapp"
RAW = WEBAPP / "var" / "kegg"
OUT = WEBAPP / "app" / "data" / "kegg_compounds.json"

ORGS = {
    "hsa": "人 Homo sapiens",
    "mmu": "小鼠 Mus musculus",
    "rno": "大鼠 Rattus norvegicus",
    "dme": "果蝇 Drosophila melanogaster",
    "dre": "斑马鱼 Danio rerio",
    "bta": "牛 Bos taurus",
    "mcc": "猿猴 Macaca mulatta",
    "cfa": "犬 Canis lupus familiaris",
    "gga": "鸡 Gallus gallus",
}
UA = "Mozilla/5.0 (compatible; kunai-kegg-builder/1.0; academic use)"
MAP_RE = re.compile(r"^map\d{5}$")


def fetch(url: str, tries: int = 3) -> str:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:                                   # noqa: BLE001
            if i == tries - 1:
                raise
            time.sleep(1.5 * (i + 1))
    return ""


def ensure_maps_list() -> None:
    p = RAW / "maps.txt"
    if p.exists() and p.stat().st_size > 1000:
        return
    RAW.mkdir(parents=True, exist_ok=True)
    p.write_text(fetch("https://rest.kegg.jp/list/pathway/map"), encoding="utf-8")
    print("[maps] 已抓取通路清单", p)


def ensure_org(org: str) -> None:
    p = RAW / "org" / f"{org}.txt"
    if p.exists() and p.stat().st_size > 100:
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(fetch(f"https://rest.kegg.jp/list/pathway/{org}"), encoding="utf-8")
    print("[org]", org, "已抓取", p)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--orgs-only", action="store_true", help="只刷新物种通路清单")
    args = ap.parse_args()

    ensure_maps_list()
    names = {}
    for line in (RAW / "maps.txt").read_text(encoding="utf-8").splitlines():
        if "\t" not in line:
            continue
        mid, name = line.split("\t", 1)
        if MAP_RE.match(mid):
            names[mid] = name.strip()

    raw_files = sorted((RAW / "raw").glob("map*.txt")) if (RAW / "raw").exists() else []
    if not args.orgs_only and len(raw_files) < 100:
        print(f"[warn] 只找到 {len(raw_files)} 个通路化合物文件，"
              f"建议先跑 webapp/var/kegg/crawl.sh 再执行本脚本")

    maps = {}
    for f in raw_files:
        mid = f.stem
        comps = []
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            # 形如  path:map00010\tcpd:C00022
            if "\t" not in line:
                continue
            left, right = line.split("\t", 1)
            if not left.startswith("path:"):
                continue
            c = right.strip()
            if c.startswith("cpd:"):
                c = c[4:]
            if re.match(r"^C\d{5}$", c):
                comps.append(c)
        if comps:
            maps[mid] = {"name": names.get(mid, mid), "compounds": sorted(set(comps))}

    organisms = {}
    for org in ORGS:
        ensure_org(org)
        p = RAW / "org" / f"{org}.txt"
        ids = []
        if p.exists():
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                if "\t" not in line:
                    continue
                pid = line.split("\t", 1)[0].strip()
                if re.match(rf"^{org}\d{{5}}$", pid):
                    ids.append(pid)
        organisms[org] = sorted(set(ids))
        print(f"[org] {org}: {len(organisms[org])} 条通路")

    payload = {
        "built": dt.datetime.now().strftime("%Y-%m-%d"),
        "source": "KEGG REST (https://rest.kegg.jp) — 学术使用，数据版权归 Kanehisa Laboratories",
        "maps": maps,
        "organisms": organisms,
        "orgNames": ORGS,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    universe = set()
    for m in maps.values():
        universe.update(m["compounds"])
    print(f"[done] {len(maps)} 条通路 / {len(universe)} 个化合物 / {OUT.stat().st_size // 1024} KB → {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
