# -*- coding: utf-8 -*-
"""分批验证图库卡片：每批 6 个、批间 40 秒，避免把本地服务压垮。

输出 figures/card_audit.csv，列：id / name / status / n_figures / figure / error
"""
import csv
import glob
import json
import os
import time
import urllib.request

BASE = "http://127.0.0.1:8000"
OUT = r"D:/kunai/figures/card_audit.csv"
BATCH = 6
WAIT = 40


def get(p, timeout=20):
    with urllib.request.urlopen(BASE + p, timeout=timeout) as r:
        return json.load(r)


def post(p, body, timeout=30):
    req = urllib.request.Request(BASE + p, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def main():
    charts = get("/api/charts/catalog")["charts"]
    todo = [c for c in charts
            if c.get("demo") and not c.get("tool") and not c.get("no_data")]
    print("待验证 %d 张" % len(todo), flush=True)

    rows = []
    with open(OUT, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "name", "entry", "status", "n_figures", "figure", "error"])

        for i in range(0, len(todo), BATCH):
            batch = todo[i:i + BATCH]
            ids = {}
            for c in batch:
                demo = c["demo"]
                data = next((v for v in demo.values()
                             if isinstance(v, str) and v.startswith("_data/")),
                            "_data/demo/clinic.csv")
                # preset 里存着 kind/method 这类关键参数（box/violin 靠 kind 决定图型），
                # demo 只负责"填哪一列"，两者必须合并，否则报"缺少必填参数：kind"
                params = {**(c.get("preset") or {}), **dict(demo)}
                try:
                    j = post("/api/caps/run", {"entry": c["entry"],
                                               "params": params, "data": data})
                    ids[j["job"]["id"]] = c
                except Exception as exc:  # noqa: BLE001
                    rows.append([c["id"], c["name"], c["entry"], "submit_failed",
                                 0, "", str(exc)[:120]])
                    w.writerow(rows[-1]); fh.flush()

            time.sleep(WAIT)
            for jid, c in ids.items():
                try:
                    d = get(f"/api/caps/jobs/{jid}")["job"]
                    res = d.get("result") or {}
                    rd = res.get("run_dir") or ""
                    figs = glob.glob(os.path.join(rd, "figures", "*.png")) if rd else []
                    rows.append([c["id"], c["name"], c["entry"], d["status"],
                                 len(figs), os.path.basename(figs[0]) if figs else "",
                                 str(d.get("error") or "")[:160]])
                except Exception as exc:  # noqa: BLE001
                    rows.append([c["id"], c["name"], c["entry"], "query_failed",
                                 0, "", str(exc)[:120]])
                w.writerow(rows[-1]); fh.flush()
            print("batch %d/%d done" % (i // BATCH + 1,
                                        (len(todo) + BATCH - 1) // BATCH), flush=True)

    ok = sum(1 for r in rows if r[3] == "succeeded" and r[4] > 0)
    print("DONE total=%d ok=%d" % (len(rows), ok), flush=True)


if __name__ == "__main__":
    main()
