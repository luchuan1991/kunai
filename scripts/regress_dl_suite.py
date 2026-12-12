"""深度学习线 16 个入口的整组回归。

链条：dl_train 产出 checkpoint → dl_predict / dl_features / dl_gradcam 都靠它；
seg_train 产出 checkpoint → seg_predict 出掩膜 → case_metrics 评价。
所以这不是 16 个独立命令，而是一条流水线，任何一环断都说明"链"没通。
"""
from __future__ import annotations

import csv
import json
import time
import urllib.request
from pathlib import Path

B = "http://127.0.0.1:8848"
CLS_TRAIN = "data/dl_demo/cls/train"
CLS_VAL = "data/dl_demo/cls/val"
SEG = "data/dl_demo/seg"
ONE_IMG = "data/dl_demo/cls/val/病灶/病灶_000.png"


def post(p, b):
    r = urllib.request.Request(B + p, data=json.dumps(b).encode(),
                               headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=120))


def get(p):
    return json.load(urllib.request.urlopen(B + p, timeout=120))


def run(entry, params, timeout_s=600):
    try:
        j = post("/api/caps/run", {"entry": entry, "params": params})
    except Exception as exc:
        return None, f"启动失败 {exc}", 0.0
    jid = j["job"]["id"] if isinstance(j["job"], dict) else j["job"]
    t0, d = time.time(), {}
    for _ in range(int(timeout_s / 0.5)):
        time.sleep(0.5)
        d = get(f"/api/caps/jobs/{jid}")["job"]
        if d["status"] in ("succeeded", "failed", "error"):
            break
    el = time.time() - t0
    if d.get("status") != "succeeded":
        err = d.get("error") or " | ".join(l["text"][:90] for l in (d.get("lines") or [])[-6:])
        return None, f"[{d.get('status')}] {err[:300]}", el
    return d, None, el


def find_ckpt(run_dir: str | None, patterns=("*.pt", "*.pth")) -> str | None:
    if not run_dir:
        return None
    root = Path(run_dir)
    hits = []
    for pat in patterns:
        hits += list(root.rglob(pat))
    return str(sorted(hits, key=lambda p: p.stat().st_mtime)[-1]) if hits else None


CASES = [
    ("模块清单", "kunai_std.adapters:dl_list_modules", {"family": "全部"}),
    ("模块清单(注意力)", "kunai_std.adapters:dl_list_modules", {"family": "注意力"}),
    ("骨干装配", "kunai_std.adapters:dl_enhance",
     {"backbone": "resnet18", "attn": "se", "in_channels": 1}),
    ("模型清单", "kunai_std.dl.pnp:catalog", {}),
    ("模型摘要", "kunai_std.dl.pnp.zoo:summary", {}),
    ("分割前检查", "kunai_std.dl.segmentation:prepare_cases", {"root": SEG}),
    ("自监督演示", "kunai_std.gaps:g1", {"epochs": 2, "seed": 42, "device": "cpu"}),
    ("报告生成演示", "kunai_std.gaps:g2", {"epochs": 2, "seed": 42, "device": "cpu"}),
    ("扩散生成演示", "kunai_std.gaps:g3", {"epochs": 2, "seed": 42, "device": "cpu"}),
    ("多卡训练演示", "kunai_std.gaps:g12", {"epochs": 2, "seed": 42, "procs": 2, "device": "cpu"}),
    ("分类训练", "kunai_std.adapters:dl_train",
     {"data_dir": CLS_TRAIN, "val_dir": CLS_VAL, "epochs": 3, "batch_size": 8,
      "lr": 0.002, "size": 64, "in_channels": 1, "backbone": "resnet18",
      "patience": 3, "device": "cpu"}),
    ("批量推理", "kunai_std.adapters:dl_predict", {"CKPT": True, "data_dir": CLS_VAL}),
    ("深度特征", "kunai_std.adapters:dl_features",
     {"CKPT": True, "data_dir": CLS_VAL, "in_channels": 1, "size": 64}),
    ("Grad-CAM", "kunai_std.adapters:dl_gradcam", {"CKPT": True, "image": ONE_IMG}),
    ("分割训练", "kunai_std.adapters:dl_seg_train",
     {"root": SEG, "epochs": 2, "batch_size": 2, "lr": 0.003, "patch_size": 32,
      "in_channels": 1, "base_channels": 8, "depth": 2, "device": "cpu"}),
    ("分割推理", "kunai_std.adapters:dl_seg_predict", {"SEGCKPT": True, "root": SEG}),
]

ok, fail = [], []
ckpt = None
seg_ckpt = None
for tag, entry, params in CASES:
    params = dict(params)
    if params.pop("CKPT", False):
        if not ckpt:
            fail.append((tag, entry, "上一步没有产出 checkpoint", 0.0))
            print(f"[SKIP] {tag:14s} 缺少 checkpoint")
            continue
        params["checkpoint"] = ckpt
    if params.pop("SEGCKPT", False):
        if not seg_ckpt:
            fail.append((tag, entry, "分割训练没有产出 checkpoint", 0.0))
            print(f"[SKIP] {tag:14s} 缺少分割 checkpoint")
            continue
        params["checkpoint"] = seg_ckpt
    d, err, el = run(entry, params)
    if err:
        fail.append((tag, entry, err, el))
        print(f"[FAIL] {tag:14s} {el:6.1f}s  {err[:180]}")
        continue
    r = d.get("result") or {}
    rd = r.get("run_dir")
    if tag == "分类训练":
        ckpt = find_ckpt(rd)
    if tag == "分割训练":
        seg_ckpt = find_ckpt(rd)
    m = r.get("metrics") or {}
    brief = " ".join(
        f"{k}={round(v, 3) if isinstance(v, float) else v}"
        for k, v in list(m.items())[:4]
        if isinstance(v, (int, float, str)) and not isinstance(v, bool)
    )[:110]
    nfig = len(r.get("figures") or [])
    ok.append((tag, entry, brief or "（表格结果）", el, nfig))
    print(f"[ OK ] {tag:14s} {el:6.1f}s  图{nfig}  {brief or '（表格结果）'}")

# 分割评价：seg_predict 的 predicted.csv 给出每个病例的掩膜路径，逐个与金标准比
seg_run = None
for rd in sorted(Path("_data/_outputs/runs").glob("*批量勾画*")):
    f = rd / "tables" / "predicted.csv"
    if f.exists():
        seg_run = f
if seg_run:
    import pandas as pd

    pred_tbl = pd.read_csv(seg_run, encoding="utf-8-sig")
    cases = []
    for _, row in pred_tbl.iterrows():
        gt = Path(SEG) / "masks" / f"{row['case']}.nii.gz"
        if Path(row["file"]).exists() and gt.exists():
            cases.append((str(row["file"]), str(gt)))
    dice_all = []
    for pred, gt in cases[:5]:                       # 抽 5 例足够，全量太慢
        d, err, el = run("kunai_std.dl.segmentation:case_metrics",
                         {"pred": pred, "gt": gt, "spacing": "1,1,1"})
        if err:
            fail.append(("分割评价", "case_metrics", err, el))
            print(f"[FAIL] {'分割评价':14s} {el:6.1f}s  {err[:160]}")
            break
        m = (d.get("result") or {}).get("metrics") or {}
        dice_all.append(m.get("dice"))
    if dice_all:
        ok.append(("分割评价", "kunai_std.dl.segmentation:case_metrics",
                   f"dice 均值={sum(dice_all)/len(dice_all):.3f}（n={len(dice_all)}）", el, 0))
        print(f"[ OK ] {'分割评价':14s} {el:6.1f}s  dice 均值={sum(dice_all)/len(dice_all):.3f} 逐例={dice_all}")
else:
    print("[SKIP] 分割评价：没有找到批量勾画的产物")

total = len(CASES) + 1
print(f"\n通过 {len(ok)} / {total}，失败 {len(fail)}")
out = Path("_outputs/深度学习回归")
out.mkdir(parents=True, exist_ok=True)
with open(out / "回归结果.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["入口", "entry", "关键指标", "耗时(秒)", "图数", "状态"])
    for t, e, b, el, n in ok:
        w.writerow([t, e, b, f"{el:.1f}", n, "通过"])
    for t, e, err, el in fail:
        w.writerow([t, e, err, f"{el:.1f}", 0, "失败"])
print("报告 →", out / "回归结果.csv")
