# -*- coding: utf-8 -*-
"""科研工具页 24 张分析卡片的端到端流水线体检。

为什么要有这个脚本
------------------
卡片能不能点开、表格能不能渲染，之前只靠人眼看截图；一旦后端某个依赖没装、
或前端提交的字段名和后端模型对不上，页面只会弹一句 toast，没人会逐张去点。
这里把「前端点一次立即开始」等价的 HTTP 请求序列跑一遍：同一套字段名、同一套
数据来源（D:/kunai/data），落一份带关键数字的台账。

数据来源
--------
优先用 data/ 里的真实示例表：
  * HERB_ingredient_info_v2.txt  → SMILES（ADME / 入血 / PBPK / 靶点计算 / 靶点方向）
  * HERB_formula_info_v2.txt     → 方剂组成（君臣佐使 / 医案挖掘）
  * TCMSP 03.targets / 07.Venn   → 靶点基因（富集 / PPI / 疾病-靶点）
  * stats/验证集示例.csv          → 公平性（金标准/预测概率/性别）
  * stats/临床统计示例队列.csv     → 因果效应
  * OTU抽平.xlsx                  → 多组学融合（三块特征）
  * 富集网络图.xlsx               → 症状网络扰动（边表）
  * 单细胞流程.zip                → 单细胞 / 虚拟敲除（内置数据即来自此包）
没有对应表的工具（MR / CFD / MM-PBSA / 影像-机制 / 不确定度 / 样本量）用工具自带
示例，台账里单独标注，不冒充实测。

用法
----
    .venv\\Scripts\\python.exe scripts\\audit_tools_pipeline.py [--port 8123] [--only admet,pp i]

输出
----
    figures/tool_pipeline_audit.csv    逐卡台账（状态 / 数据源 / 关键数字 / 产物）
    var/tool_audit/response.json       每张卡片的原始响应摘要，便于复核
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import socket
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WB = ROOT / "webapp"
DATA = ROOT / "data"
sys.path.insert(0, str(WB))

OUT_CSV = ROOT / "figures" / "tool_pipeline_audit.csv"
OUT_JSON = ROOT / "webapp" / "var" / "tool_audit" / "response.json"

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


# --------------------------------------------------------------------------
# 服务：本进程起一个 uvicorn 线程，跑完即停
# --------------------------------------------------------------------------
def wait_port(port: int, timeout: float = 40.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            time.sleep(0.3)
    return False


def serve(port: int):
    import uvicorn

    from app.main import app

    cfg = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning",
                         access_log=False)
    srv = uvicorn.Server(cfg)
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    if not wait_port(port):
        raise RuntimeError("服务没起来")
    return srv


BASE = ""


def get(path: str, retries: int = 2, timeout: int = 90):
    last = None
    for _ in range(retries + 1):
        try:
            with _OPENER.open(BASE + path, timeout=timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "ignore")[:400]
            last = RuntimeError(f"HTTP {exc.code} {body}")
        except Exception as exc:  # noqa: BLE001
            last = exc
        time.sleep(1.0)
    raise last  # type: ignore[misc]


def post(path: str, payload: dict, timeout: int = 300):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data,
                                 headers={"Content-Type": "application/json"})
    try:
        with _OPENER.open(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "ignore")[:600]
        raise RuntimeError(f"HTTP {exc.code} {body}") from exc


# --------------------------------------------------------------------------
# data/ 里的输入
# --------------------------------------------------------------------------
def _read_tsv(path: Path, limit: int | None = None) -> list[dict]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    rows = list(csv.DictReader(io.StringIO(text), delimiter="\t"))
    return rows[:limit] if limit else rows


def _valid_smiles(s: str) -> bool:
    s = (s or "").strip()
    return bool(s) and s.upper() not in ("NA", "N/A", "NONE", "-") and len(s) > 6


def herb_smiles(n: int = 5) -> list[tuple[str, str]]:
    """HERB 成分表里取 n 个有 SMILES 的成分（名称，SMILES）。"""
    path = DATA / "herb" / "HERB_ingredient_info_v2.txt"
    want = ["berberine", "quercetin", "baicalein", "luteolin", "kaempferol",
            "apigenin", "curcumin", "resveratrol", "ginsenoside", "paeonol"]
    rows = _read_tsv(path)
    out: list[tuple[str, str]] = []
    for key in want:
        for r in rows:
            name = (r.get("Ingredient_name") or "").strip()
            smi = (r.get("Isomeric_smiles") or r.get("Canonical_smiles") or "").strip()
            if key in name.lower() and _valid_smiles(smi):
                out.append((name, smi))
                break
        if len(out) >= n:
            break
    if len(out) < n:  # 名字没命中就按行取，别让整条链路断在这里
        for r in rows:
            smi = (r.get("Isomeric_smiles") or "").strip()
            if _valid_smiles(smi) and all(s[1] != smi for s in out):
                out.append(((r.get("Ingredient_name") or "ingredient")[:40], smi))
            if len(out) >= n:
                break
    return out


def target_genes(limit: int = 150) -> list[str]:
    path = DATA / "TCMSP中药网络药理学资料" / "07.Venn" / "Drug.txt"
    genes = [x.strip() for x in path.read_text(encoding="utf-8", errors="ignore").split() if x.strip()]
    return genes[:limit]


def formula_row(i: int = 0) -> dict:
    rows = _read_tsv(DATA / "herb" / "HERB_formula_info_v2.txt")
    for r in rows:
        herbs = (r.get("Herbs_in_Chinese") or "").strip()
        if herbs and 4 <= len(re.split(r"[,，、]", herbs)) <= 12:
            if i == 0:
                return r
            i -= 1
    return rows[0]


def csv_text(path: Path, **rename) -> str:
    import pandas as pd

    df = pd.read_excel(path) if path.suffix.lower() in (".xlsx", ".xls") else \
        pd.read_csv(path, encoding="utf-8-sig")
    df = df.rename(columns=rename)
    return df.to_csv(index=False)


def pdb_text(name: str = "3PTB") -> str:
    """受体结构：data 里没有 PDB，从 RCSB 取一次并缓存在 data/_derived/pdb。"""
    cache = DATA / "_derived" / "pdb" / f"{name}.pdb"
    if cache.exists():
        return cache.read_text(encoding="utf-8", errors="ignore")
    cache.parent.mkdir(parents=True, exist_ok=True)
    with _OPENER.open(f"https://files.rcsb.org/download/{name}.pdb", timeout=60) as r:
        text = r.read().decode("utf-8", "ignore")
    cache.write_text(text, encoding="utf-8")
    return text


def protein_seq(uniprot: str = "P03372") -> str:
    cache = DATA / "_derived" / "fasta" / f"{uniprot}.fasta"
    if cache.exists():
        lines = cache.read_text(encoding="utf-8").splitlines()
    else:
        cache.parent.mkdir(parents=True, exist_ok=True)
        with _OPENER.open(f"https://rest.uniprot.org/uniprotkb/{uniprot}.fasta", timeout=60) as r:
            text = r.read().decode("utf-8", "ignore")
        cache.write_text(text, encoding="utf-8")
        lines = text.splitlines()
    seq = "".join(x.strip() for x in lines if not x.startswith(">"))
    return seq[:1200]


# --------------------------------------------------------------------------
# 逐卡适配器：返回 (endpoint, payload, dataset, 关键数字提取)
# --------------------------------------------------------------------------
def key_counts(obj, prefix="") -> dict:
    """从响应里挑出适合写进台账的短数字，避免整段 JSON 进 CSV。"""
    keep = {}
    for k, v in (obj or {}).items():
        if isinstance(v, bool):
            continue
        if isinstance(v, (int, float)):
            keep[f"{prefix}{k}"] = v
        elif isinstance(v, str) and len(v) <= 40 and not v.startswith("http"):
            if k in ("status", "mode", "task", "method", "job", "n", "n_total", "n_ok"):
                keep[f"{prefix}{k}"] = v
        elif isinstance(v, list) and k in ("rows", "terms", "nodes", "edges", "results",
                                           "profiles", "pairs", "rules", "curves"):
            keep[f"{prefix}n_{k}"] = len(v)
        elif isinstance(v, dict) and k in ("summary", "stats", "metrics", "top"):
            keep[f"{prefix}n_{k}"] = len(v)
    return keep


def adapters() -> list[dict]:
    smis = herb_smiles(5)
    names, smiles = [x[0] for x in smis], [x[1] for x in smis]
    genes = target_genes()
    fr = formula_row()
    formula_herbs = fr.get("Herbs_in_Chinese", "")
    formula_name = fr.get("Formula_cn_name", "")
    return [
        {"id": "admet", "name": "ADME/t 分析", "endpoint": "/api/tools/admet",
         "payload": {"smiles": "\n".join(smiles),
                     "fields": ["mw", "tpsa", "clogp", "hdon", "hacc", "rotb", "bbb",
                                "caco2", "sol", "cyp3a4"]},
         "dataset": f"data/herb/HERB_ingredient_info_v2.txt（{len(smiles)} 个成分 SMILES）"},

        {"id": "target_calc", "name": "靶点计算分析", "endpoint": "/api/tools/target-calc",
         "payload": {"smiles": "\n".join(smiles[:3]), "top_k": 20, "sim_thr": 70},
         "dataset": f"data/herb（{names[0][:30]} SMILES）+ ChEMBL 在线"},

        {"id": "enrich_go_kegg", "name": "GO + KEGG 富集分析", "endpoint": "/api/tools/enrich",
         "payload": {"genes": genes, "kind": "kegg", "max_terms": 20},
         "dataset": f"data/TCMSP.../07.Venn/Drug.txt（{len(genes)} 个靶点基因）"},

        {"id": "docking", "name": "分子对接", "endpoint": "/api/tools/docking",
         "payload": {"pdb": pdb_text("3PTB"), "ligands": smiles[:3],
                     "exhaustiveness": 4, "size": 22.0},
         "dataset": "受体 RCSB 3PTB（data 无 PDB，缓存于 data/_derived）+ HERB 配体 SMILES"},

        {"id": "ppi", "name": "PPI 蛋白互作", "endpoint": "/api/tools/ppi",
         "payload": {"csv": "gene\n" + "\n".join(genes[:100]), "level": "low",
                     "top": 50, "species": 9606},
         "dataset": f"data/TCMSP.../Drug.txt（前 {min(100, len(genes))} 个基因）+ STRING v12"},

        {"id": "formula_roles", "name": "复方君臣佐使分析", "endpoint": "/api/tools/formula/analyze",
         "payload": {"name": "", "herbs": formula_herbs},
         "dataset": f"data/herb/HERB_formula_info_v2.txt（{formula_name}）"},

        {"id": "virtual_ko", "name": "虚拟敲除", "endpoint": "/api/tools/virtual-ko/run",
         "payload": {"sample": "sample1", "gene": "NOS2", "n_genes": 200, "n_cells": 400},
         "dataset": "data/omics/单细胞流程.zip（内置 6 样本）"},

        {"id": "scrna", "name": "单细胞分析", "endpoint": "/api/tools/scrna/run",
         "payload": {"source": "builtin:单细胞流程", "samples": [], "max_cells": 1500,
                     "n_clusters": 6, "n_hvg": 1000, "n_pcs": 20, "n_neighbors": 10},
         "dataset": "data/omics/单细胞流程.zip（内置 6 样本）"},

        {"id": "blood_absorbed", "name": "入血成分预测", "endpoint": "/api/tools/blood-entry",
         "payload": {"smiles": "\n".join(smiles), "figures": True, "dl_mode": "off"},
         "dataset": f"data/herb/HERB_ingredient_info_v2.txt（{len(smiles)} 个成分）"},

        {"id": "pbpk", "name": "PBPK 药代动力学模拟", "endpoint": "/api/tools/pbpk/run",
         "payload": {"smiles": "\n".join(smiles[:3]), "dose_mg": 100.0, "route": "oral",
                     "t_inf": 0.5},
         "dataset": f"data/herb（{len(smiles[:3])} 个成分 SMILES）"},

        {"id": "drug_target_mode", "name": "药物靶点作用模式", "endpoint": "/api/tools/drug-target",
         "payload": {"pairs": [{"smiles": smiles[0], "sequence": protein_seq("P03372")}]},
         "dataset": "HERB SMILES + UniProt P03372（ESR1）序列"},

        {"id": "fairness", "name": "模型公平性体检", "endpoint": "/api/tools/fairness/run",
         "payload": {"table": csv_text(DATA / "stats" / "验证集示例.csv",
                                      **{"金标准": "label", "预测概率": "prob", "性别": "group"}),
                     "threshold": 0.5, "reference": "", "boot": 200},
         "dataset": "data/stats/验证集示例.csv（label/prob/性别）"},

        {"id": "causal_effect", "name": "因果效应估计", "endpoint": "/api/tools/causal/run",
         "payload": {"csv": _causal_csv(), "treat": "treat", "outcome": "y",
                     "covars": ["age", "bmi", "egfr", "albumin"], "boot": 100},
         "dataset": "data/stats/临床统计示例队列.csv（组别→treat，住院天数→y）"},

        {"id": "mr", "name": "孟德尔随机化", "endpoint": "/api/tools/mr/run",
         "payload": {"csv": get("/api/tools/mr/demo")["csv"], "boot": 300,
                     "n_exp": 20000, "n_out": 20000},
         "dataset": "工具内置示例（data 无 GWAS 汇总统计）"},

        {"id": "sample_size", "name": "样本量与把握度", "endpoint": "/api/tools/sample-size/run",
         "payload": {"design": "means2", "mode": "n", "alpha": 0.05, "sided": 2,
                     "ratio": 1.0, "power": 0.8, "delta": 0.5, "sd": 1.0},
         "dataset": "工具内置公式示例（data 无设计参数表）"},

        {"id": "cfd_num", "name": "CFD 数值校核", "endpoint": "/api/tools/cfd/run",
         "payload": {"mode": "gci",
                     "grids": [{"name": "coarse", "cells": 40000, "value": 1.842},
                               {"name": "medium", "cells": 120000, "value": 1.796},
                               {"name": "fine", "cells": 360000, "value": 1.783}],
                     "dim": 3},
         "dataset": "工具内置三套网格示例（data 无 CFD 结果表）"},

        {"id": "md_bind", "name": "结合自由能解读", "endpoint": "/api/tools/md-bind/run",
         "payload": {"csv": get("/api/tools/md-bind/demo")["csv"], "blocks": 5},
         "dataset": "工具内置 MM-PBSA 示例（data 无能量表）"},

        {"id": "rad_mech", "name": "影像-机制关联", "endpoint": "/api/tools/rad-mech/run",
         "payload": (lambda d: {"rad_csv": d["rad_csv"], "expr_csv": d["expr_csv"],
                                "top_rad": 20, "top_gene": 500, "q": 0.05})(
             get("/api/tools/rad-mech/demo")),
         "dataset": "工具内置示例（data 无影像特征×表达配对表）"},

        {"id": "uncertainty", "name": "不确定性与证据融合", "endpoint": "/api/tools/uncertainty/run",
         "payload": {"mode": "fuse", "classes": get("/api/tools/uncertainty/demo?mode=fuse")["classes"],
                     "table": get("/api/tools/uncertainty/demo?mode=fuse")["table"]},
         "dataset": "工具内置三来源 mass 示例（data 无 LLM 输出）"},

        {"id": "fig_spec", "name": "投稿图表体检", "endpoint": "/api/tools/figspec/convert",
         "payload": {"journal": "nature", "column": "single", "dpi": 300,
                     "canvas_px": 1200, "font_pt": 7},
         "dataset": "工具内置期刊规范示例（data 无投稿参数）"},

        {"id": "omics_fusion", "name": "多组学智能融合", "endpoint": "/api/tools/omics/run",
         "payload": {"task": "cluster", "blocks": _omics_blocks(), "n_clusters": 3,
                     "k": 15, "mu": 0.5, "t": 10},
         "dataset": "data/microbiome/OTU抽平.xlsx（34 样本，特征三分块作多组学）"},

        {"id": "net_perturb", "name": "症状网络虚拟扰动", "endpoint": "/api/tools/net/run",
         "payload": _net_payload(),
         "dataset": "data/enrichment/富集网络图.xlsx（GO term–基因边表）"},

        {"id": "consilia", "name": "医案数据挖掘", "endpoint": "/api/tools/consilia/stats",
         "payload": {"csv": _consilia_csv(), "drug_col": "药物", "disease_col": "疾病"},
         "dataset": "data/herb/HERB_formula_info_v2.txt（方剂组成作医案表，800 首）"},

        {"id": "disease_target", "name": "疾病-靶点预测", "endpoint": "/api/tools/disease-target",
         "payload": {"mode": "targets_to_diseases", "symbols": genes[:3], "limit": 200},
         "dataset": "data/TCMSP.../Drug.txt 前 3 个基因 + Open Targets"},
    ]


def _causal_csv() -> str:
    import pandas as pd

    df = pd.read_csv(DATA / "stats" / "临床统计示例队列.csv", encoding="utf-8-sig")
    out = pd.DataFrame({
        "treat": (df["组别"].astype(str).str.contains("干预")).astype(int),
        "y": pd.to_numeric(df["住院天数"], errors="coerce"),
        "age": pd.to_numeric(df["年龄"], errors="coerce"),
        "bmi": pd.to_numeric(df["BMI"], errors="coerce"),
        "egfr": pd.to_numeric(df["eGFR"], errors="coerce"),
        "albumin": pd.to_numeric(df["白蛋白"], errors="coerce"),
    }).dropna()
    return out.to_csv(index=False)


def _omics_blocks() -> list[dict]:
    import pandas as pd

    df = pd.read_excel(DATA / "microbiome" / "OTU抽平.xlsx")
    df = df.set_index(df.columns[0])
    df = df.apply(pd.to_numeric, errors="coerce").fillna(0)
    # 34 个样本 × 三块特征：模拟「三个组学平台各测一批特征、样本对齐」。
    # parse_matrix 的口径是「一行一个样本、第一列样本 ID」，所以这里转置后再写 CSV。
    blocks = []
    for name, part in [("转录组", df.iloc[:200]),
                       ("蛋白组", df.iloc[200:400]),
                       ("代谢组", df.iloc[400:600])]:
        mat = part.T
        mat.columns = [f"F{j}" for j in range(mat.shape[1])]
        blocks.append({"name": name, "text": mat.to_csv(index_label="ID")})
    return blocks


def _net_payload() -> dict:
    import pandas as pd

    df = pd.read_excel(DATA / "enrichment" / "富集网络图.xlsx")
    nodes = sorted({str(x) for x in df.iloc[:, 0]} | {str(x) for x in df.iloc[:, 1]})
    idx = {n: i for i, n in enumerate(nodes)}
    W = [[0.0] * len(nodes) for _ in nodes]
    for a, b in zip(df.iloc[:, 0], df.iloc[:, 1]):
        i, j = idx[str(a)], idx[str(b)]
        W[i][j] = W[j][i] = 1.0
    # 选一个在边表里出现过的基因做敲除目标（GO term 节点不适合当扰动对象）
    genes = [n for n in nodes if any(ch.isupper() for ch in n) and len(n) <= 10]
    return {"model": "linear", "mode": "ko", "nodes": nodes, "weights": W,
            "targets": genes[:1], "steps_max": 4}


def _consilia_csv() -> str:
    rows = _read_tsv(DATA / "herb" / "HERB_formula_info_v2.txt", 800)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["药物", "疾病", "证候"])
    for r in rows:
        herbs = (r.get("Herbs_in_Chinese") or "").strip()
        if not herbs:
            continue
        w.writerow([herbs, (r.get("Indications_in_Chinese") or "")[:40],
                    (r.get("Syndromes_in_Chinese") or "")[:30]])
    return out.getvalue()


# --------------------------------------------------------------------------
# 运行
# --------------------------------------------------------------------------
def run_one(a: dict) -> dict:
    t0 = time.time()
    try:
        payload = a["payload"]
        if callable(payload):
            payload = payload()
        res = post(a["endpoint"], payload)
        dt = time.time() - t0
        nums = key_counts(res)
        # 靶点计算把每个分子的结果嵌在 results[i].rows 里，顶层没有行数可数
        if a["id"] == "target_calc" and isinstance(res.get("results"), list):
            nums["n_targets"] = sum(len(x.get("rows") or []) for x in res["results"])
        # 产物路径：多数工具直接回 figure / figures / run_dir；影像类才走 /jobs
        artifact = ""
        for k in ("run_dir", "figure", "svg", "path", "sdf"):
            v = res.get(k) if isinstance(res, dict) else None
            if isinstance(v, str) and v:
                artifact = v
        figs = res.get("figures") if isinstance(res, dict) else None
        if isinstance(figs, list) and figs and not artifact:
            artifact = str(figs[0])
        if isinstance(figs, dict) and figs and not artifact:
            artifact = str(list(figs.values())[0])
        return {"id": a["id"], "name": a["name"], "endpoint": a["endpoint"],
                "dataset": a["dataset"], "status": "ok", "seconds": round(dt, 2),
                "numbers": nums, "artifact": artifact, "error": ""}
    except Exception as exc:  # noqa: BLE001
        return {"id": a["id"], "name": a["name"], "endpoint": a["endpoint"],
                "dataset": a["dataset"], "status": "failed",
                "seconds": round(time.time() - t0, 2), "numbers": {},
                "artifact": "", "error": f"{type(exc).__name__}: {exc}"[:500]}


def main() -> int:
    global BASE
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8123)
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    BASE = f"http://127.0.0.1:{args.port}"

    srv = serve(args.port)
    try:
        items = adapters()
        if args.only:
            keep = {x.strip() for x in args.only.split(",") if x.strip()}
            items = [x for x in items if x["id"] in keep]
        rows = []
        for k, a in enumerate(items, 1):
            r = run_one(a)
            rows.append(r)
            print(f"[{k:>2}/{len(items)}] {r['id']:<18} {r['status']:<7} "
                  f"{r['seconds']:>6.1f}s {json.dumps(r['numbers'], ensure_ascii=False)[:110]}",
                  flush=True)
            if r["error"]:
                print("      ", r["error"][:300], flush=True)
        OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
        OUT_JSON.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
        with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["id", "name", "endpoint", "status", "数据来源", "关键数字",
                        "产物", "秒", "错误"])
            for r in rows:
                w.writerow([r["id"], r["name"], r["endpoint"], r["status"], r["dataset"],
                            json.dumps(r["numbers"], ensure_ascii=False), r["artifact"],
                            r["seconds"], r["error"]])
        ok = sum(1 for r in rows if r["status"] == "ok")
        print(f"\n合计 {len(rows)} 张，通过 {ok}，失败 {len(rows) - ok}")
        print("台账：", OUT_CSV)
    finally:
        srv.should_exit = True
        time.sleep(0.8)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
